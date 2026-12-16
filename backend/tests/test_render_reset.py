"""Сброс службы `browser` сервером после каждого аудита: единица `deploy/render_reset.py` берёт
старые контейнеры службы составом compose выката, новый ключ — только окружением процесса
compose, «готово» с ключом пишет в том worker, когда старых контейнеров нет и новая служба здорова;
в томе — только через дескрипторы, запрос — только наличие; запросы во время сброса сливаются в
один следующий.

Docker — подставной исполнитель `deploy_fakes` с командами единицы; том `render-state` — временный
каталог теста; единица грузится по пути файла. Без Docker и без сети.
"""

from __future__ import annotations

import base64
import json
import os
import re
import stat
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple

import deploy_records as rec
import pytest
from browser_fakes import (
    BROWSER,
    PROJECT,
    PS_REFUSED,
    SERVICE,
    ResetRunner,
    compose_tail,
    is_recreate,
    key_of,
    named,
    ready_key,
    reset_tool,
)
from deploy_fakes import (
    copies_written,
    make_ctx,
    server_values,
    tool,
    write_env,
)

#: Копий worker в наложении выката — условное число: наложение — третий файл compose.
COPIES = 2
#: Строки образов файла сервера после выката — ссылки по дайджесту выдуманы.
IMAGES_ON_SERVER = {
    "BACKEND_IMAGE": "ghcr.io/example-owner/ai-geo-audit-backend@sha256:" + "be" * 32,
    "WEB_IMAGE": "ghcr.io/example-owner/ai-geo-audit-web@sha256:" + "0e" * 32,
    "BROWSER_IMAGE": "ghcr.io/example-owner/ai-geo-audit-browser@sha256:" + "b0" * 32,
}


class Unit(NamedTuple):
    """Единица сброса в тесте: модуль, контекст скрипта выката, подставной Docker и том."""

    rr: ModuleType
    ctx: Any
    runner: ResetRunner
    state: Path


def unit_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lines: list[str] | None = None
) -> Unit:
    """Сервер после выката: чужие проекты, живой `browser` прежнего поколения, файл сервера со
    строками образов и наложение копий worker записаны; том `render-state` — каталог 700; владелец
    «готово» — пользователь прогона вместо UID worker; опрос единицы — без пауз."""
    ctx = make_ctx(tmp_path, monkeypatch)
    machine = [*rec.server_machine(), rec.inspect_line(BROWSER, PROJECT)]
    ctx.runner.become(machine if lines is None else lines)
    write_env(ctx, server_values(**IMAGES_ON_SERVER))
    copies_written(ctx, COPIES)
    return Unit(reset_tool(), ctx, ctx.runner, ctx.paths.render_state)


@pytest.fixture
def unit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Unit:
    return unit_on(tmp_path, monkeypatch)


def request(made: Unit) -> None:
    """Запрос сброса в томе — пустой файл: единица судит только его наличие."""
    (made.state / made.rr.REQUEST).touch()


def serve(made: Unit, state: Path | None = None) -> int:
    """Один запуск единицы, как его даёт path unit: код выхода."""
    code: int = made.rr.serve(made.ctx, made.state if state is None else state)
    return code


def serve_until_quiet(made: Unit, limit: int = 5) -> list[int]:
    """Запуски единицы, пока в томе есть запрос, — как path unit, что снова видит файл."""
    codes = []
    for _ in range(limit):
        codes.append(serve(made))
        if not os.path.lexists(made.state / made.rr.REQUEST):
            return codes
    raise AssertionError(f"запрос остаётся после {limit} запусков единицы")


def recreates(ctx: Any) -> list[dict[str, str]]:
    """Окружения пересозданий службы по порядку."""
    return [env for argv, env in ctx.runner.calls if is_recreate(argv)]


def logs(ctx: Any) -> str:
    """Журналы хода выката `.deploy/`."""
    return "".join(p.read_text(encoding="utf-8") for p in ctx.paths.deploy_dir.glob("*.log"))


def test_a1501_compose_commands_share_the_deploy_project_and_files(unit: Unit) -> None:
    """A1501: команды compose единицы — с тем же именем проекта и теми же файлами, что у выката:
    голова каждой — `compose_head` скрипта выката, с наложением копий worker третьим файлом,
    образы в окружении — строки файла сервера; `ps` берёт все контейнеры службы, и остановленные
    (`-a`); пересоздаётся только `browser`."""
    request(unit)
    assert serve(unit) == 0
    head = tool.compose_head(unit.ctx)
    assert head[2:4] == ("--project-name", tool.PROJECT)
    assert str(unit.ctx.paths.copies) in head
    composes = [argv for argv, _env in unit.runner.calls if argv[:2] == ("docker", "compose")]
    assert composes
    assert all(argv[: len(head)] == head for argv in composes)
    composed = [
        {name: env.get(name) for name in IMAGES_ON_SERVER}
        for argv, env in unit.runner.calls
        if argv[:2] == ("docker", "compose") and "--no-interpolate" not in argv
    ]
    assert composed and all(images == IMAGES_ON_SERVER for images in composed)
    tails = [compose_tail(argv) or () for argv in composes]
    ps = [tail for tail in tails if tail[:1] == ("ps",)]
    assert ps and all({"-a", "--all"} & set(tail) for tail in ps)
    ups = [tail for tail in tails if tail[:1] == ("up",)]
    assert len(ups) == 1 and named(ups[0]) == [SERVICE]


@pytest.mark.parametrize("case", ["ps-отказал", "ps-пуст-при-живом"])
def test_a1501_no_ready_when_ps_fails_or_misses_a_live_container(unit: Unit, case: str) -> None:
    """A1501: `ps` отказал или пуст, а контейнер `browser` по меткам compose жив, — «готово» нет,
    пересоздания нет, причина — в журнале единицы, код не 0."""
    if case == "ps-отказал":
        unit.runner.compose_ps = (1, "", PS_REFUSED)
    else:
        unit.runner.compose_ps = (0, "", "")
    request(unit)
    assert serve(unit) != 0
    assert not os.path.lexists(unit.state / unit.rr.READY)
    assert unit.runner.keys == []
    said = unit.ctx.out.getvalue()
    assert "ps" in said and SERVICE in said


def test_an_empty_ps_without_a_live_container_is_a_first_generation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Пустой `ps` без контейнера службы по меткам — первое поколение (первый выкат): сброс идёт,
    «готово» с ключом пересоздания есть."""
    made = unit_on(tmp_path, monkeypatch, rec.server_machine())
    request(made)
    assert serve(made) == 0
    assert ready_key(made.state / made.rr.READY) == bytes.fromhex(made.runner.keys[-1])


def key_forms(key: bytes) -> tuple[str, ...]:
    """Ключ во всех видах, в каких его можно напечатать."""
    return (key.hex(), key.hex().upper(), base64.b64encode(key).decode("ascii"), repr(key))


@pytest.mark.parametrize("entry", ["единица", "выкат"])
def test_a1501_the_key_is_nowhere_in_logs_output_or_args(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    entry: str,
) -> None:
    """A1501: ключа нет ни в журнале единицы (её вывод и потоки процесса), ни в выводе и журнале
    хода выката, ни в аргументах команд; он есть только в окружении процесса compose у
    пересоздания и в «готово» тома — иначе проверка пуста."""
    if entry == "единица":
        made = unit_on(tmp_path, monkeypatch)
        request(made)
        assert serve(made) == 0
        ctx, ready = made.ctx, made.state / made.rr.READY
    else:
        from test_deploy_browser import browser_ctx, good
        from test_deploy_up import up

        ctx = browser_ctx(tmp_path, monkeypatch)
        assert up(ctx, *good())[0] == 0
        ready = ctx.paths.render_state / reset_tool().READY
    key = ready_key(ready)
    raised = recreates(ctx)
    assert raised and key_of(raised[-1]) == key
    seen = ctx.out.getvalue() + logs(ctx) + "".join(capsys.readouterr())
    args = "\n".join(" ".join(argv) for argv, _env in ctx.runner.calls)
    for form in key_forms(key):
        assert form not in seen
        assert form not in args


def test_a1501_requests_during_a_reset_merge_into_one(unit: Unit) -> None:
    """A1501: пять запросов, пока идёт сброс, — один следующий сброс; после него единица берёт
    новый запрос. Ключи поколений разные, «готово» — ключ последнего."""

    def five_requests() -> None:
        if len(unit.runner.keys) == 1:
            for _ in range(5):
                request(unit)

    unit.runner.on_recreate = five_requests
    request(unit)
    assert set(serve_until_quiet(unit)) == {0}
    assert len(unit.runner.keys) == 2
    request(unit)
    assert set(serve_until_quiet(unit)) == {0}
    assert len(unit.runner.keys) == 3
    assert len(set(unit.runner.keys)) == 3
    assert ready_key(unit.state / unit.rr.READY) == bytes.fromhex(unit.runner.keys[-1])


def test_ready_is_the_new_key_for_the_worker_only(unit: Unit) -> None:
    """«Готово» — обычный файл с ключом пересоздания (16 байт `secrets.token_bytes`, hex),
    владелец — worker, прав группы и прочих нет; в томе после сброса — только «готово»: запрос
    снят, временного файла и подкаталогов нет."""
    request(unit)
    assert serve(unit) == 0
    ready = unit.state / unit.rr.READY
    info = ready.lstat()
    assert stat.S_ISREG(info.st_mode)
    assert (info.st_uid, info.st_gid) == unit.ctx.worker_owner
    assert stat.S_IMODE(info.st_mode) & 0o077 == 0
    assert ready_key(ready) == bytes.fromhex(unit.runner.keys[-1])
    assert sorted(os.listdir(unit.state)) == [unit.rr.READY]


def test_ready_waits_until_no_old_container_is_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """«Готово» — только когда `docker inspect` не находит ни одного старого Id: старые живут
    ещё два вызова `inspect`; остановленный, но не снятый контейнер службы — тоже старый Id."""
    stopped = rec.inspect_line(f"{PROJECT}-{SERVICE}-2", PROJECT, status="exited", health=None)
    machine = [*rec.server_machine(), rec.inspect_line(BROWSER, PROJECT), stopped]
    made = unit_on(tmp_path, monkeypatch, machine)
    made.runner.linger = 2
    request(made)
    assert serve(made) == 0
    assert json.loads(stopped)["id"] in made.runner.old
    assert not set(made.runner.old) & set(made.runner.lines)
    assert made.runner.ready_while_old == [False, False]
    assert os.path.lexists(made.state / made.rr.READY)


@pytest.mark.parametrize("case", ["up-отказал", "служба-нездорова", "старый-не-уходит"])
def test_no_ready_when_the_new_service_is_not_healthy_or_the_old_stays(
    unit: Unit, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """Пересоздание отказало, новая служба нездорова или старый контейнер не уходит за предел
    ожидания — «готово» нет, причина в журнале единицы, код не 0."""
    if case == "up-отказал":
        unit.runner.up_code = 1
    elif case == "служба-нездорова":
        unit.runner.healthy = False
    else:
        unit.runner.linger = 10**9
        monkeypatch.setattr(unit.rr, "WAIT_LIMIT", 0.2)
    request(unit)
    assert serve(unit) != 0
    assert not os.path.lexists(unit.state / unit.rr.READY)
    assert SERVICE in unit.ctx.out.getvalue()


#: Ответы `docker inspect`, по которым старый контейнер не ушёл: код 1 и пустой вывод — те же, что у
#: ушедшего; различают слова о каждом Id. Текст демона — выдуман по виду ответа docker.
NOT_GONE = {
    "нет-связи": (1, "", "Cannot connect to the Docker daemon (выдумано)\n"),
    "сказано-не-о-каждом": (1, "", "error: no such object: {}\nerror (выдумано)\n"),
    "молчит": (0, "", ""),
}


@pytest.mark.parametrize("case", NOT_GONE)
def test_a_docker_refusal_is_not_a_gone_container(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """Старый контейнер ушёл, только когда docker сказал «нет такого» о каждом старом Id; иной
    отказ — ожидание до предела и отказ: «готово» нет, причина — в журнале единицы, код не 0."""
    stopped = rec.inspect_line(f"{PROJECT}-{SERVICE}-2", PROJECT, status="exited", health=None)
    machine = [*rec.server_machine(), rec.inspect_line(BROWSER, PROJECT), stopped]
    made = unit_on(tmp_path, monkeypatch, machine)
    made.runner.inspect_answer = NOT_GONE[case]
    monkeypatch.setattr(made.rr, "WAIT_LIMIT", 0.05)
    request(made)
    assert serve(made) == 1
    assert not os.path.lexists(made.state / made.rr.READY)
    said = made.ctx.out.getvalue()
    assert f"уход старого контейнера {SERVICE} не подтверждён за 0.05 с" in said
    assert f"docker inspect — код {NOT_GONE[case][0]}" in said


def test_the_older_docker_wording_is_a_gone_container(unit: Unit) -> None:
    """Слова прежних версий docker — с прописных букв: тоже «нет такого»."""
    unit.runner.inspect_answer = (1, "", "Error: No such object: {}\n")
    request(unit)
    assert serve(unit) == 0
    assert ready_key(unit.state / unit.rr.READY) == bytes.fromhex(unit.runner.keys[-1])


def folder(path: Path) -> None:
    """Непустой каталог на месте файла тома: ни `unlink`, ни `rmdir` его не снимут."""
    path.mkdir()
    (path / "inside").write_bytes(b"x")


@pytest.mark.parametrize("place", ["запрос", "готово"])
def test_a_folder_in_place_of_a_file_is_moved_aside(unit: Unit, place: str) -> None:
    """Каталог на месте запроса или «готово» не снимается файлом: он переименован в том же томе в
    случайное имя, сброс идёт, «готово» — обычный файл с ключом; запрос снят — второй запуск
    единицы службу не пересоздаёт."""
    if place == "запрос":
        folder(unit.state / unit.rr.REQUEST)
    else:
        folder(unit.state / unit.rr.READY)
        request(unit)
    assert serve(unit) == 0
    ready = unit.state / unit.rr.READY
    assert ready.is_file() and ready_key(ready) == bytes.fromhex(unit.runner.keys[-1])
    (aside,) = set(os.listdir(unit.state)) - {unit.rr.READY}
    assert re.fullmatch(r"\.aside-[0-9a-f]{16}", aside)
    assert (unit.state / aside / "inside").read_bytes() == b"x"
    assert serve(unit) == 0
    assert len(unit.runner.keys) == 1


@pytest.fixture
def closed(unit: Unit) -> Iterator[Unit]:
    """Том, где ничего не снять и не переименовать: каталог тома — без права записи."""
    folder(unit.state / unit.rr.REQUEST)
    folder(unit.state / unit.rr.READY)
    unit.state.chmod(0o500)
    yield unit
    unit.state.chmod(0o700)


def test_what_can_not_be_taken_is_a_refusal_in_words(closed: Unit) -> None:
    """Имя в томе не снять и не переименовать — отказ словами с именем, службу не пересоздают; не
    трассировка."""
    assert serve(closed) == 1
    said = closed.ctx.out.getvalue()
    assert f"отказ — {closed.rr.REQUEST} в томе не снят — Permission denied" in said
    assert closed.runner.keys == []


@pytest.mark.parametrize("case", ["каталог-на-месте", "том-закрылся"])
def test_ready_that_can_not_be_written_is_a_refusal_in_words(unit: Unit, case: str) -> None:
    """«Готово» не записать — каталог встал на его место во время сброса или том закрылся: отказ
    словами, код 1, временного файла с ключом в томе нет."""
    ready = unit.state / unit.rr.READY
    unit.runner.on_recreate = (
        (lambda: folder(ready)) if case == "каталог-на-месте" else (lambda: unit.state.chmod(0o500))
    )
    request(unit)
    try:
        assert serve(unit) == 1
    finally:
        unit.state.chmod(0o700)
    assert "«готово» не" in unit.ctx.out.getvalue()
    assert not ready.is_file()
    assert not [name for name in os.listdir(unit.state) if name.startswith(unit.rr.TEMP_PREFIX)]


def look(path: Path) -> tuple[bytes, int, int, int]:
    """Файл вне тома: содержимое, владелец, группа и режим."""
    info = path.stat()
    return path.read_bytes(), info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)


@pytest.mark.parametrize("place", ["временный", "готово", "запрос", "каталог"])
def test_a1469_links_in_the_volume_do_not_lead_the_write_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    """A1469: в томе — ссылки на файл вне тома. На месте временного файла — «готово» нет, причина
    в журнале; на месте «готово» — ссылка заменена обычным файлом с ключом; на месте запроса —
    сброс идёт, ссылка снята; сам каталог тома — ссылка — отказ до записи, в каталоге, куда она
    ведёт, ничего нового. Файл вне тома не тронут: содержимое, владелец и режим прежние."""
    made = unit_on(tmp_path, monkeypatch)
    rr, state = made.rr, made.state
    outside = tmp_path / "outside"
    outside.mkdir()
    target = outside / "target"
    target.write_bytes(b"outside\n")
    target.chmod(0o640)
    if place == "временный":
        monkeypatch.setattr(rr, "temp_name", lambda: "fixed-temp")
        (state / "fixed-temp").symlink_to(target)
        request(made)
    elif place == "готово":
        (state / rr.READY).symlink_to(target)
        request(made)
    elif place == "запрос":
        (state / rr.REQUEST).symlink_to(target)
    else:
        (outside / rr.REQUEST).touch()
        state = tmp_path / "state-link"
        state.symlink_to(outside, target_is_directory=True)
    before, listed = look(target), sorted(os.listdir(outside))
    code = serve(made, state)
    assert look(target) == before
    assert sorted(os.listdir(outside)) == listed
    if place in ("временный", "каталог"):
        assert code != 0
        assert not os.path.lexists(made.state / rr.READY)
        assert made.ctx.out.getvalue()
        return
    assert code == 0
    ready = state / rr.READY
    assert stat.S_ISREG(ready.lstat().st_mode)
    assert ready_key(ready) == bytes.fromhex(made.runner.keys[-1])
    assert not os.path.lexists(state / rr.REQUEST)
