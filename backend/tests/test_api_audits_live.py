"""Список аудитов (Ч3.9а), форма создания (Ч3.11) и действия (Ч3.5б) у живого сервера:
`python -m ai_geo_audit.api` подпроцессом на настоящем сокете, как A55. Из ключей параметров в
окружении — только те, что проверка старта требует от api: маршрут, которому нужен чужой ключ,
ответил бы 500 только в бою — сборка приложения в процессе теста видит ключи всех процессов."""

from __future__ import annotations

import asyncio
import signal
import sys
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import authtools
import dbtools
import httpx
import live_server
import params_sample
import passtools
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from test_api_audits_list import row
from test_api_live import SRC, headers_of, headers_wrong, ready, stop
from test_audits_form import expected_limits
from test_audits_models import BASE, insert_committed

from ai_geo_audit.access.models import User
from ai_geo_audit.config import startup_checks


def api_keys(sample: params_sample.Sample) -> dict[str, str]:
    """Ключи параметров набора `sample` — только те, что проверка старта требует от api."""
    needed = startup_checks.required("api")
    return {name: value for name, value in sample.env().items() if name in needed}


@asynccontextmanager
async def served(keys: dict[str, str], folder: Path) -> AsyncIterator[str]:
    """Адрес живого сервера на базе копии; порт занят между выбором и стартом — один повтор. Конец
    — `SIGTERM`, не вышел за 10 с — убийство."""
    for _attempt in range(2):
        port = live_server.free_port()
        env = live_server.live_env(port, dbtools.own_url(), SRC) | keys
        log = folder / f"live-{port}.log"
        with log.open("wb") as out:
            process = await asyncio.create_subprocess_exec(
                sys.executable, "-m", "ai_geo_audit.api", env=env, stdout=out, stderr=out
            )
        try:
            if not await ready(port, process):
                continue
            yield f"http://127.0.0.1:{port}"
            process.send_signal(signal.SIGTERM)
            await asyncio.wait_for(process.wait(), 10)
            return
        finally:
            await stop(process)
    raise AssertionError(log.read_text("utf-8")[-1500:])


async def test_live_list_answers_with_only_the_keys_of_api(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    tmp_path: Path,
) -> None:
    """Юзер с настоящим пропуском: 200, один аудит «в очереди» на первом месте; предел очереди — N,
    умолчание из окружения, а после первого прохода сторожа — `null`: живых копий воркера нет
    (Ч3.4); `no-store` ставит сам сервер. Без пропуска — 403 `signed-out`."""
    sample = params_sample.ONE
    await insert_committed(*BASE, row(1, "queued"))
    async with (
        asyncio.timeout(50),
        served(api_keys(sample) | {"JWT_SECRET": passtools.S}, tmp_path) as base,
        httpx.AsyncClient(base_url=base) as http,
    ):
        found = await http.get("/api/audits", headers=authtools.pass_of(accounts["u"]))
        out = await http.get("/api/audits")
    assert found.status_code == 200, found.text
    body = found.json()
    assert body["total"] == 1
    assert body["queue"]["limit"] in (None, sample.parallel_default)
    assert [(item["id"], item["place"]) for item in body["items"]] == [(1, 1)]
    assert headers_wrong(headers_of(found)) == []
    assert authtools.refused(out, "signed-out") == []


async def test_a1400_live_form_answers_with_only_the_keys_of_api(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    tmp_path: Path,
) -> None:
    """A1400: Руководитель с настоящим пропуском — 200, пределы формы — значения окружения: ключ
    пределов, которого у api нет, ответил бы сбоем только в бою."""
    sample = params_sample.ONE
    async with (
        asyncio.timeout(50),
        served(api_keys(sample) | {"JWT_SECRET": passtools.S}, tmp_path) as base,
        httpx.AsyncClient(base_url=base) as http,
    ):
        found = await http.get("/api/audit-form", headers=authtools.pass_of(accounts["m"]))
    assert found.status_code == 200, found.text
    body = found.json()
    assert (body["limits"], body["locales"], body["crawl"]) == (expected_limits(sample), [], True)
    assert headers_wrong(headers_of(found)) == []


async def test_live_actions_answer_with_only_the_keys_of_api(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    tmp_path: Path,
) -> None:
    """Ч3.5б: Юзер ставит аудит на паузу и снимает её у настоящего сервера — оба раза 200 и карточка
    с новым статусом: звонок очереди и чтение карточки чужих ключей настроек не требуют."""
    sample = params_sample.ONE
    await insert_committed(*BASE, row(1, "queued"))
    async with (
        asyncio.timeout(50),
        served(api_keys(sample) | {"JWT_SECRET": passtools.S}, tmp_path) as base,
        httpx.AsyncClient(base_url=base) as http,
    ):
        found = []
        for action in ("pause", "resume"):
            headers = authtools.pass_of(accounts["u"]) | {"Idempotency-Key": str(uuid.uuid4())}
            found.append(await http.post(f"/api/audits/1/{action}", headers=headers))
    assert [answer.status_code for answer in found] == [200, 200], [a.text for a in found]
    assert [answer.json()["status"] for answer in found] == ["paused", "queued"]
    assert [headers_wrong(headers_of(answer)) for answer in found] == [[], []]
