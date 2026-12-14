"""Замер страницы и разбор ответа PageSpeed (A1050–A1054, A1060): лаборатория, поле CrUX страницы и
сайта, примечания вместо значений, строгий разбор с путём поля, копия ответа без снимков экрана.
Google — подделка внутреннего транспорта клиента защиты Ч4.1а (`psi_fakes`), ответ Л собран кодом.

Сверх примеров — без номера: у клиента PSI нет перехода по перенаправлениям, окружение он не
читает, срок защиты — `PSI_SECONDS`; копия двух замеров одного ответа — одни байты."""

from __future__ import annotations

import gzip
import json
import logging
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from psi_fakes import (
    LAB_L,
    PAGE,
    PAGE_L,
    SHOT,
    SITE_L,
    Google,
    K,
    Reply,
    answer_l,
    bare,
    failed,
    install_google,
    measured,
    ok,
    psi_set,
    read_l,
)

from ai_geo_audit.net.transport import GuardedTransport
from ai_geo_audit.speed.psi import measure, psi_client
from ai_geo_audit.speed.psi_parse import Crux, Kind, Metric

NO_PAGE = "у CrUX нет данных по странице"
NO_SITE = "у CrUX нет данных по сайту"
NO_METRIC = "у CrUX нет данных метрики"


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch) -> Google:
    return install_google(monkeypatch)


def changed(edit: Callable[[dict[str, Any]], object]) -> Reply:
    """200 с ответом Л, поправленным `edit`."""
    data = answer_l()
    edit(data)
    return ok(data)


def audits(data: dict[str, Any]) -> dict[str, Any]:
    found: dict[str, Any] = data["lighthouseResult"]["audits"]
    return found


def noted(note: str) -> Crux:
    """Поле CrUX, у всех четырёх метрик которого значения нет, а есть примечание."""
    gone = Metric(None, note)
    return Crux(gone, gone, gone, gone)


async def test_a1050_page_measured_with_one_request(google: Google) -> None:
    """A1050: ответ Л — «измерена» с лабораторией, полем страницы и полем сайта; запрос один: GET
    на адрес API с `url`, `strategy=mobile`, `category=performance`, ключ — заголовком, в адресе
    его нет, кук нет; копия — JSON с теми же числами, снимки сняты; секунды ≥ 0."""
    read = await measured()
    assert bare(read) == read_l()
    assert read.seconds >= 0
    (request,) = google.requests
    assert (request.method, dict(request.url.params)) == (
        "GET",
        {"url": PAGE, "strategy": "mobile", "category": "performance"},
    )
    assert request.headers["X-Goog-Api-Key"] == K
    assert K not in str(request.url)
    assert "Cookie" not in request.headers
    assert read.copy is not None
    copy = gzip.decompress(read.copy).decode()
    assert audits(json.loads(copy))["total-byte-weight"]["numericValue"] == 1_843_712
    assert audits(json.loads(copy))["cumulative-layout-shift"]["numericValue"] == 0.05
    assert (SHOT in copy, "data:image/" in copy, copy.count("снимок снят")) == (False, False, 3)


async def test_a1050_desktop_strategy_and_no_cookies_between_requests(google: Google) -> None:
    """A1050, второй случай: `strategy="desktop"`; кука первого ответа во второй запрос не идёт, у
    клиента ключа нет ни в заголовках, ни в `repr`."""
    google.serve(ok(**{"Set-Cookie": "NID=1; Domain=googleapis.com; Path=/"}), ok())
    async with psi_client() as client:
        await measure(client, PAGE, key=K, strategy="mobile")
        read = await measure(client, PAGE, key=K, strategy="desktop")
        assert K not in str(client.headers) and K not in repr(client)
    assert bare(read) == read_l(strategy="desktop")
    assert google.requests[1].url.params["strategy"] == "desktop"
    assert "Cookie" not in google.requests[1].headers


async def test_a1051_zero_is_a_value_and_a_missing_metric_is_not_zero(google: Google) -> None:
    """A1051: CLS поля и лаборатории 0 — значения 0,00, а не «нет»; в поле страницы одна метрика —
    CLS, INP и TTFB без значения с примечанием, не ноль."""

    def zero_cls(data: dict[str, Any]) -> None:
        data["loadingExperience"]["metrics"]["CUMULATIVE_LAYOUT_SHIFT_SCORE"]["percentile"] = 0
        audits(data)["cumulative-layout-shift"]["numericValue"] = 0

    def lcp_only(data: dict[str, Any]) -> None:
        metrics = data["loadingExperience"]["metrics"]
        data["loadingExperience"]["metrics"] = {
            "LARGEST_CONTENTFUL_PAINT_MS": metrics["LARGEST_CONTENTFUL_PAINT_MS"]
        }

    google.serve(changed(zero_cls), changed(lcp_only))
    assert bare(await measured()) == read_l(
        lab=replace(LAB_L, cls=Metric(0.0)), page=replace(PAGE_L, cls=Metric(0.0))
    )
    gone = Metric(None, NO_METRIC)
    assert bare(await measured()) == read_l(page=replace(PAGE_L, cls=gone, inp=gone, ttfb=gone))


async def test_a1052_crux_without_page_data(google: Google) -> None:
    """A1052: поле страницы без `metrics` — «у CrUX нет данных по странице», поле сайта есть;
    `origin_fallback` — у страницы значения нет, «Google дал данные сайта», метрики — в поле
    сайта, признак — да; без обоих блоков — у обоих полей «нет данных»; все три «измерена»."""

    def no_metrics(data: dict[str, Any]) -> None:
        del data["loadingExperience"]["metrics"]

    def fallback(data: dict[str, Any]) -> None:
        site = data.pop("originLoadingExperience")
        data["loadingExperience"] = {**site, "origin_fallback": True}

    def neither(data: dict[str, Any]) -> None:
        del data["loadingExperience"], data["originLoadingExperience"]

    google.serve(changed(no_metrics), changed(fallback), changed(neither))
    none_page = noted(NO_PAGE)
    assert bare(await measured()) == read_l(page=none_page)
    site_data = noted("Google дал данные сайта")
    assert bare(await measured()) == read_l(page=site_data, origin_fallback=True)
    none_site = noted(NO_SITE)
    assert bare(await measured()) == read_l(page=none_page, origin=none_site)


async def test_a1053_lighthouse_says_no_value(google: Google) -> None:
    """A1053: LCP с `scoreDisplayMode: "error"` — «Lighthouse:» и текст ошибки; вес —
    «неприменимо»; без аудитов долгих задач и веса скриптов — значения нет, без отказа."""

    def lighthouse_notes(data: dict[str, Any]) -> None:
        found = audits(data)
        found["largest-contentful-paint"] = {
            "scoreDisplayMode": "error",
            "errorMessage": "Не нашёл кадра LCP",
        }
        found["total-byte-weight"] = {"scoreDisplayMode": "notApplicable"}
        del found["long-tasks"], found["resource-summary"]

    google.serve(changed(lighthouse_notes))
    no_diagnostics = Metric(None, "Lighthouse не дал диагностики")
    lab = replace(
        LAB_L,
        lcp=Metric(None, "Lighthouse: Не нашёл кадра LCP"),
        weight=Metric(None, "Lighthouse: неприменимо"),
        long_tasks=no_diagnostics,
        script_weight=no_diagnostics,
    )
    assert bare(await measured()) == read_l(lab=lab)


def _drop(*path: str) -> Callable[[dict[str, Any]], object]:
    def edit(data: dict[str, Any]) -> None:
        node = data
        for part in path[:-1]:
            node = node[part]
        del node[path[-1]]

    return edit


def _lcp_as_text(data: dict[str, Any]) -> None:
    audits(data)["largest-contentful-paint"]["numericValue"] = "2400"


AUDIT_KEYS = (
    "cumulative-layout-shift, final-screenshot, long-tasks, resource-summary, "
    "screenshot-thumbnails, server-response-time, total-blocking-time, total-byte-weight"
)


@pytest.mark.parametrize(
    ("edit", "where", "came"),
    [
        (
            _drop("lighthouseResult"),
            "lighthouseResult",
            "analysisUTCTimestamp, id, loadingExperience, originLoadingExperience",
        ),
        (
            _drop("lighthouseResult", "audits"),
            "lighthouseResult.audits",
            "finalUrl, fullPageScreenshot, lighthouseVersion, requestedUrl",
        ),
        (
            _drop("lighthouseResult", "audits", "largest-contentful-paint"),
            "lighthouseResult.audits.largest-contentful-paint",
            AUDIT_KEYS,
        ),
        (
            _lcp_as_text,
            "lighthouseResult.audits.largest-contentful-paint.numericValue",
            "numericValue, score, scoreDisplayMode",
        ),
        (
            _drop("loadingExperience", "metrics", "LARGEST_CONTENTFUL_PAINT_MS", "percentile"),
            "loadingExperience.metrics.LARGEST_CONTENTFUL_PAINT_MS.percentile",
            "category",
        ),
    ],
)
async def test_a1054_wrong_form_is_loud(
    google: Google,
    caplog: pytest.LogCaptureFixture,
    edit: Callable[[dict[str, Any]], object],
    where: str,
    came: str,
) -> None:
    """A1054: нет обязательного поля или не тот тип — «не измерена», `form`, путь поля и перечень
    пришедших ключей; без повтора и стопа; одна запись ERROR `psi-form` без тела и ключа."""
    caplog.set_level(logging.DEBUG)
    google.serve(changed(edit))
    read = await measured()
    reason = f"ответ PageSpeed не той формы: {where}; пришло: {came}"
    assert bare(read) == failed(Kind.FORM, reason, retry=False)
    _one_form_record(caplog, where)


async def test_a1054_nesting_deeper_than_parsing_is_form(
    google: Google, caplog: pytest.LogCaptureFixture
) -> None:
    """A1054: JSON вложенностью 100 000 — «не той формы», исключения наружу нет."""
    caplog.set_level(logging.DEBUG)
    deep = 100_000
    google.serve(Reply(200, b"[" * deep + b"]" * deep, {"Content-Type": "application/json"}))
    read = await measured()
    where = "вложенность JSON глубже разбора"
    assert bare(read) == failed(
        Kind.FORM, f"ответ PageSpeed не той формы: {where}; пришло: —", retry=False
    )
    _one_form_record(caplog, where)


def _one_form_record(caplog: pytest.LogCaptureFixture, where: str) -> None:
    """Одна запись `psi-form` уровня ERROR с путём поля; ни тела, ни ключа в журнале."""
    (record,) = [r for r in caplog.records if r.getMessage() == "psi-form"]
    assert (record.name, record.levelno, record.__dict__["field_path"]) == (
        "ai_geo_audit.speed",
        logging.ERROR,
        where,
    )
    for each in caplog.records:
        text = each.getMessage() + repr(each.__dict__)
        assert (K in text, "12.6.0" in text, "[[[[" in text) == (False, False, False)


async def test_a1060_final_url_after_redirect_on_googles_side(google: Google) -> None:
    """A1060: замер `/old`, у ответа `finalUrl` — `/new`: адрес Lighthouse — `/new`, поле страницы —
    как дано, с адресом CrUX."""
    new = "https://site.example/new"
    google.serve(ok(answer_l(final_url=new)))
    read = await measured("https://site.example/old")
    assert bare(read) == read_l(
        "https://site.example/old", final_url=new, page=replace(PAGE_L, url=new)
    )


async def test_client_follows_no_redirects_reads_no_env_and_uses_psi_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Без номера: клиент PSI не идёт по перенаправлениям, окружение не читает, срок транспорта
    защиты — `PSI_SECONDS`."""
    psi_set(monkeypatch, seconds=45)
    async with psi_client() as client:
        assert (client.follow_redirects, client.trust_env) == (False, False)
        assert isinstance(client._transport, GuardedTransport)
        assert client._transport.deadline == 45
        assert client.timeout.read == 45


async def test_copy_of_one_answer_is_the_same_bytes(google: Google) -> None:
    """Без номера: два замера одного ответа — одна копия побайтно (сжатие без времени)."""
    first, second = await measured(), await measured()
    assert first.copy is not None and first.copy == second.copy
    assert bare(second).origin == SITE_L
