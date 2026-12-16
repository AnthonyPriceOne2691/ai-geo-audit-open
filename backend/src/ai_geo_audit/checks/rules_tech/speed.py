"""Правила скорости, веса и JavaScript: `9`, `10`, `11`, `8.4` (Ч5.4а, п. 5–10).

Факты — строки замера Ч4.8 по стратегиям аудита, ключ `speed` (пара П1 спеки Ч5.4): у «измерена» —
лаборатория Lighthouse `lab`, поле CrUX страницы `page` и сайта `origin`, у метрики — `value` и
примечание `note`; у «не измерена» — причина `reason`. Источник метрики — первое, что есть: поле
страницы, поле сайта, лаборатория; поле строки «не измерена» не читается (п. 6). Факты другой
формы — «нет» по своей части, не исключение (п. 3). Числа — `Decimal` без округления у границы:
`float` — через `repr`, мс в с и байты в МБ — сдвигом в точном контексте (вопрос 4 спеки).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Context, Decimal
from typing import Final, NamedTuple

from ai_geo_audit.checks.grade import Bound, grade
from ai_geo_audit.checks.rules_tech.words import amount, cut, detail, shown
from ai_geo_audit.checks.verdict import Basis, Finding, Status
from ai_geo_audit.reference.models import Unit

Facts = Mapping[str, object]
Limits = Mapping[str, Decimal]
#: Источник метрики: часть строки, ключ метрики в ней, источник словами.
Source = tuple[str, str, str]

MEASURED: Final = "measured"
FAILED: Final = "failed"
NO_ROW: Final = "замера нет"
NOT_MEASURED: Final = "не измерена"
FIELD_ONLY: Final = "только поле"
OFF_SAMPLE: Final = "{} меряется на выборке"
LIMIT: Final = "порог {} — {}"
POSITIVE: Final = "больше нуля"
LESS: Final = "меньше {}"
PAGE_FIELD: Final = "поле страницы"
SITE_FIELD: Final = "данные сайта"
LAB: Final = "лаборатория"
SERVER: Final = "лаборатория, ответ сервера"
_EXACT: Final = Context(prec=100)
#: Значение от 10^80 по модулю — чужая форма: показ числа (`words.shown`) ищет до 20 знаков дроби
#: в контексте 100 знаков — без исключения входят не больше 80 целых цифр; модуль — `copy_abs`,
#: без округления контекста.
_HUGE: Final = Decimal("1E+80")
#: Байты в МБ без деления: 2 ** -20 = 5 ** 20 * 10 ** -20.
_FIVES: Final = Decimal(5**20)
_RANK: Final = {Status.OK: 0, Status.ATTENTION: 1, Status.ERROR: 2}


def _seconds(value: Decimal) -> Decimal:
    return value.scaleb(-3, context=_EXACT)


def _megabytes(value: Decimal) -> Decimal:
    return _EXACT.multiply(value, _FIVES).scaleb(-20, context=_EXACT)


def _same(value: Decimal) -> Decimal:
    return value


@dataclass(frozen=True, slots=True)
class Measure:
    """Метрика правила: имя в детали, источники по порядку, перевод в единицу порога, единица
    вывода; порог ошибки (пусто — метрика только в детали) и порог «Внимания» — с ним граница
    ошибки уже плохая; слова, если значения нет нигде, — свои или примечание последнего
    источника."""

    name: str
    sources: tuple[Source, ...]
    scale: Callable[[Decimal], Decimal]
    unit: Unit
    error: str = ""
    attention: str | None = None
    absent: str = ""


def _fields(key: str, *lab: Source) -> tuple[Source, ...]:
    return (("page", key, PAGE_FIELD), ("origin", key, SITE_FIELD), *lab)


LCP: Final = Measure(
    "LCP", _fields("lcp", ("lab", "lcp", LAB)), _seconds, Unit.SECONDS, "lcp_error_s"
)
CLS: Final = Measure("CLS", _fields("cls", ("lab", "cls", LAB)), _same, Unit.NUMBER, "cls_error")
INP: Final = Measure(
    "INP", _fields("inp"), _same, Unit.MILLISECONDS, "inp_error_ms", absent=FIELD_ONLY
)
TTFB: Final = Measure(
    "TTFB", _fields("ttfb", ("lab", "server", SERVER)), _seconds, Unit.SECONDS, "ttfb_error_s"
)
WEIGHT: Final = Measure(
    "вес",
    (("lab", "weight", LAB),),
    _megabytes,
    Unit.MEGABYTES,
    "weight_error_mb",
    attention="weight_norm_mb",
)
TBT: Final = Measure("TBT", (("lab", "tbt", LAB),), _same, Unit.MILLISECONDS, "tbt_error_ms")
SCRIPTS: Final = Measure(
    "скрипты", (("lab", "script_weight", LAB),), _megabytes, Unit.MEGABYTES, "scripts_error_mb"
)
TASKS: Final = Measure("долгих задач", (("lab", "long_tasks", LAB),), _same, Unit.NUMBER)


class Seen(NamedTuple):
    """Метрика одной стратегии: значение в единице порога или нет; источник или почему нет."""

    measure: Measure
    value: Decimal | None
    said: str


class Strategy(NamedTuple):
    """Стратегия аудита: метрики строки «измерена»; у прочих — причина словами."""

    name: str
    measured: bool
    seen: tuple[Seen, ...] = ()
    reason: str = ""


def vitals(facts: Facts, limits: Limits) -> Finding:
    """`9`: LCP, CLS и INP каждой стратегии; решающая — первая с худшим статусом по порядку
    метрик, внутри — стратегий (п. 7)."""
    return _judge(facts, limits, (LCP, CLS, INP), "скорость")


def response(facts: Facts, limits: Limits) -> Finding:
    """`10`: TTFB поля страницы, поля сайта или ответ сервера лаборатории (п. 8)."""
    return _judge(facts, limits, (TTFB,), "время ответа")


def weight(facts: Facts, limits: Limits) -> Finding:
    """`11`: наибольший вес по стратегиям; выше нормы — «Внимание», от порога — «Ошибка» (п. 9)."""
    return _judge(facts, limits, (WEIGHT,), "вес", widest=True)


def javascript(facts: Facts, limits: Limits) -> Finding:
    """`8.4`: наибольшие TBT и вес скриптов по стратегиям; решающая — первая по порядку «TBT, вес
    скриптов»; долгие задачи — числом в детали, без порога (п. 10)."""
    return _judge(facts, limits, (TBT, SCRIPTS, TASKS), "JavaScript", widest=True)


def strategies(facts: Facts, measures: Sequence[Measure]) -> list[Strategy]:
    """Стратегии ключа `speed` по порядку; ключа нет или он не словарь — пусто."""
    speed = facts.get("speed")
    if not isinstance(speed, Mapping):
        return []
    return [_strategy(str(name), row, measures) for name, row in speed.items()]


def pick(row: object, measure: Measure) -> Seen:
    """Значение метрики строки «измерена» — из первого источника, где оно есть (п. 6)."""
    note = ""
    for part, key, word in measure.sources:
        metric = _get(_get(row, part), key)
        value = _number(_get(metric, "value"))
        if value is not None:
            return Seen(measure, measure.scale(value), word)
        note = _text(_get(metric, "note"))
    return Seen(measure, None, measure.absent or cut(note))


def _judge(
    facts: Facts, limits: Limits, measures: Sequence[Measure], noun: str, *, widest: bool = False
) -> Finding:
    unfit = _unfit(limits, measures)
    if unfit is not None:
        return unfit
    found = strategies(facts, measures)
    if not found:
        return Finding(Status.NO_DATA, Basis.NOT_COLLECTED, detail=OFF_SAMPLE.format(noun))
    parts = _parts(found, limits)
    judged = _judged(found, measures, widest=widest)
    if not judged:
        basis = Basis.EMPTY if any(strategy.measured for strategy in found) else Basis.NOT_COLLECTED
        return Finding(Status.NO_DATA, basis, detail=detail(parts))
    graded = [(*_grade(measure, value, limits), measure, value) for measure, value in judged]
    status, threshold, measure, value = max(graded, key=lambda item: _RANK[item[0]])
    shown_value = shown(value, *_bounds(measure, limits))
    return Finding(status, Basis.MEASURE, shown_value, threshold, detail(parts), measure.unit)


def _unfit(limits: Limits, measures: Sequence[Measure]) -> Finding | None:
    """Порог вне смысла (п. 5): норма — меньше порога ошибки, порог ошибки — больше нуля."""
    for measure in measures:
        if measure.attention is not None and not limits[measure.attention] < limits[measure.error]:
            return _setup(measure.attention, LESS.format(measure.error))
        if measure.error and not limits[measure.error] > 0:
            return _setup(measure.error, POSITIVE)
    return None


def _setup(name: str, condition: str) -> Finding:
    return Finding(Status.NO_DATA, Basis.SETUP, detail=LIMIT.format(name, condition))


def _strategy(name: str, row: object, measures: Sequence[Measure]) -> Strategy:
    outcome = _get(row, "outcome")
    if outcome == MEASURED:
        return Strategy(name, True, tuple(pick(row, measure) for measure in measures))
    if outcome == FAILED:
        return Strategy(name, False, reason=cut(_text(_get(row, "reason"))) or NOT_MEASURED)
    return Strategy(name, False, reason=NO_ROW)


def _judged(
    found: Sequence[Strategy], measures: Sequence[Measure], *, widest: bool
) -> list[tuple[Measure, Decimal]]:
    """Значения для суждения по порядку метрик, внутри — стратегий; у `widest` — наибольшее
    значение метрики по стратегиям, первое из равных."""
    judged: list[tuple[Measure, Decimal]] = []
    for index, measure in enumerate(measures):
        values = [
            (measure, seen.value)
            for strategy in found
            for seen in strategy.seen[index : index + 1]
            if seen.value is not None and measure.error
        ]
        if widest and values:
            values = [max(values, key=lambda item: item[1])]
        judged += values
    return judged


def _grade(measure: Measure, value: Decimal, limits: Limits) -> tuple[Status, Decimal]:
    """Статус и порог вывода: у метрики с нормой порог «Внимания» — норма, у прочих — ошибки."""
    error = limits[measure.error]
    if measure.attention is None:
        return grade(value, error=Bound(error)), error
    norm = limits[measure.attention]
    status = grade(value, error=Bound(error, inclusive=True), attention=Bound(norm))
    return status, norm if status is Status.ATTENTION else error


def _bounds(measure: Measure, limits: Limits) -> list[Decimal]:
    return [limits[name] for name in (measure.attention, measure.error) if name]


def _parts(found: Sequence[Strategy], limits: Limits) -> list[str]:
    """Деталь: у каждой стратегии — её метрики по порядку или причина (п. 7)."""
    parts: list[str] = []
    for strategy in found:
        words = [_said(seen, limits) for seen in strategy.seen] or [strategy.reason]
        parts += [f"{strategy.name}: {words[0]}", *words[1:]]
    return parts


def _said(seen: Seen, limits: Limits) -> str:
    measure = seen.measure
    if seen.value is None:
        return f"{measure.name} нет: {seen.said}" if seen.said else f"{measure.name} нет"
    value = shown(seen.value, *_bounds(measure, limits))
    return f"{measure.name} {amount(value, measure.unit)} — {seen.said}"


def _get(mapping: object, key: str) -> object:
    return mapping.get(key) if isinstance(mapping, Mapping) else None


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _number(value: object) -> Decimal | None:
    """Значение метрики: целое не `bool`, конечный `float` — через `repr`, конечный `Decimal`;
    иное и число от 10^80 по модулю — нет (п. 3)."""
    number = _plain(value)
    return None if number is None or number.copy_abs() >= _HUGE else number


def _plain(value: object) -> Decimal | None:
    if type(value) is int:
        return Decimal(value)
    if type(value) is float and math.isfinite(value):
        return Decimal(repr(value))
    if isinstance(value, Decimal) and value.is_finite():
        return value
    return None
