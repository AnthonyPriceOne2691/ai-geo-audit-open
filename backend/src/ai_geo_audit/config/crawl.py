"""Домен настроек обхода (Часть 4): пределы исходящего запроса, robots.txt и темп, чтение карт
сайта, предел разных `href` страницы. Своим модулем: с ним `domains.py` вышел бы за предел длины
файла, а домен растёт с каждой поставкой Части 4. Имя переменной окружения стоит у поля в
`validation_alias`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Self

import httpx
from pydantic import Field, ValidationInfo, field_validator, model_validator

from ai_geo_audit.config._base import RESPONSE_CAP_MAX, SITEMAP_FILES_MAX, Settings

#: Своё имя робота — знаки имени группы robots.txt (RFC 9309, §2.2.1), до 64.
_BOT_NAME = re.compile(r"[A-Za-z_-]{1,64}")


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
    #: Попыток запроса страницы (Ч4.5): последняя пишет строку по своему исходу.
    page_attempts: int = Field(3, validation_alias="CRAWL_PAGE_ATTEMPTS")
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
    #: Бюджет копий страниц на аудит, МиБ (Ч4.5): сверх него страница — без копии.
    copy_budget_mib: int = Field(1024, validation_alias="CRAWL_COPY_BUDGET_MIB")
    #: Разных текстов `href` страницы (Ч4.3в), ссылок — половина; пусто — не задан.
    page_hrefs_max: str | None = Field(None, validation_alias="CRAWL_PAGE_HREFS_MAX")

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

    @field_validator("robots_attempts", "page_attempts")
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

    @field_validator("copy_budget_mib")
    @classmethod
    def _copy_budget_in_bounds(cls, value: int, info: ValidationInfo) -> int:
        return _copy_budget_checked(value, info.data)

    @field_validator("page_hrefs_max")
    @classmethod
    def _hrefs_valid(cls, value: str | None) -> str | None:
        return _hrefs_checked(value)

    @model_validator(mode="after")
    def _page_not_below_deadline(self) -> Self:
        self.page_seconds = _page_not_below(self.page_seconds, self.deadline_seconds)
        return self


def _cap_checked(value: int) -> int:
    """Потолок ответа — от 64 КиБ до 16 МиБ: верх держит память копии worker (Ч4.1б, К5)."""
    if not 65_536 <= value <= RESPONSE_CAP_MAX:
        raise ValueError(f"от 65536 до {RESPONSE_CAP_MAX} байт, а не {value}")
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
    """Попыток чтения robots.txt и запроса страницы — от 1 до 5."""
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
    low, high = (1, SITEMAP_FILES_MAX) if field == "sitemap_max_files" else (1_000, 500_000)
    if not low <= value <= high:
        raise ValueError(f"от {low} до {high}, а не {value}")
    return value


def _sitemap_seconds_checked(value: float) -> float:
    """Чтение карт целиком — от 10 до 3600 с; `nan` не проходит ни одно сравнение — отказ."""
    if not 10 <= value <= 3600:
        raise ValueError(f"от 10 до 3600 с, а не {_decimal(value)}")
    return value


def _copy_budget_checked(value: int, fields: Mapping[str, object]) -> int:
    """Бюджет копий аудита — от 1 до 102400 МиБ и не меньше потолка ответа, если тот годен: иначе
    без копии осталась бы и первая страница."""
    if not 1 <= value <= 102_400:
        raise ValueError(f"от 1 до 102400 МиБ, а не {value}")
    cap = fields.get("max_response_bytes")
    if isinstance(cap, int) and value * 1024 * 1024 < cap:
        raise ValueError(f"не меньше CRAWL_MAX_RESPONSE_BYTES ({cap} байт), а не {value} МиБ")
    return value


def _hrefs_checked(value: str | None) -> str | None:
    """Пустая строка окружения — не задан, а не отказ; иначе запись годна для `hrefs_max`."""
    if value:
        hrefs_max(value)
    return value or None


def hrefs_max(raw: str) -> int:
    """Предел разных `href` страницы из записи ключа — целое из цифр ASCII не меньше двух: предел
    ссылок — его половина; иначе `ValueError` с причиной без значения."""
    text = raw.strip()
    if not (text.isascii() and text.isdigit()) or int(text) < 2:
        raise ValueError("не целое от двух: предел ссылок — половина ключа")
    return int(text)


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
