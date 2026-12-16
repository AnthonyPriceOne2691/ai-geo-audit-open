"""Сторож от зависания: тест, чей цикл не кончается, падает `TimeoutError` своей причиной, а не
уходит в срок порчи mutmut, — порча без вердикта кончает долю CI красной: «не просудил ничего»
(CI №79: порчи 31 и 32 `_member` разбора карты, порча 16 `_next_member` распаковки).

Модулям тестов воркера сигнал не годится: rq на каждой задаче ставит свой обработчик SIGALRM и
снимает его. Их сторож — `hang_dump`: поток `faulthandler`, стеки всех потоков в настоящий поток
ошибок и выход процесса с кодом 1 — mutmut считает такую порчу убитой, а не сроком."""

from __future__ import annotations

import contextlib
import faulthandler
import os
import signal
from collections.abc import Iterator

import pytest

#: Срок сторожа каждого теста модулей разбора и распаковки, с: их тесты идут до 1,4 с и под
#: батутами mutmut (A572, CI №79), срок порчи у mutmut — не меньше 15 с. Сторожа памяти —
#: `BODY_WATCH`.
WATCH = 10

#: Срок сторожей памяти — тестов с телом до 10 МиБ под `tracemalloc`, с. Под `--cov` они идут до
#: 10 с здесь и дольше 10 с в CI (CI №79, 2026-12-08: текстовая карта, «пустые записи», `<!`), под
#: батутами mutmut в фазе статистики — до 16,4 с здесь; ожидаемое в CI — до 26 с, рамка — не меньше
#: трёх ожидаемых (решение 2026-12-07). Срок порчи у их функций выше: в оценку mutmut входят сами
#: сторожа.
BODY_WATCH = 90

#: Срок сторожа модулей тестов воркера, с: почти впятеро выше самого долгого их теста, 12,4 с.
#: Порчу, что висит, сторож кончает раньше срока mutmut, 15 × (оценка тестов порчи + 1) с, при
#: оценке больше 3 с; при меньшей её снимает сам mutmut. Замер — decisions Ч4.1б.
WORKER_WATCH = 60

_BODY_WATCHED: set[object] = set()
#: Копия настоящего потока ошибок, снятая в `pytest_configure`: перехват pytest тогда снят.
_REAL_STDERR: list[int] = []


def body_watched[T](test: T) -> T:
    """Помета сторожа памяти: `watch_of` даёт ему срок `BODY_WATCH`, а не `WATCH`."""
    _BODY_WATCHED.add(test)
    return test


def watch_of(test: object) -> float:
    """Срок сторожа теста: `BODY_WATCH` — помеченному `body_watched`, прочим — `WATCH`."""
    return BODY_WATCH if test in _BODY_WATCHED else WATCH


@contextlib.contextmanager
def no_hang(seconds: float) -> Iterator[None]:
    """Сторож: дольше `seconds` по стенным часам — `TimeoutError`, тест падает сразу, а не уходит
    в срок порчи mutmut. В конце — прежний обработчик сигнала, таймер снят."""

    def fire(_signum: int, _frame: object) -> None:
        raise TimeoutError(f"дольше {seconds:g} с — цикл не кончается")

    previous = signal.signal(signal.SIGALRM, fire)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def pytest_configure() -> None:
    """Копия потока ошибок до тестов: под перехватом pytest поток ошибок — файл, и стеки пропали бы
    с выходом процесса. Под mutmut сессий в процессе несколько — прежняя копия закрывается."""
    while _REAL_STDERR:
        os.close(_REAL_STDERR.pop())
    _REAL_STDERR.append(os.dup(2))


@contextlib.contextmanager
def dump_on_hang(seconds: float) -> Iterator[None]:
    """Сторож без сигнала: дольше `seconds` — стеки всех потоков в копию потока ошибок и выход
    процесса с кодом 1. Таймер у `faulthandler` один на процесс — в конце он снят."""
    stream = _REAL_STDERR[-1] if _REAL_STDERR else 2
    faulthandler.dump_traceback_later(seconds, exit=True, file=stream)
    try:
        yield
    finally:
        faulthandler.cancel_dump_traceback_later()


@pytest.fixture
def hang_dump() -> Iterator[None]:
    """Сторож модулей тестов воркера на весь тест — подготовку, вызов и уборку после себя;
    подключается строкой `pytestmark = pytest.mark.usefixtures("hang_dump")`."""
    with dump_on_hang(WORKER_WATCH):
        yield
