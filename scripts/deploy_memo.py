"""Памятка выката `deploy/README.md` — источник команд для шагов оракула и репетиции по реестру
(6в, срез 5; A213): блоки ```` ```sh id=<имя> ```` — команды, которые шаг берёт из памятки, а не
копией; блоки ```` ```text id=<имя> code=<код> ```` — ожидаемый вывод разового наблюдения. Суд —
код выхода, ожидаемые строки подряд (прочие строки докера не в счёт), ни `Traceback`, ни
подменённого значения. `psql` в команде наблюдения — отказ разбора: база — движком сервиса.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

MEMO = Path(__file__).resolve().parents[1] / "deploy" / "README.md"
#: Блок памятки с меткой: язык, имя, код ожидаемого выхода (у `text`) и тело.
FENCE = re.compile(r"^```(\w+) id=([a-z0-9-]+)(?: code=(!?\d+))?\n(.*?)^```$", re.M | re.S)
#: Вступление сценариев — корень сервиса и `dc` с набором файлов скрипта выката.
PREAMBLE = "compose"
OBSERVE, RESTORE = "observe-", "restore-"
#: Подменённое значение — присваивание `имя='значение'` в команде.
ASSIGNED = re.compile(r"(?<![\w$])[A-Za-z_]\w*='([^']*)'")
#: Место для значения в команде рецепта — `<имя>`; `<<'EOF'` here-doc — не место.
PLACE = re.compile(r"(?<![<\w])<([^<>'\n]+)>")


class MemoError(ValueError):
    """Памятка не разбирается: нет блока, нет ожидаемого вывода, `psql` в наблюдении."""


@dataclass(frozen=True)
class Observation:
    """Разовое наблюдение: имя, команда, ожидаемый код (`0`, `1` или `!0` — не 0) и строки."""

    name: str
    command: str
    code: str
    expected: tuple[str, ...]


def blocks(text: str) -> dict[tuple[str, str], tuple[str | None, str]]:
    """Блоки с меткой по (язык, имя): код ожидаемого выхода и тело."""
    return {(m[1], m[2]): (m[3], m[4]) for m in FENCE.finditer(text)}


def command(text: str, name: str) -> str:
    """Тело блока ```` ```sh id=<name> ````; нет — отказ."""
    try:
        return blocks(text)["sh", name][1]
    except KeyError:
        raise MemoError(f"нет команды в памятке: {name}") from None


def observations(text: str) -> list[Observation]:
    """Наблюдения по порядку памятки: команда и ожидаемый вывод с кодом. Нет ожидаемого вывода
    или кода — отказ; `psql` в команде — отказ."""
    found = blocks(text)
    seen: list[Observation] = []
    for (lang, name), (_, body) in found.items():
        if lang != "sh" or not name.startswith(OBSERVE):
            continue
        code, expected = found.get(("text", name), (None, ""))
        if code is None or not expected.strip():
            raise MemoError(f"нет ожидаемого вывода: {name}")
        if re.search(r"\bpsql\b", body):
            raise MemoError(f"psql в команде наблюдения: {name}")
        seen.append(Observation(name, body, code, tuple(expected.rstrip("\n").split("\n"))))
    return seen


def injected(text: str) -> list[str]:
    """Подменённые значения команды — присваивания `имя='значение'`, непустые; у адреса с паролем
    — и сам пароль: утечка пароля без адреса — тоже утечка."""
    found: list[str] = []
    for value in filter(None, ASSIGNED.findall(text)):
        found.append(value)
        if "://" in value and (secret := urlsplit(value).password):
            found.append(secret)
    return found


def script(text: str, body: str) -> str:
    """Сценарий `bash`: вступление памятки и команда; вывод — один поток по порядку (`exec 2>&1`),
    иначе строки отказа и шум докера в stderr не сверить «подряд»; без `set -e` — отказ процесса
    наблюдения — ожидаемый код, а не обрыв сценария."""
    return f"set -u\nexec 2>&1\n{command(text, PREAMBLE)}{body}"


def recipe(text: str, values: Mapping[str, str]) -> list[tuple[str, str]]:
    """Рецепт восстановления — блоки `restore-*` по порядку памятки, места `<имя>` — значениями
    `values`; место без значения — отказ."""
    steps: list[tuple[str, str]] = []
    for (lang, name), (_, body) in blocks(text).items():
        if lang != "sh" or not name.startswith(RESTORE):
            continue
        if missing := [p for p in PLACE.findall(body) if p not in values]:
            raise MemoError(f"не заполнено: <{missing[0]}> в {name}")
        steps.append((name, PLACE.sub(lambda m: values[m[1]], body)))
    return steps


def judge(obs: Observation, code: int, output: str) -> list[str]:
    """Суд наблюдения: код, ожидаемые строки подряд, ни `Traceback`, ни подменённого значения
    словом целиком — кусок имени контейнера не в счёт. Ответ — причины красного, пусто — зелёное."""
    problems: list[str] = []
    if obs.code.startswith("!"):
        if code == int(obs.code[1:]):
            problems.append(f"код {code}, ждали не {obs.code[1:]}")
    elif code != int(obs.code):
        problems.append(f"код {code}, ждали {obs.code}")
    lines, want = [line.rstrip() for line in output.splitlines()], list(obs.expected)
    if not any(lines[i : i + len(want)] == want for i in range(len(lines) - len(want) + 1)):
        problems.append("ожидаемых строк подряд нет")
    if "Traceback" in output:
        problems.append("Traceback в выводе")
    bounded = (rf"(?<![\w.-]){re.escape(value)}(?![\w.-])" for value in injected(obs.command))
    if any(re.search(pattern, output) for pattern in bounded):
        problems.append("подменённое значение в выводе")
    return problems
