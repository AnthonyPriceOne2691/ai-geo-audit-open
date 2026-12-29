"""Ключ и запись замеров скорости (Ч4.8б) — в транзакции вызывающего: своих фиксаций и откатов
здесь нет, ошибки базы не перехватываются.

Ключ — настройки сервиса, затем окружение сервера; испорченный ключ настроек окружение не
подменяет. Стратегии аудита выбирает первый вызов `speed_plan`: смена настройки потом аудит не
меняет. Строка замера — одна на аудит, путь и стратегию: повтор её не трогает, исход судит
перечитанная строка. Вход, который база не примет, — отказ словами до запроса к базе.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from typing import Final, NamedTuple

from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit import config
from ai_geo_audit.audits.closing import Closed, fail_step, finish_step
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import (
    Audit,
    AuditSpeed,
    AuditStep,
    KeySource,
    SpeedStrategy,
    StepFailure,
    StepKind,
    StepStatus,
)
from ai_geo_audit.audits.steps import AUDIT_NUMBER, NO_AUDIT, checked_number, is_clean
from ai_geo_audit.config.startup_checks import PLACEHOLDER
from ai_geo_audit.logs import register_config_secrets
from ai_geo_audit.settings import keys
from ai_geo_audit.speed.psi_parse import Crux, Kind, Lab, Metric, Outcome, SpeedRead

#: Имя ключа в реестре ключей сервисов.
KEY_NAME: Final = "pagespeed"
#: Попытка взята, но запрос не отправлен. Серия ответов остаётся прежней.
BEFORE_REQUEST: Final = "обрыв до запроса PageSpeed"
NO_KEY: Final = "ключ PageSpeed Insights не задан: впишите его в настройках или в окружение сервера"
#: Самый длинный путь в байтах: с приставкой стратегии он ещё помещается в цель шага.
MAX_PATH_BYTES: Final = 2040
PATH: Final = f"путь замера — строка от 1 до {MAX_PATH_BYTES} байт UTF-8 без знака NUL"
STRATEGY: Final = "стратегия замера — mobile или desktop"
REASON: Final = "причина замера «не измерена» — текст от 1 до 1000 знаков"
TEXTS: Final = "тексты замера — без знака NUL и одиночных суррогатов"


@dataclass(frozen=True, slots=True)
class PsiKey:
    """Ключ замера на время этапа, откуда он и его отпечаток; в `repr` значения нет."""

    value: str = field(repr=False)
    source: KeySource
    fingerprint: str


class Stored(NamedTuple):
    """Итог записи: номер строки, её исход из базы и записана ли она этим вызовом."""

    number: int
    outcome: Outcome
    written: bool


@dataclass(frozen=True, slots=True)
class SpeedRow:
    """Замер из базы — для правил скорости; копии ответа здесь нет."""

    path: str
    outcome: Outcome
    reason: str | None
    kind: Kind | None
    final_url: str | None
    lab: Lab | None
    page: Crux | None
    origin: Crux | None
    origin_fallback: bool
    version: str | None
    analyzed_at: str | None


async def psi_key(session: AsyncSession) -> PsiKey:
    """Ключ PageSpeed: из настроек, нет его там — из окружения. Нет нигде или в окружении
    заглушка образца — `KeyMissing` словами; не расшифровывается — `KeyUnreadable` наружу."""
    register_config_secrets(config.psi)
    try:
        found = await keys.resolve(session, KEY_NAME)
    except keys.KeyMissing:  # silent-ok: ключа в настройках нет — дальше окружение
        return _from_environment()
    return PsiKey(found.value, KeySource.SETTINGS, found.fingerprint)


def _from_environment() -> PsiKey:
    """Ключ окружения или отказ: пусто и заглушка образца — не ключ."""
    value = config.psi.key.get_secret_value()
    if not value or value.startswith(PLACEHOLDER):
        raise keys.KeyMissing(NO_KEY)
    return PsiKey(value, KeySource.ENV, keys.outside(KEY_NAME, value).fingerprint)


async def speed_plan(session: AsyncSession, audit_id: object) -> list[str]:
    """Стратегии аудита: первый вызов записывает текущие `PSI_STRATEGIES`, следующие читают
    записанное. Вторая сессия гонки ждёт строку и получает выбор первой."""
    number = checked_number(audit_id, AUDIT_NUMBER)
    choose = (
        update(Audit)
        .where(Audit.id == number, Audit.speed_strategies.is_(None))
        .values(speed_strategies=list(config.psi.strategies))
        .returning(Audit.speed_strategies)
        .execution_options(synchronize_session=False)
    )
    chosen = (await session.execute(choose)).scalar_one_or_none()
    if chosen is None:
        written = select(Audit.speed_strategies).where(Audit.id == number)
        chosen = (await session.execute(written)).scalar_one_or_none()
    if chosen is None:
        raise AuditRefusedError(NO_AUDIT.format(number))
    return chosen


async def write_speed(
    session: AsyncSession, audit_id: object, path: str, read: SpeedRead, *, key: PsiKey | None
) -> Stored:
    """Строка замера; уже есть — прежняя не меняется, исход — её. `key` — ключ запроса, у строки
    без запроса его нет."""
    row = _row(checked_number(audit_id, AUDIT_NUMBER), path, read, key)
    columns = (AuditSpeed.id, AuditSpeed.outcome)
    place = (
        insert(AuditSpeed)
        .values(**row)
        .on_conflict_do_nothing(
            index_elements=[AuditSpeed.audit_id, AuditSpeed.path, AuditSpeed.strategy]
        )
    )
    made = (await session.execute(place.returning(*columns))).one_or_none()
    if made is not None:
        return Stored(made.id, made.outcome, True)
    kept = select(*columns).where(
        AuditSpeed.audit_id == row["audit_id"],
        AuditSpeed.path == path,
        AuditSpeed.strategy == row["strategy"],
    )
    found = (await session.execute(kept)).one()
    return Stored(found.id, found.outcome, False)


async def close_speed(
    session: AsyncSession,
    step_id: object,
    audit_id: object,
    path: str,
    read: SpeedRead,
    *,
    last: bool,
    key: PsiKey | None,
) -> Closed:
    """Закрыть попытку замера. «Повтор поможет» или стоп этапа на непоследней попытке — «не удался
    (повтор поможет)» без строки: замер ждёт следующей попытки. Иначе — строка и «сделан» с её
    номером и исходом."""
    if (read.retry or read.stop) and not last:
        return await fail_step(session, step_id, read.reason, failure=StepFailure.RETRY)
    stored = await write_speed(session, audit_id, path, read, key=key)
    result = {"speed": stored.number, "outcome": stored.outcome.value}
    return await finish_step(session, step_id, result)


async def form_stop(session: AsyncSession, audit_id: int, count: int) -> int | None:
    """Последний шаг серии ошибок формы в порядке завершения попыток.

    Строки без запроса и подтверждённые обрывы до отправки не участвуют. Отказ после
    запроса с повтором хранится только в шаге и прерывает серию. Номер шага разрешает
    совпадение времени завершения.
    """
    query = (
        select(AuditStep.id, AuditSpeed.kind)
        .select_from(AuditStep)
        .outerjoin(
            AuditSpeed,
            (AuditSpeed.id == AuditStep.result["speed"].as_integer())
            & (AuditSpeed.audit_id == AuditStep.audit_id),
        )
        .where(
            AuditStep.audit_id == audit_id,
            AuditStep.kind == StepKind.SPEED,
            AuditStep.finished_at.is_not(None),
            or_(
                (AuditStep.status == StepStatus.FAILED) & (AuditStep.error != BEFORE_REQUEST),
                AuditSpeed.key_source.is_not(None),
            ),
        )
        .order_by(AuditStep.finished_at.desc(), AuditStep.id.desc())
        .limit(count)
    )
    recent = (await session.execute(query)).all()
    if len(recent) == count and all(row.kind is Kind.FORM for row in recent):
        return int(recent[0].id)
    return None


async def mark_form_alarm(session: AsyncSession, audit_id: int, step_id: int) -> bool:
    """Однократно закрепить постановку тревоги за завершившим серию шагом аудита."""
    mark = (
        update(AuditStep)
        .where(
            AuditStep.id == step_id,
            AuditStep.audit_id == audit_id,
            AuditStep.kind == StepKind.SPEED,
            AuditStep.status == StepStatus.DONE,
            AuditStep.result["form_alarm"].as_boolean().is_(None),
        )
        .values(result=AuditStep.result.op("||")({"form_alarm": True}))
        .returning(AuditStep.id)
        .execution_options(synchronize_session=False)
    )
    return (await session.execute(mark)).scalar_one_or_none() is not None


async def speed_rows(session: AsyncSession, audit_id: object, strategy: str) -> list[SpeedRow]:
    """Замеры аудита одной стратегией по порядку путей — побайтному, от локали базы не зависит."""
    number = checked_number(audit_id, AUDIT_NUMBER)
    columns = (getattr(AuditSpeed, name) for name in SpeedRow.__dataclass_fields__)
    query = (
        select(*columns)
        .where(AuditSpeed.audit_id == number, AuditSpeed.strategy == _strategy(strategy))
        .order_by(AuditSpeed.path.collate("C"))
    )
    return [_speed_row(dict(row._mapping)) for row in await session.execute(query)]


def _speed_row(row: dict[str, object]) -> SpeedRow:
    """Строка базы значениями разбора: блоки JSONB — снова `Lab` и `Crux`."""
    blocks = {"lab": Lab, "page": Crux, "origin": Crux}
    for name, block in blocks.items():
        found = row[name]
        if isinstance(found, dict):
            row[name] = block(
                **{k: Metric(**v) if isinstance(v, dict) else v for k, v in found.items()}
            )
    return SpeedRow(**row)  # type: ignore[arg-type]


def _strategy(value: object) -> SpeedStrategy:
    if value not in tuple(SpeedStrategy):
        raise AuditRefusedError(STRATEGY)
    return SpeedStrategy(str(value))


def _row(audit_id: int, path: object, read: SpeedRead, key: PsiKey | None) -> dict[str, object]:
    """Колонки строки замера после проверки входа."""
    if not (isinstance(path, str) and is_clean(path) and 1 <= len(path.encode()) <= MAX_PATH_BYTES):
        raise AuditRefusedError(PATH)
    failed = read.outcome is Outcome.FAILED
    if failed and not 1 <= len(read.reason) <= 1000:
        raise AuditRefusedError(REASON)
    if not all(map(is_clean, _texts(read))):
        raise AuditRefusedError(TEXTS)
    blocks = {name: getattr(read, name) for name in ("lab", "page", "origin")}
    return {
        "audit_id": audit_id,
        "path": path,
        "strategy": _strategy(read.strategy),
        "outcome": read.outcome,
        "reason": read.reason if failed else None,
        "kind": read.kind,
        "final_url": read.final_url,
        **{name: block and asdict(block) for name, block in blocks.items()},
        "origin_fallback": read.origin_fallback,
        "version": read.version,
        "analyzed_at": read.analyzed_at,
        "seconds": read.seconds,
        "key_source": key and key.source,
        "key_fingerprint": key and key.fingerprint,
        "copy": read.copy,
    }


def _texts(read: SpeedRead) -> Iterator[str]:
    """Все тексты значения: причина, адрес, версия, время и тексты блоков."""
    yield from filter(None, (read.reason, read.final_url, read.version, read.analyzed_at))
    blocks: tuple[Lab | Crux | None, ...] = (read.lab, read.page, read.origin)
    for block in blocks:
        for value in asdict(block).values() if block else ():
            yield (value["note"] if isinstance(value, dict) else value) or ""
