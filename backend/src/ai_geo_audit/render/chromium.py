"""Запуск Chromium службы (К5): без окна, песочница включена — константой, без ключа и флага, что
её выключает. На сессию — свой процесс браузера; отрисовка — `drawing.py`, здесь только вызовы
Playwright.

Playwright — лениво, при запуске: модуль импортируют и там, где его нет. Исполняемый файл — из
`RENDER_CHROMIUM_PATH` (пакет Debian в образе); не задан — Chromium самого Playwright."""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator

from ai_geo_audit.render.config import chromium_path
from ai_geo_audit.render.drawing import BrowserErrors, Drawing


@contextlib.asynccontextmanager
async def chromium() -> AsyncIterator[Drawing]:
    """Chromium на сессию: без окна, песочница включена; по выходу — закрыт вместе с драйвером."""
    from playwright.async_api import Error, TimeoutError, async_playwright

    async with async_playwright() as driver:
        browser = await driver.chromium.launch(
            executable_path=chromium_path(), headless=True, chromium_sandbox=True
        )
        try:
            yield Drawing(browser, BrowserErrors(timeout=TimeoutError, failure=Error))
        finally:
            await browser.close()
