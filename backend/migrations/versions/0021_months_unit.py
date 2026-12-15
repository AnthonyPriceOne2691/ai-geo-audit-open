"""Единица «месяцы» в трёх проверках единиц: порог справочника, итог, вывод страницы (Ч5.5б).

Ревизия 0021, после 0020. Создана руками: alembic проверки CHECK не сравнивает, и
`--autogenerate` её не видит — расхождение ловит сверка перечислений (A16). Проверка единицы —
девять значений в порядке перечня `reference.models.Unit`, одна и та же у трёх таблиц. Строки не
трогаются: `ALTER TABLE` — не `UPDATE`, триггер неизменности `0003` не срабатывает. Откат — снова
восемь значений: есть строка в месяцах — отказ базы на проверке, прогон — одна транзакция, строки
целы (A1493).

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | None = None
depends_on: str | None = None

#: Таблицы с единицей: колонка везде `unit`, проверка — `ck_<таблица>_unit`.
TABLES = ("reference_params", "check_results", "check_result_pages")
#: Единицы — `reference.models.Unit` на день ревизии: ревизия код сервиса не импортирует.
BEFORE = ("s", "ms", "mb", "percent", "chars", "clicks", "count", "number")
AFTER = (*BEFORE, "months")


def _unit(values: tuple[str, ...]) -> None:
    """Проверка единицы у каждой таблицы — заново одним `ALTER TABLE`: снять и поставить с теми же
    именем и видом, что даёт `enum_column`."""
    allowed = ", ".join(f"'{value}'" for value in values)
    for table in TABLES:
        op.execute(
            f"ALTER TABLE {table} DROP CONSTRAINT ck_{table}_unit,"
            f" ADD CONSTRAINT ck_{table}_unit CHECK (unit IN ({allowed}))"
        )


def upgrade() -> None:
    """Девять единиц."""
    _unit(AFTER)


def downgrade() -> None:
    """Восемь единиц; строка в месяцах в базе — отказ проверки, откат не идёт."""
    _unit(BEFORE)
