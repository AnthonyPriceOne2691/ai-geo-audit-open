"""Домены настроек. Имя переменной окружения стоит у поля в `validation_alias`: по нему
поле ищут в `.env.example` и в отказах проверки старта.
"""

from __future__ import annotations

import ipaddress
import re
import unicodedata
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, Self

import httpx
from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator

from ai_geo_audit.config._base import Settings

#: База и Redis разработки из docker compose: 5462 и 6462, пароли стенда публичны. В бою проверка
#: старта требует `DATABASE_URL` и `REDIS_URL` явно.
# pragma: allowlist nextline secret
_DEV_DATABASE_URL = "postgresql+asyncpg://audit:audit@localhost:5462/audit"
# pragma: allowlist nextline secret
_DEV_REDIS_URL = "redis://:audit-dev-redis@127.0.0.1:6462/0"
Level = Literal["DEBUG", "INFO", "WARNING", "ERROR"]
#: Самая широкая сеть доверенных прокси по версии адреса: шире — это уже чужие машины.
_WIDEST_PROXY_NET = {4: 16, 6: 64}
#: Слово под контекст правила нового пароля — от стольких букв или цифр (`letters`), короче — не
#: сверяется (A139, «гор»). Порог и счёт букв — одни на правило (`access/password_rule.py`) и на
#: имя сервиса: его правило сверяет всегда, поэтому имя короче настройки не собирают. Живут здесь:
#: `access` стоит на `config`, обратного нет.
MIN_WORD = 4
#: Своё имя робота — знаки имени группы robots.txt (RFC 9309, §2.2.1), до 64.
_BOT_NAME = re.compile(r"[A-Za-z_-]{1,64}")


class AppSettings(Settings):
    """Режим. `prod` включает строгую проверку старта, `dev` работает из коробки. Имя сервиса —
    от `MIN_WORD` букв или цифр: его сверяет правило нового пароля."""

    env: Literal["dev", "test", "prod"] = Field("dev", validation_alias="APP_ENV")
    service_name: str = Field("ai-geo-audit", validation_alias="SERVICE_NAME")

    @field_validator("service_name")
    @classmethod
    def _service_name_long_enough(cls, value: str) -> str:
        return _service_name_checked(value)


def letters(s: str) -> str:
    """Буквы и цифры строки после NFC, в нижнем регистре: пробелы любого вида, знаки препинания,
    невидимые знаки и метки, которые NFC не склеил, убраны (`isalnum`). Так считают слово правило
    нового пароля (A139) и проверка имени сервиса."""
    return "".join(ch for ch in unicodedata.normalize("NFC", s).lower() if ch.isalnum())


def _service_name_checked(value: str) -> str:
    """Имя сервиса — от `MIN_WORD` букв или цифр (`letters`): короче его не сверит правило нового
    пароля, а сверять его велено всегда (ASVS 6.2.11). Тело — вне декоратора: функцию с
    декоратором mutmut 3.8.1 не портит."""
    count = len(letters(value))
    if count < MIN_WORD:
        raise ValueError(
            f"имя сервиса — от {MIN_WORD} букв или цифр, а в этом {count}: короче его не сверит "
            "правило нового пароля"
        )
    return value


class StorageSettings(Settings):
    """Postgres и Redis. В адресах пароли, поэтому оба адреса — секреты."""

    database_url: SecretStr = Field(SecretStr(_DEV_DATABASE_URL), validation_alias="DATABASE_URL")
    redis_url: SecretStr = Field(SecretStr(_DEV_REDIS_URL), validation_alias="REDIS_URL")
    echo_sql: bool = Field(False, validation_alias="DB_ECHO_SQL")
    pool_size: int = Field(5, ge=1, le=50, validation_alias="DB_POOL_SIZE")
    max_overflow: int = Field(5, ge=0, le=50, validation_alias="DB_MAX_OVERFLOW")
    #: Пул задачи воркера: у каждой задачи свой движок, поэтому пул малый.
    task_pool_size: int = Field(2, ge=1, le=10, validation_alias="DB_TASK_POOL_SIZE")
    #: Сколько второй `migrate` ждёт замка первого. Умолчание боевое: тест укорачивает его сам.
    migration_lock_wait_seconds: int = Field(120, validation_alias="MIGRATION_LOCK_WAIT_SECONDS")

    @field_validator("migration_lock_wait_seconds")
    @classmethod
    def _lock_wait_in_bounds(cls, value: int) -> int:
        return _lock_wait_checked(value)


def _lock_wait_checked(value: int) -> int:
    """Предел ожидания замка миграций. Тела проверок полей — вне декораторов: функцию с декоратором
    mutmut 3.8.1 не портит (проба 14 Ч4.1а)."""
    if not 1 <= value <= 3600:
        raise ValueError(f"предел ожидания замка миграций — от 1 до 3600 с (час), а не {value}")
    return value


class AccessSettings(Settings):
    """Вход: подпись пропусков, её алгоритм, срок входа и простой. Алгоритм читают и выдача, и
    чтение пропуска (`access/passes.py`, A149); простой — выдача, продление и чтение (A151)."""

    jwt_secret: SecretStr = Field(SecretStr(""), validation_alias="JWT_SECRET")
    jwt_algorithm: str = Field("HS256", validation_alias="JWT_ALGORITHM")
    jwt_ttl_hours: int = Field(12, validation_alias="JWT_TTL_HOURS")
    session_idle_minutes: int = Field(60, validation_alias="SESSION_IDLE_MINUTES")

    @field_validator("jwt_algorithm")
    @classmethod
    def _algorithm_allowed(cls, value: str) -> str:
        return _algorithm_checked(value)

    @field_validator("jwt_ttl_hours")
    @classmethod
    def _term_in_bounds(cls, value: int) -> int:
        return _term_checked(value)

    @field_validator("session_idle_minutes")
    @classmethod
    def _idle_in_bounds(cls, value: int) -> int:
        return _idle_checked(value)

    @model_validator(mode="after")
    def _idle_within_term(self) -> Self:
        _idle_not_beyond_term(self.session_idle_minutes, self.jwt_ttl_hours)
        return self


def _algorithm_checked(value: str) -> str:
    """Алгоритм подписи пропусков — только HS256: другой ключ и другие проверки длины — другая
    поставка."""
    if value != "HS256":
        raise ValueError(f"алгоритм подписи пропусков — только HS256, а не {value}")
    return value


def _term_checked(value: int) -> int:
    """Срок входа — от 1 до 24 ч: неделя с одним входом — пропуск украденного устройства на
    неделю (A154)."""
    if not 1 <= value <= 24:
        raise ValueError(f"срок входа — от 1 до 24 ч, а не {value}")
    return value


def _idle_checked(value: int) -> int:
    """Простой — от 5 до 1440 мин (сутки, A154)."""
    if not 5 <= value <= 1440:
        raise ValueError(f"простой — от 5 до 1440 мин, а не {value}")
    return value


def _idle_not_beyond_term(idle_minutes: int, term_hours: int) -> None:
    """Простой не дольше срока входа — проверкой модели после всех полей, а не умолчанием по
    соседнему полю: умолчание своей проверкой не судится (L320). Отказ называет обе настройки:
    править можно любую."""
    if idle_minutes > term_hours * 60:
        raise ValueError(
            f"простой дольше срока входа: SESSION_IDLE_MINUTES={idle_minutes} мин, "
            f"JWT_TTL_HOURS={term_hours} ч"
        )


class KeySettings(Settings):
    """Путь к мастер-ключу, которым шифруются ключи внешних сервисов в базе. Файл
    монтируется только в api и воркер — не в базе и не в бэкапе.
    """

    master_key_file: str = Field("", validation_alias="KEYS_MASTER_KEY_FILE")


class WorkerSettings(Settings):
    """Воркер очереди (с8): файл имени rq этой жизни процесса — его пишет вход воркера до `work()`,
    читает команда здоровья. Умолчание — в tmpfs `/tmp` контейнера worker: после перезапуска файла
    нет, пока вход не запишет новое имя."""

    name_file: Path = Field(
        Path("/tmp/rq-worker-name"),  # noqa: S108 -- tmpfs контейнера worker, а не /tmp машины
        validation_alias="WORKER_NAME_FILE",
    )


class AlertSettings(Settings):
    """Пара бота тревог Telegram (A192), в бою обязательна у api; доставку делает хост
    (Ч1.14а2). Токен — секрет по типу. Номер чата — строка: негодное значение называет проверка
    старта, а не импорт конфига, у которого в тексте ошибки было бы само значение."""

    bot_token: SecretStr = Field(SecretStr(""), validation_alias="ALERT_TELEGRAM_BOT_TOKEN")
    chat_id: str = Field("", validation_alias="ALERT_TELEGRAM_CHAT_ID")


class LogSettings(Settings):
    """Как сервис пишет о себе: `json` — для боя, `text` — для терминала."""

    format: Literal["text", "json"] = Field("text", validation_alias="LOG_FORMAT")
    level: Level = Field("INFO", validation_alias="LOG_LEVEL")


def _proxy_problem(element: str) -> str | None:
    """Причина отказа элемента `API_TRUSTED_PROXIES`; годный элемент — None."""
    if not element:
        return "пустой элемент — назовите адреса прокси через запятую"
    if element == "*":
        return "`*` нельзя: назовите адреса прокси"
    # Адрес — сеть /32 или /128: отдельная проверка адреса ничего не меняла (decisions, срез 4).
    try:
        network = ipaddress.ip_network(element)
    except ValueError:
        return f"«{element}» — не адрес и не сеть"
    if network.prefixlen < _WIDEST_PROXY_NET[network.version]:
        return f"«{element}» — сеть шире /16 для IPv4 и шире /64 для IPv6 нельзя"
    return None


class ApiSettings(Settings):
    """Вход API: адрес и порт процесса `api`; доверенные прокси — чьему заголовку с адресом
    клиента верит uvicorn. Поле — строка со своим разбором, а не список: список из окружения
    pydantic-settings разобрал бы как JSON. Список отдаёт свойство."""

    host: str = Field("127.0.0.1", validation_alias="API_HOST")
    port: int = Field(8107, ge=1, le=65535, validation_alias="API_PORT")
    trusted_proxies_text: str = Field("127.0.0.1", validation_alias="API_TRUSTED_PROXIES")

    @field_validator("trusted_proxies_text")
    @classmethod
    def _trusted_proxies_are_narrow(cls, value: str) -> str:
        return _narrow_proxies(value)

    @property
    def trusted_proxies(self) -> list[str]:
        """Адреса и сети прокси списком — так их ждёт uvicorn."""
        return _proxy_list(self.trusted_proxies_text)


def _narrow_proxies(value: str) -> str:
    """Каждый элемент `API_TRUSTED_PROXIES` годен, иначе отказ его причиной."""
    for element in _proxy_list(value):
        if why := _proxy_problem(element):
            raise ValueError(why)
    return value


def _proxy_list(text: str) -> list[str]:
    """Элементы списка прокси через запятую, без пробелов по краям."""
    return [part.strip() for part in text.split(",")]


class CrawlSettings(Settings):
    """Обход: пределы исходящего запроса. Поля приходят со своим потребителем — первые с Ч4.1а
    (`net`); домен заведён заранее, чтобы регистрация в пакете `config` не входила в дифф поставок
    Части 4. Дробь в отказе — с запятой, как в текстах спеки."""

    #: Потолок ответа по распакованным байтам: больше — обрезка с отметкой `guard_truncated`.
    max_response_bytes: int = Field(10_485_760, validation_alias="CRAWL_MAX_RESPONSE_BYTES")
    #: Предел одной операции httpx: соединение, чтение, запись, пул.
    timeout_seconds: float = Field(15, validation_alias="CRAWL_TIMEOUT_SECONDS")
    #: Предел ответа целиком: проверка, соединение, заголовки и тело одного шага.
    deadline_seconds: float = Field(30, validation_alias="CRAWL_DEADLINE_SECONDS")
    #: Перенаправлений в цепочке одного адреса.
    max_redirects: int = Field(10, validation_alias="CRAWL_MAX_REDIRECTS")
    #: Своё имя (Ч4.2, по вопросу 7) — в `User-Agent` и в robots.txt.
    bot_name: str = Field("AIGeoAuditBot", validation_alias="CRAWL_BOT_NAME")
    #: Страница о роботе в `User-Agent`: пусто или `https://` с хостом.
    bot_info_url: str = Field("", validation_alias="CRAWL_BOT_INFO_URL")
    #: Попыток чтения robots.txt.
    robots_attempts: int = Field(3, validation_alias="CRAWL_ROBOTS_ATTEMPTS")
    #: Шаг паузы между попытками: пауза — шаг × номер попытки.
    robots_retry_seconds: float = Field(2, validation_alias="CRAWL_ROBOTS_RETRY_SECONDS")
    #: Пауза между страницами сайта в срочном режиме.
    urgent_pause_seconds: float = Field(0.25, validation_alias="CRAWL_URGENT_PAUSE_SECONDS")
    #: Пауза в экономном режиме; пусто — не задана, значение даёт окружение.
    economy_pause_seconds: float | None = Field(
        None, validation_alias="CRAWL_ECONOMY_PAUSE_SECONDS"
    )
    #: Потолок `Crawl-delay` и замедления.
    max_delay_seconds: float = Field(10, validation_alias="CRAWL_MAX_DELAY_SECONDS")
    #: Адрес целиком со всеми перенаправлениями: по умолчанию — 60 с, не меньше предела ответа.
    page_seconds: float = Field(60, validate_default=False, validation_alias="CRAWL_PAGE_SECONDS")
    #: Потолок файлов карты за одно чтение, с попытками без ответа (Ч4.3б).
    sitemap_max_files: int = Field(256, validation_alias="CRAWL_SITEMAP_MAX_FILES")
    #: Адресов страниц за одно чтение карт (Ч4.3б).
    sitemap_max_urls: int = Field(50_000, validation_alias="CRAWL_SITEMAP_MAX_URLS")
    #: Чтение карт целиком (Ч4.3б).
    sitemap_seconds: float = Field(300, validation_alias="CRAWL_SITEMAP_SECONDS")

    @field_validator("max_response_bytes")
    @classmethod
    def _cap_in_bounds(cls, value: int) -> int:
        return _cap_checked(value)

    @field_validator("timeout_seconds")
    @classmethod
    def _timeout_in_bounds(cls, value: float) -> float:
        return _timeout_checked(value)

    @field_validator("deadline_seconds")
    @classmethod
    def _deadline_in_bounds(cls, value: float, info: ValidationInfo) -> float:
        return _deadline_checked(value, info.data)

    @field_validator("max_redirects")
    @classmethod
    def _redirects_in_bounds(cls, value: int) -> int:
        return _redirects_checked(value)

    @field_validator("bot_name")
    @classmethod
    def _bot_name_in_bounds(cls, value: str) -> str:
        return _bot_name_checked(value)

    @field_validator("bot_info_url")
    @classmethod
    def _bot_info_url_is_https(cls, value: str) -> str:
        return _bot_info_url_checked(value)

    @field_validator("robots_attempts")
    @classmethod
    def _attempts_in_bounds(cls, value: int) -> int:
        return _attempts_checked(value)

    @field_validator("robots_retry_seconds")
    @classmethod
    def _retry_in_bounds(cls, value: float) -> float:
        return _retry_checked(value)

    @field_validator("urgent_pause_seconds")
    @classmethod
    def _urgent_in_bounds(cls, value: float) -> float:
        return _urgent_checked(value)

    @field_validator("economy_pause_seconds", mode="before")
    @classmethod
    def _economy_empty_is_unset(cls, value: object) -> object:
        """Пустая строка окружения — пауза не задана, а не отказ разбора числа."""
        return None if value == "" else value

    @field_validator("economy_pause_seconds")
    @classmethod
    def _economy_in_bounds(cls, value: float | None, info: ValidationInfo) -> float | None:
        return None if value is None else _economy_checked(value, info.data)

    @field_validator("max_delay_seconds")
    @classmethod
    def _max_delay_in_bounds(cls, value: float, info: ValidationInfo) -> float:
        return _max_delay_checked(value, info.data)

    @field_validator("page_seconds")
    @classmethod
    def _page_in_bounds(cls, value: float, info: ValidationInfo) -> float:
        return _page_checked(value, info.data)

    @field_validator("sitemap_max_files", "sitemap_max_urls")
    @classmethod
    def _sitemap_counts_in_bounds(cls, value: int, info: ValidationInfo) -> int:
        return _sitemap_count_checked(value, info.field_name)

    @field_validator("sitemap_seconds")
    @classmethod
    def _sitemap_seconds_in_bounds(cls, value: float) -> float:
        return _sitemap_seconds_checked(value)

    @model_validator(mode="after")
    def _page_not_below_deadline(self) -> Self:
        self.page_seconds = _page_not_below(self.page_seconds, self.deadline_seconds)
        return self


def _cap_checked(value: int) -> int:
    """Потолок ответа — от 64 КБ до 100 МБ."""
    if not 65_536 <= value <= 104_857_600:
        raise ValueError(f"от 65536 до 104857600 байт, а не {value}")
    return value


def _timeout_checked(value: float) -> float:
    """Предел одной операции — от 1 до 120 с."""
    if not 1 <= value <= 120:
        raise ValueError(f"от 1 до 120 с, а не {_decimal(value)}")
    return value


def _deadline_checked(value: float, fields: Mapping[str, object]) -> float:
    """Предел ответа целиком — от 1 до 600 с и не меньше предела операции, если тот годен."""
    if not 1 <= value <= 600:
        raise ValueError(f"от 1 до 600 с, а не {_decimal(value)}")
    timeout = fields.get("timeout_seconds")
    if isinstance(timeout, float | int) and value < timeout:
        raise ValueError(
            f"не меньше CRAWL_TIMEOUT_SECONDS ({_decimal(timeout)}), а не {_decimal(value)}"
        )
    return value


def _redirects_checked(value: int) -> int:
    """Перенаправлений в цепочке — от 1 до 20."""
    if not 1 <= value <= 20:
        raise ValueError(f"от 1 до 20, а не {value}")
    return value


def _bot_name_checked(value: str) -> str:
    """Своё имя — 1–64 знака `A–Z`, `a–z`, `_`, `-`: такое имя группа robots.txt может назвать
    (RFC 9309, §2.2.1)."""
    if _BOT_NAME.fullmatch(value) is None:
        raise ValueError(f"1–64 знака A–Z, a–z, _, -, а не «{value}»")
    return value


def _bot_info_url_checked(value: str) -> str:
    """Страница о роботе — пусто или `https://` с хостом; адрес уходит в `User-Agent`, поэтому
    управляющий знак в нём — тоже отказ (его не берёт `httpx.URL`)."""
    if value and not _is_https_page(value):
        raise ValueError(f"пусто или https:// с хостом, а не «{value}»")
    return value


def _is_https_page(value: str) -> bool:
    """Адрес `https://` с хостом, который разбирает httpx."""
    try:
        url = httpx.URL(value)
    except httpx.InvalidURL:
        return False
    return url.scheme == "https" and bool(url.host)


def _attempts_checked(value: int) -> int:
    """Попыток чтения robots.txt — от 1 до 5."""
    if not 1 <= value <= 5:
        raise ValueError(f"от 1 до 5, а не {value}")
    return value


def _retry_checked(value: float) -> float:
    """Шаг паузы повтора — от 0,1 до 30 с; `nan` не проходит ни одно сравнение — отказ."""
    if not 0.1 <= value <= 30:
        raise ValueError(f"от 0,1 до 30 с, а не {_decimal(value)}")
    return value


def _urgent_checked(value: float) -> float:
    """Пауза срочного режима — от 0,05 до 5 с."""
    if not 0.05 <= value <= 5:
        raise ValueError(f"от 0,05 до 5 с, а не {_decimal(value)}")
    return value


def _economy_checked(value: float, fields: Mapping[str, object]) -> float:
    """Пауза экономного режима — до 30 с и не меньше срочной, если та годна: свой нижний край
    совпал бы с перекрёстной проверкой ([М]8)."""
    if not value <= 30:
        raise ValueError(f"до 30 с, а не {_decimal(value)}")
    return _not_below(value, fields, "urgent_pause_seconds", "CRAWL_URGENT_PAUSE_SECONDS")


def _max_delay_checked(value: float, fields: Mapping[str, object]) -> float:
    """Потолок `Crawl-delay` и замедления — от 1 до 60 с и не меньше экономной паузы, если та
    годна."""
    if not 1 <= value <= 60:
        raise ValueError(f"от 1 до 60 с, а не {_decimal(value)}")
    return _not_below(value, fields, "economy_pause_seconds", "CRAWL_ECONOMY_PAUSE_SECONDS")


def _page_checked(value: float, fields: Mapping[str, object]) -> float:
    """Адрес целиком — до 600 с и не меньше предела ответа, если тот годен ([М]8)."""
    if not value <= 600:
        raise ValueError(f"до 600 с, а не {_decimal(value)}")
    return _not_below(value, fields, "deadline_seconds", "CRAWL_DEADLINE_SECONDS")


def _page_not_below(page: float, deadline: float) -> float:
    """Предел адреса — не меньше предела ответа: заданный проверила своя проверка, а умолчание 60 с
    поднимается до предела ответа. С постоянными 60 с подписанный A431 Ч4.1а («ответ 600») не
    загрузился бы, а настройки Ч4.1а загружаются при любом значении своих диапазонов (A448)."""
    return max(page, deadline)


def _sitemap_count_checked(value: int, field: str | None) -> int:
    """Файлов карты за чтение и адресов страниц — каждое в своих краях (по имени поля)."""
    low, high = (1, 1024) if field == "sitemap_max_files" else (1_000, 500_000)
    if not low <= value <= high:
        raise ValueError(f"от {low} до {high}, а не {value}")
    return value


def _sitemap_seconds_checked(value: float) -> float:
    """Чтение карт целиком — от 10 до 3600 с; `nan` не проходит ни одно сравнение — отказ."""
    if not 10 <= value <= 3600:
        raise ValueError(f"от 10 до 3600 с, а не {_decimal(value)}")
    return value


def _not_below(value: float, fields: Mapping[str, object], field: str, name: str) -> float:
    """Перекрёстный край: не меньше годного значения поля `field` (переменная `name`); негодного
    поля в `fields` нет — отказ назовёт его своя проверка."""
    floor = fields.get(field)
    if isinstance(floor, float) and value < floor:
        raise ValueError(f"не меньше {name} ({_decimal(floor)}), а не {_decimal(value)}")
    return value


def _decimal(value: float) -> str:
    """Число в отказе: без лишних нулей, дробь — с запятой (`0,5`, `30`)."""
    return f"{value:g}".replace(".", ",")
