"""Пределы и вредная разметка (Ч5.2а1): A1141, A1142, A1932, непарные концы после глубокой стопки
и словарь тяжелее 1 МиБ — урезка ссылок, затем JSON-LD, и снятие самого тяжёлого ключа.

Предел ссылок — половина ключа набора `ONE` (его ставит автофикстура `conftest`)."""

from __future__ import annotations

import json
import time

import params_sample
import pytest
from facts_sample import facts

from ai_geo_audit.facts.page import DICT_MAX, LIMITS

LINKS = params_sample.ONE.page_hrefs_max // 2
LD = '<script type="application/ld+json">{}</script>'


def test_a1141_limits_and_dictionary_size() -> None:
    """A1141: текст 3 МиБ, ссылок и скриптов больше пределов, пути по 300 байт — признаки по
    порядку таблицы и словарь ≤ 1 МиБ."""
    links = "".join(f'<a href="/{i:06d}{"x" * 293}">.</a>' for i in range(LINKS + 1))
    scripts = "".join(f'<script src="/{i}.js"></script>' for i in range(LIMITS["scripts"][0] + 1))
    f = facts(scripts + links + "<p>" + "слово " * (3 * 1024 * 1024 // 6) + "</p>")
    assert {"текст", "ссылки", "скрипты"} <= set(f["cut"])
    assert f["cut"].index("текст") < f["cut"].index("ссылки") < f["cut"].index("скрипты")
    assert len(json.dumps(f, ensure_ascii=False).encode()) <= 1024 * 1024


@pytest.mark.parametrize(("hosts", "cut"), [(100, []), (101, ["хосты"])])
def test_a1932_foreign_hosts_do_not_cut_own_links(hosts: int, cut: list[str]) -> None:
    """A1932: чужих хостов больше предела — признак «хосты», а не «ссылки»: свои ссылки за ними
    целы."""
    foreign = "".join(f'<a href="https://h{i}.example/">.</a>' for i in range(hosts))
    f = facts(foreign + '<a href="/a">1</a><nav><a href="/m">2</a></nav>')
    links = f["links"]
    assert f.get("cut", []) == cut
    assert (links["internal"], links["menu"]) == (["/a", "/m"], ["/m"])
    assert (links["external"]["count"], len(links["external"]["hosts"])) == (hosts, 100)


def test_a1142_hostile_markup() -> None:
    """A1142: незакрытые теги, `</title>` в скрипте, NUL, суррогат по ссылке, 100 000 `<div>`."""
    page = (
        '<html><body><p><b><i>раз<script>var s = "</title>";</script>'
        '<title>два\x00три</title><img src="a" alt="x\x00y">&#xD800;' + "<div>" * 100_000
    )
    f = facts(page)
    dumped = json.dumps(f, ensure_ascii=False)
    assert "\x00" not in dumped and "\\u0000" not in dumped
    assert f["titles"] == ["дватри"]
    assert json.loads(dumped) == f
    assert f["words"] >= 1


def test_unmatched_end_tags_stay_linear() -> None:
    """100 000 открытых `<div>`, затем 100 000 непарных `</span>`: разбор быстрее 10 с."""
    started = time.monotonic()
    facts("<div>" * 100_000 + "</span>" * 100_000)
    assert time.monotonic() - started < 10


def size(value: object) -> int:
    """Байт UTF-8 значения в JSON."""
    return len(json.dumps(value, ensure_ascii=False).encode())


def test_heavy_links_cut_from_end() -> None:
    """Ссылок меньше предела, но словарь тяжелее 1 МиБ: внутренние пути урезаны с конца, JSON-LD
    цел, признак «ссылки»."""
    paths = [f"/{i:06d}{'x' * 1400}" for i in range(DICT_MAX // 1400 + 50)]
    assert len(paths) < LINKS
    ld = LD.format('{"@type": "A"}')
    f = facts(ld + "".join(f'<a href="{path}">.</a>' for path in paths))
    kept = f["links"]["internal"]
    assert (kept, f["json_ld"]["types"], f["cut"]) == (paths[: len(kept)], ["A"], ["ссылки"])
    assert 0 < len(kept) < len(paths) and size(f) <= DICT_MAX


def test_links_then_json_ld_cut() -> None:
    """Путей мало: ссылки сняты целиком, затем JSON-LD урезан с конца; признаки — по порядку."""
    paths = [f"/{i:06d}{'x' * 1400}" for i in range(40)]
    per_script = 20
    items = [{"@type": "A", "n": i, "x": "y" * 11_000} for i in range(LIMITS["items"][0])]
    scripts = "".join(
        LD.format(json.dumps(items[i : i + per_script])) for i in range(0, len(items), per_script)
    )
    f = facts(scripts + "".join(f'<a href="{path}">.</a>' for path in paths))
    kept = f["json_ld"]["items"]
    assert "internal" not in f.get("links", {}) and kept == items[: len(kept)]
    assert (0 < len(kept) < len(items), f["cut"]) == (True, ["ссылки", "JSON-LD"])
    assert size(f) <= DICT_MAX


def test_heaviest_key_dropped() -> None:
    """Урезать нечего, а словарь тяжелее 1 МиБ: снят самый тяжёлый ключ, признак — его имя."""
    f = facts('<html lang="' + "x" * DICT_MAX + '"><title>раз</title>')
    assert ("lang" in f, f["titles"], f["cut"]) == (False, ["раз"], ["lang"])
