"""Имена из списков проверки старта для оракула стека: шаг A64 сверяет их со списками пакета в
образе, сборка кладёт под каждым именем свою метку. Только данные, порядок — по алфавиту.
"""

from __future__ import annotations

BUILD_ARG_NAMES = (
    "ALERT_TELEGRAM_BOT_TOKEN",
    "ALERT_TELEGRAM_CHAT_ID",
    "API_TRUSTED_PROXIES",
    "AUDIT_COMPETITORS_MAX",
    "AUDIT_FORECAST_ECONOMY_BASE_SECONDS",
    "AUDIT_FORECAST_ECONOMY_PAGE_MS",
    "AUDIT_FORECAST_URGENT_BASE_SECONDS",
    "AUDIT_FORECAST_URGENT_PAGE_MS",
    "AUDIT_PAGE_LIMITS",
    "AUDIT_PAGE_LIMIT_DEFAULT",
    "AUDIT_PARALLEL_DEFAULT",
    "AUDIT_PARALLEL_MAX",
    "AUDIT_PRIORITY_PAGES_MAX",
    "AUDIT_PROFILE_HOSTS",
    "AUDIT_SCORE_MIDDLE_SHARE",
    "AUDIT_SCORE_WEIGHTS",
    "CRAWL_ECONOMY_PAUSE_SECONDS",
    "CRAWL_PAGE_HREFS_MAX",
    "DATABASE_URL",
    "JWT_SECRET",
    "KEYS_MASTER_KEY_FILE",
    "REDIS_URL",
)
