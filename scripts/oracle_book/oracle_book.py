"""Замер книги отчёта у предела размера (Ч5.6б, A1012): сборка, проверка собранного стоп-листом и
сверкой чисел и тело в базу одним значением — одним процессом в свежем контейнере.

Каталог смонтирован только для чтения в сервис `book` (`compose.yaml` рядом); зовёт шаг
`scripts/stack_oracle_book.py`, он же судит ответ. Пик — `memory.peak` своей cgroup: он копится с
рождения контейнера, поэтому контейнер на замер — новый. Ответ — одна строка JSON.

    python /oracle_book/oracle_book.py            книга у `xls.SIZE_LIMIT`
    python /oracle_book/oracle_book.py <байт>     книга другого размера: проба порчей и тесты
"""

from __future__ import annotations

import asyncio
import base64
import json
import random
import sys
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path

# База памяти — как у процесса этапа: модули воркера грузятся до сборки.
import ai_geo_audit.worker.jobs
import ai_geo_audit.worker.service  # noqa: F401
from ai_geo_audit.checks.verdict import Status
from ai_geo_audit.reports import xls
from ai_geo_audit.reports.data import (
    Block,
    CheckRow,
    Counts,
    PageRow,
    Passport,
    ReportData,
    Score,
    Summary,
    Words,
)
from ai_geo_audit.reports.numbers import Recount, verify
from ai_geo_audit.reports.readback import inspect
from ai_geo_audit.reports.stoplist import parse
from ai_geo_audit.storage import build_engine
from sqlalchemy import LargeBinary, bindparam, func, select

CGROUP = Path("/sys/fs/cgroup")
#: Ширины строки «Страниц» — у пределов колонок базы: путь, деталь, основа.
PATH, DETAIL, BASIS = 2048, 1000, 200
#: Строк пробной книги — по ней считается вес строки; доля цели, в которую метит книга.
SAMPLE, NEAR = 200, 0.99
CODE, NAME, BLOCK = "1.1", "Проверка", "Блок"
#: Придуманный стоп-лист: запись каждого вида, в книге их нет.
STOPLIST = "zzканарейк\n\\bzzдром\\b\n.zzq\n"
WORDS = Words(
    status={str(status): str(status) for status in Status},
    importance={"low": "низкая"},
    scope={"pages": "страницы"},
)
SUMMARY = Summary(
    score=Score(value=0, checked=1, total=1),
    counts=Counts(ok=0, attention=0, error=1, no_data=0),
    blocks=(Block(BLOCK, Score(value=0, checked=1, total=1)),),
)
PASSPORT = Passport(
    site="example.test",
    audit_id=1,
    check_set="Набор",
    set_version=1,
    edition=1,
    mode="обычный",
    language="ru",
    country="KZ",
    built_at=datetime(2026, 12, 15, tzinfo=UTC),
    file_version=1,
)


def _text(source: random.Random, length: int) -> str:
    """Случайный текст из 32 знаков: архив его почти не сжимает, как худшие данные сайта."""
    return base64.b32encode(source.randbytes(length)).decode("ascii").lower()[:length]


def _rows(source: random.Random, count: int) -> Iterator[PageRow]:
    """Выводы страниц потоком: каждая строка порождается при чтении, списка в памяти нет."""
    for _ in range(count):
        yield PageRow(
            code=CODE,
            name=NAME,
            path="/" + _text(source, PATH - 1),
            status=str(Status.ERROR),
            basis_text=_text(source, BASIS),
            value=None,
            threshold=None,
            detail=_text(source, DETAIL),
        )


def _data(count: int) -> ReportData:
    """Данные отчёта: одна проверка уровня страниц, `count` её выводов — все «Ошибка»."""
    check = CheckRow(
        code=CODE,
        block=BLOCK,
        name=NAME,
        importance="low",
        scope="pages",
        status=str(Status.ERROR),
        basis_text="основа",
        value=None,
        threshold=None,
        unit=None,
        pages=Counts(ok=0, attention=0, error=count, no_data=0),
        detail=None,
        recommendation=None,
    )
    source = random.Random(7)  # noqa: S311 -- данные замера, а не секрет
    return ReportData(PASSPORT, SUMMARY, (check,), _rows(source, count), WORDS)


def built(target: int) -> tuple[bytes, str | None]:
    """Книга не больше `target` байт и причина отказа её проверок; `None` — годна."""
    row = len(xls.build(_data(SAMPLE))) / SAMPLE
    data = _data(int(target * NEAR / row))
    body = xls.build(data, size_limit=target)
    found = inspect(body, parse(STOPLIST))
    if not found.ok:
        return body, found.reason
    pages = {check.code: check.pages for check in data.checks if check.pages is not None}
    return body, verify(body, data, recount=Recount(data.summary, pages)).reason


async def _stored(body: bytes) -> int:
    """Тело — базе одним параметром `bytea`, как при записи версии файла; ответ — сколько дошло.

    Таблица не нужна: копии тела в процессе делает отправка параметра, а не вид команды.
    """
    engine = build_engine("book")
    try:
        async with engine.connect() as connection:
            sent = bindparam("body", body, type_=LargeBinary)
            return int(await connection.scalar(select(func.octet_length(sent))) or 0)
    finally:
        await engine.dispose()


def _number(path: Path) -> int | None:
    """Число из файла cgroup; файла нет или в нём слово — `None`."""
    try:
        return int(path.read_text(encoding="ascii"))
    except (OSError, ValueError):
        return None


def memory(cgroup: Path) -> dict[str, int | None]:
    """Пик, предел и кэш файлов своей cgroup, байт."""
    rows = (line.split() for line in (cgroup / "memory.stat").read_text("ascii").splitlines())
    stat = {row[0]: int(row[1]) for row in rows}
    peak, limit = _number(cgroup / "memory.peak"), _number(cgroup / "memory.max")
    return {"peak": peak, "limit": limit, "cache": stat["file"]}


def answer(target: int, cgroup: Path) -> dict[str, int | str | None]:
    """Замер: цель, размер книги, сколько дошло до базы, причина отказа и память после записи."""
    body, reason = built(target)
    stored = asyncio.run(_stored(body))
    found: dict[str, int | str | None] = {
        "target": target,
        "size": len(body),
        "stored": stored,
    }
    return found | {"reason": reason} | memory(cgroup)


def main(words: Sequence[str], cgroup: Path = CGROUP) -> None:
    target = int(words[0]) if words else xls.SIZE_LIMIT
    print(json.dumps(answer(target, cgroup), ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
