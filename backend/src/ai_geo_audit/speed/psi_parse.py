"""Значение замера PageSpeed и разбор ответа: лаборатория Lighthouse, поле CrUX страницы и сайта,
отказ по маркеру ошибки, копия ответа без снимков экрана.

Разбор строгий: нет обязательного поля или не тот тип — «не той формы» с путём поля и ключами,
что пришли, громко, записью журнала. Законное «нет значения» — примечание словами, не ноль и не
отказ. Ключ, если Google повторил его в ответе, заменён меткой до того, как текст попадёт в
значение, причину или копию; там же знак NUL и одинокий суррогат заменены знаком замены: ни UTF-8,
ни Postgres их не примут."""

from __future__ import annotations

import gzip
import json
import logging
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any, NamedTuple

log = logging.getLogger("ai_geo_audit.speed")

#: Длина текста Google в причине «иное»: дальше — «…».
REASON_CHARS = 300
#: Метки копии и текстов вместо снимка экрана и ключа.
SHOT_LABEL = "снимок снят"
KEY_LABEL = "ключ"
#: Знаки, которые JSON донесёт кодом, а запись не примет: NUL — ни `text`, ни `jsonb`, одинокий
#: суррогат — ни UTF-8 копии. Вместо них — знак замены.
_UNFIT = re.compile(r"[\x00\ud800-\udfff]")
_REPLACED = "\ufffd"
#: Коды Lighthouse, при которых повтор поможет: страница не нарисовала кадр, браузер не дождался
#: ответа, документ не загрузился. Прочие коды — свойство страницы, повтор даст то же.
RETRY_CODES = frozenset({"NO_FCP", "PROTOCOL_TIMEOUT", "FAILED_DOCUMENT_REQUEST"})
NO_PAGE = "у CrUX нет данных по странице"
NO_SITE = "у CrUX нет данных по сайту"
NO_METRIC = "у CrUX нет данных метрики"
SITE_INSTEAD = "Google дал данные сайта"
NO_DIAGNOSTICS = "Lighthouse не дал диагностики"
#: Путь отказа формы, когда JSON глубже, чем его разбирает интерпретатор.
DEEP = "вложенность JSON глубже разбора"
_LIGHTHOUSE = "lighthouseResult"
_AUDITS = "lighthouseResult.audits"
#: Аудиты лаборатории в порядке полей `Lab`; каждый обязателен.
_LAB_AUDITS = (
    "largest-contentful-paint",
    "cumulative-layout-shift",
    "server-response-time",
    "total-blocking-time",
    "total-byte-weight",
)
#: Метрики поля CrUX в порядке полей `Crux` и делитель p75: CLS Google даёт сотыми.
_CRUX_METRICS = (
    ("LARGEST_CONTENTFUL_PAINT_MS", 1),
    ("CUMULATIVE_LAYOUT_SHIFT_SCORE", 100),
    ("INTERACTION_TO_NEXT_PAINT", 1),
    ("EXPERIMENTAL_TIME_TO_FIRST_BYTE", 1),
)
_LIGHTHOUSE_CODE = re.compile(r"Lighthouse returned error: ([A-Z_]+)")
#: Имя лимита квоты в тексте ошибки Google: «… limit 'Queries per minute' of service …».
_QUOTA_LIMIT = re.compile(r"limit '[^']*\bper (minute|day)\b")


class Outcome(StrEnum):
    """Итог замера."""

    MEASURED = "measured"
    FAILED = "failed"


class Kind(StrEnum):
    """Вид отказа «не измерена»; два последних пишет этап — замера без запроса: ключа нет, предел
    этапа. Список — целиком в проверке колонки вида строки скорости."""

    NETWORK = "network"
    TOO_BIG = "too_big"
    API = "api"
    KEY = "key"
    QUOTA = "quota"
    QUOTA_DAY = "quota_day"
    LIGHTHOUSE = "lighthouse"
    FORM = "form"
    KEY_MISSING = "key_missing"
    DEADLINE = "deadline"


@dataclass(frozen=True, slots=True)
class Metric:
    """Значение метрики или примечание, почему его нет: ноль — значение, а не «нет»."""

    value: float | None = None
    note: str = ""


@dataclass(frozen=True, slots=True)
class Lab:
    """Лаборатория Lighthouse: LCP, CLS, ответ сервера, TBT, вес, долгие задачи, вес скриптов."""

    lcp: Metric
    cls: Metric
    server: Metric
    tbt: Metric
    weight: Metric
    long_tasks: Metric
    script_weight: Metric


@dataclass(frozen=True, slots=True)
class Crux:
    """Поле CrUX: p75 четырёх метрик, категория и адрес, к которому Google их отнёс."""

    lcp: Metric
    cls: Metric
    inp: Metric
    ttfb: Metric
    category: str | None = None
    url: str | None = None


@dataclass(frozen=True, slots=True)
class SpeedRead:
    """Замер одной страницы одной стратегией: «измерена» со значениями или «не измерена» с
    причиной, видом отказа и признаками повтора и стопа; копия — сжатый JSON ответа 200."""

    url: str
    strategy: str
    outcome: Outcome
    reason: str = ""
    kind: Kind | None = None
    retry: bool = False
    stop: bool = False
    final_url: str | None = None
    lab: Lab | None = None
    page: Crux | None = None
    origin: Crux | None = None
    origin_fallback: bool = False
    version: str | None = None
    analyzed_at: str | None = None
    seconds: float = 0.0
    copy: bytes | None = None


class Verdict(NamedTuple):
    """Отказ: вид, причина словами, «повтор поможет», «стоп этапа»."""

    kind: Kind
    reason: str
    retry: bool = False
    stop: bool = False


#: Причины Google из `error.details[].reason`. С приставкой `API_KEY_` — всё про сам ключ: негодный
#: или с ограничением по адресу, сервису, сайту, приложению; следующий запрос откажет так же.
_KEY_REASON = "API_KEY_"
_KEY_REFUSED = Verdict(Kind.KEY, "ключ PageSpeed не принят Google", stop=True)
_API_OFF = Verdict(Kind.KEY, "API PageSpeed Insights не включён в проекте Google ключа", stop=True)
#: Лимиты квоты по имени в тексте ошибки: решает имя, а не код ответа.
_QUOTAS = {
    "minute": Verdict(Kind.QUOTA, "квота PageSpeed в минуту исчерпана", retry=True),
    "day": Verdict(Kind.QUOTA_DAY, "квота PageSpeed на сутки исчерпана", stop=True),
}
#: Причина стопа этапа → вид: так закрытие оставшихся страниц узнаёт вид по словам стопа.
STOPS = {stop.reason: stop.kind for stop in (_KEY_REFUSED, _API_OFF, _QUOTAS["day"])}


class _FormError(Exception):
    """Ответ не той формы: в `args` — путь поля и ключи, что пришли на его уровне."""

    def __init__(self, path: str, parent: object) -> None:
        names = sorted(parent) if isinstance(parent, dict) else []
        super().__init__(path, _cut(", ".join(names)) or "—")


def failed(
    url: str,
    strategy: str,
    verdict: Verdict,
    *,
    page: Crux | None = None,
    origin: Crux | None = None,
    origin_fallback: bool = False,
) -> SpeedRead:
    """Значение «не измерена»; поле CrUX — если ответ его дал."""
    kind, reason, retry, stop = verdict
    return SpeedRead(
        url,
        strategy,
        Outcome.FAILED,
        reason,
        kind,
        retry,
        stop,
        page=page,
        origin=origin,
        origin_fallback=origin_fallback,
    )


def said(text: str, key: str) -> str:
    """Текст Google или сбоя для причины: ключ — меткой, затем не длиннее `REASON_CHARS`. Ключ
    здесь и ниже непустой: его проверил замер до запроса."""
    return _cut(_fit(text, key))


def _fit(text: str, key: str) -> str:
    """Текст, который можно записать: ключ — меткой, NUL и одинокий суррогат — знаком замены."""
    return _UNFIT.sub(_REPLACED, text.replace(key, KEY_LABEL))


def _cut(text: str) -> str:
    """Не длиннее `REASON_CHARS`: дальше — «…»."""
    return text if len(text) <= REASON_CHARS else text[: REASON_CHARS - 1] + "…"


def read_answer(url: str, strategy: str, body: bytes, key: str) -> SpeedRead:
    """Ответ 200: не JSON — `api` с повтором; JSON — строгий разбор и копия. Глубину, которую
    принял разбор, запись копии тоже берёт (проба: 9997 уровней — и разбор, и запись), поэтому
    `RecursionError` ловится только у разбора."""
    try:
        data = json.loads(body)
    except RecursionError:
        return _form(url, strategy, _FormError(DEEP, None))
    except ValueError:
        return failed(url, strategy, Verdict(Kind.API, "PageSpeed ответил 200 не JSON", retry=True))
    _scrub(data, key)
    try:
        read = _read(url, strategy, data)
    except _FormError as error:
        return _form(url, strategy, error)
    copy = gzip.compress(json.dumps(data, ensure_ascii=False).encode(), mtime=0)
    return replace(read, copy=copy)


def read_refusal(url: str, strategy: str, status: int, body: bytes, key: str) -> SpeedRead:
    """Ответ не 200: отказ по маркеру в теле, а не по коду; копии нет."""
    return failed(url, strategy, _verdict(status, body, key))


def _verdict(status: int, body: bytes, key: str) -> Verdict:
    error = _google_error(body)
    raw = error.get("message")
    message = said(raw, key) if isinstance(raw, str) else ""
    for reason in _reasons(error):
        if reason.startswith(_KEY_REASON):
            return _KEY_REFUSED
        if reason == "SERVICE_DISABLED":
            return _API_OFF
    if quota := _QUOTA_LIMIT.search(message):
        return _QUOTAS[quota.group(1)]
    if lighthouse := _LIGHTHOUSE_CODE.search(message):
        return _lighthouse(lighthouse.group(1))
    if status >= 500 or 300 <= status < 400:
        return Verdict(Kind.API, f"PageSpeed ответил {status}", retry=True)
    text = message or said(body.decode(errors="replace").strip(), key)
    return Verdict(Kind.API, text or f"PageSpeed ответил {status}")


def _google_error(body: bytes) -> dict[str, Any]:
    """`error` ответа Google; не JSON или не той формы — пусто: решит код ответа."""
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        return {}
    error = data.get("error") if isinstance(data, dict) else None
    return error if isinstance(error, dict) else {}


def _reasons(error: dict[str, Any]) -> list[str]:
    details = error.get("details")
    items = details if isinstance(details, list) else []
    return [i["reason"] for i in items if isinstance(i, dict) and isinstance(i.get("reason"), str)]


def _lighthouse(code: str) -> Verdict:
    reason = _cut(f"Lighthouse не открыл страницу: {code}")
    return Verdict(Kind.LIGHTHOUSE, reason, retry=code in RETRY_CODES)


def _form(url: str, strategy: str, error: _FormError) -> SpeedRead:
    """Отказ формы: одна запись ERROR `psi-form` с путём поля — без тела, ключа и адреса."""
    path, came = error.args
    log.error("psi-form", extra={"field_path": path})
    reason = f"ответ PageSpeed не той формы: {path}; пришло: {came}"
    return failed(url, strategy, Verdict(Kind.FORM, reason))


def _scrub(data: object, key: str) -> None:
    """Обходом без рекурсии: снимок экрана (`data:image/…`) — меткой, прочие строки и имена полей —
    через `_fit`: ключ — меткой, негодный знак — знаком замены. Глубина, которую принял разбор,
    обходу не страшна. Список и словарь обходятся на месте, без копии: у плотного ответа копия пар
    заняла бы больше самого ответа. Имена меняются до обхода, в обходе — только значения, поэтому
    размер словаря прежний."""
    stack: list[Any] = [data] if isinstance(data, dict | list) else []
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for name in [name for name in node if _fit(name, key) != name]:
                node[_fit(name, key)] = node.pop(name)
            places: Iterable[tuple[Any, Any]] = node.items()
        else:
            places = enumerate(node)
        for place, value in places:
            if isinstance(value, str):
                shot = value.startswith("data:image/")
                node[place] = SHOT_LABEL if shot else _fit(value, key)
            elif isinstance(value, dict | list):
                stack.append(value)


def _read(url: str, strategy: str, data: object) -> SpeedRead:
    if not isinstance(data, dict):
        raise _FormError("корень", None)
    lighthouse = _typed(data, _LIGHTHOUSE, dict)
    page, origin, fallback = _field(data)
    if code := _runtime_code(lighthouse):
        verdict = _lighthouse(code)
        return failed(url, strategy, verdict, page=page, origin=origin, origin_fallback=fallback)
    audits = _typed(lighthouse, _AUDITS, dict)
    return SpeedRead(
        url,
        strategy,
        Outcome.MEASURED,
        final_url=_typed(lighthouse, f"{_LIGHTHOUSE}.finalUrl", str),
        lab=_lab(audits),
        page=page,
        origin=origin,
        origin_fallback=fallback,
        version=_typed(lighthouse, f"{_LIGHTHOUSE}.lighthouseVersion", str),
        analyzed_at=_typed(data, "analysisUTCTimestamp", str),
    )


def _runtime_code(lighthouse: dict[str, Any]) -> str:
    """Код `runtimeError` или пусто. `NO_ERROR` — удача: так писали старые версии Lighthouse
    (вывод, живая запись его не показала)."""
    runtime = lighthouse.get("runtimeError")
    if runtime is None:
        return ""
    if not isinstance(runtime, dict):
        raise _FormError(f"{_LIGHTHOUSE}.runtimeError", lighthouse)
    code = _typed(runtime, f"{_LIGHTHOUSE}.runtimeError.code", str)
    return "" if code == "NO_ERROR" else code


def _lab(audits: dict[str, Any]) -> Lab:
    lcp, cls, server, tbt, weight = (_audit(audits, name) for name in _LAB_AUDITS)
    tasks = _diagnostic(audits, "long-tasks")
    scripts = _diagnostic(audits, "resource-summary")
    return Lab(
        lcp,
        cls,
        server,
        tbt,
        weight,
        long_tasks=tasks if isinstance(tasks, Metric) else Metric(len(tasks)),
        script_weight=scripts if isinstance(scripts, Metric) else _scripts(scripts),
    )


def _audit(audits: dict[str, Any], name: str) -> Metric:
    """Обязательный аудит: число, или примечание Lighthouse, если он сам сказал «нет»."""
    path = f"{_AUDITS}.{name}"
    audit = _typed(audits, path, dict)
    if note := _lighthouse_note(audit):
        return Metric(None, note)
    return Metric(_number(audit, f"{path}.numericValue"))


def _lighthouse_note(audit: dict[str, Any]) -> str:
    """Примечание словами Lighthouse при `error` и `notApplicable`, иначе пусто."""
    mode = audit.get("scoreDisplayMode")
    if mode == "notApplicable":
        return "Lighthouse: неприменимо"
    if mode != "error":
        return ""
    message = audit.get("errorMessage")
    return _cut(f"Lighthouse: {message if isinstance(message, str) else 'ошибка'}")


def _diagnostic(audits: dict[str, Any], name: str) -> list[Any] | Metric:
    """Строки диагностики или её примечание: аудита нет — значения нет, без отказа; есть — по
    форме, как прочие."""
    path = f"{_AUDITS}.{name}"
    audit = audits.get(name)
    if audit is None:
        return Metric(None, NO_DIAGNOSTICS)
    if not isinstance(audit, dict):
        raise _FormError(path, audits)
    if note := _lighthouse_note(audit):
        return Metric(None, note)
    details = _typed(audit, f"{path}.details", dict)
    return _typed(details, f"{path}.details.items", list)


def _scripts(items: list[Any]) -> Metric:
    """Вес скриптов — `transferSize` строки `script` сводки ресурсов."""
    path = f"{_AUDITS}.resource-summary.details.items"
    for index, item in enumerate(items):
        if isinstance(item, dict) and item.get("resourceType") == "script":
            return Metric(_number(item, f"{path}.{index}.transferSize"))
    return Metric(None, NO_DIAGNOSTICS)


def _field(data: dict[str, Any]) -> tuple[Crux, Crux, bool]:
    """Поле страницы, поле сайта и признак «данные сайта вместо страницы»: при нём у страницы
    значения нет, метрики идут в поле сайта."""
    page = _crux(data, "loadingExperience", NO_PAGE)
    block = data.get("loadingExperience")
    if not (isinstance(block, dict) and block.get("origin_fallback") is True):
        return page, _crux(data, "originLoadingExperience", NO_SITE), False
    site = "originLoadingExperience" if "originLoadingExperience" in data else "loadingExperience"
    return _noted(SITE_INSTEAD), _crux(data, site, NO_SITE), True


def _crux(data: dict[str, Any], name: str, absent: str) -> Crux:
    block = data.get(name)
    if block is None:
        return _noted(absent)
    if not isinstance(block, dict):
        raise _FormError(name, data)
    metrics = block.get("metrics")
    if metrics is None:
        return _noted(absent)
    if not isinstance(metrics, dict):
        raise _FormError(f"{name}.metrics", block)
    lcp, cls, inp, ttfb = (
        _percentile(metrics, metric, f"{name}.metrics", scale) for metric, scale in _CRUX_METRICS
    )
    category = _maybe_text(block, f"{name}.overall_category")
    return Crux(lcp, cls, inp, ttfb, category, _maybe_text(block, f"{name}.id"))


def _percentile(metrics: dict[str, Any], name: str, path: str, scale: int) -> Metric:
    metric = metrics.get(name)
    if metric is None:
        return Metric(None, NO_METRIC)
    where = f"{path}.{name}"
    if not isinstance(metric, dict):
        raise _FormError(where, metrics)
    return Metric(_number(metric, f"{where}.percentile") / scale)


def _noted(note: str) -> Crux:
    gone = Metric(None, note)
    return Crux(gone, gone, gone, gone)


def _value(parent: dict[str, Any], path: str) -> object:
    """Поле родителя по полному пути: имя поля — последний отрезок пути."""
    return parent.get(path.rpartition(".")[2])


def _typed[T](parent: dict[str, Any], path: str, kind: type[T]) -> T:
    """Поле по полному пути нужного типа, иначе отказ формы с путём и ключами родителя."""
    value = _value(parent, path)
    if not isinstance(value, kind):
        raise _FormError(path, parent)
    return value


def _number(parent: dict[str, Any], path: str) -> float:
    """Конечное число: `true` и `false` — не числа, хоть Python их и считает; целое больше
    `float` — тоже: его не перевести."""
    value = _value(parent, path)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _FormError(path, parent)
    try:
        number = float(value)
    except OverflowError:
        raise _FormError(path, parent) from None
    if not math.isfinite(number):
        raise _FormError(path, parent)
    return number


def _maybe_text(parent: dict[str, Any], path: str) -> str | None:
    value = _value(parent, path)
    if value is not None and not isinstance(value, str):
        raise _FormError(path, parent)
    return value
