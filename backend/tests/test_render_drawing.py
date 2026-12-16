"""Отрисовка службы browser (К5) без Chromium: браузер, контекст, страница и маршрут — подставные,
классы ошибок — свои. Здесь судится логика `drawing.py`; запуск Playwright и настоящий Chromium —
тесты `chromium` в образе службы."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

import pytest

from ai_geo_audit.render import drawing, protocol

URL = "https://site.example/page"
MARKUP = "<h1>a</h1>"
VIEW = protocol.View(width=320, height=240)


class FakeBrowserError(Exception):
    """Сбой браузера."""


class FakeTimeoutError(FakeBrowserError):
    """Срок шага — подкласс сбоя, как у Playwright."""


ERRORS = drawing.BrowserErrors(timeout=FakeTimeoutError, failure=FakeBrowserError)


class FakePage:
    """Страница: шаги по порядку; `fails` — шаг и ошибка, которую он бросает."""

    def __init__(self, content: str = "<p>я</p>", fails: tuple[str, Exception] | None = None):
        self.calls: list[tuple[str, object, dict[str, object]]] = []
        self._content = content
        self._fails = fails

    def _step(self, name: str, arg: object, options: dict[str, object]) -> None:
        self.calls.append((name, arg, options))
        if self._fails is not None and self._fails[0] == name:
            raise self._fails[1]

    async def goto(self, url: str, **options: object) -> None:
        self._step("goto", url, options)

    async def content(self) -> str:
        self._step("content", None, {})
        return self._content

    async def screenshot(self, **options: object) -> bytearray:
        self._step("screenshot", None, options)
        return bytearray(b"PNG")


class FakeContext:
    """Контекст: перехваты, одна страница, счёт закрытий; `close_error` — ошибка закрытия."""

    def __init__(self, page: FakePage, close_error: Exception | None = None) -> None:
        self.page = page
        self.routes: list[tuple[str, Any]] = []
        self.closed = 0
        self._close_error = close_error

    async def route(self, pattern: str, handler: Any) -> None:
        self.routes.append((pattern, handler))

    async def new_page(self) -> FakePage:
        return self.page

    async def close(self) -> None:
        self.closed += 1
        if self._close_error is not None:
            raise self._close_error


class FakeBrowser:
    """Браузер: один контекст на всё, параметры каждого `new_context` по порядку."""

    def __init__(self, context: FakeContext) -> None:
        self.context = context
        self.options: list[dict[str, object]] = []

    async def new_context(self, **options: object) -> FakeContext:
        self.options.append(options)
        return self.context


class FakeRoute:
    """Запрос страницы под перехватом: навигация или нет; ответы — по порядку."""

    def __init__(self, navigation: bool) -> None:
        self.request = SimpleNamespace(is_navigation_request=lambda: navigation)
        self.answers: list[tuple[str, object]] = []

    async def fulfill(self, **options: object) -> None:
        self.answers.append(("fulfill", options))

    async def abort(self, code: str) -> None:
        self.answers.append(("abort", code))


def drawn_by(page: FakePage, close_error: Exception | None = None) -> tuple[Any, FakeContext]:
    context = FakeContext(page, close_error)
    return FakeBrowser(context), context


def request(markup: str | None = MARKUP) -> protocol.Render:
    return protocol.Render(url=URL, markup=markup, view=VIEW)


def test_the_context_has_the_view_window_scale_one_no_workers_and_no_downloads() -> None:
    """Контекст отрисовки — окно вида в CSS px, масштаб 1, service worker закрыт, загрузок нет."""
    assert drawing.context_options(VIEW) == {
        "viewport": {"width": 320, "height": 240},
        "device_scale_factor": 1,
        "service_workers": "block",
        "accept_downloads": False,
    }


async def test_a_render_is_dom_and_first_screen_in_its_own_closed_context() -> None:
    """Отрисовка — в новом контексте с параметрами вида: перехват всех запросов, загрузка адреса до
    `load` со сроком шага, DOM текстом UTF-8 и снимок PNG со сроком; контекст закрыт один раз."""
    page = FakePage()
    browser, context = drawn_by(page)
    result = await drawing.Drawing(browser, ERRORS).render(request())
    assert result == protocol.Result(
        outcome=protocol.Outcome.RENDERED,
        reason=None,
        marks=(),
        dom="<p>я</p>".encode(),
        screen=b"PNG",
    )
    assert type(result.screen) is bytes
    assert browser.options == [drawing.context_options(VIEW)]
    assert [pattern for pattern, _ in context.routes] == ["**/*"]
    assert page.calls == [
        ("goto", URL, {"wait_until": "load", "timeout": drawing.PAGE_MS}),
        ("content", None, {}),
        ("screenshot", None, {"type": "png", "timeout": drawing.PAGE_MS}),
    ]
    assert drawing.PAGE_MS == 30_000
    assert context.closed == 1


async def test_a_dom_with_a_lone_surrogate_is_encoded_with_replacement() -> None:
    """DOM с одиночной суррогатной половиной не роняет отрисовку: знак заменён `?`."""
    browser, _ = drawn_by(FakePage(content="a\ud800b"))
    result = await drawing.Drawing(browser, ERRORS).render(request())
    assert result.dom == b"a?b"


@pytest.mark.parametrize("step", ["goto", "content", "screenshot"])
async def test_a_step_timeout_is_the_timeout_outcome_and_the_context_is_closed(
    step: str, caplog: pytest.LogCaptureFixture
) -> None:
    """Срок любого шага — исход «срок» без причины, DOM и снимка, без строки журнала; контекст
    закрыт. Срок — подкласс сбоя, и разбирается раньше него."""
    browser, context = drawn_by(FakePage(fails=(step, FakeTimeoutError("t"))))
    with caplog.at_level(logging.WARNING, logger=drawing.__name__):
        result = await drawing.Drawing(browser, ERRORS).render(request())
    assert result == protocol.Result(
        outcome=protocol.Outcome.TIMEOUT, reason=None, marks=(), dom=b"", screen=b""
    )
    assert caplog.records == []
    assert context.closed == 1


async def test_a_browser_failure_is_the_failed_outcome_logged_by_its_type(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Сбой браузера — исход «сбой отрисовки» с причиной «браузер», строка журнала с типом ошибки
    полем, а не текстом; контекст закрыт."""
    browser, context = drawn_by(FakePage(fails=("goto", FakeBrowserError("адрес"))))
    with caplog.at_level(logging.WARNING, logger=drawing.__name__):
        result = await drawing.Drawing(browser, ERRORS).render(request())
    assert result == protocol.Result(
        outcome=protocol.Outcome.FAILED,
        reason=protocol.Reason.BROWSER,
        marks=(),
        dom=b"",
        screen=b"",
    )
    assert [(r.levelno, r.getMessage(), getattr(r, "error", None)) for r in caplog.records] == [
        (logging.WARNING, drawing.FAILED, "FakeBrowserError")
    ]
    assert "адрес" not in caplog.text
    assert context.closed == 1


async def test_a_foreign_error_goes_out_and_the_context_is_still_closed() -> None:
    """Ошибка не браузера — наружу, исходом её не прячут; контекст закрыт и тогда."""
    browser, context = drawn_by(FakePage(fails=("content", RuntimeError("свой"))))
    with pytest.raises(RuntimeError, match="свой"):
        await drawing.Drawing(browser, ERRORS).render(request())
    assert context.closed == 1


async def test_a_browser_failure_on_close_keeps_the_result() -> None:
    """Сбой браузера на закрытии контекста итог не отменяет; чужая ошибка закрытия — наружу."""
    browser, _ = drawn_by(FakePage(), close_error=FakeBrowserError("closed"))
    result = await drawing.Drawing(browser, ERRORS).render(request())
    assert result.outcome is protocol.Outcome.RENDERED
    browser, _ = drawn_by(FakePage(), close_error=RuntimeError("свой"))
    with pytest.raises(RuntimeError, match="свой"):
        await drawing.Drawing(browser, ERRORS).render(request())


async def test_the_markup_goes_once_to_the_first_navigation_and_the_rest_is_blocked() -> None:
    """Перехват: запрос не навигации — отказ, разметка ждёт; первая навигация — разметка документом
    HTML с кодом 200; вторая навигация — отказ."""
    browser, context = drawn_by(FakePage())
    await drawing.Drawing(browser, ERRORS).render(request())
    answer = context.routes[0][1]
    routes = [FakeRoute(navigation=False), FakeRoute(navigation=True), FakeRoute(navigation=True)]
    for route in routes:
        await answer(route)
    assert [route.answers for route in routes] == [
        [("abort", "blockedbyclient")],
        [("fulfill", {"status": 200, "content_type": "text/html; charset=utf-8", "body": MARKUP})],
        [("abort", "blockedbyclient")],
    ]


async def test_without_markup_every_request_is_blocked() -> None:
    """Без разметки отклонена и навигация: служба в сеть не ходит."""
    document = drawing.Document(None)
    route = FakeRoute(navigation=True)
    await document.answer(route)
    assert route.answers == [("abort", "blockedbyclient")]
