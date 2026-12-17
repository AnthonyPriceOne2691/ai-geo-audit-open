"""Таблицы аудитов (Ч3.1), шагов прогона (Ч3.1в) и замеров скорости (Ч4.8б): параметры аудита,
его редакция справочника и версия набора, статус, «без robots.txt» и отметки специалиста; шаг —
попытка строкой, замер — строка на страницу и стратегию.

Аудит рождается «в очереди»; смена статуса — Ч3.1б. «Такой же» держат незаконченные статусы
`ACTIVE` — кортеж (L251): частичный уникальный индекс `uq_audits_active_target` по домену, языку
и стране строится из него, и его текст не зависит от `PYTHONHASHSEED`. Колонки Ч3.1 — NOT NULL:
CHECK с NULL проходит, а индекс NULL не сравнивает. Отметки специалиста — NULL «не отмечено»,
«без robots.txt» — «нет» по умолчанию. Колонки захвата (Ч3.3а) — с NULL по смыслу: «задачи не
было» (`job_id`), «этапа нет» (`stage`), «не брался» (`started_at`), «причины нет» (`reason`).
Колонки паузы (Ч3.5а) — причина, учётка и её роль в миг паузы; у статуса не «на паузе» их нет,
«на паузе» без них — пауза мимо Ч3.5 (её снимают Руководитель и Админ).
Колонки жизни (Ч3.4): `beat_at` — аудит продвигается, а не «процесс жив»; `returns` и `hung` —
счёт продолжений и пометка «после зависания», их сбрасывает повтор упавшего; `resume_at` — раньше
этого срока захват аудит не берёт.
Выражения проверок записаны так, как их печатает Postgres (A236).

Шаг: ключ — аудит, вид, цель, номер попытки; живая или сделанная попытка у цели — одна, условие
частичного индекса — из кортежа `LIVE`, как у `ACTIVE`. Проверки по статусу — импликациями от
известных значений: неизвестный статус называет своя проверка `ck_audit_steps_status` (L222).
Цель — в байтах: строка индекса B-дерева ограничена по байтам.

Страница: путь у аудита — одна строка, путь — в байтах, как цель шага. Исход — перечисление
запроса страницы; время запроса — интервал: плавающая точка в моделях — только поимённо.

Замер скорости: путь — до 2040 байт, место под приставку стратегии в цели шага. Исход и вид
отказа — перечисления разбора PageSpeed: второго списка нет. «Измерена» — с лабораторией и без
причины, «не измерена» — с видом и причиной и без лаборатории; источник и отпечаток ключа — оба
или ни одного, самого ключа в строке нет.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Interval,
    LargeBinary,
    Numeric,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ai_geo_audit.access.models import User
from ai_geo_audit.access.rights import Role
from ai_geo_audit.crawl.page_fetch import Outcome
from ai_geo_audit.reference.models import ReferenceRevision
from ai_geo_audit.sets.models import CheckSetVersion
from ai_geo_audit.speed.psi_parse import Kind
from ai_geo_audit.speed.psi_parse import Outcome as SpeedOutcome
from ai_geo_audit.storage.models import Base, enum_column


class AuditStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    REVIEW = "review"
    DONE = "done"
    CANCELLED = "cancelled"
    FAILED = "failed"


class AuditMode(StrEnum):
    URGENT = "urgent"
    ECONOMY = "economy"


class LogsAiBots(StrEnum):
    """Отметка «ИИ-боты по логам»: получают страницы или отказ; NULL — не отмечено."""

    SERVED = "served"
    BLOCKED = "blocked"


class PauseReason(StrEnum):
    """Причина паузы: человек (Ч3.5а); пауза по лимиту — Ч3.6."""

    PERSON = "person"


class StepKind(StrEnum):
    """Вид шага: страница обхода, вывод проверки, ответ платформы, файл отчёта, замер скорости."""

    PAGE = "page"
    CHECK = "check"
    ANSWER = "answer"
    FILE = "file"
    SPEED = "speed"


class StepStatus(StrEnum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class StepFailure(StrEnum):
    """Вид сбоя: повтор поможет, не поможет, исход неизвестен."""

    RETRY = "retry"
    FINAL = "final"
    UNKNOWN = "unknown"


class SpeedStrategy(StrEnum):
    """Стратегия замера скорости: страница глазами телефона или компьютера."""

    MOBILE = "mobile"
    DESKTOP = "desktop"


class KeySource(StrEnum):
    """Откуда ключ замера: настройки сервиса или окружение сервера."""

    SETTINGS = "settings"
    ENV = "env"


#: Статусы, что держат «такой же»: незаконченные и обходящие сайт; `review` сайт не обходит.
ACTIVE: Final = (AuditStatus.QUEUED, AuditStatus.RUNNING, AuditStatus.PAUSED)
#: Статусы словами — одно место для исходов, экрана и отчёта.
WORDS: Final = {
    AuditStatus.QUEUED: "в очереди",
    AuditStatus.RUNNING: "в работе",
    AuditStatus.PAUSED: "на паузе",
    AuditStatus.REVIEW: "ждёт подтверждения",
    AuditStatus.DONE: "готов",
    AuditStatus.CANCELLED: "отменён",
    AuditStatus.FAILED: "остановлен сбоем",
}
#: Режимы словами — то же одно место: паспорт файла отчёта (Ч5.6б) и экран.
MODE_WORDS: Final = {AuditMode.URGENT: "срочный", AuditMode.ECONOMY: "экономный"}
#: Условие индекса «такого же» — из `ACTIVE`, по его порядку.
ACTIVE_WHERE: Final = "status IN ({})".format(", ".join(f"'{status}'" for status in ACTIVE))
#: Колонки паузы — только у «на паузе»; пауза человека — с учёткой и ролью (Ч3.5а).
PAUSE_ONLY_PAUSED: Final = (
    "status = 'paused' OR pause_reason IS NULL AND paused_by IS NULL AND paused_role IS NULL"
)
PAUSE_PERSON: Final = (
    "pause_reason IS NULL OR pause_reason <> 'person'"
    " OR paused_by IS NOT NULL AND paused_role IS NOT NULL"
)
#: Попытки, что держат цель: живая и сделанная — вторую такую у цели база не примет.
LIVE: Final = (StepStatus.RUNNING, StepStatus.DONE)
#: Условие индекса живой попытки — из `LIVE`, по его порядку.
LIVE_WHERE: Final = "status IN ({})".format(", ".join(f"'{status}'" for status in LIVE))


class Audit(Base):
    """Аудит: номер — `id`; канон домена и путь страниц — выход Ч3.1а."""

    __tablename__ = "audits"
    __table_args__ = (
        CheckConstraint("domain ~ '^[a-z0-9.-]{3,253}$'", name="domain"),
        CheckConstraint("language ~ '^[a-z]{2}$'", name="language"),
        CheckConstraint("country ~ '^[A-Z]{2}$'", name="country"),
        CheckConstraint("page_limit >= 1", name="page_limit"),
        CheckConstraint("forecast_seconds >= 1", name="forecast_seconds"),
        CheckConstraint("cardinality(priority_pages) >= 1", name="priority_pages"),
        CheckConstraint("cardinality(queries) <= 100", name="queries"),
        CheckConstraint("job_id ~ '^ring-[0-9a-f]{32}$'", name="job_id"),
        CheckConstraint("stage ~ '^[a-z][a-z_]{0,39}$'", name="stage"),
        CheckConstraint("char_length(reason) >= 1 AND char_length(reason) <= 1000", name="reason"),
        CheckConstraint(PAUSE_ONLY_PAUSED, name="pause_only_paused"),
        CheckConstraint(PAUSE_PERSON, name="pause_person"),
        CheckConstraint(
            "cardinality(speed_strategies) >= 1 AND cardinality(speed_strategies) <= 2"
            " AND speed_strategies <@ ARRAY['mobile', 'desktop']",
            name="speed_strategies",
        ),
        CheckConstraint("returns >= 0", name="returns"),
        Index(
            "uq_audits_active_target",
            "domain",
            "language",
            "country",
            unique=True,
            postgresql_where=text(ACTIVE_WHERE),
        ),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    domain: Mapped[str]
    language: Mapped[str]
    country: Mapped[str]
    mode: Mapped[AuditMode] = mapped_column(enum_column(AuditMode, name="mode"))
    page_limit: Mapped[int] = mapped_column()
    priority_pages: Mapped[list[str]] = mapped_column(ARRAY(Text))
    queries: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    competitors: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    check_set_version_id: Mapped[int] = mapped_column(
        ForeignKey(CheckSetVersion.id, ondelete="RESTRICT")
    )
    reference_revision_id: Mapped[int] = mapped_column(
        ForeignKey(ReferenceRevision.id, ondelete="RESTRICT")
    )
    status: Mapped[AuditStatus] = mapped_column(
        enum_column(AuditStatus, name="status"), server_default=AuditStatus.QUEUED
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ignore_robots: Mapped[bool] = mapped_column(server_default=false())
    sc_sitemap_submitted: Mapped[bool | None]
    sc_video_indexed: Mapped[bool | None]
    logs_ai_bots: Mapped[LogsAiBots | None] = mapped_column(
        enum_column(LogsAiBots, name="logs_ai_bots")
    )
    #: Номер задачи последнего захвата (Ч3.3а); аудит за задачей — только пока он «в работе».
    job_id: Mapped[str | None]
    #: Этап: при захвате нового — первый, дальше — граница этапа (Ч3.3б).
    stage: Mapped[str | None]
    #: Время первого захвата; повтор упавшего его сбрасывает.
    started_at: Mapped[datetime | None]
    #: Причина остановки сбоем (Ч3.3б); повтор упавшего её сбрасывает.
    reason: Mapped[str | None]
    #: Прогноз длительности, с, — по ключам в миг создания (Ч3.7, Р4); у строк до ревизии — NULL.
    forecast_seconds: Mapped[int | None]
    #: Пауза (Ч3.5а): причина, учётка и её роль в миг паузы; снятие и отмена их сбрасывают.
    pause_reason: Mapped[PauseReason | None] = mapped_column(
        enum_column(PauseReason, name="pause_reason")
    )
    paused_by: Mapped[int | None] = mapped_column(ForeignKey(User.id, ondelete="RESTRICT"))
    paused_role: Mapped[Role | None] = mapped_column(enum_column(Role, name="paused_role"))
    #: Стратегии замера скорости (Ч4.8б): пишет первый вызов `speed_plan`; NULL — не выбраны.
    speed_strategies: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    #: Отметка жизни (Ч3.4) — часы базы в миг записи: захват и каждая сверка `hold`.
    beat_at: Mapped[datetime | None]
    #: Сколько раз сервис продолжил аудит сам: зависания и сбои этапа вместе.
    returns: Mapped[int] = mapped_column(server_default=text("0"))
    #: Пометка «вернулся после зависания» — до конца аудита.
    hung: Mapped[bool] = mapped_column(server_default=false())
    #: Раньше этого срока захват не берёт: пауза после сбоя этапа.
    resume_at: Mapped[datetime | None]


class AuditStep(Base):
    """Шаг прогона — одна попытка: номер шага — `id`, номер попытки — из базы, переживает
    перезапуск исполнителя; причина и вид сбоя каждой попытки остаются."""

    __tablename__ = "audit_steps"
    __table_args__ = (
        UniqueConstraint("audit_id", "kind", "target", "attempt"),
        CheckConstraint(
            "octet_length(target) >= 1 AND octet_length(target) <= 2048", name="target"
        ),
        CheckConstraint("attempt >= 1", name="attempt"),
        CheckConstraint(
            "(status <> 'done' OR result IS NOT NULL)"
            " AND (status <> 'running' AND status <> 'failed' OR result IS NULL)",
            name="result",
        ),
        CheckConstraint(
            "(status <> 'failed' OR error IS NOT NULL AND failure IS NOT NULL)"
            " AND (status <> 'running' AND status <> 'done' OR error IS NULL AND failure IS NULL)"
            " AND char_length(error) >= 1 AND char_length(error) <= 1000",
            name="error",
        ),
        CheckConstraint(
            "(status <> 'running' OR finished_at IS NULL)"
            " AND (status <> 'done' AND status <> 'failed' OR finished_at IS NOT NULL)",
            name="finished",
        ),
        Index(
            "uq_audit_steps_live",
            "audit_id",
            "kind",
            "target",
            unique=True,
            postgresql_where=text(LIVE_WHERE),
        ),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    audit_id: Mapped[int] = mapped_column(ForeignKey(Audit.id, ondelete="RESTRICT"))
    kind: Mapped[StepKind] = mapped_column(enum_column(StepKind, name="kind"))
    target: Mapped[str]
    attempt: Mapped[int] = mapped_column(server_default=text("1"))
    status: Mapped[StepStatus] = mapped_column(
        enum_column(StepStatus, name="status"), server_default=StepStatus.RUNNING
    )
    result: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    error: Mapped[str | None]
    failure: Mapped[StepFailure | None] = mapped_column(enum_column(StepFailure, name="failure"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]


class PageSource(StrEnum):
    """Источник строки страницы: свой обход или выгрузка внешнего обхода (Ч4.9)."""

    CRAWL = "crawl"
    EXPORT = "export"


class AuditPage(Base):
    """Страница аудита — строка на путь: адреса запроса и последнего запроса, код, исход и
    причина, цепочка ответов и заголовки, время, байт тела, «обрезана» и копия gzip."""

    __tablename__ = "audit_pages"
    __table_args__ = (
        UniqueConstraint("audit_id", "path"),
        CheckConstraint("octet_length(path) >= 1 AND octet_length(path) <= 2048", name="path"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    audit_id: Mapped[int] = mapped_column(ForeignKey(Audit.id, ondelete="RESTRICT"))
    path: Mapped[str]
    source: Mapped[PageSource] = mapped_column(enum_column(PageSource, name="source"))
    url: Mapped[str]
    final_url: Mapped[str]
    status: Mapped[int | None]
    outcome: Mapped[Outcome] = mapped_column(enum_column(Outcome, name="outcome"))
    reason: Mapped[str | None]
    cause: Mapped[str | None]
    chain: Mapped[list[dict[str, object]]] = mapped_column(JSONB)
    headers: Mapped[list[list[str]]] = mapped_column(JSONB)
    elapsed: Mapped[timedelta] = mapped_column(Interval)
    body_bytes: Mapped[int]
    truncated: Mapped[bool]
    copy: Mapped[bytes | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AuditSpeed(Base):
    """Замер скорости страницы одной стратегией: значения Lighthouse и CrUX или причина, почему их
    нет. Повтор вторую строку не даёт; копия ответа Google — сжатый JSON без снимков и ключа."""

    __tablename__ = "audit_speed"
    __table_args__ = (
        UniqueConstraint("audit_id", "path", "strategy"),
        CheckConstraint("octet_length(path) >= 1 AND octet_length(path) <= 2040", name="path"),
        CheckConstraint("char_length(reason) >= 1 AND char_length(reason) <= 1000", name="reason"),
        CheckConstraint(
            "outcome <> 'measured' OR lab IS NOT NULL AND reason IS NULL AND kind IS NULL",
            name="measured",
        ),
        CheckConstraint(
            "outcome <> 'failed' OR lab IS NULL AND reason IS NOT NULL AND kind IS NOT NULL",
            name="failed",
        ),
        CheckConstraint("(key_source IS NULL) = (key_fingerprint IS NULL)", name="key"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    audit_id: Mapped[int] = mapped_column(ForeignKey(Audit.id, ondelete="RESTRICT"))
    path: Mapped[str]
    strategy: Mapped[SpeedStrategy] = mapped_column(enum_column(SpeedStrategy, name="strategy"))
    outcome: Mapped[SpeedOutcome] = mapped_column(enum_column(SpeedOutcome, name="outcome"))
    reason: Mapped[str | None]
    kind: Mapped[Kind | None] = mapped_column(enum_column(Kind, name="kind"))
    #: Адрес, который открыл Lighthouse: после перенаправления он другой.
    final_url: Mapped[str | None]
    lab: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    page: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    origin: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    origin_fallback: Mapped[bool]
    version: Mapped[str | None]
    #: Время анализа — строкой, как его дал Google.
    analyzed_at: Mapped[str | None]
    seconds: Mapped[float] = mapped_column(Numeric(asdecimal=False))
    key_source: Mapped[KeySource | None] = mapped_column(enum_column(KeySource, name="key_source"))
    key_fingerprint: Mapped[str | None]
    copy: Mapped[bytes | None] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
