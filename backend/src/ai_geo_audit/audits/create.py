"""Создание аудита (Ч3.1): своя транзакция под замком `AUDIT_START`, исход значением.

Порядок спеки: в начатой транзакции — отказ до замка, её не трогаем; ввод — функциями Ч3.1а до
запроса к базе, в потоке; первыми запросами — предел ожидания и замок; под замком — пары из
настройки, активная редакция, версия набора `FOR SHARE` с `populate_existing`, сверка пары «версия —
редакция» `codes_of`, поиск «такого же» столбцами, вставка «в очереди» с прогнозом длительности
(Ч3.7, посчитан до базы) и явная фиксация. Код 55P03 на замке и на любом запросе работы — отказ
«другая запись»; сбой до фиксации — «аудит не создан», на фиксации — `rollback()` и «мог быть
создан». Тексты исключений базы, драйвера и кодека в отказы и сбои не идут (L57). Уровень — READ
COMMITTED, умолчание базы: под REPEATABLE READ снимок взял бы первый запрос до ожидания замка, и
поиск не увидел бы аудит первого (L246).

Запуск по HTTP (Ч3.9в1) — аргумент `launch`: сразу за замком — ключ запроса (свой повтор — исход
без записи `replay`, чужое тело — `KeyTakenError`), перед вставкой — автор для журнала смен статуса,
после неё — строка ключа. Без `launch` поведение прежнее. Отказы, которые маршрут отвечает иначе,
различает класс, а не текст: `AuditBusyError`, `AuditSetError`, `AuditUnsetError`.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Final, NamedTuple, cast

from sqlalchemy import insert, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit import config
from ai_geo_audit.audits import forecast, request_keys
from ai_geo_audit.audits.domain import AuditRefusedError, display
from ai_geo_audit.audits.models import ACTIVE, WORDS, Audit, AuditMode, AuditStatus
from ai_geo_audit.audits.params import Limits, Params, check_locale, check_params
from ai_geo_audit.audits.request_keys import Launch
from ai_geo_audit.reference.models import ReferenceRevision
from ai_geo_audit.reference.store import NOT_LOADED, NotLoadedError, active_revision
from ai_geo_audit.sets import service
from ai_geo_audit.sets.models import CheckSet, CheckSetVersion, VersionStatus
from ai_geo_audit.settings import values
from ai_geo_audit.storage import locks

#: Предел ожидания замка и строки версии, с — константа без настройки: правка — через ревью.
LOCK_WAIT_SECONDS = 10
_LOCK_NOT_AVAILABLE: Final = "55P03"
NOT_FRESH: Final = "создание аудита — с новой транзакции: закройте начатую и повторите"
BUSY: Final = "аудиты сейчас пишет другая запись: ждали {} с — повторите позже"
NO_SET: Final = "версия набора не выбрана — выберите набор"
BAD_LOCALES: Final = (
    "список стран и языков в настройках не годится — его поправит Админ в настройках"
)
NOT_ACTIVE: Final = (
    "набор «{}», версия {} уже не активна — перечитайте наборы и выберите набор снова"
)
OTHER_REVISION: Final = "опубликуйте версию набора под редакцию {} или возьмите встроенный"
OFF_CATALOG: Final = (
    "код метрики или проверки выдачи вне каталога сервиса — опубликуйте версию набора без него"
    " или возьмите встроенный"
)
CREATED: Final = "создан: № {}, {}"
SAME: Final = "такой же аудит уже идёт: № {}, {}, {}"
REPLAY: Final = "повтор запроса: аудит № {} уже создан, {}"
WRITE_FAILED: Final = "сбой записи: {} — аудит не создан, повторите"
COMMIT_FAILED: Final = (
    "сбой на фиксации: {} — аудит мог быть создан; перечитайте аудиты перед повтором"
)
#: Своя строка создания по причине: начало строк `codes_of` — шаблоны из main, до места числа.
REASONS: Final = (
    ((service.NOT_IN_REVISION,), OTHER_REVISION),
    ((service.NO_METRIC, service.NO_ANSWER), OFF_CATALOG),
)


class AuditBusyError(AuditRefusedError):
    """Замок создания или строку версии дольше предела держит другая запись — повторить позже."""


class AuditSetError(AuditRefusedError):
    """Набор не годится: версии нет, она не активна или её коды — не под редакцию и каталоги."""


class AuditUnsetError(AuditRefusedError):
    """Ключ настроек не задан: сбой сервиса, а не ввода — исправляет не тот, кто создаёт."""


class AuditWriteError(RuntimeError):
    """Сбой до фиксации: транзакция откатилась, аудит не создан."""


class AuditCommitError(RuntimeError):
    """Сбой на фиксации: аудит мог быть создан — перечитать аудиты перед повтором."""


class Created(NamedTuple):
    """Исход создания: номер аудита, его статус, слова исхода, записан ли; `replay` — тот же
    запрос уже создал этот аудит раньше."""

    number: int
    status: AuditStatus
    words: str
    written: bool
    replay: bool = False

    @property
    def ring(self) -> bool:
        """Звонок очереди нужен только новому аудиту."""
        return self.written


def _limits() -> Limits:
    """Пределы ввода из настроек в момент вызова, до базы: варианты и умолчание лимита страниц,
    пределы приоритетных страниц и конкурентов. Ключ не задан — отказ «не задан `<ключ>`»: вне боя
    создание его называет (A902), в бою без ключа не идёт старт."""
    audit = config.audit
    try:
        return Limits(
            config.need(audit, "page_limits"),
            config.need(audit, "page_limit_default"),
            config.need(audit, "priority_pages_max"),
            config.need(audit, "competitors_max"),
        )
    except config.NotSetError as missing:
        raise AuditUnsetError(str(missing)) from None


def _forecast(params: Params) -> int:
    """Прогноз длительности по режиму и пределу аудита — по ключам в миг создания, до базы (К17).
    Ключ пары режима не задан — отказ «не задан `<ключ>`»: пару другого режима создание не читает
    (A1747); пределы ввода читаются раньше (A902)."""
    try:
        return forecast.seconds(AuditMode(params.mode), params.page_limit)
    except config.NotSetError as missing:
        raise AuditUnsetError(str(missing)) from None


async def create_audit(
    session: AsyncSession,
    raw: Mapping[str, object],
    *,
    set_version_id: object,
    launch: Launch | None = None,
) -> Created:
    """Аудит «в очереди» по вводу человека и версии набора — порядок спеки. Создан — фиксация;
    «такой же» и, с `launch`, свой повтор — исходы без записи и откат; отказ — `AuditRefusedError`
    и откат; сбой — `AuditWriteError` или `AuditCommitError`. После любого исхода, кроме отказа в
    начатой транзакции, сессия не в транзакции и замка `AUDIT_START` у неё нет."""
    if session.in_transaction():
        raise AuditRefusedError(NOT_FRESH)
    params = await asyncio.to_thread(check_params, raw, _limits())
    seconds = _forecast(params)
    if type(set_version_id) is not int:
        raise AuditRefusedError(NO_SET)
    try:
        outcome = await _work(session, params, set_version_id, seconds, launch)
    except AuditRefusedError:
        await session.rollback()
        raise
    except Exception as failure:
        await session.rollback()
        raise _failure(failure) from None
    if not outcome.written:
        await session.rollback()
        return outcome
    try:
        await session.commit()
    except Exception as failure:
        await session.rollback()
        raise AuditCommitError(COMMIT_FAILED.format(type(failure).__name__)) from None
    return outcome


async def _work(
    session: AsyncSession, params: Params, version_id: int, seconds: int, launch: Launch | None
) -> Created:
    """Шаги под замком по порядку спеки: ключ запроса — первым, версия и пара читаются раньше поиска
    такого же."""
    await _lock(session)
    if launch is not None:
        before = await replayed(session, launch)
        if before is not None:
            return before
    params = await _locale(session, params)
    revision = await _revision(session)
    version = await _version(session, version_id)
    await _pair(session, version.id, revision)
    same = await _same(session, params)
    if same is not None:
        return same
    if launch is not None:
        await _author(session, launch.user_id)
    number, status = await insert_audit(session, params, version_id, revision.id, seconds)
    if launch is not None:
        await request_keys.keep(session, launch, number)
    return Created(number, status, CREATED.format(number, WORDS[status]), written=True)


async def replayed(session: AsyncSession, launch: Launch) -> Created | None:
    """Исход повтора — аудит, который этот запрос уже создал, с нынешним статусом; `None` — запрос
    новый. Ключ другого запроса — `KeyTakenError`."""
    done = await request_keys.seen(session, launch)
    if done is None:
        return None
    query = select(Audit.id, Audit.status).where(Audit.id == done.audit_id)
    number, status = (await session.execute(query)).one()
    return Created(number, status, REPLAY.format(number, WORDS[status]), False, replay=True)


async def _author(session: AsyncSession, user_id: int) -> None:
    """Автор строки «— → в очереди»: настройка транзакции, её читает триггер журнала (Ч3.9б)."""
    setting = text("SELECT set_config('ai_geo_audit.author', :author, true)")
    await session.execute(setting, {"author": str(user_id)})


async def _lock(session: AsyncSession) -> None:
    """Первые запросы транзакции: предел ожидания на сервере и замок `AUDIT_START`."""
    setting = text("SELECT set_config('lock_timeout', :value, true)")
    await session.execute(setting, {"value": f"{LOCK_WAIT_SECONDS}s"})
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": locks.AUDIT_START})


async def _locale(session: AsyncSession, params: Params) -> Params:
    """Пара страны и языка против списка из настройки под замком; негодный список — отказ."""
    try:
        found = await values.current(session, "audit_locales")
    except values.SettingInvalid:
        raise AuditRefusedError(BAD_LOCALES) from None
    # значение проверил реестр настроек: список пар «страна, язык»
    return check_locale(params, cast("list[list[str]]", found.value))


async def _revision(session: AsyncSession) -> ReferenceRevision:
    try:
        return await active_revision(session)
    except NotLoadedError:
        raise AuditRefusedError(NOT_LOADED) from None


async def _version(session: AsyncSession, version_id: int) -> CheckSetVersion:
    """Версия набора — только активная: строка `FOR SHARE` (публикация и архив ждут фиксацию
    создания), статус — из базы, а не из карты сессии (`populate_existing`). Объект держит
    вызывающий: `codes_of` берёт его же из карты сессии."""
    query = (
        select(CheckSetVersion, CheckSet.name)
        .join(CheckSet, CheckSet.id == CheckSetVersion.set_id)
        .where(CheckSetVersion.id == version_id)
        .with_for_update(read=True, of=CheckSetVersion)
        .execution_options(populate_existing=True)
    )
    found = (await session.execute(query)).first()
    if found is None:
        raise AuditSetError(service.NO_VERSION.format(version_id))
    version, name = found
    if version.status == VersionStatus.DRAFT:
        raise AuditSetError(service.DRAFT.format(name, version.number))
    if version.status != VersionStatus.ACTIVE:
        raise AuditSetError(NOT_ACTIVE.format(name, version.number))
    return version


async def _pair(session: AsyncSession, version_id: int, revision: ReferenceRevision) -> None:
    """Коды версии — в активной редакции и в каталогах кода: строки `codes_of` как есть и своя
    строка создания на каждую причину."""
    try:
        await service.codes_of(session, version_id, revision.id)
    except service.SetRefusedError as refusal:
        lines = str(refusal).split("\n")
        found = [
            reason.format(revision.number)
            for templates, reason in REASONS
            if any(line.startswith(tuple(t.split("{}")[0] for t in templates)) for line in lines)
        ]
        raise AuditSetError("\n".join([*lines, *found])) from None


async def _same(session: AsyncSession, params: Params) -> Created | None:
    """Незаконченный аудит той же тройки — столбцами из базы, без карты сессии."""
    query = select(Audit.id, Audit.status, Audit.domain).where(
        Audit.domain == params.domain,
        Audit.language == params.language,
        Audit.country == params.country,
        Audit.status.in_(ACTIVE),
    )
    found = (await session.execute(query)).first()
    if found is None:
        return None
    number, status, domain = found
    return Created(number, status, SAME.format(number, WORDS[status], display(domain)), False)


async def insert_audit(
    session: AsyncSession, params: Params, version_id: int, revision_id: int, seconds: int
) -> tuple[int, AuditStatus]:
    """Вставка аудита «в очереди» — номер и статус из базы; точка подмены сбоя записи (A363).
    Колонки — поля `Params` под теми же именами, кроме пометок домена; прогноз — `seconds`."""
    columns = params._asdict()
    del columns["notes"]
    new = insert(Audit).values(
        **columns,
        check_set_version_id=version_id,
        reference_revision_id=revision_id,
        forecast_seconds=seconds,
    )
    number, status = (await session.execute(new.returning(Audit.id, Audit.status))).one()
    return number, status


def _failure(failure: Exception) -> AuditRefusedError | AuditWriteError:
    """55P03 на замке или на строке версии — отказ «другая запись»; иное — «аудит не создан»."""
    sqlstate = getattr(failure.orig, "sqlstate", None) if isinstance(failure, DBAPIError) else None
    if sqlstate == _LOCK_NOT_AVAILABLE:
        return AuditBusyError(BUSY.format(LOCK_WAIT_SECONDS))
    return AuditWriteError(WRITE_FAILED.format(type(failure).__name__))
