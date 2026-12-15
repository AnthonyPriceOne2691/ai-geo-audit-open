"""Флаги запуска Chromium, что выключают его песочницу или её часть, — для тестов службы и стенда.
Список ведут тесты, а не код службы: служба его не импортирует."""

import re

SANDBOX_OFF = (
    "--no-sandbox",
    "--disable-namespace-sandbox",
    "--disable-seccomp-filter-sandbox",
    "--single-process",
    "--no-zygote",
)


def turned_off(text: str) -> list[str]:
    """Флаги `SANDBOX_OFF`, что стоят в тексте отдельным словом — `--флаг` или `--флаг=…`.
    Сверка подстрокой ловила `--no-zygote-sandbox`: так Chromium сам запускает второй zygote, для
    GPU и служб, а не рендереров, — это другой флаг, не `--no-zygote` (проба 2026-12-14)."""
    return [
        flag for flag in SANDBOX_OFF if re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", text)
    ]
