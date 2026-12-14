"""Флаги запуска Chromium, что выключают его песочницу или её часть, — для тестов службы и стенда.
Список ведут тесты, а не код службы: служба его не импортирует."""

SANDBOX_OFF = (
    "--no-sandbox",
    "--disable-namespace-sandbox",
    "--disable-seccomp-filter-sandbox",
    "--single-process",
    "--no-zygote",
)
