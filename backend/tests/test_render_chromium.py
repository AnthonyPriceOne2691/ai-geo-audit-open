"""Запуск Chromium службы (К5) без Chromium: модуль Playwright — подставной в `sys.modules`, там,
где его лениво импортирует `chromium.py`. Здесь судятся вызов запуска, классы ошибок отрисовки и
закрытие браузера; настоящий Chromium и его песочница — тесты `chromium` в образе службы."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any

import pytest
from test_render_drawing import FakePage, drawn_by, request

from ai_geo_audit.render import chromium, protocol
from ai_geo_audit.render.config import CHROMIUM_ENV

DEBIAN = "/usr/bin/chromium"


class FakePlaywrightError(Exception):
    """Сбой Playwright."""


class FakePlaywrightTimeoutError(FakePlaywrightError):
    """Срок шага Playwright — подкласс сбоя, как у настоящего."""


@dataclass
class FakeDriver:
    """`async_playwright()`: вход — драйвер, его `chromium.launch` пишет параметры и отдаёт
    браузер; выход считается."""

    browser: Any
    launches: list[dict[str, object]] = field(default_factory=list)
    exits: int = 0

    @property
    def chromium(self) -> FakeDriver:
        return self

    async def launch(self, **options: object) -> Any:
        self.launches.append(options)
        return self.browser

    async def __aenter__(self) -> FakeDriver:
        return self

    async def __aexit__(self, *_: object) -> None:
        self.exits += 1


@dataclass
class Played:
    """Подставной Playwright: драйвер и счёт закрытий браузера."""

    driver: FakeDriver
    closes: list[str]


def playwright(monkeypatch: pytest.MonkeyPatch, page: FakePage) -> Played:
    """Модуль `playwright.async_api` с драйвером над браузером отрисовки `page`."""
    browser, _ = drawn_by(page)
    closes: list[str] = []

    async def close() -> None:
        closes.append("close")

    browser.close = close
    driver = FakeDriver(browser)
    module = ModuleType("playwright.async_api")
    module.Error, module.TimeoutError = FakePlaywrightError, FakePlaywrightTimeoutError  # type: ignore[attr-defined]
    module.async_playwright = lambda: driver  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "playwright.async_api", module)
    return Played(driver, closes)


@pytest.mark.parametrize(("path", "executable"), [(DEBIAN, DEBIAN), ("", None)])
async def test_the_session_chromium_is_headless_with_the_sandbox_and_the_path_of_the_image(
    monkeypatch: pytest.MonkeyPatch, path: str, executable: str | None
) -> None:
    """К5: Chromium сессии — без окна и с песочницей, исполняемый файл — из `RENDER_CHROMIUM_PATH`
    (пакет Debian образа); пусто — `None`, Chromium ищет сам Playwright. По концу сессии браузер
    закрыт, драйвер — тоже."""
    monkeypatch.setenv(CHROMIUM_ENV, path)
    played = playwright(monkeypatch, FakePage())
    async with chromium.chromium():
        assert played.closes == []
    expected = {"executable_path": executable, "headless": True, "chromium_sandbox": True}
    assert played.driver.launches == [expected]
    assert played.closes == ["close"]
    assert played.driver.exits == 1


@pytest.mark.parametrize(
    ("error", "outcome"),
    [
        (FakePlaywrightTimeoutError("t"), protocol.Outcome.TIMEOUT),
        (FakePlaywrightError("e"), protocol.Outcome.FAILED),
    ],
)
async def test_the_drawing_takes_the_error_classes_of_playwright(
    monkeypatch: pytest.MonkeyPatch, error: Exception, outcome: protocol.Outcome
) -> None:
    """Отрисовка сессии судит ошибки классами Playwright: срок шага — исход «срок», прочий сбой
    браузера — «сбой отрисовки», а не падение сессии."""
    played = playwright(monkeypatch, FakePage(fails=("goto", error)))
    async with chromium.chromium() as drawing:
        result = await drawing.render(request())
    assert result.outcome == outcome
    assert played.closes == ["close"]


async def test_the_browser_is_closed_when_the_session_breaks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Сессия оборвалась исключением — браузер всё равно закрыт, драйвер закрыт, исключение идёт
    дальше."""
    played = playwright(monkeypatch, FakePage())
    with pytest.raises(RuntimeError, match="обрыв"):
        async with chromium.chromium():
            raise RuntimeError("обрыв")
    assert played.closes == ["close"]
    assert played.driver.exits == 1
