"""Запись страниц (Ч4.4): строка на путь аудита из итога запроса страницы и закрытие шага страницы —
в транзакции вызывающего, без своих фиксаций и откатов (как шаги Ч3.1в).

Путь записан — строка прежняя, вызывающий получает её итог с отметкой «уже есть»: повтор и гонка
двух записей не меняют записанного. Перенаправление на другую страницу сайта — две строки: путь
шага — «перенаправление» с цепочкой целиком, путь цели — содержимое последнего ответа. Код строки
— последнего ответа на её пути. Вход, который база не примет, — отказ словами до запроса к базе;
аудита нет — отказ после чтения, транзакция вызывающего жива. Модуль лежит в `audits`, а не в
`crawl`: он берёт шаги и модели аудитов, а `crawl` слоем ниже.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import timedelta
from typing import Final, NamedTuple

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.closing import STEP_NUMBER, Closed, fail_step, finish_step
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit, AuditPage, PageSource
from ai_geo_audit.audits.steps import AUDIT_NUMBER, NO_AUDIT, checked_number, is_clean
from ai_geo_audit.crawl.page_fetch import Outcome, PageFetch

PATH: Final = "путь страницы — строка от 1 до 2048 байт UTF-8 без знака NUL"
OTHER_PATH: Final = "путь запроса «{got}» — не путь шага «{path}»"
SOURCE: Final = "источник страницы — crawl или export"
#: Причина строки пути шага, когда содержимое легло строкой цели.
ELSEWHERE: Final = "на другую страницу сайта"


class Stored(NamedTuple):
    """Строка пути: номер, исход, код; `written` — записана сейчас, иначе «уже есть»."""

    number: int
    outcome: Outcome
    status: int | None
    written: bool


async def write_page(
    session: AsyncSession,
    audit_id: object,
    path: object,
    fetched: PageFetch,
    *,
    source: object = PageSource.CRAWL,
) -> Stored:
    """Строка пути из итога запроса; путь записан — без записи, итогом записанной строки."""
    audit = checked_number(audit_id, AUDIT_NUMBER)
    page = _checked_path(path)
    if not (isinstance(source, str) and source in PageSource):
        raise AuditRefusedError(SOURCE)
    await _require_audit(session, audit)
    return await _write(session, audit, page, PageSource(source), _values(fetched))


async def close_page(
    session: AsyncSession,
    step_id: object,
    audit_id: object,
    path: object,
    fetched: PageFetch,
    *,
    last: bool,
) -> Closed:
    """Закрытие шага страницы: «повтор поможет» и попытка не последняя — «не удался» без записи;
    иначе — строки по путям и «сделан» итогом строки пути шага."""
    number = checked_number(step_id, STEP_NUMBER)
    audit = checked_number(audit_id, AUDIT_NUMBER)
    page = _checked_path(path)
    if fetched.path != page:
        raise AuditRefusedError(OTHER_PATH.format(got=fetched.path, path=page))
    if fetched.retry and not last:
        return await fail_step(session, number, fetched.reason, failure="retry")
    await _require_audit(session, audit)
    rows = _rows(page, fetched)
    stored = [await _write(session, audit, target, PageSource.CRAWL, row) for target, row in rows]
    first = stored[0]
    result = {"page": first.number, "outcome": str(first.outcome), "status": first.status}
    return await finish_step(session, number, result)


def given_up(url: str, words: str) -> PageFetch:
    """Итог «не прочитана» страницы, чьи попытки кончились без закрытия: причина — слова исхода."""
    return PageFetch(
        url=url,
        path=None,
        final_url=url,
        final_path=None,
        status=None,
        outcome=Outcome.FAILED,
        reason=words,
    )


async def page_counts(session: AsyncSession, audit_id: object) -> dict[Outcome, int]:
    """Число записей аудита по исходам; записей нет — пусто."""
    audit = checked_number(audit_id, AUDIT_NUMBER)
    query = (
        select(AuditPage.outcome, func.count())
        .where(AuditPage.audit_id == audit)
        .group_by(AuditPage.outcome)
    )
    return dict((await session.execute(query)).all())


def _checked_path(path: object) -> str:
    """Путь, который база примет: строка от 1 до 2048 байт UTF-8 без NUL и суррогатов."""
    if not (isinstance(path, str) and is_clean(path) and 1 <= len(path.encode()) <= 2048):
        raise AuditRefusedError(PATH)
    return path


def _status_on(path: str, fetched: PageFetch) -> int | None:
    """Код последнего ответа цепочки на пути `path`; ответа на нём не было — нет."""
    codes = [hop.status for hop in fetched.chain if hop.path == path]
    return codes[-1] if codes else None


def _values(fetched: PageFetch) -> dict[str, object]:
    """Колонки строки из итога запроса как есть; причины нет — NULL, время — интервалом."""
    return {
        "url": fetched.url,
        "final_url": fetched.final_url,
        "status": fetched.status,
        "outcome": fetched.outcome,
        "reason": fetched.reason or None,
        "cause": fetched.cause,
        "chain": [asdict(hop) for hop in fetched.chain],
        "headers": [list(pair) for pair in fetched.headers],
        "elapsed": timedelta(seconds=fetched.seconds),
        "body_bytes": fetched.body_bytes,
        "truncated": fetched.truncated,
        "copy": fetched.copy,
    }


def _rows(path: str, fetched: PageFetch) -> list[tuple[str, dict[str, object]]]:
    """Строки по путям, первая — пути шага. Последний запрос на пути шага — строка итога как есть.
    Иначе код строки пути шага — последнего ответа на её пути, заголовков нет: они не её ответа;
    исход — не «перенаправление» — ещё строка цели с содержимым последнего ответа."""
    values = _values(fetched)
    target = fetched.final_path
    if target == path:
        return [(path, values)]
    step = values | {"status": _status_on(path, fetched), "headers": []}
    if target is None or fetched.outcome is Outcome.REDIRECT:
        return [(path, step)]
    moved = step | {
        "outcome": Outcome.REDIRECT,
        "reason": ELSEWHERE,
        "cause": None,
        "body_bytes": 0,
        "truncated": False,
        "copy": None,
    }
    own = fetched.chain[-1:] if fetched.status is not None else ()
    answer = values | {
        "url": fetched.final_url,
        "chain": [asdict(hop) for hop in own],
        "elapsed": timedelta(seconds=fetched.final_seconds),
    }
    return [(path, moved), (target, answer)]


async def _require_audit(session: AsyncSession, audit: int) -> None:
    """Аудита нет — отказ после чтения, до вставки: ошибка ключа сорвала бы транзакцию
    вызывающего."""
    if (await session.execute(select(Audit.id).where(Audit.id == audit))).first() is None:
        raise AuditRefusedError(NO_AUDIT.format(audit))


async def _write(
    session: AsyncSession, audit: int, path: str, source: PageSource, row: dict[str, object]
) -> Stored:
    """Вставка строки пути; путь записан — итог записанной строки без записи."""
    values = {"audit_id": audit, "path": path, "source": source, **row}
    insert_page = (
        insert(AuditPage)
        .values(values)
        .on_conflict_do_nothing(index_elements=["audit_id", "path"])
        .returning(AuditPage.id, AuditPage.outcome, AuditPage.status)
    )
    made = (await session.execute(insert_page)).first()
    if made is not None:
        return Stored(made.id, made.outcome, made.status, written=True)
    kept = select(AuditPage.id, AuditPage.outcome, AuditPage.status).where(
        AuditPage.audit_id == audit, AuditPage.path == path
    )
    found = (await session.execute(kept)).one()
    return Stored(found.id, found.outcome, found.status, written=False)
