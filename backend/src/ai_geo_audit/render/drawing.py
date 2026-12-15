"""Отрисовка в браузере сессии (К5) — без импорта Playwright: браузер, контекст, страница и маршрут
приходят объектами Playwright, классы его ошибок — при запуске (`chromium.py`). Логика — здесь, под
тестами с подставными объектами; в `chromium.py` — только запуск Playwright.

Каждая отрисовка — в своём контексте, контекст закрывается после неё. «Отрисуй» с разметкой —
разметка уходит браузеру документом по адресу запроса: первая навигация получает её из перехвата;
каждый прочий запрос страницы отклонён — в Ч4.7а запросов к worker нет, а сама служба в сеть не
ходит. Итог — DOM и снимок первого экрана PNG размера окна вида."""

from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass
from typing import Any, Final

from ai_geo_audit.render import protocol

log = logging.getLogger(__name__)

#: Срок шага отрисовки — загрузка документа, снимок, мс.
PAGE_MS: Final = 30_000
#: Сбой браузера на отрисовке — строка журнала; тип ошибки — полем.
FAILED: Final = "сбой браузера на отрисовке"
#: Ответ на запрос страницы, кроме первой навигации: служба в сеть не ходит.
BLOCKED: Final = "blockedbyclient"
#: Тип документа разметки.
HTML: Final = "text/html; charset=utf-8"


@dataclass(frozen=True)
class BrowserErrors:
    """Классы ошибок браузера: срок шага и прочий сбой; срок — подкласс сбоя."""

    timeout: type[Exception]
    failure: type[Exception]


def context_options(view: protocol.View) -> dict[str, object]:
    """Контекст отрисовки: окно вида, масштаб 1, без service worker и загрузок."""
    return {
        "viewport": {"width": view.width, "height": view.height},
        "device_scale_factor": 1,
        "service_workers": "block",
        "accept_downloads": False,
    }


class Drawing:
    """Браузер сессии: каждая отрисовка — в своём контексте, контекст закрывается после неё."""

    def __init__(self, browser: Any, errors: BrowserErrors) -> None:
        self._browser = browser
        self._errors = errors

    async def render(self, request: protocol.Render) -> protocol.Result:
        """Итог отрисовки; срок — «срок», ошибка браузера — «сбой отрисовки»: исход, а не падение
        сессии."""
        context = await self._browser.new_context(**context_options(request.view))
        try:
            return await drawn(context, request)
        except self._errors.timeout:
            return empty(protocol.Outcome.TIMEOUT, None)
        except self._errors.failure as error:
            log.warning(FAILED, extra={"error": type(error).__name__})
            return empty(protocol.Outcome.FAILED, protocol.Reason.BROWSER)
        finally:
            with contextlib.suppress(self._errors.failure):
                await context.close()


class Document:
    """Перехват контекста: первая навигация — разметка документом; прочие запросы — отказ."""

    def __init__(self, markup: str | None) -> None:
        self._markup = markup

    async def answer(self, route: Any) -> None:
        """Ответ на запрос страницы: разметка — один раз и только навигации, прочее — отказ."""
        if self._markup is not None and route.request.is_navigation_request():
            markup, self._markup = self._markup, None
            await route.fulfill(status=200, content_type=HTML, body=markup)
            return
        await route.abort(BLOCKED)


async def drawn(context: Any, request: protocol.Render) -> protocol.Result:
    """Отрисовка в контексте: перехват всех запросов, загрузка адреса, DOM и снимок окна."""
    await context.route("**/*", Document(request.markup).answer)
    page = await context.new_page()
    await page.goto(request.url, wait_until="load", timeout=PAGE_MS)
    dom = str(await page.content()).encode(errors="replace")  # UTF-8 — умолчание `str.encode`
    screen = bytes(await page.screenshot(type="png", timeout=PAGE_MS))
    return protocol.Result(
        outcome=protocol.Outcome.RENDERED, reason=None, marks=(), dom=dom, screen=screen
    )


def empty(outcome: protocol.Outcome, reason: protocol.Reason | None) -> protocol.Result:
    """Итог без DOM и снимка — срок или сбой."""
    return protocol.Result(outcome=outcome, reason=reason, marks=(), dom=b"", screen=b"")
