"""Вход по HTTP (Ч1.9б): `POST /api/auth/login` открытым путём — пропуск и «кто я»; отказы ядра
Ч1.8б — виды договора; тело — схемой и типом JSON; путь — точной строкой; адрес клиента — до
окна. Строки A666–A673, A685, A689; адрес за прокси на живом сервере — `test_api_login_live.py`.

Учётки и пропуска — `authtools`; приложение — в области `lifespan` (`entrytools.running`): клиента
Redis входа заводит запуск. Сверку видит шпион на `verify_password`. Ожидания — литералами спеки
(L317).
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import UTC, datetime, timedelta

import api_probes as probes
import authtools
import dbtools
import entrytools
import pytest
import redis_fakes
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from entrytools import LOGIN, ME
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from sqlalchemy.ext.asyncio import AsyncEngine
from test_accounts import NOT_EMAILS
from test_api_session import ME_KEYS, entries, moment_of
from test_login import checks, quick  # noqa: F401 -- фикстуры по именам

from ai_geo_audit import config
from ai_geo_audit.access.models import User
from ai_geo_audit.access.passes import read_pass
from ai_geo_audit.logs import setup as log_setup

P, T = authtools.P, authtools.T
AD1 = authtools.AD1
X = "x@example.test"
#: Неверный пароль примеров A667, A673.
WRONG = "wrong-guess-7f3a9c"
#: Слова отказа входа и «кто я» `a` — спека, «Договор» и A650.
REFUSED = "Неверная почта или пароль"
ME_A = ["costs", "journal", "keys", "settings", "users"]
#: Срок пропуска и конец входа — умолчания Ч1.7б: 60 мин и 12 ч.
IDLE, TERM = timedelta(minutes=60), timedelta(hours=12)
#: Retry-After входа — целые секунды от 1 до окна, 60.
PAUSE = re.compile(r"[1-9]|[1-5][0-9]|60")
#: Отказ входа на молчащем Redis — быстрее этого, секунд; дольше второго тест ответа не ждёт.
UNAVAILABLE_WITHIN, GIVE_UP_AFTER = 1.5, 5.0


def failure(email: str, reason: str) -> dict[str, str]:
    """Подробности записи «неудачный вход» с адреса `Ад1`."""
    return {"email": email, "address": AD1, "reason": reason}


async def test_a666_a_right_password_gives_a_pass_and_me(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
) -> None:
    """A666: `POST /api/auth/login` `{"email": "a@example.test", "password": P}`, клиент `Ад1` —
    200; `pass.token` — пропуск `a`; `pass.expires_at` — сейчас + 60 мин, `pass.session_ends_at`
    — сейчас + 12 ч; `me` — как у `a` в A650; запись «вход»; `GET /api/auth/me` с `pass.token` —
    200 и тот же `me`."""
    user = accounts["a"]
    before = datetime.now(UTC).replace(microsecond=0)
    async with entrytools.running() as http:
        response = await entrytools.sign_in(http, "a@example.test", P)
        token = response.json()["pass"]["token"]
        me = await http.get(ME, headers={"X-Access-Token": token})
    after = datetime.now(UTC)
    body = response.json()
    assert response.status_code == 200
    assert set(body) == {"pass", "me"}
    assert read_pass(token).user_id == user.id
    expires, ends = (
        moment_of(body["pass"]["expires_at"]),
        moment_of(body["pass"]["session_ends_at"]),
    )
    assert before <= expires - IDLE <= after
    assert before <= ends - TERM <= after
    assert set(body["me"]) == ME_KEYS
    assert body["me"] == {
        "id": user.id,
        "email": "a@example.test",
        "role": "admin",
        "rights": ME_A,
        "must_change_password": False,
    }
    mark = f"user:{user.id}"
    assert await entries() == [("login", mark, mark, {"address": AD1})]
    assert (me.status_code, me.json()) == (200, body["me"])


async def wrong_password(users: dict[str, User], committed: AsyncEngine) -> tuple[str, str]:
    return "a@example.test", WRONG


async def unknown(users: dict[str, User], committed: AsyncEngine) -> tuple[str, str]:
    return X, P


async def disabled(users: dict[str, User], committed: AsyncEngine) -> tuple[str, str]:
    await authtools.change(committed, users["u"], is_active=False)
    return "u@example.test", P


async def expired(users: dict[str, User], committed: AsyncEngine) -> tuple[str, str]:
    past = datetime.now(UTC) - timedelta(minutes=1)
    await authtools.change(committed, users["n"], otp_expires_at=past)
    return "n@example.test", T


async def not_email(users: dict[str, User], committed: AsyncEngine) -> tuple[str, str]:
    return NOT_EMAILS["not-an-email"], P


async def too_long(users: dict[str, User], committed: AsyncEngine) -> tuple[str, str]:
    return NOT_EMAILS["255-in-all"], P


#: Случаи A667: как готовится, почта и причина записи, предмет — учётка или нет.
REFUSALS = {
    "wrong-password": (wrong_password, "a@example.test", "неверный пароль", "a"),
    "no-account": (unknown, X, "нет учётки", None),
    "disabled": (disabled, "u@example.test", "отключена", "u"),
    "one-time-expired": (expired, "n@example.test", "разовый пароль истёк", "n"),
    "not-an-email": (not_email, "‹не почта›", "нет учётки", None),
    "255-in-all": (too_long, "‹не почта›", "нет учётки", None),
}


@pytest.mark.parametrize("case", list(REFUSALS))
async def test_a667_every_refusal_has_the_same_words(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    redis_url: str,
    case: str,
) -> None:
    """A667: неверный пароль; почта `x`; `u` отключена; `n` с `T` после срока; почта «не-почта»;
    почта из 255 знаков — каждый 400 `bad-credentials`, тело — образец, одни слова «Неверная
    почта или пароль», заголовка `X-Access-Refusal` нет; причина — в записи журнала; 500 нет."""
    make, shown, reason, whose = REFUSALS[case]
    email, password = await make(accounts, committed)
    async with entrytools.running() as http:
        response = await entrytools.sign_in(http, email, password)
    subject = None if whose is None else f"user:{accounts[whose].id}"
    assert authtools.refused(response, "bad-credentials") == []
    assert response.json()["detail"] == REFUSED
    assert "x-access-refusal" not in response.headers
    assert await entries() == [("login_failed", None, subject, failure(shown, reason))]


async def test_a668_the_eleventh_attempt_is_429_with_the_core_pause(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
    quick: list[str | None],  # noqa: F811 -- фикстура
) -> None:
    """A668: 10 неверных входов `a` с `Ад1` за минуту; 11-й — 429 `too-many-attempts`, `retry:
    true`, `Retry-After` — пауза ядра в целых секундах от 1 до 60; тело — образец; пароль не
    сверялся (шпион ядра)."""
    async with entrytools.running() as http:
        tries = [await entrytools.sign_in(http, "a@example.test", WRONG) for _ in range(10)]
        eleventh = await entrytools.sign_in(http, "a@example.test", WRONG)
    assert [r.status_code for r in tries] == [400] * 10
    assert len(quick) == 10
    assert authtools.refused(eleventh, "too-many-attempts") == []
    assert eleventh.json()["retry"] is True
    assert PAUSE.fullmatch(eleventh.headers.get("retry-after", "")), eleventh.headers


async def test_a669_without_redis_the_sign_in_is_503_and_unchecked(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
    checks: list[str | None],  # noqa: F811 -- фикстура
) -> None:
    """A669: Redis недоступен; вход `a` с `P` — 503 `unavailable`, `retry: true`, без
    `Retry-After` — образец `unavailable`; пароль не сверялся; 500 нет."""
    dead = redis_fakes.url(redis_fakes.closed_port())
    probes.use_database(monkeypatch, dbtools.own_url(), redis=dead)
    async with entrytools.running() as http:
        response = await entrytools.sign_in(http, "a@example.test", P)
    assert authtools.refused(response, "unavailable") == []
    assert "retry-after" not in response.headers
    assert checks == []


async def test_a_silent_redis_closes_the_sign_in_within_the_client_term(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
    checks: list[str | None],  # noqa: F811 -- фикстура
) -> None:
    """Без номера (критерий 9 спеки): Redis принимает соединение и молчит; вход `a` с `P` по
    маршруту — 503 `unavailable` быстрее 1,5 с, пароль не сверялся: клиента приложения заводит
    `attempts.redis_client` со сроком сокета 1 с. Клиент без срока висел бы — тест ждёт 5 с."""
    with redis_fakes.running(silent=True) as server:
        probes.use_database(monkeypatch, dbtools.own_url(), redis=server.url)
        async with entrytools.running() as http:
            start = time.monotonic()
            asked = entrytools.sign_in(http, "a@example.test", P)
            response = await asyncio.wait_for(asked, GIVE_UP_AFTER)
            took = time.monotonic() - start
    assert authtools.refused(response, "unavailable") == []
    assert (checks, took < UNAVAILABLE_WITHIN) == ([], True)


#: Тела A670: схема, тип тела и простой запрос с чужого сайта.
GOOD = json.dumps({"email": "a@example.test", "password": P})
SHAPES: dict[str, dict[str, object]] = {
    "no-password": {"json": {"email": "a@example.test"}},
    "extra-field": {"json": {"email": "a@example.test", "password": P, "role": "admin"}},
    "email-as-number": {"json": {"email": 42, "password": P}},
    "password-1025": {"json": {"email": "a@example.test", "password": "я" * 1025}},
    "text-plain-from-elsewhere": {
        "content": GOOD,
        "headers": {"Content-Type": "text/plain", "Origin": "https://evil.example.invalid"},
    },
    "no-content-type": {"content": GOOD},
    "form-urlencoded": {
        "content": GOOD,
        "headers": {"Content-Type": "application/x-www-form-urlencoded"},
    },
}


@pytest.mark.parametrize("case", list(SHAPES))
async def test_a670_a_body_off_the_schema_or_type_is_422_before_the_core(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
    checks: list[str | None],  # noqa: F811 -- фикстура
    case: str,
) -> None:
    """A670: вход без `password`; с лишним полем; `email` числом; пароль из 1025 знаков; годное
    тело с `Content-Type: text/plain` и `Origin` чужого сайта; то же тело без `Content-Type`; с
    `application/x-www-form-urlencoded` — 422 `invalid`, у записей `errors` только `loc` и
    `type`; набранного пароля в ответе нет; мест в окнах не взято — ключей Redis нет, записи
    журнала нет; сверки нет."""
    async with entrytools.running() as http:
        response = await http.post(LOGIN, **SHAPES[case])
    body = response.json()
    assert (response.status_code, body["kind"]) == (422, "invalid")
    assert body["errors"] and all(set(e) == {"loc", "type"} for e in body["errors"])
    assert P not in response.text and "я" * 64 not in response.text
    assert (entrytools.keys(), await entries(), checks) == ([], [], [])


async def test_a671_a_one_time_password_opens_only_the_sign_in_routes(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
) -> None:
    """A671: вход `n` с `T` — 200, `me.must_change_password: true`; с этим пропуском `GET
    /api/auth/me` — 200, проба `working_user` — 403 `change-password`."""
    async with entrytools.running() as http:
        response = await entrytools.sign_in(http, "n@example.test", T)
        token = {"X-Access-Token": response.json()["pass"]["token"]}
        me = await http.get(ME, headers=token)
        working = await http.get(probes.WORKING, headers=token)
    assert (response.status_code, response.json()["me"]["must_change_password"]) == (200, True)
    assert me.status_code == 200
    assert authtools.refused(working, "change-password") == []


def test_a672_the_two_new_samples_are_in_the_file_and_their_429_is_its_own_kind() -> None:
    """A672: образцы `bad-credentials` и `too-many-attempts` — в файле: 400 и 429, вид в теле,
    признак повтора; у каждого 429 файла вид свой — вход, предел правок (`too-many-changes`,
    строка PR Ч2.3) и предел прокси хоста (`rate-limited`, образец Ч1.6б): по `kind` их и
    различают. Ответ сервиса по образцам — A43, A668; клиент — F24."""
    bad, many = probes.sample("bad-credentials"), probes.sample("too-many-attempts")
    assert (bad["status"], bad["body"]["kind"], bad["body"]["retry"]) == (
        400,
        "bad-credentials",
        False,
    )
    assert (many["status"], many["body"]["kind"], many["body"]["retry"]) == (
        429,
        "too-many-attempts",
        True,
    )
    every = [s for part in ("samples", "proxy") for s in probes.SAMPLES[part]]
    kinds = [s["body"].get("kind") for s in every if s["status"] == 429]
    assert kinds == ["too-many-attempts", "too-many-changes", "rate-limited"]


async def test_a673_no_password_and_no_pass_in_the_log_or_the_journal(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A673: вход с `P`; вход с паролем `wrong-guess-7f3a9c`; логгеры процесса — под перехватом:
    ни `P`, ни `wrong-guess-7f3a9c`, ни выданного пропуска нет ни в одной записи лога и ни в одной
    записи журнала действий."""
    app = authtools.app()
    log_setup.setup_logging(fmt="json")
    capsys.readouterr()
    async with entrytools.running(app) as http:
        entered = await entrytools.sign_in(http, "a@example.test", P)
        refused = await entrytools.sign_in(http, "a@example.test", WRONG)
    token = entered.json()["pass"]["token"]
    said = capsys.readouterr().err
    journal = repr(await entries())
    assert (entered.status_code, refused.status_code) == (200, 400)
    assert [s for s in (P, WRONG, token) if s in said or s in journal] == []


@pytest.mark.parametrize(
    ("method", "path", "extra", "kind"),
    [
        ("GET", LOGIN, {}, "method-not-allowed"),
        ("POST", LOGIN, {"content": b"{" + b" " * (1024 * 1024) + b"}"}, "too-large"),
        ("POST", f"{LOGIN}/", {"json": {"email": "a@example.test", "password": P}}, "signed-out"),
    ],
)
async def test_a685_one_open_path_by_its_exact_string(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
    method: str,
    path: str,
    extra: dict[str, object],
    kind: str,
) -> None:
    """A685: `GET /api/auth/login` без пропуска — 405 `method-not-allowed` с `Allow: POST`; `POST
    /api/auth/login` с телом больше 1 МБ — 413 `too-large`; `POST /api/auth/login/` — 403
    `signed-out`: путь сверяется точной строкой (A42 Ч1.3). Образец 405 снят с `/api/health`
    (`Allow: GET`): `allow` у входа сверяется своим методом, остальное — образцом."""
    headers = {"Content-Type": "application/json"} if "content" in extra else {}
    async with entrytools.running() as http:
        response = await http.request(method, path, headers=headers, **extra)
    problems = authtools.refused(response, kind)
    if kind == "method-not-allowed":
        problems = [p for p in problems if not p.startswith("allow:")]
        assert response.headers.get("allow") == "POST"
    assert problems == []


@pytest.mark.parametrize("address", ["", "not-an-ip"])
async def test_a689_an_empty_or_unparsed_address_closes_the_sign_in_before_the_window(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
    checks: list[str | None],  # noqa: F811 -- фикстура
    capsys: pytest.CaptureFixture[str],
    address: str,
) -> None:
    """A689: маршрут получил пустой адрес клиента; второй случай — адрес не разобран (`not-an-ip`) —
    отказ до места в окне: 500 `internal`, `retry: false`, «Сбой на нашей стороне. Номер запроса:
    …»; строка ERROR в лог процесса с номером запроса; окно «не адрес» ядра не тронуто, пароль не
    сверялся, записи неудачи в журнале нет."""
    app = authtools.app()
    log_setup.setup_logging(fmt="json")
    capsys.readouterr()
    async with entrytools.running(app, address=address) as http:
        response = await entrytools.sign_in(http, "a@example.test", P)
    records = authtools.json_records(capsys.readouterr().err)
    errors = [(r["message"], r["request_id"]) for r in records if r["level"] == "ERROR"]
    number = response.headers["x-request-id"]
    assert authtools.refused(response, "internal") == []
    assert response.json() == {
        "detail": f"Сбой на нашей стороне. Номер запроса: {number}",
        "kind": "internal",
        "retry": False,
    }
    assert (entrytools.keys(), checks, await entries()) == ([], [], [])
    assert errors == [
        ("вход: адрес клиента не разобран — запрос отклонён, пароль не сверялся", number)
    ]


@pytest.mark.parametrize(
    ("env", "address", "said"),
    [
        ("prod", "10.9.9.9", True),
        ("prod", "10.8.0.7", True),
        ("prod", AD1, False),
        ("dev", "10.9.9.9", False),
    ],
)
async def test_a_proxy_that_names_no_client_is_an_error_line_and_the_sign_in_goes_on(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    env: str,
    address: str,
    said: bool,
) -> None:
    """Адрес клиента в бою — сам доверенный прокси, адресом или в сети списка: прокси не прислал
    `X-Forwarded-For`, окно адреса одно на всех — строка ERROR с номером запроса, вход идёт. Чужой
    адрес и разработка — без строки."""
    proxies = {"API_TRUSTED_PROXIES": "10.9.9.9, 10.8.0.0/24"}
    app = authtools.app()
    monkeypatch.setattr(config, "api", config.ApiSettings.model_validate(proxies))
    monkeypatch.setattr(config, "app", config.app.model_copy(update={"env": env}))
    log_setup.setup_logging(fmt="json")
    capsys.readouterr()
    async with entrytools.running(app, address=address) as http:
        response = await entrytools.sign_in(http, "a@example.test", P)
    records = authtools.json_records(capsys.readouterr().err)
    line = (
        "вход: адрес клиента — доверенный прокси, X-Forwarded-For без адреса клиента; окно попыток"
        " по адресу одно на всех"
    )
    assert response.status_code == 200
    assert [(r["message"], r["request_id"]) for r in records if r["level"] == "ERROR"] == (
        [(line, response.headers["x-request-id"])] if said else []
    )
