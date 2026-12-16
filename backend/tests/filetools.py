"""Аудит на этапе «файл» для тестов Ч5.6в: аудит R (`test_reports_source`) с закрытыми шагами
проверок, взятый задачей `ring-…a`; настройка стоп-листа; версии файла, шаги и исходящие — новыми
соединениями.

День последнего закрытого шага проверок — `DAY`, не сегодня: имя файла берёт его, а не час сборки.
Стоп-лист — придуманные записи образца (`reports_sample.STOPLIST`)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple

import dbtools
import pytest
import redistools
import reports_sample as sample
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_claim import take
from test_audits_create import execute
from test_audits_domain import CANON
from test_checks_record import JOB_A, fetch
from test_reports_source import CODES, audit_r

from ai_geo_audit import alerts, config

#: Конец последнего шага проверок: в другом поясе это уже следующий день — имя берёт день UTC.
FINISHED = datetime(2026, 12, 3, 23, 30, tzinfo=UTC)
DAY = "2026-12-03"
CHECK_STEPS = (
    "INSERT INTO audit_steps (audit_id, kind, target, status, result, finished_at)"
    " SELECT $1, 'check', code, 'done', '{}', $2 FROM unnest($3::text[]) AS code"
)
FILES = (
    "SELECT audit_id, kind, language, version, state, name, body, size, sha256, reason"
    " FROM report_files ORDER BY version"
)
FILE_STEPS = "SELECT target, status, result FROM audit_steps WHERE kind = 'file'"
DONE = "UPDATE audits SET status = 'done' WHERE id = $1"


class Work(NamedTuple):
    """Работа этапа — как у исполнителя Ч3.3б."""

    engine: AsyncEngine
    audit: int
    job: str


def name_of(version: int) -> str:
    return f"{CANON}_{DAY}_v{version}.xlsx"


async def at_file_stage(
    engine: AsyncEngine, *, skip: tuple[str, ...] = (), closed: bool = True
) -> int:
    """Аудит R, взятый задачей `JOB_A` на этапе «файл»: шаги проверок закрыты (`closed`), итогов нет
    только у кодов `skip`; номер аудита."""
    number = await audit_r(engine, skip=skip)
    if closed:
        await execute(CHECK_STEPS, number, FINISHED, [code for code in CODES if code not in skip])
    assert (await take(engine, JOB_A, "file")).number == number
    return number


async def finished(engine: AsyncEngine, *, skip: tuple[str, ...] = (), closed: bool = True) -> int:
    """Тот же аудит в «готов» без версий файла — законченный до этой поставки."""
    number = await at_file_stage(engine, skip=skip, closed=closed)
    await execute(DONE, number)
    return number


async def files() -> list[dict[str, Any]]:
    """Версии файла по порядку — новым соединением, то есть зафиксированные."""
    return [dict(row) for row in await fetch(FILES)]


async def file_steps() -> list[tuple[str, str]]:
    """Шаги «файл»: цель и состояние."""
    return [(row["target"], row["status"]) for row in await fetch(FILE_STEPS)]


def outbox() -> list[list[str]]:
    """Тревоги исходящих по порядку постановки — строками, без строки времени."""
    raw = redistools.client(redistools.session_db()).lrange(alerts.OUTBOX, 0, -1)
    texts = [json.loads(item)["text"].split("\n") for item in reversed(raw)]
    return [[line for line in text if not line.startswith("Время: ")] for text in texts]


def use_stoplist(monkeypatch: pytest.MonkeyPatch, path: Path | str) -> None:
    """Путь к стоп-листу в настройке процесса; пусто — не задан."""
    monkeypatch.setattr(config, "reports", config.ReportSettings(stoplist_file=str(path)))


def use_service(monkeypatch: pytest.MonkeyPatch, redis: str, folder: Path) -> Path:
    """Настройки процесса этапа: база и исходящие — тестовые, временные файлы — пустая папка
    `folder/tmp`, стоп-лист — образец файлом; путь к нему."""
    storage = config.StorageSettings(database_url=dbtools.own_url(), redis_url=redis)
    monkeypatch.setattr(config, "storage", storage)
    (folder / "tmp").mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(folder / "tmp"))
    stoplist = folder / "stoplist.txt"
    stoplist.write_text(sample.STOPLIST, encoding="utf-8")
    use_stoplist(monkeypatch, stoplist)
    return stoplist
