"""Причина остановки словами (Ч3.9б; A969, A970): `reasons.in_words` переводит текст задачи
Ч3.3б по шаблонам — копиям констант воркера; имя этапа — в название из `TITLES`, незнакомое —
«Этап сервиса», класс исключения не показывается никогда. Страж A970 сверяет копии с константами
воркера; модули воркера берёт сам тест: до переноса Ч3.3б краснеет импортом только он, как A960."""

from __future__ import annotations

import importlib
from collections.abc import Mapping

import pytest

from ai_geo_audit.audits import reasons, stage_names
from ai_geo_audit.audits.models import AuditStatus

#: Шаблоны воркера: `CEILING` — в `worker/jobs.py`, прочие — в `worker/stages.py`.
TEMPLATES = ("NO_STAGES", "NOT_LISTED", "SOFT_LATE", "CEILING", "STAGE_FAILED")
GENERAL = "Сбой — подробности в журнале сервиса"
DETAILS = ": сбой — подробности в журнале сервиса"


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("этапов аудита ещё нет", "Этапов аудита ещё нет — сбор данных не подключён"),
        ("этап crawl: нет в списке этапов", "Этап «Обход сайта» больше не выполняется сервисом"),
        ("этап crawl: мягкий срок вышел", "Этап «Обход сайта»: вышел срок этапа"),
        ("этап crawl: срок задачи вышел", "Этап «Обход сайта»: вышел срок аудита"),
        ("этап crawl: сбой TimeoutError", "Этап «Обход сайта»" + DETAILS),
        ("этап lost: сбой KeyError", "Этап сервиса" + DETAILS),
        ("этап lost: нет в списке этапов", "Этап сервиса больше не выполняется сервисом"),
        ("этап crawl: что-то иное", GENERAL),
        ("ValueError: boom", GENERAL),
        (None, GENERAL),
    ],
)
def test_a969_each_template_in_words(
    monkeypatch: pytest.MonkeyPatch, reason: str | None, expected: str
) -> None:
    """A969: каждый шаблон таблицы при `TITLES={"crawl": "Обход сайта"}` — слова таблицы, имени
    класса в них нет; имя этапа не из `TITLES` — «Этап сервиса…»; незнакомый текст и пустая
    причина — общие слова."""
    monkeypatch.setitem(stage_names.TITLES, "crawl", "Обход сайта")
    assert reasons.in_words(AuditStatus.FAILED, reason) == expected


def test_a969_only_a_failed_audit_has_words() -> None:
    """A969: «в очереди» с прежней причиной в колонке — `None`, как у каждого статуса, кроме
    «остановлен сбоем»."""
    others = [status for status in AuditStatus if status is not AuditStatus.FAILED]
    said = [reasons.in_words(status, "этапов аудита ещё нет") for status in others]
    assert said == [None] * 6


def drift(worker: Mapping[str, object]) -> list[str]:
    """Имена шаблонов, чья копия в `reasons` не равна тексту воркера."""
    return [name for name in TEMPLATES if getattr(reasons, name) != worker.get(name)]


def test_a970_the_copies_agree_with_the_worker() -> None:
    """A970: копии шаблонов — те же тексты, что константы воркера."""
    stages = importlib.import_module("ai_geo_audit.worker.stages")
    jobs = importlib.import_module("ai_geo_audit.worker.jobs")
    home = {name: jobs if name == "CEILING" else stages for name in TEMPLATES}
    assert drift({name: getattr(home[name], name, None) for name in TEMPLATES}) == []


def test_a970_a_changed_worker_text_is_named() -> None:
    """A970: текст воркера подменён — красный с именем шаблона."""
    worker = {name: getattr(reasons, name) for name in TEMPLATES}
    assert drift(worker | {"SOFT_LATE": "этап {}: мягкий срок истёк"}) == ["SOFT_LATE"]
