"""Ветви замера PageSpeed сверх примеров, без номера: форма каждого блока ответа, края длины
причины и кодов ответа, диагностика без строки скриптов, слова сбоя без текста, потолок тела
дробью, края входа замера, стратегии с пробелами, ключ в вычистке журнала и в имени поля копии,
секунды замера."""

from __future__ import annotations

import gzip
import json
from dataclasses import replace
from typing import Any

import httpx
import pytest
from psi_fakes import (
    LAB_L,
    PAGE,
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
    read_l,
    refused,
)

from ai_geo_audit import config
from ai_geo_audit.logs.setup import MASK, redact
from ai_geo_audit.speed.psi_parse import STOPS, Crux, Kind, Metric

FORM = "ответ PageSpeed не той формы: "
JSON = {"Content-Type": "application/json"}
AUDITS = (
    "cumulative-layout-shift, final-screenshot, largest-contentful-paint, long-tasks, "
    "resource-summary, screenshot-thumbnails, server-response-time, total-blocking-time, "
    "total-byte-weight"
)
LIGHTHOUSE_KEYS = (
    "audits, finalUrl, fullPageScreenshot, lighthouseVersion, requestedUrl, runtimeError"
)
ROOT_KEYS = "analysisUTCTimestamp, id, lighthouseResult, loadingExperience, originLoadingExperience"
NO_TIME = "id, lighthouseResult, loadingExperience, originLoadingExperience"
NO_FINAL = "audits, fullPageScreenshot, lighthouseVersion, requestedUrl"
NO_VERSION = "audits, finalUrl, fullPageScreenshot, requestedUrl"
BLOCK = "id, metrics, overall_category"


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch) -> Google:
    return install_google(monkeypatch)


def edited(*path: str, value: Any = None, drop: bool = False) -> Reply:
    """200 с ответом Л, где поле по пути заменено значением или убрано."""
    data = answer_l()
    node: Any = data
    for part in path[:-1]:
        node = node[int(part)] if isinstance(node, list) else node[part]
    if drop:
        del node[path[-1]]
    else:
        node[path[-1]] = value
    return ok(data)


LH = "lighthouseResult"
LCP = (LH, "audits", "largest-contentful-paint", "numericValue")
LCP_KEYS = "numericValue, score, scoreDisplayMode"
FIELD_METRICS = (
    "CUMULATIVE_LAYOUT_SHIFT_SCORE, EXPERIMENTAL_TIME_TO_FIRST_BYTE, INTERACTION_TO_NEXT_PAINT, "
    "LARGEST_CONTENTFUL_PAINT_MS"
)
SCRIPT = (LH, "audits", "resource-summary", "details", "items", "0", "transferSize")
METRIC = ("loadingExperience", "metrics", "LARGEST_CONTENTFUL_PAINT_MS")
CATEGORY = ("originLoadingExperience", "overall_category")
ITEMS = (LH, "audits", "long-tasks", "details", "items")


def _nan_lcp() -> Reply:
    """LCP лаборатории — `NaN`: его принимает разбор JSON Python, но это не число замера."""
    reply = edited(*LCP, value=0)
    return replace(reply, body=reply.body.replace(b'"numericValue": 0}', b'"numericValue": NaN}'))


@pytest.mark.parametrize(
    ("reply", "where", "came"),
    [
        (Reply(200, b"[]", JSON), "корень", "—"),
        (Reply(200, b"5", JSON), "корень", "—"),
        (edited(*LCP, value=10**400), ".".join(LCP), LCP_KEYS),
        (edited(*ITEMS, value={}), ".".join(ITEMS), "items"),
        (edited("loadingExperience", "id", value=5), "loadingExperience.id", BLOCK),
        (edited(LH, "runtimeError", value="x"), "lighthouseResult.runtimeError", LIGHTHOUSE_KEYS),
        (edited(LH, "runtimeError", value={}), "lighthouseResult.runtimeError.code", "—"),
        (edited(*LCP, value=True), ".".join(LCP), LCP_KEYS),
        (_nan_lcp(), ".".join(LCP), LCP_KEYS),
        (edited(LH, "finalUrl", drop=True), f"{LH}.finalUrl", NO_FINAL),
        (edited(LH, "lighthouseVersion", drop=True), f"{LH}.lighthouseVersion", NO_VERSION),
        (edited("analysisUTCTimestamp", drop=True), "analysisUTCTimestamp", NO_TIME),
        (edited(LH, "audits", "long-tasks", value=5), f"{LH}.audits.long-tasks", AUDITS),
        (
            edited(LH, "audits", "long-tasks", "details", drop=True),
            f"{LH}.audits.long-tasks.details",
            "—",
        ),
        (edited(*SCRIPT, value="x"), ".".join(SCRIPT), "resourceType, transferSize"),
        (edited("loadingExperience", value="x"), "loadingExperience", ROOT_KEYS),
        (edited("loadingExperience", "metrics", value=[]), "loadingExperience.metrics", BLOCK),
        (edited(*METRIC, value=5), ".".join(METRIC), FIELD_METRICS),
        (edited(*CATEGORY, value=5), ".".join(CATEGORY), BLOCK),
    ],
)
async def test_each_block_has_its_form(google: Google, reply: Reply, where: str, came: str) -> None:
    """Корень не объект, `runtimeError` и его код, число `true` и `NaN`, обязательные строки
    Lighthouse и времени анализа, диагностика, строка скриптов, блок, метрики и метрика CrUX,
    категория — каждый не той формы даёт свой путь и ключи своего уровня."""
    google.serve(reply)
    assert bare(await measured()) == failed(
        Kind.FORM, f"{FORM}{where}; пришло: {came}", retry=False
    )


@pytest.mark.parametrize(("text", "reason"), [("y" * 300, "y" * 300), ("y" * 301, "y" * 299 + "…")])
async def test_reason_is_cut_only_past_300_signs(google: Google, text: str, reason: str) -> None:
    """Текст Google в 300 знаков — целиком, в 301 — 299 знаков и «…»."""
    google.serve(refused(400, google_error(400, "INVALID_ARGUMENT", text, "NEW")))
    assert (await measured()).reason == reason


@pytest.mark.parametrize(
    ("status", "retry"),
    [(299, False), (300, True), (399, True), (400, False), (499, False), (503, True)],
)
async def test_bare_status_retries_on_redirect_and_5xx_only(
    google: Google, status: int, retry: bool
) -> None:
    """Пустое тело без маркера: перенаправление и 5xx — повтор, прочее — нет; причина — код."""
    google.serve(Reply(status, b""))
    assert bare(await measured()) == failed(Kind.API, f"PageSpeed ответил {status}", retry=retry)


async def test_details_without_reason_are_skipped(google: Google) -> None:
    """Строки `details` не объектом и без `reason` пропускаются, причина дальше — читается;
    JSON без `error` — текст тела."""
    error = google_error(400, "INVALID_ARGUMENT", "API key not valid.")
    error["error"]["details"] = [5, {}, {"reason": "API_KEY_INVALID"}]
    google.serve(refused(400, error), Reply(400, b"[1]", JSON))
    assert (await measured()).kind == Kind.KEY
    assert bare(await measured()) == failed(Kind.API, "[1]", retry=False)


@pytest.mark.parametrize(
    "reason",
    [
        "API_KEY_IP_ADDRESS_BLOCKED",
        "API_KEY_SERVICE_BLOCKED",
        "API_KEY_HTTP_REFERRER_BLOCKED",
        "API_KEY_ANDROID_APP_BLOCKED",
        "API_KEY_IOS_APP_BLOCKED",
    ],
)
async def test_restricted_key_stops_the_stage(google: Google, reason: str) -> None:
    """Ключ с ограничением — по адресу, сервису, сайту, приложению — отказ ключа со стопом, как
    негодный: слова свои, адреса сервера из текста Google в причине нет."""
    message = "The provided API key has an IP address restriction: 192.0.2.10"
    google.serve(refused(403, google_error(403, "PERMISSION_DENIED", message, reason)))
    read = bare(await measured())
    assert read == failed(Kind.KEY, "ключ PageSpeed не принят Google", retry=False, stop=True)


async def test_long_list_and_dict_are_cleaned_in_place(google: Google) -> None:
    """Длинный список и словарь в ответе: ключ и снимки — метками на своих местах, прочее — как
    пришло, порядок полей прежний; вложенное в них вычищено тоже."""
    shot, size = "data:image/jpeg;base64,AAAA", 3000
    data = answer_l()
    data["rows"] = [[n, f"{n} {K}", shot, {"deep": K}][n % 4] for n in range(size)]
    data["named"] = {f"f{n}": [n, f"{n} {K}", shot, [K, n]][n % 4] for n in range(size)}
    google.serve(ok(data))
    copy = (await measured()).copy
    assert copy is not None
    saved = json.loads(gzip.decompress(copy))
    assert saved["rows"] == [
        [n, f"{n} ключ", "снимок снят", {"deep": "ключ"}][n % 4] for n in range(size)
    ]
    assert list(saved["named"].items()) == [
        (f"f{n}", [n, f"{n} ключ", "снимок снят", ["ключ", n]][n % 4]) for n in range(size)
    ]


@pytest.mark.parametrize(("code", "retry"), [("PROTOCOL_TIMEOUT", True), ("NO_ERROR", None)])
async def test_runtime_codes(google: Google, code: str, retry: bool | None) -> None:
    """`PROTOCOL_TIMEOUT` — повтор; `NO_ERROR` — удача, замер «измерена»; у ответа 200 с ошибкой
    Lighthouse копия есть."""
    data = answer_l()
    data[LH]["runtimeError"] = {"code": code, "message": ""}
    google.serve(ok(data))
    read = await measured()
    if retry is None:
        assert bare(read) == read_l()
    else:
        assert (read.kind, read.retry, read.copy is not None) == (Kind.LIGHTHOUSE, retry, True)


async def test_lighthouse_notes_and_scripts_row(google: Google) -> None:
    """Ошибка аудита без текста — «Lighthouse: ошибка»; долгие задачи «неприменимо»; сводка без
    строки `script`, со строкой не объектом — веса скриптов нет."""
    data = answer_l()
    found = data[LH]["audits"]
    found["total-blocking-time"] = {"scoreDisplayMode": "error"}
    found["long-tasks"] = {"scoreDisplayMode": "notApplicable"}
    found["resource-summary"]["details"]["items"] = [5, {"resourceType": "total"}]
    google.serve(ok(data))
    lab = replace(
        LAB_L,
        tbt=Metric(None, "Lighthouse: ошибка"),
        long_tasks=Metric(None, "Lighthouse: неприменимо"),
        script_weight=Metric(None, "Lighthouse не дал диагностики"),
    )
    assert bare(await measured()) == read_l(lab=lab)


async def test_fallback_keeps_the_site_block_when_both_came(google: Google) -> None:
    """`origin_fallback` при обоих блоках: поле сайта — из блока сайта, а не страницы."""
    data = answer_l()
    data["loadingExperience"]["origin_fallback"] = True
    google.serve(ok(data))
    read = bare(await measured())
    gone = Metric(None, "Google дал данные сайта")
    assert (read.page, read.origin, read.origin_fallback) == (
        Crux(gone, gone, gone, gone),
        SITE_L,
        True,
    )


async def test_fallback_without_site_data(google: Google) -> None:
    """`origin_fallback` без метрик и без блока сайта — у обоих полей значения нет."""
    data = answer_l()
    del data["originLoadingExperience"]
    data["loadingExperience"] = {"origin_fallback": True}
    google.serve(ok(data))
    read = bare(await measured())
    site, none = Metric(None, "Google дал данные сайта"), Metric(None, "у CrUX нет данных по сайту")
    assert (read.page, read.origin) == (Crux(site, site, site, site), Crux(none, none, none, none))


async def test_copy_has_no_time_and_key_header_keeps_its_name(google: Google) -> None:
    """У сжатой копии время в заголовке gzip — ноль: одни данные — одни байты в любую секунду;
    заголовок ключа уходит под своим именем."""
    copy = (await measured()).copy
    assert copy is not None and copy[4:8] == bytes(4)
    assert (b"X-Goog-Api-Key", K.encode()) in google.requests[0].headers.raw


async def test_plain_refusal_with_broken_bytes_and_the_key(google: Google) -> None:
    """Ответ 4xx не JSON, байты не UTF-8 и ключ в тексте — знак замены и метка «ключ»."""
    google.serve(Reply(404, b"\xff " + K.encode() + b" gone", {"Content-Type": "text/plain"}))
    assert bare(await measured()) == failed(Kind.API, "\ufffd ключ gone", retry=False)


async def test_key_in_a_field_name_is_labelled_in_the_copy(google: Google) -> None:
    """Ключ в имени поля ответа — меткой и в копии."""
    data = answer_l()
    data[LH][f"x-{K}"] = 1
    google.serve(ok(data))
    copy = (await measured()).copy
    assert copy is not None
    text = gzip.decompress(copy).decode()
    assert (K in text, json.loads(text)[LH]["x-ключ"]) == (False, 1)


async def test_failure_without_text_is_named_by_class(google: Google) -> None:
    """Сбой с пустым текстом — имя класса."""
    google.serve(httpx.ConnectError(""))
    assert bare(await measured()) == failed(Kind.NETWORK, "ConnectError", retry=True)


async def test_body_cap_in_mib_with_a_comma(
    google: Google, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Потолок обхода в полтора МиБ — «больше 1,5 МиБ»."""
    monkeypatch.setattr(
        config, "crawl", config.crawl.model_copy(update={"max_response_bytes": 3 * 2**19})
    )
    google.serve(Reply(200, b" " * 2**21, JSON))
    assert bare(await measured()) == failed(
        Kind.TOO_BIG, "ответ PageSpeed больше 1,5 МиБ", retry=False
    )


@pytest.mark.parametrize(
    ("url", "why"),
    [
        ("https://[::1/", "адрес замера — только http или https с хостом"),
        ("https:///page", "адрес замера — только http или https с хостом"),
        ("https://name" + "@site.example/", "адрес замера — без имени и пароля"),
        (PAGE + "я" * 1100, "адрес замера длиннее 2048 байт"),
    ],
)
async def test_url_edges_refused(google: Google, url: str, why: str) -> None:
    """Адрес, который не разбирается, без хоста и длиннее 2048 байт при меньшем числе знаков."""
    with pytest.raises(ValueError, match=f"^{why}$"):
        await measured(url)
    assert google.requests == []


#: Хвост адреса в 2048 байт — без длинных повторов одной буквы: адрес уходит в журнал httpx, а
#: 64 «a» подряд — тестовый секрет других тестов, и страж исполнения судит такой журнал утечкой.
LONG_TAIL = ("0123456789" * 205)[: 2048 - len(PAGE)]


@pytest.mark.parametrize("url", ["http://site.example/", PAGE + LONG_TAIL])
async def test_url_edges_accepted(google: Google, url: str) -> None:
    """`http` и адрес ровно в 2048 байт — замер идёт."""
    assert (await measured(url)).url == url
    assert len(google.requests) == 1


async def test_key_goes_to_log_redaction_and_seconds_count(google: Google) -> None:
    """После замера ключ — в вычистке журнала; секунды — не меньше задержки ответа."""
    google.serve(replace(ok(), delay=0.05))
    read = await measured()
    assert redact(f"x {K}") == f"x {MASK}"
    assert 0.05 <= read.seconds < 5


@pytest.mark.parametrize(
    ("raw", "expected"), [(" desktop , mobile", ("mobile", "desktop")), ("desktop,", ("desktop",))]
)
def test_strategies_with_spaces_and_empty_parts(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: tuple[str, ...]
) -> None:
    """Пробелы по краям и пустые части списка стратегий не мешают."""
    monkeypatch.setenv("PSI_STRATEGIES", raw)
    assert config.PsiSettings().strategies == expected


@pytest.mark.parametrize(
    ("raw", "why"),
    [
        (
            "tablet, tv,mobile",
            "стратегии PageSpeed — mobile и desktop через запятую, а не «tablet, tv»",
        ),
        (" , ", "пусто — назовите mobile, desktop или обе через запятую"),
    ],
)
def test_strategies_refusal_names_every_stranger(
    monkeypatch: pytest.MonkeyPatch, raw: str, why: str
) -> None:
    """Отказ называет все чужие имена; одни запятые и пробелы — пусто."""
    monkeypatch.setenv("PSI_STRATEGIES", raw)
    with pytest.raises(ValueError, match=why):
        config.PsiSettings()


def test_kinds_are_the_spec_list() -> None:
    """Виды отказа — по спеке и по порядку: отказы замера, затем «ключа нет» и «предел этапа»,
    которые пишет этап; проверка колонки вида в базе берёт этот список целиком."""
    assert [kind.value for kind in Kind] == [
        "network",
        "too_big",
        "api",
        "key",
        "quota",
        "quota_day",
        "lighthouse",
        "form",
        "key_missing",
        "deadline",
    ]


#: Знаки, которые JSON несёт кодом, а запись не примет: NUL и одинокие суррогаты.
UNFIT = ["\x00", "\ud800", "\udfff"]


@pytest.mark.parametrize("sign", UNFIT, ids=["nul", "high", "low"])
async def test_unfit_signs_are_replaced_in_the_value_and_the_copy(
    google: Google, sign: str
) -> None:
    """NUL и одинокий суррогат в ответе Google: замер не падает, в адресе Lighthouse, примечании,
    адресе CrUX, имени поля и копии на их месте — знак замены; годная пара суррогатов цела."""
    data = answer_l(f"{PAGE}{sign}")
    data[LH]["audits"]["largest-contentful-paint"] = {
        "scoreDisplayMode": "error",
        "errorMessage": f"a{sign}b",
    }
    data[LH][f"x{sign}"] = "\U0001f600"
    google.serve(ok(data))
    read = await measured()
    assert (read.outcome, read.final_url) == ("measured", f"{PAGE}\ufffd")
    assert read.lab is not None and read.lab.lcp == Metric(None, "Lighthouse: a\ufffdb")
    assert read.page is not None and read.page.url == f"{PAGE}\ufffd"
    assert read.copy is not None
    kept = json.loads(gzip.decompress(read.copy).decode())
    assert (kept["lighthouseResult"]["x\ufffd"], sign in json.dumps(kept, ensure_ascii=False)) == (
        "\U0001f600",
        False,
    )


@pytest.mark.parametrize("sign", UNFIT, ids=["nul", "high", "low"])
async def test_unfit_signs_are_replaced_in_a_refusal(google: Google, sign: str) -> None:
    """Те же знаки в тексте отказа Google и в теле не JSON — знак замены: причину запишет база."""
    google.serve(refused(400, google_error(400, "INVALID_ARGUMENT", f"a{sign}b {K}")))
    assert bare(await measured()) == failed(Kind.API, "a\ufffdb ключ", retry=False)


async def test_nul_in_a_plain_refusal_is_replaced(google: Google) -> None:
    """NUL в теле отказа не JSON — знак замены."""
    google.serve(Reply(404, b"gone\x00now", {"Content-Type": "text/plain"}))
    assert bare(await measured()) == failed(Kind.API, "gone\ufffdnow", retry=False)


def test_stop_reasons_name_their_kind() -> None:
    """Причины стопа и их виды — по таблице спеки: так закрытие остатка узнаёт вид."""
    assert STOPS == {
        "ключ PageSpeed не принят Google": Kind.KEY,
        "API PageSpeed Insights не включён в проекте Google ключа": Kind.KEY,
        "квота PageSpeed на сутки исчерпана": Kind.QUOTA_DAY,
    }
