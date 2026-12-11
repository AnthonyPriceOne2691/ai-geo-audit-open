"""Правило нового пароля (A134, A137–A139, A163–A165).

Порядок проверок — пусто, длина, кодировка, список, слова; отказ — первая причина по порядку.
Длина — кодовые точки после NFC (NIST SP 800-63B-4, п. 3.1.1.2), от 15 до 256 знаков: «й» с
отдельной краткой — один знак, а метка ударения, которую NFC не склеивает, — свой. До NFC — верх
хеша Ч1.7а1, 1024 точки: NFC сводит в знак не больше четырёх, и вход длиннее — `long` и после NFC,
поэтому NFC его не видит. Список частых и утёкших сверяется той же `clean()`, что строила список
(Ч1.7а2): NFC, нижний регистр, без пробелов по краям, — пароль из списка с пробелом по краю тоже
«частый», это строже спеки; по умолчанию — список пакета (`load()`). Слова под контекст (ASVS
6.2.11): имя сервиса из настроек — всегда, и берётся оно при вызове, а не при импорте; короче
`MIN_WORD` букв или цифр настройки его не соберут. Почту (часть до «@») и другие слова учётки
передаёт вызывающий. Из пароля и слова убираются все знаки, кроме букв и цифр (`isalnum`):
пробелы любого вида, знаки препинания, невидимые знаки и метки, которые NFC не склеил; всё — в
нижнем регистре после NFC, длина слова — в буквах и цифрах; слово от `MIN_WORD` знаков внутри
пароля — отказ. Порог и счёт букв (`letters`) — из `config`, одни с проверкой имени сервиса.
Строка вместо набора в `context` или `words` — `TypeError` первой проверкой, до `empty`. Отказ —
`WeakPasswordError` с причиной и фразой спеки: ни пароля, ни слова учётки в тексте нет. Хеш и
сверка — `passwords.py` Ч1.7а1: правило зовут до хеша.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable

from ai_geo_audit import config
from ai_geo_audit.access import passwords
from ai_geo_audit.access.password_list import load
from ai_geo_audit.access.password_list_rules import clean

# Слово контекста короче `MIN_WORD` букв или цифр (`letters`) не сверяется (A139, «гор»); порог и
# счёт букв — одни с проверкой имени сервиса в настройках, поэтому живут в `config`.
from ai_geo_audit.config.domains import MIN_WORD, letters

#: Низ длины нового пароля — знаков после NFC (A134); верх — `passwords.MAX_CHARS` (A163).
MIN_CHARS = 15
#: Фразы отказа по причинам (спека, «Обозначения»): `empty`, `long` и `encoding` — те же, что у
#: хеша Ч1.7а1; `short`, `common` и `context` — правила.
PHRASES = {
    **passwords.PHRASES,
    "short": (
        "Пароль короче 15 знаков. Длина надёжнее сложности: возьмите три-четыре случайных слова "
        "подряд"
    ),
    "common": (
        "Этот пароль есть в списке частых и утёкших — его подбирают первым. Возьмите три-четыре "
        "случайных слова подряд"
    ),
    "context": "В пароле имя сервиса или слова учётки — возьмите другой",
}


class WeakPasswordError(passwords.WeakPasswordError):
    """Новый пароль не годится: причина `reason` и фраза правила; пароля и слов учётки в тексте нет.

    Наследник отказа хеша Ч1.7а1: кто ловит его, ловит и отказ правила. Фраза — из словаря правила:
    у хеша фраз `short`, `common` и `context` нет, поэтому его конструктор здесь не зовётся.
    """

    def __init__(self, reason: str) -> None:
        ValueError.__init__(self, PHRASES[reason])
        self.reason = reason


def check_new_password(
    p: str, *, context: Iterable[str] = (), words: Collection[str] | None = None
) -> None:
    """Новый пароль `p` по правилу: годен — `None`, нет — `WeakPasswordError` первой причины.

    `context` — слова учётки от вызывающего, имя сервиса правило добавляет само; `words` — строки
    списка частых и утёкших в виде `clean()`: NFC, нижний регистр, без пробелов по краям; `None` —
    список пакета (A165). Строка вместо набора в любом из двух — `TypeError`: строка — тоже набор
    строк для mypy, а правило разобрало бы `context` на одиночные знаки и молча не сверило, а в
    `words` искало бы пароль подстрокой.
    """
    if isinstance(context, str):
        raise TypeError(
            "context — набор слов, а не одна строка: строку правило разобрало бы на одиночные знаки"
        )
    if isinstance(words, str):
        raise TypeError(
            "words — набор паролей, а не одна строка: в строке пароль искался бы подстрокой"
        )
    if not p:
        raise WeakPasswordError(reason="empty")
    if len(p) > passwords.MAX_POINTS:
        raise WeakPasswordError(reason="long")
    n = passwords.normalize(p)
    if len(n) < MIN_CHARS:
        raise WeakPasswordError(reason="short")
    if len(n) > passwords.MAX_CHARS:
        raise WeakPasswordError(reason="long")
    if not _encodes(n):
        raise WeakPasswordError(reason="encoding")
    if clean(p) in (load() if words is None else words):
        raise WeakPasswordError(reason="common")
    if _names_context(n, [config.app.service_name, *context]):
        raise WeakPasswordError(reason="context")


def _encodes(n: str) -> bool:
    """Пароль кодируется в UTF-8 — кодек `str.encode` по умолчанию; с одиноким суррогатом — нет
    (A164). Исключение кодека несёт пароль целиком, поэтому наружу оно не выходит."""
    try:
        n.encode()
    except UnicodeEncodeError:
        return False
    return True


def _names_context(n: str, words: Iterable[str]) -> bool:
    """В пароле `n` — слово контекста не короче `MIN_WORD` букв или цифр; буквы пароля и слов —
    `letters` из `config` (A139)."""
    inside = letters(n)
    return any(len(w) >= MIN_WORD and w in inside for w in map(letters, words))
