"""Настройка файла отчёта: где лежит стоп-лист продукта (Ч5.6в).

Список — файл вне репозитория: worker получает его томом только для чтения. Путь — не секрет, записи
списка — да: их читает только `reports.setting`, здесь списка нет."""

from __future__ import annotations

from pydantic import Field

from ai_geo_audit.config._base import Settings


class ReportSettings(Settings):
    """Путь к стоп-листу; пусто — не задан: файлы отчётов не выходят, процесс работает."""

    stoplist_file: str = Field("", validation_alias="REPORT_STOPLIST_FILE")
