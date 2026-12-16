"""Поставщик фактов аудита (Ч5.2б): договор `Supplier` Ч5.1 над записью страниц Ч4.4 и фактами
Ч5.2а2.

`audit_facts` строит его на этап проверок одним проходом по записи страниц и фактам `raw` нынешней
версии; из фактов берутся только ссылки, меню, директивы, canonical и значения для повторов. В
памяти — граф (массивы целых), запись без тел и копий, причины неиндексируемой и дайджесты; сами
факты не держатся: `pages()` читает их вторым проходом, через `read_facts`, своим соединением и
короткой транзакцией на пачку — отдельно от записи этапа. Оба прохода идут пачками путей: до `BATCH`
путей и до `BATCH_BYTES` фактов в JSON, отданная отпущена до чтения следующей, — вес пачки держит
память копии воркера.

Причину конца обхода даёт вызывающий — `Frontier.end` Ч4.3в; `None` — неизвестна. Всё, кроме
«пусто», делает граф неполным (`facts.graph`): тогда у страницы без найденных входящих нет ключей
`inbound` и `orphan`, а у сайта — `orphans`.

`pages()` синхронный, как `evaluate`: этап зовёт `evaluate` через `greenlet_spawn` SQLAlchemy, и
поставщик берёт пачку `await_only` — без потоков; вызов вне моста — отказ словами. Это внутренний
API SQLAlchemy: его держат замок версии и тест; запасной ход — `AsyncConnection.run_sync`.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, NamedTuple

from sqlalchemy import Row, Select, Text, and_, cast, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.util import await_only
from sqlalchemy.util.concurrency import in_greenlet

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit, AuditPage
from ai_geo_audit.audits.steps import AUDIT_NUMBER, NO_AUDIT, checked_number
from ai_geo_audit.checks.rows import CheckRow
from ai_geo_audit.checks.rules import PageSet
from ai_geo_audit.crawl.frontier import EMPTY
from ai_geo_audit.crawl.page_fetch import Outcome
from ai_geo_audit.facts.graph import GraphBuild, GraphPage, LinkGraph, links_whole
from ai_geo_audit.facts.indexable import reasons
from ai_geo_audit.facts.models import FactsView, PageFacts
from ai_geo_audit.facts.page import FACTS_VERSION
from ai_geo_audit.facts.parse_pass import own_paths
from ai_geo_audit.facts.store import read_facts
from ai_geo_audit.reference.models import Scope

OUTSIDE: Final = "поставщик читает только внутри этапа проверок"
#: Путей в пачке и байт их фактов в JSON, обоих видов; путь тяжелее предела идёт один. В памяти
#: враждебные факты бывают в 30 раз тяжелее своего JSON.
BATCH: Final = 100
BATCH_BYTES: Final = 1024 * 1024
#: Повторы среди индексируемых: title, description, первый h1, текст.
SAME: Final = ("same_title", "same_description", "same_h1", "same_text")
_MAIN: Final = "/"

Facts = dict[str, Any]


class _Record(NamedTuple):
    """Запись страницы Ч4.4 без тел и копий, причины неиндексируемой и дайджесты повторов."""

    outcome: Outcome
    status: int | None
    source: str
    redirects: int
    final_path: str | None
    bytes: int
    truncated: bool
    seconds: float
    reasons: tuple[str, ...]
    digests: tuple[int | None, ...]


@dataclass(frozen=True, slots=True)
class AuditFacts:
    """Поставщик аудита: записанные пути по порядку байт с весом фактов, их запись, граф, меню
    главной, узлы его ссылок и целей их перенаправлений, приоритетные пути и счёт значений повторов
    среди индексируемых."""

    engine: AsyncEngine
    audit: int
    paths: Mapping[str, int]
    records: Sequence[_Record]
    graph: LinkGraph
    menu: tuple[str, ...]
    in_menu: frozenset[int]
    priority_pages: tuple[str, ...]
    same: tuple[Counter[int], ...]

    def pages(self, row: CheckRow, pages: PageSet) -> Iterator[tuple[str, Facts | None]]:
        """Страницы области строки из набора правила с фактами, по порядку области; вне
        `greenlet_spawn` — отказ."""
        if not in_greenlet():
            raise AuditRefusedError(OUTSIDE)
        return self._stream(self._area(row, pages))

    def site(self) -> Facts | None:
        """Числа записи аудита; записанных страниц нет — «ничего»."""
        if not self.paths:
            return None
        outcomes = Counter(record.outcome for record in self.records)
        depths = Counter(self.graph.depth)
        unreachable = depths.pop(-1, 0)
        orphans = self.graph.orphans
        return {
            "pages": len(self.paths),
            "outcomes": {kind.value: outcomes[kind] for kind in Outcome if outcomes[kind]},
            "indexable": sum(1 for record in self.records if not record.reasons),
            "depth": dict(sorted(depths.items())),
            "no_depth": unreachable,
            **({} if orphans is None else {"orphans": orphans}),
            "uncrawled": self.graph.uncrawled,
            "menu": list(self.menu),
        }

    def priority(self) -> tuple[str, ...]:
        """Приоритетные пути аудита в его порядке."""
        return self.priority_pages

    def _area(self, row: CheckRow, pages: PageSet) -> list[str]:
        """«Приоритетные» — пути аудита, набор не сужает; «выборка» — до Ч4.7 пусто; иначе —
        индексируемые или все записанные по порядку путей."""
        if row.scope is Scope.PRIORITY:
            return list(self.priority_pages)
        if row.scope is Scope.SAMPLE:
            return []
        if pages is PageSet.RECORDED:
            return list(self.paths)
        return [
            path
            for path, record in zip(self.paths, self.records, strict=True)
            if not record.reasons
        ]

    def _stream(self, paths: list[str]) -> Iterator[tuple[str, Facts | None]]:
        for batch in _batches(paths, self.paths):
            raw: Facts = {}
            rendered: Facts = {}
            await_only(self._read(batch, raw, rendered))
            for path in batch:
                yield path, self._facts(path, raw.get(path), rendered.get(path))
            del raw, rendered

    async def _read(self, batch: list[str], raw: Facts, rendered: Facts) -> None:
        """Факты `raw` и `rendered` пачки путей — в словари вызывающего, своей сессией, одной
        короткой транзакцией. Не ответом: `greenlet_spawn` держит прошлый ответ до следующего, и в
        памяти было бы две пачки."""
        async with AsyncSession(self.engine) as session:
            for view, found in ((FactsView.RAW, raw), (FactsView.RENDERED, rendered)):
                async for path, facts in read_facts(session, self.audit, view=view, paths=batch):
                    found[path] = facts

    def _facts(self, path: str, raw: Facts | None, rendered: Facts | None) -> Facts | None:
        """Запись, разбор и граф страницы; без записи или прочитанная без фактов — «ничего»."""
        at = self.graph.index.get(path)
        if at is None:
            return None
        record = self.records[at]
        if record.outcome is Outcome.READ and raw is None:
            return None
        node = self.graph.node(path)
        assert node is not None
        facts: Facts = {
            **(raw or {}),
            "rendered": rendered,
            "outcome": record.outcome.value,
            "status": record.status,
            "source": record.source,
            "redirects": record.redirects,
            "final_path": record.final_path,
            "bytes": record.bytes,
            "truncated": record.truncated,
            "seconds": record.seconds,
            "depth": node.depth,
            "inbound": node.inbound,
            "orphan": node.orphan,
            "in_menu": at in self.in_menu,
            "indexable": not record.reasons,
            "not_indexable": list(record.reasons) or None,
        }
        if not record.reasons:
            for name, counts, digest in zip(SAME, self.same, record.digests, strict=True):
                if digest is not None:
                    facts[name] = counts[digest] - 1
        return {key: value for key, value in facts.items() if value is not None}


async def audit_facts(
    engine: AsyncEngine, audit_id: object, *, crawl_end: str | None
) -> AuditFacts:
    """Поставщик аудита: пути с весом фактов, один проход пачками по записи страниц и фактам `raw`
    нынешней версии, затем меню главной; `crawl_end` — причина конца обхода, `None` — неизвестна;
    аудита нет — отказ словами."""
    audit = checked_number(audit_id, AUDIT_NUMBER)
    async with AsyncSession(engine) as session:
        query = select(Audit.domain, Audit.priority_pages).where(Audit.id == audit)
        found = (await session.execute(query)).one_or_none()
        if found is None:
            raise AuditRefusedError(NO_AUDIT.format(audit))
        paths = {path: int(weight) for path, weight in await session.execute(_weighed(audit))}
        build = _Build(own_paths(found.domain), crawl_end == EMPTY, paths, GraphBuild(paths))
        for batch in _batches(paths, paths):
            for row in await session.execute(_first_pass(audit, batch)):
                build.add(row)
        main = build.main()
        menu = None if main is None else await session.scalar(_menu(audit, main))
    return build.done(engine, audit, tuple(found.priority_pages), tuple(menu or ()))


def _batches(paths: Iterable[str], weights: Mapping[str, int]) -> Iterator[list[str]]:
    """Пачки путей по порядку: до `BATCH` путей и до `BATCH_BYTES` веса, не меньше одного пути;
    путь без записи веса не имеет."""
    batch: list[str] = []
    total = 0
    for path in paths:
        weight = weights.get(path, 0)
        if batch and (len(batch) >= BATCH or total + weight > BATCH_BYTES):
            yield batch
            batch, total = [], 0
        batch.append(path)
        total += weight
    if batch:
        yield batch


def _weighed(audit: int) -> Select[*tuple[Any, ...]]:
    """Пути записанных страниц по порядку байт и вес фактов нынешней версии, обоих видов, — байт
    JSON."""
    weight = (
        select(func.coalesce(func.sum(func.octet_length(cast(PageFacts.facts, Text))), 0))
        .where(
            PageFacts.audit_id == AuditPage.audit_id,
            PageFacts.path == AuditPage.path,
            PageFacts.version == FACTS_VERSION,
        )
        .correlate(AuditPage)
        .scalar_subquery()
    )
    return (
        select(AuditPage.path, weight)
        .where(AuditPage.audit_id == audit)
        .order_by(AuditPage.path.collate("C"))
    )


def _menu(audit: int, path: str) -> Select[*tuple[Any, ...]]:
    """Ссылки меню страницы — из фактов `raw` нынешней версии."""
    return select(PageFacts.facts["links"]["menu"]).where(
        PageFacts.audit_id == audit,
        PageFacts.path == path,
        PageFacts.view == FactsView.RAW,
        PageFacts.version == FACTS_VERSION,
    )


def _first_pass(audit: int, batch: list[str]) -> Select[*tuple[Any, ...]]:
    """Запись страниц пачки без тел, копий и заголовков, часть фактов `raw` — по порядку путей
    (байты)."""
    facts = PageFacts.facts
    joined = and_(
        PageFacts.audit_id == AuditPage.audit_id,
        PageFacts.path == AuditPage.path,
        PageFacts.view == FactsView.RAW,
        PageFacts.version == FACTS_VERSION,
    )
    return (
        select(
            AuditPage.path,
            AuditPage.outcome,
            AuditPage.status,
            AuditPage.source,
            AuditPage.final_url,
            AuditPage.chain,
            AuditPage.body_bytes,
            AuditPage.truncated,
            AuditPage.elapsed,
            facts.is_not(None).label("parsed"),
            facts["links"]["internal"].label("internal"),
            facts["robots"]["noindex"].label("noindex"),
            facts["canonicals"].label("canonicals"),
            facts["titles"][0].label("title"),
            facts["descriptions"][0].label("description"),
            facts["headings"].label("headings"),
            facts["text_digest"].label("text_digest"),
            facts["cut"].label("cut"),
        )
        .outerjoin(PageFacts, joined)
        .where(AuditPage.audit_id == audit, AuditPage.path.in_(batch))
        .order_by(AuditPage.path.collate("C"))
    )


@dataclass(slots=True)
class _Build:
    """Сборка поставщика по строкам первого прохода, в порядке `paths`; `whole` — граф пока
    полон."""

    own: Callable[[str], str | None]
    whole: bool
    paths: Mapping[str, int]
    graph: GraphBuild
    records: list[_Record] = field(default_factory=list)

    def add(self, row: Row[Any]) -> None:
        final = self.own(row.final_url)
        parsed = (
            {"robots": {"noindex": row.noindex}, "canonicals": row.canonicals or []}
            if row.parsed
            else None
        )
        self.records.append(
            _Record(
                row.outcome,
                row.status,
                row.source.value,
                sum(1 for hop in row.chain if 300 <= hop.get("status", 0) < 400),
                final,
                row.body_bytes,
                row.truncated,
                row.elapsed.total_seconds(),
                tuple(reasons(row.path, row.outcome, parsed)),
                _digests(row) if row.parsed else (None,) * len(SAME),
            )
        )
        target = final if row.outcome is Outcome.REDIRECT else None
        read = row.outcome is Outcome.READ
        self.graph.add(GraphPage(row.path, read, target, row.internal or ()))
        self.whole = self.whole and links_whole(
            read=read, parsed=row.parsed, truncated=row.truncated, cut=row.cut or ()
        )

    def main(self) -> str | None:
        """Путь прочитанной главной: `/` или конечная цель её перенаправлений."""
        paths = list(self.paths)
        ends = self.graph.reached((_MAIN,))
        return next((paths[at] for at in ends if self.records[at].outcome is Outcome.READ), None)

    def done(
        self, engine: AsyncEngine, audit: int, priority: tuple[str, ...], menu: tuple[str, ...]
    ) -> AuditFacts:
        graph = self.graph.done(priority=priority, whole=self.whole)
        indexable = [record.digests for record in self.records if not record.reasons]
        same = tuple(
            Counter(digest for digests in indexable if (digest := digests[at]) is not None)
            for at in range(len(SAME))
        )
        in_menu = frozenset(self.graph.reached(menu))
        return AuditFacts(
            engine, audit, self.paths, self.records, graph, menu, in_menu, priority, same
        )


def _digests(row: Row[Any]) -> tuple[int | None, ...]:
    """Дайджесты title, description, первого h1 — по тексту, сведённому по пробелам и регистру;
    текста — `text_digest` разбора."""
    h1 = next((text for level, text in row.headings or () if level == 1), None)
    text = int(row.text_digest, 16) if isinstance(row.text_digest, str) else None
    return (_digest(row.title), _digest(row.description), _digest(h1), text)


def _digest(value: object) -> int | None:
    if not isinstance(value, str):
        return None
    text = " ".join(value.split()).lower()
    if not text:
        return None
    return int.from_bytes(hashlib.blake2b(text.encode(), digest_size=8).digest())
