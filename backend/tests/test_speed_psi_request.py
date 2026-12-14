"""Отказы замера PageSpeed (A1055–A1059): ошибка Lighthouse и Google — по маркеру в теле, а не по
коду; сбой сети, срок, потолок тела и перенаправление; ключ — ни в причине, ни в журнале, ни в
адресе; негодный вход — отказ до запроса. Каждый случай считает запросы подделки.

Сверх примеров — без номера: нераспакованное тело — «иное» без повтора; ошибка 4xx без JSON —
«иное» текстом ответа; квота без имени лимита — «иное» без повтора."""

from __future__ import annotations

import gzip
import json
import logging
import re
from dataclasses import replace
from typing import Any

import httpx
import pytest
from psi_fakes import (
    PAGE,
    PAGE_L,
    SITE_L,
    Google,
    K,
    Reply,
    answer_l,
    bare,
    failed,
    google_error,
    install_google,
    measured,
    ok,
    psi_set,
    refused,
)

from ai_geo_audit.net.body import UnboundedEncodingError
from ai_geo_audit.speed.psi_parse import Kind

LIGHTHOUSE = "Lighthouse не открыл страницу: "
MINUTE = "Quota exceeded for quota metric 'Queries' and limit 'Queries per minute' of service"
DAY = "Quota exceeded for quota metric 'Queries' and limit 'Queries per day' of service"


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch) -> Google:
    return install_google(monkeypatch)


def runtime_error(code: str) -> Reply:
    """200 с ответом Л, у которого Lighthouse не открыл страницу: `runtimeError`."""
    data = answer_l()
    data["lighthouseResult"]["runtimeError"] = {"code": code, "message": f"Lighthouse: {code}"}
    return ok(data)


@pytest.mark.parametrize(("code", "retry"), [("NO_FCP", True), ("DNS_FAILURE", False)])
async def test_a1055_runtime_error_in_200(google: Google, code: str, retry: bool) -> None:
    """A1055: `runtimeError` в ответе 200 — «не измерена», `lighthouse`, повтор — по коду;
    лабораторных значений нет, поле CrUX прочитано."""
    google.serve(runtime_error(code))
    read = await measured()
    expected = failed(Kind.LIGHTHOUSE, LIGHTHOUSE + code, retry=retry, page=PAGE_L, origin=SITE_L)
    assert bare(read) == expected
    assert len(google.requests) == 1


async def test_a1055_errored_document_keeps_page_field(google: Google) -> None:
    """A1055: `ERRORED_DOCUMENT_REQUEST` (страница ответила 404) — без повтора, поле страницы
    прочитано; 500 с кодом Lighthouse `FAILED_DOCUMENT_REQUEST` в тексте — с повтором."""
    message = "Lighthouse returned error: FAILED_DOCUMENT_REQUEST. Lighthouse was unable to load."
    google.serve(
        runtime_error("ERRORED_DOCUMENT_REQUEST"),
        refused(500, google_error(500, "INTERNAL", message)),
    )
    first, second = await measured(), await measured()
    assert bare(first) == failed(
        Kind.LIGHTHOUSE,
        LIGHTHOUSE + "ERRORED_DOCUMENT_REQUEST",
        retry=False,
        page=PAGE_L,
        origin=SITE_L,
    )
    assert bare(second) == failed(
        Kind.LIGHTHOUSE, LIGHTHOUSE + "FAILED_DOCUMENT_REQUEST", retry=True
    )


GOOGLE_CASES = [
    (
        refused(
            400, google_error(400, "INVALID_ARGUMENT", "API key not valid.", "API_KEY_INVALID")
        ),
        failed(Kind.KEY, "ключ PageSpeed не принят Google", retry=False, stop=True),
    ),
    (
        refused(
            403, google_error(403, "PERMISSION_DENIED", "API has not been used", "SERVICE_DISABLED")
        ),
        failed(
            Kind.KEY,
            "API PageSpeed Insights не включён в проекте Google ключа",
            retry=False,
            stop=True,
        ),
    ),
    (
        refused(429, google_error(429, "RESOURCE_EXHAUSTED", MINUTE, "RATE_LIMIT_EXCEEDED")),
        failed(Kind.QUOTA, "квота PageSpeed в минуту исчерпана", retry=True),
    ),
    (
        refused(429, google_error(429, "RESOURCE_EXHAUSTED", DAY, "RATE_LIMIT_EXCEEDED")),
        failed(Kind.QUOTA_DAY, "квота PageSpeed на сутки исчерпана", retry=False, stop=True),
    ),
    (
        refused(403, google_error(403, "PERMISSION_DENIED", MINUTE, "RATE_LIMIT_EXCEEDED")),
        failed(Kind.QUOTA, "квота PageSpeed в минуту исчерпана", retry=True),
    ),
    (
        Reply(500, b"<html>server error</html>", {"Content-Type": "text/html"}),
        failed(Kind.API, "PageSpeed ответил 500", retry=True),
    ),
    (
        Reply(200, b"<html>maintenance</html>", {"Content-Type": "text/html"}),
        failed(Kind.API, "PageSpeed ответил 200 не JSON", retry=True),
    ),
    (
        refused(400, google_error(400, "INVALID_ARGUMENT", "x" * 3000, "SOMETHING_NEW")),
        failed(Kind.API, "x" * 299 + "…", retry=False),
    ),
]


@pytest.mark.parametrize(("reply", "expected"), GOOGLE_CASES)
async def test_a1056_google_errors_by_marker(google: Google, reply: Reply, expected: Any) -> None:
    """A1056: ключ неверен и API не включён — `key`, стоп; квота в минуту — повтор и при 403;
    квота на сутки — стоп; 500 без JSON и 200 не JSON — `api` с повтором; неизвестная причина —
    текст Google, 300 знаков с «…»; копии нет ни у одного; запрос один."""
    google.serve(reply)
    read = await measured()
    assert bare(read) == expected
    assert (read.copy, len(google.requests)) == (None, 1)


async def test_a1057_connection_failure(google: Google) -> None:
    """A1057: сбой соединения — `network`, повтор, слова сбоя; запрос один."""
    google.serve(httpx.ConnectError("сбой соединения"))
    assert bare(await measured()) == failed(Kind.NETWORK, "сбой соединения", retry=True)
    assert len(google.requests) == 1


async def test_a1057_answer_longer_than_psi_seconds(
    google: Google, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1057: ответ дольше `PSI_SECONDS` (0,2 с) — «оборван», `network`, повтор."""
    psi_set(monkeypatch, seconds=0.2)
    google.serve(Reply(200, b"{}", delay=2))
    read = await measured()
    assert bare(read) == failed(Kind.NETWORK, "ответ дольше 0,2 с — оборван", retry=True)
    assert len(google.requests) == 1


async def test_a1057_body_over_the_cap(google: Google) -> None:
    """A1057: тело в 11 МиБ — `too_big`, без повтора."""
    google.serve(Reply(200, b" " * (11 * 1024 * 1024), {"Content-Type": "application/json"}))
    read = await measured()
    assert bare(read) == failed(Kind.TOO_BIG, "ответ PageSpeed больше 10 МиБ", retry=False)
    assert len(google.requests) == 1


async def test_a1057_redirect_is_not_followed(google: Google) -> None:
    """A1057: 302 на чужой адрес — «PageSpeed ответил 302», `api`, повтор; по адресу
    перенаправления запроса нет."""
    google.serve(Reply(302, b"", {"Location": "https://elsewhere.example/steal"}))
    read = await measured()
    assert bare(read) == failed(Kind.API, "PageSpeed ответил 302", retry=True)
    assert [request.url.host for request in google.requests] == ["www.googleapis.com"]


async def test_a1058_key_never_leaves(google: Google, caplog: pytest.LogCaptureFixture) -> None:
    """A1058: ключа нет ни в причине, ни в `repr` значения, ни в журнале всех уровней вместе с
    `httpx` и `httpcore`, ни в адресе запроса; в копии ответа Л — метка «ключ» вместо ключа."""
    caplog.set_level(logging.DEBUG)
    echo = refused(400, google_error(400, "INVALID_ARGUMENT", f"bad key {K} here", "NEW_REASON"))
    with_key = answer_l()
    with_key["lighthouseResult"]["requestedUrl"] = f"{PAGE}?k={K}"
    google.serve(echo, httpx.ConnectError(f"сбой соединения: {K}"), ok(with_key))
    reads = [await measured(), await measured(), await measured()]
    assert [read.reason for read in reads] == ["bad key ключ here", "сбой соединения: ключ", ""]
    for read in reads:
        assert K not in repr(read)
    copy = reads[2].copy
    assert copy is not None
    text = gzip.decompress(copy).decode()
    assert (K in text, json.loads(text)["lighthouseResult"]["requestedUrl"]) == (
        False,
        f"{PAGE}?k=ключ",
    )
    for record in caplog.records:
        assert K not in record.getMessage() + repr(record.__dict__)
    assert all(K not in str(request.url) for request in google.requests)


@pytest.mark.parametrize(
    ("url", "strategy", "key", "why"),
    [
        ("ftp://site.example/", "mobile", K, "адрес замера — только http или https с хостом"),
        (
            "https://name" + ":" + "word" + "@site.example/",
            "mobile",
            K,
            "адрес замера — без имени и пароля",
        ),
        (PAGE + "a" * 2048, "mobile", K, "адрес замера длиннее 2048 байт"),
        (PAGE + "\x00", "mobile", K, "адрес замера с NUL"),
        (PAGE, "tablet", K, "стратегия PageSpeed — mobile или desktop"),
        (PAGE, "mobile", "", "ключ PageSpeed пустой — без ключа замера нет"),
    ],
)
async def test_a1059_bad_input_refused_before_request(
    google: Google, url: str, strategy: str, key: str, why: str
) -> None:
    """A1059: негодный адрес, стратегия или ключ — `ValueError` словами до запроса."""
    with pytest.raises(ValueError, match=f"^{re.escape(why)}$"):
        await measured(url, strategy=strategy, key=key)
    assert google.requests == []


async def test_a1059_non_ascii_key_named_without_its_signs(google: Google) -> None:
    """A1059: ключ со знаком вне ASCII — отказ словами, знаков ключа в тексте нет."""
    key = "ключ-psi-label"
    with pytest.raises(ValueError) as caught:
        await measured(key=key)
    assert str(caught.value) == "ключ PageSpeed со знаком вне ASCII — заголовок его не примет"
    assert "psi-label" not in str(caught.value)
    assert google.requests == []


@pytest.mark.parametrize(
    "key",
    [K + "\r", K + "\n", K + "\t", " " + K, K + " ", K[:10] + "\x00" + K[10:], K + "\x7f"],
    ids=["tail-cr", "tail-lf", "tail-tab", "lead-space", "tail-space", "nul-inside", "tail-del"],
)
async def test_a1059_key_with_space_or_control_sign_refused(google: Google, key: str) -> None:
    """A1059: ключ с пробелом или управляющим знаком — отказ словами до запроса, без знаков ключа:
    отказ заголовка нёс бы значение в записи, которую маска журнала не узнаёт (вывод по исходникам
    h11)."""
    with pytest.raises(ValueError) as caught:
        await measured(key=key)
    why = "ключ PageSpeed с пробелом или управляющим знаком — заголовок его не примет"
    assert str(caught.value) == why
    assert "test-label" not in str(caught.value)
    assert google.requests == []


async def test_key_with_space_inside_refused(google: Google) -> None:
    """Без номера: пробел внутри ключа — тот же отказ до запроса, без знаков ключа."""
    with pytest.raises(ValueError) as caught:
        await measured(key=K[:10] + " " + K[10:])
    why = "ключ PageSpeed с пробелом или управляющим знаком — заголовок его не примет"
    assert str(caught.value) == why
    assert "test-label" not in str(caught.value)
    assert google.requests == []


async def test_key_with_edge_visible_signs_goes_as_header(google: Google) -> None:
    """Без номера: крайние видимые знаки ASCII — «!» и «~» — ключ не портят: запрос один, ключ —
    заголовком как есть."""
    key = "!" + K + "~"
    await measured(key=key)
    (request,) = google.requests
    assert request.headers["X-Goog-Api-Key"] == key


async def test_undecodable_body_is_other_without_retry(google: Google) -> None:
    """Без номера: тело, которое транспорт не распаковал, — «иное», `api`, без повтора."""
    google.serve(UnboundedEncodingError("сжатие br — распаковать с пределом нечем"))
    read = await measured()
    assert bare(read) == failed(Kind.API, "сжатие br — распаковать с пределом нечем", retry=False)


async def test_4xx_without_json_is_other_by_its_text(google: Google) -> None:
    """Без номера: 404 без JSON — «иное», текст ответа, без повтора."""
    google.serve(Reply(404, b"Not Found", {"Content-Type": "text/plain"}))
    assert bare(await measured()) == failed(Kind.API, "Not Found", retry=False)


async def test_quota_without_a_known_limit_is_other(google: Google) -> None:
    """Без номера: квота без имени лимита — «иное» без повтора: суточную не угадываем."""
    google.serve(refused(429, google_error(429, "RESOURCE_EXHAUSTED", "Quota exceeded", "X")))
    assert bare(await measured()) == failed(Kind.API, "Quota exceeded", retry=False)


async def test_page_field_of_runtime_error_with_origin_fallback(google: Google) -> None:
    """Без номера: у `runtimeError` поле CrUX читается теми же правилами — данные сайта вместо
    страницы дают признак."""
    data = answer_l()
    data["lighthouseResult"]["runtimeError"] = {"code": "NO_FCP", "message": "нет кадра"}
    data["loadingExperience"] = {**data.pop("originLoadingExperience"), "origin_fallback": True}
    google.serve(ok(data))
    read = bare(await measured())
    assert (read.origin, read.origin_fallback, read.page is not None) == (SITE_L, True, True)
    assert replace(read, page=None, origin=None, origin_fallback=False) == failed(
        Kind.LIGHTHOUSE, LIGHTHOUSE + "NO_FCP", retry=True
    )
