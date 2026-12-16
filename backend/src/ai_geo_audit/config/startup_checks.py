"""Проверка конфига на старте: процесс без нужной настройки падает сразу и называет все
разом — а не роняет первый аудит, потратив оплаченные запросы. В `dev` и `test` молчит;
в `prod` обязательное задаётся явно, заглушка из `.env.example` не годится. Ключи внешних
сервисов на старте не нужны: они в базе и меняются с экрана ключей. Ключи без умолчания —
параметры аудита (`config/audit_params.py`) и обхода (`CrawlSettings`) — проверяются одним
правилом: в бою процесс-читатель без своего ключа не стартует; вне боя незаданный ключ отказывает
в точке чтения (`need`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import unquote, urlsplit

import jwt
from pydantic import SecretStr
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from ai_geo_audit import config
from ai_geo_audit.config import master_key, watch_limits

#: Значения-заглушки в `.env.example` начинаются с этой метки.
PLACEHOLDER = "CHANGE_ME"
#: Секрет подписи короче 32 байт перебирается; `openssl rand -hex 32` даёт 64 знака.
MIN_SECRET_BYTES = 32
#: Назначение секрета подписи пропусков в отказах — что подписывает и как получить; одно у
#: проверки старта и у пропуска (`access/passes.py`).
SIGNING_PURPOSE = "подпись пропусков: openssl rand -hex 32"
#: Пароль базы и очереди в бою — не короче, по знакам после раскодирования процентной записи
#: (A21, A175).
MIN_DB_PASSWORD = 12
#: Причина, когда драйвер и `urlsplit` читают адрес базы по-разному: без адреса и его кусков.
DB_URL_UNENCODED_CHARS = "в пароле незакодированные знаки — закодируйте @ / ? # как %40 %2F %3F %23"
#: Адреса стенда разработки — умолчания полей (`config/domains.py`), без чтения окружения: их
#: пароли публичны, в бою — отказ (A175). Второго литерала пароля нет — разойтись не с чем.
_DEV = config.StorageSettings.model_construct()

#: `reference` и `accounts` — команды справочника (A310) и учёток (A615): сервиса в compose у них
#: нет, идут в контейнере api.
Process = Literal["api", "worker", "migrate", "reference", "accounts"]

#: Роль базы у каждого процесса (A174): в бою адрес с чужой ролью не даёт старта. Те же имена
#: заводит `deploy/db/roles.sql`; их равенство держит A179.
DB_ROLES: dict[Process, str] = {
    "migrate": "audit_migrate",
    "api": "audit_app",
    "worker": "audit_app",
    "reference": "audit_app",
    "accounts": "audit_app",
}
#: Причина чужой роли — с нужной ролью, без найденного имени: на месте имени бывает пароль.
DB_ROLE_FOREIGN = "в адресе чужая роль базы — нужна {}"

#: Номер чата тревог — целое, у группы с минусом; цифры только ASCII (A192).
_CHAT_ID = re.compile(r"-?[0-9]+")

#: Миграциям не нужен секрет входа, воркеру — тоже; адреса прокси и пара бота тревог (A192) нужны
#: только api. Ключи параметров аудита — у читателей: api судит ввод аудита и отдаёт в списке число
#: одновременных, worker по нему берёт аудиты (A900). Умолчание и предел одновременных и правило
#: оценки версии 0 нужны обоим: без них чтение настройки отказывает на первом запросе, а не на
#: старте. Пауза экономного режима и предел разных `href` страницы — только worker: их читает обход;
#: площадки профилей бренда — тоже только worker: их читает правило 18.3.
#: Команде учёток — адреса базы и очереди, оба из списка api (L138): тревога «новый Админ» идёт в
#: исходящие Redis. Ключи прогноза срока (Ч3.7) — у обоих: api пишет прогноз при создании и отдаёт
#: даты, worker берёт срок обхода (A1732).
_FORECAST = frozenset(
    {
        "AUDIT_FORECAST_URGENT_BASE_SECONDS",
        "AUDIT_FORECAST_URGENT_PAGE_MS",
        "AUDIT_FORECAST_ECONOMY_BASE_SECONDS",
        "AUDIT_FORECAST_ECONOMY_PAGE_MS",
    }
)
_NEEDS: dict[Process, frozenset[str]] = {
    "api": frozenset(
        {
            "DATABASE_URL",
            "REDIS_URL",
            "JWT_SECRET",
            "KEYS_MASTER_KEY_FILE",
            "API_TRUSTED_PROXIES",
            "ALERT_TELEGRAM_BOT_TOKEN",
            "ALERT_TELEGRAM_CHAT_ID",
            "AUDIT_PAGE_LIMITS",
            "AUDIT_PAGE_LIMIT_DEFAULT",
            "AUDIT_PRIORITY_PAGES_MAX",
            "AUDIT_COMPETITORS_MAX",
            "AUDIT_PARALLEL_DEFAULT",
            "AUDIT_PARALLEL_MAX",
            "AUDIT_SCORE_WEIGHTS",
            "AUDIT_SCORE_MIDDLE_SHARE",
        }
    )
    | _FORECAST,
    "worker": frozenset(
        {
            "DATABASE_URL",
            "REDIS_URL",
            "KEYS_MASTER_KEY_FILE",
            "AUDIT_PARALLEL_DEFAULT",
            "AUDIT_PARALLEL_MAX",
            "AUDIT_SCORE_WEIGHTS",
            "AUDIT_SCORE_MIDDLE_SHARE",
            "CRAWL_ECONOMY_PAUSE_SECONDS",
            "CRAWL_PAGE_HREFS_MAX",
            "AUDIT_PROFILE_HOSTS",
        }
    )
    | _FORECAST,
    "migrate": frozenset({"DATABASE_URL"}),
    "reference": frozenset({"DATABASE_URL"}),
    "accounts": frozenset({"DATABASE_URL", "REDIS_URL"}),
}
#: Секреты, которые у процесса могут быть и могут не быть: старт их не требует — без ключа
#: PageSpeed воркер работает, а замера скорости нет. Правила стека принимают такой секрет пустой
#: подстановкой `${ИМЯ:-}` и только у его процесса.
_MAY: dict[Process, frozenset[str]] = {"worker": frozenset({"PAGESPEED_API_KEY"})}


def required(process: Process) -> frozenset[str]:
    """Имена, которые проверка старта требует от процесса; по ним правила стека раздают
    переменные сервисам compose (`ai_geo_audit.ops.stack_rules`)."""
    return _NEEDS[process]


def optional(process: Process) -> frozenset[str]:
    """Необязательные секреты процесса — для правил стека; проверка старта их не читает."""
    return _MAY.get(process, frozenset())


class ConfigError(RuntimeError):
    """Обязательных настроек не хватает или они негодны."""


@dataclass(frozen=True, slots=True)
class Problem:
    env_name: str
    why: str


def _missing(env_name: str, value: str, purpose: str) -> Problem | None:
    if not value:
        return Problem(env_name, f"не задано — {purpose}")
    if value.startswith(PLACEHOLDER):
        return Problem(env_name, f"стоит заглушка из .env.example — {purpose}")
    return None


def secret_problem(env_name: str, value: str, purpose: str) -> Problem | None:
    """Секрет подписи годен: задан, не заглушка и не короче 32 байт; иначе — причина. Правило одно —
    у проверки старта и у пропуска (Ч1.7б)."""
    if missing := _missing(env_name, value, purpose):
        return missing
    if len(value.encode("utf-8")) < MIN_SECRET_BYTES:
        return Problem(env_name, f"короче {MIN_SECRET_BYTES} байт — {purpose}")
    return None


def _signing_secret(access: config.AccessSettings) -> Problem | None:
    """Секрет подписи пропусков в бою: правило секрета и сверх него — ключ алгоритма пропуска по
    подготовке ключа самой PyJWT. Значение, которое она ключом не берёт, иначе прошло бы старт и
    уронило первый пропуск ошибкой ключа."""
    secret = access.jwt_secret.get_secret_value()
    if problem := secret_problem("JWT_SECRET", secret, SIGNING_PURPOSE):
        return problem
    try:
        jwt.get_algorithm_by_name(access.jwt_algorithm).prepare_key(secret)
    except jwt.InvalidKeyError:
        return Problem(
            "JWT_SECRET", f"не годится ключом {access.jwt_algorithm} — {SIGNING_PURPOSE}"
        )
    return None


def _explicit(env_name: str, settings: config.Settings, field: str) -> Problem | None:
    if field not in settings.model_fields_set:
        return Problem(env_name, "в бою задаётся явно: умолчание ведёт на машину разработчика")
    value = getattr(settings, field)
    text = value.get_secret_value() if isinstance(value, SecretStr) else str(value)
    if PLACEHOLDER in text:
        return Problem(env_name, "стоит заглушка из .env.example — подключение")
    return None


def _decoded(part: str | None) -> str | None:
    return None if part is None else unquote(part)


def _read_by_both(url: str) -> tuple[object, ...] | None:
    """Имя, пароль, хост, порт и база — как их прочтут драйвер и `urlsplit`; разошлись — None.
    Хост — без регистра, имя, пароль и база — после раскодирования: иначе годный адрес с
    заглавными в хосте или `%40` в имени получил бы ложный отказ."""
    try:
        driver, plain = make_url(url), urlsplit(url)
        port = plain.port
    except (ArgumentError, ValueError):
        return None
    by_driver = (driver.username, driver.password, (driver.host or "").lower(), driver.port)
    by_split = (_decoded(plain.username), _decoded(plain.password), plain.hostname or "", port)
    database = _decoded(plain.path.removeprefix("/")) or None
    if (*by_driver, driver.database) != (*by_split, database):
        return None
    return (*by_driver, driver.database)


def _address(env_name: str, url: str, what: str, dev: SecretStr) -> tuple[object, ...] | Problem:
    """Адрес с паролем в бою читается одинаково обоими разборщиками, пароль — не короче 12 знаков
    после раскодирования и не пароль адреса стенда `dev`: тот публичный, а длину проходит (A21,
    A175). → части адреса или причина, без адреса и его кусков."""
    parts = _read_by_both(url)
    if parts is None:
        return Problem(env_name, DB_URL_UNENCODED_CHARS)
    password = parts[1] if isinstance(parts[1], str) else ""
    if len(password) < MIN_DB_PASSWORD:
        return Problem(env_name, f"пароль {what} короче {MIN_DB_PASSWORD} знаков")
    stand = _read_by_both(dev.get_secret_value())
    if stand is not None and password == stand[1]:
        return Problem(env_name, f"пароль {what} — пароль стенда разработки, он публичный")
    return parts


def _database(storage: config.StorageSettings, process: Process) -> Problem | None:
    """Адрес базы в бою: задан явно, без заглушки, читается одинаково, пароль не короче 12, имя
    после раскодирования — роль процесса (A174). Одна причина на переменную, роль — последней."""
    if problem := _explicit("DATABASE_URL", storage, "database_url"):
        return problem
    url = storage.database_url.get_secret_value()
    parts = _address("DATABASE_URL", url, "базы", _DEV.database_url)
    if isinstance(parts, Problem):
        return parts
    if parts[0] != DB_ROLES[process]:
        return Problem("DATABASE_URL", DB_ROLE_FOREIGN.format(DB_ROLES[process]))
    return None


def _queue(storage: config.StorageSettings) -> Problem | None:
    """Адрес очереди в бою (A175): задан явно, без заглушки, читается одинаково, пароль не короче
    12 знаков после раскодирования и не пароль стенда разработки. Одна причина на переменную,
    заглушка — первой."""
    if problem := _explicit("REDIS_URL", storage, "redis_url"):
        return problem
    parts = _address("REDIS_URL", storage.redis_url.get_secret_value(), "очереди", _DEV.redis_url)
    return parts if isinstance(parts, Problem) else None


def _master_key(path: str) -> Problem | None:
    """Файл мастер-ключа есть и годен по формату (A221): тот же разбор, что у шифра, — причина
    с номером строки, без содержимого."""
    purpose = "мастер-ключ шифрования ключей сервисов"
    if missing := _missing(master_key.ENV_NAME, path, purpose):
        return missing
    if not Path(path).is_file():
        return Problem(master_key.ENV_NAME, f"файла нет: {path}")
    try:
        master_key.read(path)
    except master_key.MasterKeyError as refusal:
        return Problem(master_key.ENV_NAME, refusal.reason)
    return None


#: Причина незаданного ключа без умолчания: значение задаёт только владелец, в коде его нет.
#: Причина для ключа процесса без значения — та же, что у отказа чтения (`need`).
UNSET = "не задан"


def _unset(process: Process, *given: config.Settings) -> list[Problem]:
    """Ключи процесса без значения — поля без умолчания (`AuditSettings`, `CrawlSettings`) по
    имени ключа; значения нет. Негодное сюда не доходит: его отвергла сборка настроек на
    импорте (`refusal.invalid_settings`)."""
    return [
        Problem(str(field.validation_alias), UNSET)
        for settings in given
        for name, field in type(settings).model_fields.items()
        if str(field.validation_alias) in required(process) and getattr(settings, name) is None
    ]


def _silent(process: Process) -> list[Problem]:
    """Настройки обхода, с которыми этап молчал бы дольше порогов сторожа (Ч3.4): сторож снял бы
    живой аудит. Только воркеру — обход идёт у него."""
    if process != "worker":
        return []
    return [Problem(found.names, found.why) for found in watch_limits.too_silent(config.crawl)]


def _chat(value: str) -> Problem | None:
    """Номер чата тревог в бою (A192): задан, без заглушки, целое; значения в причине нет."""
    purpose = "номер чата тревог"
    if missing := _missing("ALERT_TELEGRAM_CHAT_ID", value, purpose):
        return missing
    if not _CHAT_ID.fullmatch(value):
        return Problem("ALERT_TELEGRAM_CHAT_ID", f"не целое — {purpose}")
    return None


def problems(
    process: Process,
    *,
    app: config.AppSettings | None = None,
    storage: config.StorageSettings | None = None,
    access: config.AccessSettings | None = None,
    keys: config.KeySettings | None = None,
    api: config.ApiSettings | None = None,
    alerts: config.AlertSettings | None = None,
) -> list[Problem]:
    """Все негодные настройки процесса в боевом режиме; вне `prod` — пустой список. Ключи без
    умолчания — из `config.audit` и `config.crawl` в момент вызова."""
    if (app or config.app).env != "prod":
        return []
    storage = storage or config.storage
    pair = alerts or config.alerts
    token = pair.bot_token.get_secret_value()
    checks = {
        "DATABASE_URL": _database(storage, process),
        "REDIS_URL": _queue(storage),
        "JWT_SECRET": _signing_secret(access or config.access),
        "KEYS_MASTER_KEY_FILE": _master_key((keys or config.keys).master_key_file),
        "API_TRUSTED_PROXIES": _explicit(
            "API_TRUSTED_PROXIES", api or config.api, "trusted_proxies_text"
        ),
        "ALERT_TELEGRAM_BOT_TOKEN": _missing(
            "ALERT_TELEGRAM_BOT_TOKEN", token, "токен бота тревог"
        ),
        "ALERT_TELEGRAM_CHAT_ID": _chat(pair.chat_id),
    }
    found = [p for name, p in checks.items() if name in required(process) and p is not None]
    return found + _unset(process, config.audit, config.crawl) + _silent(process)


def check_startup(process: Process, found: list[Problem] | None = None) -> None:
    """Упасть до работы, если в боевом режиме чего-то не хватает; назвать всё разом."""
    found = problems(process) if found is None else found
    if found:
        lines = "\n".join(f"  {p.env_name} — {p.why}" for p in found)
        raise ConfigError(f"Процесс «{process}» не стартует в боевом режиме:\n{lines}")
