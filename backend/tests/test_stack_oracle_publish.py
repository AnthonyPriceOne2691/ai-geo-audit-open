"""Публикация из прогона оракула (6в-5; A180, первая и вторая строки) без Docker и сети: после
зелёного итога шагов, пока образы прогона живы, метки `<путь>:<SHA>` уходят в реестр; Id
сверяется до и после push, дайджест — из ответа реестра строкой итога джобы и выходом шага.
Красный шаг, не push в main, не машина CI — push нет. Модули `scripts/` лежат вне пакета."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import dbtools
import pytest
from deploy_fakes import tool

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
publish = importlib.import_module("stack_oracle_publish")
compose_mod = importlib.import_module("stack_oracle_compose")

SHA = "c" * 40
ORIGIN = "https://github.com/Owner-X/Repo-Y"
PATHS = ("ghcr.io/owner-x/repo-y-backend", "ghcr.io/owner-x/repo-y-web")
DIGESTS = {PATHS[0]: "sha256:" + "1" * 64, PATHS[1]: "sha256:" + "2" * 64}
INVENTED = "invented-secret-1234567890"
#: Окружение джобы публикации: машина CI, push в main, SHA события.
CI = {
    "GITHUB_ACTIONS": "true",
    "GITHUB_EVENT_NAME": "push",
    "GITHUB_REF": "refs/heads/main",
    "GITHUB_SHA": SHA,
    "ORACLE_PUBLISH": "1",
}


class Registry:
    """Подставной `docker` прогона: Id образов по имени, метка — тот же Id, push — дайджест
    реестра в `RepoDigests`; вызовы — в запись; маска — выдуманный секрет."""

    def __init__(self) -> None:
        self.ids = {"oracle-x-backend:oracle": "sha256:aaa", "oracle-x-web:oracle": "sha256:bbb"}
        self.calls: list[tuple[str, ...]] = []
        self.images: list[str] = []
        self.mask = [INVENTED]
        self.pushed: set[str] = set()
        self.fail_push = ""
        self.id_after: dict[str, str] = {}
        self.no_digest = False

    def masked(self, text: str) -> str:
        return text.replace(INVENTED, "***")

    def __call__(self, *args: str, limit: str = "run", check: bool = True) -> str:
        self.calls.append(args)
        if args[:2] == ("image", "tag"):
            self.ids[args[3]] = self.ids[args[2]]
            return ""
        if args[0] == "push":
            if self.fail_push:
                raise compose_mod.StepError(self.fail_push)
            self.pushed.add(args[1])
            self.ids[args[1]] = self.id_after.get(args[1], self.ids[args[1]])
            return ""
        name, fmt = args[-1], args[3]
        if fmt == "{{.Id}}":
            return self.ids[name] + "\n"
        path = name.rsplit(":", 1)[0]
        found = [f"{path}@{DIGESTS[path]}"] if name in self.pushed and not self.no_digest else []
        return json.dumps(found) + "\n"


@pytest.fixture
def job(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SimpleNamespace:
    """Джоба публикации: окружение CI, файлы итога и выхода шага, SHA и `origin` клона, ядро
    выката, строки оракула — в запись."""
    for name, value in CI.items():
        monkeypatch.setenv(name, value)
    summary, output = tmp_path / "summary.md", tmp_path / "output.txt"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(publish, "git", lambda *argv: SHA if argv[0] == "rev-parse" else ORIGIN)
    monkeypatch.setattr(publish, "load_core", lambda _run: tool)
    said: list[str] = []
    monkeypatch.setattr(publish, "say", said.append)
    docker = Registry()
    run = SimpleNamespace(docker=docker, image="oracle-x-backend:oracle", name="oracle-x")
    return SimpleNamespace(run=run, docker=docker, said=said, summary=summary, output=output)


def test_a180_green_run_pushes_exactly_the_checked_images(job: SimpleNamespace) -> None:
    """A180: после зелёного итога — у каждого образа прогона Id до, метка `<путь>:<SHA>`, push,
    Id после равен Id до, дайджест из ответа реестра; сборки нет; метки — в уборку прогона."""
    assert publish.publish(job.run, 0) == 0
    for source, path in zip(("oracle-x-backend:oracle", "oracle-x-web:oracle"), PATHS, strict=True):
        label = f"{path}:{SHA}"
        at = job.docker.calls.index(("image", "inspect", "--format", "{{.Id}}", source))
        assert job.docker.calls[at + 1 : at + 5] == [
            ("image", "tag", source, label),
            ("push", label),
            ("image", "inspect", "--format", "{{.Id}}", label),
            ("image", "inspect", "--format", "{{json .RepoDigests}}", label),
        ]
    assert not [c for c in job.docker.calls if "build" in c]
    assert job.docker.images == [f"{path}:{SHA}" for path in PATHS]


def test_a180_digests_go_to_job_summary_and_step_output(job: SimpleNamespace) -> None:
    """A180, вторая строка: дайджест каждого образа — строкой итога джобы `<путь>@<дайджест>` и
    выходом шага для репетиции по реестру; в журнале оракула — те же строки."""
    publish.publish(job.run, 0)
    lines = [
        f"{role}: {path}@{DIGESTS[path]}"
        for role, path in zip(("backend", "web"), PATHS, strict=True)
    ]
    summary = job.summary.read_text(encoding="utf-8")
    assert f"публикация {SHA}" in summary and all(f"`{line}`" in summary for line in lines)
    assert job.output.read_text(encoding="utf-8") == (
        f"backend_digest={DIGESTS[PATHS[0]]}\nweb_digest={DIGESTS[PATHS[1]]}\n"
    )
    assert job.said == [f"публикация — ок: {line}" for line in lines]


def test_a180_without_flag_nothing_is_pushed(
    job: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без `ORACLE_PUBLISH=1` — прогон как прежде: итог шагов не меняется, docker не зовётся."""
    monkeypatch.delenv("ORACLE_PUBLISH")
    assert publish.publish(job.run, 0) == 0
    assert publish.publish(job.run, 3) == 3
    assert job.docker.calls == [] and job.said == []


def test_a180_red_step_means_no_push(job: SimpleNamespace) -> None:
    """A180: красный шаг оракула — push нет, итог — число красных."""
    assert publish.publish(job.run, 2) == 2
    assert job.docker.calls == []
    assert job.said == ["публикация: нет — красных шагов 2"]


@pytest.mark.parametrize(
    ("name", "value", "why"),
    [
        ("GITHUB_EVENT_NAME", "pull_request", "событие не push"),
        ("GITHUB_REF", "refs/heads/feature", "ветка не main"),
        ("GITHUB_ACTIONS", "false", "не машина CI"),
    ],
)
def test_a180_only_push_to_main_on_ci_publishes(
    job: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, name: str, value: str, why: str
) -> None:
    """A180: на запросе на слияние, на другой ветке и вне CI публикации нет — отказ кодом 1."""
    monkeypatch.setenv(name, value)
    assert publish.publish(job.run, 0) == 1
    assert job.docker.calls == []
    assert job.said == [f"публикация: отказ — {why}"]


def test_a180_other_id_after_push_is_red(job: SimpleNamespace) -> None:
    """A180: Id отправленного не равен Id проверенного — красное с меткой, дальше не идём."""
    job.docker.id_after[f"{PATHS[0]}:{SHA}"] = "sha256:other"
    assert publish.publish(job.run, 0) == 1
    assert job.said == [
        f"публикация — КРАСНОЕ: {PATHS[0]}:{SHA}: Id после push — не Id проверенного"
    ]
    assert ("push", f"{PATHS[1]}:{SHA}") not in job.docker.calls


def test_a180_sha_of_copy_must_be_the_event_sha(
    job: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Метка — SHA события: копия на другом коммите — красное до push."""
    monkeypatch.setenv("GITHUB_SHA", "d" * 40)
    assert publish.publish(job.run, 0) == 1
    assert job.said == ["публикация — КРАСНОЕ: SHA клона — не SHA события"]
    assert job.docker.calls == []


def test_a180_no_registry_digest_is_red(job: SimpleNamespace) -> None:
    """Дайджеста реестра у метки нет — красное: строки итога без дайджеста не бывает."""
    job.docker.no_digest = True
    assert publish.publish(job.run, 0) == 1
    assert job.said == [f"публикация — КРАСНОЕ: {PATHS[0]}:{SHA}: дайджеста реестра нет"]


def test_a180_push_failure_is_red_and_masked(job: SimpleNamespace) -> None:
    """Отказ push — красное причиной docker под маской выдуманных секретов прогона."""
    job.docker.fail_push = f"docker push — код 1: denied {INVENTED}"
    assert publish.publish(job.run, 0) == 1
    assert job.said == ["публикация — КРАСНОЕ: docker push — код 1: denied ***"]


def test_a180_bad_origin_is_red_before_push(
    job: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Адрес `origin` не вида GitHub — красное до push, адреса в строке нет."""
    monkeypatch.setattr(publish, "git", lambda *argv: SHA if argv[0] == "rev-parse" else "x:y")
    assert publish.publish(job.run, 0) == 1
    assert job.said[0].startswith("публикация — КРАСНОЕ: адрес origin клона: ")
    assert job.docker.calls == []
