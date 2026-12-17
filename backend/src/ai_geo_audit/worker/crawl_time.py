"""Время обхода (Ч4.5): часы, пауза между страницами и ожидание предела чужой попытки — одним
местом. Тесты подменяют его, и обход идёт без сна."""

from __future__ import annotations

import asyncio
import time


def now() -> float:
    """Монотонные часы, с."""
    return time.monotonic()


async def pause(seconds: float) -> None:
    """Пауза перед запросом страницы."""
    await asyncio.sleep(seconds)


async def wait(seconds: float) -> None:
    """Часть ожидания, пока выйдет предел открытой попытки прежней задачи."""
    await asyncio.sleep(seconds)
