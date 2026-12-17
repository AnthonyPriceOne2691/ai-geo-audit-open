"""Живые `env-init`, `put-secret` и `last` (6а-2, срез 4 и T5; A182, A183): скрипт шага джобы
`stack` грузится по пути. Без машины CI и без root — отказ словами до любой записи; файл владельца
— ровно имена «задаёт владелец» блока «сервер»; шаг стоит в джобе после оракула; `last` судится
по подставному ответу. Сам прогон — только в CI."""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml
from deploy_fakes import ROOT, tool

SCRIPT = ROOT / "scripts" / "deploy_live.py"
WORKFLOW = ROOT / ".github" / "workflows" / "quality.yml"
#: Строка шага: переменная машины CI и вид события — отказы `up` только на запросе (6в-1, T4).
STEP = "sudo --preserve-env=GITHUB_ACTIONS,GITHUB_EVENT_NAME python3 scripts/deploy_live.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("deploy_live", SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(f"скрипт живых прогонов не загружается: {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def no_copy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ModuleType:
    """Скрипт, у которого копия клона — красное: отказ обязан прийти раньше записи. Корни сервера
    — во временном каталоге, их ещё нет: тест не зависит от корней машины, где идёт."""
    live = load()

    def copy(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("запись до проверки машины")

    monkeypatch.setattr(live.shutil, "copytree", copy)
    monkeypatch.setattr(live, "SERVICE", tmp_path / "srv" / "ai-geo-audit")
    monkeypatch.setattr(live, "ETC", tmp_path / "etc" / "ai-geo-audit")
    return live


def tree(root: Path) -> list[str]:
    """Всё, что лежит под корнем, — и висячие ссылки: «ничего не записано» сверяется по нему."""
    return sorted(str(path.relative_to(root)) for path in root.rglob("*"))


@pytest.mark.parametrize("ci", [None, "false"], ids=["нет-переменной", "false"])
def test_a182_live_run_refuses_outside_ci(
    no_copy: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    ci: str | None,
) -> None:
    """A182: не на машине джобы CI — отказ с кодом 2 и словами: скрипт пишет в `/srv` и `/etc`;
    машина CI — только `GITHUB_ACTIONS=true`, не любое значение (мелочь приёмки среза 4). Root
    подставлен: отказ даёт сама эта защита. На диске ничего не появилось."""
    if ci is None:
        monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    else:
        monkeypatch.setenv("GITHUB_ACTIONS", ci)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    before = tree(tmp_path)
    assert no_copy.main() == 2
    assert "отказ: только на машине джобы CI" in capsys.readouterr().err
    assert tree(tmp_path) == before


def test_a182_live_run_refuses_without_root(
    no_copy: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A182: на машине CI, но не от root — отказ с кодом 2: `env-init` ставит владельцев файлов."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr(os, "geteuid", lambda: 1001)
    assert no_copy.main() == 2
    assert "отказ: нужен root — шаг джобы под sudo" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("root", "kind"),
    [("SERVICE", "каталог"), ("ETC", "каталог"), ("SERVICE", "ссылка"), ("ETC", "ссылка")],
)
def test_a182_live_run_refuses_on_a_machine_with_server_roots(
    no_copy: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    root: str,
    kind: str,
) -> None:
    """A182, находка 3 приёмки среза 4: на машине CI от root, но корень сервиса или свой `/etc`
    уже есть — каждый отдельно, каталогом или висячей ссылкой — отказ с кодом 2 «машина не
    чистая» до копии клона; ни один шаг не начат, на диске ничего не записано. На машине джобы
    корней не бывает: живой прогон эту защиту не проверит — только тест."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    path: Path = getattr(no_copy, root)
    path.parent.mkdir(parents=True)
    if kind == "каталог":
        path.mkdir()
    else:
        path.symlink_to(tmp_path / "нет")
    before = tree(tmp_path)
    assert no_copy.main() == 2
    out = capsys.readouterr()
    assert "отказ: корни сервера уже есть — машина не чистая" in out.err
    assert out.out == ""
    assert tree(tmp_path) == before


def test_a182_live_owner_file_is_exactly_the_owner_names_of_the_sample() -> None:
    """A182: выдуманный файл владельца живого прогона — ровно имена «задаёт владелец» блока
    «сервер» образца: новое имя владельца без значения в нём — красное здесь, а не в CI."""
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    block = text.split("## задаёт владелец\n", 1)[1].split("## ", 1)[0]
    names = re.findall(r"(?m)^# ([A-Z][A-Z0-9_]*)=", block)
    assert list(load().OWNER) == names


#: Малый образец: три имени «создаёт скрипт» (комментарий внутри блока его не закрывает), два —
#: «задаёт владелец», одно — «пишет выкат»; строка без `#` закрывает блок, имя за ней — не в нём.
SMALL = (
    "APP_ENV=dev\n"
    "# OUTSIDE_BEFORE=1\n"
    "## создаёт скрипт\n"
    "# DB_PASSWORD=CHANGE_ME\n"
    "# JWT_SECRET=CHANGE_ME\n"
    "# адрес несёт пароль своей пары\n"
    "# API_DATABASE_URL=CHANGE_ME\n"
    "## задаёт владелец\n"
    "# SITE_DOMAIN=CHANGE_ME\n"
    "# WEB_PORT=CHANGE_ME\n"
    "## пишет выкат\n"
    "# BACKEND_IMAGE=\n"
    "LOG_LEVEL=info\n"
    "# OUTSIDE_AFTER=1\n"
)
SMALL_NAMES = [
    "DB_PASSWORD",
    "JWT_SECRET",
    "API_DATABASE_URL",
    "SITE_DOMAIN",
    "WEB_PORT",
    "BACKEND_IMAGE",
]
#: Вывод `env-init` выката: число «создано» и хвост строки — как печатает `deploy.py`.
MADE = "создано: {n}; мастер-ключ и каталог входящих есть\n"
TAIL = "файл 600 root, ключ 400 uid 10001, каталоги 700"
#: Значения файла сервера в тестах шага — метка, которой не должно быть в причине красного.
VALUE = "значение-метка"
Answer = Callable[..., ModuleType]


def deploy_block() -> dict[str, str]:
    """Блок «сервер» образца клона разбором самого выката: имя → пометка."""
    found = tool.server_block(tool.Files([ROOT]), tool.Paths(ROOT, ROOT, ROOT))
    return {name: mark for name, (mark, _) in found.items()}


@pytest.fixture
def env_init(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Answer:
    """Скрипт, у которого `deploy.py env-init` отвечает кодом и выводом, а файл сервера несёт
    заданные имена; образец — в корне сервиса, как после копии клона. Права и владельцы — те, что
    ждёт шаг: их ставит только root, и правка их не трогает. Вывод `None` — `env-init` не зовётся:
    красное обязано прийти раньше."""
    live = load()
    service, etc = tmp_path / "srv", tmp_path / "etc"
    service.mkdir()
    etc.mkdir()
    monkeypatch.setattr(live, "SERVICE", service)
    monkeypatch.setattr(live, "ETC", etc)
    owners = {service / ".env": (0o600, 0), etc / "master.key": (0o400, live.API_UID)}
    monkeypatch.setattr(live, "rights", lambda path: owners.get(path, (0o700, 0)))

    def answer(sample: str, names: list[str], out: str | None, code: int = 0) -> ModuleType:
        (service / ".env.example").write_text(sample, encoding="utf-8")
        rows = "".join(f"{name}={VALUE}\n" for name in names)
        (service / ".env").write_text(rows, encoding="utf-8")

        def deploy(*args: str) -> subprocess.CompletedProcess[str]:
            if out is None:
                raise AssertionError("env-init до сверки образца")
            return subprocess.CompletedProcess(["deploy.py", *args], code, out, "")

        monkeypatch.setattr(live, "deploy", deploy)
        return live

    return answer


def test_a182_live_env_init_counts_the_names_of_the_clone_sample(env_init: Answer) -> None:
    """A182, повтор прогона 49261087841: блок «сервер» образца клона вырос (имена владельца для
    параметров аудита и паузы обхода), `env-init` пишет его целиком — шаг зелёный, и итог несёт
    числа образца, а не литералы."""
    block = deploy_block()
    made = sum(mark == "создаёт скрипт" for mark in block.values())
    sample = (ROOT / ".env.example").read_text(encoding="utf-8")
    live = env_init(sample, list(block), MADE.format(n=made))
    assert live.step_env_init() == f"код 0, имён {len(block)}, создано {made}, {TAIL}"


def test_a182_live_env_init_follows_a_small_sample(env_init: Answer) -> None:
    """A182: числа шага — из образца: шесть имён и «создано: 3» — зелёное с ними в итоге."""
    live = env_init(SMALL, SMALL_NAMES, MADE.format(n=3))
    assert live.step_env_init() == f"код 0, имён 6, создано 3, {TAIL}"


@pytest.mark.parametrize(
    ("names", "out", "code", "why"),
    [
        (
            [*SMALL_NAMES[:4], *SMALL_NAMES[5:]],
            3,
            0,
            "имён 5, в образце 6; лишние: —; нет: WEB_PORT$",
        ),
        (
            [*SMALL_NAMES, "OUTSIDE_AFTER"],
            3,
            0,
            "имён 7, в образце 6; лишние: OUTSIDE_AFTER; нет: —$",
        ),
        ([*SMALL_NAMES, "WEB_PORT"], 3, 0, "имён 7, в образце 6; лишние: —; нет: —$"),
        (
            [*SMALL_NAMES[:4], "LOG_LEVEL", *SMALL_NAMES[5:]],
            3,
            0,
            "имён 6, в образце 6; лишние: LOG_LEVEL; нет: WEB_PORT$",
        ),
        (SMALL_NAMES, 31, 0, "env-init — код 0, создано 31, в образце 3$"),
        (SMALL_NAMES, 11, 0, "env-init — код 0, создано 11, в образце 3$"),
        (SMALL_NAMES, 3, 1, "env-init — код 1, создано 3, в образце 3$"),
    ],
    ids=["нет-имени", "лишнее-за-блоком", "повтор", "подмена", "31-за-3", "11-за-3", "код-1"],
)
def test_a182_live_env_init_red_names_only(
    env_init: Answer, names: list[str], out: int, code: int, why: str
) -> None:
    """A182: потерянное, лишнее (и имя за строкой, что закрыла блок), повторённое и подменённое
    имя, «создано» не числом образца (и «31» при 3 — целым числом, а не подстрокой), код 1 —
    красное; в причине — имена и числа, значений файла сервера нет."""
    live = env_init(SMALL, names, MADE.format(n=out), code)
    with pytest.raises(live.LiveError, match=why) as red:
        live.step_env_init()
    assert VALUE not in str(red.value)


@pytest.mark.parametrize(
    "sample",
    ["APP_ENV=dev\n# DB_PASSWORD=CHANGE_ME\n", "## создаёт скрипт\nAPP_ENV=dev\n# DB_PASSWORD=\n"],
    ids=["нет-пометки", "пустой-блок"],
)
def test_a182_live_env_init_empty_sample_block_is_red(env_init: Answer, sample: str) -> None:
    """A182: в образце нет блока «сервер» или он пуст — красное до `env-init`, а не «имён 0 из 0»
    на пустом файле сервера."""
    live = env_init(sample, [], None)
    with pytest.raises(live.LiveError, match=r"^в образце нет блока «сервер»$"):
        live.step_env_init()


def test_a182_live_sample_block_is_the_server_block_of_deploy() -> None:
    """A182: свой разбор шага и `server_block` выката на образце клона дают одни имена с одними
    пометками, а шаг выката не импортирует."""
    assert load().sample_block(ROOT / ".env.example") == deploy_block()
    assert "server_block" not in SCRIPT.read_text(encoding="utf-8")


def put_secret_live(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, said: Callable[[int], str]
) -> ModuleType:
    """Скрипт, у которого `deploy.py put-secret` вносит входящий файл в файл сервера, удаляет его и
    печатает `said` от числа его строк; корни сервера — во временном каталоге."""
    live = load()
    service, etc = tmp_path / "srv", tmp_path / "etc"
    (etc / "incoming").mkdir(parents=True)
    service.mkdir()
    monkeypatch.setattr(live, "SERVICE", service)
    monkeypatch.setattr(live, "ETC", etc)

    def put(*args: str) -> subprocess.CompletedProcess[str]:
        incoming = Path(args[1])
        rows = incoming.read_text(encoding="utf-8")
        incoming.unlink()
        (service / ".env").write_text(rows, encoding="utf-8")
        return subprocess.CompletedProcess(
            ["deploy.py", *args], 0, said(len(rows.splitlines())), ""
        )

    monkeypatch.setattr(live, "deploy", put)
    return live


@pytest.mark.parametrize(
    "owner",
    [None, {"SITE_DOMAIN": "example.test", "WEB_PORT": "18180"}],
    ids=["владелец-образца", "два-имени"],
)
def test_a182_live_put_secret_counts_the_owner_names(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, owner: dict[str, str] | None
) -> None:
    """A182, К6: итог `put-secret` — «внесено N» по числу имён файла владельца, тем же, что ждёт
    вывод выката, а не литералом; у файла владельца образца — все имена «задаёт владелец»."""
    live = put_secret_live(monkeypatch, tmp_path, "внесено: {}\n".format)
    if owner is not None:
        monkeypatch.setattr(live, "OWNER", owner)
    count = len(live.OWNER)
    named = [name for name, mark in deploy_block().items() if mark == live.MARKS[1]]
    assert count == (len(named) if owner is None else 2)
    assert live.step_put_secret() == f"код 0, внесено {count}, входящий удалён"


def test_a182_live_put_secret_said_count_is_a_whole_number(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A182, К6: «внесено: 20» при двух именах владельца — красное: число сверяется целым, а не
    подстрокой."""
    live = put_secret_live(monkeypatch, tmp_path, "внесено: {}0\n".format)
    monkeypatch.setattr(live, "OWNER", {"SITE_DOMAIN": "example.test", "WEB_PORT": "18180"})
    with pytest.raises(
        live.LiveError, match=r"^put-secret — код 0, внесено 20, в файле владельца 2$"
    ):
        live.step_put_secret()


def test_a182_live_step_runs_after_the_oracle_in_the_stack_job() -> None:
    """A182, план «Исполнение рисковых путей»: шаг живых прогонов — в джобе `stack`, после
    оракула, последним, под sudo с переменной машины CI; между ними — только стенд службы browser
    (К7) и его установка: стенд убирает стек живого подъёма до этого шага."""
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["stack"]["steps"]
    runs = [step.get("run", "") for step in steps]
    oracle = runs.index("python3 scripts/stack_oracle.py")
    assert runs[-1] == STEP and runs.index(STEP) > oracle


def test_a183_live_steps_in_order_last_after_the_moves() -> None:
    """A182, A183: шаги живого прогона по порядку; `last` — после хода: поздний журнал — второго
    `env-init`, его `last` и обязан показать (имя журнала до микросекунд, находка T5)."""
    assert [title for title, _ in load().STEPS] == [
        "A182 env-init на чистых корнях",
        "A182 put-secret файла владельца",
        "A182 второй env-init",
        "A183 дерево сервиса чистое",
        "A182 compose принимает файл сервера",
        "A183 last после хода",
    ]


#: Ответ `last` после хода: поздний журнал — второго `env-init`, отказ. В цифрах времени имени
#: журнала стоит «18180» — порт из файла сервера: число из одних цифр не ищется.
LAST = (
    "журнал 20261126T121818018000Z-env-init.log: строк 2, показано 2\n"
    "2026-11-26T12:18:18Z env-init: начало\n"
    "2026-11-26T12:18:18Z итог: отказ — файл окружения уже есть — значения не пересоздаются\n"
    "выката нет\n"
)
#: Файл сервера живого прогона — выдуманные значения; образ ещё пуст (его пишет выкат).
SERVER = {
    "JWT_SECRET": "c" * 64,
    "SITE_DOMAIN": "example.test",
    "WEB_PORT": "18180",
    "BACKEND_IMAGE": "",
}


@pytest.fixture
def last_of(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., ModuleType]:
    """Скрипт, у которого `deploy.py last` отвечает заданным кодом, выводом и ошибкой; файл
    сервера — во временном каталоге."""
    live = load()
    monkeypatch.setattr(live, "SERVICE", tmp_path)
    rows = "".join(f"{name}={value}\n" for name, value in SERVER.items())
    (tmp_path / ".env").write_text(rows, encoding="utf-8")

    def answer(code: int, out: str, err: str = "") -> ModuleType:
        done = subprocess.CompletedProcess(["deploy.py", "last"], code, out, err)
        monkeypatch.setattr(live, "deploy", lambda *_args: done)
        return live

    return answer


def test_a183_live_last_shows_the_latest_journal_without_values(last_of) -> None:
    """A183: `last` настоящим процессом после хода — код 0, поздний журнал целиком, «выката нет»,
    ни одного значения файла сервера в выводе."""
    live = last_of(0, LAST)
    assert live.step_last() == "код 0, журнал второго env-init: строк 2, выката нет, значений 0"


@pytest.mark.parametrize(
    ("code", "out", "err", "why"),
    [
        (1, LAST, "", "last — код 1"),
        (0, LAST.replace("-env-init.log", "-put-secret.log"), "", "не поздний журнал"),
        (0, LAST.replace("121818018000Z", "121818Z"), "", "не поздний журнал"),
        (0, LAST.replace("показано 2", "показано 1"), "", "не поздний журнал"),
        (0, "журналов хода нет\nвыката нет\n", "", "не поздний журнал"),
        (0, LAST.replace("выката нет", "идёт выкат: процесс 7 с 2026"), "", "«выката нет»"),
        (0, LAST.replace("начало", "c" * 64), "", "значения в выводе last: JWT_SECRET$"),
        (0, LAST, "домен example.test", "значения в выводе last: SITE_DOMAIN$"),
    ],
    ids=[
        "код",
        "не-поздний",
        "до-секунды",
        "не-целиком",
        "нет-журнала",
        "идёт-выкат",
        "секрет",
        "в-ошибке",
    ],
)
def test_a183_live_last_red(last_of, code: int, out: str, err: str, why: str) -> None:
    """A183: красное шага `last` — код, не поздний журнал или не целиком, нет «выката нет»,
    значение файла сервера в выводе или в ошибке; в причине — имя, не значение."""
    live = last_of(code, out, err)
    with pytest.raises(live.LiveError, match=why):
        live.step_last()


def test_a187_live_up_refusals_in_order() -> None:
    """6в-1, T4 (A187, строки 1–4): отказы `up` по порядку плана — вход, дерево, origin, реестр."""
    assert [title for title, _ in load().UP_STEPS] == [
        "A187 up: короткий SHA, нет дайджестов",
        "A187 up: HEAD не на SHA, правка в дереве",
        "A187 up: origin — адрес ssh",
        "A187 up: метки SHA нет в реестре",
    ]


@pytest.mark.parametrize(
    ("event", "ran"),
    [("pull_request", True), ("push", False), (None, False)],
    ids=["запрос", "push", "нет-переменной"],
)
def test_a187_live_up_refusals_only_on_a_pull_request(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    event: str | None,
    ran: bool,
) -> None:
    """Отказы `up` — только на запросе на слияние: на main после 6в-5 метка SHA опубликована, и
    случай «образа нет» там ломается; на main — строка пропуска с причиной, ход 6а-2 — как был."""
    live = load()
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    if event is None:
        monkeypatch.delenv("GITHUB_EVENT_NAME", raising=False)
    else:
        monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(live, "SERVICE", tmp_path / "srv" / "ai-geo-audit")
    monkeypatch.setattr(live, "ETC", tmp_path / "etc" / "ai-geo-audit")
    monkeypatch.setattr(live.shutil, "copytree", lambda *_args, **_kwargs: None)
    seen: list[str] = []
    monkeypatch.setattr(live, "STEPS", (("ход", lambda: seen.append("ход") or "ок"),))
    monkeypatch.setattr(live, "UP_STEPS", (("up", lambda: seen.append("up") or "ок"),))
    assert live.main() == 0
    assert seen == ["ход", "up"][: 1 + ran]
    out = capsys.readouterr().out
    assert ("отказы up — только на запросе на слияние" in out) is not ran
    assert f"итог: шагов {len(seen)}, красных 0" in out


REFUSAL = "вход: SHA — не 40 знаков hex строчными"
#: Ответ `up` на отказ — форма `deploy.py`: время UTC, перед итогом — две строки отказа.
UP_ROWS = (
    "up: начало",
    "прежнего выката нет",
    "отказ до изменений: стек и файл сервера не тронуты",
    f"итог: отказ — {REFUSAL}",
)


def up_out(rows: tuple[str, ...] = UP_ROWS) -> str:
    return "".join(f"2026-11-30T10:00:00Z {row}\n" for row in rows)


#: Второй годный ответ — у отказа, чьи слова зависят от чужой стороны (видимость пакета реестра).
OTHER = "образ backend: второй известный ответ"


@pytest.mark.parametrize(
    ("code", "out", "same", "why"),
    [
        (1, up_out(), True, None),
        (1, up_out((*UP_ROWS[:3], f"итог: отказ — {OTHER}")), True, None),
        (0, up_out(), True, "up — код 0, нужен 1"),
        (
            1,
            up_out((*UP_ROWS[:3], "итог: отказ — иное")),
            True,
            "отказ up — не тот: итог: отказ — иное",
        ),
        (1, up_out((UP_ROWS[0], UP_ROWS[1], UP_ROWS[3])), True, f"отказ up — не тот: {UP_ROWS[3]}"),
        (1, "", True, "отказ up — не тот: пусто"),
        (1, up_out(), False, "образы, контейнеры, сети или файл сервера тронуты"),
    ],
    ids=[
        "отказ",
        "второй-годный",
        "код-0",
        "не-та-строка",
        "без-не-тронуты",
        "пусто",
        "машина-тронута",
    ],
)
def test_a187_live_up_refusal_is_judged_whole(
    monkeypatch: pytest.MonkeyPatch, code: int, out: str, same: bool, why: str | None
) -> None:
    """Отказ `up` судится целиком: код 1; перед итогом — «прежнего выката нет» и «не тронуты»;
    итог — отказ одной из названных строк; образы, контейнеры, сети и файл сервера — как до."""
    live = load()
    shots = iter([("до",), ("до",) if same else ("после",)])
    monkeypatch.setattr(live, "machine", lambda: next(shots))
    done = subprocess.CompletedProcess(["up"], code, out, "")
    monkeypatch.setattr(live, "deploy", lambda *_args: done)
    if why is None:
        live.refused((REFUSAL, OTHER), "abc1234")
        return
    with pytest.raises(live.LiveError, match=re.escape(why)):
        live.refused((REFUSAL, OTHER), "abc1234")


#: Адрес origin копии в CI — вид `actions/checkout` (владелец выдуман).
ORIGIN = "https://github.com/Example-Owner/ai-geo-audit"


def fake_git(live: ModuleType, monkeypatch: pytest.MonkeyPatch, sha: str) -> list[str]:
    """Подставной `git` копии: HEAD — `sha`, origin — список из одного адреса, его меняет
    `remote set-url`."""
    origin = [ORIGIN]

    def git(*argv: str) -> subprocess.CompletedProcess[str]:
        if argv[:2] == ("remote", "set-url"):
            origin[0] = argv[3]
        out = origin[0] if argv[:2] == ("remote", "get-url") else sha
        return subprocess.CompletedProcess(list(argv), 0, out + "\n", "")

    monkeypatch.setattr(live, "git", git)
    return origin


def test_a187_live_up_steps_pass_the_plan_cases(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Случаи плана: короткий SHA без дайджестов; HEAD не на SHA; правка в дереве — лишний файл;
    origin — адрес ssh того же владельца; метки SHA нет в реестре — с SHA копии. Правку и origin
    шаг возвращает; правила хоста ради последнего случая ставит и снимает (A538)."""
    live = load()
    monkeypatch.setattr(live, "SERVICE", tmp_path)
    sha = "a" * 40
    origin = fake_git(live, monkeypatch, sha)
    calls: list[tuple[tuple[str, ...], tuple[str, ...], str, bool]] = []
    walls: list[tuple[int, tuple[str, ...]]] = []

    def deploy(*args: str) -> subprocess.CompletedProcess[str]:
        walls.append((len(calls), args))
        return subprocess.CompletedProcess(["deploy.py", *args], 0, "", "")

    monkeypatch.setattr(live, "deploy", deploy)

    def refused(said: tuple[str, ...], *args: str) -> None:
        calls.append((said, args, origin[0], (tmp_path / "live-stray.txt").exists()))

    monkeypatch.setattr(live, "refused", refused)
    for _title, step in live.UP_STEPS:
        step()
    assert walls == [(4, ("wall",)), (5, ("wall", "--off"))]
    no = "дайджест из итога публикации"
    ssh = "git@github.com:Example-Owner/ai-geo-audit.git"
    digests = "".join(f"; нет --{role}-digest — {no}" for role in tool.ROLES.values())
    assert calls == [
        (
            (f"{REFUSAL}{digests}",),
            ("abc1234",),
            ORIGIN,
            False,
        ),
        (
            (f"дерево не на SHA — сначала git checkout --detach {'f' * 40}",),
            ("f" * 40, *live.DIGESTS),
            ORIGIN,
            False,
        ),
        (
            ("в дереве правки: live-stray.txt — вернуть их и снова up",),
            (sha, *live.DIGESTS),
            ORIGIN,
            True,
        ),
        (
            ("адрес origin — не https://github.com/<владелец>/<имя>: адрес ssh",),
            (sha, *live.DIGESTS),
            ssh,
            False,
        ),
        (
            (
                "образ backend: метки SHA в реестре нет — повтор после публикации",
                "образ backend: нет в реестре или нет доступа — повтор после публикации",
            ),
            (sha, *live.DIGESTS),
            ORIGIN,
            False,
        ),
    ]
    assert origin == [ORIGIN] and not (tmp_path / "live-stray.txt").exists()


def test_a187_live_up_steps_take_their_changes_back_on_red(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Красный отказ не оставляет следа шага: лишний файл снят, origin возвращён."""
    live = load()
    monkeypatch.setattr(live, "SERVICE", tmp_path)
    origin = fake_git(live, monkeypatch, "a" * 40)

    def red(_said: tuple[str, ...], *_args: str) -> None:
        raise live.LiveError("отказ up — не тот")

    monkeypatch.setattr(live, "refused", red)
    for step in (live.step_up_tree, live.step_up_origin):
        with pytest.raises(live.LiveError):
            step()
    assert origin == [ORIGIN] and not (tmp_path / "live-stray.txt").exists()


def test_a187_live_machine_snapshot_and_git_of_the_copy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Снимок «как до» — образы, контейнеры и сети докера по Id, по порядку, и байты файла
    сервера; `git` — в каталоге копии сервиса (L88: тела помощников исполняются, не подменены;
    заметка третьей к T4)."""
    live = load()
    monkeypatch.setattr(live, "SERVICE", tmp_path)
    (tmp_path / ".env").write_bytes(b"SITE_DOMAIN=example.test\n")
    answers = {
        ("docker", "images", "-q", "--no-trunc"): "i2\ni1\n",
        ("docker", "ps", "-aq", "--no-trunc"): "c1\n",
        ("docker", "network", "ls", "-q", "--no-trunc"): "n2\nn1\n",
    }
    seen: list[tuple[str, ...]] = []

    def run(*argv: str, env: Any = None) -> subprocess.CompletedProcess[str]:
        seen.append(argv)
        return subprocess.CompletedProcess(list(argv), 0, answers.get(argv, "a" * 40 + "\n"), "")

    monkeypatch.setattr(live, "run", run)
    want = (["i1", "i2"], ["c1"], ["n1", "n2"], b"SITE_DOMAIN=example.test\n")
    assert live.machine() == want
    assert live.head() == "a" * 40
    assert seen == [*answers, ("git", "-C", str(tmp_path), "rev-parse", "HEAD")]


def test_a187_live_tree_step_red_when_the_tree_moved(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """После отказов HEAD на чужом SHA — красное «дерево переключено»: `up` дерево не трогает, и
    шаг это сверяет; лишний файл снят и тогда."""
    live = load()
    monkeypatch.setattr(live, "SERVICE", tmp_path)
    fake_git(live, monkeypatch, "f" * 40)
    monkeypatch.setattr(live, "refused", lambda _said, *_args: None)
    with pytest.raises(live.LiveError, match="дерево переключено"):
        live.step_up_tree()
    assert not (tmp_path / "live-stray.txt").exists()


def test_the_live_overlay_check_gives_every_image_of_the_deploy() -> None:
    """Проверка наложения живым шагом задаёт образы так, как их пишет выкат: каждое имя `IMAGES`
    `deploy.py`, путь — `…-<роль>`, ссылка — по дайджесту. Без образа `browser` боевое наложение
    (`${BROWSER_IMAGE:?…}`) отказывает, и шаг краснеет только на раннере."""
    live = load()
    assert list(live.IMAGES) == list(tool.IMAGES)
    for name, role in tool.ROLES.items():
        assert re.fullmatch(rf"[a-z0-9./-]+-{role}@sha256:[0-9a-f]{{64}}", live.IMAGES[name])


def test_the_live_up_digests_are_every_digest_flag_of_up() -> None:
    """Отказы `up` живого шага дают дайджест каждого образа выката: без флага роли `up`
    отказывает входом раньше того отказа, который шаг ждёт."""
    live = load()
    flags = live.DIGESTS[::2]
    assert list(flags) == [f"--{role}-digest" for role in tool.ROLES.values()]
    assert all(re.fullmatch(r"sha256:[0-9a-f]{64}", value) for value in live.DIGESTS[1::2])
