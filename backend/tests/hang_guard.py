"""Сторож от зависания: тест, чей цикл не кончается, падает `TimeoutError` своей причиной, а не
уходит в срок порчи mutmut, — порча без вердикта кончает долю CI красной: «не просудил ничего»
(CI №79: порчи 31 и 32 `_member` разбора карты, порча 16 `_next_member` распаковки)."""

from __future__ import annotations

import contextlib
import signal
from collections.abc import Iterator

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

_BODY_WATCHED: set[object] = set()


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
