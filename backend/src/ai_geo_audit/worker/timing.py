"""Совместимость прежнего импорта запаса времени исполнителя."""

# Явный реэкспорт сохраняет совместимость прежнего пути импорта для исполнителя и обхода.
from ai_geo_audit.audits.timing import ANSWER_MARGIN_SECONDS as ANSWER_MARGIN_SECONDS  # noqa: PLC0414
