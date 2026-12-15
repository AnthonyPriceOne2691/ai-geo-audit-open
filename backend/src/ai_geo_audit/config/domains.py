"""Домены настроек. Имя переменной окружения стоит у поля в `validation_alias`: по нему
поле ищут в `.env.example` и в отказах проверки старта.
"""

from __future__ import annotations

import ipaddress
import unicodedata
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator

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
