"""Ключ замера скорости (A1062): настройки сервиса, затем окружение сервера; нет нигде и заглушка
образца — «не задан»; испорченный ключ настроек окружение не подменяет."""

from __future__ import annotations

from pathlib import Path

import masterkeys
import pytest
from psi_fakes import psi_set
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.logs.setup import MASK, redact
from ai_geo_audit.settings import keys
from ai_geo_audit.speed.store import psi_key

pytestmark = pytest.mark.usefixtures("master_file")

NO_KEY = "ключ PageSpeed Insights не задан: впишите его в настройках или в окружение сервера"
#: Ключ настроек и ключ окружения — выдуманные метки.
K1, K2 = "speed-label-from-settings-01", "speed-label-from-environment-02"


async def saved(session: AsyncSession, value: str) -> str:
    """Записать ключ в настройки; его отпечаток."""
    written = await keys.put_key(session, "pagespeed", value)
    assert written.state.fingerprint is not None
    return written.state.fingerprint


@pytest.mark.parametrize("environment", ["", K2], ids=["only-settings", "both"])
async def test_a1062_key_from_settings_then_environment(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, environment: str
) -> None:
    """A1062: ключ в настройках — он, источник «настройки» и отпечаток записи; ключ окружения рядом
    не берётся, но в журнале закрыт меткой."""
    psi_set(monkeypatch, key=SecretStr(environment))
    fingerprint = await saved(session, K1)
    key = await psi_key(session)
    assert (key.value, key.source, key.fingerprint) == (K1, "settings", fingerprint)
    assert K1 not in repr(key)
    assert redact(f"a {environment} b") == (f"a {MASK} b" if environment else "a  b")


async def test_a1062_key_from_the_environment(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1062: в настройках ключа нет — из окружения: источник «окружение», отпечаток — тот же, что
    дала бы запись этого значения в настройки; значение — в вычистке журнала."""
    psi_set(monkeypatch, key=SecretStr(K2))
    key = await psi_key(session)
    assert (key.value, key.source) == (K2, "env")
    assert (K2 in repr(key), redact(K2)) == (False, MASK)
    assert key.fingerprint == await saved(session, K2)


@pytest.mark.parametrize("environment", ["", "CHANGE_ME", "CHANGE_ME_later"])
async def test_a1062_no_key_anywhere_is_said_in_words(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, environment: str
) -> None:
    """A1062: ключа нет ни в настройках, ни в окружении; заглушка образца — не ключ."""
    psi_set(monkeypatch, key=SecretStr(environment))
    with pytest.raises(keys.KeyMissing) as missing:
        await psi_key(session)
    assert missing.value.args == (NO_KEY,)


async def test_a1062_unreadable_key_is_not_replaced_by_the_environment(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A1062: ключ настроек зашифрован чужим мастер-ключом — отказ наружу, ключ окружения не
    берётся: испорченное чинят, а не обходят."""
    await saved(session, K1)
    other = masterkeys.write(tmp_path / "other.key", [masterkeys.line()])
    masterkeys.use(monkeypatch, other)
    psi_set(monkeypatch, key=SecretStr(K2))
    with pytest.raises(keys.KeyUnreadable):
        await psi_key(session)
