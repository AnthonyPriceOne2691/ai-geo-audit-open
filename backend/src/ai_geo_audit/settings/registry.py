"""Реестр ключей и настроек: имя в базе, слово для человека и вид значения (A230).

Новая строка реестра приходит вместе со своим потребителем; таблица реестра в тесте держит
каждую строку поимённо. Слова ключей — названия сервисов, как в требованиях.
"""

from __future__ import annotations

import string
from collections.abc import Callable
from dataclasses import dataclass

from ai_geo_audit import config
from ai_geo_audit.config import audit_params

#: Вид значения ключа: одна строка без пробелов, уходит в заголовок запроса провайдеру.
SINGLE_LINE = "токен"
#: Короче маска журнала значение не прячет (`logs.register_secret`), длиннее — не токен (A225).
KEY_MIN_CHARS = 6
KEY_MAX_BYTES = 512
#: Пробел, табуляция и переводы строки — `\n` и `\r`, как в CRLF (A220): по краям — «уберите»,
#: внутри — отказ. Вертикальная табуляция и перевод страницы — управляющие знаки, как нулевой и
#: `ESC`: их ловит правило видимых знаков.
_BLANKS = frozenset(" \t\n\r")
#: Видимые знаки ASCII — от `!` до `~`: ни нулевого, ни `ESC`, ни `DEL` (слово владельца A225).
_VISIBLE = frozenset(chr(code) for code in range(0x21, 0x7F))


@dataclass(frozen=True, slots=True)
class KeySpec:
    """Ключ внешнего сервиса: имя строки в базе, слово для человека и вид значения."""

    name: str
    word: str
    kind: str


KEYS: tuple[KeySpec, ...] = (
    KeySpec("openai", "OpenAI", SINGLE_LINE),
    KeySpec("anthropic", "Claude", SINGLE_LINE),
    KeySpec("gemini", "Gemini", SINGLE_LINE),
    KeySpec("perplexity", "Perplexity", SINGLE_LINE),
    KeySpec("ahrefs", "Ahrefs", SINGLE_LINE),
    KeySpec("pagespeed", "PageSpeed Insights", SINGLE_LINE),
)
_KEYS = {spec.name: spec for spec in KEYS}


def key(name: str) -> KeySpec | None:
    """Строка реестра ключа по имени; такого ключа нет — None."""
    return _KEYS.get(name)


def key_word(name: str) -> str:
    """Слово ключа для текста отказа; имени нет в реестре — само имя."""
    spec = key(name)
    return spec.word if spec else name


#: Правила значения ключа по порядку — от явного к общему: пробел внутри — «без пробелов», а не
#: «только видимые знаки». Первое нарушенное даёт причину (A225); пустое значение — первым, до
#: взгляда на края.
_KEY_RULES: tuple[tuple[Callable[[str], bool], str], ...] = (
    (lambda value: not value, "пусто"),
    (
        lambda value: value[0] in _BLANKS or value[-1] in _BLANKS,
        "в начале или в конце пробел или перевод строки — уберите",
    ),
    (lambda value: not _BLANKS.isdisjoint(value), "без пробелов и переводов строки"),
    (
        lambda value: not _VISIBLE.issuperset(value),
        "только видимые знаки ASCII: значение уходит в заголовок запроса",
    ),
    (lambda value: len(value) < KEY_MIN_CHARS, "короче 6 знаков — маска журнала его не спрячет"),
    (lambda value: len(value.encode()) > KEY_MAX_BYTES, "длиннее 512 байт"),
)


def key_problem(value: str) -> str | None:
    """Причина отказа значения ключа словами, без значения; годно — None (A225)."""
    return next((reason for broken, reason in _KEY_RULES if broken(value)), None)


#: Пределы обычных настроек: аудитов одновременно — от `PARALLEL_MIN` до предела окружения,
#: пар — до `LOCALES_MAX` (A238).
PARALLEL_MIN = 1
LOCALES_MAX = 300
COUNTRY_NEED = "страна — две латинские буквы ISO 3166-1"
LANGUAGE_NEED = "язык — две латинские буквы ISO 639-1"
PAIRS_NEED = "нужен список пар"
RULE_NEED = "нужны веса всех уровней — целые больше 0 — и доля «Внимания» между 0 и 1, через точку"
_RULE_FIELDS = frozenset({"weights", "middle_share"})
#: Выключатель «Пауза для Юзеров» (Ч3.5а) — логическое значение, умолчание «да» (З.4 (а2)).
FLAG_NEED = "да или нет"
#: Латинские буквы ASCII: проверка — до приведения регистра, иначе `str.upper` делает из `ß`, `ſ`
#: и `ı` латинские буквы.
_LATIN = frozenset(string.ascii_letters)


class Unfit(ValueError):  # noqa: N818 -- причина отказа, а не сбой: её текст уходит в отказ
    """Значение настройки не годится: `need` — что нужно, для отказа записи (A233, A238);
    `found` — что не так со значением в базе (A235). Значения в тексте нет."""

    def __init__(self, need: str, found: str | None = None) -> None:
        super().__init__(need)
        self.need = need
        self.found = found or need


@dataclass(frozen=True, slots=True)
class SettingSpec:
    """Обычная настройка: имя в базе, слово для человека, умолчание и проверка значения —
    приведённое значение или `Unfit`. Умолчание — вызов: его значение может прийти из окружения
    процесса в момент чтения."""

    name: str
    word: str
    default: Callable[[], object]
    fit: Callable[[object], object]


def _parallel_default() -> object:
    """Умолчание аудитов одновременно — из окружения процесса в момент чтения."""
    return config.need(config.audit, "parallel_default")


def _parallel_need(high: int) -> str:
    return f"целое от {PARALLEL_MIN} до {high}"


def _parallel(value: object) -> int:
    """Целое от `PARALLEL_MIN` до предела окружения, прочитанного в момент проверки:
    логическое «да» — не 1, строка из цифр — не число (A233)."""
    high = config.need(config.audit, "parallel_max")
    if isinstance(value, bool) or not isinstance(value, int):
        raise Unfit(_parallel_need(high), "не целое")
    if not PARALLEL_MIN <= value <= high:
        raise Unfit(_parallel_need(high), f"вне {PARALLEL_MIN}–{high}")
    return value


def _code(code: object, case: Callable[[str], str], need: str) -> str:
    """Код ISO — ровно две латинские буквы ASCII; регистр приводится после проверки."""
    if not isinstance(code, str) or len(code) != 2 or not _LATIN.issuperset(code):
        raise Unfit(need)
    return case(code)


def _locales(value: object) -> list[list[str]]:
    """Список пар «страна — язык»: страна заглавными, язык строчными; повтор пары после
    приведения — отказ, не больше 300 пар (A238)."""
    if not isinstance(value, list):
        raise Unfit(PAIRS_NEED)
    if len(value) > LOCALES_MAX:
        raise Unfit(f"не больше {LOCALES_MAX} пар")
    pairs: list[list[str]] = []
    seen: set[tuple[str, str]] = set()
    for pair in value:
        if not isinstance(pair, list) or len(pair) != 2:
            raise Unfit(PAIRS_NEED)
        country = _code(pair[0], str.upper, COUNTRY_NEED)
        language = _code(pair[1], str.lower, LANGUAGE_NEED)
        if (country, language) in seen:
            raise Unfit("пара повторяется")
        seen.add((country, language))
        pairs.append([country, language])
    return pairs


def _score_rule_default() -> object:
    """Правило оценки версии 0 — веса уровней и доля «Внимания» из окружения процесса в момент
    чтения."""
    return {
        "weights": config.need(config.audit, "score_weights"),
        "middle_share": config.need(config.audit, "score_middle_share"),
    }


def _score_rule(value: object) -> dict[str, object]:
    """Правило оценки — объект из двух полей: веса всех уровней важности (целые больше нуля) и доля
    «Внимания» записью «0.ddd» строго между нулём и единицей."""
    if not isinstance(value, dict) or set(value) != _RULE_FIELDS:
        raise Unfit(RULE_NEED)
    share = value["middle_share"]
    try:
        weights = audit_params.weights_of(value["weights"])
        if not isinstance(share, str):
            raise ValueError(audit_params.NOT_SHARE)
        middle = audit_params.middle_share(share)
    except ValueError as unfit:
        raise Unfit(RULE_NEED, str(unfit)) from None
    return {"weights": weights, "middle_share": middle}


def _on() -> object:
    """Умолчание выключателя — включён."""
    return True


def _flag(value: object) -> bool:
    """Только логическое «да» или «нет»: 1 и строка `"false"` — не логические (A1770)."""
    if not isinstance(value, bool):
        raise Unfit(FLAG_NEED)
    return value


SETTINGS: tuple[SettingSpec, ...] = (
    SettingSpec("audits_parallel", "Аудитов одновременно", _parallel_default, _parallel),
    SettingSpec("audit_locales", "Страны и языки аудита", list, _locales),
    SettingSpec("score_rule", "Правило оценки", _score_rule_default, _score_rule),
    SettingSpec("user_pause", "Пауза для Юзеров", _on, _flag),
)
_SETTINGS = {spec.name: spec for spec in SETTINGS}


def default_of(spec: SettingSpec) -> object:
    """Умолчание строки реестра в момент чтения — один помощник у чтения и у записи: вызов
    без него дал бы `json.dumps` функции на первой записи в пустую базу."""
    return spec.default()


def setting(name: str) -> SettingSpec | None:
    """Строка реестра настройки по имени; такой настройки нет — None."""
    return _SETTINGS.get(name)
