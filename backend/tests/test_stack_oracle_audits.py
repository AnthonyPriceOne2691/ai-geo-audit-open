"""Шаг оракула «вход, создание, список и карточка аудита через web» (Ч3.9б, Ч3.9в1) без Docker:
ответ пробы — подставной, у каждого расхождения — свой случай (L88). Модули `scripts/` лежат вне
пакета."""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import dbtools
import pytest

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
audits = importlib.import_module("stack_oracle_audits")
compose_mod = importlib.import_module("stack_oracle_compose")

LIMIT = int(compose_mod.AUDIT_PARAMS["AUDIT_PARALLEL_DEFAULT"])
CACHE = ["no-store"]
GOOD: dict[str, Any] = {
    "audit": 7,
    "login": [200, CACHE],
    "created": [[201, CACHE, 7], [201, CACHE, 7]],
    "taken": True,
    "list": [[200, CACHE], [200, CACHE]],
    "items": [7],
    "limit": LIMIT,
    "card": [200, 7, CACHE],
    "stranger": [404, "not-found"],
    "signed-out": [403, "signed-out"],
}


@pytest.fixture
def step(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., str]:
    """Шаг на копии с файлом пробы: `docker` отвечает `out`, `err` и `code`; журнал — `sent`."""
    monkeypatch.setattr(audits, "compose_base", lambda run: ["compose", "-p", "stack"])
    monkeypatch.setattr(audits, "stack_env", lambda run: {"ENV": "stack"})
    (tmp_path / "scripts").mkdir()
    (tmp_path / audits.PROBE).write_bytes(b"probe")

    def run(out: str, err: str = "", code: int = 0, sent: list[Any] | None = None) -> str:
        def result(*args: str, **kw: Any) -> subprocess.CompletedProcess[bytes]:
            (sent if sent is not None else []).append((args, kw))
            return subprocess.CompletedProcess(["docker"], code, out.encode(), err.encode())

        return str(audits.step_audits(SimpleNamespace(copy=tmp_path, docker=_docker(result))))

    return run


def _docker(result: Callable[..., Any]) -> SimpleNamespace:
    return SimpleNamespace(result=result)


def test_step_sends_the_probe_to_api_and_reads_the_last_line(step: Callable[..., str]) -> None:
    """Проба — на входе `python -` в контейнере api, без адреса и пропуска в строке команды; ответ
    — последняя строка вывода."""
    sent: list[Any] = []
    said = step("шум\n" + json.dumps(GOOD) + "\n", sent=sent)
    assert said == "аудит № 7: вход 200, создание и повтор 201, воркер взял; список, карточка 200"
    command = ("compose", "-p", "stack", "exec", "-T", "api", "python", "-")
    assert sent == [(command, {"env": {"ENV": "stack"}, "stdin": b"probe"})]


WRONG: dict[str, tuple[str, object]] = {
    "вход — 401": ("login", [401, CACHE]),
    "вход без no-store": ("login", [200, []]),
    "создание — 405": ("created", [[405, CACHE, None], [405, CACHE, None]]),
    "повтор завёл второй": ("created", [[201, CACHE, 7], [201, CACHE, 8]]),
    "повтор — «такой же»": ("created", [[201, CACHE, 7], [409, CACHE, None]]),
    "воркер не взял": ("taken", False),
    "список завершённых — 500": ("list", [[200, CACHE], [500, CACHE]]),
    "no-store дважды": ("list", [[200, CACHE * 2], [200, CACHE]]),
    "списки пусты": ("items", []),
    "в списке два": ("items", [7, 8]),
    "N не стека": ("limit", LIMIT + 1),
    "карточка чужая": ("card", [200, 8, CACHE]),
    "карточка без no-store": ("card", [200, 7, []]),
    "чужой номер отвечает": ("stranger", [200, None]),
    "без пропуска отвечает": ("signed-out", [200, None]),
}


@pytest.mark.parametrize(("name", "got"), WRONG.values(), ids=list(WRONG))
def test_each_wrong_answer_is_red_with_its_name(
    step: Callable[..., str], name: str, got: object
) -> None:
    """Каждое расхождение — красное: какой ответ, что пришло и чего ждали."""
    with pytest.raises(compose_mod.StepError) as failure:
        step(json.dumps(GOOD | {name: got}))
    assert str(failure.value) == f"{name} — {got}, а не {GOOD[name]}"


@pytest.mark.parametrize("limit", [None, 1, LIMIT])
def test_the_step_is_green_with_fewer_live_copies(step: Callable[..., str], limit: object) -> None:
    """Предел очереди меньше N или `null` — живых копий столько, сколько видел сторож (Ч3.4)."""
    assert step(json.dumps(GOOD | {"limit": limit})).startswith("аудит № 7: ")


def test_two_wrong_answers_are_both_named(step: Callable[..., str]) -> None:
    """Расхождений два — названы оба."""
    with pytest.raises(compose_mod.StepError) as failure:
        step(json.dumps(GOOD | {"stranger": [200, None], "signed-out": [200, None]}))
    assert str(failure.value).split("; ") == [
        "stranger — [200, None], а не [404, 'not-found']",
        "signed-out — [200, None], а не [403, 'signed-out']",
    ]


@pytest.mark.parametrize(
    ("out", "err", "code", "why"),
    [
        (json.dumps(GOOD), "a\nb\nc\nd\n", 1, "код 1: b | c | d"),
        ("", "", 0, "код 0: ответа нет"),
        ("", "Traceback\nсбой\n", 1, "код 1: Traceback | сбой"),
    ],
    ids=["код не 0 при ответе", "ответа нет", "проба упала"],
)
def test_a_failed_probe_is_red_with_its_tail(
    step: Callable[..., str], out: str, err: str, code: int, why: str
) -> None:
    """Код не 0 или пустой вывод — красное с тремя последними строками ошибки."""
    with pytest.raises(compose_mod.StepError) as failure:
        step(out, err, code)
    assert str(failure.value) == f"проба аудитов — {why}"
