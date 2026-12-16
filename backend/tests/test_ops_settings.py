"""Команда `python -m ai_geo_audit.ops.settings` (A1879–A1882): `rekey` — перешифровка новой строкой
файла мастер-ключа, `set <имя>` — запись настройки значением из потока ввода; коды 0–4, вывод без
значений, строка журнала от «консоли».

`main` — в процессе теста, его видят порчи: журналы, крючки и проверка старта — заглушками;
подпроцессом — путь импорта и настоящие крючки. Файлы мастер-ключа — временные.
"""

from __future__ import annotations

import asyncio
import io
import json
import subprocess
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import dbtools
import entrytools
import masterkeys
import params_sample
import pytest
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import journal
from settings_http_sample import (  # noqa: F401 -- фикстуры по именам
    ACTIONS,
    THREE,
    Api,
    accounts,
    fetch,
    folk,
    hashes,
    held,
    key_rows,
    people,
    raw_version,
    resolved,
    seed_key,
    three,
    versions,
)
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_accounts_command import use
from test_alerts_commands import process_env, run

from ai_geo_audit.access.models import User
from ai_geo_audit.ops import settings as command
from ai_geo_audit.settings import changes, crypto, keys, registry
from ai_geo_audit.storage import locks

MODULE = "ai_geo_audit.ops.settings"
FOUR = ("openai", "anthropic", "gemini", "pagespeed")
NL = chr(10)
Call = Callable[..., Awaitable[tuple[int, str, str]]]


@pytest.fixture
def steps() -> list[str]:
    """Шаги входа команды по порядку."""
    return []


@pytest.fixture
def cli(
    three: None,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    redis_url: str,
    steps: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> Call:
    """Команда в процессе теста, своим потоком: у `main` свой цикл событий. Итог — код, вывод и
    поток ошибок."""
    monkeypatch.setattr(command, "setup_logging", lambda: steps.append("журналы"))
    monkeypatch.setattr(command, "guard_process", lambda: steps.append("крючки"))
    monkeypatch.setattr(command, "check_startup", lambda process: steps.append(f"старт {process}"))
    use(monkeypatch, redis_url)

    async def call(*argv: str, given: str = "") -> tuple[int, str, str]:
        monkeypatch.setattr("sys.stdin", io.StringIO(given))
        capsys.readouterr()
        return await asyncio.to_thread(command.main, list(argv)), *capsys.readouterr()

    return call


def environment(path: Path) -> dict[str, str]:
    """Окружение подпроцесса: база теста, файл мастер-ключа и параметры аудита."""
    given = {"DATABASE_URL": dbtools.own_url(), "KEYS_MASTER_KEY_FILE": str(path)}
    return process_env(**given, **THREE.env())


async def rotated(
    engine: AsyncEngine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, names: tuple[str, ...]
) -> tuple[Path, dict[str, str], list[str]]:
    """Ключи `names` зашифрованы прежней строкой; файл — новая строка первой, прежняя второй. Файл,
    значения по имени и строки файла."""
    old, new = masterkeys.line(), masterkeys.line()
    path = masterkeys.write(tmp_path / "rotated.key", [old])
    masterkeys.use(monkeypatch, path)
    values = {name: masterkeys.marker() for name in names}
    for name, value in values.items():
        await seed_key(engine, name, value)
    masterkeys.write(path, [new, old])
    masterkeys.use(monkeypatch, path)
    return path, values, [new, old]


async def opened(engine: AsyncEngine) -> dict[str, bool | None]:
    """Открывается ли каждый заданный ключ."""
    async with AsyncSession(engine) as session:
        return {s.name: s.readable for s in await keys.states(session) if s.is_set}


async def test_a1879_rekey_moves_every_key_to_the_first_line(
    committed: AsyncEngine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1879: четыре ключа прежней строкой; `rekey` подпроцессом — код 0, «перешифровано 4, уже
    текущим 0, не открылись 0» и номер мастер-ключа; в базе номер новый, отпечатки новые, подсказка
    и время прежние; в журнале одна `keys_rekeyed` от консоли с четырьмя парами отпечатков. Повтор
    — «перешифровано 0, уже текущим 4», записи нет. Без прежней строки открываются все четыре."""
    path, values, [new, _] = await rotated(committed, tmp_path, monkeypatch, FOUR)
    before = await key_rows()
    current = crypto.current_master_id()
    first = run(["-m", MODULE, "rekey"], environment(path))
    after = await key_rows()
    second = run(["-m", MODULE, "rekey"], environment(path))
    head = f"мастер-ключ {current}: "
    assert (first.returncode, first.stderr) == (0, "")
    assert first.stdout == head + f"перешифровано 4, уже текущим 0, не открылись 0{NL}"
    assert (second.returncode, second.stderr) == (0, "")
    assert second.stdout == head + f"перешифровано 0, уже текущим 4, не открылись 0{NL}"
    assert {row[0] for row in after.values()} == {current}
    assert {name: row[2:4] for name, row in after.items()} == {
        name: row[2:4] for name, row in before.items()
    }
    assert [name for name in FOUR if after[name][1] == before[name][1]] == []
    pairs = [{"name": n, "from": before[n][1], "to": after[n][1]} for n in sorted(FOUR)]
    details = {"master_id": current, "keys": pairs}
    assert await journal() == [("консоль", "keys_rekeyed", None, details)]
    assert await key_rows() == after
    masterkeys.use(monkeypatch, masterkeys.write(tmp_path / "only-new.key", [new]))
    assert await opened(committed) == dict.fromkeys(FOUR, True)
    assert {name: await resolved(committed, name) for name in FOUR} == values


#: Строка таблицы с именем вне реестра — копия строки `openai` тем же шифром имени не сойдётся:
#: её шифрует сам тест.
FOREIGN = (
    "INSERT INTO service_keys (name, ciphertext, master_id, fingerprint, hint)"
    " VALUES ($1, $2, $3, $4, $5)"
)


async def raw_key(name: str, value: str) -> None:
    """Строка ключа с любым именем текущей строкой файла — мимо реестра."""
    sealed = crypto.seal(name, value)
    row = (sealed.ciphertext, sealed.master_id, sealed.fingerprint, sealed.hint)
    await fetch(FOREIGN, name, *row)


async def lost_keys(
    engine: AsyncEngine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *names: str
) -> dict[str, tuple[Any, ...]]:
    """Ключи `names` зашифрованы строкой, которой в файле больше не будет; их строки."""
    gone = masterkeys.write(tmp_path / "gone.key", [masterkeys.line()])
    masterkeys.use(monkeypatch, gone)
    for name in names:
        await raw_key(name, masterkeys.marker())
    rows = await key_rows()
    return {name: rows[name] for name in names}


async def test_a1880_an_unreadable_key_is_code_4_and_the_rest_are_done(
    cli: Call, committed: AsyncEngine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1880: из ключей реестра один зашифрован строкой, которой в файле нет; строка вне реестра
    открывается — код 4: перешифрованы остальные, и она; негодный назван словом — «верните прежнюю
    строку в файл или впишите ключ заново», его строка не тронута."""
    lost = await lost_keys(committed, tmp_path, monkeypatch, "gemini")
    old, new = masterkeys.line(), masterkeys.line()
    path = masterkeys.write(tmp_path / "rotated.key", [old])
    masterkeys.use(monkeypatch, path)
    for name in ("openai", "anthropic", "retired"):
        await raw_key(name, masterkeys.marker())
    masterkeys.write(path, [new, old])
    masterkeys.use(monkeypatch, path)
    code, out, err = await cli("rekey")
    rows, current = await key_rows(), crypto.current_master_id()
    assert (code, err) == (4, "")
    assert out.splitlines() == [
        f"мастер-ключ {current}: перешифровано 3, уже текущим 0, не открылись 1",
        "Gemini — не открылся: верните прежнюю строку в файл или впишите ключ заново",
    ]
    assert rows["gemini"] == lost["gemini"]
    assert {name for name, row in rows.items() if row[0] == current} == {
        "openai",
        "anthropic",
        "retired",
    }
    [(_, _, _, details)] = await journal("keys_rekeyed")
    assert [pair["name"] for pair in details["keys"]] == ["anthropic", "openai", "retired"]


async def test_a1880_an_unreadable_row_out_of_the_registry_does_not_stop(
    cli: Call, committed: AsyncEngine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1880, второй случай: не открылась только строка с именем вне реестра — код 0, имя названо
    «сервис этот ключ не берёт», строка не тронута; перешифровать нечего — записи журнала нет."""
    lost = await lost_keys(committed, tmp_path, monkeypatch, "retired")
    masterkeys.use(monkeypatch, masterkeys.write(tmp_path / "new.key", [masterkeys.line()]))
    code, out, err = await cli("rekey")
    assert (code, err) == (0, "")
    assert out.splitlines() == [
        f"мастер-ключ {crypto.current_master_id()}: перешифровано 0, уже текущим 0, не открылись 0",
        "retired — не открылся: сервис этот ключ не берёт",
    ]
    assert (await key_rows(), await journal()) == (lost, [])


async def test_a1881_a_rekey_and_a_key_by_http_at_once_lose_nothing(
    cli: Call,
    folk: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1881: `rekey` и запись ключа по HTTP разом: замок держит тест, обе ждут его, затем он снят —
    обе удачны, все строки — с текущим номером, ключ — записанный по HTTP, прочие прежние."""
    _, values, _ = await rotated(committed, tmp_path, monkeypatch, FOUR)
    fresh = masterkeys.marker()
    async with entrytools.running() as http:
        web = Api(http, folk)
        seen = (await key_rows())["openai"][1]
        async with held(locks.SETTINGS):
            written = asyncio.ensure_future(web.set_key(seen, fresh))
            one = await dbtools.lock_waiters(locks.SETTINGS, 1, timeout=4)
            rekeyed = asyncio.ensure_future(cli("rekey"))
            two = await dbtools.lock_waiters(locks.SETTINGS, 2, timeout=4)
        answer, (code, out, _) = await written, await rekeyed
    assert (one, two) == (1, 2)
    assert (answer.status_code, code) == (200, 0)
    assert "не открылись 0" in out
    rows = await key_rows()
    assert {row[0] for row in rows.values()} == {crypto.current_master_id()}
    assert await resolved(committed) == fresh
    kept = {name: await resolved(committed, name) for name in FOUR if name != "openai"}
    assert kept == {name: value for name, value in values.items() if name != "openai"}


async def test_a1881_a_held_lock_is_code_1_and_nothing_changes(
    cli: Call, committed: AsyncEngine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1881: замок правки держат дольше предела ожидания (в тесте — 1 с) — у `rekey` и у `set` код
    1 словами, в базе ничего не изменено."""
    await rotated(committed, tmp_path, monkeypatch, FOUR)
    before = await key_rows()
    monkeypatch.setattr(changes, "LOCK_WAIT_SECONDS", 1)
    async with held(locks.SETTINGS):
        results = [await cli("rekey"), await cli("set", "audits_parallel", given="4")]
    busy = "настройки и ключи сейчас пишет другая правка: ждали 1 с — повторите команду"
    assert results == [(1, "", busy + NL)] * 2
    assert (await key_rows(), await versions(), await journal()) == (before, [], [])


async def test_a1881_a_second_rekey_catches_a_process_with_the_old_file(
    cli: Call, committed: AsyncEngine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1881: после `rekey` ключ пишет процесс, который прежний файл ещё не перечитал; ещё раз
    `rekey` — «перешифровано 1»: шаг 4 памятки ловит неперезапущенный процесс."""
    path, _, [_, old] = await rotated(committed, tmp_path, monkeypatch, FOUR)
    assert (await cli("rekey"))[0] == 0
    stale = masterkeys.marker()
    masterkeys.use(monkeypatch, masterkeys.write(tmp_path / "stale.key", [old]))
    await seed_key(committed, "openai", stale)
    masterkeys.use(monkeypatch, path)
    code, out, _ = await cli("rekey")
    assert code == 0
    assert "перешифровано 1, уже текущим 3, не открылись 0" in out
    assert await resolved(committed) == stale


PAIRS = [["DE", "de"], ["US", "en"]]


async def test_a1882_set_writes_the_list_from_the_input(
    folk: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    master_file: masterkeys.MasterFile,
    redis_url: str,
) -> None:
    """A1882: `set audit_locales` подпроцессом, пары JSON потоком ввода — код 0, «было 0 пар,
    стало 2»; автор записи — «консоль», в чтении `changed_by` — «консоль»; повтор — «без
    изменений», версия та же, записи журнала нет."""
    env = environment(master_file.path)
    feed = json.dumps([["de", "DE"], ["US", "en"]])
    results = [await asyncio.to_thread(piped, env, feed) for _ in range(2)]
    word = "Страны и языки аудита"
    said = f"{word}: было 0 пар, стало 2 — прибыло 2, убыло 0; версия 1{NL}"
    assert results == [(0, said, ""), (0, f"{word}: без изменений; версия 1{NL}", "")]
    assert await versions() == [("audit_locales", 1, PAIRS)]
    details = {"from": 0, "to": 1, "added": PAIRS, "removed": []}
    assert await journal() == [("консоль", "setting_changed", "setting:audit_locales", details)]
    async with entrytools.running() as http:
        shown = (await Api(http, folk).settings())["audit_locales"]
    assert (shown["value"], shown["changed_by"]) == (PAIRS, "консоль")


def piped(env: dict[str, str], given: str) -> tuple[int, str, str]:
    """`set audit_locales` подпроцессом со значением в потоке ввода."""
    done = subprocess.run(
        [sys.executable, "-m", MODULE, "set", "audit_locales"],
        env=env,
        input=given,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    return done.returncode, done.stdout, done.stderr


async def test_a1882_set_shows_a_number_and_repairs_a_bad_one(cli: Call, steps: list[str]) -> None:
    """A1882, «Устройство»: число — «было → стало»; негодное в базе — «было негодное»: команда
    чинит и его. Порядок входа — журналы, крючки, проверка старта api."""
    first = await cli("set", "audits_parallel", given=" 5\n")
    await raw_version("audits_parallel", 2, 50)
    second = await cli("set", "audits_parallel", given="4")
    word = "Аудитов одновременно"
    assert first == (0, f"{word}: 3 → 5; версия 1{NL}", "")
    assert second == (0, f"{word}: было негодное → 4; версия 3{NL}", "")
    assert steps == ["журналы", "крючки", "старт api"] * 2
    details = [entry[3] for entry in await journal("setting_changed")]
    assert details == [
        {"from": 0, "to": 1, "was": 3, "now": 5},
        {"from": None, "to": 3, "was": None, "now": 4},
    ]


async def test_the_score_rule_is_written_by_the_command(cli: Call) -> None:
    """A1882, сосед: «Правило оценки» — объектом JSON из потока ввода; в журнале — правило до и
    после, повтор — без записи. Чужая форма — код 3 словами."""
    was, now = (
        {"weights": sample.score_weights, "middle_share": sample.score_middle_share}
        for sample in (THREE, params_sample.TWO)
    )
    first = await cli("set", "score_rule", given=json.dumps(now))
    again = await cli("set", "score_rule", given=json.dumps(now))
    wrong = await cli("set", "score_rule", given="[1]")
    word = "Правило оценки"
    assert first == (0, f"{word}: {was} → {now}; версия 1{NL}", "")
    assert again == (0, f"{word}: без изменений; версия 1{NL}", "")
    assert wrong == (3, "", f"{word} — {registry.RULE_NEED}{NL}")
    assert await versions() == [("score_rule", 1, now)]
    details = {"from": 0, "to": 1, "was": was, "now": now}
    assert await journal() == [("консоль", "setting_changed", "setting:score_rule", details)]


NOT_JSON = "значение — JSON из потока ввода: число, список пар или объект"
#: Отказы `set`: имя, ввод и слова в потоке ошибок.
REFUSED = {
    "number-11": ("audits_parallel", "11", "Аудитов одновременно — целое от 1 до 10"),
    "user-pause": ("user_pause", "true", "user_pause — меняется только своим маршрутом"),
    "unknown": ("nope", "1", "nope — такой настройки нет"),
    "not-json": ("audit_locales", "DE-de", NOT_JSON),
    "empty": ("audit_locales", "", NOT_JSON),
}


@pytest.mark.parametrize("case", list(REFUSED))
async def test_a1882_a_bad_name_or_value_is_code_3(cli: Call, case: str) -> None:
    """A1882: `audits_parallel` с 11, `user_pause`, `nope`, не JSON и пустой ввод — код 3 словами,
    версий и записей журнала не прибавилось."""
    name, given, text = REFUSED[case]
    assert await cli("set", name, given=given) == (3, "", text + NL)
    assert (await versions(), await journal()) == ([], [])


@pytest.mark.parametrize("argv", [[], ["set"], ["rekey", "now"], ["drop"]])
async def test_the_parser_refuses_with_code_2_before_the_work(
    cli: Call, steps: list[str], argv: list[str]
) -> None:
    """Коды «Устройства»: без команды, `set` без имени, лишнее слово и чужая команда — отказ
    разбора, код 2, раньше журналов и проверки старта."""
    code, out, _ = await cli(*argv)
    assert (code, out, steps) == (2, "", [])


async def test_a_failure_is_code_1_with_its_kind_only(
    cli: Call, committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Коды «Устройства»: сбой внутри записи — код 1, тип без текста: в тексте бывают значения;
    настройка прежняя. Нет файла мастер-ключа у `rekey` — тоже сбой, а не «нечего делать»."""

    async def fails(*args: object, **kwargs: object) -> None:
        raise RuntimeError("подмена: значение")

    monkeypatch.setattr(changes, "overwrite_setting", fails)
    code, out, err = await cli("set", "audits_parallel", given="4")
    assert (code, out, err) == (1, "", f"сбой RuntimeError — проверьте и повторите команду{NL}")
    assert await versions() == []
    monkeypatch.setenv("KEYS_MASTER_KEY_FILE", "/nonexistent/master.key")
    masterkeys.use(monkeypatch, Path("/nonexistent/master.key"))
    code, out, err = await cli("rekey")
    assert (code, out) == (1, "")
    assert err.startswith("сбой ")


async def test_the_command_is_named_in_the_base_as_the_service(
    cli: Call, committed: AsyncEngine
) -> None:
    """Соединение команды в `pg_stat_activity` — под именем процесса api: дежурный видит, кто держит
    замок правок."""

    async def work(session: AsyncSession) -> tuple[int, list[str]]:
        return 0, [str((await session.execute(text("SHOW application_name"))).scalar_one())]

    assert await command.committed(work) == (0, ["ai-geo-audit:api"])
