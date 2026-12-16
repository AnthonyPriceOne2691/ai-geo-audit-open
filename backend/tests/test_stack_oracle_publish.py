"""Публикация из прогона оракула (6в-5; A180, первая и вторая строки) без Docker и сети: после
зелёного итога шагов, пока образы прогона живы, метки `<путь>:<SHA>` уходят в реестр; Id
сверяется до и после push, дайджест — из ответа реестра строкой итога джобы и выходом шага.
Красный шаг, не push в main, не машина CI — push нет. Образов три (Ч4.7а3): список сверяется
целиком до первой отправки, сбой реестра повторяется с пределом (A1914–A1916, A1919). Образ
browser и его тесты — подставные, их судит `test_stack_oracle_browser.py`. Модули `scripts/` лежат
вне пакета."""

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
ROLES = ("backend", "web", "browser")
PATHS = tuple(f"ghcr.io/owner-x/repo-y-{role}" for role in ROLES)
SOURCES = tuple(f"oracle-x-{role}:oracle" for role in ROLES)
LABELS = tuple(f"{path}:{SHA}" for path in PATHS)
DIGESTS = {path: "sha256:" + str(n) * 64 for n, path in enumerate(PATHS, 1)}
#: Хвост красного отправки: что ушло до сбоя; дайджестов в итоге нет (A1916).
SENT = "; до сбоя отправлено: {}; дайджесты не объявлены"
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
        self.ids = {source: f"sha256:{n}{n}{n}" for n, source in enumerate(SOURCES)}
        self.calls: list[tuple[str, ...]] = []
        self.images: list[str] = []
        self.mask = [INVENTED]
        self.pushed: set[str] = set()
        self.fail_push = ""
        #: Сбоев push по меткам: столько первых попыток метки откажут, дальше — приняты.
        self.fails: dict[str, int] = {}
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
            if self.fails.get(args[1], 0):
                self.fails[args[1]] -= 1
                raise compose_mod.StepError("docker push — код 1: unknown blob")
            self.pushed.add(args[1])
            self.ids[args[1]] = self.id_after.get(args[1], self.ids[args[1]])
            return ""
        name, fmt = args[-1], args[3]
        if fmt == "{{.Id}}":
            if name not in self.ids:
                raise compose_mod.StepError(f"docker image — код 1: No such image: {name}")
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
    pauses: list[float] = []
    monkeypatch.setattr(publish, "sleep", pauses.append)
    monkeypatch.setattr(publish, "checked_browser", lambda _run: SOURCES[2])
    docker = Registry()
    run = SimpleNamespace(docker=docker, image="oracle-x-backend:oracle", name="oracle-x")
    files = SimpleNamespace(summary=summary, output=output)
    return SimpleNamespace(run=run, docker=docker, said=said, pauses=pauses, **vars(files))


def pushes(job: SimpleNamespace) -> list[str]:
    """Метки попыток push по порядку."""
    return [call[1] for call in job.docker.calls if call[0] == "push"]


def changes(job: SimpleNamespace) -> list[tuple[str, ...]]:
    """Вызовы docker вне чтения Id: у отказа до первой отправки их нет."""
    return [c for c in job.docker.calls if c[:3] != ("image", "inspect", "--format")]


def test_a180_a1915_green_run_pushes_exactly_the_checked_images(job: SimpleNamespace) -> None:
    """A180, A1915: после зелёного итога Id всех трёх образов прочитаны до первой отправки, затем у
    каждого — метка `<путь>:<SHA>`, push, Id после равен Id до, дайджест из ответа реестра; сборки
    нет; метки — в уборку прогона."""
    assert publish.publish(job.run, 0) == 0
    ids = [("image", "inspect", "--format", "{{.Id}}", source) for source in SOURCES]
    sent = [
        call
        for source, label in zip(SOURCES, LABELS, strict=True)
        for call in (
            ("image", "tag", source, label),
            ("push", label),
            ("image", "inspect", "--format", "{{.Id}}", label),
            ("image", "inspect", "--format", "{{json .RepoDigests}}", label),
        )
    ]
    assert job.docker.calls == ids + sent
    assert (job.docker.images, job.pauses) == (list(LABELS), [])


def test_a180_a1915_digests_go_to_job_summary_and_step_output(job: SimpleNamespace) -> None:
    """A180, вторая строка; A1915: дайджест каждого образа — строкой итога джобы `<путь>@<дайджест>`
    и выходом шага для репетиции по реестру; в журнале оракула — те же строки."""
    publish.publish(job.run, 0)
    lines = [f"{role}: {path}@{DIGESTS[path]}" for role, path in zip(ROLES, PATHS, strict=True)]
    summary = job.summary.read_text(encoding="utf-8")
    assert f"публикация {SHA}" in summary and all(f"`{line}`" in summary for line in lines)
    assert job.output.read_text(encoding="utf-8") == "".join(
        f"{role}_digest={DIGESTS[path]}\n" for role, path in zip(ROLES, PATHS, strict=True)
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
    why = f"{LABELS[0]}: Id после push — не Id проверенного"
    assert job.said == [f"публикация — КРАСНОЕ: {why}{SENT.format('ничего')}"]
    assert pushes(job) == [LABELS[0]]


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
    why = f"{LABELS[0]}: дайджеста реестра нет"
    assert job.said == [f"публикация — КРАСНОЕ: {why}{SENT.format('ничего')}"]


def test_a180_a1916_push_failure_is_red_and_masked(job: SimpleNamespace) -> None:
    """A180, A1916: реестр отказывает всегда — три попытки с паузой, красное причиной docker под
    маской выдуманных секретов прогона; до второго образа не дошли, дайджестов нет."""
    job.docker.fail_push = f"docker push — код 1: denied {INVENTED}"
    assert publish.publish(job.run, 0) == 1
    why = f"{LABELS[0]}: docker push — код 1: denied ***; попыток 3"
    again = f"публикация: {LABELS[0]} — попытка {{}} из 3 не удалась, повтор через 10 с"
    red = f"публикация — КРАСНОЕ: {why}{SENT.format('ничего')}"
    assert job.said == [again.format(1), again.format(2), red]
    assert (pushes(job), job.pauses) == ([LABELS[0]] * 3, [10.0, 10.0])
    assert not job.summary.exists() and not job.output.exists()


def test_a1916_one_failed_push_is_repeated_and_the_run_is_green(job: SimpleNamespace) -> None:
    """A1916: реестр отказал один раз — повтор той же метки, дальше как обычно, итог зелёный."""
    job.docker.fails = {LABELS[1]: 1}
    assert publish.publish(job.run, 0) == 0
    assert (pushes(job), job.pauses) == ([LABELS[0], LABELS[1], LABELS[1], LABELS[2]], [10.0])
    assert len(job.output.read_text(encoding="utf-8").splitlines()) == len(ROLES)


def test_a1916_red_on_the_last_image_names_the_sent_ones(job: SimpleNamespace) -> None:
    """A1916: третий образ не ушёл — красное называет ушедшие до него; ни строки итога джобы, ни
    выхода шага нет ни у одного: выкатить половину нечем."""
    job.docker.fails = {LABELS[2]: 3}
    assert publish.publish(job.run, 0) == 1
    why = f"{LABELS[2]}: docker push — код 1: unknown blob; попыток 3"
    assert job.said[-1] == f"публикация — КРАСНОЕ: {why}{SENT.format('backend, web')}"
    assert not job.summary.exists() and not job.output.exists()


def test_a1914_role_of_the_deploy_without_an_image_is_red_before_any_push(
    job: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1914: выкат ждёт образ, которого в списке публикации нет, — отказ с его именем: ни метки,
    ни push."""
    core = SimpleNamespace(IMAGES=(*tool.IMAGES, "EXTRA_IMAGE"), image_paths=tool.image_paths)
    monkeypatch.setattr(publish, "load_core", lambda _run: core)
    assert publish.publish(job.run, 0) == 1
    why = "выкат ждёт образ extra, в списке публикации его нет"
    assert job.said == [f"публикация — КРАСНОЕ: список образов: {why}; ничего не отправлено"]
    assert changes(job) == []


@pytest.mark.parametrize(
    "paths",
    [PATHS[:2], (*PATHS, "ghcr.io/owner-x/repo-y-extra"), (PATHS[0], PATHS[0], PATHS[2])],
    ids=["меньше", "больше", "повтор"],
)
def test_a1914_paths_not_one_per_image_are_red_before_any_push(
    job: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, paths: tuple[str, ...]
) -> None:
    """A1914: путей ядра не по одному на образ — отказ: ни метки, ни push. Прежний код в этом
    случае отправлял первые образы и падал на лишнем."""
    core = SimpleNamespace(IMAGES=tool.IMAGES, image_paths=lambda _url, _roles: paths)
    monkeypatch.setattr(publish, "load_core", lambda _run: core)
    assert publish.publish(job.run, 0) == 1
    why = "пути не по одному на образ backend, web, browser"
    assert job.said == [f"публикация — КРАСНОЕ: список образов: {why}; ничего не отправлено"]
    assert changes(job) == []


@pytest.mark.parametrize("at", range(len(ROLES)), ids=ROLES)
def test_a1914_image_not_on_the_machine_is_red_before_any_push(
    job: SimpleNamespace, at: int
) -> None:
    """A1914: образа прогона на машине нет — отказ с его именем, и прочие не отправлены."""
    del job.docker.ids[SOURCES[at]]
    assert publish.publish(job.run, 0) == 1
    why = f"образ {ROLES[at]}: docker image — код 1: No such image: {SOURCES[at]}"
    assert job.said == [f"публикация — КРАСНОЕ: список образов: {why}; ничего не отправлено"]
    assert changes(job) == []


def test_a1913_red_browser_image_means_no_push(
    job: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1913: образ browser не собрался или его тесты красные — docker публикации не зовётся."""

    def red(_run: object) -> str:
        raise compose_mod.StepError("образ browser: тесты Chromium красные")

    monkeypatch.setattr(publish, "checked_browser", red)
    assert publish.publish(job.run, 0) == 1
    assert job.said == ["публикация — КРАСНОЕ: образ browser: тесты Chromium красные"]
    assert job.docker.calls == []


def test_a1919_every_image_of_the_deploy_is_in_the_publication_list() -> None:
    """A1919: список образов выката (`IMAGES` в `deploy.py`) целиком есть в списке публикации —
    образ выката без публикации красит запрос на слияние, а не джобу на main после него."""
    needed = [name.removesuffix("_IMAGE").lower() for name in tool.IMAGES]
    assert [role for role in needed if role not in publish.ROLES] == []
    assert tool.image_paths(ORIGIN, publish.ROLES) == PATHS


def test_a180_bad_origin_is_red_before_push(
    job: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Адрес `origin` не вида GitHub — красное до push, адреса в строке нет."""
    monkeypatch.setattr(publish, "git", lambda *argv: SHA if argv[0] == "rev-parse" else "x:y")
    assert publish.publish(job.run, 0) == 1
    assert job.said[0].startswith("публикация — КРАСНОЕ: адрес origin клона: ")
    assert job.docker.calls == []
