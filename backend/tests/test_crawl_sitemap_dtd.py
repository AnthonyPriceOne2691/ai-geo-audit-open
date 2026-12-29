"""№2934. Отказ от DTD при чтении карты, в карточке аудита и в собранной книге."""

from __future__ import annotations

import asyncio
import contextlib
import io
from dataclasses import replace

import params_sample
import pytest
from openpyxl import load_workbook
from robots_fakes import install_site
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_crawl_sitemap_read import S_XML, at, lines, read, requested, serve, urlset
from test_reports_source import audit_r

from ai_geo_audit.audits.card import read_card
from ai_geo_audit.audits.closing import finish_step
from ai_geo_audit.audits.models import StepKind
from ai_geo_audit.audits.sitemap_summary import SitemapSummary
from ai_geo_audit.audits.steps import claim_step
from ai_geo_audit.crawl.sitemap_parse import TOO_MANY
from ai_geo_audit.crawl.sitemap_record import FileRecord, Outcome, Page, SitemapRecord, Source
from ai_geo_audit.crawl.sitemap_status import reading_status
from ai_geo_audit.reports import numbers
from ai_geo_audit.reports.readback import Verdict
from ai_geo_audit.reports.source import report_data
from ai_geo_audit.reports.xls import build

pytestmark = pytest.mark.usefixtures("hang_dump")

ENTITY_SIGN = "объявление сущностей в DTD — не читается"
ATTRIBUTE_SIGN = "объявление атрибутов в DTD — не читается"
ENTITY_DTD = b'<!DOCTYPE urlset [<!ENTITY part "expanded">]>'
ATTRIBUTE_DTD = b'<!DOCTYPE urlset [<!ATTLIST url label CDATA "default">]>'
EXTERNAL_DTD = b'<!DOCTYPE urlset SYSTEM "https://outside.example/sitemap.dtd">'
KEPT = at("/kept")
WITH_ENTITY = urlset(at("/before-&part;-after"), KEPT)
PLAIN = urlset(KEPT)


async def read_body(monkeypatch: pytest.MonkeyPatch, body: bytes) -> SitemapRecord:
    """Использовать штатный клиент с синтетическим транспортом только на время чтения."""
    with monkeypatch.context() as patch:
        site = install_site(patch)
        serve(site, {"s.xml": body})
        record = await read(lines(S_XML))
        assert requested(site) == [S_XML]
    assert record.found and not record.interrupted and not record.end
    assert record.pages == (Page(KEPT, "/kept"),)
    [file] = record.files
    assert file.outcome is Outcome.READ
    assert file.entries == 1 and not file.truncated
    return record


@pytest.mark.parametrize(
    ("body", "signs", "dropped"),
    [
        pytest.param(ENTITY_DTD + WITH_ENTITY, (ENTITY_SIGN,), 1, id="entity"),
        pytest.param(ENTITY_DTD + PLAIN, (ENTITY_SIGN,), 0, id="declaration-only"),
        pytest.param(ATTRIBUTE_DTD + PLAIN, (ATTRIBUTE_SIGN,), 0, id="attribute"),
        pytest.param(EXTERNAL_DTD + WITH_ENTITY, (), 1, id="skipped-external"),
    ],
)
async def test_dtd_refusal_keeps_only_the_ordinary_path(
    monkeypatch: pytest.MonkeyPatch, body: bytes, signs: tuple[str, ...], dropped: int
) -> None:
    record = await read_body(monkeypatch, body)
    assert record.files[0].signs == signs
    assert record.dropped == ({"сущность вне встроенных": dropped} if dropped else {})
    assert not record.complete
    assert reading_status(record) == "broken"


async def test_dtd_preserves_reason_priority(monkeypatch: pytest.MonkeyPatch) -> None:
    """Общий предел, порядок файлов и пределы тела сохраняют свой приоритет."""
    record = await read_body(monkeypatch, ENTITY_DTD + WITH_ENTITY)
    [file] = record.files
    closed = FileRecord(at("/closed.xml"), Source.ROBOTS, Outcome.CLOSED, status=403)
    assert reading_status(replace(record, end="не дочитан: файлов больше 1")) == "files"
    assert reading_status(replace(record, files=(closed, file))) == "closed"
    assert reading_status(replace(record, files=(file, closed))) == "broken"
    limited = replace(file, signs=(*file.signs, TOO_MANY))
    assert reading_status(replace(record, files=(limited,))) == "urls"
    assert reading_status(replace(record, files=(replace(limited, truncated=True),))) == "size"


@pytest.mark.parametrize(
    ("xml", "code", "reason"),
    [
        pytest.param(ENTITY_DTD + WITH_ENTITY, "broken", "Карта повреждена", id="refused"),
        pytest.param(PLAIN, "complete", None, id="ordinary"),
    ],
)
async def test_sitemap_reading_in_card_and_built_book(
    committed: AsyncEngine,
    audit_params: params_sample.Sample,
    monkeypatch: pytest.MonkeyPatch,
    xml: bytes,
    code: str,
    reason: str | None,
) -> None:
    """Карточка и лист «Сводка» читают результат одного зафиксированного шага."""
    record = await read_body(monkeypatch, xml)
    assert record.complete is (code == "complete")
    saved = {"paths": [page.path for page in record.pages], "reading": reading_status(record)}
    assert saved == {"paths": ["/kept"], "reading": code}
    number = await audit_r(committed)
    async with AsyncSession(committed) as session, session.begin():
        claim = await claim_step(session, number, StepKind.PAGE, "sitemaps")
        assert (await finish_step(session, claim.number, saved)).written
    expected = SitemapSummary(1, reason, ())
    async with AsyncSession(committed) as session:
        card = await read_card(session, number)
        assert card is not None and card.sitemap == expected
    async with AsyncSession(committed) as session:
        data = await report_data(session, number)
        assert data.sitemap == expected
        body = await asyncio.to_thread(build, data)
    assert numbers.verify(body, data) == Verdict(ok=True)
    with io.BytesIO(body) as stream, contextlib.closing(load_workbook(stream)) as book:
        rows = list(book["Сводка"].iter_rows(max_col=2, values_only=True))
        assert [value for label, value in rows if label == "Адресов из карты сайта"] == [1]
        message = reason if reason is not None else "Карта прочитана полностью"
        assert [value for label, value in rows if label == "Чтение карты"] == [message]
