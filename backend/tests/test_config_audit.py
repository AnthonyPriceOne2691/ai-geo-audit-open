"""Ключи параметров аудита: разбор, отказ «ключ: причина» без значения, связи и чтение `need`.

Значения — из наборов `params_sample`; ожидания строятся от их констант. В отказах — имя ключа и
причина: введённого значения и границ из значений в тексте нет.
"""

from __future__ import annotations

import params_sample
import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from ai_geo_audit import config
from ai_geo_audit.refusal import invalid_settings

#: Ключ → поле `AuditSettings`: по имени переменной у поля, без второго списка.
#: Ключи параметров аудита — по набору, без обращения к модулю ключей при сборе: до кода тесты
#: краснеют на проверке, а не на импорте.
AUDIT_KEYS = [key for key in params_sample.KEYS if key.startswith("AUDIT_")]
#: Ключи правила оценки — свой разбор (`test_config_score.py`): не числа и не варианты.
SCORE_KEYS = ("AUDIT_SCORE_WEIGHTS", "AUDIT_SCORE_MIDDLE_SHARE")
#: Площадки профилей бренда — тоже свой разбор (`test_checks_navigation.py`).
OTHER_KEYS = ("AUDIT_PAGE_LIMITS", "AUDIT_PROFILE_HOSTS", *SCORE_KEYS)
NUMBER_KEYS = [key for key in AUDIT_KEYS if key not in OTHER_KEYS]


def fields() -> dict[str, str]:
    """Ключ → поле `AuditSettings`: по имени переменной у поля, в момент вызова."""
    return {str(f.validation_alias): name for name, f in config.AuditSettings.model_fields.items()}


NOT_NUMBER = "не целое больше нуля"
NOT_VARIANTS = "не список целых больше нуля через запятую"
BAD_NUMBERS = ["два", "0", "-3", "1.5", "CHANGE_ME", "+4", "4 4", "4_0", "٣"]
BAD_VARIANTS = ["два,три", ",", "5,,7", "5,0", "5;7", "5, 7_0"]
#: Умолчание лимита вне вариантов набора `ONE` — вход примера A905.
NOT_A_VARIANT = 300


def refusal(invalid: ValidationError) -> list[str]:
    """Строки причин текста отказа процесса — без строки с именем процесса."""
    return invalid_settings("api", invalid).splitlines()[1:]


def test_the_audit_keys_are_config_names() -> None:
    """Ключей параметров аудита тринадцать — шесть параметров, два правила оценки, четыре прогноза
    срока и площадки профилей бренда, все — у полей `AuditSettings`; класс — в `DOMAINS`: имена
    видят `env_names()` и сверка образца окружения."""
    assert sorted(AUDIT_KEYS) == sorted(fields()) and len(fields()) == 13
    assert config.AuditSettings in config.DOMAINS
    assert set(fields()) <= set(config.env_names())


def test_the_two_samples_differ_in_every_key() -> None:
    """Наборы расходятся в каждом ключе: тест на обоих наборах судит каждый ключ."""
    one, two = params_sample.ONE.env(), params_sample.TWO.env()
    assert [key for key in params_sample.KEYS if one[key] == two[key]] == []


@pytest.mark.parametrize("sample", [params_sample.ONE, params_sample.TWO], ids=["one", "two"])
def test_each_key_reads_as_its_sample(
    monkeypatch: pytest.MonkeyPatch, sample: params_sample.Sample
) -> None:
    """Два набора — разный исход: `need` отдаёт каждый ключ своего набора в разобранном виде,
    варианты — кортежем в порядке записи."""
    params_sample.use(monkeypatch, sample)
    names = fields().values()
    got = {name: config.need(config.audit, name) for name in names}
    assert got == {name: getattr(sample, name) for name in names}


def test_the_sample_before_each_test_is_a_copy_of_one_object(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Без номера: набор перед тестом — копия объекта, собранного один раз на процесс, и равен
    свежей сборке. Разбор ключей из каждого теста не зовётся, правка объекта соседу не видна."""
    before, fresh = config.audit, config.AuditSettings()
    built: list[None] = []
    monkeypatch.setattr(config, "AuditSettings", lambda: built.append(None))
    params_sample.start(monkeypatch)
    assert (config.audit == before == fresh, config.audit is before, built) == (True, False, [])
    assert params_sample.variables() == tuple(config.env_names())


def test_need_reads_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Копий значения нет: подмена `config.audit` видна следующему же чтению."""
    before = config.need(config.audit, "parallel_max")
    params_sample.use(monkeypatch, params_sample.TWO)
    assert (before, config.need(config.audit, "parallel_max")) == (
        params_sample.ONE.parallel_max,
        params_sample.TWO.parallel_max,
    )


@pytest.mark.parametrize("key", AUDIT_KEYS)
def test_an_unset_key_builds_the_config_and_is_refused_at_reading(
    monkeypatch: pytest.MonkeyPatch, key: str
) -> None:
    """Вне боя процесс без ключа собирает конфиг; чтение ключа — отказ «не задан `<ключ>`»."""
    params_sample.unset(monkeypatch, key)
    with pytest.raises(config.NotSetError) as unset:
        config.need(config.audit, fields()[key])
    assert unset.value.args == (f"не задан `{key}`",)


@pytest.mark.parametrize("key", AUDIT_KEYS)
def test_an_empty_key_is_unset(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    """Пустая строка — «не задан», как пустая строка ключа в образце окружения."""
    monkeypatch.setenv(key, "")
    with pytest.raises(config.NotSetError):
        config.need(config.AuditSettings(), fields()[key])


@pytest.mark.parametrize("raw", BAD_NUMBERS)
@pytest.mark.parametrize("key", NUMBER_KEYS)
def test_a903_a_bad_number_is_refused_by_key_without_the_value(
    monkeypatch: pytest.MonkeyPatch, key: str, raw: str
) -> None:
    """A903: не целое больше нуля — отказ сборки конфига: имя ключа и причина, введённого нет;
    знак, пробел, подчёркивание и не ASCII-цифры — тоже отказ."""
    monkeypatch.setenv(key, raw)
    with pytest.raises(ValidationError) as bad:
        config.AuditSettings()
    assert refusal(bad.value) == [f"  {key} — {NOT_NUMBER}"]
    assert raw not in invalid_settings("api", bad.value)


@pytest.mark.parametrize("raw", BAD_VARIANTS)
def test_bad_variants_are_refused_without_the_value(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    """Варианты — целые больше нуля через запятую; иное — отказ с именем ключа, без значения."""
    monkeypatch.setenv("AUDIT_PAGE_LIMITS", raw)
    with pytest.raises(ValidationError) as bad:
        config.AuditSettings()
    assert refusal(bad.value) == [f"  AUDIT_PAGE_LIMITS — {NOT_VARIANTS}"]


def test_repeated_variants_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Повтор варианта — отказ «варианты повторяются»: выбор из списка с повтором неоднозначен."""
    first = params_sample.ONE.page_limits[0]
    monkeypatch.setenv("AUDIT_PAGE_LIMITS", f"{first},{first}")
    with pytest.raises(ValidationError) as bad:
        config.AuditSettings()
    assert refusal(bad.value) == ["  AUDIT_PAGE_LIMITS — варианты повторяются"]


def test_a905_a_default_outside_the_variants_is_refused_naming_both_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A905: набор `ONE`, умолчание лимита не из его вариантов — отказ: названы оба ключа, чисел
    нет."""
    assert NOT_A_VARIANT not in params_sample.ONE.page_limits
    monkeypatch.setenv("AUDIT_PAGE_LIMIT_DEFAULT", str(NOT_A_VARIANT))
    with pytest.raises(ValidationError) as bad:
        config.AuditSettings()
    assert refusal(bad.value) == [
        "  AUDIT_PAGE_LIMIT_DEFAULT — не из вариантов `AUDIT_PAGE_LIMITS`"
    ]


def test_a904_a_parallel_default_above_the_max_is_refused_naming_both_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A904: умолчание одновременных больше предела — отказ: названы оба ключа, чисел нет. Равное
    пределу — годно."""
    monkeypatch.setenv("AUDIT_PARALLEL_DEFAULT", str(params_sample.ONE.parallel_max + 1))
    with pytest.raises(ValidationError) as bad:
        config.AuditSettings()
    assert refusal(bad.value) == ["  AUDIT_PARALLEL_DEFAULT — больше предела `AUDIT_PARALLEL_MAX`"]
    monkeypatch.setenv("AUDIT_PARALLEL_DEFAULT", str(params_sample.ONE.parallel_max))
    assert config.need(config.AuditSettings(), "parallel_default") == params_sample.ONE.parallel_max


@pytest.mark.parametrize(
    ("dependent", "other", "value"),
    [
        ("AUDIT_PAGE_LIMIT_DEFAULT", "AUDIT_PAGE_LIMITS", max(params_sample.ONE.page_limits) + 1),
        ("AUDIT_PARALLEL_DEFAULT", "AUDIT_PARALLEL_MAX", params_sample.ONE.parallel_max + 1),
    ],
)
def test_a_link_is_not_judged_while_the_other_key_is_unset(
    monkeypatch: pytest.MonkeyPatch, dependent: str, other: str, value: int
) -> None:
    """Связь судится только при обоих заданных: без второго ключа умолчание читается как есть, а
    второй ключ — отказ «не задан» при своём чтении; пара одновременных — A934."""
    monkeypatch.setenv(dependent, str(value))
    params_sample.unset(monkeypatch, other)
    assert config.need(config.audit, fields()[dependent]) == value
    with pytest.raises(config.NotSetError) as unset:
        config.need(config.audit, fields()[other])
    assert unset.value.args == (f"не задан `{other}`",)


@given(st.lists(st.integers(min_value=1, max_value=10**9), min_size=1, max_size=20, unique=True))
def test_any_variants_without_repeats_read_back_in_order(values: list[int]) -> None:
    """Любые разные целые больше нуля читаются кортежем в порядке записи; умолчание снято — его
    связь с вариантами судит свой тест."""
    settings = config.AuditSettings(
        AUDIT_PAGE_LIMITS=",".join(map(str, values)), AUDIT_PAGE_LIMIT_DEFAULT=None
    )
    assert config.need(settings, "page_limits") == tuple(values)


@given(st.integers(max_value=0))
def test_no_number_below_one_passes(value: int) -> None:
    """Ни одно целое меньше единицы не проходит ключ-число: отказ без значения."""
    with pytest.raises(ValidationError) as bad:
        config.AuditSettings(AUDIT_PARALLEL_MAX=str(value))
    assert refusal(bad.value) == [f"  AUDIT_PARALLEL_MAX — {NOT_NUMBER}"]


#: Ключи прогноза срока — имена спеки Ч3.7, по паре на режим.
FORECAST = [
    "AUDIT_FORECAST_URGENT_BASE_SECONDS",
    "AUDIT_FORECAST_URGENT_PAGE_MS",
    "AUDIT_FORECAST_ECONOMY_BASE_SECONDS",
    "AUDIT_FORECAST_ECONOMY_PAGE_MS",
]
#: Ключи, что читают и api, и worker сверх одновременных: правило оценки и прогноз срока.
READ_BY_BOTH = (*SCORE_KEYS, *FORECAST)


#: Негодные записи примера A1731 — сверх общих `BAD_NUMBERS`.
A1731_BAD = ["0", "-1", "1.5", "١٢", "1_0"]


@pytest.mark.parametrize("key", FORECAST)
def test_a1731_forecast_keys_parse_like_audit_params_and_refuse_without_value(
    monkeypatch: pytest.MonkeyPatch, key: str
) -> None:
    """A1731: ключ прогноза — поле `AuditSettings` и ключ наборов; не задан — сборка проходит,
    чтение — «не задан `<ключ>`»; «» — не задан; «0», «-1», «1.5», «١٢», «1_0» — отказ сборки
    «ключ — не целое больше нуля» без записи; «7» — 7."""
    assert key in fields() and key in params_sample.KEYS
    name = fields()[key]
    params_sample.unset(monkeypatch, key)
    with pytest.raises(config.NotSetError) as unset:
        config.need(config.audit, name)
    monkeypatch.setenv(key, "")
    with pytest.raises(config.NotSetError):
        config.need(config.AuditSettings(), name)
    refused = {}
    for raw in A1731_BAD:
        monkeypatch.setenv(key, raw)
        with pytest.raises(ValidationError) as bad:
            config.AuditSettings()
        refused[raw] = (refusal(bad.value), raw in invalid_settings("api", bad.value))
    monkeypatch.setenv(key, "7")
    assert unset.value.args == (f"не задан `{key}`",)
    assert refused == {raw: ([f"  {key} — {NOT_NUMBER}"], False) for raw in A1731_BAD}
    assert config.need(config.AuditSettings(), name) == 7
