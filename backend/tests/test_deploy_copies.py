"""Скрипт выката, копии worker из файла сервера: ключ `AUDIT_PARALLEL_DEFAULT` — наложение
`.deploy/copies.yml` третьим файлом compose; в основном файле числа копий нет. Негодный ключ — отказ
до любого compose с именем ключа, без значения; предел подъёма растёт с числом копий; `verify`
судит живые копии против наложения словами, без чисел; `check` считает предел worker в сумме по
ключу файла сервера. Числа копий — условные, из `params_sample`; машина — подставной исполнитель,
без Docker и без сети."""

from __future__ import annotations

import json
import stat
from pathlib import Path
from typing import Any

import deploy_records as rec
import params_sample
import pytest
from deploy_fakes import (
    ROOT,
    STACK_NAMES,
    compose_file,
    copies_tool,
    copies_written,
    server_values,
    stack_files,
    tool,
    write_env,
)
from test_config_audit import FORECAST
from test_deploy_raise import stack_ctx
from test_deploy_up import GOOD, rows, up
from test_deploy_verify import fresh, verify

#: Ключи копий и запаса роста — имена договора файла сервера, не из кода.
KEY, GROWTH = "AUDIT_PARALLEL_DEFAULT", "AUDIT_PARALLEL_MAX"
#: Правило оценки версии 0 — у worker и api, пустой подстановкой.
SCORE = ("AUDIT_SCORE_WEIGHTS", "AUDIT_SCORE_MIDDLE_SHARE")
#: Площадки профилей бренда — так же.
PROFILES = "AUDIT_PROFILE_HOSTS"
SAMPLES = [params_sample.ONE, params_sample.TWO]
RAISE = ("up", "-d", "--no-build", "--wait", "--wait-timeout")
WORKER = "ai-geo-audit-worker-{}"


def with_copies(made: Any, copies: str | None) -> Any:
    """Файл сервера с ключом копий `copies`; `None` — ключа в файле нет."""
    values = server_values()
    if copies is None:
        values.pop(KEY)
    else:
        values[KEY] = copies
    write_env(made, values)
    return made


def overlay_head(made: Any) -> tuple[str, ...]:
    """`docker compose` нашего проекта: основной файл, боевое наложение и наложение копий —
    третьим; своим списком, без `head`: та берёт наложение сама, когда оно записано."""
    paths = [made.paths.service / f"docker-compose{k}.yml" for k in ("", ".prod")]
    files = (a for p in (*paths, made.paths.copies) for a in ("--file", str(p)))
    return ("docker", "compose", "--project-name", "ai-geo-audit", *files)


def raise_calls(made: Any) -> list[tuple[tuple[str, ...], float]]:
    """Вызовы подъёма стека `up -d --wait` — команда целиком и срок исполнителя; службы — стека
    без browser (К9)."""
    calls = zip(made.runner.calls, made.runner.timeouts, strict=True)
    tail = len(STACK_NAMES)
    return [
        (argv, limit)
        for (argv, _env), limit in calls
        if argv[-tail - 6 : -tail - 1] == RAISE and argv[-tail:] == STACK_NAMES
    ]


def compose_calls(made: Any) -> list[tuple[str, ...]]:
    return [argv for argv, _env in made.runner.calls if argv[:2] == ("docker", "compose")]


def test_a933_compose_takes_the_audit_keys_with_an_empty_default() -> None:
    """A933 (часть compose): ключи параметров аудита в файлах compose — подстановкой с пустым
    умолчанием `${ИМЯ:-}`, без `:?`: файл сервера без этих ключей compose разбирает, `config`,
    `ps` и `logs` работают, а «не задан» судит старт процесса. api получает шесть ключей
    параметров — с одновременными, их отдаёт список, — worker — копии, запас роста и площадки
    профилей бренда; оба — два ключа правила оценки и четыре ключа срока (A1732)."""
    found = {
        name: {k: v for k, v in item["environment"].items() if k.startswith("AUDIT_")}
        for name, item in stack_files().items()
    }
    api = ("AUDIT_PAGE_LIMITS", "AUDIT_PAGE_LIMIT_DEFAULT", "AUDIT_PRIORITY_PAGES_MAX")
    api += ("AUDIT_COMPETITORS_MAX", KEY, GROWTH, *SCORE, *FORECAST)
    assert {name: keys for name, keys in found.items() if keys} == {
        "api": {key: f"${{{key}:-}}" for key in api},
        "worker": {key: f"${{{key}:-}}" for key in (KEY, GROWTH, *SCORE, *FORECAST, PROFILES)},
    }


def test_the_main_compose_file_has_no_worker_copies() -> None:
    """В основном файле compose числа копий worker нет: его пишет выкат наложением."""
    assert "deploy" not in compose_file("docker-compose.yml")["services"]["worker"]


def test_the_recorded_worker_timing_is_the_compose_file() -> None:
    """Сроки worker записи ответа `config` — как в основном файле: по ним считается предел."""
    worker = compose_file("docker-compose.yml")["services"]["worker"]
    check = worker["healthcheck"]
    assert {
        "stop_grace_period": worker["stop_grace_period"],
        "healthcheck": {"interval": check["interval"], "start_period": check["start_period"]},
    } == rec.WORKER_TIMING


@pytest.mark.parametrize("sample", SAMPLES, ids=["one", "two"])
def test_a921_up_writes_the_copies_overlay_from_the_server_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sample: params_sample.Sample
) -> None:
    """A921: два набора — разный исход: `up` пишет наложение с копиями из ключа файла сервера —
    своей записью 600, и поднимает стек с наложением третьим файлом."""
    made = with_copies(stack_ctx(tmp_path, monkeypatch), str(sample.parallel_default))
    assert up(made, *GOOD)[0] == 0
    written = json.loads(made.paths.copies.read_text(encoding="utf-8"))
    assert written == {"services": {"worker": {"deploy": {"replicas": sample.parallel_default}}}}
    assert stat.S_IMODE(made.paths.copies.stat().st_mode) == 0o600
    calls = raise_calls(made)
    assert calls and all(argv[: len(overlay_head(made))] == overlay_head(made) for argv, _ in calls)


@pytest.mark.parametrize("raw", [None, "", "CHANGE_ME", "два", "0", "-2", "2.5"])
def test_a923_up_refuses_bad_copies_before_any_compose(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raw: str | None
) -> None:
    """A923: ключа нет, пусто, заглушка, не целое больше нуля — отказ до любого вызова compose:
    имя ключа в отказе, введённого значения нет, наложения нет."""
    made = with_copies(stack_ctx(tmp_path, monkeypatch), raw)
    code, log = up(made, *GOOD)
    refusal = next(row for row in rows(log) if KEY in row)
    assert code != 0
    assert raw in (None, "", "CHANGE_ME") or raw not in refusal.split(KEY, 1)[1]
    assert compose_calls(made) == []
    assert not made.paths.copies.exists()


def rules_calls(made: Any) -> list[tuple[str, ...]]:
    """Вызовы правил `--prod` в образе — команды целиком."""
    return [
        argv
        for argv, _env in made.runner.calls
        if argv[:2] == ("docker", "run") and "ai_geo_audit.ops.stack_rules" in argv
    ]


@pytest.mark.parametrize("sample", SAMPLES, ids=["one", "two"])
def test_up_passes_the_growth_limit_to_the_prod_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sample: params_sample.Sample
) -> None:
    """Правила `--prod` получают запас роста worker доводом `--growth` — предел из ключа файла
    сервера: пулы базы считаются и на рост. Два набора — разный довод."""
    made = stack_ctx(tmp_path, monkeypatch)
    write_env(made, server_values(AUDIT_PARALLEL_MAX=str(sample.parallel_max)))
    assert up(made, *GOOD)[0] == 0
    [argv] = rules_calls(made)
    assert argv[-3:] == ("--prod", "--growth", str(sample.parallel_max))


@pytest.mark.parametrize("raw", [None, "CHANGE_ME", "много", "0"])
def test_up_refuses_a_bad_growth_key_before_any_compose(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raw: str | None
) -> None:
    """Предела роста нет, заглушка, не целое больше нуля — отказ `up` до любого вызова compose с
    именем ключа, без значения."""
    made = stack_ctx(tmp_path, monkeypatch)
    values = server_values()
    if raw is None:
        values.pop(GROWTH)
    else:
        values[GROWTH] = raw
    write_env(made, values)
    code, log = up(made, *GOOD)
    refusal = next(row for row in rows(log) if GROWTH in row)
    assert code != 0 and compose_calls(made) == []
    assert raw in (None, "CHANGE_ME") or raw not in refusal.split(GROWTH, 1)[1]


def test_a924_the_raise_limit_grows_with_the_copies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A924: предел подъёма — копии × срок остановки worker + старт и интервал проверки здоровья:
    копии пересоздаются по очереди. Меньше копий и больше копий — больший предел у большего; срок
    команды — предел и запас."""
    worker = compose_file("docker-compose.yml")["services"]["worker"]
    limits = []
    counts = (params_sample.ONE.parallel_default, params_sample.TWO.parallel_max)
    for number, copies in enumerate(counts):
        made = with_copies(stack_ctx(tmp_path / str(number), monkeypatch), str(copies))
        assert up(made, *GOOD)[0] == 0
        [(argv, limit)] = raise_calls(made)
        expect = tool.wait_timeout(worker, copies)
        assert (float(argv[-len(STACK_NAMES) - 1]), limit) == (expect, expect + 30)
        limits.append(expect)
    assert limits[0] < limits[1]


@pytest.mark.parametrize("sample", SAMPLES, ids=["one", "two"])
def test_a921_verify_copies_as_set_is_green_without_numbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sample: params_sample.Sample
) -> None:
    """A921: живых копий столько, сколько в наложении: строка здоровья — «копий как задано», без
    числа копий."""
    made = fresh(tmp_path, monkeypatch, **{KEY: str(sample.parallel_default)})
    code, log = verify(made)
    health = next(row for row in rows(log) if row.startswith("здоровье:"))
    assert (code, health.endswith("; worker — копий как задано")) == (0, True)
    assert str(sample.parallel_default) not in health.split(";", 1)[1]


@pytest.mark.parametrize(("delta", "word"), [(-1, "меньше"), (1, "больше")])
def test_a922_verify_copies_not_as_set_is_red_without_numbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, delta: int, word: str
) -> None:
    """A922: наложение задаёт на копию больше или меньше, чем живо: красная строка «живых копий
    меньше (больше) заданного», без чисел."""
    made = fresh(tmp_path, monkeypatch)
    want = params_sample.ONE.parallel_default - delta
    copies_written(made, want)
    config = json.loads(made.runner.answers["compose values"][1])
    config["services"]["worker"]["deploy"] = {"replicas": want}
    made.runner.answers["compose values"] = (0, json.dumps(config, indent=2) + "\n")
    code, log = verify(made)
    health = next(row for row in rows(log) if row.startswith("здоровье:"))
    assert code != 0
    assert f"worker — живых копий {word} заданного" in health
    assert not any(ch.isdigit() for ch in health.split("worker", 1)[1])


def test_verify_without_the_overlay_names_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Наложения копий нет — `up` не делался: красная строка «наложения копий нет — сначала up»."""
    made = fresh(tmp_path, monkeypatch)
    made.paths.copies.unlink()
    code, log = verify(made)
    health = next(row for row in rows(log) if row.startswith("здоровье:"))
    assert code != 0 and "worker — наложения копий нет — сначала up" in health


@pytest.mark.parametrize("sample", SAMPLES, ids=["one", "two"])
def test_check_counts_the_worker_limit_by_the_server_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sample: params_sample.Sample
) -> None:
    """Сумма пределов `check`: worker — предел копии × копии из ключа файла сервера, а не из
    конфига: до первого `up` наложения нет. Два набора — разные суммы."""
    made = stack_ctx(tmp_path, monkeypatch)
    made.runner.answers["docker compose"] = (0, rec.compose_config(replicas={}))
    per_copy = copies_tool().limit_bytes(rec.LIMITS["worker"])
    assert per_copy is not None
    assert tool.our_stack(made)[2]["worker"] == per_copy
    limits = tool.our_stack(made, tool.copies_of({KEY: str(sample.parallel_default)}))[2]
    assert limits["worker"] == sample.parallel_default * per_copy


def test_a1732_env_example_carries_the_forecast_keys_without_values() -> None:
    """A1732 (часть образца): в `.env.example` у каждого ключа срока — строка «ключ=» без
    значения и строка блока «задаёт владелец» с заглушкой; чисел у ключей срока в образце нет."""
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    owner = lines[lines.index("## задаёт владелец") + 1 : lines.index("## пишет выкат")]
    assert [key for key in FORECAST if f"{key}=" not in lines] == []
    assert [key for key in FORECAST if f"# {key}=CHANGE_ME" not in owner] == []
    assert [line for line in lines if line.lstrip("# ").startswith(tuple(FORECAST))] == [
        *(f"{key}=" for key in FORECAST),
        *(f"# {key}=CHANGE_ME" for key in FORECAST),
    ]
