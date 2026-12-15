"""Таблицы итогов проверок (Ч5.1б): итог проверки аудита и вывод каждой его страницы.

Итог — строка на пару «аудит — код»; вывод страницы — пара «итог — страница». Статус, вид
основания и единица — колонки-перечисления: строка с проверкой значений, типов в базе нет. Статус
и основание — у каждой пары; основание, значение, порог и деталь — только у не «ОК». Рекомендация
— текст строки редакции аудита на момент записи: выборка результатов берёт итог без справочника.
Проверки по статусу — импликациями от известных значений (L222), вид основания — запретом чужого
рода: неизвестные статус и вид проходят их и называют только свою проверку перечисления. Списки
видов — цепочкой `<>` в порядке перечисления: `NOT IN` Postgres печатает через `ALL`, а порядок
множества зависит от `PYTHONHASHSEED` — сверка проверок модели и базы (A236) разошлась бы.
Удаления нет: срок хранения — как у аудита.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from typing import Final

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Numeric, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from ai_geo_audit.audits.models import Audit
from ai_geo_audit.checks.verdict import DECISIVE, Basis, Status
from ai_geo_audit.reference.file import TEXT_MAX
from ai_geo_audit.reference.models import Unit
from ai_geo_audit.storage.models import Base, enum_column

#: Решающие виды основания и причины «Нет данных» — в порядке перечисления `Basis`.
DECISIVE_ORDER: Final = tuple(basis for basis in Basis if basis in DECISIVE)
REASONS: Final = tuple(basis for basis in Basis if basis not in DECISIVE)
#: Деталь и рекомендация — пределы в знаках; страница — в байтах UTF-8, как цель шага (Ч3.1в).
#: Рекомендация — копия текста строки справочника, поэтому её предел — предел текста справочника.
DETAIL_MAX: Final = 1000
RECOMMENDATION_MAX: Final = TEXT_MAX
PAGE_MAX_BYTES: Final = 2048


def none_of(column: str, values: Iterable[Basis]) -> str:
    """«Колонка — ни одно из значений» цепочкой `<>`, как её печатает Postgres."""
    return " AND ".join(f"{column} <> '{value}'" for value in values)


_UNDECIDED = "status <> 'ok' AND status <> 'attention' AND status <> 'error'"
_COUNTS = "pages_ok, pages_attention, pages_error, pages_no_data"


class _Numbers:
    """Колонки за основанием у итога и у вывода страницы: значение, порог, единица и деталь."""

    value: Mapped[Decimal | None] = mapped_column(Numeric)
    threshold: Mapped[Decimal | None] = mapped_column(Numeric)
    unit: Mapped[Unit | None] = mapped_column(enum_column(Unit, name="unit"))
    detail: Mapped[str | None]


class CheckResult(_Numbers, Base):
    """Итог проверки аудита: код, статус, основание, значение и порог с единицей, деталь, счёт
    страниц по статусам (NULL у проверок «сайта»), рекомендация у «Ошибки» и «Внимания»."""

    __tablename__ = "check_results"
    __table_args__ = (
        UniqueConstraint("audit_id", "code"),
        CheckConstraint(r"code ~ '^[0-9]{1,2}(\.[0-9]{1,2})?$'", name="code"),
        CheckConstraint(
            f"(status <> 'no_data' OR {none_of('basis', DECISIVE_ORDER)})"
            f" AND ({_UNDECIDED} OR {none_of('basis', REASONS)})",
            name="basis_kind",
        ),
        CheckConstraint(
            f"char_length(detail) >= 1 AND char_length(detail) <= {DETAIL_MAX}", name="detail"
        ),
        CheckConstraint(
            f"num_nulls({_COUNTS}) = 4 OR num_nulls({_COUNTS}) = 0 AND pages_ok >= 0"
            " AND pages_attention >= 0 AND pages_error >= 0 AND pages_no_data >= 0",
            name="pages",
        ),
        CheckConstraint(
            "(status <> 'attention' AND status <> 'error' OR recommendation IS NOT NULL)"
            " AND (status <> 'ok' AND status <> 'no_data' OR recommendation IS NULL)"
            " AND char_length(recommendation) >= 1"
            f" AND char_length(recommendation) <= {RECOMMENDATION_MAX}",
            name="recommendation",
        ),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    audit_id: Mapped[int] = mapped_column(ForeignKey(Audit.id, ondelete="RESTRICT"))
    code: Mapped[str]
    status: Mapped[Status] = mapped_column(enum_column(Status, name="status"))
    basis: Mapped[Basis] = mapped_column(enum_column(Basis, name="basis"))
    pages_ok: Mapped[int | None]
    pages_attention: Mapped[int | None]
    pages_error: Mapped[int | None]
    pages_no_data: Mapped[int | None]
    recommendation: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CheckResultPage(_Numbers, Base):
    """Вывод страницы итога: страница и статус — всегда; основание, значение, порог, единица
    вывода правила и деталь — только у не «ОК» (A764: единицы у вывода может и не быть)."""

    __tablename__ = "check_result_pages"
    __table_args__ = (
        CheckConstraint(
            f"octet_length(page) >= 1 AND octet_length(page) <= {PAGE_MAX_BYTES}", name="page"
        ),
        CheckConstraint(
            "(status <> 'ok' OR basis IS NULL)"
            " AND (status <> 'attention' AND status <> 'error'"
            f" OR basis IS NOT NULL AND {none_of('basis', REASONS)})"
            " AND (status <> 'no_data'"
            f" OR basis IS NOT NULL AND {none_of('basis', DECISIVE_ORDER)})",
            name="basis_kind",
        ),
        CheckConstraint(
            "status <> 'ok' OR value IS NULL AND threshold IS NULL AND unit IS NULL", name="numbers"
        ),
        CheckConstraint(
            "(status <> 'ok' OR detail IS NULL) AND char_length(detail) >= 1"
            f" AND char_length(detail) <= {DETAIL_MAX}",
            name="detail",
        ),
    )

    result_id: Mapped[int] = mapped_column(
        ForeignKey(CheckResult.id, ondelete="RESTRICT"), primary_key=True
    )
    page: Mapped[str] = mapped_column(primary_key=True)
    status: Mapped[Status] = mapped_column(enum_column(Status, name="status"))
    basis: Mapped[Basis | None] = mapped_column(enum_column(Basis, name="basis"))


# проба: файл в диффе, не сливать
