"""Памятка подготовки сервера `deploy/README.md` (6а-3, срез 7): сказанное в ней — правда скрипта
выката. Команды — команды `deploy.py`, имена владельца — блока «сервер» образца, корни — ядра,
пороги ресурсов — `deploy.py check`; запуск — `python3 -I`, долгие команды — `tmux new -d`."""

from __future__ import annotations

import importlib
import inspect
import re
import shlex
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from deploy_fakes import ROOT, tool

sys.path.insert(0, str(ROOT / "scripts"))
memo = importlib.import_module("deploy_memo")

MEMO = ROOT / "deploy" / "README.md"
#: Строки файла сервера вокруг пары роли сервиса: их смена пароля не трогает.
OTHER = (
    "# файл сервера\nDB_PASSWORD=super-value-1234567890\n"
    "API_REDIS_URL=redis://:q-value-123456@redis:6379/0\n"
)
OLD = "app-value-1234567890"
PAIR = (
    f"POSTGRES_APP_PASSWORD={OLD}\n"
    f"API_DATABASE_URL=postgresql+asyncpg://audit_app:{OLD}@db:5432/audit\n"
    f"WORKER_DATABASE_URL=postgresql+asyncpg://audit_app:{OLD}@db:5432/audit\n"
)


def test_a185_memo_commands_are_the_script_commands() -> None:
    """A185: каждая команда скрипта — в памятке строкой запуска `python3 -I deploy/deploy.py`, и
    других там нет; долгие — под `tmux new -d`, ход — `last`."""
    text = MEMO.read_text(encoding="utf-8")
    assert set(re.findall(r"python3 -I deploy/deploy\.py ([a-z-]+)", text)) == set(tool.COMMANDS)
    assert "`tmux new -d`" in text and "`last`" in text


def test_a185_memo_owner_names_roots_and_floors_are_the_script_ones() -> None:
    """A185, A182: имена владельца — ровно «задаёт владелец» блока «сервер» образца, по порядку;
    пути таблицы — корни и файлы ядра, владелец и права — умолчания функции файлов и контекста;
    пороги памяти и места — те, что судит `deploy.py check`."""
    text = MEMO.read_text(encoding="utf-8")
    sample = (ROOT / ".env.example").read_text(encoding="utf-8")
    block = sample.split("## задаёт владелец\n", 1)[1].split("## ", 1)[0]
    owner = [line[2:].split("=", 1)[0] for line in block.splitlines() if line.startswith("# ")]
    assert ", ".join(f"`{name}`" for name in owner) in " ".join(text.split())
    paths = tool.Paths()
    roots = [paths.service, paths.env_file, paths.deploy_dir, paths.backups, paths.etc]
    roots += [paths.master_key, paths.incoming]
    rows = re.findall(r"^\| `([^`]+)` \| ([^|]+) \| ([^|]+) \|", text, re.MULTILINE)
    assert [row[0].rstrip("/") for row in rows] == [str(path) for path in roots]
    files = (tool.Files.write, tool.Files.mkdir)
    write, mkdir = (inspect.signature(f).parameters["mode"].default for f in files)
    root = {0: "root"}[tool.Context.__dataclass_fields__["owner"].default]
    want = {paths.env_file: (root, f"{write:o}")}
    want |= dict.fromkeys((paths.deploy_dir, paths.etc, paths.incoming), (root, f"{mkdir:o}"))
    assert {Path(row[0]): row[1:] for row in rows if Path(row[0]) in want} == want
    assert f"| `{paths.master_key}` | uid {tool.API_UID} | 400 |" in text
    floors = (tool.MEMORY_FLOOR, tool.DISK_FLOOR)
    assert all(f"не меньше {floor} ГБ" in text for floor in floors)


def test_memo_names_what_up_does_and_its_end_line() -> None:
    """6в-2а, срез 3; 6в-3: памятка говорит, что делает `up` этой версии, и строки его конца
    дословно — зелёную и красную сверку."""
    text = " ".join(MEMO.read_text(encoding="utf-8").split())
    assert "стек поднят, сверка — ок" in text and "стек поднят, сверка красная: " in text
    assert "сверки в этой версии нет" not in text
    assert "стек не поднимает" not in text


def joined(text: str) -> str:
    """Текст памятки со склеенными продолжениями строк `\\`."""
    return text.replace("\\\n", " ")


def test_memo_deploy_steps_and_their_commands_parse() -> None:
    """6в, срез 5: раздел выката — `git checkout --detach`, `up` под `tmux new -d`, `last`,
    `verify`; каждая строка `deploy.py` памятки — команда скрипта с его аргументами: флаги — из
    его таблицы аргументов, позиционных — столько, сколько у команды."""
    text = MEMO.read_text(encoding="utf-8")
    steps = text.split("## Выкат по шагам\n", 1)[1].split("\n## ", 1)[0]
    for needed in ("git checkout --detach <SHA>", "tmux new -d -s ai-geo-audit-up python3 -I"):
        assert needed in joined(steps)
    for name in ("up", "last", "verify"):
        assert f"python3 -I deploy/deploy.py {name}" in steps
    lines = re.findall(r"python3 -I deploy/deploy\.py ([^\n`']+)", joined(text))
    assert lines
    for line in lines:
        command, *rest = shlex.split(line.replace("<", "'<").replace(">", ">'"))
        if command.startswith("<"):
            continue
        assert command in tool.COMMANDS, line
        known = dict(tool.ARGUMENTS.get(command, ()))
        flags = [word for word in rest if word.startswith("--")]
        assert set(flags) <= set(known), line
        valued = sum(1 for f in flags if f not in tool.SWITCHES)
        positional = [a for a in known if not a.startswith("--")]
        assert len(rest) - len(flags) - valued == len(positional), line


def worker_labels(text: str) -> set[str]:
    """Метки, которыми команда отбирает контейнеры."""
    return set(re.findall(r"--filter label=([\w.=-]+)", text))


def test_a213_memo_exits_of_an_up_are_only_of_the_copies() -> None:
    """A213, К7: выходы копий при `up` отбираются теми же метками, что копии в блоке перезапуска, —
    разовый контейнер `up` с той же меткой сервиса в счёт не идёт; о втором сеансе до `up` говорит
    шаг выката: после `up` выходов уже не снять."""
    text = MEMO.read_text(encoding="utf-8")
    title = "Наблюдение после выката — копии worker"
    part = text.split(f"## {title}\n", 1)[1].split("\n## ", 1)[0]
    listed = worker_labels(memo.command(text, "observe-worker-exits"))
    assert worker_labels(part) == listed
    assert {"com.docker.compose.service=worker", "com.docker.compose.oneoff=False"} < listed
    assert "cat ~/worker-exits.txt" in part and "grep '^worker '" not in part
    steps = " ".join(text.split("## Выкат по шагам\n", 1)[1].split("\n## ", 1)[0].split())
    assert "до `up` во втором сеансе" in steps and f"раздел «{title}»" in steps


def password(tmp_path: Path, content: str) -> subprocess.CompletedProcess[str]:
    """Блок смены пароля памятки — как его запустит ведущая: тело here-doc на входе
    `python3 -I -`, каталог — корень сервиса с файлом сервера."""
    block = memo.command(MEMO.read_text(encoding="utf-8"), "password-app")
    body = block.split("<<'EOF'\n", 1)[1].split("\nEOF\n", 1)[0]
    env_file = tmp_path / ".env"
    env_file.write_text(content, encoding="utf-8")
    env_file.chmod(0o600)
    return subprocess.run(
        [sys.executable, "-I", "-"],
        input=body,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def test_a194_memo_password_block_swaps_the_pair_without_values(tmp_path: Path) -> None:
    """A194, вторая строка: блок памятки меняет пароль роли сервиса и оба адреса с ним — новый
    пароль 48 знаков hex, прочие строки побайтно прежние, права 600, временного файла нет;
    значений в выводе нет; затем — `check`."""
    done = password(tmp_path, OTHER + PAIR)
    assert done.returncode == 0, done.stderr
    assert done.stdout == "пара роли сервиса: пароль и адреса api и worker — новые\n"
    rows = (tmp_path / ".env").read_text(encoding="utf-8").splitlines(keepends=True)
    assert "".join(rows[:3]) == OTHER
    new = rows[3].removeprefix("POSTGRES_APP_PASSWORD=").strip()
    assert re.fullmatch(r"[0-9a-f]{48}", new)
    assert rows[4:] == [row.replace(OLD, new) for row in PAIR.splitlines(keepends=True)[1:]]
    assert OLD not in "".join(rows) and new not in done.stdout + done.stderr
    assert stat.S_IMODE((tmp_path / ".env").stat().st_mode) == 0o600
    assert sorted(p.name for p in tmp_path.iterdir()) == [".env"]
    block = memo.command(MEMO.read_text(encoding="utf-8"), "password-app")
    assert block.rstrip().endswith("python3 -I deploy/deploy.py check")


@pytest.mark.parametrize(
    "content",
    [
        OTHER,
        OTHER + PAIR.replace(f"audit_app:{OLD}@", "audit_app:other-value-123456@", 1),
        OTHER + PAIR + f"WORKER_DATABASE_URL=postgresql://x:{OLD}{OLD}@db/audit\n",
    ],
    ids=["нет пары", "адрес без пароля", "пароль в адресе дважды"],
)
def test_a194_memo_password_block_refuses_and_keeps_file(tmp_path: Path, content: str) -> None:
    """Пары нет или пароль в адресе не ровно раз — отказ словами, файл побайтно прежний."""
    done = password(tmp_path, content)
    assert done.returncode == 1
    assert "пары роли сервиса нет — пароль в адресе не ровно раз; файл прежний" in done.stderr
    assert (tmp_path / ".env").read_text(encoding="utf-8") == content
    assert OLD not in done.stdout + done.stderr


def test_memo_restore_recipe_is_owner_word_copy_wipe_load() -> None:
    """6в, срез 5: рецепт восстановления — словом владельца; сначала копия нынешней базы той же
    командой, что у `up`; затем остановка api и worker, снос db и тома проекта, db на пустом томе,
    `pg_restore` с входа; `dc` — тем же набором файлов, что у скрипта; затем `up` того же SHA."""
    text = MEMO.read_text(encoding="utf-8")
    assert "## Восстановление копии — только словом владельца\n" in text
    steps = memo.recipe(text, {"копия": "/srv/ai-geo-audit-backups/predeploy/x"})
    assert [name for name, _ in steps] == [
        "restore-keep",
        "restore-stop",
        "restore-db",
        "restore-load",
    ]
    body = dict(steps)
    assert tool.DUMP_SH in body["restore-keep"]
    assert f"docker volume rm {tool.PROJECT}_db-data" in body["restore-stop"]
    assert "< /srv/ai-geo-audit-backups/predeploy/x/db.dump" in body["restore-load"]
    paths = tool.Paths()
    files = (
        "docker-compose.yml",
        "docker-compose.prod.yml",
        paths.copies.relative_to(paths.service),
    )
    head = " ".join(f"--file {name}" for name in files)
    compose = " ".join(joined(memo.command(text, "compose")).split())
    assert f"--project-name {tool.PROJECT} {head}" in compose
    assert "Затем `up` того же SHA" in " ".join(text.split())


def test_memo_restore_recipe_refuses_unfilled_placeholder() -> None:
    """Место в команде рецепта без значения — отказ разбора, а не команда с `<…>`."""
    with pytest.raises(memo.MemoError, match="не заполнено: <копия> в restore-load"):
        memo.recipe(MEMO.read_text(encoding="utf-8"), {})


def test_a199_to_a210_memo_proxy_steps_are_in_order_and_wait_for_the_owner() -> None:
    """Памятка прокси: пароль, сертификат, установка, пробы, затем снятие открытого текста — пробы с
    паролем идут, пока он на месте; откат — одной командой; на сервер — словом владельца и после
    зелёного стенда. Срок сертификата до тревог никто не сторожит: памятка велит сверять его раз в
    неделю и называет порог проб. Снятие открытого текста — своим блоком: вставленное вместе с
    установкой, оно стёрло бы пароль раньше, чем владелец его заберёт. Действия и флаги — скрипта
    выката."""
    text = MEMO.read_text(encoding="utf-8")
    part = text.split("## Прокси хоста\n", 1)[1].split("\n## ", 1)[0]
    run = re.findall(r"^python3 -I deploy/deploy\.py (.+)$", part, re.MULTILINE)
    steps = ["proxy password", "cert", "proxy install", "verify --proxy", "proxy forget-password"]
    assert run == [*steps, "proxy rollback"]
    blocks = [body for body in part.split("```")[1::2] if "proxy forget-password" in body]
    assert [body.count("deploy.py") for body in blocks] == [1]
    commands = importlib.import_module("proxy_commands")
    assert {row.split()[1] for row in run if row.startswith("proxy ")} == set(commands.ACTIONS)
    head = " ".join(part.split("```", 1)[0].split())
    assert "только словом владельца и после зелёного стенда прокси в джобе `stack`" in head
    days = importlib.import_module("proxy_probes").CERT_DAYS
    assert (
        f"раз в неделю: срок сертификата больше никто не сторожит, меньше {days} дней"
        in " ".join(part.split())
    )
    for flag in ("--replace", "--allow-directory-hooks", "--allow-shared-cli", "--account"):
        assert flag in part
