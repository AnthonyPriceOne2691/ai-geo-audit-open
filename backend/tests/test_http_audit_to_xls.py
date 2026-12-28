"""Один аудит от авторизованного POST до карточки и сохранённой книги.

Временные PostgreSQL, Redis, учётки и таблица ключей принадлежат оснастке создания.
Штатный воркер получает единственную задачу из очереди. Синтетическими являются
ответы сайта, справочник, настройки и стоп-лист. Ожидания для книги и карточки
считаются отдельно от кода сводки по зафиксированным результатам проверок.
"""

from __future__ import annotations

import asyncio
import hashlib
import tempfile
from collections import Counter
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction
from io import BytesIO
from multiprocessing import get_context
from pathlib import Path
from typing import Any
from uuid import UUID

import authtools
import dbtools
import params_sample
import pytest
import test_audit_commit_once as commit
from filetools import files, outbox, use_service, use_stoplist
from openpyxl import load_workbook
from page_fakes import SITE, install_pages, page
from reference_sample import row
from test_audits_create import execute, next_revision
from test_sets_create import fetch, raw_set

from ai_geo_audit import config
from ai_geo_audit.queue import contract
from ai_geo_audit.worker import service, stages

accounts = commit.accounts
hashes = commit.hashes
signing = commit.signing
site = commit.site

NUMBER = 57
SET_NAME = "Синтетический набор для книги"
HOME = f"{SITE}/"
NEXT = f"{SITE}/a"
CODES = ("13", "18", "20.1", "29", "94.2")
WORDS = {"ok": "ОК", "attention": "Внимание", "error": "Ошибка", "no_data": "Нет данных"}
MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
AUDIT = "SELECT id, status, job_id, stage, reason FROM audits ORDER BY id"
PASSPORT = (
    "SELECT a.id, a.domain, a.mode, a.language, a.country, s.id, s.name, v.number, r.number,"
    " a.started_at, f.version, f.created_at FROM audits a"
    " JOIN check_set_versions v ON v.id = a.check_set_version_id"
    " JOIN check_sets s ON s.id = v.set_id"
    " JOIN reference_revisions r ON r.id = a.reference_revision_id"
    " JOIN report_files f ON f.audit_id = a.id WHERE a.id = $1"
)
RESULTS = (
    "SELECT r.audit_id, r.code, r.status, c.importance FROM check_results r"
    " JOIN audits a ON a.id = r.audit_id"
    " JOIN reference_checks c ON c.revision_id = a.reference_revision_id AND c.code = r.code"
    " ORDER BY c.position"
)


@pytest.fixture
def report_settings(
    monkeypatch: pytest.MonkeyPatch,
    redis_url: str,
    tmp_path: Path,
) -> Iterator[Path]:
    """Временный стоп-лист и отдельная папка сборки с проверкой очистки."""
    params_sample.use(monkeypatch)
    stoplist = use_service(monkeypatch, redis_url, tmp_path)
    try:
        yield stoplist
    finally:
        stoplist.unlink()
        (tmp_path / "tmp").rmdir()


def _pages(patch: pytest.MonkeyPatch) -> None:
    """Две страницы без ссылок. У второй страницы отсутствует alt изображения."""
    transport = install_pages(patch)
    robots = page(b"User-agent: *\nDisallow: /closed\n", ("Content-Type", "text/plain"))
    transport.serve(f"{SITE}/robots.txt", robots)
    home = (
        b'<html><head><title>Home</title><meta name="description" content="About us"></head>'
        b'<body><h1>Overview</h1><img src="/one.png" alt="Cover"></body></html>'
    )
    other = (
        b'<html><head><title>Details</title><meta name="description" content="More"></head>'
        b'<body><h1>Information</h1><img src="/two.png"></body></html>'
    )
    transport.serve(HOME, page(home))
    transport.serve(NEXT, page(other))


def _worker(database: str, redis_url: str, stoplist: Path, identifier: str) -> None:
    """В отдельном процессе RQ сам устанавливает сигналы и запускает процесс задачи."""
    with pytest.MonkeyPatch.context() as patch:
        storage = config.StorageSettings(database_url=database, redis_url=redis_url)
        patch.setattr(config, "storage", storage)
        patch.setattr(tempfile, "tempdir", str(stoplist.parent / "tmp"))
        params_sample.use(patch)
        use_stoplist(patch, stoplist)
        _pages(patch)
        assert [stage.name for stage in stages.STAGES] == ["crawl", "parse", "checks", "file"]
        with service.rq_client(redis_url) as connection:
            assert contract.audit_queue(connection).job_ids == [identifier]
            worker = service.build(connection)
            worked = worker.work(burst=True, max_jobs=1, with_scheduler=False)
            assert worked


def _consume(database: str, redis_url: str, stoplist: Path, identifier: str) -> None:
    """Новый интерпретатор исключает наследование цикла API и его соединений."""
    process = get_context("spawn").Process(
        target=_worker,
        args=(database, redis_url, stoplist, identifier),
    )
    process.start()
    try:
        process.join(60)
        assert process.exitcode == 0
    finally:
        if process.is_alive():
            process.terminate()
            process.join(65)
        if process.is_alive():
            process.terminate()
            process.join(5)
        if process.is_alive():
            process.kill()
            process.join()
        process.close()


async def _create(site: commit.Site) -> tuple[int, int]:
    """Редакция и номер аудита отличаются от начальных значений чистого стенда."""
    rows = [
        row("13", importance="critical"),
        row("18", importance="important"),
        row("20.1", importance="low", scope="priority", share_percent=Decimal("75")),
        row("29", importance="important"),
        row("94.2", coverage="no_data", scope="site", share_percent=None),
    ]
    await next_revision(rows, 2)
    set_id = await raw_set(SET_NAME, (1, "active", 0, list(CODES)))
    await execute("SELECT setval(pg_get_serial_sequence('audits', 'id'), $1, false)", NUMBER)
    body = site.body | {
        "domain": "site.example",
        "mode": "urgent",
        "priority_pages": [HOME, NEXT],
        "language": "uk",
        "country": "UA",
        "set_id": set_id,
    }
    response = await site.http.post("/api/audits", headers=site.headers(), json=body)
    assert response.status_code == 201
    created = response.json()
    number = created["id"]
    assert (number, created["status"]) == (NUMBER, "queued")
    assert "results" not in created
    assert created["finished_at"] is None
    assert await fetch(AUDIT) == [(number, "queued", None, None, None)]
    keys = await fetch("SELECT audit_id, key, user_id, response_code FROM request_keys")
    assert keys == [(number, UUID(commit.KEY), site.users["u"].id, 201)]
    assert await fetch("SELECT audit_id FROM check_results") == []
    assert await files() == []
    return number, set_id


async def _assert_stages(number: int, identifier: str) -> None:
    """По отдельным соединениям видны захват, обход, факты, проверки и выпуск файла."""
    assert await fetch(AUDIT) == [(number, "done", identifier, "file", None)]
    transitions = await fetch(
        "SELECT audit_id, from_status, to_status FROM audit_transitions ORDER BY id"
    )
    assert transitions == [
        (number, None, "queued"),
        (number, "queued", "running"),
        (number, "running", "done"),
    ]
    pages = await fetch(
        "SELECT audit_id, path, outcome, status, copy IS NOT NULL FROM audit_pages ORDER BY path"
    )
    assert pages == [(number, "/", "read", 200, True), (number, "/a", "read", 200, True)]
    facts = await fetch(
        "SELECT audit_id, path, view, facts->'titles'->>0 FROM audit_page_facts ORDER BY path"
    )
    assert facts == [(number, "/", "raw", "Home"), (number, "/a", "raw", "Details")]
    steps = await fetch(
        "SELECT audit_id, kind, target, attempt, status FROM audit_steps ORDER BY id"
    )
    assert steps == [
        (number, "page", "robots.txt", 1, "done"),
        (number, "page", "/", 1, "done"),
        (number, "page", "/a", 1, "done"),
        (number, "page", "crawl_end", 1, "done"),
        *((number, "check", code, 1, "done") for code in CODES),
        (number, "file", "xls:ru", 1, "done"),
    ]
    assert outbox() == []


async def _download(site: commit.Site, number: int) -> bytes:
    """Сравниваем HTTP с уже зафиксированными байтами единственной версии."""
    [saved] = await files()
    assert (saved["audit_id"], saved["kind"], saved["language"]) == (number, "xls", "ru")
    assert (saved["version"], saved["state"], saved["reason"]) == (1, "ready", None)
    body = saved["body"]
    assert isinstance(body, bytes) and body
    assert saved["size"] == len(body)
    assert saved["sha256"] == hashlib.sha256(body).hexdigest()
    headers = authtools.pass_of(site.users["u"])
    response = await site.http.get(f"/api/audits/{number}/xls", headers=headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == MIME
    assert response.headers["content-length"] == str(len(body))
    assert response.headers["cache-control"] == "no-store"
    assert response.content == body
    assert await files() == [saved]
    return body


def _open_book(body: bytes) -> tuple[dict[str, Any], list[tuple[str, str]]]:
    """Берём паспорт и общую сводку до таблицы блоков, все строки проверок без свёртки."""
    with closing(load_workbook(BytesIO(body))) as book:
        assert book.sheetnames == ["Сводка", "Проверки", "Страницы"]
        lines = book["Сводка"].iter_rows(max_col=2, max_row=20, values_only=True)
        values = {label: value for label, value in lines if label is not None}
        header, *checks = book["Проверки"].iter_rows(values_only=True)
        assert (header[0], header[5]) == ("Код", "Статус")
        pairs = [(entry[0], entry[5]) for entry in checks]
    return values, pairs


async def _assert_passport(
    number: int,
    set_id: int,
    card: dict[str, Any],
    sheet: dict[str, Any],
) -> None:
    """Номера версии и редакции берём из тех строк, на которые ссылается аудит."""
    [saved] = await fetch(PASSPORT, number)
    audit_id, domain, mode, language, country, owner, name, version, edition = saved[:9]
    started, file_version, written = saved[9:]
    assert card["id"] == sheet["Номер аудита"] == audit_id == number
    assert card["domain"] == sheet["Сайт"] == domain == "site.example"
    assert card["language"] == sheet["Язык"] == language == "uk"
    assert card["country"] == sheet["Страна"] == country == "UA"
    assert card["mode"] == mode == "urgent"
    assert sheet["Режим"] == "срочный"
    assert (owner, name, version, edition) == (set_id, SET_NAME, 1, 2)
    assert card["set"] == {"id": owner, "name": name, "version": version}
    assert (sheet["Набор проверок"], sheet["Версия набора"]) == (name, version)
    assert card["results"]["edition"] == sheet["Редакция справочника"] == edition
    assert sheet["Версия файла"] == file_version == 1
    assert sheet["Скрыто ячеек"] == 0
    built = datetime.strptime(sheet["Файл собран (UTC)"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
    assert started.replace(microsecond=0) <= built <= written
    assert card["started_at"] == started.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _assert_results(
    number: int,
    results: dict[str, Any],
    sheet: dict[str, Any],
    checks: list[tuple[str, str]],
) -> None:
    """Счёт и оценку вычисляем из строк базы без вызова производственной сводки."""
    rows = await fetch(RESULTS)
    assert rows == [
        (number, "13", "ok", "critical"),
        (number, "18", "ok", "important"),
        (number, "20.1", "attention", "low"),
        (number, "29", "error", "important"),
        (number, "94.2", "no_data", "important"),
    ]
    statuses = {code: status for _, code, status, _ in rows}
    assert results["statuses"] == statuses
    assert checks == [(code, WORDS[status]) for _, code, status, _ in rows]
    tally = Counter(statuses.values())
    counts = {status: tally[status] for status in WORDS}
    assert results["counts"] == counts
    assert {status: sheet[word] for status, word in WORDS.items()} == counts
    weights = params_sample.ONE.score_weights
    middle = Fraction(str(params_sample.ONE.score_middle_share))
    shares = {"ok": Fraction(1), "attention": middle, "error": Fraction(0)}
    judged = [(status, weights[level]) for _, _, status, level in rows if status != "no_data"]
    earned = sum(shares[status] * weight for status, weight in judged)
    possible = sum(weight for _, weight in judged)
    score = int(100 * earned / possible + Fraction(1, 2))
    assert results["score"] == sheet["Оценка сайта"] == score == 67
    assert results["checked"] == sheet["Проверено"] == len(judged) == 4
    assert results["total"] == sheet["Всего проверок"] == len(rows) == 5


async def test_http_audit_to_xls_same_id(
    site: commit.Site,
    redis_url: str,
    report_settings: Path,
) -> None:
    """POST с ключом, RQ, четыре штатных этапа, GET карточки и XLS для одного ID."""
    number, set_id = await _create(site)
    job = commit._job(site, number)
    assert site.queue.job_ids == [job.id]
    await asyncio.to_thread(_consume, dbtools.own_url(), redis_url, report_settings, job.id)
    assert site.queue.job_ids == []
    assert site.queue.failed_job_registry.count == 0
    assert not site.queue.connection.exists(job.key)
    await _assert_stages(number, job.id)
    response = await site.card(number)
    assert response.status_code == 200
    card = response.json()
    assert (card["id"], card["status"], card["progress"]) == (number, "done", 100)
    assert card["finished_at"] is not None
    assert card["reason"] is None
    body = await _download(site, number)
    sheet, checks = _open_book(body)
    await _assert_passport(number, set_id, card, sheet)
    await _assert_results(number, card["results"], sheet, checks)
