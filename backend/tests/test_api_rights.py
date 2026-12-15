"""Права по HTTP и виды отказов: пробы `needs(r)` пяти прав и проба `working_user` — каждой ролью;
без права — 403 `permission` с фразой права; с признаком «сменить пароль» — 403 `change-password`
всюду, кроме маршрутов входа; образцы обоих видов — в файле договора, сервис отвечает по ним.
"""

from __future__ import annotations

import re

import api_probes as probes
import authtools
import pytest
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`

from ai_geo_audit.access.models import User

#: Права ролей — копия таблицы «Права ролей» подписанной спеки Ч1.7в, не `ROLE_RIGHTS` (L317).
TABLE = {
    "a": {"users", "journal", "settings", "keys", "costs"},
    "m": {"settings", "costs"},
    "u": set(),
}
#: Слова прав — та же таблица спеки Ч1.7в.
WORDS = {
    "users": "Пользователи",
    "journal": "Журнал действий",
    "settings": "Основные настройки",
    "keys": "Ключи API",
    "costs": "Стоимость аудитов",
}
RIGHTS = ("users", "journal", "settings", "keys", "costs")


def no_right(right: str) -> str:
    """Фраза отказа права — спека Ч1.7в, словами права."""
    return f"Действие «{WORDS[right]}» не выдано этой учётке — права выдаёт Админ"


@pytest.mark.parametrize("right", RIGHTS)
@pytest.mark.parametrize("who", ["a", "m", "u"])
async def test_a652_each_role_gets_its_rights_by_http(
    who: str,
    right: str,
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A652: матрица — проба `needs(r)` каждого из пяти прав с `pa`, `pm`, `pu`: 200 или 403 по
    таблице прав Ч1.7в; у 403 — заголовок `X-Access-Refusal: permission`, тело — образец
    `permission`, `detail` называет право: «Действие «Ключи API» не выдано этой учётке — права
    выдаёт Админ»."""
    probes.CALLS.clear()
    async with probes.client(authtools.app()) as http:
        response = await http.get(
            probes.RIGHT_PATHS[right], headers=authtools.pass_of(accounts[who])
        )
    if right in TABLE[who]:
        assert (response.status_code, response.json()) == (200, {"right": right})
        assert [f"{right}:{authtools.EMAILS[who]}"] == probes.CALLS
        return
    assert authtools.refused(response, "permission") == []
    assert response.json()["detail"] == no_right(right)
    assert probes.CALLS == []


@pytest.mark.parametrize("who", ["a", "m", "u"])
async def test_a652_working_user_probe_lets_every_role_in(
    who: str,
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A652: проба `working_user` с `pa`, `pm`, `pu` — 200 у всех трёх."""
    async with probes.client(authtools.app()) as http:
        response = await http.get(probes.WORKING, headers=authtools.pass_of(accounts[who]))
    assert (response.status_code, response.json()) == (200, {"visitor": authtools.EMAILS[who]})


@pytest.mark.parametrize("path", [probes.WORKING, probes.RIGHT_PATHS["costs"]])
async def test_a654_must_change_password_closes_the_probes(
    path: str,
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A654: `n` с `pn` — проба `working_user` и `needs(costs)`: обе 403 `change-password`,
    заголовок `X-Access-Refusal: change-password`, тело — образец; у `needs(costs)` —
    `change-password`, а не 200, хотя Руководителю право дано: сначала смена пароля."""
    probes.CALLS.clear()
    async with probes.client(authtools.app()) as http:
        response = await http.get(path, headers=authtools.pass_of(accounts["n"]))
    assert authtools.refused(response, "change-password") == []
    assert probes.CALLS == []


def test_a659_both_new_samples_are_in_the_contract_file() -> None:
    """A659: образцы `permission` и `change-password` — в разделе `samples` файла договора: 403,
    заголовок `x-access-refusal` своего вида, без повтора; у `permission` — `detail_pattern`,
    которому отвечает фраза с названием права и не отвечает «Нет права на это действие»; у
    `change-password` — «Сначала смените временный пароль»."""
    ids = {s["id"] for s in probes.SAMPLES["samples"]}
    assert {"permission", "change-password"} <= ids
    permission = probes.sample("permission")
    assert (permission["status"], permission["headers"]) == (
        403,
        {"content-type": "application/json", "x-access-refusal": "permission"},
    )
    assert {k: v for k, v in permission["body"].items() if k != "detail"} == {
        "kind": "permission",
        "retry": False,
    }
    assert re.fullmatch(permission["detail_pattern"], no_right("keys"))
    assert re.fullmatch(permission["detail_pattern"], permission["body"]["detail"])
    assert not re.fullmatch(permission["detail_pattern"], "Нет права на это действие")
    change = probes.sample("change-password")
    assert (change["status"], change["headers"], change["body"]) == (
        403,
        {"content-type": "application/json", "x-access-refusal": "change-password"},
        {"detail": "Сначала смените временный пароль", "kind": "change-password", "retry": False},
    )


async def test_a659_the_service_answers_by_the_new_samples(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A659: сервис отвечает по образцам: `pu` на пробе `needs(keys)` — по образцу `permission`,
    `pn` на пробе `working_user` — по образцу `change-password`."""
    async with probes.client(authtools.app()) as http:
        refused = await http.get(
            probes.RIGHT_PATHS["keys"], headers=authtools.pass_of(accounts["u"])
        )
        flagged = await http.get(probes.WORKING, headers=authtools.pass_of(accounts["n"]))
    assert authtools.refused(refused, "permission") == []
    assert authtools.refused(flagged, "change-password") == []
