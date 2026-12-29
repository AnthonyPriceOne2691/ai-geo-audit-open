"""Этап скорости по выборке страниц (Ч4.8в): замеры по одному, запись после каждого, повтор
проходами, стоп и предел.

Порядок — по страницам, у страницы — по стратегиям аудита. Замер — три шага: захват попытки своей
фиксацией, запрос вне транзакции, строка и закрытие попытки одной фиксацией. Захват и строки без
запроса начинаются сверкой `hold`: аудит на паузе или у другой задачи — записи нет, запросов дальше
нет, итог «отпущен». Ответ начатого запроса принадлежит попытке, не задаче (Ч3.5а): его пишет
сверка `hold_answer` — и на паузе, чтобы после неё страницу не мерить второй раз; отменённый аудит
и закрытая попытка ответа не берут. Сколько замеров без строки, считает база, а не память этапа:
этап бывает вторым.

Открытую попытку — чужую, после убитого воркера или снятой паузы — этап не пропускает: старше срока
ответа с запасом закрывает и берёт следующую, моложе — ждёт её ответа. «Кончен» — строка есть у
каждого замера.

Остановка воркера — договор шага: `stopping` спрашивается перед каждым запросом и всю паузу между
проходами. Просили — запросов больше нет, ответ начатого записан, итог «отпущен»: исполнителю
это «остановлен», и аудит возвращается «в очередь», а не остаётся за убитым процессом.

Слой повторов один — проходы: после прохода пауза, затем замеры с «повтор поможет», до
`PSI_ATTEMPTS` попыток на страницу за все этапы аудита. Отказ ключа и суточная квота — стоп:
остальное ждёт следующего этапа. Два ответа не той формы подряд — чинить разбор: остальное
закрывается строками. Предел этапа проверяется перед запросом и перед паузой.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final, NamedTuple

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit import alerts, config
from ai_geo_audit.audits.address import page_path
from ai_geo_audit.audits.closing import expire_step, fail_step
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.hold import hold, hold_answer
from ai_geo_audit.audits.models import Audit, AuditMode, AuditSpeed, StepKind
from ai_geo_audit.audits.steps import NO_AUDIT, Claim, ClaimState, claim_step, next_attempt
from ai_geo_audit.settings.keys import KeyMissing
from ai_geo_audit.speed.psi import key_problem, measure, url_problem
from ai_geo_audit.speed.psi_parse import STOPS, Kind, Outcome, SpeedRead, Verdict, failed
from ai_geo_audit.speed.store import (
    BEFORE_REQUEST,
    MAX_PATH_BYTES,
    PsiKey,
    close_speed,
    form_stop,
    mark_form_alarm,
    psi_key,
    speed_plan,
)
from ai_geo_audit.worker.timing import ANSWER_MARGIN_SECONDS

log = logging.getLogger("ai_geo_audit.speed")

#: Часы этапа и пауза между проходами; тест подменяет их, а не ждёт.
_clock: Callable[[], float] = time.monotonic
_sleep: Callable[[float], Awaitable[None]] = asyncio.sleep

#: Сессия на транзакцию: фиксирует этап сам.
Factory = Callable[[], AsyncSession]

FOREIGN: Final = (
    f"страница № {{}} выборки: путь — не путь её адреса на домене аудита или длиннее"
    f" {MAX_PATH_BYTES} байт"
)
BAD_URL: Final = "страница № {} выборки: {}"
BAD_REASON: Final = "причина закрытия — причина стопа этапа скорости"
NOT_MEASURED: Final = "не измерена: {}"
EXHAUSTED: Final = "попытки кончились: {}"
NOT_ASKED: Final = "не измерялась: {}"
#: Попытки съедены обрывами: ответ Google ни разу не дошёл до записи.
LOST: Final = "попытки кончились, ответ PageSpeed до записи не дошёл"
TOO_LONG: Final = "этап скорости дольше {:g} с"
BAD_FORM: Final = "ответ PageSpeed не той формы"
#: Сколько ответов не той формы подряд останавливает запросы.
FORMS_IN_A_ROW: Final = 2
#: Слова итога «отпущен», когда остановиться попросили воркер.
STOPPING: Final = "воркер останавливается"
#: Пауза между проходами — частями, с: остановка не ждёт её конца, она бывает длиннее срока воркера.
#: Столько же — между взглядами на открытую попытку, когда запросов больше не будет.
PAUSE_PART: Final = 5.0
TITLE: Final = "замер скорости остановлен"
#: Уровень тревоги и что делать — по виду стопа.
ALARMS: Final[dict[Kind, tuple[alerts.Level, str]]] = {
    Kind.KEY: ("СБОЙ", "поправить ключ PageSpeed Insights и снять паузу аудита"),
    Kind.QUOTA_DAY: (
        "ВНИМАНИЕ",
        "дождаться сброса суточной квоты Google и снять паузу аудита",
    ),
    Kind.FORM: ("СБОЙ", "поправить разбор ответа PageSpeed: поле — в записи журнала psi-form"),
}


class End(StrEnum):
    """Чем кончился этап: кончен, стоп, отпущен."""

    DONE = "done"
    STOPPED = "stopped"
    RELEASED = "released"


class StageEnd(NamedTuple):
    """Итог этапа: слова, вид и причина стопа, число замеров без строки."""

    state: End
    words: str
    kind: Kind | None = None
    reason: str = ""
    left: int = 0


class _ReleasedError(Exception):
    """Задача аудит больше не держит или воркер останавливается: в `args` — слова; наружу не
    выходит."""


class _Shot(NamedTuple):
    """Замер: путь, адрес и стратегия."""

    path: str
    url: str
    strategy: str

    @property
    def target(self) -> str:
        """Цель шага."""
        return f"{self.strategy}:{self.path}"


@dataclass(frozen=True, slots=True)
class _Run:
    """Этап после проверки входа: чей аудит, режим и замеры по порядку."""

    factory: Factory
    audit_id: int
    job_id: object
    mode: AuditMode
    shots: tuple[_Shot, ...]

    @property
    def limit(self) -> float:
        """Предел этапа в секундах — по режиму аудита."""
        urgent = self.mode is AuditMode.URGENT
        return config.psi.stage_seconds_urgent if urgent else config.psi.stage_seconds_economy


async def measure_sample(
    factory: Factory,
    audit_id: object,
    job_id: object,
    pages: Iterable[tuple[str, str]],
    *,
    client: httpx.AsyncClient,
    stopping: Callable[[], bool],
) -> StageEnd:
    """Замерить страницы выборки — пары «путь — адрес» — всеми стратегиями аудита. Негодный вход —
    `AuditRefusedError` до первого запроса и до записи. `stopping` — просили ли процесс
    остановиться, у воркера это `stop.stop_requested`."""
    try:
        run = await _prepared(factory, audit_id, job_id, pages)
        if await _form_stopped(run):
            return await _close_rest(run, Kind.FORM, BAD_FORM, stopping)
        key = await _key(run)
        if isinstance(key, str):
            return await _close_rest(run, Kind.KEY_MISSING, key, stopping)
        return await _measured(run, key, client, stopping)
    except _ReleasedError as released:
        return _released(released)


async def close_unmeasured(
    factory: Factory,
    audit_id: object,
    job_id: object,
    pages: Iterable[tuple[str, str]],
    reason: str,
    *,
    stopping: Callable[[], bool],
) -> StageEnd:
    """Закрыть замеры без строки причиной стопа — когда аудит идёт дальше без паузы."""
    if reason not in STOPS:
        raise AuditRefusedError(BAD_REASON)
    try:
        run = await _prepared(factory, audit_id, job_id, pages)
        return await _close_rest(run, STOPS[reason], reason, stopping)
    except _ReleasedError as released:
        return _released(released)


def _released(released: _ReleasedError) -> StageEnd:
    words = str(released)
    return StageEnd(End.RELEASED, f"отпущен: {words}", reason=words)


async def _prepared(
    factory: Factory, audit_id: object, job_id: object, pages: Iterable[tuple[str, str]]
) -> _Run:
    """Сверка задачи, аудит, страницы и стратегии одной транзакцией. Аудита нет и негодная
    страница — отказ; задача аудит не держит — «отпущен», стратегии не записаны."""
    async with factory() as session, session.begin():
        held = await hold(session, audit_id, job_id)
        query = select(Audit.id, Audit.domain, Audit.mode).where(Audit.id == audit_id)
        audit = (await session.execute(query)).one_or_none()
        if audit is None:
            raise AuditRefusedError(NO_AUDIT.format(audit_id))
        listed = [_page(place, *pair, audit.domain) for place, pair in enumerate(pages, 1)]
        if not held.holds:
            raise _ReleasedError(held.words)
        plan = await speed_plan(session, audit.id)
    shots = tuple(_Shot(path, url, way) for path, url in dict.fromkeys(listed) for way in plan)
    return _Run(factory, audit.id, job_id, audit.mode, shots)


def _page(place: int, path: object, url: str, domain: str) -> tuple[str, str]:
    """Пара выборки: путь обязан быть путём своего адреса на домене аудита, адрес — годным для
    замера. Google получает только страницы сайта аудита."""
    if page_path(url, domain) != path or len(str(path).encode()) > MAX_PATH_BYTES:
        raise AuditRefusedError(FOREIGN.format(place))
    if problem := url_problem(url):
        raise AuditRefusedError(BAD_URL.format(place, problem))
    return str(path), url


async def _key(run: _Run) -> PsiKey | str:
    """Ключ этапа или слова «не задан». Ключ, который заголовок не примет, — отказ до захвата:
    иначе попытка осталась бы «в работе»."""
    async with run.factory() as session:
        try:
            key = await psi_key(session)
        except KeyMissing as missing:
            return str(missing)
    if problem := key_problem(key.value):
        raise AuditRefusedError(problem)
    return key


async def _measured(
    run: _Run, key: PsiKey, client: httpx.AsyncClient, stopping: Callable[[], bool]
) -> StageEnd:
    """Проходы по замерам до строки у каждого, стопа, предела или остановки воркера. Предел раньше
    остановки: остаток закрывается строками без запросов."""
    attempts, pause = config.psi.attempts, config.psi.retry_seconds
    deadline = _clock() + run.limit
    waiting = run.shots
    while waiting:
        again: list[_Shot] = []
        for shot in waiting:
            result = await _measure_shot(run, shot, key, client, stopping, attempts, deadline)
            if isinstance(result, StageEnd):
                return result
            if result is not None:
                again.append(result)
        if again and _clock() + pause >= deadline:
            return await _close_rest(run, Kind.DEADLINE, TOO_LONG.format(run.limit), stopping)
        if again:
            await _rest(pause, stopping)
        waiting = tuple(again)
    return StageEnd(End.DONE, "кончен")


async def _measure_shot(
    run: _Run,
    shot: _Shot,
    key: PsiKey,
    client: httpx.AsyncClient,
    stopping: Callable[[], bool],
    attempts: int,
    deadline: float,
) -> StageEnd | _Shot | None:
    """Один замер возвращает итог этапа, цель следующего прохода или None без повтора."""
    if stopping():
        if _clock() >= deadline:
            reason = TOO_LONG.format(run.limit)
            return await _close_rest(run, Kind.DEADLINE, reason, stopping)
        raise _ReleasedError(STOPPING)
    claim = await _taken(run, shot, attempts)
    if claim.state is not ClaimState.TAKEN:
        return shot if claim.state is ClaimState.RUNNING else None
    if await _expired(run, shot, claim, deadline):
        return await _close_rest(run, Kind.DEADLINE, TOO_LONG.format(run.limit), stopping)
    read = await measure(client, shot.url, key=key.value, strategy=shot.strategy)
    last = claim.attempt >= attempts
    await _close(run, shot, claim, _worded(read, last), last=last, key=key)
    if read.stop and read.kind is not None:
        left = await _alarm(run, read.kind, read.reason)
        return StageEnd(End.STOPPED, f"стоп: {read.reason}", read.kind, read.reason, left)
    if read.kind is Kind.FORM and await _form_stopped(run):
        return await _close_rest(run, Kind.FORM, BAD_FORM, stopping)
    return shot if read.retry and not last else None


async def _form_stopped(run: _Run) -> bool:
    """Серия ответов сохраняется между этапами. Тревога у последнего шага серии одна."""
    async with _writing(run) as session:
        number = await form_stop(session, run.audit_id, FORMS_IN_A_ROW)
        if number is None:
            return False
        notify = await mark_form_alarm(session, run.audit_id, number)
    if notify:
        await _alarm(run, Kind.FORM, BAD_FORM)
    return True


async def _expired(run: _Run, shot: _Shot, claim: Claim, deadline: float) -> bool:
    """После фиксации захвата сверить срок. При обрыве до отправки разрешить повтор."""
    try:
        expired = _clock() >= deadline
    except Exception:
        async with _writing(run) as session:
            await fail_step(session, claim.number, BEFORE_REQUEST, failure="retry")
        raise
    if expired:
        why = Verdict(Kind.DEADLINE, TOO_LONG.format(run.limit))
        async with _writing(run) as session:
            await _skip(session, run, shot, why, claim=claim)
    return expired


def _go_on(stopping: Callable[[], bool]) -> None:
    """Договор шага: просили остановиться — «отпущен»."""
    if stopping():
        raise _ReleasedError(STOPPING)


async def _rest(pause: float, stopping: Callable[[], bool]) -> None:
    """Пауза между проходами частями: об остановке этап узнаёт не позже `PAUSE_PART` секунд."""
    until = _clock() + pause
    while (left := until - _clock()) > 0:
        _go_on(stopping)
        await _sleep(min(left, PAUSE_PART))


def _worded(read: SpeedRead, last: bool) -> SpeedRead:
    """Причина строки: попытки кончились или «не измерена»; у попытки, за которой будет следующая,
    и у измеренной — как есть."""
    if read.outcome is Outcome.MEASURED or ((read.retry or read.stop) and not last):
        return read
    words = EXHAUSTED if read.retry else NOT_MEASURED
    return replace(read, reason=words.format(read.reason))


@asynccontextmanager
async def _writing(run: _Run) -> AsyncIterator[AsyncSession]:
    """Транзакция записи: первой — сверка задачи; не держит — откат и «отпущен»."""
    async with run.factory() as session, session.begin():
        held = await hold(session, run.audit_id, run.job_id)
        if not held.holds:
            raise _ReleasedError(held.words)
        yield session


async def _taken(run: _Run, shot: _Shot, attempts: int) -> Claim:
    """Попытка замера своей фиксацией. Попытки съедены обрывами — замер закрыт строкой: иначе он
    остался бы без неё навсегда."""
    async with _writing(run) as session:
        claim = await _attempt(session, run, shot, attempts)
        if claim.state is ClaimState.EXHAUSTED:
            await _skip(session, run, shot, Verdict(Kind.NETWORK, LOST))
    return claim


async def _attempt(
    session: AsyncSession, run: _Run, shot: _Shot, attempts: int | None = None
) -> Claim:
    """Попытка замера: первая или следующая после «повтор поможет»; предела `attempts` нет — сверх
    него. Открытая старше срока ответа с запасом закрыта и уступает следующей, моложе — «в работе»
    без записи."""
    claim = await claim_step(session, run.audit_id, StepKind.SPEED, shot.target)
    if claim.state is ClaimState.RUNNING:
        limit = math.ceil(config.psi.seconds) + ANSWER_MARGIN_SECONDS
        if not (await expire_step(session, claim.number, seconds=limit)).written:
            return claim
    elif claim.state is not ClaimState.FAILED:
        return claim
    most = claim.attempt + 1 if attempts is None else attempts
    return await next_attempt(session, run.audit_id, StepKind.SPEED, shot.target, max_attempts=most)


async def _close(
    run: _Run, shot: _Shot, claim: Claim, read: SpeedRead, *, last: bool, key: PsiKey
) -> None:
    """Строка и закрытие попытки одной фиксацией — под сверкой ответа: пауза его не теряет. Аудит
    ответа не берёт или попытку уже закрыли по сроку — откат и «отпущен»: строка без своей попытки
    не остаётся."""
    async with run.factory() as session, session.begin():
        held = await hold_answer(session, run.audit_id)
        if not held.holds:
            raise _ReleasedError(held.words)
        closed = await close_speed(
            session, claim.number, run.audit_id, shot.path, read, last=last, key=key
        )
        if not closed.written:
            raise _ReleasedError(closed.words)


async def _skip(
    session: AsyncSession, run: _Run, shot: _Shot, why: Verdict, *, claim: Claim | None = None
) -> ClaimState:
    """Закрыть замер без запроса. При истечении срока использовать уже взятую попытку."""
    if claim is None:
        claim = await _attempt(session, run, shot)
    if claim.state is ClaimState.TAKEN:
        verdict = Verdict(why.kind, NOT_ASKED.format(why.reason))
        read = failed(shot.url, shot.strategy, verdict)
        closed = await close_speed(
            session, claim.number, run.audit_id, shot.path, read, last=True, key=None
        )
        if not closed.written:
            raise _ReleasedError(closed.words)
    return claim.state


async def _close_rest(run: _Run, kind: Kind, reason: str, stopping: Callable[[], bool]) -> StageEnd:
    """Замеры без строки — строками «не измерялась», каждый своей фиксацией; открытую попытку этап
    ждёт — ответа или срока. Этап кончен."""
    waiting = True
    while waiting:
        waiting = False
        for shot in await _missing(run):
            async with _writing(run) as session:
                state = await _skip(session, run, shot, Verdict(kind, reason))
            waiting = waiting or state is ClaimState.RUNNING
        if waiting:
            await _rest(PAUSE_PART, stopping)
    return StageEnd(End.DONE, "кончен")


async def _missing(run: _Run) -> list[_Shot]:
    """Замеры выборки без строки в базе, по порядку."""
    query = select(AuditSpeed.path, AuditSpeed.strategy).where(AuditSpeed.audit_id == run.audit_id)
    async with run.factory() as session:
        found = {(path, str(strategy)) for path, strategy in await session.execute(query)}
    return [shot for shot in run.shots if (shot.path, shot.strategy) not in found]


async def _alarm(run: _Run, kind: Kind, reason: str) -> int:
    """Запись журнала и тревога команде о стопе; число замеров без строки. Постановка — из потока:
    из цикла событий она отвечает «нет»; не поставилась — об этом пишет она сама."""
    left = len(await _missing(run))
    fields = {"audit": run.audit_id, "kind": kind.value, "reason": reason, "left": left}
    log.error("psi-stop", extra=fields)
    level, todo = ALARMS[kind]
    lines = [
        f"аудит № {run.audit_id}",
        f"вид: {kind.value}",
        f"причина: {reason}",
        f"замеров без строки: {left}",
    ]
    await asyncio.to_thread(alerts.queue_alert, level, TITLE, lines, todo)
    return left
