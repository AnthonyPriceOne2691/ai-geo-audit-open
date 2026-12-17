"""Выкат службы `browser`: образ — как у backend и web, из файла сервера; пределы боевого
наложения и их сумма в проверке ресурсов; профили seccomp и AppArmor — из скачанного образа
созданным, но не запущенным контейнером, со сверкой отпечатка, до подъёма службы; первый ключ и
«готово» — тем же путём, что сброс; без ключа служба не стартует.

Машина — подставной исполнитель `deploy_fakes` с командами единицы сброса и профилей; профили в
образе — выдуманные байты, отпечатки выката подставлены их sha256. Без Docker и без сети.
"""

from __future__ import annotations

import copy
import hashlib
import os
import re
import stat
from collections.abc import Callable
from pathlib import Path
from typing import Any

import deploy_records as rec
import params_sample
import pytest
from browser_fakes import (
    APPARMOR,
    PS_REFUSED,
    SECCOMP,
    SERVICE,
    compose_tail,
    docker_verb,
    key_of,
    named,
    ready_key,
    reset_tool,
)
from deploy_fakes import (
    RESET,
    ROOT,
    compose_file,
    copies_tool,
    make_ctx,
    server_values,
    tool,
    tree_roles,
    wall_up,
    write_env,
)
from test_deploy_check import check, refused, short
from test_deploy_up import BACKEND, GOOD, PATH, WEB, rows, up
from test_stack_prod import prod
from test_stack_rules import drop, put, svc

from ai_geo_audit.ops import stack_browser
from ai_geo_audit.ops import stack_prod as prod_rules
from ai_geo_audit.ops import stack_rules as sr
from ai_geo_audit.render import config as render_config

#: Дайджест образа browser во входе `up` — выдуман, как у backend и web.
BROWSER = "sha256:" + "b0" * 32
#: Копии worker по ключу файла сервера `server_values` — условное число набора `ONE`.
COPIES = params_sample.ONE.parallel_default
#: Боевые правила, что судят и `browser`: лимиты, журнал и образ из файла сервера.
PROD_CODES = ("limits", "journald", "image-from-server")
#: Служба `browser` в верном слитом выводе с боевым наложением: числа пределов — условные, до проб.
BROWSER_PROD: dict[str, Any] = {
    "image": "${BROWSER_IMAGE:?образ браузера по дайджесту — пишет выкат}",
    "pull_policy": "never",
    "mem_limit": "1g",
    "cpus": 1.0,
    "pids_limit": 256,
    "logging": {"driver": "journald", "options": {"tag": "ai-geo-audit-browser"}},
}
#: Слово причины отказа на каждый случай порчи профиля.
WORDS = {
    "чужой-отпечаток": "отпечаток",
    "нет-файла": "нет",
    "parser-отказ": "не загружен",
    "не-загружен": "не загружен",
}


def good() -> tuple[str, ...]:
    """Вход `up` с дайджестом browser — флагом `--browser-digest`, как у backend и web."""
    assert "--browser-digest" in GOOD
    return GOOD


def digests() -> dict[str, str]:
    """Дайджесты входа `up` по ролям — в порядке строк образов файла сервера."""
    args = good()
    return {"backend": BACKEND, "web": WEB, "browser": args[args.index("--browser-digest") + 1]}


def browser_refs() -> set[str]:
    """Образ browser на машине: по метке SHA и по дайджесту."""
    return {f"{PATH}-{SERVICE}:{rec.SHA}", f"{PATH}-{SERVICE}@{digests()[SERVICE]}"}


def browser_ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Сервер перед первым выкатом со службой браузера: чужие проекты, файл сервера после
    `env-init` и `put-secret` со строкой `BROWSER_IMAGE`, реестр отдаёт три образа флагов; в
    образе browser — годные профили; том `render-state` — временный каталог, владелец «готово» —
    пользователь прогона вместо UID worker; опрос единицы сброса — без пауз."""
    made = make_ctx(tmp_path, monkeypatch)
    made.runner.become(rec.server_machine())
    for role, digest in digests().items():
        pinned = rec.repo_digests(f"{PATH}-{role}@{digest}")
        made.runner.images[f"{PATH}-{role}:{rec.SHA}"] = (0, pinned)
    write_env(made, server_values(BROWSER_IMAGE=""))
    tree_roles(made)
    wall_up(made)
    monkeypatch.setattr(tool.browser_up, "APPARMOR_SHA256", hashlib.sha256(APPARMOR).hexdigest())
    made.runner.files[tool.browser_up.APPARMOR_IN_IMAGE] = APPARMOR
    return made


def starts_browser(argv: tuple[str, ...]) -> bool:
    """Команда compose поднимает `browser`: `up`, `start`, `restart`, `create` с ним в списке или
    без списка — весь стек, если служба не под профилем compose или профиль назван;
    `run browser`."""
    tail = compose_tail(argv)
    if not tail:
        return False
    names = named(tail)
    if tail[0] == "run":
        return names[:1] == [SERVICE]
    if tail[0] not in ("up", "start", "restart", "create"):
        return False
    profiled = bool(compose_file("docker-compose.yml")["services"][SERVICE].get("profiles"))
    implicit = not names and (not profiled or "--profile" in argv[: len(argv) - len(tail)])
    return SERVICE in names or implicit


def browser_starts(ctx: Any) -> list[dict[str, str]]:
    """Окружения команд compose, что поднимают `browser`, по порядку."""
    return [env for argv, env in ctx.runner.calls if starts_browser(argv)]


def reason_of(log: str) -> str:
    """Причина отказа — итог журнала хода."""
    last = rows(log)[-1]
    assert last.startswith("итог: отказ — "), last
    return last.removeprefix("итог: отказ — ")


def stopped_before_browser(ctx: Any) -> None:
    """Выкат стоит до подъёма службы: `browser` не поднимался, «готово» нет, контейнер профилей
    снят."""
    assert browser_starts(ctx) == []
    assert not os.path.lexists(ctx.paths.render_state / reset_tool().READY)
    assert ctx.runner.made
    assert ctx.runner.alive == set()


def spoil_file(ctx: Any, inside: str, case: str) -> None:
    """Файл профиля в образе: чужой отпечаток — байт сверх годного; нет файла — пути нет."""
    if case == "чужой-отпечаток":
        ctx.runner.files[inside] += b"\n"
    elif case == "нет-файла":
        del ctx.runner.files[inside]


def with_browser() -> dict[str, Any]:
    """Верный слитый вывод с боевым наложением и годной службой `browser` наложения: поверх службы
    основного файла, если она там есть, — без сборки."""
    stack = prod()
    service = stack["services"].setdefault(SERVICE, {})
    service.pop("build", None)
    service |= copy.deepcopy(BROWSER_PROD)
    return stack


def browser_findings(config: dict[str, Any]) -> set[tuple[str, str | None]]:
    """Нарушения боевых правил у `browser`: код и переменная."""
    found = sr.check(config, prod=True)
    return {(v.code, v.variable) for v in found if v.service == SERVICE and v.code in PROD_CODES}


Spoil = Callable[[dict[str, Any]], None]


@pytest.mark.parametrize(
    "spoil",
    [
        drop(svc(SERVICE), "mem_limit"),
        put(svc(SERVICE), "mem_limit", "0"),
        put(svc(SERVICE), "mem_limit", ""),
        drop(svc(SERVICE), "cpus"),
    ],
    ids=["без-памяти", "память-0", "память-пусто", "без-cpus"],
)
def test_a1440_a_prod_overlay_without_browser_limits_is_a_finding(spoil: Spoil) -> None:
    """A1440: боевое наложение без `mem_limit` (и без `cpus`) у `browser` — находка правила
    пределов у `browser`; годная служба наложения — боевых находок у неё нет."""
    assert browser_findings(with_browser()) == set()
    config = with_browser()
    spoil(config)
    assert browser_findings(config) == {("limits", None)}


def test_the_prod_overlay_gives_browser_limits_journal_and_server_image() -> None:
    """Настоящее боевое наложение: у `browser` — `mem_limit`, `cpus` и `pids_limit` больше нуля,
    journald с меткой `ai-geo-audit-browser`, образ `${BROWSER_IMAGE:?…}` без скачивания и
    сборки."""
    over = compose_file("docker-compose.prod.yml")["services"][SERVICE]
    assert (copies_tool().limit_bytes(over["mem_limit"]) or 0) > 0
    assert float(over["cpus"]) > 0
    assert int(over["pids_limit"]) > 0
    assert over["logging"] == {"driver": "journald", "options": {"tag": "ai-geo-audit-browser"}}
    assert re.fullmatch(r"\$\{BROWSER_IMAGE:\?[^}]+\}", over["image"])
    assert (over["pull_policy"], over["build"]) == ("never", RESET)


def test_a1440_the_resource_check_counts_the_browser_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1440: предел `browser` из боевого наложения — в сумме пределов проверки ресурсов. Памяти
    ровно на сумму с ним и порог — «ок»; на килобайт меньше — отказ с числом: без предела службы
    в сумме та же машина прошла бы."""
    made = make_ctx(tmp_path, monkeypatch)
    made.runner.become(rec.server_machine())
    write_env(made, server_values(BROWSER_IMAGE=""))
    limit = compose_file("docker-compose.prod.yml")["services"][SERVICE]["mem_limit"]
    limits = {**rec.LIMITS, SERVICE: limit}
    made.runner.answers["docker compose"] = (0, rec.compose_config(limits=limits))
    sizes = {name: copies_tool().limit_bytes(size) or 0 for name, size in limits.items()}
    assert sizes[SERVICE] > 0
    assert tool.our_stack(made, COPIES)[2][SERVICE] == sizes[SERVICE]
    total = sum(size for name, size in sizes.items() if name != "worker")
    edge = (total + COPIES * sizes["worker"] + tool.MEMORY_FLOOR * tool.GB) >> 10
    made.runner.answers["cat"] = (0, rec.meminfo(edge))
    fine = f"ок — памяти после наших пределов {tool.MEMORY_FLOOR} ГБ"
    assert check(made)[1]["ресурсы"][0].startswith(fine)
    made.runner.answers["cat"] = (0, rec.meminfo(edge - 1))
    assert check(made)[1]["ресурсы"] == refused(short(tool.MEMORY_FLOOR - 1))


@pytest.mark.parametrize("case", ["чужой-отпечаток", "нет-файла"])
def test_a1440_a_foreign_or_missing_profile_stops_before_the_service(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """A1440: профиль seccomp в образе с чужим отпечатком или файла профиля в образе нет — выкат
    стоит до подъёма службы, причина словами; профиля на сервере нет, контейнер профилей снят."""
    made = browser_ctx(tmp_path, monkeypatch)
    spoil_file(made, tool.browser_up.SECCOMP_IN_IMAGE, case)
    code, log = up(made, *good())
    assert code == 1
    reason = reason_of(log)
    assert "seccomp" in reason and WORDS[case] in reason
    stopped_before_browser(made)
    assert not tool.browser_up.seccomp_path(made.paths).exists()


def test_a1440_the_profile_is_taken_without_start_or_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1440: файл профиля выкат берёт из скачанного образа командами `create`, `cp`, `rm` — без
    `start` и `run`: ни одна команда docker с образом browser или с созданным контейнером его не
    запускает, `compose run browser` нет; созданный снят; на сервере — ровно байты профиля."""
    made = browser_ctx(tmp_path, monkeypatch)
    up(made, *good())
    refs = browser_refs()
    handles = {word for name, made_id, _ref in made.runner.made for word in (name, made_id) if word}
    touching = []
    for argv, _env in made.runner.calls:
        tail = compose_tail(argv)
        verb, rest = docker_verb(argv)
        if tail and tail[0] == "run" and named(tail)[:1] == [SERVICE]:
            touching.append("compose run")
        elif verb not in (None, "pull", "image", "compose", "inspect"):
            words = {word.partition(":")[0] for word in rest} | set(rest)
            if words & (refs | handles):
                touching.append(verb)
    assert touching[:1] == ["create"]
    assert "cp" in touching and touching[-1] == "rm"
    assert set(touching) <= {"create", "cp", "rm"}
    assert made.runner.made
    assert {ref for _name, _id, ref in made.runner.made} <= refs
    assert made.runner.alive == set()
    assert tool.browser_up.seccomp_path(made.paths).read_bytes() == SECCOMP


def test_the_profiles_container_is_named_as_a_one_off_of_the_deploy() -> None:
    """Контейнер профилей — с приставкой разовых контейнеров выката: снятие по имени и уборка
    оставленного видят его своим."""
    assert tool.browser_up.PROFILES_NAME == tool.ONE_OFF + "profiles"


def test_the_compose_profile_path_is_where_the_deploy_puts_it() -> None:
    """Путь профиля seccomp в `security_opt` службы (правила стека) — тот, куда его кладёт выкат
    на сервере: от каталога сервиса, если путь относительный."""
    paths = tool.Paths()
    assert Path(paths.service, stack_browser.SECCOMP_PATH) == tool.browser_up.seccomp_path(paths)


@pytest.mark.parametrize("case", ["чужой-отпечаток", "нет-файла", "parser-отказ", "не-загружен"])
def test_a1440_a_foreign_or_unloaded_apparmor_profile_stops_before_the_service(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """A1440 (профиль AppArmor нужен): файл профиля в образе с чужим отпечатком, файла нет,
    `apparmor_parser` отказал или ядро профиль не взяло — выкат стоит до подъёма службы, причина
    словами; чужой и отсутствующий профиль не загружаются."""
    made = browser_ctx(tmp_path, monkeypatch)
    if case == "parser-отказ":
        made.runner.parser_code = 1
    elif case == "не-загружен":
        made.runner.loads = False
    else:
        spoil_file(made, tool.browser_up.APPARMOR_IN_IMAGE, case)
    code, log = up(made, *good())
    assert code == 1
    reason = reason_of(log)
    assert "AppArmor" in reason and WORDS[case] in reason
    stopped_before_browser(made)
    if case in ("чужой-отпечаток", "нет-файла"):
        assert not [argv for argv, _env in made.runner.calls if argv[0] == "apparmor_parser"]


def key_reference() -> None:
    """Ключ в основном файле compose — только ссылкой на окружение процесса compose: имя без
    значения или `${…}` без `:?` — обязательная переменная уронила бы все команды compose."""
    rr = reset_tool()
    assert rr.KEY_ENV == stack_browser.KEY_VAR
    raw = compose_file("docker-compose.yml")["services"][SERVICE].get("environment") or {}
    if isinstance(raw, list):
        assert rr.KEY_ENV in raw
        return
    value = raw[rr.KEY_ENV]
    assert value is None or re.fullmatch(rf"\$\{{{rr.KEY_ENV}(:?-)?\}}", str(value))


def test_the_key_has_one_name_in_the_service_the_stack_and_the_reset() -> None:
    """Ключ поколения — одно имя на три места: настройки службы, правило стека и сброс сервера.
    Переименование одного без других — красное здесь, а не на стенде."""
    assert render_config.KEY_ENV == stack_browser.KEY_VAR == reset_tool().KEY_ENV


@pytest.mark.parametrize("case", ["ключ-есть", "сброс-без-ключа"])
def test_a1440_browser_without_a_key_does_not_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """A1440: `browser` поднимает только путь сброса — с новым ключом в окружении процесса
    compose; ни одна команда выката не поднимает службу без ключа. Сброс ключа не дал (`ps`
    отказал) — выкат стоит, причина словами, «готово» нет; удачный выкат — «готово» с ключом
    последнего подъёма."""
    key_reference()
    made = browser_ctx(tmp_path, monkeypatch)
    if case == "сброс-без-ключа":
        made.runner.compose_ps = (1, "", PS_REFUSED)
    code, log = up(made, *good())
    starts = browser_starts(made)
    assert all(key_of(env) is not None for env in starts)
    ready = made.paths.render_state / reset_tool().READY
    if case == "ключ-есть":
        assert code == 0
        assert starts and ready_key(ready) == key_of(starts[-1])
        return
    assert code == 1
    assert starts == []
    assert not os.path.lexists(ready)
    reason = reason_of(log)
    assert SERVICE in reason and "ключ" in reason


def test_a_ready_that_can_not_be_taken_is_a_refusal_after_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Прежнее «готово» в томе не снять — `up` кончается своим отказом: причина словами, «сделано»
    с подъёмом `browser`, а не сбоем скрипта; службу без ключа не поднимают."""
    made = browser_ctx(tmp_path, monkeypatch)
    state = made.paths.render_state
    (state / reset_tool().READY / "inside").mkdir(parents=True)
    state.chmod(0o500)
    try:
        code, log = up(made, *good())
    finally:
        state.chmod(0o700)
    assert code == 1
    why = f"сброс: {reset_tool().READY} в томе не снят — Permission denied"
    assert reason_of(log) == f"{SERVICE} без ключа поколения не поднят — {why}"
    assert rows(log)[-2].endswith(f"; подъём {SERVICE} с ключом поколения")
    assert browser_starts(made) == []


@pytest.mark.parametrize(
    "spoil",
    [
        put(svc(SERVICE), "image", "ghcr.io/example-owner/ai-geo-audit-browser:latest"),
        put(svc(SERVICE), "image", "${BACKEND_IMAGE:?образ}"),
        put(svc(SERVICE), "image", "${BROWSER_IMAGE:-ai-geo-audit-browser:local}"),
        drop(svc(SERVICE), "pull_policy"),
        put(svc(SERVICE), "build", {"context": "/srv/copy"}),
    ],
    ids=["строкой", "чужая-переменная", "с-умолчанием", "скачивание", "сборка"],
)
def test_a1440_the_browser_image_comes_from_the_server_file(spoil: Spoil) -> None:
    """A1440: `browser` — в закрытом списке своих образов боя с переменной `BROWSER_IMAGE`; образ
    у `browser` в боевом наложении не `${BROWSER_IMAGE:?…}`, со скачиванием или сборкой — находка
    `image-from-server` у `browser`."""
    assert prod_rules.SERVER_IMAGES[SERVICE] == "BROWSER_IMAGE"
    assert browser_findings(with_browser()) == set()
    config = with_browser()
    spoil(config)
    assert browser_findings(config) == {("image-from-server", None)}


def test_the_deploy_writes_the_browser_image_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Строку `BROWSER_IMAGE` файла сервера пишет выкат: в образце она под «пишет выкат», в
    строках образов выката — третьей, после backend и web; ссылка — по дайджесту, прочие строки
    файла — прежние."""
    made = make_ctx(tmp_path, monkeypatch)
    values = server_values(BROWSER_IMAGE="")
    write_env(made, values)
    assert tool.server_block(made.files, made.paths)["BROWSER_IMAGE"][0] == tool.BY_DEPLOY
    assert tool.IMAGES == ("BACKEND_IMAGE", "WEB_IMAGE", "BROWSER_IMAGE")
    refs = [f"{PATH}-{role}@{digest}" for role, digest in digests().items()]
    tool.write_images(made, refs)
    written = tool.read_env(made.files, made.paths.env_file).values
    assert [written[name] for name in tool.IMAGES] == refs
    assert {k: v for k, v in written.items() if k not in tool.IMAGES} == {
        k: v for k, v in values.items() if k not in tool.IMAGES
    }


#: Единица сброса после подъёма browser (К8, К9): перечитка systemd, path unit — сразу включена,
#: затем проверка; строка хода — за строкой browser.
UNIT = "ai-geo-audit-render-reset"
SYSTEMCTL = [
    ("systemctl", "daemon-reload"),
    ("systemctl", "enable", "--now", f"{UNIT}.path"),
    ("systemctl", "is-enabled", f"{UNIT}.path"),
    ("systemctl", "is-active", f"{UNIT}.path"),
]
UNIT_LINE = "единица сброса: файлы на месте, path unit включена и запущена"


def test_a1440_up_installs_and_enables_the_reset_unit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1440 (единица сброса включена): после подъёма browser выкат кладёт файлы единицы в каталог
    единиц systemd — тексты `reset_units` от корней сервера, 644; перечитывает systemd, включает
    path unit сразу и проверяет ответом systemd: включена и запущена."""
    made = browser_ctx(tmp_path, monkeypatch)
    code, log = up(made, *good())
    assert code == 0, log
    for name, text in tool.browser_up.reset_units(made.paths).items():
        path = made.paths.units / name
        assert path.read_text(encoding="utf-8") == text
        assert stat.S_IMODE(path.stat().st_mode) == 0o644
    asked = [argv for argv, _env in made.runner.calls if argv[0] == "systemctl"]
    assert [argv for argv in asked if "ai-geo-audit-wall" not in argv[-1]] == SYSTEMCTL
    found = rows(log)
    at = next(i for i, row in enumerate(found) if row.startswith(f"{SERVICE}: поднят"))
    assert found[at + 1] == UNIT_LINE
    assert (made.runner.enabled, made.runner.active) == ({f"{UNIT}.path"}, {f"{UNIT}.path"})


@pytest.mark.parametrize(
    ("verb", "answer", "why"),
    [
        ("daemon-reload", (1, "", "Failed (выдумано)\n"), "systemctl daemon-reload — код 1"),
        ("enable", (1, "", "Failed (выдумано)\n"), f"systemctl enable --now {UNIT}.path — код 1"),
        ("is-enabled", (1, "disabled\n", ""), "path unit не включена — disabled"),
        ("is-active", (3, "failed\n", ""), "path unit не запущена — failed"),
    ],
    ids=["перечитка", "включение", "не-включена", "не-запущена"],
)
def test_a1440_a_reset_unit_not_enabled_is_a_refusal_after_changes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    verb: str,
    answer: tuple[int, str, str],
    why: str,
) -> None:
    """A1440: единица сброса не перечитана, не включена или не запущена — отказ после изменений,
    причина словами с командой разбора; в «сделано» — подъём browser и единица."""
    made = browser_ctx(tmp_path, monkeypatch)
    made.runner.systemctl_answers[verb] = answer
    code, log = up(made, *good())
    assert code == 1
    assert reason_of(log) == f"единица сброса: {why}; разбор — systemctl status {UNIT}.path"
    done = rows(log)[-2]
    assert done.endswith(f"; подъём {SERVICE} с ключом поколения; единица сброса {UNIT}")


def test_the_server_memo_names_the_digests_the_profile_and_the_reset_unit() -> None:
    """Памятка сервера: команда `up` — с дайджестом каждого образа выката, по порядку; профиль
    seccomp и единица сброса — теми же именами, что ставит выкат."""
    memo = (ROOT / "deploy" / "README.md").read_text(encoding="utf-8")
    (command,) = re.findall(r"```sh\npython3 -I deploy/deploy\.py up ([^`]+)```", memo)
    assert re.findall(r"--([a-z]+)-digest <дайджест>", command) == list(tool.ROLES.values())
    assert f"`{stack_browser.SECCOMP_PATH}`" in memo
    assert f"`{UNIT}.path`" in memo
