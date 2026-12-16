"""Этап «обход» (Ч4.5): robots.txt и карты, затем страницы по очереди `Frontier` — до её конца,
лимита, срока режима, остановки воркера или снятия аудита.

Страница — пауза, попытка шага до запроса, запрос, ответ в пачку, ссылки в очередь. Пачка — десять
страниц, пятнадцать секунд или 8 МиБ копий. Обрыв теряет не больше пачки: новая задача берёт снимок
очереди из базы, а записанные с тех пор страницы не запрашивает — их ссылки берёт из копий. Тем же
путём идёт битый снимок: очередь строится заново с начала аудита. Остановка воркера — на границе
страницы и после паузы; пауза и отмена аудита — на взятии следующей попытки.

Время этапа — часы `crawl_time`: потраченное копится в записи обхода и переживает продолжения, срок
режима — прогноз аудита за вычетом запаса на этапы после обхода.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import UTC, datetime
from typing import Final

import httpx

from ai_geo_audit import config
from ai_geo_audit.audits import address, forecast
from ai_geo_audit.audits.address import PageRefusal, page_path
from ai_geo_audit.audits.page_store import ELSEWHERE, given_up
from ai_geo_audit.audits.steps import Claim, ClaimState
from ai_geo_audit.crawl import ending, stored
from ai_geo_audit.crawl.ending import End, Seen, end_of
from ai_geo_audit.crawl.frontier import EMPTY, Frontier, Item
from ai_geo_audit.crawl.links import PageLinks
from ai_geo_audit.crawl.pace import pause_for
from ai_geo_audit.crawl.page_fetch import (
    FOREIGN,
    Outcome,
    PageFetch,
    fetch_page,
    page_client,
)
from ai_geo_audit.crawl.robots_read import Outcome as RobotsOutcome
from ai_geo_audit.crawl.robots_read import RobotsRecord, read_robots
from ai_geo_audit.crawl.sitemap_read import SitemapRecord, files_for_limit, read_sitemaps
from ai_geo_audit.crawl.slowdown import Slowdown, answer_of, retry_after
from ai_geo_audit.net.url_parts import join_url
from ai_geo_audit.worker import crawl_book as book
from ai_geo_audit.worker import crawl_time
from ai_geo_audit.worker.attempt import Ended, Stage, Work
from ai_geo_audit.worker.crawl_book import Answer, Kept, Mark, Params, Saved
from ai_geo_audit.worker.stop import stop_requested

log = logging.getLogger("ai_geo_audit.worker")

#: Запас срока аудита на этапы после обхода, с: пока их нет — ноль; число — по замеру Ч5.9 (Р15).
CHECKS_RESERVE_SECONDS: float = 0
#: Пачка: страниц, секунд или байт копий, что раньше (Р2, Р21). Байты держат память копии worker:
#: десять несжимаемых страниц у потолка ответа не уместились бы в её лимит.
BATCH_PAGES: Final = 10
BATCH_SECONDS: Final = 15.0
BATCH_COPY_BYTES: Final = 8 * 1024 * 1024
#: robots.txt старше — перечитывается (К16); не прочитался — прежние правила и вопрос через час.
ROBOTS_FRESH_SECONDS: Final = 24 * 3600.0
ROBOTS_AGAIN_SECONDS: Final = 3600.0
#: Ожидание чужой попытки — кусками: между ними виден флаг остановки.
WAIT_STEP_SECONDS: Final = 1.0
#: Причина строки страницы без копии сверх бюджета аудита (К20).
NO_COPY: Final = "копия не сохранена: предел аудита"
BROKEN_SNAPSHOT: Final = "аудит № %s: снимок очереди не читается — очередь строится заново"
ROBOTS_KEPT: Final = "аудит № %s: robots.txt не перечитан — действуют прежние правила"
FINISHED: Final = "аудит № %s: обход кончен — %s; страниц %s, прочитано %s"

NO_LINKS: Final = PageLinks((), (), {}, ())


async def crawl(work: Work) -> Ended:
    """Обход аудита с начала или с последней пачки."""
    saved = await book.saved(work)
    if saved is not None and saved.ended:
        return Ended.DONE
    run = _Crawl(work, await book.params(work))
    async with page_client() as client:
        run.client = client
        ready = await run.begin() if saved is None else await run.resume(saved)
        return ready if ready is not None else await run.go()


#: Этап «обход» для списка исполнителя.
STAGE: Final = Stage("crawl", "обход", crawl)


class _Crawl:
    """Один обход одной задачи: правила сайта, очередь, пачка и счёт времени."""

    client: httpx.AsyncClient
    robots: RobotsRecord
    queue: Frontier

    def __init__(self, work: Work, params: Params) -> None:
        self.work, self.params = work, params
        self.start = f"https://{params.domain}/"
        self.origin = self.start.removesuffix("/")
        seconds = forecast.of_audit(params.mode, params.page_limit, params.forecast_seconds)
        self.deadline = seconds - CHECKS_RESERVE_SECONDS
        self.since = crawl_time.now()
        self.spent = 0.0
        self.robots_due = 0.0
        self.slowdown = Slowdown()
        self.batch: list[Answer] = []
        self.falls: dict[str, int] = {}
        self.copies = 0
        self.links_lost = False
        #: Записанное до этой задачи: пути страниц и последние попытки шагов.
        self.written: frozenset[str] = frozenset()
        self.tried: dict[str, book.Tried] = {}
        #: Вышел ли срок режима: потраченное с прошлых пачек и время с последней.
        self.late = False
        #: Был ли запрос страницы: перед первым паузы нет.
        self.asked = False

    # Начало и продолжение

    async def begin(self) -> Ended | None:
        """Новый обход; кончился, не начавшись, — чем, иначе `None`."""
        await self._read_robots()
        robots = stored.robots_bytes(self.robots)
        if not self.robots.starts_crawl():
            done = await book.not_begun(self.work, robots, ending.NOT_BEGUN)
            return Ended.DONE if done else Ended.STOPPED
        maps = await self._read_maps()
        if stop_requested():
            return Ended.STOPPED
        self.queue = self._new_queue(maps)
        mark = self._mark(book.Totals(0, 0, 0), None)
        if not await book.begin(self.work, robots, stored.sitemap_bytes(maps), mark):
            return Ended.STOPPED
        self._counted()
        return None

    async def resume(self, saved: Saved) -> Ended | None:
        """Продолжение по записи обхода: очередь, счёт, падения страницы в работе и правила."""
        queue = await self._saved_queue()
        self.spent, self.links_lost = saved.spent, saved.links_lost
        self.slowdown = Slowdown(saved.slowdown)
        self.written = await self._written(queue)
        self.tried = await book.tried(self.work)
        self.copies = (await book.totals(self.work)).copy_bytes
        self.falls = {path: n for path, n in saved.falls.items() if path not in self.written}
        fallen = saved.in_work
        if fallen is not None and fallen in self.tried and self.tried[fallen].running:
            self.falls[fallen] = self.falls.get(fallen, 0) + 1
        robots = stored.robots_from(saved.robots)
        if robots is None:
            await self._read_robots()
            kept = await book.reread(self.work, stored.robots_bytes(self.robots))
        else:
            self.robots = robots
            self.robots_due = crawl_time.now() + ROBOTS_FRESH_SECONDS - saved.robots_age
            kept = await self._fresh_robots()
        if not kept:
            return Ended.STOPPED
        if queue is None:
            log.warning(BROKEN_SNAPSHOT, self.work.audit)
            maps = await self._kept_maps()
            if maps is None:
                return Ended.STOPPED
            queue = self._new_queue(maps)
        self.queue = queue
        return None

    async def _saved_queue(self) -> Frontier | None:
        data, version = await book.snapshot(self.work)
        if data is None or version is None:
            return None
        limit = self.params.page_limit
        return stored.queue_from(data, version, self.start, limit, self.own, self.allows)

    async def _written(self, queue: Frontier | None) -> frozenset[str]:
        """Пути записанных страниц — строками очереди: вторая их копия весила бы как вся очередь."""
        issued = {} if queue is None else {path: path for path in queue.issued}
        return frozenset(issued.get(path, path) for path in await book.written(self.work))

    def _new_queue(self, maps: SitemapRecord) -> Frontier:
        params = self.params
        queue = Frontier(self.start, params.page_limit, self.own, self.allows, params.priority)
        queue.add_sitemap(page.url for page in maps.pages)
        return queue

    async def _kept_maps(self) -> SitemapRecord | None:
        """Карты из записи обхода; не читается и она — прочитаны заново и записаны. Чтение прервано
        остановкой или аудит снят — `None`: очередь без части карт в снимок не ложится."""
        data = await book.sitemap(self.work)
        kept = None if data is None else stored.sitemap_from(data)
        if kept is not None:
            return kept
        maps = await self._read_maps()
        if stop_requested() or not await book.remapped(self.work, stored.sitemap_bytes(maps)):
            return None
        return maps

    async def _read_maps(self) -> SitemapRecord:
        return await read_sitemaps(
            self.start,
            self.robots,
            self.own,
            halt=stop_requested,
            pause=pause_for(self.params.mode, self.robots.crawl_delay()),
            files=files_for_limit(self.params.page_limit),
        )

    # Правила сайта

    def own(self, url: str) -> str | PageRefusal:
        """Путь своей страницы аудита."""
        return page_path(url, self.params.domain)

    def allows(self, url: str) -> bool:
        """Можно ли выдать адрес: записанную страницу — всегда: её ссылки берутся из копии."""
        return url.removeprefix(self.origin) in self.written or self.robots.allows(url)

    async def _read_robots(self) -> None:
        self.robots = await read_robots(self.start, ignore_robots=self.params.ignore_robots)
        self.robots_due = crawl_time.now() + ROBOTS_FRESH_SECONDS

    async def _fresh_robots(self) -> bool:
        """robots.txt старше суток перечитан и записан. Не прочитался — действуют прежние правила
        (RFC 9309, §2.4), следующий вопрос — через час."""
        if crawl_time.now() < self.robots_due:
            return True
        before = self.robots
        await self._read_robots()
        if self.robots.outcome is RobotsOutcome.NOT_READ:
            log.warning(ROBOTS_KEPT, self.work.audit)
            self.robots, self.robots_due = before, crawl_time.now() + ROBOTS_AGAIN_SECONDS
            return True
        return await book.reread(self.work, stored.robots_bytes(self.robots))

    # Цикл

    async def go(self) -> Ended:
        """Страницы до конца обхода."""
        while True:
            if stop_requested():
                return await self._stopped()
            if not self.batch and not await self._fresh_robots():
                return Ended.STOPPED
            item = self._next()
            if isinstance(item, str):
                return await self._end(item)
            settled = item.path in self.written
            if not await (self._settle(item) if settled else self._visit(item)):
                return await self._stopped()
            if self._batch_is_full() and not await self._land(None):
                return Ended.STOPPED

    def _next(self) -> Item | str:
        """Следующая страница; страниц больше не будет — конец очереди словами (`Frontier.end`)."""
        self.late = self.spent + crawl_time.now() - self.since >= self.deadline
        if self.late:
            return EMPTY
        if self._limit_is_written():
            return f"лимит {self.params.page_limit}"
        return self.queue.next() or self.queue.end or EMPTY

    def _limit_is_written(self) -> bool:
        """Лимит набран записанными страницами, которых новая очередь ещё не выдала, а выданных и
        не записанных нет: запрашивать больше нечего."""
        rest = self.written - self.queue.issued.keys()
        return (
            bool(rest)
            and len(rest) + len(self.queue.issued) >= self.params.page_limit
            and self.queue.in_flight.keys() <= self.written
        )

    def _batch_is_full(self) -> bool:
        """Пора ли записать пачку; по времени — и пустую: очередь, собранная заново по записанным
        страницам, ответов не копит, а отметка жизни и снимок нужны и ей."""
        late = crawl_time.now() - self.since >= BATCH_SECONDS
        heavy = sum(len(answer.fetched.copy or b"") for answer in self.batch) >= BATCH_COPY_BYTES
        return len(self.batch) >= BATCH_PAGES or heavy or late

    async def _visit(self, item: Item) -> bool:
        """Страница: попытки до ответа, который пишется строкой; остановка или аудит снят —
        `False`, неудачная попытка — в пачку. Попытка «сделан» — ответ прежней задачи записан уже
        при этой: страница записана."""
        failed: Answer | None = None
        ahead, asked = 0.0, 0
        while True:
            claim = await self._claim(item.path, failed) if await self._paused(ahead) else None
            if claim is None:
                self.batch += [] if failed is None else [failed]
                return False
            if claim.state is ClaimState.DONE:
                return await self._settle(item)
            if claim.state is not ClaimState.TAKEN:
                self._keep(Answer(None, item.path, given_up(item.url, claim.words), last=True))
                return True
            fetched = await self._fetch(item.url)
            asked += 1
            again = self._again(item.path, fetched)
            if again is None or asked >= config.crawl.page_attempts:
                self._keep(Answer(claim.number, item.path, fetched, last=True))
                return True
            failed = Answer(claim.number, item.path, replace(fetched, retry=True), last=False)
            ahead = again

    async def _paused(self, ahead: float) -> bool:
        """Пауза перед запросом, кроме первого; `ahead` — просьба сайта подождать дольше. Просят
        остановиться — `False`."""
        if self.asked:
            delay = self.robots.crawl_delay()
            pace = pause_for(self.params.mode, delay, slowdown=self.slowdown.step)
            await crawl_time.pause(max(pace, ahead))
        return not stop_requested()

    async def _claim(self, path: str, failed: Answer | None) -> Claim | None:
        """Попытка шага; открытая попытка прежней задачи — ждать её предела: бросить страницу или
        кончить этап с открытой попыткой нельзя, за запрос уже заплачено."""
        tries = self.tried[path].attempt if path in self.tried else 0
        if self.falls.get(path, 0) < config.crawl.page_attempts:
            tries += config.crawl.page_attempts
        while True:
            claim = await book.take(self.work, path, failed=failed, tries=tries, falls=self.falls)
            if claim is None or claim.state is not ClaimState.RUNNING:
                return claim
            left = await book.left(self.work, claim.number)
            while left > 0:
                if stop_requested():
                    return None
                step = min(left, WAIT_STEP_SECONDS)
                await crawl_time.wait(step)
                left -= step

    async def _fetch(self, url: str) -> PageFetch:
        """Запрос страницы; ответ — в счёт ступени замедления."""
        seconds = config.crawl.page_seconds
        fetched = await fetch_page(
            self.client, url, own=self.own, allows=self.robots.allows, seconds=seconds
        )
        self.asked = True
        self.slowdown.answered(answer_of(fetched.status, late=fetched.late))
        return fetched

    def _again(self, path: str, fetched: PageFetch) -> float | None:
        """Нужен ли повтор и сколько сайт просит подождать; не нужен — `None`. Главная
        повторяется и на 429 и 5xx: без неё обхода нет (Р12)."""
        code = fetched.status or 0
        busy = fetched.outcome is Outcome.ERROR and (code == 429 or code >= 500)
        if path == self.queue.home and busy:
            asked = retry_after(fetched.headers, datetime.now(UTC)) or 0.0
            return min(asked, config.crawl.max_delay_seconds)
        return 0.0 if fetched.retry else None

    def _keep(self, answer: Answer) -> None:
        """Ответ — в пачку, ссылки — в очередь; копия сверх бюджета аудита не сохраняется."""
        fetched = answer.fetched
        links = NO_LINKS
        if fetched.outcome is Outcome.READ and fetched.copy is not None:
            links = book.copy_links(fetched.copy, fetched.headers, fetched.final_url)
            size = self.copies + len(fetched.copy)
            if size > config.crawl.copy_budget_mib * 1024 * 1024:
                fetched = replace(fetched, copy=None, reason=NO_COPY)
            else:
                self.copies = size
        self.batch.append(answer._replace(fetched=fetched))
        target = None if fetched.outcome is Outcome.REDIRECT else fetched.final_path
        self._open(answer.path, target, links)

    def _open(self, path: str, target: str | None, links: PageLinks) -> None:
        if target is None or target == path:
            self.queue.opened(path, links)
        else:
            self.queue.moved(path, target, links)

    # Записанные страницы

    async def _settle(self, item: Item) -> bool:
        """Записанная страница: ссылки — из копии, у перенаправления — из строки цели."""
        row = await book.page(self.work, item.path)
        assert row is not None
        target = self.own(row.final_url) if row.reason == ELSEWHERE else None
        if isinstance(target, str):
            row = await book.page(self.work, target) or row
        links = await self._links_of(row)
        if links is None:
            return False
        self._open(item.path, target if isinstance(target, str) else None, links)
        return True

    async def _links_of(self, row: Kept) -> PageLinks | None:
        """Ссылки строки; копии нет — один запрос ради них, строка прежняя (Р8). Остановка или
        аудит снят — `None`."""
        if row.outcome is not Outcome.READ:
            return NO_LINKS
        if row.copy is not None:
            headers = [(name, value) for name, value in row.headers]
            return book.copy_links(row.copy, headers, row.final_url)
        if not self.robots.allows(row.url):
            self.links_lost = True
            return NO_LINKS
        if not await self._paused(0.0) or not await book.holds(self.work):
            return None
        fetched = await self._fetch(row.url)
        if fetched.outcome is not Outcome.READ or fetched.copy is None:
            self.links_lost = True
            return NO_LINKS
        return book.copy_links(fetched.copy, fetched.headers, fetched.final_url)

    # Пачка и конец

    async def _stopped(self) -> Ended:
        """Остановка: начатое записано, что примет база; дальше решает исполнитель."""
        await self._land(None)
        return Ended.STOPPED

    async def _land(self, end: End | None) -> bool:
        """Пачка в базе: ответы, затем снимок и отметка; не принято — `False`."""
        return await self._answered() and await self._marked(end)

    async def _answered(self) -> bool:
        if self.batch and not await book.answers(self.work, self.batch):
            return False
        for answer in self.batch:
            if answer.last:
                self.falls.pop(answer.path, None)
        self.batch = []
        return True

    async def _marked(self, end: End | None) -> bool:
        """Снимок и отметка; байты копий дальше — по базе: копия строки, что уже была, не легла."""
        totals = await book.totals(self.work)
        if not await book.mark(self.work, self._mark(totals, end)):
            return False
        self.copies = totals.copy_bytes
        self._counted()
        return True

    def _mark(self, totals: book.Totals, end: End | None) -> Mark:
        """Отметка на сейчас; выдано — и записанное прежде, чего новая очередь ещё не выдала."""
        return Mark(
            snapshot=self.queue.snapshot().json_bytes(),
            issued=len(self.queue.issued.keys() | self.written),
            written=totals.written,
            copy_bytes=totals.copy_bytes,
            slowdown=self.slowdown.step,
            falls=self.falls,
            spent=self.spent + crawl_time.now() - self.since,
            links_lost=self.links_lost,
            end=end,
        )

    def _counted(self) -> None:
        """Время до этого мига — в записи: дальше счёт от него."""
        now = crawl_time.now()
        self.spent, self.since = self.spent + now - self.since, now

    async def _end(self, queue: str) -> Ended:
        """Конец обхода словами — по строкам в базе, последней отметкой."""
        if not await self._answered():
            return Ended.STOPPED
        totals = await book.totals(self.work)
        away = None if totals.read else await self._away()
        seen = Seen(
            written=totals.written,
            read=totals.read,
            queue=queue,
            late=self.late,
            away=away,
            links_lost=self.links_lost,
        )
        end = end_of(seen) if self.robots.starts_crawl() else ending.NOT_BEGUN
        if not await self._marked(end):
            return Ended.STOPPED
        log.info(FINISHED, self.work.audit, end.words, totals.written, totals.read)
        return Ended.DONE

    async def _away(self) -> str | None:
        """Хост чужого сайта, куда перенаправляет главная; не разобран — пусто."""
        row = await book.page(self.work, self.queue.home)
        if row is None or row.outcome is not Outcome.REDIRECT or row.reason != FOREIGN:
            return None
        last = row.chain[-1]
        url = join_url(str(last["url"]), str(last["location"]))
        return (address.page_host(url) if url is not None else None) or ""
