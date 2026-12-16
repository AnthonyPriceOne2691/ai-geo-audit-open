"""Разбор адреса без исключений (Ч4.2): `split_url` и `join_url` — битый адрес
`None`, а не `ValueError`; `clean_url` — адрес так, как его прочтёт браузер (WHATWG URL), или
`None`; `request_path` — путь с запросом в том виде, в каком его шлёт httpx: по нему судит
robots.txt.

`urlsplit` и `urljoin` бросают `ValueError` на адресах из живого HTML и перенаправлений: «[» или
«]» без пары в имени хоста — «Invalid IPv6 URL», полноширинная косая черта в имени после NFKC
меняет хост (L32, L208, L209). Битый адрес — мусор на входе, а не поломка: вызывающий пропускает
его, как ссылку на чужой сайт.

Имя сайта длиннее `HOST_MAX` — битый адрес ещё до `urllib`: имя со знаком вне ASCII она сводит к
NFKC, а цепочка диакритики сводится за квадрат длины — одна чужая ссылка заняла бы обработчик на
минуты. По той же причине `clean_url` не отдаёт httpx имя с меткой вне ASCII длиннее `LABEL_MAX`: её
punycode — тоже квадрат, а отказ известен заранее.
"""

from __future__ import annotations

import re
from typing import Final
from urllib.parse import SplitResult, urljoin, urlsplit

import httpx

#: Управляющие знаки ASCII: адрес хоть с одним из них httpx не открывает.
_CONTROL: Final = re.compile(r"[\x00-\x1f\x7f]")
#: Табуляция и переводы строки: WHATWG выбрасывает их отовсюду (L232).
_TAB_OR_NEWLINE: Final = re.compile(r"[\t\n\r]")
#: С краёв WHATWG срезает управляющие знаки C0 и пробел.
_EDGES: Final = "".join(map(chr, range(0x21)))
#: Имя сайта с учёткой и портом длиннее — адрес битый; годное имя — не длиннее 253 знаков.
HOST_MAX: Final = 2048
#: Имя сайта там, где его находит `urlsplit`: за «//» в начале или за схемой, до «/», «?» и «#».
_HOST: Final = re.compile(r"(?:[a-zA-Z][a-zA-Z0-9+.\-]*+:)?//([^/?#]*)")
#: Метка имени вне ASCII длиннее — не имя: её запись punycode не короче неё самой, предел DNS — 63.
LABEL_MAX: Final = 63
#: Точки, по которым имя на метки делит `idna`: ASCII и три точки восточных раскладок.
_DOTS: Final = re.compile("[." + "".join(map(chr, (0x3002, 0xFF0E, 0xFF61))) + "]")


def _long_host(url: str) -> bool:
    """Имя сайта длиннее предела; адрес — без краёв, табуляции и переводов строки, как его берёт
    `urlsplit`."""
    found = _HOST.match(_TAB_OR_NEWLINE.sub("", url.lstrip(_EDGES)))
    return found is not None and len(found.group(1)) > HOST_MAX


def _long_label(host: str) -> bool:
    """Есть метка вне ASCII длиннее предела."""
    return any(len(label) > LABEL_MAX and not label.isascii() for label in _DOTS.split(host))


def split_url(url: str) -> SplitResult | None:
    """`urlsplit`, но битый адрес — `None`, а не исключение."""
    if _long_host(url):
        return None
    try:
        return urlsplit(url)
    except ValueError:
        return None


def join_url(base: str, href: str) -> str | None:
    """`urljoin`, но битая ссылка или основа — `None`, а не исключение."""
    if _long_host(base) or _long_host(href):
        return None
    try:
        return urljoin(base, href)
    except ValueError:
        return None


def clean_url(url: str) -> str | None:
    """Адрес так, как его прочтёт браузер (WHATWG URL), — или `None`: не открыть и так.

    С краёв срезаются управляющие знаки и пробел, табуляция и переводы строки выбрасываются
    отовсюду, прочие управляющие знаки в пути, запросе и якоре — процентом (`\\x02` — `%02`).
    Пробел внутри остаётся: процентом его кодирует httpx при запросе (проба 2026-12-02: `/a b`
    уходит как `/a%20b`). Управляющий знак в имени хоста и всё, что не разбирает httpx (порт не
    числом, невидимый знак в имени, метка вне ASCII длиннее предела), — `None`.
    """
    cleaned = _TAB_OR_NEWLINE.sub("", url.strip(_EDGES))
    parts = split_url(cleaned)
    if parts is None or _CONTROL.search(parts.netloc) or _long_label(parts.hostname or ""):
        return None
    cleaned = _CONTROL.sub(lambda found: f"%{ord(found.group()):02X}", cleaned)
    try:
        httpx.URL(cleaned)
    except (httpx.InvalidURL, UnicodeError):
        return None
    return cleaned


def request_path(url: str) -> str | None:
    """Путь с запросом, как его шлёт httpx (`raw_path`), — для robots.txt; адрес или путь, который
    httpx не разбирает, — `None`."""
    try:
        return httpx.URL(url).raw_path.decode()
    except httpx.InvalidURL:
        return None
