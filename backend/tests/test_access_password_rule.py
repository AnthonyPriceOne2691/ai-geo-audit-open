"""Правило нового пароля (A134, A137–A139, A163–A165).

Без базы и без сети. Список — тестовый `T`, у A165 — список пакета. Имя сервиса — из настроек:
фикстура ставит `ai-geo-audit`, как в `.env.example`, чтобы строки A139 не зависели от окружения.
Знаки, которых на глаз не различить, — через `chr`: краткая, метка ударения, лигатура, суррогат,
пробелы и невидимые знаки (L128); длины в знаках, точках и байтах сверяет `test_samples`. Фразы
отказа — литералами спеки, а не словарём модуля: правка фразы в коде видна тестам.
"""

from __future__ import annotations

import gzip
import unicodedata
from collections.abc import Collection, Iterable
from importlib.resources import files

import pytest

from ai_geo_audit import config
from ai_geo_audit.access import password_rule, passwords
from ai_geo_audit.access.password_rule import WeakPasswordError, check_new_password

#: `P` — «сосна-река-гора-ветер», 21 знак.
P = "сосна-река-гора-ветер"
#: `Q15` — 15 латинских букв; `Q14` — те же без последней.
Q15 = "kqzwvbnmxjplrty"
Q14 = Q15[:-1]
#: `К15` — 15 кириллических букв, 30 байт; `К14` — без последней буквы.
K15 = "щзхжлдорпавыфяц"
K14 = K15[:-1]
#: `К256` — 256 кириллических букв, 512 байт; строка из 257 знаков — на букву длиннее.
K256 = (K15 * 18)[:256]
S257 = K256 + "щ"
BREVE = chr(0x306)
ACUTE = chr(0x301)
#: `Й14` и `Й15` «с краткой» — «й» буквой «и» и отдельной краткой: на одну точку больше.
Y14_BREVE = "жи" + BREVE + "влмнопрстуфх"
Y15_BREVE = "жи" + BREVE + "влмнопрстуфхц"
#: `М8` — после каждой буквы метка ударения: 8 видимых букв, 16 точек, 24 байта; NFC не склеивает.
M8 = "".join(ch + ACUTE for ch in "bdfhjqvx")
#: Тестовый список `T` и строка `L` из него.
L = "qwertyuiopasdfgh"
T = frozenset({L, "zxcvbnm123456789"})
#: 20 знаков с одиноким суррогатом (A164).
SURROGATE = "сосна-река-" + chr(0xD800) + "-гора-ве"
#: Знак U+1F85 в NFD — четыре точки: 256 знаков — 1024 точки, верх хеша Ч1.7а1 до NFC.
GREEK_NFD = unicodedata.normalize("NFD", chr(0x1F85)) * 256
#: Фразы отказа — спека, «Обозначения».
SPEC_PHRASES = {
    "empty": "Пароль пуст",
    "short": (
        "Пароль короче 15 знаков. Длина надёжнее сложности: возьмите три-четыре случайных слова "
        "подряд"
    ),
    "long": "Пароль длиннее 256 знаков",
    "encoding": "В пароле знак, который нельзя сохранить: наберите пароль заново",
    "common": (
        "Этот пароль есть в списке частых и утёкших — его подбирают первым. Возьмите три-четыре "
        "случайных слова подряд"
    ),
    "context": "В пароле имя сервиса или слова учётки — возьмите другой",
}
#: Тексты `TypeError` на строку вместо набора — целиком: порча текста видна сверке равенством.
CONTEXT_STRING = (
    "context — набор слов, а не одна строка: строку правило разобрало бы на одиночные знаки"
)
WORDS_STRING = "words — набор паролей, а не одна строка: в строке пароль искался бы подстрокой"


@pytest.fixture(autouse=True)
def service_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """Имя сервиса — `ai-geo-audit`, как в `.env.example`: строки A137 и A139 судят по нему."""
    monkeypatch.setattr(config, "app", config.AppSettings(service_name="ai-geo-audit"))


def refused(
    p: str, *, context: Iterable[str] = (), words: Collection[str] | None = None
) -> WeakPasswordError:
    """Отказ правила: исключение с причиной и фразой спеки."""
    with pytest.raises(WeakPasswordError) as caught:
        check_new_password(p, context=context, words=words)
    assert str(caught.value) == SPEC_PHRASES[caught.value.reason]
    return caught.value


def first_package_line() -> str:
    """Первая строка данных файла списка пакета: после строк шапки с `#`."""
    data = files("ai_geo_audit.access").joinpath("data/common-passwords.txt.gz").read_bytes()
    lines = gzip.decompress(data).decode("utf-8").split("\n")
    return next(line for line in lines if line and not line.startswith("#"))


def test_samples() -> None:
    """Обозначения спеки — длины в знаках, точках после NFC и байтах."""
    assert (len(Q15), len(Q14), len(P)) == (15, 14, 21)
    assert (len(K15), len(K15.encode()), len(K14.encode())) == (15, 30, 28)
    assert (len(K256), len(K256.encode()), len(S257)) == (256, 512, 257)
    nfc = [unicodedata.normalize("NFC", s) for s in (Y14_BREVE, Y15_BREVE, M8)]
    assert [len(s) for s in (Y14_BREVE, Y15_BREVE, M8)] == [15, 16, 16]
    assert [len(s) for s in nfc] == [14, 15, 16]
    assert len(M8.encode()) == 24
    assert len(SURROGATE) == 20
    assert (len(GREEK_NFD), len(unicodedata.normalize("NFC", GREEK_NFD))) == (1024, 256)
    assert Q15 not in T


@pytest.mark.parametrize(
    ("password", "reason"),
    [
        pytest.param(Q14, "short", id="Q14"),
        pytest.param(Q15, None, id="Q15"),
        pytest.param(K15, None, id="K15-30-bytes"),
        pytest.param(K14, "short", id="K14-28-bytes"),
        pytest.param(Y14_BREVE, "short", id="Y14-breve-15-points"),
        pytest.param(Y15_BREVE, None, id="Y15-breve-16-points"),
        pytest.param(M8, None, id="M8-16-points"),
    ],
)
def test_length_after_nfc(password: str, reason: str | None) -> None:
    """A134: длина — по кодовым точкам после NFC, а не по байтам и не по видимым буквам: `Q14`,
    `К14` и `Й14` с краткой — `short`; `Q15`, `К15`, `Й15` с краткой и `М8` — годны."""
    if reason is None:
        check_new_password(password, words=T)
    else:
        assert refused(password, words=T).reason == reason


def test_length_before_words() -> None:
    """A137: `aigeoaudit-x1y` — 14 знаков с именем сервиса — `short`: длина сверяется до слов."""
    assert refused("aigeoaudit-x1y", words=T).reason == "short"


def test_empty() -> None:
    """A137: `check_new_password("")` — `empty`."""
    assert refused("", words=T).reason == "empty"


@pytest.mark.parametrize("password", [L, L.upper()], ids=["L", "L-upper"])
def test_common(password: str) -> None:
    """A138: `L` и `L` заглавными со списком `T` — `common`: сверка после NFC и нижнего регистра."""
    assert refused(password, words=T).reason == "common"


@pytest.mark.parametrize("password", [" " + L, L + "\t"], ids=["space-before", "tab-after"])
def test_common_strips_edges(password: str) -> None:
    """Пароль сверяется со списком той же `clean()`, что строила список: NFC, нижний регистр, без
    пробелов по краям, — `L` с пробелом или табуляцией по краю тоже «частый». Строже спеки: строка
    источника с пробелом по краю легла в список без него."""
    assert refused(password, words=T).reason == "common"


def test_not_in_list() -> None:
    """A138: `Q15` со списком `T` — годен."""
    check_new_password(Q15, words=T)


@pytest.mark.parametrize(
    ("password", "word", "reason"),
    [
        pytest.param("сосна-река", "сосна", "short", id="short"),
        pytest.param("сосна" * 60, "сосна", "long", id="long"),
        pytest.param(L, "qwerty", "common", id="common"),
        pytest.param(P, "река", "context", id="context"),
    ],
)
def test_phrase_without_secret(password: str, word: str, reason: str) -> None:
    """A138: текст отказов `short`, `long`, `common`, `context` — без пароля и без слова учётки."""
    error = refused(password, context=(word,), words=T)
    assert error.reason == reason
    assert password not in str(error)
    assert word not in str(error)


@pytest.mark.parametrize(
    ("password", "context", "reason"),
    [
        pytest.param("aigeoaudit-2026-зима", (), "context", id="service-name"),
        pytest.param("AI Geo Audit сосна река", (), "context", id="case-and-spaces"),
        pytest.param("ai_geo_audit-сосна-река", (), "context", id="signs-between-words"),
        pytest.param(P, ("сосна",), "context", id="word-5"),
        pytest.param(P, ("река",), "context", id="word-4"),
        pytest.param(P, ("гор",), None, id="word-3"),
    ],
)
def test_context(password: str, context: tuple[str, ...], reason: str | None) -> None:
    """A139: имя сервиса — всегда, регистр, пробелы и знаки между словами не спасают; слово учётки
    от 4 знаков — `context`, `гор` из трёх — не сверяется."""
    if reason is None:
        check_new_password(password, context=context, words=T)
    else:
        assert refused(password, context=context, words=T).reason == reason


@pytest.mark.parametrize(
    ("password", "reason"),
    [pytest.param(K256, None, id="K256"), pytest.param(S257, "long", id="257")],
)
def test_upper_length(password: str, reason: str | None) -> None:
    """A163: `К256` — годен; 257 знаков — `long`."""
    if reason is None:
        check_new_password(password, words=T)
    else:
        assert refused(password, words=T).reason == reason


def test_points_before_nfc(monkeypatch: pytest.MonkeyPatch) -> None:
    """Верх до NFC — тот же, что у хеша Ч1.7а1: 1025 точек — `long`, и NFC не вызван; 1024 точки —
    256 знаков U+1F85 в NFD — доходят до NFC и годны."""
    seen: list[int] = []
    real = passwords.normalize

    def counted(p: str) -> str:
        seen.append(len(p))
        return real(p)

    monkeypatch.setattr(passwords, "normalize", counted)
    assert refused(GREEK_NFD + "щ", words=T).reason == "long"
    assert seen == []
    check_new_password(GREEK_NFD, words=T)
    assert seen[0] == 1024


def test_encoding() -> None:
    """A164: одинокий суррогат, 20 знаков — `encoding`."""
    assert refused(SURROGATE, words=T).reason == "encoding"


def test_package_list() -> None:
    """A165: первая строка файла, `check_new_password` без `words` — `common`: список пакета."""
    assert refused(first_package_line()).reason == "common"


@pytest.mark.parametrize(
    ("password", "words", "reason"),
    [
        pytest.param("сосна" + chr(0xD800) + "-река", T, "short", id="short-before-encoding"),
        pytest.param(K256[:-1] + chr(0xD800) + "щ", T, "long", id="long-before-encoding"),
        pytest.param(SURROGATE, frozenset({SURROGATE}), "encoding", id="encoding-before-common"),
        pytest.param(
            "aigeoaudit-2026-зима",
            frozenset({"aigeoaudit-2026-зима"}),
            "common",
            id="common-before-context",
        ),
    ],
)
def test_order(password: str, words: frozenset[str], reason: str) -> None:
    """Порядок причин — пусто, длина, кодировка, список, слова: у пароля с двумя изъянами отказ —
    по первому."""
    assert refused(password, words=words).reason == reason


@pytest.mark.parametrize(
    ("context", "words"),
    [
        pytest.param((), frozenset({"film-сосна-река-1"}), id="list"),
        pytest.param(("film",), T, id="context"),
    ],
)
def test_nfc_not_nfkc(context: tuple[str, ...], words: frozenset[str]) -> None:
    """Список и слова учётки сверяются после NFC, а не NFKC: лигатура «fi» (U+FB01) — свой знак, и
    пароль с ней — не строка списка без лигатуры и без слова `film`."""
    check_new_password(chr(0xFB01) + "lm-сосна-река-1", context=context, words=words)


@pytest.mark.parametrize(
    ("context", "words"),
    [
        pytest.param((), frozenset({"strasse-сосна-река"}), id="list"),
        pytest.param(("strasse",), T, id="context"),
    ],
)
def test_lower_not_casefold(context: tuple[str, ...], words: frozenset[str]) -> None:
    """Список и слова учётки сверяются нижним регистром, а не `casefold()`: «ß» не становится «ss»,
    и `straße-сосна-река` — не строка списка `strasse-сосна-река` и без слова `strasse`."""
    check_new_password("straße-сосна-река", context=context, words=words)


@pytest.mark.parametrize(
    "password",
    [
        pytest.param(
            "ai" + chr(0xA0) + "geo" + chr(0xA0) + "audit-сосна-река", id="no-break-space"
        ),
        pytest.param("ai\tgeo\naudit-сосна-река", id="tab-newline"),
        pytest.param("ai" + chr(0x3000) + "geo" + chr(0x3000) + "audit-сосна", id="ideographic"),
        pytest.param("ai" + chr(0x200B) + "geo" + chr(0xAD) + "audit-сосна", id="invisible"),
        pytest.param("ai.geo/audit+сосна-река", id="punctuation"),
        pytest.param("aigeoaud" + ACUTE + "it-сосна-река", id="mark-not-joined"),
    ],
)
def test_context_strips_signs(password: str) -> None:
    """Правило `context` убирает из пароля все знаки, кроме букв и цифр: неразрывный пробел,
    табуляцию и перевод строки, идеографический пробел, пробел нулевой ширины и мягкий перенос,
    знаки препинания и метку ударения, которую NFC не склеил с «d», — имя сервиса сквозь них
    видно."""
    assert refused(password, words=T).reason == "context"


@pytest.mark.parametrize(
    ("word", "reason"),
    [
        pytest.param("ре-ка", "context", id="4-letters"),
        pytest.param("го-р", None, id="3-letters-4-signs"),
    ],
)
def test_context_word_length_in_letters(word: str, reason: str | None) -> None:
    """Длина слова учётки — в буквах и цифрах, после того как знаки убраны: `ре-ка` — 4 буквы,
    отказ `context`; `го-р` — 4 знака, но 3 буквы, и слово не сверяется."""
    if reason is None:
        check_new_password(P, context=(word,), words=T)
    else:
        assert refused(P, context=(word,), words=T).reason == reason


def test_context_word_nfc() -> None:
    """Слово учётки — тоже после NFC: «йогурт» с отдельной краткой находится в пароле с «й» одним
    знаком."""
    word = "и" + BREVE + "огурт"
    assert refused("йогурт-сосна-река", context=(word,), words=T).reason == "context"


def test_context_digits_kept() -> None:
    """Из слова учётки и пароля убираются знаки, а цифры остаются: часть почты `zeta2026` находится
    в `сосна-zeta-2026-река`."""
    assert refused("сосна-zeta-2026-река", context=("zeta2026",), words=T).reason == "context"


def test_service_name_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Имя сервиса — из настроек при вызове: с `SERVICE_NAME` «Zeta Desk» отказ — у
    `zetadesk-сосна-река`, а `aigeoaudit-2026-зима` годен."""
    monkeypatch.setattr(config, "app", config.AppSettings(service_name="Zeta Desk"))
    assert refused("zetadesk-сосна-река", words=T).reason == "context"
    check_new_password("aigeoaudit-2026-зима", words=T)


def test_service_name_at_min_letters_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    """Имя сервиса на нижней границе настроек — `a-b-c-d`, 4 буквы, — правило сверяет: порог у
    проверки `SERVICE_NAME` и у правила один, и короткого имени, которое правило пропустило бы,
    настройки не соберут."""
    monkeypatch.setenv("SERVICE_NAME", "a-b-c-d")
    monkeypatch.setattr(config, "app", config.AppSettings())
    assert refused("сосна-abcd-река-гора", words=T).reason == "context"


def test_error_is_hash_refusal() -> None:
    """Отказ правила — наследник отказа хеша Ч1.7а1: кто ловит отказ хеша, ловит и его; фразы
    `empty`, `long` и `encoding` у правила — те же, что у хеша."""
    error = refused("", words=T)
    assert isinstance(error, passwords.WeakPasswordError)
    for reason in ("empty", "long", "encoding"):
        assert password_rule.PHRASES[reason] == passwords.PHRASES[reason]


def test_context_string_refused() -> None:
    """Слово учётки строкой, а не набором, — `TypeError`: строка — тоже `Iterable[str]`, и правило
    разобрало бы её на одиночные знаки короче 4 и молча пропустило `P` с «рекой»."""
    with pytest.raises(TypeError) as caught:
        check_new_password(P, context="река", words=T)
    assert str(caught.value) == CONTEXT_STRING


def test_words_string_refused() -> None:
    """Список строкой, а не набором, — `TypeError`: `in` по строке ищет подстроку, и `Q15` внутри
    строки списка стал бы «частым»."""
    with pytest.raises(TypeError) as caught:
        check_new_password(Q15, words="zz" + Q15 + "zz")
    assert str(caught.value) == WORDS_STRING


@pytest.mark.parametrize(
    ("context", "words", "text"),
    [
        pytest.param("река", T, CONTEXT_STRING, id="context"),
        pytest.param((), "zz", WORDS_STRING, id="words"),
    ],
)
def test_string_checked_before_empty(
    context: Iterable[str], words: Collection[str], text: str
) -> None:
    """Строка вместо набора — первой проверкой, до `empty`: неверный вызов виден и на пустом
    пароле, а не только у пароля, дошедшего до списка или слов."""
    with pytest.raises(TypeError) as caught:
        check_new_password("", context=context, words=words)
    assert str(caught.value) == text
