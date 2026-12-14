"""Типизированный конфиг — единственный вход к настройкам; `os.getenv` вне пакета запрещён.

Экземпляры создаются при импорте: конфиг читается на старте, и ошибка видна там же.
"""

from __future__ import annotations

from ai_geo_audit.config._base import Settings
from ai_geo_audit.config.audit_params import AuditSettings, NotSetError, need, protocol_limits
from ai_geo_audit.config.domains import (
    AccessSettings,
    AlertSettings,
    ApiSettings,
    AppSettings,
    CrawlSettings,
    KeySettings,
    LogSettings,
    StorageSettings,
    WorkerSettings,
)
from ai_geo_audit.config.render_limits import RenderSettings

app = AppSettings()
storage = StorageSettings()
access = AccessSettings()
keys = KeySettings()
logs = LogSettings()
api = ApiSettings()
alerts = AlertSettings()
crawl = CrawlSettings()
worker = WorkerSettings()
audit = AuditSettings()
render = RenderSettings()

DOMAINS: tuple[type[Settings], ...] = (
    AppSettings,
    StorageSettings,
    AccessSettings,
    KeySettings,
    LogSettings,
    ApiSettings,
    AlertSettings,
    CrawlSettings,
    WorkerSettings,
    AuditSettings,
    RenderSettings,
)


def env_names() -> list[str]:
    """Имена всех переменных окружения, которые читает конфиг."""
    return sorted(str(f.validation_alias) for d in DOMAINS for f in d.model_fields.values())


__all__ = [
    "DOMAINS",
    "AccessSettings",
    "AlertSettings",
    "ApiSettings",
    "AppSettings",
    "AuditSettings",
    "CrawlSettings",
    "KeySettings",
    "LogSettings",
    "NotSetError",
    "RenderSettings",
    "Settings",
    "StorageSettings",
    "WorkerSettings",
    "access",
    "alerts",
    "api",
    "app",
    "audit",
    "crawl",
    "env_names",
    "keys",
    "logs",
    "need",
    "protocol_limits",
    "render",
    "storage",
    "worker",
]
