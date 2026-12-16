"""Сверка `deploy.py verify` и служба browser (Ч4.7а, К8, К9): ключ поколения в окружении
контейнера даёт процесс compose при выкате и сбросе — в итоговом конфиге его значения нет, сверка 6
его мимо и ключа не говорит; прочие переменные browser сверяются как у всех.

Без Docker и без сети: машина и ответы — подставные (`deploy_fakes`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from browser_fakes import reset_tool
from deploy_fakes import PROCESS_VALUE, tool
from test_deploy_up import rows
from test_deploy_verify import GREEN, NO_RECORD, STORAGE, edit_config, fresh, verify

#: Ход удачной сверки без флагов.
GOOD = ["verify: начало", *GREEN, STORAGE, NO_RECORD, "итог: ок"]


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    return fresh(tmp_path, monkeypatch)


def test_the_skipped_name_is_the_key_of_the_reset() -> None:
    """Имя мимо сверки — то же, что ключ сброса `render_reset.KEY_ENV`: переименование одного
    без другого — красное здесь, а не на сервере."""
    assert {reset_tool().KEY_ENV} == tool.browser_up.FROM_COMPOSE_PROCESS


@pytest.mark.parametrize("form", ["null", "absent"])
def test_generation_key_of_browser_is_not_compared_and_not_said(ctx: Any, form: str) -> None:
    """Сверка 6: в конфиге у ключа поколения `null` или имени нет вовсе — сверка зелёная, ключа
    нет ни в выводе, ни в журнале."""
    if form == "absent":
        edit_config(ctx, "compose values", "browser", reset_tool().KEY_ENV, None)
    code, log = verify(ctx)
    assert (code, rows(log)) == (0, GOOD)
    assert PROCESS_VALUE not in log + ctx.out.getvalue()


def test_other_variables_of_browser_are_still_compared(ctx: Any) -> None:
    """Сверка 6: переменная browser из файла compose, что не совпала с контейнером, — красная по
    имени, без значения."""
    edit_config(ctx, "compose values", "browser", "RENDER_SOCKET_PATH", "/run/other.sock")
    code, log = verify(ctx)
    assert code == 1
    assert "у browser значение RENDER_SOCKET_PATH не совпадает с конфигом" in log
    assert "/run/other.sock" not in log
