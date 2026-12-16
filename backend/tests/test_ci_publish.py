"""Файл публикации `.github/workflows/publish.yml` (6в-5; A180, первая строка): разобранный YAML
судят правила, каждое — список нарушений словами; порча копии называет правило. Публикует одна
джоба, только на push в main: профиль seccomp образа browser → вход в реестр токеном прогона →
оракул с публикацией проверенных образов → репетиция по реестру на скачанных по дайджесту → выход
из реестра при любом исходе.
Пересборки и push мимо оракула нет, метка — SHA коммита, запись в реестр — только у этой джобы,
действия — по полному хешу, слов выката на сервер нет. Тесты читают файлы дерева и в сеть не
ходят."""

from __future__ import annotations

import re
from typing import Any

import envguard
import pytest
import test_ci_contract as contract
import yaml

PUBLISH = envguard.ROOT / ".github" / "workflows" / "publish.yml"
ORACLE = "python3 scripts/stack_oracle.py"
REHEARSAL = "scripts/registry_rehearsal.py"
#: Значения окружения репетиции: SHA коммита и дайджесты из выхода шага оракула.
REHEARSAL_ENV = {
    "PUBLISHED_SHA": "${{ github.sha }}",
    "BACKEND_DIGEST": "${{ steps.oracle.outputs.backend_digest }}",
    "WEB_DIGEST": "${{ steps.oracle.outputs.web_digest }}",
    "BROWSER_DIGEST": "${{ steps.oracle.outputs.browser_digest }}",
}
#: Профиль seccomp службы browser (A1912): команда — та же, что у джоб `quality.yml`.
PROFILE = 'bash deploy/browser/seccomp.sh "$RUNNER_TEMP/seccomp-source.json"'
#: Образ в реестр — только из оракула: сборка, метка и push в `run:` — мимо проверенного.
REBUILD = re.compile(r"\bdocker\s+(?:build|buildx|push|tag|image\s+(?:tag|push))\b|\s--build\b")
#: Слова выката на сервер.
SERVER = re.compile(r"\b(?:ssh|scp|rsync|known_hosts|ssh-agent)\b", re.IGNORECASE)
#: Выход из реестра — себе и root, как вход.
LOGOUT = ["docker logout ghcr.io", "sudo docker logout ghcr.io"]
#: Плавающая метка — словом целиком или после `:`.
FLOATING = re.compile(r"(?i)(?<![\w.-])(?:latest|edge|stable|nightly)(?![\w.-])|:main\b")


def trigger_problems(workflow: dict[Any, Any]) -> list[str]:
    """Только push в main: ни запроса на слияние, ни ручного запуска, ни других веток."""
    found = workflow.get(True) or workflow.get("on")
    if found != {"push": {"branches": ["main"]}}:
        return [f"триггер: {found!r}, а не только push в main"]
    return []


def permission_problems(workflow: dict[Any, Any]) -> list[str]:
    """Сверху — только чтение; одна джоба `publish` — чтение кода и запись пакетов; checkout не
    сохраняет токен."""
    problems = []
    if workflow.get("permissions") != {"contents": "read"}:
        problems.append(f"права токена: сверху {workflow.get('permissions')!r}")
    jobs = workflow.get("jobs") or {}
    if list(jobs) != ["publish"]:
        problems.append(f"джобы: {list(jobs)}, а не одна publish")
    for name, job in jobs.items():
        if job.get("permissions") != {"contents": "read", "packages": "write"}:
            problems.append(f"права токена: у джобы {name} {job.get('permissions')!r}")
    for _, _, step in contract.steps(workflow):
        checkout = "actions/checkout" in str(step.get("uses", ""))
        if checkout and step.get("with", {}).get("persist-credentials") is not False:
            problems.append("checkout: токен сохраняется — нужен persist-credentials: false")
    return problems


def order_problems(workflow: dict[Any, Any]) -> list[str]:
    """Оракул с публикацией — ровно один шаг; репетиция по реестру — после него, с SHA и
    дайджестами из его выхода; вход в реестр — до него, токен — окружением и `--password-stdin`."""
    found = contract.placed_steps(workflow)
    oracle = [n for n, (_, s) in enumerate(found) if str(s.get("run", "")).strip() == ORACLE]
    if len(oracle) != 1:
        return [f"оракул: шагов {len(oracle)}, а не один"]
    at, step = oracle[0], found[oracle[0]][1]
    problems = []
    if step.get("id") != "oracle" or step.get("env") != {"ORACLE_PUBLISH": "1"}:
        problems.append("оракул: нет id oracle или ORACLE_PUBLISH=1")
    later = [s for _, s in found[at + 1 :] if REHEARSAL in str(s.get("run", ""))]
    if len(later) != 1 or later[0].get("env") != REHEARSAL_ENV:
        problems.append("репетиция: не после оракула или метка — не github.sha и дайджесты оракула")
    login = [s for _, s in found[:at] if "docker login" in str(s.get("run", ""))]
    token = {"REGISTRY_TOKEN": "${{ github.token }}"}
    if len(login) != 1 or login[0].get("env") != token:
        problems.append("вход в реестр: не один шаг до оракула с токеном прогона окружением")
    elif str(login[0]["run"]).count("--password-stdin") != str(login[0]["run"]).count("login"):
        problems.append("вход в реестр: токен не через --password-stdin")
    return problems


def profile_problems(workflow: dict[Any, Any]) -> list[str]:
    """A1912: профиль seccomp собирает ровно один шаг и до оракула — без файла профиля образ
    browser не собирается."""
    found = [str(s.get("run", "")).strip() for _, s in contract.placed_steps(workflow)]
    if found.count(PROFILE) != 1:
        return [f"профиль seccomp: шагов {found.count(PROFILE)}, а не один"]
    if ORACLE in found and found.index(PROFILE) > found.index(ORACLE):
        return ["профиль seccomp: после оракула, а не до него"]
    return []


def logout_problems(workflow: dict[Any, Any]) -> list[str]:
    """Последний шаг — выход из реестра и себе, и root, при любом исходе: токен прогона не
    остаётся в конфиге клиента докера ни после зелёной джобы, ни после красной."""
    found = contract.placed_steps(workflow)
    last = found[-1][1] if found else {}
    lines = [line.strip() for line in str(last.get("run", "")).splitlines() if line.strip()]
    problems = []
    if lines != LOGOUT:
        problems.append("выход из реестра: последний шаг — не docker logout себе и root")
    elif last.get("if") != "always()":
        problems.append("выход из реестра: не при любом исходе — нужен if: always()")
    return problems


def text_problems(workflow: dict[Any, Any]) -> list[str]:
    """`run:` без сборки, метки и push мимо оракула и без слов выката на сервер; плавающих меток
    нет ни в одной строке вне триггера."""
    problems = [
        f"пересборка или push мимо оракула: {place}"
        for place, run in contract.runs(workflow)
        if REBUILD.search(run)
    ]
    problems += [
        f"выкат на сервер: {place}" for place, run in contract.runs(workflow) if SERVER.search(run)
    ]
    body = {key: value for key, value in workflow.items() if key not in (True, "on")}
    return problems + [
        f"плавающая метка: {place}"
        for place, value in contract.strings(body)
        if FLOATING.search(value)
    ]


def publish_check(text: str) -> list[str]:
    workflow = yaml.safe_load(text)
    return [
        *trigger_problems(workflow),
        *permission_problems(workflow),
        *order_problems(workflow),
        *profile_problems(workflow),
        *logout_problems(workflow),
        *text_problems(workflow),
        *contract.uses_problems(text, workflow),
        *contract.secret_problems(workflow),
        *contract.install_problems(workflow, contract.uv_version()),
    ]


def test_a180_publish_workflow_keeps_the_contract() -> None:
    """A180, первая строка: `publish.yml` держит все правила."""
    assert publish_check(PUBLISH.read_text(encoding="utf-8")) == []


def test_a1912_profile_command_is_the_one_of_the_quality_jobs() -> None:
    """A1912: команда профиля — слово в слово та, что у `quality.yml`: образ публикации и образ
    запроса собираются с одним профилем."""
    runs = [run.strip() for _, run in contract.runs(contract.load(contract.QUALITY))]
    assert {run for run in runs if "seccomp.sh" in run} == {PROFILE}


def test_a180_quality_never_publishes() -> None:
    """A180: на запросе на слияние публикации нет — у `quality.yml` нет ни `ORACLE_PUBLISH`, ни
    права записи пакетов."""
    text = contract.QUALITY.read_text(encoding="utf-8")
    assert "ORACLE_PUBLISH" not in text and "packages" not in text


@pytest.mark.parametrize("job", ["tests-shard", "tests"])
def test_a180_script_tests_run_on_the_server_python_minor(job: str) -> None:
    """A180, первая строка (правка 6а-2): тесты скрипта на минимальной версии Python — доли набора
    `tests-shard` и их сумма `tests` на миноре `requires-python`, он же версия сервера."""
    workflow = contract.load(contract.QUALITY)
    found = {
        str(step.get("with", {}).get("python-version"))
        for _, step in contract.placed_steps({"jobs": {job: workflow["jobs"][job]}})
        if "actions/setup-python" in str(step.get("uses", ""))
    }
    assert found == {contract.python_minor()} == {"3.12"}


#: Шаг выхода из реестра целиком — для порчи «выхода нет».
LOGOUT_STEP = (
    "      - name: Выход из реестра\n        if: always()\n        run: |\n"
    "          docker logout ghcr.io\n          sudo docker logout ghcr.io\n"
)
#: Шаг профиля целиком — для порч «профиля нет» и «профиль после оракула» (A1912).
PROFILE_STEP = f"      - name: Профиль seccomp службы browser (К6)\n        run: {PROFILE}\n"
PUBLISH_COPIES = [
    ("профиля нет", PROFILE_STEP, "", "профиль seccomp: шагов 0, а не один"),
    (
        "пересборка перед push",
        "      - name: Оракул стека",
        "      - run: docker build --tag x .\n      - name: Оракул стека",
        "пересборка или push мимо оракула: jobs/publish/steps/4/run",
    ),
    (
        "push мимо оракула",
        "      - name: Репетиция по реестру",
        "      - run: docker push ghcr.io/x/y\n      - name: Репетиция по реестру",
        "пересборка или push мимо оракула: jobs/publish/steps/5/run",
    ),
    (
        "публикация на запросе на слияние",
        "on:\n  push:",
        "on:\n  pull_request:\n  push:",
        "триггер",
    ),
    ("ручной запуск", "on:\n  push:", "on:\n  workflow_dispatch:\n  push:", "триггер"),
    (
        "метка main",
        "PUBLISHED_SHA: ${{ github.sha }}",
        "PUBLISHED_SHA: main",
        "репетиция: не после оракула или метка — не github.sha",
    ),
    (
        "плавающая метка",
        "PUBLISHED_SHA: ${{ github.sha }}",
        "PUBLISHED_SHA: latest",
        "плавающая метка: jobs/publish/steps/5/env/PUBLISHED_SHA",
    ),
    (
        "право записи у файла",
        "permissions:\n  contents: read\n\n",
        "permissions:\n  contents: read\n  packages: write\n\n",
        "права токена: сверху",
    ),
    (
        "действие по метке",
        "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
        "actions/checkout@v7",
        "не закреплено по коммиту: jobs/publish/steps/1/uses = actions/checkout@v7",
    ),
    (
        "токен из секретов",
        "REGISTRY_TOKEN: ${{ github.token }}",
        "REGISTRY_TOKEN: ${{ secrets.GITHUB_TOKEN }}",
        "секреты: jobs/publish/steps/3/env/REGISTRY_TOKEN",
    ),
    (
        "публикация без оракула",
        'ORACLE_PUBLISH: "1"',
        'ORACLE_PUBLISH: "0"',
        "оракул: нет id oracle или ORACLE_PUBLISH=1",
    ),
    (
        "выкат на сервер",
        "      - name: Репетиция по реестру",
        "      - run: ssh server true\n      - name: Репетиция по реестру",
        "выкат на сервер: jobs/publish/steps/5/run",
    ),
    (
        "выхода из реестра нет",
        LOGOUT_STEP,
        "",
        "выход из реестра: последний шаг — не docker logout себе и root",
    ),
    (
        "выход только себе",
        "          sudo docker logout ghcr.io\n",
        "",
        "выход из реестра: последний шаг — не docker logout себе и root",
    ),
    (
        "выход без always",
        "        if: always()\n",
        "",
        "выход из реестра: не при любом исходе — нужен if: always()",
    ),
]


@pytest.mark.parametrize(
    ("case", "old", "new", "named"), PUBLISH_COPIES, ids=[c[0] for c in PUBLISH_COPIES]
)
def test_a180_publish_copies_are_red_and_named(case: str, old: str, new: str, named: str) -> None:
    """A180, копии: порча `publish.yml` — красный, названо правило и место."""
    text = PUBLISH.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{case}: в publish.yml нет места порчи {old!r}"
    assert named in "\n".join(publish_check(text.replace(old, new)))


def test_a1912_profile_after_the_oracle_is_red() -> None:
    """A1912, копия: тот же шаг профиля, но после оракула, — красный: образ browser собирается в
    шаге оракула."""
    text = PUBLISH.read_text(encoding="utf-8")
    after = "      - name: Репетиция по реестру"
    assert (text.count(PROFILE_STEP), text.count(after)) == (1, 1)
    moved = text.replace(PROFILE_STEP, "").replace(after, PROFILE_STEP + after)
    assert "профиль seccomp: после оракула, а не до него" in publish_check(moved)
