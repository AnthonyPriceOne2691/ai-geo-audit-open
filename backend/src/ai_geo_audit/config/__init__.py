"""Типизированный конфиг — единственный вход к настройкам; `os.getenv` вне пакета запрещён.

Экземпляры создаются при импорте: конфиг читается на старте, и ошибка видна там же.
"""

from __future__ import annotations

from ai_geo_audit.config._base import Settings
from ai_geo_audit.config.audit_params import AuditSettings, NotSetError, need, protocol_limits
from ai_geo_audit.config.crawl import CrawlSettings
from ai_geo_audit.config.domains import (
    AccessSettings,
    AlertSettings,
    ApiSettings,
    AppSettings,
    KeySettings,
    LogSettings,
    StorageSettings,
    WorkerSettings,
)
from ai_geo_audit.config.login import LoginSettings
from ai_geo_audit.config.render_limits import RenderSettings
from ai_geo_audit.config.report import ReportSettings
from ai_geo_audit.config.speed import PsiSettings

app = AppSettings()
storage = StorageSettings()
access = AccessSettings()
#: Настройки входа — `sign_in`, а не `login`: имя `login` у пакета — его модуль `config/login.py`,
#: и экземпляр с тем же именем подменил бы модуль у `import ai_geo_audit.config.login as …`.
sign_in = LoginSettings()
keys = KeySettings()
logs = LogSettings()
api = ApiSettings()
alerts = AlertSettings()
crawl = CrawlSettings()
worker = WorkerSettings()
audit = AuditSettings()
psi = PsiSettings()
render = RenderSettings()
reports = ReportSettings()

DOMAINS: tuple[type[Settings], ...] = (
    AppSettings,
    StorageSettings,
    AccessSettings,
    LoginSettings,
    KeySettings,
    LogSettings,
    ApiSettings,
    AlertSettings,
    CrawlSettings,
    WorkerSettings,
    AuditSettings,
    PsiSettings,
    RenderSettings,
    ReportSettings,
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
    "LoginSettings",
    "NotSetError",
    "PsiSettings",
    "RenderSettings",
    "ReportSettings",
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
    "psi",
    "render",
    "reports",
    "sign_in",
    "storage",
    "worker",
]
