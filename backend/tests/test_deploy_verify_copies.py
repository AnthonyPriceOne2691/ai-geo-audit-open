"""Скрипт выката, копии worker (Ч3.2в, A514 (5), (6)): срок подъёма покрывает пересоздание копий по
очереди; `verify` судит каждую копию — здоровье, образ, окружение, режим и порты — и их число
против наложения копий (с1, решение ведущей 2026-12-07). Машина — подставной исполнитель с
записями проб: копий worker — по ключу файла сервера, условное число набора `params_sample.ONE`
(`raised`), копия в промежутке выход → старт — `rec.RESTARTING` (проба 6 шага 0 Ч3.2б); без Docker
и без сети."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import deploy_records as rec
import params_sample
import pytest
from deploy_fakes import STACK_NAMES, changed, compose_file
from test_deploy_copies import overlay_head
from test_deploy_raise import stack_ctx
from test_deploy_up import GOOD, rows, up
from test_deploy_verify import (
    GREEN,
    edit_config,
    edit_live,
    fresh,
    machine,
    red_end,
    verify,
    without,
)

#: Копии worker после выката — имена compose по номерам, число — условное набора `ONE`.
COPIES = params_sample.ONE.parallel_default
WORKERS = [f"ai-geo-audit-worker-{number}" for number in range(1, COPIES + 1)]
#: Номер последней копии: поломка «не первой» — у неё.
LAST = len(WORKERS)
#: Подъём стека — `up -d --wait` всех сервисов; предел ожидания — последним словом.
RAISE = ("up", "-d", "--no-build", "--wait", "--wait-timeout")


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    return fresh(tmp_path, monkeypatch)


def seconds(raw: str) -> int:
    """Срок compose в секундах — форма основного файла `<число>s`; иная — красное."""
    found = re.fullmatch(r"([0-9]+)s", raw)
    assert found, raw
    return int(found[1])


def worst_raise(service: dict[str, Any], copies: int) -> int:
    """Худший случай подъёма сервиса с копиями (т[М]9): копии пересоздаются по очереди — каждая
    ждёт мягкой остановки прежней, последняя — ещё старта и первой проверки здоровья."""
    check = service["healthcheck"]
    stop = copies * seconds(service["stop_grace_period"])
    return stop + seconds(check["start_period"]) + seconds(check["interval"])


def test_a514_raise_limit_covers_the_copies_recreated_one_by_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A514 (5), т[М]9: срок команды подъёма — предел исполнителя у `up -d --wait` стека (предел
    ожидания и запас 30 с) — не меньше худшего случая по срокам основного файла и копиям из файла
    сервера: копии worker по очереди."""
    worker = compose_file("docker-compose.yml")["services"]["worker"]
    made = stack_ctx(tmp_path, monkeypatch)
    assert up(made, *GOOD)[0] == 0
    calls = zip(made.runner.calls, made.runner.timeouts, strict=True)
    overlay = (*overlay_head(made), *RAISE)
    limits = [
        limit
        for (argv, _env), limit in calls
        if argv[: len(overlay)] == overlay and argv[len(overlay) + 1 :] == STACK_NAMES
    ]
    assert limits == [worst_raise(worker, COPIES) + 30]


def test_a514_all_copies_healthy_green_with_their_number_and_mode(ctx: Any) -> None:
    """A514 (6): копии worker — все `healthy`: зелёные строки «здоровье» — «копий как задано», без
    числа — и «режим»."""
    code, log = verify(ctx)
    assert code == 0
    found = rows(log)
    assert GREEN[0] in found
    assert GREEN[0].endswith("; worker — копий как задано")
    assert "режим: ок" in found


def unhealthy_second(ctx: Any) -> None:
    ctx.runner.become(changed(machine(ctx), WORKERS[1], health="unhealthy"))


def restarting_last(ctx: Any) -> None:
    """Последняя — в промежутке выход → старт: `Running` true, здоровье unhealthy (проба 6)."""
    ctx.runner.become(changed(machine(ctx), WORKERS[-1], **rec.RESTARTING))


def one_less(ctx: Any) -> None:
    without(ctx, WORKERS[-1])


def other_image_last(ctx: Any) -> None:
    edit_live(ctx, "worker", copy=LAST, image="sha256:" + "0" * 64)


def no_log_format_first(ctx: Any) -> None:
    """Наложение потеряло `LOG_FORMAT` у worker, первая копия создана по нему, прочие — прежние: в
    конфиге переменной нет, у первой — тоже, окружение с конфигом сходится."""
    for key in ("compose prod", "compose values"):
        edit_config(ctx, key, "worker", "LOG_FORMAT", None)
    edit_live(ctx, "worker", "LOG_FORMAT", None)


def other_key_file_second(ctx: Any) -> None:
    edit_live(ctx, "worker", "KEYS_MASTER_KEY_FILE", "/run/secrets/other", copy=2)


def port_last(ctx: Any) -> None:
    bind = {"8000/tcp": [{"HostIp": "", "HostPort": "18101"}]}
    ctx.runner.become(changed(machine(ctx), WORKERS[-1], ports=bind))


@pytest.mark.parametrize(
    ("spoil", "line"),
    [
        (unhealthy_second, "здоровье: отказ — worker-2 — unhealthy"),
        (restarting_last, f"здоровье: отказ — worker-{LAST} — unhealthy"),
        (one_less, "здоровье: отказ — worker — живых копий меньше заданного"),
        (
            other_image_last,
            f"образы: отказ — у worker-{LAST} Id образа — не образ по ссылке конфига",
        ),
        (no_log_format_first, "режим: отказ — у worker-1 нет LOG_FORMAT=json"),
        (
            other_key_file_second,
            "окружение: отказ — у worker-2 значение KEYS_MASTER_KEY_FILE не совпадает с конфигом",
        ),
        (port_last, f"порты: отказ — у worker-{LAST} опубликован порт"),
    ],
    ids=["unhealthy", "restarting", "count", "image", "mode", "environment", "port"],
)
def test_a514_each_copy_judged_one_red_cause_with_its_number(
    ctx: Any, spoil: Callable[[Any], None], line: str
) -> None:
    """A514 (6), L312: поломка одной копии, не первой (кроме режима), — ровно одна красная строка
    с одной причиной и номером копии; копия судится по здоровью, а не по `Running`; копий меньше
    заданного наложением — словами, без чисел. Без правки копии после первой не видны, копий не
    считают, «режим» worker не судит — зелёное.
    A548: хвост — со строкой хранилища после «сверено строк»."""
    spoil(ctx)
    code, log = verify(ctx)
    assert code == 1
    found = rows(log)
    assert line in found
    assert found[-4:] == red_end(line.partition(":")[0])


def test_mode_judges_each_copy_not_the_first_only(ctx: Any) -> None:
    """«Режим» судит каждую копию worker, а не первую (порча спеки «первая копия вместо каждой»):
    в конфиге `LOG_FORMAT` нет, у копий до последней он есть, у последней — нет; окружение с
    конфигом сходится. Ровно одна красная строка — «режим» с номером последней.
    A548: хвост — со строкой хранилища после «сверено строк»."""
    for key in ("compose prod", "compose values"):
        edit_config(ctx, key, "worker", "LOG_FORMAT", None)
    edit_live(ctx, "worker", "LOG_FORMAT", None, copy=LAST)
    code, log = verify(ctx)
    assert code == 1
    found = rows(log)
    assert f"режим: отказ — у worker-{LAST} нет LOG_FORMAT=json" in found
    assert found[-4:] == red_end("режим")


def worker_copies_by_compose(ctx: Any, copies: object) -> None:
    """У worker в обоих ответах конфига `deploy.replicas` — `copies`."""
    for key in ("compose prod", "compose values"):
        code, text = ctx.runner.answers[key]
        config = json.loads(text)
        config["services"]["worker"]["deploy"] = {"replicas": copies}
        ctx.runner.answers[key] = (code, json.dumps(config, indent=2) + "\n")


@pytest.mark.parametrize(
    ("copies", "gone", "line", "topics"),
    [
        (
            0,
            WORKERS,
            "здоровье: отказ — worker — копий по compose 0, нужно от 1",
            ("здоровье", "режим"),
        ),
        (
            None,
            [],
            "здоровье: отказ — worker — копий по compose не число, нужно от 1",
            ("здоровье",),
        ),
    ],
    ids=["ноль", "не-число"],
)
def test_worker_copies_by_compose_below_one_red_by_their_own_cause(
    ctx: Any, copies: object, gone: list[str], line: str, topics: tuple[str, ...]
) -> None:
    """Копий worker по compose меньше одной — красная строка «здоровье» своей причиной, а не
    зелёная «worker — копий 0 из 0»: worker «на паузе» — `replicas: 0`, контейнеров нет («режим»
    красный, как без контейнера); число копий не числом — копии живы.
    A548: хвост — со строкой хранилища после «сверено строк»."""
    worker_copies_by_compose(ctx, copies)
    for name in gone:
        without(ctx, name)
    code, log = verify(ctx)
    assert code == 1
    found = rows(log)
    assert line in found
    assert found[-4:] == red_end(*topics)


def stray_copy(ctx: Any, first: str, stray: str) -> None:
    """Лишний контейнер проекта `stray` — строка машины и окружение контейнера `first` под другим
    именем."""
    copied = rec.cid(first)
    line = next(json.loads(item) for item in machine(ctx) if json.loads(item)["id"] == copied)
    copy = line | {"id": rec.cid(stray), "name": "/" + stray}
    ctx.runner.become([*machine(ctx), json.dumps(copy, separators=(",", ":"))])
    env = json.loads(ctx.runner.envs[copied]) | {"id": rec.cid(stray)}
    ctx.runner.envs[rec.cid(stray)] = json.dumps(env, separators=(",", ":"))


def test_project_container_numbered_zero_is_seen_as_an_extra_copy(ctx: Any) -> None:
    """Номер копии из имени контейнера — любым числом, не только с единицы: контейнер проекта
    `…-worker-0` (compose номеров с нуля не даёт, такой ставят руками) сверка видит лишней
    копией — «живых копий больше заданного», а не пропускает (образец с единицы не ставим —
    decisions 2026-12-09, L345).
    A548: хвост — со строкой хранилища после «сверено строк»."""
    stray_copy(ctx, WORKERS[0], "ai-geo-audit-worker-0")
    code, log = verify(ctx)
    assert code == 1
    found = rows(log)
    assert "здоровье: отказ — worker — живых копий больше заданного" in found
    assert found[-4:] == red_end("здоровье")


def test_second_container_of_a_single_service_is_seen_as_an_extra_copy(ctx: Any) -> None:
    """У сервиса без копий по compose (api) второй контейнер проекта `…-api-2` (`up --scale`
    руками) сверка видит лишней копией — «живых копий больше заданного», а не кладёт его на метку
    первого контейнера и не зеленеет.
    A548: хвост — со строкой хранилища после «сверено строк»."""
    stray_copy(ctx, "ai-geo-audit-api-1", "ai-geo-audit-api-2")
    code, log = verify(ctx)
    found = rows(log)
    assert "здоровье: отказ — api — живых копий больше заданного" in found
    assert (code, found[-4:]) == (1, red_end("здоровье"))
