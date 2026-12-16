"""Проба: какой код сервиса зовут общие фикстуры. Имя не `test_*`: в обычный прогон не входит, её
запускает подпроцессом `test_hot_fixtures.py`.

Первый тест собирает то, что собирается один раз на процесс, и в конце включает счёт. Дальше тесты
пустые: всё, что посчитано, позвала обвязка — уборка прошлого теста и фикстуры своего."""

from __future__ import annotations

import json
import sys
from types import FrameType

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

CALLED: list[str] = []


def note(frame: FrameType, event: str, _: object) -> None:
    code = frame.f_code
    if event == "call" and "/src/ai_geo_audit/" in code.co_filename:
        module = code.co_filename.rpartition("/src/ai_geo_audit/")[2]
        CALLED.append(f"{module}::{code.co_qualname}")


def test_first(session: AsyncSession, committed: AsyncEngine) -> None:
    sys.setprofile(note)


def test_empty() -> None: ...


def test_with_a_session(session: AsyncSession) -> None: ...


def test_with_real_commits(committed: AsyncEngine) -> None: ...


def test_report() -> None:
    sys.setprofile(None)
    print("HOT-PROBE " + json.dumps(sorted(set(CALLED))))
