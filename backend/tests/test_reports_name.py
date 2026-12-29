"""Имя файла отчёта Ч5.6б — домен, день по UTC, номер аудита, версия (A1015).

Домен приходит каноническим, как в аудите: ASCII, кириллица — в виде `xn--`. Длинный домен
обрезается по метке, за ним — `-` и 8 знаков hex его sha256. С базой: день — последнего закрытого
шага проверок по UTC (`file_day`), строка версии с длинным именем база берёт.
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, date, datetime

import pytest
from dbtools import refused_by
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_models import BASE, audit, seed

from ai_geo_audit.reports.name import file_day, file_name

DAY = date(2026, 12, 11)
#: Домен на 253 знака: три метки по 63 и одна на 61.
LONG = ".".join(("a" * 63, "b" * 63, "c" * 63, "d" * 61))
ALLOWED = re.compile(r"[A-Za-z0-9._-]+")


@pytest.mark.parametrize(
    ("domain", "version", "name"),
    [
        ("example.test", 1, "example.test_2026-12-11_a10_v1.xlsx"),
        ("shop.example.test", 12, "shop.example.test_2026-12-11_a10_v12.xlsx"),
        ("xn--80aswg.example", 1, "xn--80aswg.example_2026-12-11_a10_v1.xlsx"),
    ],
)
def test_a1015_name_is_domain_day_audit_version(domain: str, version: int, name: str) -> None:
    assert file_name(domain, DAY, version, audit_id=10) == name


@pytest.mark.parametrize("domain", ["example.test", LONG])
def test_a1015_same_day_distinct_audits(domain: str) -> None:
    first = file_name(domain, DAY, 1, audit_id=10)
    second = file_name(domain, DAY, 1, audit_id=11)
    assert first != second
    assert first.endswith("_2026-12-11_a10_v1.xlsx")
    assert second.endswith("_2026-12-11_a11_v1.xlsx")


@pytest.mark.parametrize("audit_id", [0, -1, True, 2**63])
def test_a1015_invalid_audit_number_refused(audit_id: int) -> None:
    with pytest.raises(ValueError, match="номер аудита"):
        file_name("example.test", DAY, 1, audit_id=audit_id)


def test_a1015_version_too_long_for_name_refused() -> None:
    with pytest.raises(ValueError, match="не помещается"):
        file_name("example.test", DAY, 10**250, audit_id=10)


@pytest.mark.parametrize("version", [1, 12])
def test_a1015_long_domain_cut_by_label_with_sum(version: int) -> None:
    name = file_name(LONG, DAY, version, audit_id=10)
    digest = hashlib.sha256(LONG.encode()).hexdigest()[:8]
    assert len(name.encode()) <= 255
    assert name == f"{'a' * 63}.{'b' * 63}.{'c' * 63}-{digest}_2026-12-11_a10_v{version}.xlsx"
    assert ALLOWED.fullmatch(name)


def test_a1015_domain_that_fits_is_not_cut() -> None:
    fits = ".".join(("a" * 63, "b" * 63, "c" * 63, "d" * 40))
    name = file_name(fits, DAY, 1, audit_id=10)
    assert name == f"{fits}_2026-12-11_a10_v1.xlsx"
    assert len(name.encode()) == 255
    longer = fits + "d"
    digest = hashlib.sha256(longer.encode()).hexdigest()[:8]
    shortened = file_name(longer, DAY, 1, audit_id=10)
    assert shortened == f"{fits.rpartition('.')[0]}-{digest}_2026-12-11_a10_v1.xlsx"
    assert len(shortened.encode()) <= 255


def test_a1015_single_label_longer_than_room_cut_by_chars() -> None:
    domain = "a" * 253
    name = file_name(domain, DAY, 1, audit_id=10)
    digest = hashlib.sha256(domain.encode()).hexdigest()[:8]
    assert len(name.encode()) == 255
    assert name == f"{'a' * 223}-{digest}_2026-12-11_a10_v1.xlsx"
    largest = file_name(domain, DAY, 12, audit_id=2**63 - 1)
    assert len(largest.encode()) == 255
    assert largest.endswith(f"-{digest}_2026-12-11_a9223372036854775807_v12.xlsx")


@pytest.mark.parametrize(
    "domain", ["сайт.example", "Example.test", "ex ample.test", "a/b.test", ""]
)
def test_a1015_not_canonical_domain_refused(domain: str) -> None:
    with pytest.raises(ValueError, match="домен"):
        file_name(domain, DAY, 1, audit_id=10)


@pytest.mark.parametrize("version", [0, -1])
def test_a1015_version_from_one(version: int) -> None:
    with pytest.raises(ValueError, match=f"^версия файла — от 1, дана {version}$"):
        file_name("example.test", DAY, version, audit_id=10)


def step(target: str, kind: str, finished: datetime | None) -> tuple[str, dict[str, object]]:
    """Шаг аудита 10: закрыт в `finished`, иначе идёт."""
    closed = {"status": "done", "result": "{}", "finished_at": finished}
    return (
        "audit_steps",
        {"audit_id": 10, "kind": kind, "target": target} | (closed if finished else {}),
    )


async def test_a1015_the_day_is_the_day_of_the_last_closed_check_step_in_utc(
    committed: AsyncEngine,
) -> None:
    """A1015: последний закрытый шаг проверок — в 23:59:59Z, шаг этапа «файл» — в 00:00:01Z
    следующего дня, шаг проверок, что ещё идёт, — без времени: день имени — день шага проверок
    по UTC, пояс базы его не сдвигает; у аудита без шагов дня нет."""
    last = datetime(2026, 12, 10, 23, 59, 59, tzinfo=UTC)
    await seed(
        *BASE,
        audit(id=10),
        audit(id=11, domain="example.net"),
        step("91", "check", datetime(2026, 12, 10, 8, tzinfo=UTC)),
        step("92", "check", last),
        step("93", "check", None),
        step("xls", "file", datetime(2026, 12, 11, 0, 0, 1, tzinfo=UTC)),
    )
    async with AsyncSession(committed) as session:
        found = (await file_day(session, 10), await file_day(session, 11))
    assert found == (date(2026, 12, 10), None)


@pytest.mark.parametrize("version", [1, 12])
async def test_a1015_a_row_with_the_long_name_is_taken(version: int) -> None:
    """A1015: строка версии с именем длинного домена — запись проходит."""
    row = {
        "audit_id": 10,
        "kind": "xls",
        "language": "ru",
        "version": version,
        "state": "withheld",
        "name": file_name(LONG, DAY, version, audit_id=10),
        "reason": "формула в файле",
    }
    assert await refused_by(*BASE, audit(id=10), ("report_files", row)) is None
