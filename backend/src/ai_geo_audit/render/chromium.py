"""Chromium службы (К5): без окна, песочница включена — константой, без ключа и флага, что её
выключает. На сессию — свой процесс браузера, на отрисовку — свой контекст.

«Отрисуй» с разметкой — разметка уходит браузеру документом по адресу запроса: первая навигация
получает её из перехвата; каждый прочий запрос страницы отклонён — в Ч4.7а запросов к worker нет, а
сама служба в сеть не ходит. Итог — DOM и снимок первого экрана PNG размера окна вида.

Playwright — лениво, при запуске: модуль импортируют и там, где его нет. Исполняемый файл — из
`RENDER_CHROMIUM_PATH` (пакет Debian в образе); не задан — Chromium самого Playwright (машина теста,
джоба `chromium` CI)."""

from __future__ import annotations

import contextlib
import logging
from collections.abc import AsyncIterator
from typing import Any, Final

from ai_geo_audit.render import protocol
from ai_geo_audit.render.config import chromium_path

log = logging.getLogger(__name__)

#: Срок шага отрисовки — загрузка документа, снимок, мс.
PAGE_MS: Final = 30_000
#: Сбой браузера на отрисовке — строка журнала; тип ошибки — полем.
FAILED: Final = "сбой браузера на отрисовке"


class Chromium:
    """Браузер сессии: каждая отрисовка — в своём контексте, контекст закрывается после неё."""

    def __init__(self, browser: Any) -> None:
        self._browser = browser

    async def render(self, request: protocol.Render) -> protocol.Result:
        """Итог отрисовки; срок — «срок», ошибка браузера — «сбой отрисовки»: исход, а не падение
        сессии."""
        from playwright.async_api import Error as BrowserError
        from playwright.async_api import TimeoutError as PageTimeout

        context = await self._browser.new_context(
            viewport={"width": request.view.width, "height": request.view.height},
            device_scale_factor=1,
            service_workers="block",
            accept_downloads=False,
        )
        try:
            return await _drawn(context, request)
        except PageTimeout:
            return _empty(protocol.Outcome.TIMEOUT, None)
        except BrowserError as error:
            log.warning(FAILED, extra={"error": type(error).__name__})
            return _empty(protocol.Outcome.FAILED, protocol.Reason.BROWSER)
        finally:
            with contextlib.suppress(BrowserError):
                await context.close()


class _Document:
    """Перехват контекста: первая навигация — разметка документом; прочие запросы — отказ."""

    def __init__(self, markup: str | None) -> None:
        self._markup = markup

    async def answer(self, route: Any) -> None:
        if self._markup is not None and route.request.is_navigation_request():
            markup, self._markup = self._markup, None
            await route.fulfill(status=200, content_type="text/html; charset=utf-8", body=markup)
            return
        await route.abort("blockedbyclient")


async def _drawn(context: Any, request: protocol.Render) -> protocol.Result:
    await context.route("**/*", _Document(request.markup).answer)
    page = await context.new_page()
    await page.goto(request.url, wait_until="load", timeout=PAGE_MS)
    dom = str(await page.content()).encode("utf-8", "replace")
    screen = bytes(await page.screenshot(type="png", timeout=PAGE_MS))
    return protocol.Result(
        outcome=protocol.Outcome.RENDERED, reason=None, marks=(), dom=dom, screen=screen
    )


def _empty(outcome: protocol.Outcome, reason: protocol.Reason | None) -> protocol.Result:
    return protocol.Result(outcome=outcome, reason=reason, marks=(), dom=b"", screen=b"")


@contextlib.asynccontextmanager
async def chromium() -> AsyncIterator[Chromium]:
    """Chromium на сессию: без окна, песочница включена; по выходу — закрыт вместе с драйвером."""
    from playwright.async_api import async_playwright

    async with async_playwright() as driver:
        browser = await driver.chromium.launch(
            executable_path=chromium_path(), headless=True, chromium_sandbox=True
        )
        try:
            yield Chromium(browser)
        finally:
            await browser.close()
