"""Настройки PSI (A1061): умолчания, список стратегий, отказ на старте словами, ключ — секрет по
типу и заглушкой в образце окружения.

Сверх примера — без номера: границы каждой числовой настройки с обеих сторон."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from psi_fakes import K
from pydantic import ValidationError

from ai_geo_audit import config
from ai_geo_audit.refusal import invalid_settings

ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"


def test_a1061_defaults_without_environment() -> None:
    """A1061: без окружения — срок 120 с, стратегия `mobile`, три попытки, пауза 60 с, предел
    этапа 900 и 3600 с, ключ пустой."""
    psi = config.PsiSettings()
    assert (
        psi.seconds,
        psi.strategies,
        psi.attempts,
        psi.retry_seconds,
        psi.stage_seconds_urgent,
        psi.stage_seconds_economy,
        psi.key.get_secret_value(),
    ) == (120, ("mobile",), 3, 60, 900, 3600, "")


def test_a1061_strategies_without_repeats_in_fixed_order(monkeypatch: pytest.MonkeyPatch) -> None:
    """A1061: `desktop,mobile,mobile` — `mobile`, `desktop`: без повторов, в своём порядке."""
    monkeypatch.setenv("PSI_STRATEGIES", "desktop,mobile,mobile")
    assert config.PsiSettings().strategies == ("mobile", "desktop")


@pytest.mark.parametrize(
    ("raw", "why"),
    [
        ("tablet", "стратегии PageSpeed — mobile и desktop через запятую, а не «tablet»"),
        ("", "пусто — назовите mobile, desktop или обе через запятую"),
    ],
)
def test_a1061_unknown_or_empty_strategies_refuse_start(
    monkeypatch: pytest.MonkeyPatch, raw: str, why: str
) -> None:
    """A1061: `tablet` и пустое — отказ на старте словами, с именем переменной."""
    monkeypatch.setenv("PSI_STRATEGIES", raw)
    with pytest.raises(ValidationError) as caught:
        config.PsiSettings()
    assert invalid_settings("worker", caught.value).split("\n")[1:] == [f"  PSI_STRATEGIES — {why}"]


def test_a1061_key_is_a_secret_named_in_env_and_example(monkeypatch: pytest.MonkeyPatch) -> None:
    """A1061: ключ — в `env_names()` и в блоке процесса образца заглушкой; в `repr` домена с
    заданным ключом ключа нет."""
    monkeypatch.setenv("PAGESPEED_API_KEY", K)
    psi = config.PsiSettings()
    assert psi.key.get_secret_value() == K
    assert K not in repr(psi)
    assert "PAGESPEED_API_KEY" in config.env_names()
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert re.search(r"(?m)^PAGESPEED_API_KEY=CHANGE_ME$", text)


@pytest.mark.parametrize(
    ("name", "good", "bad"),
    [
        ("PSI_SECONDS", ("10", "300"), ("9.5", "300.5")),
        ("PSI_ATTEMPTS", ("1", "5"), ("0", "6")),
        ("PSI_RETRY_SECONDS", ("1", "600"), ("0.5", "600.5")),
        ("PSI_STAGE_SECONDS_URGENT", ("60", "86400"), ("59.5", "86400.5")),
        ("PSI_STAGE_SECONDS_ECONOMY", ("60", "86400"), ("59.5", "86400.5")),
    ],
)
def test_numeric_settings_bounds(
    monkeypatch: pytest.MonkeyPatch, name: str, good: tuple[str, str], bad: tuple[str, str]
) -> None:
    """Без номера: границы годны, шаг за ними — отказ с именем переменной; у целого — на единицу,
    иначе отказал бы разбор, а не граница."""
    for value in good:
        monkeypatch.setenv(name, value)
        config.PsiSettings()
    for value in bad:
        monkeypatch.setenv(name, value)
        with pytest.raises(ValidationError) as caught:
            config.PsiSettings()
        assert invalid_settings("worker", caught.value).split("\n")[1].startswith(f"  {name} — ")
