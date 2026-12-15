"""Профиль seccomp службы `browser` (Ч4.7а, К6): профиль Docker по умолчанию закреплённой версии
плюс названный список вызовов для песочницы Chromium, прочее — как в исходном. Профиль AppArmor
службы — умолчание Docker той же версии под своим именем плюс одно правило на пространства имён
пользователя.

Запуск в сборке CI — `python3 -I deploy/seccomp_browser.py <исходный> <собранный>`: исходный —
файл профиля из исходников Docker по тегу (`--url` печатает его адрес); отпечаток исходного или
собранного не сошёлся — профиля нет, код не 0, причина — в stderr. В репозитории — список и оба
отпечатка, самого файла Docker нет. Только стандартная библиотека; тест грузит модуль по пути.

Смена списка — правка строки `CALLS` и отпечатка `BUILT_SHA256`; песочницу не снимаем:
`--no-sandbox` и `unconfined` — только словом владельца.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import sys
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Any

#: Версия Docker под сервер; тег движка в moby/moby с v29 — `docker-<версия>`.
DOCKER_TAG = "v29.8.1"
#: Профиль по умолчанию на этом теге лежит в vendor, модулем `github.com/moby/profiles`.
SOURCE_URL = (
    f"https://raw.githubusercontent.com/moby/moby/docker-{DOCKER_TAG}"
    "/vendor/github.com/moby/profiles/seccomp/default.json"
)
#: Вызовы песочницы Chromium, которых нет в умолчании без прав (там они — под `CAP_SYS_ADMIN` и
#: `CAP_SYS_CHROOT`, `clone` — без флагов пространств имён): имена по алфавиту, без повторов.
CALLS: tuple[str, ...] = ("chroot", "clone", "unshare")
#: Отпечаток исходного файла Docker `DOCKER_TAG` (13470 байт).
# pragma: allowlist nextline secret
SOURCE_SHA256 = "536529b665dd0972c37bfb569f5d4ac8a53592e7b00752bc39ff063ca9864c74"
#: Отпечаток собранного из него профиля при этом `CALLS`: сборка повторяема побайтно.
# pragma: allowlist nextline secret
BUILT_SHA256 = "459153ad7a734e2ef1ceda8456c443c8698a3a08cad950cfda79731419f6e26d"

#: Имя профиля AppArmor службы — его ставит `security_opt` службы `browser`.
APPARMOR_NAME = "ai-geo-audit-browser"
#: Имя профиля AppArmor Docker по умолчанию: в заголовке и в правилах сигналов и трассировки.
DOCKER_APPARMOR_NAME = "docker-default"
#: Правило AppArmor 4 на пространства имён пользователя.
USERNS_RULE = "userns,"

ALLOW = "SCMP_ACT_ALLOW"
#: Пустые поля правила — как их нет: в файле Docker они бывают у правил без условий.
EMPTY: tuple[object, ...] = ([], {}, "", None)
#: Безусловное разрешение — условия правила одной строкой, как их считает `problems`.
UNCONDITIONAL = json.dumps({"action": ALLOW}, sort_keys=True)
USAGE = "вызов: seccomp_browser.py <исходный профиль> <собранный профиль> | --url"


class BuildError(Exception):
    """Отказ сборки словами: профиля нет, сборка красная."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rules(profile: Mapping[str, Any]) -> Counter[tuple[str, str]]:
    """Правила профиля по вызову: имя и прочие поля правила (действие, условия, права, код ошибки)
    одной строкой JSON; пустые поля — как их нет."""
    found: Counter[tuple[str, str]] = Counter()
    for entry in profile.get("syscalls") or []:
        rest = {key: value for key, value in entry.items() if key != "names" and value not in EMPTY}
        body = json.dumps(rest, sort_keys=True)
        found.update((name, body) for name in entry["names"])
    return found


def named(found: Counter[tuple[str, str]]) -> str:
    return "; ".join(f"{name} {body}" for name, body in sorted(found.elements()))


def problems(
    source: Mapping[str, Any], built: Mapping[str, Any], calls: Collection[str]
) -> list[str]:
    """Сверка «собранный минус исходный — ровно список безусловными разрешениями»: правила
    исходного — без потерь и правок, поля вне `syscalls` — как в исходном. Пусто — годен; иначе —
    причины словами с именами вызовов и полей."""
    said = [
        f"поле {key} — не как в исходном"
        for key in sorted((set(source) | set(built)) - {"syscalls"})
        if (key in source, source.get(key)) != (key in built, built.get(key))
    ]
    want = Counter((name, UNCONDITIONAL) for name in calls)
    had, have = rules(source), rules(built)
    added, lost = have - had, had - have
    if extra := added - want:
        said.append(f"сверх исходного не из списка: {named(extra)}")
    if missing := sorted(name for name, _ in (want - added).elements()):
        said.append(f"вызова списка нет безусловным разрешением: {', '.join(missing)}")
    if lost:
        said.append(f"правило исходного потеряно или изменено: {named(lost)}")
    if already := sorted({name for name in calls if (name, UNCONDITIONAL) in had}):
        said.append(f"вызов списка уже разрешён в исходном безусловно: {', '.join(already)}")
    return said


def parse(source: bytes) -> dict[str, Any]:
    """Исходный профиль из байтов: объект JSON со списком `syscalls`, иначе отказ."""
    try:
        parsed = json.loads(source)
    except ValueError as error:
        raise BuildError(f"исходный профиль — не JSON: {error}") from error
    if not isinstance(parsed, dict) or not isinstance(parsed.get("syscalls"), list):
        raise BuildError("исходный профиль — не профиль seccomp: нет списка syscalls")
    return parsed


def build(source: bytes, *, digest: str = SOURCE_SHA256) -> bytes:
    """Собранный профиль: исходный плюс одно правило — безусловное разрешение `CALLS` в конце
    `syscalls`; запись — как у файла Docker (JSON с табуляцией), сборка повторяема побайтно.
    Отпечаток исходного не сошёлся или сверка `problems` не пуста — `BuildError`, профиля нет."""
    got = sha256(source)
    if got != digest:
        raise BuildError(
            f"отпечаток исходного профиля не сошёлся: ждали {digest}, пришёл {got} — профиля нет; "
            f"исходный — профиль Docker {DOCKER_TAG}: {SOURCE_URL}"
        )
    parsed = parse(source)
    built = copy.deepcopy(parsed)
    built["syscalls"].append({"names": list(CALLS), "action": ALLOW})
    if said := problems(parsed, built, CALLS):
        raise BuildError("собранный — не исходный плюс список: " + "; ".join(said))
    return json.dumps(built, indent="\t").encode()


def apparmor_profile(default: str) -> str:
    """Профиль AppArmor службы: профиль Docker по умолчанию (текст шаблона Docker с именем
    `docker-default`) под именем `APPARMOR_NAME` плюс строка `userns,` перед закрывающей скобкой
    профиля. Нет заголовка профиля или скобки, правило `userns` уже есть — `BuildError`."""
    if not re.search(rf"^profile {re.escape(DOCKER_APPARMOR_NAME)}\s", default, re.MULTILINE):
        raise BuildError(f"в профиле AppArmor нет заголовка «profile {DOCKER_APPARMOR_NAME}»")
    if re.search(r"^[^#\n]*\buserns\b", default, re.MULTILINE):
        raise BuildError("в профиле AppArmor Docker правило userns уже есть — список пересмотреть")
    lines = default.replace(DOCKER_APPARMOR_NAME, APPARMOR_NAME).splitlines(keepends=True)
    closing = [index for index, line in enumerate(lines) if line.strip() == "}"]
    if not closing:
        raise BuildError("в профиле AppArmor нет закрывающей скобки профиля")
    lines.insert(closing[-1], f"  {USERNS_RULE}\n")
    return "".join(lines)


def write_new(out: Path, data: bytes) -> None:
    """Пишет `out` новым файлом: временный того же каталога с `O_CREAT|O_EXCL|O_NOFOLLOW`, затем
    `os.replace` — подложенная на месте `out` ссылка заменяется файлом, её цель не тронута."""
    tmp = out.with_name(f".{out.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.replace(tmp, out)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def produce(source: Path, out: Path) -> str:
    """Собирает файл `out` из файла `source` и отдаёт отпечаток собранного; пишет, только если
    сошлись оба отпечатка. Отказ — `BuildError`."""
    try:
        raw = source.read_bytes()
    except OSError as error:
        raise BuildError(
            f"исходный профиль не прочитан: {source} — {error.strerror}; адрес — {SOURCE_URL}"
        ) from error
    built = build(raw)
    if (got := sha256(built)) != BUILT_SHA256:
        raise BuildError(
            f"отпечаток собранного профиля не сошёлся: ждали {BUILT_SHA256}, вышло {got} — "
            "профиля нет; список CALLS сменился без BUILT_SHA256?"
        )
    try:
        write_new(out, built)
    except OSError as error:
        raise BuildError(f"собранный профиль не записан: {out} — {error.strerror}") from error
    return got


def main(argv: Sequence[str]) -> int:
    """Сборка CI: `<исходный> <собранный>`; `--url` — адрес исходного. Отказ — причина в stderr,
    код не 0, файла нет."""
    if list(argv) == ["--url"]:
        print(SOURCE_URL)
        return 0
    if len(argv) != 2:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        got = produce(Path(argv[0]), Path(argv[1]))
    except BuildError as error:
        print(f"seccomp_browser: {error}", file=sys.stderr)
        return 1
    print(f"собран {argv[1]}: sha256 {got}; сверх профиля Docker {DOCKER_TAG}: {', '.join(CALLS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
