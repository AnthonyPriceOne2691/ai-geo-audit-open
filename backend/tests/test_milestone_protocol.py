"""Веха 1.1. Один синтетический аудит от повторного POST до сверки книги, карточки и БД.

Используются временная база, очередь, учётки и ответы сайта из HTTP-сценария.
Оценка вычисляется по сохранённым итогам и весам синтетической оснастки.
В протокол попадают только названия десяти показателей и их числовые значения.
"""

from __future__ import annotations

import asyncio
import sys
from collections import Counter
from contextlib import closing
from fractions import Fraction
from io import BytesIO
from pathlib import Path
from typing import Any

import authtools
import dbtools
import params_sample
import pytest
import test_audit_commit_once as commit
import test_http_audit_to_xls as sample
from filetools import files
from openpyxl import load_workbook
from test_sets_create import fetch

accounts = sample.accounts
hashes = sample.hashes
signing = sample.signing
site = sample.site
report_settings = sample.report_settings

WORDS = {"ok": "ОК", "attention": "Внимание", "error": "Ошибка", "no_data": "Нет данных"}
LABELS = (
    "Номер аудита",
    "Оценка сайта",
    "Проверено",
    "Всего проверок",
    *WORDS.values(),
    "Строк листа Проверки",
    "Строк листа Страницы",
)
Numbers = dict[str, int]


async def _replay(site: commit.Site, number: int, set_id: int) -> str:
    """Второй запрос с исходным телом и ключом сохраняет единственную задачу RQ."""
    job = commit._job(site, number)
    assert site.queue.job_ids == [job.id]
    assert await fetch(commit.COUNTS) == [(1, 1, 1)]
    before = await fetch(commit.RECORD)
    assert len(before) == 1
    repeated = await site.post(
        key=commit.KEY,
        domain="site.example",
        mode="urgent",
        priority_pages=[sample.HOME, sample.NEXT],
        language="uk",
        country="UA",
        set_id=set_id,
    )
    assert repeated.status_code == 201
    pending = repeated.json()
    assert (pending["id"], pending["status"]) == (number, "queued")
    assert "results" not in pending
    assert await fetch(commit.COUNTS) == [(1, 1, 1)]
    assert await fetch(commit.RECORD) == before
    assert await fetch(sample.AUDIT) == [(number, "queued", None, None, None)]
    assert site.queue.job_ids == [job.id]
    assert commit._job(site, number).id == job.id
    return job.id


async def _download(site: commit.Site, number: int, who: str) -> bytes:
    """Возвращаем именно тело HTTP-ответа для выбранной роли."""
    response = await site.http.get(
        f"/api/audits/{number}/xls", headers=authtools.pass_of(site.users[who])
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == sample.MIME
    assert response.headers["cache-control"] == "no-store"
    assert response.content
    assert int(response.headers["content-length"]) == len(response.content)
    return response.content


async def _database(number: int) -> tuple[Numbers, dict[str, str], list[tuple[str, str, str]]]:
    """Отдельные запросы читают итоги, важность и выводы страниц этого аудита."""
    [(audit_id,)] = await fetch("SELECT id FROM audits WHERE status = 'done'")
    assert audit_id == number
    rows = await fetch(sample.RESULTS)
    assert tuple(row[1] for row in rows) == sample.CODES
    assert all(row[0] == audit_id for row in rows)
    statuses = {code: status for _, code, status, _ in rows}
    assert len(statuses) == len(rows)
    tally = Counter(statuses.values())
    assert set(tally) == set(WORDS)
    weights = params_sample.ONE.score_weights
    middle = Fraction(str(params_sample.ONE.score_middle_share))
    shares = {"ok": Fraction(1), "attention": middle, "error": Fraction(0)}
    judged = [(status, weights[level]) for _, _, status, level in rows if status != "no_data"]
    possible = sum(weight for _, weight in judged)
    earned = sum(shares[status] * weight for status, weight in judged)
    assert possible > 0
    score = int(100 * earned / possible + Fraction(1, 2))
    pages = await fetch(
        "SELECT r.code, p.page, p.status FROM check_result_pages p"
        " JOIN check_results r ON r.id = p.result_id"
        " WHERE r.audit_id = $1 AND r.pages_ok IS NOT NULL"
        " AND p.status IN ('error', 'attention', 'no_data')",
        number,
    )
    assert pages
    numbers = {
        "Номер аудита": audit_id,
        "Оценка сайта": score,
        "Проверено": len(judged),
        "Всего проверок": len(rows),
        **{word: tally[status] for status, word in WORDS.items()},
        "Строк листа Проверки": len(rows),
        "Строк листа Страницы": len(pages),
    }
    return numbers, statuses, [(code, path, status) for code, path, status in pages]


def _card(card: dict[str, Any], statuses: dict[str, str]) -> Numbers:
    """Счёт проверок определяется количеством кодов карточки."""
    results = card["results"]
    assert results["statuses"] == statuses
    assert set(results["counts"]) == set(WORDS)
    return {
        "Номер аудита": card["id"],
        "Оценка сайта": results["score"],
        "Проверено": results["checked"],
        "Всего проверок": results["total"],
        **{word: results["counts"][status] for status, word in WORDS.items()},
        "Строк листа Проверки": len(results["statuses"]),
        "Строк листа Страницы": results["page_rows"],
    }


def _book(body: bytes, statuses: dict[str, str], pages: list[tuple[str, str, str]]) -> Numbers:
    """Открываем скачанную книгу и отделяем обе шапки от фактических строк."""
    with closing(load_workbook(BytesIO(body))) as book:
        assert book.sheetnames == ["Сводка", "Проверки", "Страницы"]
        summary = book["Сводка"].iter_rows(max_row=20, max_col=2, values_only=True)
        values = {label: value for label, value in summary if label is not None}
        check_head, *checks = book["Проверки"].iter_rows(values_only=True)
        page_head, *findings = book["Страницы"].iter_rows(values_only=True)
        assert len(findings) == 2
        assert (check_head[0], check_head[5]) == ("Код", "Статус")
        assert page_head[:4] == ("Код", "Проверка", "Страница", "Статус")
        assert [(row[0], row[5]) for row in checks] == [
            (code, WORDS[status]) for code, status in statuses.items()
        ]
        actual = Counter((row[0], row[2], row[3]) for row in findings)
        expected = Counter((code, path, WORDS[status]) for code, path, status in pages)
        assert actual == expected
        return {
            **{label: values[label] for label in LABELS[:8]},
            "Строк листа Проверки": len(checks),
            "Строк листа Страницы": len(findings),
        }


def _protocol(book: Numbers, card: Numbers, database: Numbers) -> str:
    """Вывод ограничен заранее заданными подписями и целыми числами."""
    assert len(LABELS) == len(set(LABELS)) == 10
    for source in (book, card, database):
        assert set(source) == set(LABELS)
        assert all(type(value) is int for value in source.values())
    lines = ["Показатель | Книга | Карточка | БД"]
    for label in LABELS:
        lines.append(f"{label} | {book[label]} | {card[label]} | {database[label]}")
    return "\n".join(lines) + "\n"


async def test_milestone_protocol(
    site: commit.Site,
    redis_url: str,
    report_settings: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Один запуск вехи 1.1 с повтором ключа, двумя ролями и десятью сверками."""
    number, set_id = await sample._create(site)
    identifier = await _replay(site, number, set_id)
    await asyncio.to_thread(
        sample._consume, dbtools.own_url(), redis_url, report_settings, identifier
    )
    assert site.queue.job_ids == []
    assert site.queue.failed_job_registry.count == 0
    assert not site.queue.connection.exists(f"rq:job:{identifier}")
    await sample._assert_stages(number, identifier)
    response = await site.card(number)
    assert response.status_code == 200
    card = response.json()
    assert (card["id"], card["status"], card["progress"]) == (number, "done", 100)
    assert card["finished_at"] is not None
    assert card["reason"] is None
    assert (site.users["u"].role, site.users["m"].role) == ("user", "manager")
    user_book = await _download(site, number, "u")
    manager_book = await _download(site, number, "m")
    [saved] = await files()
    assert saved["audit_id"] == number
    assert saved["state"] == "ready"
    assert user_book == manager_book == saved["body"]
    database, statuses, pages = await _database(number)
    assert database["Номер аудита"] == sample.NUMBER
    assert database["Оценка сайта"] == 67
    assert database["Проверено"] == 4
    assert database["Всего проверок"] == 5
    assert [database[word] for word in WORDS.values()] == [2, 1, 1, 1]
    book_numbers = _book(user_book, statuses, pages)
    card_numbers = _card(card, statuses)
    table = _protocol(book_numbers, card_numbers, database)
    with capsys.disabled():
        sys.stdout.write(table)
    assert book_numbers == card_numbers == database
