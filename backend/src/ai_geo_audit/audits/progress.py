"""Процент готовности аудита (Ч3.9а) — по известным целям: цели — различные пары «вид, цель» шагов
аудита, сделанные — цели с попыткой «сделан». Числа приносит один запрос на страницу
(`audits/listing.py`). Пока обход находит страницы, целей становится больше, и процент может
убывать; поэтому незаконченный аудит не показывает 100, пока не стал «готов».
"""

from __future__ import annotations

from typing import Final

from ai_geo_audit.audits.models import AuditStatus

FULL: Final = 100
#: Потолок незаконченного: «готов» — единственный статус со 100.
UNFINISHED_CAP: Final = 99


def percent(done: int, targets: int, status: AuditStatus) -> int | None:
    """«Готов» — 100; целей нет — `None`; иначе `100 × done / targets` вниз до целого, у
    незаконченного — не больше 99. «Отменён» — законченный: потолка у него нет."""
    if status is AuditStatus.DONE:
        return FULL
    if not targets:
        return None
    value = FULL * done // targets
    return value if status is AuditStatus.CANCELLED else min(value, UNFINISHED_CAP)
