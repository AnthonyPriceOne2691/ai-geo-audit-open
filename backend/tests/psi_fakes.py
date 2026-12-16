"""Подделка PageSpeed Insights для тестов Ч4.8а. Ответ Л собирается кодом по форме живой записи, без
самой записи: в git не идут ни адрес чужого сайта, ни снимки экрана. Ошибки Google — формой его
ошибок API (`error.code`, `message`, `status`, `details[].reason`). Google встаёт внутренним
транспортом клиента защиты Ч4.1а с ложным DNS (`install_google`); ответы — по порядку запросов,
последний повторяется; у ответа код, тело, заголовки и задержка — или исключение вместо ответа."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from typing import Any

import httpx
import pytest
from net_fakes import install_dns

from ai_geo_audit import config
from ai_geo_audit.net import transport
from ai_geo_audit.speed.psi import measure, psi_client
from ai_geo_audit.speed.psi_parse import Crux, Kind, Lab, Metric, Outcome, SpeedRead

#: Ключ теста — метка не в форме ключа Google: ни сканер секретов, ни читатель не примут её за
#: настоящий; 39 знаков ASCII, как у ключа.
K = "psi-test-label-not-a-real-google-key-01"
#: Страница замера.
PAGE = "https://site.example/"
#: Хост и путь API — ключ ответов подделки.
API_HOST = "www.googleapis.com"
API_PATH = "/pagespeedonline/v5/runPagespeed"
#: Снимок экрана в ответе — строка `data:image/…`.
SHOT = "data:image/jpeg;base64,c25pbW9r"


def numeric(value: float) -> dict[str, Any]:
    """Аудит Lighthouse с числом."""
    return {"scoreDisplayMode": "numeric", "score": 0.9, "numericValue": value}


def crux(url: str, lcp: int, cls: int, inp: int, ttfb: int, category: str) -> dict[str, Any]:
    """Блок поля CrUX: p75 четырёх метрик (CLS — сотыми, как у Google) и категория."""
    values = {
        "LARGEST_CONTENTFUL_PAINT_MS": lcp,
        "CUMULATIVE_LAYOUT_SHIFT_SCORE": cls,
        "INTERACTION_TO_NEXT_PAINT": inp,
        "EXPERIMENTAL_TIME_TO_FIRST_BYTE": ttfb,
    }
    metrics = {name: {"percentile": p75, "category": category} for name, p75 in values.items()}
    return {"id": url, "metrics": metrics, "overall_category": category}


def answer_l(final_url: str = PAGE) -> dict[str, Any]:
    """Ответ Л: лаборатория — LCP 2400 мс, CLS 0,05, ответ сервера 320 мс, TBT 150 мс, вес
    1 843 712 байт, две долгие задачи, скрипты — 412 000 байт; поле страницы — 2600, 8, 180, 700;
    поле сайта — 2900, 12, 210, 830; три снимка экрана."""
    return {
        "id": PAGE,
        "analysisUTCTimestamp": "2026-12-11T10:00:00.000Z",
        "loadingExperience": crux(final_url, 2600, 8, 180, 700, "AVERAGE"),
        "originLoadingExperience": crux("https://site.example", 2900, 12, 210, 830, "SLOW"),
        "lighthouseResult": {
            "requestedUrl": PAGE,
            "finalUrl": final_url,
            "lighthouseVersion": "12.6.0",
            "audits": {
                "largest-contentful-paint": numeric(2400),
                "cumulative-layout-shift": numeric(0.05),
                "server-response-time": numeric(320),
                "total-blocking-time": numeric(150),
                "total-byte-weight": numeric(1_843_712),
                "long-tasks": {"details": {"items": [{"duration": 120}, {"duration": 80}]}},
                "resource-summary": {
                    "details": {
                        "items": [
                            {"resourceType": "script", "transferSize": 412_000},
                            {"resourceType": "total", "transferSize": 1_843_712},
                        ]
                    }
                },
                "final-screenshot": {"details": {"type": "screenshot", "data": SHOT}},
                "screenshot-thumbnails": {"details": {"items": [{"data": SHOT}]}},
            },
            "fullPageScreenshot": {"screenshot": {"data": SHOT}},
        },
    }


def google_error(code: int, status: str, message: str, reason: str | None = None) -> dict[str, Any]:
    """Ошибка API Google: код, текст, статус и причина в `details` (`ErrorInfo`)."""
    error: dict[str, Any] = {"code": code, "message": message, "status": status}
    if reason is not None:
        error["details"] = [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason}]
    return {"error": error}


@dataclass(frozen=True)
class Reply:
    """Ответ Google: код, тело, заголовки, задержка до ответа в секундах."""

    status: int = 200
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    delay: float = 0.0


def ok(data: dict[str, Any] | None = None, **headers: str) -> Reply:
    """200 с JSON — по умолчанию ответ Л."""
    body = json.dumps(answer_l() if data is None else data).encode()
    return Reply(200, body, {"Content-Type": "application/json", **headers})


def refused(status: int, data: dict[str, Any]) -> Reply:
    """Ошибка Google с JSON."""
    return Reply(status, json.dumps(data).encode(), {"Content-Type": "application/json"})


class Google(httpx.AsyncBaseTransport):
    """API PageSpeed: `replies` — ответы по порядку, последний повторяется; `requests` — запросы,
    дошедшие до внутреннего транспорта; `meanwhile` — что происходит, пока Google отвечает, по
    номеру запроса с 1. Чужой хост или путь — `KeyError`: тест его не называл."""

    def __init__(self) -> None:
        self.replies: list[Reply | BaseException] = [ok()]
        self.requests: list[httpx.Request] = []
        self.meanwhile: Callable[[int], Awaitable[None]] | None = None

    @property
    def asked(self) -> list[str]:
        """Запросы по порядку: «стратегия:адрес страницы»."""
        return [f"{r.url.params['strategy']}:{r.url.params['url']}" for r in self.requests]

    def serve(self, *replies: Reply | BaseException) -> None:
        """Ответы по порядку запросов."""
        self.replies = list(replies)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if (request.url.host, request.url.path) != (API_HOST, API_PATH):
            raise KeyError(str(request.url))
        reply = self.replies[min(len(self.requests), len(self.replies) - 1)]
        self.requests.append(request)
        if self.meanwhile is not None:
            await self.meanwhile(len(self.requests))
        if isinstance(reply, BaseException):
            raise reply
        await asyncio.sleep(reply.delay)
        headers = {"Content-Length": str(len(reply.body)), **reply.headers}
        stream = httpx.ByteStream(reply.body)
        return httpx.Response(reply.status, headers=headers, stream=stream, request=request)


def install_google(monkeypatch: pytest.MonkeyPatch) -> Google:
    """Google вместо внутреннего транспорта клиента защиты и ложный DNS на время теста."""
    install_dns(monkeypatch)
    google = Google()
    monkeypatch.setattr(transport, "_public_only_transport", lambda verify: google)
    return google


def psi_set(monkeypatch: pytest.MonkeyPatch, **values: object) -> None:
    """Настройки PSI подменой объекта, мимо границ: срок 0,2 с окружением не задать."""
    monkeypatch.setattr(config, "psi", config.psi.model_copy(update=values))


async def measured(url: str = PAGE, *, strategy: str = "mobile", key: str = K) -> SpeedRead:
    """Один замер своим клиентом PSI."""
    async with psi_client() as client:
        return await measure(client, url, key=key, strategy=strategy)


def bare(read: SpeedRead) -> SpeedRead:
    """Значение без секунд и копии: их тест сверяет отдельно."""
    return replace(read, seconds=0.0, copy=None)


#: Лаборатория, поле страницы и поле сайта ответа Л.
LAB_L = Lab(
    lcp=Metric(2400),
    cls=Metric(0.05),
    server=Metric(320),
    tbt=Metric(150),
    weight=Metric(1_843_712),
    long_tasks=Metric(2),
    script_weight=Metric(412_000),
)
PAGE_L = Crux(Metric(2600), Metric(0.08), Metric(180), Metric(700), "AVERAGE", PAGE)
SITE_L = Crux(Metric(2900), Metric(0.12), Metric(210), Metric(830), "SLOW", "https://site.example")


def read_l(url: str = PAGE, strategy: str = "mobile", **changed: Any) -> SpeedRead:
    """Значение замера ответа Л без секунд и копии; `changed` — поля, что тест меняет."""
    read = SpeedRead(
        url=url,
        strategy=strategy,
        outcome=Outcome.MEASURED,
        final_url=PAGE,
        lab=LAB_L,
        page=PAGE_L,
        origin=SITE_L,
        version="12.6.0",
        analyzed_at="2026-12-11T10:00:00.000Z",
    )
    return replace(read, **changed)


def failed(
    kind: Kind, reason: str, *, retry: bool, stop: bool = False, **changed: Any
) -> SpeedRead:
    """Значение «не измерена» замера `PAGE` стратегией `mobile` без секунд и копии."""
    read = SpeedRead(
        url=PAGE,
        strategy="mobile",
        outcome=Outcome.FAILED,
        reason=reason,
        kind=kind,
        retry=retry,
        stop=stop,
    )
    return replace(read, **changed)
