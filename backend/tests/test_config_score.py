"""Ключи правила оценки: веса уровней важности (`AUDIT_SCORE_WEIGHTS`) и доля веса у «Внимания»
(`AUDIT_SCORE_MIDDLE_SHARE`). Негодная запись — отказ сборки конфига «ключ — причина» без введённого
значения; доля — только запись «0.ddd» строго между нулём и единицей, без двоичной дроби. Значения —
из наборов `params_sample`."""

from __future__ import annotations

import params_sample
import pytest
from pydantic import ValidationError

from ai_geo_audit import config
from ai_geo_audit.config import audit_params
from ai_geo_audit.reference.models import Importance
from ai_geo_audit.refusal import invalid_settings

WEIGHTS, SHARE = "AUDIT_SCORE_WEIGHTS", "AUDIT_SCORE_MIDDLE_SHARE"
BAD_WEIGHTS = {
    "not-json": "веса",
    "list": "[4, 2]",
    "empty": "{}",
    "zero": '{"critical": 0}',
    "true": '{"critical": true}',
    "fraction": '{"critical": 1.5}',
    "text": '{"critical": "4"}',
    "repeated-level": '{"critical": 4, "critical": 5}',
    "nan": '{"critical": NaN}',
}
#: Веса годны, а уровни — не перечисление важности: пропуск, лишний, чужая буква.
BAD_LEVELS = {
    "missing": '{"critical": 9, "important": 5}',
    "extra": '{"critical": 9, "important": 5, "low": 4, "extra": 1}',
    "upper": '{"Critical": 9, "important": 5, "low": 4}',
}
BAD_SHARES = {
    "zero": "0",
    "zero-fraction": "0.000",
    "one": "1.0",
    "slash": "3/8",
    "exponent": "0.375e0",
    "no-leading-zero": ".375",
    "no-digits": "0.",
    "negative": "-0.375",
    "nan": "nan",
    "comma": "0,375",
}


def refusal(invalid: ValidationError) -> list[str]:
    """Строки причин текста отказа процесса — без строки с именем процесса."""
    return invalid_settings("api", invalid).splitlines()[1:]


@pytest.mark.parametrize("raw", BAD_WEIGHTS.values(), ids=BAD_WEIGHTS.keys())
def test_bad_weights_are_refused_by_key_without_the_value(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    """Без номера: веса — не объект «уровень — целое больше нуля» (список, пустой объект, ноль,
    логическое, дробь, текст, повтор уровня, `NaN`) — отказ сборки с именем ключа, введённого в
    тексте нет."""
    monkeypatch.setenv(WEIGHTS, raw)
    with pytest.raises(ValidationError) as bad:
        config.AuditSettings()
    assert refusal(bad.value) == [f"  {WEIGHTS} — {audit_params.NOT_WEIGHTS}"]


@pytest.mark.parametrize("raw", BAD_LEVELS.values(), ids=BAD_LEVELS.keys())
def test_weights_not_by_importance_levels_are_refused_by_key(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    """Без номера: веса без одного уровня важности, с лишним или с чужой буквой в имени — отказ
    сборки с именем ключа и нужными уровнями из перечисления важности; введённого в тексте нет."""
    monkeypatch.setenv(WEIGHTS, raw)
    with pytest.raises(ValidationError) as bad:
        config.AuditSettings()
    needed = ", ".join(level.value for level in Importance)
    assert refusal(bad.value) == [f"  {WEIGHTS} — нужны веса уровней {needed} — все и без лишних"]


@pytest.mark.parametrize("raw", BAD_SHARES.values(), ids=BAD_SHARES.keys())
def test_bad_share_is_refused_by_key_without_the_value(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    """Без номера: доля не вида «0.ddd» строго больше нуля — ноль, единица, дробь через черту,
    показатель, без нуля или цифр, знак, `nan`, запятая — отказ сборки с именем ключа, без
    значения."""
    monkeypatch.setenv(SHARE, raw)
    with pytest.raises(ValidationError) as bad:
        config.AuditSettings()
    assert refusal(bad.value) == [f"  {SHARE} — {audit_params.NOT_SHARE}"]


@pytest.mark.parametrize("sample", [params_sample.ONE, params_sample.TWO], ids=["one", "two"])
def test_rule_keys_read_as_their_sample(
    monkeypatch: pytest.MonkeyPatch, sample: params_sample.Sample
) -> None:
    """Без номера: оба набора — веса читаются словарём уровней, доля — своей записью «0.ddd»; два
    набора — разные правила."""
    params_sample.use(monkeypatch, sample)
    got = (
        config.need(config.audit, "score_weights"),
        config.need(config.audit, "score_middle_share"),
    )
    assert got == (sample.score_weights, sample.score_middle_share)


def test_share_spaces_at_the_edges_are_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    """Без номера: пробелы по краям доли не мешают — чтение отдаёт запись без них."""
    monkeypatch.setenv(SHARE, f" {params_sample.ONE.score_middle_share} ")
    assert config.need(config.AuditSettings(), "score_middle_share") == "0.375"


@pytest.mark.parametrize(
    ("key", "field"), [(WEIGHTS, "score_weights"), (SHARE, "score_middle_share")]
)
def test_unset_rule_key_is_refused_at_reading(
    monkeypatch: pytest.MonkeyPatch, key: str, field: str
) -> None:
    """Без номера: ключ правила оценки не задан — сборка идёт, чтение — `NotSetError` с именем."""
    params_sample.unset(monkeypatch, key)
    with pytest.raises(config.NotSetError, match=key):
        config.need(config.audit, field)
