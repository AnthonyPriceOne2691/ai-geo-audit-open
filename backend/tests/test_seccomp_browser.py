"""Профиль seccomp службы `browser`: собранный — исходный профиль Docker по умолчанию плюс
названный список вызовов для песочницы Chromium, прочее — как в исходном; чужой отпечаток
исходного — профиля нет, сборка красная. Профиль AppArmor службы — умолчание Docker той же версии
плюс одно правило на пространства имён пользователя.

Исходные профили — малые образцы в тесте по виду файлов Docker, а не сами файлы; сборщик
`deploy/seccomp_browser.py` грузится по пути файла и пакет сервиса не импортирует. Без сети и без
Docker.
"""

from __future__ import annotations

import copy
import difflib
import functools
import hashlib
import importlib.util
import json
import re
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from deploy_fakes import ROOT

#: Малый образец исходного профиля по виду профиля Docker по умолчанию: действие по умолчанию с
#: кодом ошибки, архитектуры, безусловные правила, условие на аргумент, правила по правам и
#: отказ с кодом. Числа выдуманы по виду, с файла Docker не сняты.
SOURCE: dict[str, Any] = {
    "defaultAction": "SCMP_ACT_ERRNO",
    "defaultErrnoRet": 1,
    "archMap": [
        {"architecture": "SCMP_ARCH_X86_64", "subArchitectures": ["SCMP_ARCH_X86"]},
    ],
    "syscalls": [
        {"names": ["accept4", "read", "write"], "action": "SCMP_ACT_ALLOW"},
        {
            "names": ["personality"],
            "action": "SCMP_ACT_ALLOW",
            "args": [{"index": 0, "value": 0, "valueTwo": 0, "op": "SCMP_CMP_EQ"}],
        },
        {
            "names": ["clone"],
            "action": "SCMP_ACT_ALLOW",
            "args": [{"index": 0, "value": 2114060288, "valueTwo": 0, "op": "SCMP_CMP_MASKED_EQ"}],
            "excludes": {"caps": ["CAP_SYS_ADMIN"]},
        },
        {
            "names": ["mount", "setns", "unshare"],
            "action": "SCMP_ACT_ALLOW",
            "includes": {"caps": ["CAP_SYS_ADMIN"]},
        },
        {
            "names": ["clone3"],
            "action": "SCMP_ACT_ERRNO",
            "errnoRet": 38,
            "excludes": {"caps": ["CAP_SYS_ADMIN"]},
        },
    ],
}
#: Малый образец профиля AppArmor Docker по умолчанию — вид шаблона Docker, сокращён; имя профиля
#: стоит и в заголовке, и в правилах сигналов и трассировки.
DEFAULT_APPARMOR = """#include <tunables/global>

profile docker-default flags=(attach_disconnected,mediate_deleted) {
  #include <abstractions/base>

  network,
  capability,
  file,
  umount,
  signal (receive) peer=unconfined,
  signal (send,receive) peer=docker-default,

  deny @{PROC}/* w,
  deny mount,
  deny /sys/kernel/security/** rwklx,

  ptrace (trace,read,tracedby,readby) peer=docker-default,
}
"""
#: Правило AppArmor 4 на пространства имён пользователя — вывод до пробы при открытии функции.
USERNS = "userns,"
#: Вызовы, которых в списке нет никогда. Песочнице Chromium с пространствами имён нужны, по
#: выводу, `clone`, `unshare` и `chroot`; эти — нет: монтирование и корень, модули и ядро, ключи,
#: трассировка и чужая память, eBPF и счётчики, io_uring, дескрипторы по handle, часы и учёт
#: машины.
FORBIDDEN = frozenset(
    {
        "acct",
        "add_key",
        "bpf",
        "clock_adjtime",
        "clock_settime",
        "create_module",
        "delete_module",
        "finit_module",
        "fsconfig",
        "fsmount",
        "fsopen",
        "fspick",
        "get_kernel_syms",
        "init_module",
        "io_uring_enter",
        "io_uring_register",
        "io_uring_setup",
        "ioperm",
        "iopl",
        "kcmp",
        "kexec_file_load",
        "kexec_load",
        "keyctl",
        "lookup_dcookie",
        "mount",
        "mount_setattr",
        "move_mount",
        "name_to_handle_at",
        "nfsservctl",
        "open_by_handle_at",
        "open_tree",
        "perf_event_open",
        "pivot_root",
        "process_vm_readv",
        "process_vm_writev",
        "ptrace",
        "query_module",
        "quotactl",
        "reboot",
        "request_key",
        "settimeofday",
        "stime",
        "swapoff",
        "swapon",
        "sysfs",
        "umount",
        "umount2",
        "uselib",
        "userfaultfd",
        "ustat",
        "vm86",
        "vm86old",
    }
)


@functools.cache
def builder() -> ModuleType:
    """Сборщик профиля по пути файла — при вызове: модуля нет — падает тест, а не сбор."""
    path = ROOT / "deploy" / "seccomp_browser.py"
    spec = importlib.util.spec_from_file_location("seccomp_browser", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"сборщик профиля не загружается: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["seccomp_browser"] = module
    spec.loader.exec_module(module)
    return module


def sample() -> bytes:
    """Образец исходного профиля байтами — JSON с отступом, как файл Docker."""
    return json.dumps(SOURCE, indent=2).encode() + b"\n"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rules(profile: dict[str, Any]) -> Counter[str]:
    """Правила профиля по вызову: имя и условия правила одной строкой JSON. Пустые поля (`args:
    []`, `includes: {}`, `comment: ""`) — как их нет: в файле Docker они стоят у каждого правила."""
    found: Counter[str] = Counter()
    for entry in profile["syscalls"]:
        rest = {k: v for k, v in entry.items() if k != "names" and v not in ([], {}, "", None)}
        found.update(json.dumps({"name": n, **rest}, sort_keys=True) for n in entry["names"])
    return found


def unconditional(names: Sequence[str]) -> Counter[str]:
    """Безусловное разрешение каждого вызова списка — правилами того же вида, что `rules`."""
    allow = ({"action": "SCMP_ACT_ALLOW", "name": name} for name in names)
    return Counter(json.dumps(rule, sort_keys=True) for rule in allow)


def own_problems(source: dict[str, Any], built: dict[str, Any], calls: Sequence[str]) -> list[str]:
    """Сверка самого теста, без кода сборщика: собранный минус исходный — ровно список
    безусловными разрешениями; правила исходного — без потерь и правок; поля вне `syscalls` —
    как в исходном."""
    problems = []
    outer = {k: v for k, v in built.items() if k != "syscalls"}
    if outer != {k: v for k, v in source.items() if k != "syscalls"}:
        problems.append("поля вне syscalls — не как в исходном")
    added, lost = rules(built) - rules(source), rules(source) - rules(built)
    if added != unconditional(calls):
        problems.append(f"сверх исходного не ровно список: {sorted(added)}")
    if lost:
        problems.append(f"правила исходного потеряны или изменены: {sorted(lost)}")
    return problems


def built_sample() -> dict[str, Any]:
    raw = sample()
    return dict(json.loads(builder().build(raw, digest=sha(raw))))


def test_the_repo_pins_the_list_the_docker_tag_and_both_digests() -> None:
    """В репозитории — тег Docker, отпечатки sha256 исходного и собранного профиля и список
    вызовов: имена без повторов по алфавиту; `keyctl` закрыт в умолчании Docker и в список не
    входит — на нём стенд проверяет, что профиль прикреплён (A1439)."""
    seccomp = builder()
    assert re.fullmatch(r"v\d+\.\d+\.\d+", seccomp.DOCKER_TAG)
    digests = (seccomp.SOURCE_SHA256, seccomp.BUILT_SHA256)
    assert all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in digests)
    assert seccomp.SOURCE_SHA256 != seccomp.BUILT_SHA256
    assert seccomp.CALLS
    assert list(seccomp.CALLS) == sorted(set(seccomp.CALLS))
    assert all(re.fullmatch(r"[a-z0-9_]+", name) for name in seccomp.CALLS)
    assert "keyctl" not in seccomp.CALLS


def test_the_list_holds_no_forbidden_call() -> None:
    """Состав списка, а не только форма: ни одного вызова из закрытого запретного набора —
    монтирования, модулей ядра, ключей, трассировки и чужой памяти, eBPF, счётчиков, io_uring,
    handle, часов машины. `keyctl` — в наборе: на нём стенд проверяет, что профиль прикреплён."""
    assert "keyctl" in FORBIDDEN
    assert set(builder().CALLS) & FORBIDDEN == set()


def test_a1502_the_built_profile_is_the_source_plus_the_list() -> None:
    """A1502: годный образец и список — собранный минус исходный ровно список безусловными
    разрешениями, прочее — как в исходном: и по сверке теста, и по сверке сборщика, что красит
    сборку CI. Сборка повторяема побайтно: отпечаток собранного стоит в репозитории."""
    seccomp = builder()
    raw = sample()
    assert not unconditional(seccomp.CALLS) & rules(SOURCE)  # образец списка ещё не разрешает
    built = json.loads(seccomp.build(raw, digest=sha(raw)))
    assert own_problems(SOURCE, built, seccomp.CALLS) == []
    assert seccomp.problems(SOURCE, built, seccomp.CALLS) == []
    assert seccomp.build(raw, digest=sha(raw)) == seccomp.build(sample(), digest=sha(raw))


def test_a1502_a_foreign_source_digest_builds_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A1502: образец с чужим sha256 — отказ сборки с причиной словами, профиля нет: и у функции
    сборки, и у входа сборки CI `seccomp_browser.py <исходный> <собранный>` — его отпечаток
    исходного стоит в репозитории, а образец теста — не файл Docker."""
    seccomp = builder()
    raw = sample()
    with pytest.raises(seccomp.BuildError, match="отпечаток"):
        seccomp.build(raw, digest=sha(raw + b" "))
    source, out = tmp_path / "default.json", tmp_path / "built" / "seccomp.json"
    out.parent.mkdir()
    source.write_bytes(raw)
    assert sha(raw) != seccomp.SOURCE_SHA256
    assert seccomp.main([str(source), str(out)]) != 0
    assert list(out.parent.iterdir()) == []
    assert "отпечаток" in capsys.readouterr().err


def test_the_built_profile_replaces_a_planted_link_and_spares_its_target(tmp_path: Path) -> None:
    """Собранный профиль пишется новым файлом: ссылка на его месте заменяется файлом, а файл, на
    который она вела, не тронут (запись по имени шла бы сквозь ссылку)."""
    seccomp = builder()
    victim, out = tmp_path / "victim.json", tmp_path / "seccomp.json"
    victim.write_bytes(b"chuzhoe")
    out.symlink_to(victim)
    seccomp.write_new(out, b"{}")
    assert (out.is_symlink(), out.read_bytes(), victim.read_bytes()) == (False, b"{}", b"chuzhoe")
    assert sorted(path.name for path in tmp_path.iterdir()) == ["seccomp.json", "victim.json"]


def add_keyctl(profile: dict[str, Any]) -> None:
    """Сборка добавила вызов сверх списка."""
    profile["syscalls"].append({"names": ["keyctl"], "action": "SCMP_ACT_ALLOW"})


def drop_condition(profile: dict[str, Any]) -> None:
    """Сборка сняла условие с аргументом у вызова вне списка."""
    for entry in profile["syscalls"]:
        if "personality" in entry["names"]:
            entry.pop("args", None)


def drop_source_rule(profile: dict[str, Any]) -> None:
    """Сборка потеряла правило исходного — отказ `clone3` с кодом."""
    profile["syscalls"] = [e for e in profile["syscalls"] if "clone3" not in e["names"]]


def allow_by_default(profile: dict[str, Any]) -> None:
    """Сборка сменила действие по умолчанию."""
    profile["defaultAction"] = "SCMP_ACT_ALLOW"


def condition_on_listed(profile: dict[str, Any]) -> None:
    """Вызов списка разрешён с условием, а не безусловно."""
    listed = set(builder().CALLS)
    for entry in profile["syscalls"]:
        if set(entry["names"]) <= listed and not entry.get("args"):
            entry["args"] = [{"index": 0, "value": 1, "valueTwo": 0, "op": "SCMP_CMP_EQ"}]


#: Порча собранного профиля и что должна назвать сверка; `None` — любое имя из списка.
SPOILS: list[tuple[Callable[[dict[str, Any]], None], str | None]] = [
    (add_keyctl, "keyctl"),
    (drop_condition, "personality"),
    (drop_source_rule, "clone3"),
    (allow_by_default, "defaultAction"),
    (condition_on_listed, None),
]


@pytest.mark.parametrize(
    ("spoil", "named"),
    SPOILS,
    ids=["вызов-сверх-списка", "условие-снято", "правило-потеряно", "умолчание", "условие-списку"],
)
def test_a1502_each_spoiled_build_is_red(
    spoil: Callable[[dict[str, Any]], None], named: str | None
) -> None:
    """A1502: порча — сборка добавила вызов сверх списка, сняла условие с аргументом у вызова вне
    списка (и ещё: потеряла правило исходного, сменила умолчание, дала вызову списка условие) —
    сверка сборщика красная и называет вызов или поле; сверка теста видит ту же порчу."""
    seccomp = builder()
    spoiled = copy.deepcopy(built_sample())
    spoil(spoiled)
    assert own_problems(SOURCE, spoiled, seccomp.CALLS)
    said = " ".join(seccomp.problems(SOURCE, spoiled, seccomp.CALLS))
    assert said
    assert any(word in said for word in ([named] if named else seccomp.CALLS))


def test_the_apparmor_profile_is_the_default_plus_one_rule() -> None:
    """Профиль AppArmor службы — умолчание Docker той же версии под именем службы плюс ровно одно
    правило на пространства имён пользователя внутри профиля; прежнего имени в нём нет. Имя — то,
    что ставит в `security_opt` службы Ч4.7а2."""
    seccomp = builder()
    name = seccomp.APPARMOR_NAME
    assert name == "ai-geo-audit-browser"
    built = seccomp.apparmor_profile(DEFAULT_APPARMOR)
    assert "docker-default" not in built
    assert re.search(rf"^profile {re.escape(name)} flags=", built, re.MULTILINE)
    back = built.replace(name, "docker-default").splitlines()
    diff = [d for d in difflib.ndiff(DEFAULT_APPARMOR.splitlines(), back) if d[:2] in ("+ ", "- ")]
    assert [d[2:].strip() for d in diff] == [USERNS]
    assert diff[0].startswith("+ ")
    added = next(i for i, line in enumerate(back) if line.strip() == USERNS)
    assert added < max(i for i, line in enumerate(back) if line.strip() == "}")
