"""Правка настроек и ключей без HTTP (Ч1.12б): слова отказа устаревшего знака, имя настройки в итоге
и узнавание вышедшего предела ожидания. Порядок, замок и журнал — `test_api_settings.py`,
`test_api_keys.py` и `test_ops_settings.py`; номеров примеров у тестов нет.
"""

from __future__ import annotations

import masterkeys
import pytest
from settings_http_sample import three  # noqa: F401 -- фикстура по имени
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.settings import changes, keys
from ai_geo_audit.settings.values import Versioned

STALE = "ключ OpenAI уже изменили — перечитайте"


async def allowed(_: AsyncSession) -> None:
    """Допуск без условий: он здесь не предмет теста."""


async def test_a_stale_fingerprint_is_refused_in_words(
    session: AsyncSession, master_file: masterkeys.MasterFile
) -> None:
    """Знак не тот: запись и снятие отказывают словами с именем ключа, ключ прежний."""
    written = await keys.put_key(session, "openai", masterkeys.marker())
    for work in (
        changes.set_key(session, "openai", masterkeys.marker(), expected=None, guard=allowed),
        changes.drop_key(session, "openai", expected=None, guard=allowed),
    ):
        with pytest.raises(changes.KeyChanged) as stale:
            await work
        assert str(stale.value) == STALE
    assert await changes._fingerprint(session, "openai") == written.state.fingerprint


async def test_a_change_names_its_setting(
    three: None,  # noqa: F811 -- фикстура
    session: AsyncSession,
) -> None:
    """Итог правки называет настройку, прежнее и новое значение с версиями."""
    done = await changes.change_setting(session, "audits_parallel", 5, expected=0)
    assert done == changes.SettingChange("audits_parallel", Versioned(3, 0), Versioned(5, 1))


def test_a_number_has_nothing_added_or_removed() -> None:
    """«Прибыло и убыло» — только у списка: у числа оба пусты."""
    change = changes.SettingChange("audits_parallel", Versioned(3, 0), Versioned(5, 1))
    assert change.moved() == ([], [])


def test_a_base_error_without_a_code_is_not_a_wait() -> None:
    """Ошибка базы без кода — не вышедший предел ожидания, и узнавание само не падает."""
    assert changes.waited_out(DBAPIError("SELECT 1", {}, Exception("без кода"))) is False
