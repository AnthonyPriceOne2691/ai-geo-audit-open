"""Конец обхода словами (Ч4.5): «сайт целиком», «лимит N» или «собрано частично: <причина>».

Обход кончается по очереди, по сроку режима или не начавшись; причину даёт то, что он к этому
мигу видел, — по порядку: правила сайта неизвестны; ни одной строки страниц; ни одной прочитанной;
срок режима; конец очереди; ссылки записанной страницы потеряны. Лимит сильнее потерянных ссылок:
страниц собрано столько, сколько просили. Слова увидит клиент — правка слов меняет отчёт, и код по
ним не судит: для него — вид конца (Р20).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final, NamedTuple

from ai_geo_audit.crawl.frontier import BOUNDS, EMPTY

WHOLE: Final = "сайт целиком"
PARTIAL: Final = "собрано частично: {}"
MODE_TIME: Final = "срок режима"
DOWN: Final = "сайт недоступен"
ELSEWHERE: Final = "главная ведёт на другой сайт"
ROBOTS_CLOSED: Final = "robots.txt закрывает сайт"
NO_LINKS: Final = "ссылки записанной страницы не получены"


class EndKind(StrEnum):
    """Вид конца обхода. `whole` — только если не случилось ни одной другой причины: по нему судят,
    что страниц, которых обход не видел, нет (Р20)."""

    WHOLE = "whole"
    LIMIT = "limit"
    BOUNDS = "bounds"
    TIME = "time"
    DOWN = "down"
    ELSEWHERE = "elsewhere"
    ROBOTS = "robots"
    NO_LINKS = "no_links"


#: Слова причины «собрано частично» по виду конца.
_REASONS: Final = {
    EndKind.BOUNDS: BOUNDS,
    EndKind.TIME: MODE_TIME,
    EndKind.DOWN: DOWN,
    EndKind.ELSEWHERE: ELSEWHERE,
    EndKind.ROBOTS: ROBOTS_CLOSED,
    EndKind.NO_LINKS: NO_LINKS,
}


class End(NamedTuple):
    """Конец обхода: вид, слова и деталь — хост чужого сайта, куда ведёт главная; у других её
    нет."""

    kind: EndKind
    words: str
    detail: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Seen:
    """Что обход видел к концу. `written`, `read` — строк страниц аудита всего и «прочитана»;
    `queue` — конец очереди `Frontier.end`; `late` — кончил срок режима, а не очередь; `away` —
    главная ведёт на чужой сайт: его хост, пусто — хост не разобран; `links_lost` — ссылки
    записанной страницы не получены."""

    written: int
    read: int
    queue: str = EMPTY
    late: bool = False
    away: str | None = None
    links_lost: bool = False


def end_of(seen: Seen) -> End:
    """Конец начатого обхода. Строк страниц нет, а срок не вышел — ждущих закрыл robots.txt:
    каждая запрошенная страница строку получает (Р13)."""
    if not seen.written:
        return _partial(EndKind.TIME if seen.late else EndKind.ROBOTS)
    if not seen.read:
        kind = EndKind.DOWN if seen.away is None else EndKind.ELSEWHERE
        return _partial(kind, seen.away or None)
    if seen.late:
        return _partial(EndKind.TIME)
    if seen.queue == BOUNDS:
        return _partial(EndKind.BOUNDS)
    if seen.queue != EMPTY:
        return End(EndKind.LIMIT, seen.queue)
    return _partial(EndKind.NO_LINKS) if seen.links_lost else End(EndKind.WHOLE, WHOLE)


def _partial(kind: EndKind, detail: str | None = None) -> End:
    return End(kind, PARTIAL.format(_REASONS[kind]), detail)


#: robots.txt «не прочитан»: правила неизвестны, обход не начат — запрета сайт не давал (Р14).
NOT_BEGUN: Final = _partial(EndKind.DOWN)
