"""Страж корня (A936–A939): один корень, как у основы, — в шаге CI и в хуке pre-push.

Репозитории временные, сети нет, автор — вымышленный владелец. Основа `main` с одним корнем
выложена в голый `origin`, ветка `own` — поверх неё; чужую историю со своим корнем и `mixed` —
`own` со слитой чужой историей — тест заводит сам. Шаг CI и хук — дословно из `quality.yml` и
`.pre-commit-config.yaml`; хук ставит pre-commit, выкладка — настоящий `git push`. Отказ
сверяется целиком: причина, число корней, совет — и ни одного хеша.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from test_ci_contract import HOOKS, QUALITY, ROOT, hook, load

GUARD = ROOT / "scripts" / "root_guard.py"
MIXED = "корней больше одного — история смешана"
FOREIGN = "корень не тот, что у основы — ветка из другой истории"
NO_BASE = "основы нет — сравнивать не с чем"
HINT = (
    "  пока такие ссылки в папке, ни один push из неё не пройдёт:"
    " удалите их или выкладывайте из новой папки\n"
)
OWNER = ["-c", "user.name=Example-Owner", "-c", "user.email=owner@invalid"]


def told(reason: str, name: str, found: int, base: str = "origin/main — 1") -> str:
    """Отказ стража по одной ссылке дословно: причина, корни ссылки и основы."""
    return f"страж корня: {reason}\n  корней: у {name} — {found}, у основы {base}\n"


def env(tmp_path: Path) -> dict[str, str]:
    """Без чужих `GIT_*`, `PRE_COMMIT_*` и `SKIP`; конфиги git машины не читаются; `python3` —
    интерпретатор тестов; хранилище pre-commit — во временном каталоге."""
    own = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("GIT_", "PRE_COMMIT_")) and k != "SKIP"
    }
    path = f"{Path(sys.executable).parent}{os.pathsep}{own.get('PATH', '')}"
    return {
        **own,
        "PATH": path,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "PRE_COMMIT_HOME": str(tmp_path / "pre-commit-home"),
        "PRE_COMMIT_COLOR": "never",
    }


def run(tmp_path: Path, cwd: Path, *command: str, **extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        env={**env(tmp_path), **extra},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def git(tmp_path: Path, cwd: Path, *args: str) -> str:
    done = run(tmp_path, cwd, "git", *OWNER, "-c", "commit.gpgsign=false", *args)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Основа выложена до стража (корень его не держит), потом — ветка `own`, страж и хук."""
    work = tmp_path / "work"
    work.mkdir()
    git(tmp_path, tmp_path, "init", "-q", "--bare", "origin.git")
    git(tmp_path, work, "init", "-q", "-b", "main")
    git(tmp_path, work, "remote", "add", "origin", str(tmp_path / "origin.git"))
    git(tmp_path, work, "commit", "-q", "--allow-empty", "-m", "корень")
    git(tmp_path, work, "commit", "-q", "--allow-empty", "-m", "основа")
    git(tmp_path, work, "push", "-q", "origin", "main")
    tree = git(tmp_path, work, "rev-parse", "main^{tree}")
    own = git(tmp_path, work, "commit-tree", tree, "-p", "main", "-m", "своя ветка")
    git(tmp_path, work, "update-ref", "refs/heads/own", own)
    (work / "scripts").mkdir()
    if GUARD.is_file():  # нет стража — тесты краснеют утверждениями, а не ошибкой копии (L170)
        shutil.copy(GUARD, work / "scripts" / "root_guard.py")
    found = hook(load(HOOKS), "root-guard")
    config = {"repos": [{"repo": "local", "hooks": [found] if found else []}]}
    text = yaml.safe_dump(config, allow_unicode=True)
    (work / ".pre-commit-config.yaml").write_text(text, encoding="utf-8")
    install = ("-m", "pre_commit", "install", "--hook-type", "pre-push")
    installed = run(tmp_path, work, sys.executable, *install)
    assert installed.returncode == 0, installed.stdout + installed.stderr
    return work


def old(tmp_path: Path, repo: Path, ref: str = "") -> str:
    """Чужая история — свой корень и коммит поверх; `ref` — ссылка на её вершину, если дан."""
    tree = git(tmp_path, repo, "rev-parse", "main^{tree}")
    root = git(tmp_path, repo, "commit-tree", tree, "-m", "старый корень")
    tip = git(tmp_path, repo, "commit-tree", tree, "-p", root, "-m", "старая история")
    if ref:
        git(tmp_path, repo, "update-ref", ref, tip)
    return tip


def mixed(tmp_path: Path, repo: Path) -> None:
    """Ветка `mixed` — `own` со слитой чужой историей, два корня; у чужой истории ссылки нет."""
    tree = git(tmp_path, repo, "rev-parse", "main^{tree}")
    tip = old(tmp_path, repo)
    merged = git(tmp_path, repo, "commit-tree", tree, "-p", "own", "-p", tip, "-m", "слита старая")
    git(tmp_path, repo, "update-ref", "refs/heads/mixed", merged)


def ci_step() -> str:
    """`run:` шага «Страж корня» джобы `gates` — один, как его держит договор CI."""
    steps = load(QUALITY)["jobs"]["gates"]["steps"]
    found = [str(step["run"]) for step in steps if step.get("name") == "Страж корня"]
    assert len(found) == 1, found
    return found[0]


@pytest.mark.parametrize(
    ("branch", "code", "out", "err"),
    [
        ("own", 0, "страж корня: корень один, как у основы origin/main\n", ""),
        ("mixed", 1, "", told(MIXED, "HEAD", 2)),
    ],
    ids=["A936-one-root", "A938-merged-old-history"],
)
def test_a936_a938_ci_step_on_the_merge_of_the_request(
    repo: Path, tmp_path: Path, branch: str, code: int, out: str, err: str
) -> None:
    """A936, A938: CI запроса проверяет слияние ветки с основой, `BASE` — `origin/main`."""
    mixed(tmp_path, repo)
    tree = git(tmp_path, repo, "rev-parse", "main^{tree}")
    merge = git(tmp_path, repo, "commit-tree", tree, "-p", "main", "-p", branch, "-m", "запрос")
    git(tmp_path, repo, "checkout", "-q", "--detach", merge)
    done = run(tmp_path, repo, "bash", "-eo", "pipefail", "-c", ci_step(), BASE="origin/main")
    assert (done.returncode, done.stdout, done.stderr) == (code, out, err)


def remote(tmp_path: Path) -> str:
    """Ссылки голого `origin` — что выложено."""
    return git(tmp_path, tmp_path, "--git-dir", "origin.git", "for-each-ref")


def refused(repo: Path, tmp_path: Path, said: str, *push: str) -> None:
    """Хук отказал до выкладки: вывод стража — абзац pre-commit, дословно `said`; на сервере
    ничего не поменялось."""
    before = remote(tmp_path)
    done = run(tmp_path, repo, "git", "push", *push)
    assert done.returncode != 0, done.stdout + done.stderr
    assert f"\n\n{said.strip()}\n\n" in done.stdout + done.stderr, done.stdout + done.stderr
    assert remote(tmp_path) == before


def test_a937_hook_refuses_a_branch_of_old_history_before_push(repo: Path, tmp_path: Path) -> None:
    """A937: у ветки с корнем, которого нет на сервере, pre-commit не даёт `PRE_COMMIT_TO_REF` —
    страж судит выкладываемую ветку по имени, а не HEAD."""
    old(tmp_path, repo, "refs/heads/old")
    refused(repo, tmp_path, told(FOREIGN, "refs/heads/old", 1) + HINT, "origin", "old")


def test_hook_refuses_merged_old_history_before_push(repo: Path, tmp_path: Path) -> None:
    mixed(tmp_path, repo)
    refused(repo, tmp_path, told(MIXED, "refs/heads/mixed", 2) + HINT, "origin", "mixed:main")


def test_a939_hook_without_origin_main_refuses_before_push(repo: Path, tmp_path: Path) -> None:
    """A939: основы нет — судить не с чем, и ссылки папки страж не перебирает."""
    git(tmp_path, repo, "update-ref", "-d", "refs/remotes/origin/main")
    said = told(NO_BASE, "refs/heads/own", 1, "origin/main — нет")
    refused(repo, tmp_path, said, "origin", "own")


@pytest.mark.parametrize(
    "push",
    [("origin", "own"), ("origin", "own", "old"), ("origin", "old", "own"), ("--all", "origin")],
    ids=["old-in-folder-holds-own", "own-first", "old-first", "all"],
)
def test_hook_judges_every_ref_of_the_folder(
    repo: Path, tmp_path: Path, push: tuple[str, ...]
) -> None:
    """pre-commit отдаёт хуку одну ветку push: без обхода ссылок папки `own` первой пронесла бы
    `old`. Ветка старой истории в папке держит и push одной `own` — так задумано."""
    old(tmp_path, repo, "refs/heads/old")
    refused(repo, tmp_path, told(FOREIGN, "refs/heads/old", 1) + HINT, *push)


def test_hook_judges_server_branches_of_the_folder(repo: Path, tmp_path: Path) -> None:
    """Ветка сервера — тоже ссылка папки: старый репозиторий, добавленный в папку и выбранный
    `fetch`, держит push своей ветки. `old/HEAD` ставится явно — так делает `fetch` git 2.48+, и
    отказ на любом git один: обе ссылки, совет — раз."""
    former = tmp_path / "former"
    former.mkdir()
    git(tmp_path, former, "init", "-q", "-b", "main")
    git(tmp_path, former, "commit", "-q", "--allow-empty", "-m", "старый корень")
    git(tmp_path, former, "commit", "-q", "--allow-empty", "-m", "старая история")
    git(tmp_path, repo, "remote", "add", "old", str(former))
    git(tmp_path, repo, "fetch", "-q", "old")
    git(tmp_path, repo, "remote", "set-head", "old", "main")
    said = [told(FOREIGN, f"refs/remotes/old/{name}", 1) for name in ("HEAD", "main")]
    refused(repo, tmp_path, "".join(said) + HINT, "origin", "own")


def test_hook_refuses_a_tag_of_old_history_pushed_with_tags(repo: Path, tmp_path: Path) -> None:
    tip = old(tmp_path, repo)
    git(tmp_path, repo, "tag", "-a", "-m", "старая метка", "old-tag", tip)
    refused(repo, tmp_path, told(FOREIGN, "refs/tags/old-tag", 1) + HINT, "--tags", "origin")


def test_hook_refuses_detached_old_history_without_the_folder_hint(
    repo: Path, tmp_path: Path
) -> None:
    """Чужая история без ссылки — у HEAD: отказ по HEAD, совета про ссылки папки нет."""
    git(tmp_path, repo, "checkout", "-q", "--detach", old(tmp_path, repo))
    refused(repo, tmp_path, told(FOREIGN, "HEAD", 1), "origin", "HEAD:refs/heads/x")


def test_hook_lets_own_history_through_past_a_tree_tag_and_a_stash(
    repo: Path, tmp_path: Path
) -> None:
    """Метку на дерево страж пропускает: она не на коммит. `refs/stash` он не судит: `stash -u`
    кладёт коммит без родителя — у тайника два корня."""
    git(tmp_path, repo, "update-ref", "refs/tags/tree", "main^{tree}")
    (repo / "probe.txt").write_text("проба\n", encoding="utf-8")
    git(tmp_path, repo, "stash", "push", "-q", "-u", "--", "probe.txt")
    assert len(git(tmp_path, repo, "rev-list", "--max-parents=0", "refs/stash").split()) == 2
    done = run(tmp_path, repo, "git", "push", "origin", "own")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "refs/heads/own" in remote(tmp_path)


@pytest.mark.parametrize(
    ("args", "code", "said"),
    [
        (
            ("--base", "mixed", "--head", "own", "--local-refs"),
            1,
            told(MIXED, "own", 1, "mixed — 2"),
        ),
        (
            ("--base", "main", "--head", "нет-такой"),
            2,
            "страж корня: проверяемого коммита нет — нет-такой\n",
        ),
    ],
    ids=["mixed-base-judges-only-the-head", "head-not-a-commit"],
)
def test_mixed_base_and_missing_head(
    repo: Path, tmp_path: Path, args: tuple[str, ...], code: int, said: str
) -> None:
    mixed(tmp_path, repo)
    done = run(tmp_path, repo, sys.executable, str(GUARD), *args)
    assert (done.returncode, done.stdout, done.stderr) == (code, "", said)
