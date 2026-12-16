"""Конфиг: работает из коробки, читает переменные по имени, `.env.example` полон."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import typing
from collections.abc import Iterable, Mapping
from pathlib import Path
from urllib.parse import urlsplit

import dbtools
import deploy_fakes
import params_sample
import pytest
import redistools
from pydantic import Field, SecretStr, ValidationError

from ai_geo_audit import config
from ai_geo_audit.config import startup_checks as sc
from ai_geo_audit.config.startup_checks import PLACEHOLDER

ENV_EXAMPLE = dbtools.ROOT / ".env.example"


def test_a1_dev_works_out_of_the_box() -> None:
    """A1: без `.env` и переменных — рабочий набор разработчика; адрес Redis — секрет (A21), с
    Ч1.14а1 — Redis стенда на 6462 с паролем стенда, а не 6379 без пароля; файл имени воркера —
    в `/tmp`, tmpfs контейнера worker (A512)."""
    storage = config.StorageSettings()
    assert config.AppSettings().env == "dev"
    assert storage.database_url.get_secret_value().startswith("postgresql+asyncpg://")
    assert (
        storage.redis_url.get_secret_value()
        == "redis://:" + redistools.PASSWORD + "@127.0.0.1:6462/0"
    )
    assert config.AccessSettings().jwt_ttl_hours == 12
    assert config.LogSettings().format == "text"
    assert config.WorkerSettings().name_file == Path("/tmp/rq-worker-name")


#: Переменная, значение в окружении, домен, поле, что ожидаем в поле.
CASES = [
    ("APP_ENV", "prod", config.AppSettings, "env", "prod"),
    ("SERVICE_NAME", "audit-x", config.AppSettings, "service_name", "audit-x"),
    ("DATABASE_URL", "postgresql+asyncpg://u:p@db/x", config.StorageSettings, "database_url", None),
    ("REDIS_URL", "redis://redis:6379/1", config.StorageSettings, "redis_url", None),
    ("DB_ECHO_SQL", "true", config.StorageSettings, "echo_sql", True),
    ("DB_POOL_SIZE", "7", config.StorageSettings, "pool_size", 7),
    ("DB_MAX_OVERFLOW", "0", config.StorageSettings, "max_overflow", 0),
    ("DB_TASK_POOL_SIZE", "3", config.StorageSettings, "task_pool_size", 3),
    (
        "MIGRATION_LOCK_WAIT_SECONDS",
        "300",
        config.StorageSettings,
        "migration_lock_wait_seconds",
        300,
    ),
    ("JWT_SECRET", "s" * 40, config.AccessSettings, "jwt_secret", None),
    ("JWT_ALGORITHM", "HS256", config.AccessSettings, "jwt_algorithm", "HS256"),
    ("JWT_TTL_HOURS", "24", config.AccessSettings, "jwt_ttl_hours", 24),
    ("SESSION_IDLE_MINUTES", "30", config.AccessSettings, "session_idle_minutes", 30),
    ("LOGIN_ATTEMPTS_LIMIT", "7", config.LoginSettings, "attempts_limit", 7),
    ("LOGIN_WINDOW_SECONDS", "90", config.LoginSettings, "window_seconds", 90),
    ("LOGIN_BURST_THRESHOLD", "25", config.LoginSettings, "burst_threshold", 25),
    ("LOGIN_BURST_WINDOW_SECONDS", "120", config.LoginSettings, "burst_window_seconds", 120),
    ("KEYS_MASTER_KEY_FILE", "/run/key", config.KeySettings, "master_key_file", None),
    ("WORKER_NAME_FILE", "/run/name", config.WorkerSettings, "name_file", Path("/run/name")),
    ("LOG_FORMAT", "json", config.LogSettings, "format", "json"),
    ("LOG_LEVEL", "WARNING", config.LogSettings, "level", "WARNING"),
    ("API_HOST", "0.0.0.0", config.ApiSettings, "host", "0.0.0.0"),
    ("API_PORT", "8200", config.ApiSettings, "port", 8200),
    ("API_TRUSTED_PROXIES", "10.9.9.9", config.ApiSettings, "trusted_proxies_text", "10.9.9.9"),
    ("ALERT_TELEGRAM_BOT_TOKEN", "123:bot-token-x", config.AlertSettings, "bot_token", None),
    ("ALERT_TELEGRAM_CHAT_ID", "-1009", config.AlertSettings, "chat_id", "-1009"),
    ("CRAWL_MAX_RESPONSE_BYTES", "65536", config.CrawlSettings, "max_response_bytes", 65536),
    ("CRAWL_TIMEOUT_SECONDS", "2", config.CrawlSettings, "timeout_seconds", 2),
    ("CRAWL_DEADLINE_SECONDS", "45", config.CrawlSettings, "deadline_seconds", 45),
    ("CRAWL_MAX_REDIRECTS", "5", config.CrawlSettings, "max_redirects", 5),
    ("CRAWL_BOT_NAME", "Audit_Bot-x", config.CrawlSettings, "bot_name", "Audit_Bot-x"),
    ("CRAWL_BOT_INFO_URL", "https://bot.example/", config.CrawlSettings, "bot_info_url", None),
    ("CRAWL_ROBOTS_ATTEMPTS", "4", config.CrawlSettings, "robots_attempts", 4),
    ("CRAWL_PAGE_ATTEMPTS", "2", config.CrawlSettings, "page_attempts", 2),
    ("CRAWL_COPY_BUDGET_MIB", "512", config.CrawlSettings, "copy_budget_mib", 512),
    ("CRAWL_ROBOTS_RETRY_SECONDS", "0.5", config.CrawlSettings, "robots_retry_seconds", 0.5),
    ("CRAWL_URGENT_PAUSE_SECONDS", "0.3", config.CrawlSettings, "urgent_pause_seconds", 0.3),
    ("CRAWL_ECONOMY_PAUSE_SECONDS", "3", config.CrawlSettings, "economy_pause_seconds", 3),
    ("CRAWL_MAX_DELAY_SECONDS", "20", config.CrawlSettings, "max_delay_seconds", 20),
    ("RENDER_FIRST_FRAME_MAX_BYTES", "384", config.RenderSettings, "first_frame_max_bytes", 384),
    ("RENDER_FRAME_MAX_BYTES", "70001", config.RenderSettings, "frame_max_bytes", 70001),
    ("RENDER_MESSAGES_MAX", "13", config.RenderSettings, "messages_max", 13),
    ("CRAWL_PAGE_SECONDS", "90", config.CrawlSettings, "page_seconds", 90),
    ("CRAWL_SITEMAP_MAX_FILES", "50", config.CrawlSettings, "sitemap_max_files", 50),
    ("CRAWL_SITEMAP_MAX_URLS", "75000", config.CrawlSettings, "sitemap_max_urls", 75000),
    ("CRAWL_SITEMAP_SECONDS", "120", config.CrawlSettings, "sitemap_seconds", 120),
    ("CRAWL_PAGE_HREFS_MAX", "12", config.CrawlSettings, "page_hrefs_max", None),
    # Ключи параметров аудита — строкой как есть; значения из наборов `params_sample`, согласные со
    # связями набора `ONE`, что ставит автофикстура (умолчание среди вариантов, не выше предела).
    *(
        (key, raw, config.AuditSettings, field, None)
        for key, raw, field in (
            (
                "AUDIT_PAGE_LIMITS",
                f"{params_sample.ONE.page_limit_default},{params_sample.TWO.page_limits[-1]}",
                "page_limits",
            ),
            (
                "AUDIT_PAGE_LIMIT_DEFAULT",
                str(params_sample.ONE.page_limits[0]),
                "page_limit_default",
            ),
            (
                "AUDIT_PRIORITY_PAGES_MAX",
                str(params_sample.TWO.priority_pages_max),
                "priority_pages_max",
            ),
            ("AUDIT_COMPETITORS_MAX", str(params_sample.TWO.competitors_max), "competitors_max"),
            ("AUDIT_PARALLEL_MAX", str(params_sample.TWO.parallel_max), "parallel_max"),
            ("AUDIT_PARALLEL_DEFAULT", str(params_sample.TWO.parallel_default), "parallel_default"),
            ("AUDIT_SCORE_WEIGHTS", json.dumps(params_sample.TWO.score_weights), "score_weights"),
            (
                "AUDIT_SCORE_MIDDLE_SHARE",
                params_sample.TWO.score_middle_share,
                "score_middle_share",
            ),
            *(
                (key, str(getattr(params_sample.TWO, field)), field)
                for key, field in (
                    ("AUDIT_FORECAST_URGENT_BASE_SECONDS", "forecast_urgent_base_seconds"),
                    ("AUDIT_FORECAST_URGENT_PAGE_MS", "forecast_urgent_page_ms"),
                    ("AUDIT_FORECAST_ECONOMY_BASE_SECONDS", "forecast_economy_base_seconds"),
                    ("AUDIT_FORECAST_ECONOMY_PAGE_MS", "forecast_economy_page_ms"),
                )
            ),
            ("AUDIT_PROFILE_HOSTS", ",".join(params_sample.TWO.profile_hosts), "profile_hosts"),
        )
    ),
    ("PAGESPEED_API_KEY", "psi-case-label-x", config.PsiSettings, "key", None),
    ("PSI_SECONDS", "90", config.PsiSettings, "seconds", 90),
    ("PSI_STRATEGIES", "desktop", config.PsiSettings, "strategies_text", "desktop"),
    ("PSI_ATTEMPTS", "2", config.PsiSettings, "attempts", 2),
    ("PSI_RETRY_SECONDS", "30", config.PsiSettings, "retry_seconds", 30),
    ("PSI_STAGE_SECONDS_URGENT", "600", config.PsiSettings, "stage_seconds_urgent", 600),
    ("PSI_STAGE_SECONDS_ECONOMY", "7200", config.PsiSettings, "stage_seconds_economy", 7200),
    ("REPORT_STOPLIST_FILE", "/run/list", config.ReportSettings, "stoplist_file", "/run/list"),
]


@pytest.mark.parametrize(("env_name", "raw", "domain", "field", "expected"), CASES)
def test_a2_each_setting_reads_its_env_name(
    monkeypatch: pytest.MonkeyPatch,
    env_name: str,
    raw: str,
    domain: type[config.Settings],
    field: str,
    expected: object,
) -> None:
    """A2: каждую настройку задаёт переменная окружения с её именем (None — то же значение)."""
    monkeypatch.setenv(env_name, raw)
    value = getattr(domain(), field)
    value = value.get_secret_value() if isinstance(value, SecretStr) else value
    assert value == (raw if expected is None else expected)


def test_a2_table_covers_every_setting() -> None:
    """A2: новая настройка без строки в таблице выше роняет этот тест."""
    assert sorted(case[0] for case in CASES) == config.env_names()


def test_a2_constructor_accepts_field_name() -> None:
    """A2: имя поля в конструкторе работает, а не молча теряется."""
    assert config.AccessSettings(jwt_ttl_hours=6).jwt_ttl_hours == 6


def test_a2_bad_value_is_refused_by_type(monkeypatch: pytest.MonkeyPatch) -> None:
    """Значение вне допустимых — ошибка при чтении, а не тихий дефолт."""
    monkeypatch.setenv("LOG_FORMAT", "xml")
    with pytest.raises(ValueError, match="LOG_FORMAT"):
        config.LogSettings()


def short_service_name(letters: int) -> list[str]:
    """Отказ проверки `SERVICE_NAME` целиком, как его отдаёт pydantic, — одна ошибка с числом букв
    или цифр в имени: порча текста видна сверке равенством, а не вхождением."""
    return [
        f"Value error, имя сервиса — от 4 букв или цифр, а в этом {letters}: короче его не сверит "
        "правило нового пароля"
    ]


def test_service_name_four_letters_bound(monkeypatch: pytest.MonkeyPatch) -> None:
    """`SERVICE_NAME` — от 4 букв или цифр, иначе отказ при сборке настроек: имя сервиса правило
    нового пароля сверяет всегда, а слово короче 4 не сверяет. Знаки не в счёт: `a-b-c-d` —
    4 буквы, собирается; `a-b-c` — 3, отказ."""
    monkeypatch.setenv("SERVICE_NAME", "a-b-c-d")
    assert config.AppSettings().service_name == "a-b-c-d"
    monkeypatch.setenv("SERVICE_NAME", "a-b-c")
    with pytest.raises(ValidationError) as refused:
        config.AppSettings()
    assert [error["msg"] for error in refused.value.errors()] == short_service_name(3)


@pytest.mark.parametrize(
    ("raw", "letters"),
    [pytest.param("", 0, id="empty"), pytest.param((chr(0x1100) + chr(0x1161)) * 2, 2, id="nfc")],
)
def test_service_name_letters_after_nfc(
    monkeypatch: pytest.MonkeyPatch, raw: str, letters: int
) -> None:
    """Буквы имени сервиса считаются после NFC, как у правила: четыре буквы хангыля по частям
    (U+1100 и U+1161 дважды) NFC склеивает в два слога — отказ; пустое имя — тоже отказ."""
    monkeypatch.setenv("SERVICE_NAME", raw)
    with pytest.raises(ValidationError) as refused:
        config.AppSettings()
    assert [error["msg"] for error in refused.value.errors()] == short_service_name(letters)


@pytest.mark.parametrize("raw", ["HS512", "none", "hs256"])
def test_jwt_algorithm_only_hs256(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    """`JWT_ALGORITHM` — только HS256, иначе отказ при сборке настроек: алгоритм читают и выдача, и
    чтение пропуска. Отказ сверяется целиком: порча текста видна равенству."""
    monkeypatch.setenv("JWT_ALGORITHM", raw)
    with pytest.raises(ValidationError) as refused:
        config.AccessSettings()
    assert [error["msg"] for error in refused.value.errors()] == [
        f"Value error, алгоритм подписи пропусков — только HS256, а не {raw}"
    ]


def access_refusal(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str]
) -> list[tuple[object, str]]:
    """Отказ сборки настроек входа при переменных `env`: место и текст каждой ошибки."""
    for name, raw in env.items():
        monkeypatch.setenv(name, raw)
    with pytest.raises(ValidationError) as refused:
        config.AccessSettings()
    return [(error["loc"], error["msg"]) for error in refused.value.errors()]


@pytest.mark.parametrize("value", [0, -1])
def test_a_render_limit_below_one_is_refused(value: int) -> None:
    """Предел протокола службы браузера — целое больше нуля: 0 и меньше — отказ словами, 1 —
    годно. Здесь — число; запись ключа строкой судит правило службы (`test_render_protocol`)."""
    with pytest.raises(ValidationError, match=f"целое больше нуля, а не {value}"):
        config.RenderSettings(RENDER_MESSAGES_MAX=value)
    assert config.RenderSettings(RENDER_MESSAGES_MAX=1).messages_max == 1


def test_a154_idle_default() -> None:
    """A154: `SESSION_IDLE_MINUTES` не задан — 60."""
    assert config.AccessSettings().session_idle_minutes == 60


@pytest.mark.parametrize("raw", ["4", "1441"])
def test_a154_idle_out_of_bounds(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    """A154: `SESSION_IDLE_MINUTES=4`; `=1441` — отказ настроек: имя и границы 5–1440. Отказ
    сверяется целиком: порча текста видна равенству."""
    assert access_refusal(monkeypatch, {"SESSION_IDLE_MINUTES": raw}) == [
        (("SESSION_IDLE_MINUTES",), f"Value error, простой — от 5 до 1440 мин, а не {raw}")
    ]


@pytest.mark.parametrize("raw", ["5", "1440"])
def test_a154_idle_bounds_accepted(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    """A154: `SESSION_IDLE_MINUTES=5`; `=1440` при `JWT_TTL_HOURS=24` — приняты."""
    monkeypatch.setenv("JWT_TTL_HOURS", "24")
    monkeypatch.setenv("SESSION_IDLE_MINUTES", raw)
    assert config.AccessSettings().session_idle_minutes == int(raw)


def test_a154_idle_beyond_login_term(monkeypatch: pytest.MonkeyPatch) -> None:
    """A154: `JWT_TTL_HOURS=1`, `SESSION_IDLE_MINUTES=61` — отказ: простой дольше срока входа.
    Отказ называет обе настройки и сверяется целиком."""
    text = "Value error, простой дольше срока входа: SESSION_IDLE_MINUTES=61 мин, JWT_TTL_HOURS=1 ч"
    env = {"JWT_TTL_HOURS": "1", "SESSION_IDLE_MINUTES": "61"}
    assert access_refusal(monkeypatch, env) == [((), text)]


def test_a154_idle_equal_to_login_term(monkeypatch: pytest.MonkeyPatch) -> None:
    """A154: `JWT_TTL_HOURS=1`, `SESSION_IDLE_MINUTES=60` — принято: простой равен сроку входа."""
    monkeypatch.setenv("JWT_TTL_HOURS", "1")
    monkeypatch.setenv("SESSION_IDLE_MINUTES", "60")
    access = config.AccessSettings()
    assert (access.jwt_ttl_hours, access.session_idle_minutes) == (1, 60)


def test_a154_login_term_bounds(monkeypatch: pytest.MonkeyPatch) -> None:
    """A154: `JWT_TTL_HOURS=25`; `=24` — 25 — отказ, границы 1–24 ч; 24 — принято."""
    assert access_refusal(monkeypatch, {"JWT_TTL_HOURS": "25"}) == [
        (("JWT_TTL_HOURS",), "Value error, срок входа — от 1 до 24 ч, а не 25")
    ]
    monkeypatch.setenv("JWT_TTL_HOURS", "24")
    assert config.AccessSettings().jwt_ttl_hours == 24


#: Настройки входа — переменная и поле `LoginSettings`, по строке на настройку (L37).
LOGIN_FIELDS = [
    ("LOGIN_ATTEMPTS_LIMIT", "attempts_limit"),
    ("LOGIN_WINDOW_SECONDS", "window_seconds"),
    ("LOGIN_BURST_THRESHOLD", "burst_threshold"),
    ("LOGIN_BURST_WINDOW_SECONDS", "burst_window_seconds"),
]


def config_check(extra: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """`python -m ai_geo_audit.ops.config_check api` из `backend/` в режиме dev, окружение с
    нуля: без `.env` и переменных разработчика; `PYTHONPATH` и `COVERAGE_*` проходят — порчам на
    копии `src` и покрытию (L6, L12)."""
    keep = {k: v for k, v in os.environ.items() if k == "PYTHONPATH" or k.startswith("COVERAGE_")}
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONUTF8": "1", "ENV_FILE": os.devnull, **keep}
    return subprocess.run(
        [sys.executable, "-m", "ai_geo_audit.ops.config_check", "api"],
        cwd=dbtools.BACKEND,
        env=env | extra,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@pytest.mark.parametrize("env_name", [name for name, _ in LOGIN_FIELDS])
def test_a635_a_zero_login_setting_refuses_the_start_by_name(env_name: str) -> None:
    """A635: настройки входа по одной — 0: проверка конфига процесса настоящей командой
    подпроцессом — код 1 и отказ старта с именем настройки; вывод сверяется целиком — ни
    `Traceback`, ни текста pydantic о значении (L29, L186)."""
    done = config_check({env_name: "0"})
    head = "Процесс «api» не стартует, негодные настройки:"
    reason = "Input should be greater than or equal to 1"
    assert (done.returncode, done.stdout) == (1, ""), done.stdout + done.stderr
    assert done.stderr == f"{head}\n  {env_name} — {reason}\n"
    assert ("Traceback" in done.stderr, "input_value" in done.stderr) == (False, False)


@pytest.mark.parametrize(("env_name", "field"), LOGIN_FIELDS)
def test_login_setting_of_one_is_accepted(
    monkeypatch: pytest.MonkeyPatch, env_name: str, field: str
) -> None:
    """Без номера (край правила, L225, L306): настройка входа 1 — принята, у каждой из четырёх;
    0 судит строка выше."""
    monkeypatch.setenv(env_name, "1")
    assert getattr(config.LoginSettings(), field) == 1


def _example() -> dict[str, str]:
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    return dict(re.findall(r"(?m)^([A-Z][A-Z0-9_]*)=(.*)$", text))


def test_a8_env_example_lists_every_setting_and_nothing_else() -> None:
    """A8: в `.env.example` ровно те переменные, что читает конфиг."""
    assert sorted(_example()) == config.env_names()


def test_a154_env_example_has_idle() -> None:
    """A154: `.env.example` — строка `SESSION_IDLE_MINUTES=60`; тест «образец полон» (A8) — выше."""
    assert _example().get("SESSION_IDLE_MINUTES") == "60"


def test_login_defaults_are_the_example_values() -> None:
    """Без номера (Ч1.8б): у каждой настройки входа значение в `.env.example` — её
    умолчание в коде: образец и код не расходятся, чисел в тесте нет."""
    fields = config.LoginSettings.model_fields
    defaults = {name: str(fields[field].default) for name, field in LOGIN_FIELDS}
    assert {name: _example().get(name) for name, _ in LOGIN_FIELDS} == defaults


#: Имя переменной, по которому настройка — секрет, как бы её ни объявили.
SECRET_NAME = re.compile(r"_(KEY|SECRET|PASSWORD|TOKEN|LOGIN|DSN)$")


def _is_secret(annotation: object) -> bool:
    """`SecretStr` и `SecretStr | None`: необязательный секрет — тоже секрет."""
    return annotation is SecretStr or SecretStr in typing.get_args(annotation)


def _placeholder(value: str) -> bool:
    """Заглушка — метка `CHANGE_ME`; у секрета-адреса — сам пароль внутри адреса."""
    if "://" in value:
        return urlsplit(value).password == PLACEHOLDER
    return value.startswith(PLACEHOLDER)


def sample_problems(
    example: dict[str, str], domains: Iterable[type[config.Settings]]
) -> tuple[list[str], int]:
    """Что не так с секретами образца, и сколько переменных просмотрено."""
    problems: list[str] = []
    checked = 0
    for domain in domains:
        for field in domain.model_fields.values():
            name, checked = str(field.validation_alias), checked + 1
            secret = _is_secret(field.annotation)
            if SECRET_NAME.search(name) and not secret:
                problems.append(f"{name}: имя секрета, а тип не SecretStr — его напечатает repr")
            if secret and not _placeholder(example.get(name, "")):
                problems.append(f"{name}: в образце не заглушка {PLACEHOLDER}")
    return problems, checked


def test_a8_secrets_in_env_example_are_placeholders() -> None:
    """A8: секреты и путь к мастер-ключу в образце — заглушки, которые бой отвергает; у адресов
    базы и Redis заглушка стоит на месте пароля. Число просмотренных переменных — в выводе."""
    problems, checked = sample_problems(_example(), config.DOMAINS)
    print(f"A8: просмотрено переменных: {checked}")
    assert checked == len(config.env_names())
    assert problems == []
    assert PLACEHOLDER in _example()["KEYS_MASTER_KEY_FILE"]


class _Probe(config.Settings):
    """Подставные настройки: необязательный секрет, секрет-адрес и имя секрета без типа."""

    token: SecretStr | None = Field(None, validation_alias="PROBE_TOKEN")
    url: SecretStr = Field(SecretStr(""), validation_alias="PROBE_URL")
    api_token: str = Field("", validation_alias="PROBE_API_TOKEN")


def test_a8_optional_secret_and_real_password_in_a_secret_url_are_caught() -> None:
    """A8: у необязательного секрета в образце не заглушка; у секрета-адреса настоящий пароль, а
    метка `CHANGE_ME` стоит в другом месте адреса — оба случая красные."""
    example = {
        "PROBE_TOKEN": "tok-looks-real-123",
        "PROBE_URL": "redis://:real-pass-123456@localhost:6379/CHANGE_ME",
        "PROBE_API_TOKEN": PLACEHOLDER,
    }
    problems, checked = sample_problems(example, [_Probe])
    assert checked == 3
    assert "PROBE_TOKEN: в образце не заглушка CHANGE_ME" in problems
    assert "PROBE_URL: в образце не заглушка CHANGE_ME" in problems


def test_a8_setting_named_as_a_secret_must_be_secret_str() -> None:
    """A8: настройка с именем секрета (`…_TOKEN`) объявлена не `SecretStr` — красный сам по себе,
    даже с заглушкой в образце: такую настройку печатает `repr`."""
    problems, _ = sample_problems({"PROBE_API_TOKEN": PLACEHOLDER}, [_Probe])
    assert "PROBE_API_TOKEN: имя секрета, а тип не SecretStr — его напечатает repr" in problems


#: Блок переменных сервера в образце (A176): строки `# ИМЯ=значение` читает compose, а не
#: процессы, поэтому A8 их не видит. Пароли — только заглушкой.
SERVER_PASSWORDS = (
    "DB_PASSWORD",
    "POSTGRES_MIGRATE_PASSWORD",
    "POSTGRES_APP_PASSWORD",
    "REDIS_PASSWORD",
)
#: Адрес сервера → процесс, чья роль базы стоит в адресе; у адреса очереди роли нет.
SERVER_URLS: dict[str, sc.Process | None] = {
    "MIGRATE_DATABASE_URL": "migrate",
    "API_DATABASE_URL": "api",
    "API_REDIS_URL": None,
}
GOOD_BLOCK = dict.fromkeys(SERVER_PASSWORDS, PLACEHOLDER) | {
    # pragma: allowlist nextline secret
    "MIGRATE_DATABASE_URL": "postgresql+asyncpg://audit_migrate:CHANGE_ME@db:5432/audit",
    # pragma: allowlist nextline secret
    "API_DATABASE_URL": "postgresql+asyncpg://audit_app:CHANGE_ME@db:5432/audit",
    "API_REDIS_URL": "redis://:CHANGE_ME@redis:6379/0",
}


def _server_block() -> dict[str, str]:
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    return dict(re.findall(r"(?m)^# ([A-Z][A-Z0-9_]*)=(.*)$", text))


def server_problems(block: dict[str, str]) -> tuple[list[str], int]:
    """Что не так с блоком сервера — имя переменной и что не так, без значения; и сколько
    переменных просмотрено."""
    problems = [
        f"{name}: в образце не заглушка {PLACEHOLDER}"
        for name in SERVER_PASSWORDS
        if block.get(name) != PLACEHOLDER
    ]
    for name, process in SERVER_URLS.items():
        parts = urlsplit(block.get(name, ""))
        if parts.password != PLACEHOLDER:
            problems.append(f"{name}: на месте пароля не заглушка {PLACEHOLDER}")
        if process is not None and parts.username != sc.DB_ROLES[process]:
            problems.append(f"{name}: в адресе не роль {sc.DB_ROLES[process]}")
    return problems, len(SERVER_PASSWORDS) + len(SERVER_URLS)


def test_a176_server_block_has_placeholders_and_process_roles() -> None:
    """A176: блок переменных сервера в `.env.example` — заглушка `CHANGE_ME` у четырёх паролей
    сервера (база, роль миграций, роль сервиса, очередь) и на месте пароля у адресов
    `MIGRATE_DATABASE_URL`, `API_DATABASE_URL` и `API_REDIS_URL`; имя роли в адресах базы — из
    таблицы ролей `startup_checks`. Число просмотренных — в выводе."""
    problems, checked = server_problems(_server_block())
    print(f"A176: просмотрено переменных сервера: {checked}")
    assert checked == len(SERVER_PASSWORDS) + len(SERVER_URLS) == 7
    assert problems == []


def test_a176_real_password_and_migrate_role_in_api_url_are_caught() -> None:
    """A176: порчи «настоящий пароль в образце» и «в адресе api — роль миграций» — красное с
    именем переменной, без значения; годный блок — без замечаний (держится до кода)."""
    assert server_problems(GOOD_BLOCK) == ([], 7)
    spoiled = GOOD_BLOCK | {
        "POSTGRES_APP_PASSWORD": "looks-real-pass-123",  # pragma: allowlist secret
        "API_DATABASE_URL": GOOD_BLOCK["MIGRATE_DATABASE_URL"],
    }
    problems, _ = server_problems(spoiled)
    assert problems == [
        f"POSTGRES_APP_PASSWORD: в образце не заглушка {PLACEHOLDER}",
        "API_DATABASE_URL: в адресе не роль audit_app",
    ]
    assert not any("looks-real" in p or "audit_migrate" in p for p in problems)


#: Пометка блока сервера, под которой стоят значения владельца: их пишет `put-secret` (A176).
OWNER_MARK = "## задаёт владелец"


def owner_block(text: str) -> dict[str, str]:
    """Строки `# ИМЯ=значение` под пометкой «задаёт владелец» — до следующей пометки `## …`."""
    _, mark, rest = text.partition(f"\n{OWNER_MARK}\n")
    block = rest.split("\n## ", 1)[0] if mark else ""
    return dict(re.findall(r"(?m)^# ([A-Z][A-Z0-9_]*)=(.*)$", block))


def keys_without_default() -> list[str]:
    """Ключи без умолчания — поля параметров аудита и обхода с умолчанием `None`: значение задаёт
    только владелец, в коде и образце его нет."""
    return [
        str(field.validation_alias)
        for domain in (config.AuditSettings, config.CrawlSettings)
        for field in domain.model_fields.values()
        if field.default is None
    ]


def test_a176_keys_without_default_wait_for_the_owner() -> None:
    """A176: каждый ключ без умолчания стоит под пометкой «задаёт владелец» заглушкой `CHANGE_ME`:
    значение пишет владелец, образец его не несёт. Число ключей — в выводе."""
    keys = keys_without_default()
    block = owner_block(ENV_EXAMPLE.read_text(encoding="utf-8"))
    print(f"A176: ключей без умолчания: {len(keys)}")
    assert keys
    assert {key: block.get(key) for key in keys} == dict.fromkeys(keys, PLACEHOLDER)


def test_a176_owner_block_ends_at_the_next_mark() -> None:
    """A176: строки под другими пометками в блок владельца не идут; пометки нет — блок пуст."""
    text = "## создаёт скрипт\n# PROBE_A=CHANGE_ME\n" + OWNER_MARK + "\n# PROBE_B=CHANGE_ME\n"
    text += "## пишет выкат\n# PROBE_C=CHANGE_ME\n"
    assert owner_block(text) == {"PROBE_B": PLACEHOLDER}
    assert owner_block(text.replace(OWNER_MARK, "## другая пометка")) == {}


#: Списки проверки старта всех процессов — по имени процесса (A930).
NEEDS = {process: sc.required(process) for process in typing.get_args(sc.Process)}


def _env_of(raw: object) -> dict[str, object]:
    """Окружение сервиса compose — отображением или списком «ИМЯ=значение»."""
    if isinstance(raw, dict):
        return dict(raw)
    pairs = (str(item).partition("=") for item in raw or [])
    return {name: value for name, _sep, value in pairs}


def compose_environment() -> dict[str, dict[str, object]]:
    """Окружение сервисов основного файла compose — по имени сервиса."""
    services = deploy_fakes.compose_file("docker-compose.yml")["services"]
    return {name: _env_of(service.get("environment")) for name, service in services.items()}


def key_gaps(
    keys: Iterable[str],
    example: Mapping[str, str],
    needs: Mapping[str, frozenset[str]],
    environment: Mapping[str, Mapping[str, object]],
) -> list[str]:
    """Где ключа без умолчания нет: пустой строки в блоке процесса образца, списка проверки старта
    хоть одного процесса, `${ИМЯ:-}` в environment сервиса-читателя. Значений в причинах нет."""
    gaps: list[str] = []
    for key in keys:
        if example.get(key) != "":
            gaps.append(f"{key}: в блоке процесса .env.example нет пустой строки «{key}=»")
        readers = [process for process, listed in needs.items() if key in listed]
        if not readers:
            gaps.append(f"{key}: нет в списке проверки старта ни одного процесса")
        for process in readers:
            if environment.get(process, {}).get(key) != f"${{{key}:-}}":
                gaps.append(f"{key}: в environment сервиса {process} нет «${{{key}:-}}»")
    return gaps


def test_a930_every_key_without_default_stands_in_example_needs_and_compose() -> None:
    """A930 (инвариант): каждый ключ без умолчания — пустой строкой в блоке процесса `.env.example`,
    в списке проверки старта хоть одного процесса и `${ИМЯ:-}` в environment его сервиса в
    `docker-compose.yml`. Число ключей — в выводе."""
    keys = keys_without_default()
    print(f"A930: ключей без умолчания: {len(keys)}")
    assert keys
    assert key_gaps(keys, _example(), NEEDS, compose_environment()) == []


PROBE = "PROBE_KEY"
PLACES: tuple[dict[str, str], dict[str, frozenset[str]], dict[str, dict[str, object]]] = (
    {PROBE: ""},
    {"api": frozenset({PROBE})},
    {"api": {PROBE: "${PROBE_KEY:-}"}},
)
NO_EXAMPLE = "PROBE_KEY: в блоке процесса .env.example нет пустой строки «PROBE_KEY=»"
NO_COMPOSE = "PROBE_KEY: в environment сервиса api нет «${PROBE_KEY:-}»"
#: Порча одного места ключа → ровно одна причина с именем ключа и местом (A930).
GAP_SPOILS = [
    ("no-example-line", ({}, PLACES[1], PLACES[2]), NO_EXAMPLE),
    ("example-value", ({PROBE: "значение"}, PLACES[1], PLACES[2]), NO_EXAMPLE),
    (
        "no-reader",
        (PLACES[0], {"api": frozenset()}, PLACES[2]),
        "PROBE_KEY: нет в списке проверки старта ни одного процесса",
    ),
    ("no-compose-line", (PLACES[0], PLACES[1], {"api": {}}), NO_COMPOSE),
    ("strict-form", (PLACES[0], PLACES[1], {"api": {PROBE: "${PROBE_KEY:?ключ}"}}), NO_COMPOSE),
]


@pytest.mark.parametrize(
    ("places", "gap"), [case[1:] for case in GAP_SPOILS], ids=[case[0] for case in GAP_SPOILS]
)
def test_a930_spoiled_place_is_named_with_the_key(places: tuple[typing.Any, ...], gap: str) -> None:
    """A930: годные места — без замечаний (держится до кода); порча одного места — одна причина с
    именем ключа и местом, без значения."""
    assert key_gaps([PROBE], *PLACES) == []
    assert key_gaps([PROBE], *places) == [gap]


COMPOSE = dbtools.ROOT / "docker-compose.dev.yml"


def test_a13_dev_redis_is_the_compose_one_on_6462_with_the_stand_password() -> None:
    """A13, Ч1.14а1: Redis разработки по умолчанию — из docker-compose.dev.yml на 6462 с публичным
    паролем стенда: умолчание и стенд — один и тот же Redis."""
    expected = "redis://:" + redistools.PASSWORD + "@127.0.0.1:6462/0"
    assert config.StorageSettings().redis_url.get_secret_value() == expected
    assert '"127.0.0.1:6462:6379"' in COMPOSE.read_text(encoding="utf-8")


def test_a13_dev_database_is_the_compose_one_on_5462() -> None:
    """A13: база разработки по умолчанию — из docker-compose.dev.yml на 5462, стек назван явно."""
    compose = COMPOSE.read_text(encoding="utf-8")
    assert "@localhost:5462/" in config.StorageSettings().database_url.get_secret_value()
    assert '"127.0.0.1:5462:5432"' in compose
    assert re.search(r"(?m)^name: ai-geo-audit-dev$", compose)


def test_a1062_speed_key_comes_only_to_the_worker_and_may_be_blank() -> None:
    """A1062: в основном файле compose ключ замера скорости — только у worker и пустой
    подстановкой: без ключа в файле сервера команды compose не падают."""
    name = "PAGESPEED_API_KEY"
    found = {service: env[name] for service, env in compose_environment().items() if name in env}
    assert found == {"worker": f"${{{name}:-}}"}
