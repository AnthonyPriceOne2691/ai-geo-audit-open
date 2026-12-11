"""Процент готовности аудита (Ч3.9а; A957): чистая функция от числа сделанных целей, числа целей и
статуса. Цели и сделанные считает один запрос на страницу (`audits/listing.py`, его тесты); здесь —
только счёт: «готов» — 100; целей нет — `None`; иначе вниз до целого, у незаконченного — не больше
99. Каждое условие — свой случай (L332)."""

from __future__ import annotations

import pytest
from ai_geo_audit.audits.progress import percent

from ai_geo_audit.audits.models import AuditStatus

UNFINISHED = (
    AuditStatus.QUEUED,
    AuditStatus.RUNNING,
    AuditStatus.PAUSED,
    AuditStatus.REVIEW,
    AuditStatus.FAILED,
)


@pytest.mark.parametrize(
    ("done", "targets", "status", "expected"),
    [
        pytest.param(3, 4, AuditStatus.RUNNING, 75, id="three-of-four"),
        pytest.param(0, 0, AuditStatus.RUNNING, None, id="no-steps"),
        pytest.param(4, 4, AuditStatus.DONE, 100, id="done"),
        pytest.param(4, 4, AuditStatus.RUNNING, 99, id="unfinished-all-done"),
        pytest.param(1, 3, AuditStatus.FAILED, 33, id="failed-one-of-three"),
    ],
)
def test_a957_percent_of_the_example(
    done: int, targets: int, status: AuditStatus, expected: int | None
) -> None:
    """A957: 75; `None`; 100; 99; 33 — числа строки примера."""
    assert percent(done, targets, status) == expected


@pytest.mark.parametrize(("done", "targets"), [(0, 0), (1, 3), (0, 5)])
def test_done_is_a_hundred_whatever_the_targets(done: int, targets: int) -> None:
    """«Готов» — 100 и без целей, и при несделанных: проверка «готов» — до проверки целей."""
    assert percent(done, targets, AuditStatus.DONE) == 100


@pytest.mark.parametrize("status", [*UNFINISHED, AuditStatus.CANCELLED])
def test_no_targets_is_none_for_every_status_but_done(status: AuditStatus) -> None:
    assert percent(0, 0, status) is None


@pytest.mark.parametrize("status", UNFINISHED)
def test_unfinished_with_every_target_done_stays_at_99(status: AuditStatus) -> None:
    """Потолок 99 — у каждого из пяти незаконченных статусов отдельно."""
    assert percent(7, 7, status) == 99


@pytest.mark.parametrize(
    ("done", "targets", "expected"),
    [(2, 3, 66), (0, 3, 0), (1, 100, 1), (99, 100, 99), (199, 200, 99)],
)
def test_percent_rounds_down(done: int, targets: int, expected: int) -> None:
    """Вниз до целого: 2 из 3 — 66, а не 67; 199 из 200 — 99, а не 100."""
    assert percent(done, targets, AuditStatus.RUNNING) == expected


def test_cancelled_is_not_capped() -> None:
    """«Отменён» — законченный: потолка 99 у него нет, процент — по формуле."""
    assert (percent(2, 3, AuditStatus.CANCELLED), percent(3, 3, AuditStatus.CANCELLED)) == (66, 100)
