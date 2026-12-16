"""Стоп-лист Ч5.6а — три вида записей, приведение текста и отказ разбора (A1010).

Записи и тексты — придуманные, из спеки; сообщения отказа не несут текста записи.
"""

from __future__ import annotations

from collections.abc import Iterator
from urllib.parse import quote

import pytest
import reports_sample as sample
from hang_guard import no_hang, watch_of

from ai_geo_audit.reports.stoplist import StopListError, parse

FOUND = [
    "zzканарейка", "ZZКанарейками", "ｚｚканарейк", "zzкана\u00adрейк", "zzкана\u200bрейк",
    "в zzрф.", "(ZZРФ)", "zzдромы",
    "site.zzq", "SITE.ZZQ", "a.site.zzq/путь", "site.zzq:8080", "site.zzq.", "в зоне .zzq",
]  # fmt: skip
MISSED = [
    "zzканар", "azzрфa", "zzрфb", "azzдром",
    "site.zzqx", "docs.zzq-lang.example", "site.zzq.example", "zzq",
]  # fmt: skip


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест — под сторожем `WATCH` с: порча цикла поиска падает своей причиной."""
    with no_hang(watch_of(request.function)):
        yield


@pytest.mark.parametrize("text", FOUND)
def test_a1010_entry_found(text: str) -> None:
    """A1010: запись найдена."""
    assert parse(sample.STOPLIST).found(text) is True


@pytest.mark.parametrize("text", MISSED)
def test_a1010_entry_not_found(text: str) -> None:
    """A1010: записи нет — не найдена."""
    assert parse(sample.STOPLIST).found(text) is False


def test_a1010_short_form_without_edge_catches_plain_words() -> None:
    """A1010: основа без границы ловит и внутри слова."""
    assert parse("zzрф\n").found("azzрфa") is True


@pytest.mark.parametrize("entry", ["zz[аб]", "zz.*", "\\dzz", "zz\\bq", "\\b.zzq", "\\b"])
def test_a1010_unknown_markup_refused_without_entry_text(entry: str) -> None:
    """A1010: неизвестная разметка — отказ с номером строки, без текста записи."""
    with pytest.raises(StopListError) as refused:
        parse(f"# список\n{entry}\n")
    assert str(refused.value) == "стоп-лист не задан: строка 2 — неизвестная разметка"


@pytest.mark.parametrize("text", ["", "\n\n", "# только заметка\n  \n"])
def test_a1010_empty_list_refused(text: str) -> None:
    """A1010: пустой список — отказ «стоп-лист не задан»."""
    with pytest.raises(StopListError, match=r"^стоп-лист не задан$"):
        parse(text)


def test_entries_not_shown_in_repr() -> None:
    shown = repr(parse(sample.STOPLIST)) + str(parse(sample.STOPLIST))
    assert "zz" not in shown


ACE = "xn--zz-8kc0bzbi"  # «zzсайт» в виде для адреса


@pytest.mark.parametrize(
    ("entry", "text"),
    [
        (".zzсайт", f"www.{ACE}/путь"),
        (f".{ACE}", "www.zzсайт/путь"),
        (f".{ACE.upper()}", "www.zzСАЙТ"),
    ],
    ids=["буквами — в тексте xn--", "xn-- — в тексте буквами", "xn-- прописными"],
)
def test_a1010_domain_found_in_both_forms(entry: str, text: str) -> None:
    """A1010: домен найден в обоих видах — буквами и `xn--`."""
    assert parse(f"{entry}\n").found(text) is True


#: Метка порядка байтов, нулевая ширина и мягкий перенос — кодами: в тексте файла их не видно.
UNSEEN = [0xFEFF, 0x200B, 0xAD]


@pytest.mark.parametrize("code", UNSEEN)
def test_an_unseen_character_before_an_entry_changes_nothing(code: int) -> None:
    """Сверх примеров: невидимый знак перед записью в любой строке списка — домен остаётся доменом
    в обоих видах, пояснение — пояснением, слово — словом с границей."""
    unseen = chr(code)
    found = parse(f"{unseen}# zzq\n{unseen}.zzсайт\n{unseen}\\bzzрф\n")
    texts = ["www.zzсайт/путь", f"www.{ACE}/путь", "в zzрф", "azzрф", "# zzq"]
    assert [found.found(text) for text in texts] == [True, True, True, False, False]


@pytest.mark.parametrize("entry", [".xn--zz", ".zz..q", ".zzq"])
def test_a1010_domain_without_other_form_still_its_own(entry: str) -> None:
    """A1010: домен без второго вида судится своим видом."""
    assert (parse(f"{entry}\n").found(f"a{entry}"), parse(f"{entry}\n").found("a.zzw")) == (
        True,
        False,
    )


def _quoted(text: str, times: int) -> str:
    for _ in range(times):
        text = quote(text)
    return text


@pytest.mark.parametrize("times", [1, 2, 3])
def test_a1010_entry_found_in_percent_form(times: int) -> None:
    """A1010: запись найдена в процентной форме до трёх раз."""
    assert parse(sample.STOPLIST).found(_quoted("/zzканарейка", times)) is True


def test_a1010_percent_form_opened_three_times_at_most() -> None:
    """A1010: проценты раскрываются не больше трёх раз."""
    assert parse(sample.STOPLIST).found(_quoted("/zzканарейка", 4)) is False


@pytest.mark.parametrize("text", ["?q=zzиван+zzпетров", "?q=zzиван%20zzпетров"])
def test_a1010_plus_in_address_read_as_space(text: str) -> None:
    """A1010: `+` в адресе читается как пробел."""
    assert parse("zzиван zzпетров\n").found(text) is True
