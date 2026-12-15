"""Маршруты входа `/api/auth` (Ч1.9а): «кто я», продление и выход — под голым `signed_in`, их
признак «сменить пароль» не закрывает (список `SIGN_IN_ROUTES`).

«Кто я» отдаёт права той же функцией `rights_of`, что их проверяет. Продление — новый пропуск с
прежним концом входа; прежний годен до своего срока. Выход гасит пропуска всех устройств учётки и
пишет запись; второй выход тем же пропуском — `signed-out`. Сроки — только у пропуска: время —
ISO 8601, UTC, секунды, `Z`. Схемы ответа — на уровне модуля: FastAPI ищет аннотации в его
пространстве имён; тела маршрутов — вызов помощника без декоратора, его видят порчи.

Вход и смена пароля (Ч1.9б). Вход — открытым путём: ядру Ч1.8б — движок, клиент Redis из
состояния приложения, почта и пароль как набраны и адрес клиента после слоя прокси uvicorn;
удача — пропуск и «кто я». Смена — под `signed_in`, из списка маршрутов входа: ядро
`access/password_change.py`, удача — новый пропуск (смена — новый вход) и «кто я». Тело не типа
JSON или без типа — 422 до ядра: его держит умолчание FastAPI `strict_content_type`, простой запрос
с чужого сайта типом JSON не придёт. Адрес пустой или не адрес — 500 `internal` и строка ERROR до
места в окне: одно общее окно закрыло бы вход всем. Отказы ядра — виды: неверно —
`bad-credentials` у входа и 422 `password_wrong` у смены, окно — `too-many-attempts` с
`Retry-After`, без Redis — `unavailable`.
"""

from __future__ import annotations

import ipaddress
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Request, Response, Security
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field

from ai_geo_audit import config
from ai_geo_audit.access import login
from ai_geo_audit.access.models import User
from ai_geo_audit.access.passes import PassRefused, issue_pass, read_pass, renew_pass
from ai_geo_audit.access.password_change import ChangeRefusedError, change_password
from ai_geo_audit.access.refusals import (
    LoginRefused,
    LoginUnavailable,
    SignedOutError,
    TooManyAttempts,
)
from ai_geo_audit.access.rights import rights_of
from ai_geo_audit.access.sessions import end_sessions
from ai_geo_audit.api.access import TOKEN_HEADER, Visitor, signed_in
from ai_geo_audit.api.contract import Refusal, RequestModel
from ai_geo_audit.storage.engine import get_engine
from ai_geo_audit.storage.session import session_scope

router = APIRouter(prefix="/api/auth")
Signed = Annotated[Visitor, Security(signed_in)]
#: Время в ответах — спека, «Договор маршрутов входа».
MOMENT = "%Y-%m-%dT%H:%M:%SZ"


class Me(BaseModel):
    """«Кто я»: учётка, почта, роль, коды прав по алфавиту, признак «сменить пароль»."""

    id: int
    email: str
    role: str
    rights: list[str]
    must_change_password: bool


class PassForm(BaseModel):
    """Пропуск в ответе: сам пропуск, его конец и конец входа."""

    token: str
    expires_at: str
    session_ends_at: str


class Renewed(BaseModel):
    """Ответ продления — ровно `pass`."""

    model_config = ConfigDict(populate_by_name=True)

    pass_: PassForm = Field(alias="pass")


@router.get("/me")
async def me(visitor: Signed) -> Me:
    """Кто вошёл: учётка, почта, роль, права и признак «сменить пароль»."""
    return me_of(visitor)


@router.post("/renew")
async def renew(request: Request, visitor: Signed) -> Renewed:
    """Новый пропуск вместо присланного; тело запроса не читается."""
    return Renewed(pass_=await renewed(request.headers[TOKEN_HEADER], visitor.actor.user_id))


@router.post("/logout", status_code=204)
async def logout(request: Request, visitor: Signed) -> Response:
    """Выход на всех устройствах: 204 без тела; выход уже был — `signed-out`."""
    await logged_out(visitor, request.client.host if request.client else None)
    return Response(status_code=204)


def me_of(visitor: Visitor) -> Me:
    """«Кто я» вошедшего: права — `rights_of` Ч1.7в, коды по алфавиту."""
    actor = visitor.actor
    return Me(
        id=actor.user_id,
        email=visitor.email,
        role=actor.role.value,
        rights=sorted(right.value for right in rights_of(actor)),
        must_change_password=visitor.must_change_password,
    )


def pass_form(token: str) -> PassForm:
    """Пропуск для ответа: конец пропуска — его `exp`, конец входа — вход + срок входа."""
    claims = read_pass(token)
    ends = claims.auth_time + timedelta(hours=config.access.jwt_ttl_hours)
    return PassForm(
        token=token,
        expires_at=claims.expires_at.astimezone(UTC).strftime(MOMENT),
        session_ends_at=ends.astimezone(UTC).strftime(MOMENT),
    )


async def renewed(token: str, user_id: int) -> PassForm:
    """Продление: строка `users` заново, своей короткой транзакцией, и `renew_pass` по ней.
    Пропуск погас между воротами и продлением — `signed-out`, нового нет."""
    async with session_scope(get_engine("api")) as session:
        user = await session.get(User, user_id)
        if user is None:
            raise Refusal("signed-out")
        try:
            fresh = renew_pass(token, user)
        except PassRefused as refused:
            raise Refusal("signed-out") from refused
    return pass_form(fresh)


async def logged_out(visitor: Visitor, address: str | None) -> None:
    """Выход по счётчику сеансов, прочитанному воротами; выход уже был — `signed-out`."""
    ended = await end_sessions(
        get_engine("api"),
        user_id=visitor.actor.user_id,
        epoch=visitor.session_epoch,
        address=address,
        at=datetime.now(UTC),
    )
    if not ended:
        raise Refusal("signed-out")


log = logging.getLogger("ai_geo_audit.api")
#: Предел строки тела входа и смены — «Договор маршрутов входа».
FIELD_LIMIT = 1024


class LoginForm(RequestModel):
    """Тело входа: почта и пароль как набраны; неизвестное поле — отказ."""

    email: str = Field(max_length=FIELD_LIMIT)
    password: str = Field(max_length=FIELD_LIMIT)


class PasswordForm(RequestModel):
    """Тело смены пароля: текущий и новый."""

    current: str = Field(max_length=FIELD_LIMIT)
    new: str = Field(max_length=FIELD_LIMIT)


class Entered(BaseModel):
    """Ответ входа и смены пароля — `pass` и `me`."""

    model_config = ConfigDict(populate_by_name=True)

    pass_: PassForm = Field(alias="pass")
    me: Me


@router.post("/login")
async def enter(request: Request, form: LoginForm) -> Entered:
    """Вход открытым путём: удача — пропуск и «кто я»; отказы — виды ядра."""
    return await entered(request, form)


@router.post("/password")
async def password(request: Request, form: PasswordForm, visitor: Signed) -> Entered:
    """Смена своего и разового пароля: удача — новый пропуск и «кто я»."""
    return await changed(request, form, visitor)


async def entered(request: Request, form: LoginForm) -> Entered:
    """Тело входа: адрес — до ядра; неверно на любую причину — `bad-credentials`."""
    address = client_address(request)
    now = datetime.now(UTC)
    with core_refusals():
        try:
            user = await login.login(
                get_engine("api"),
                request.app.state.login_redis,
                form.email,
                form.password,
                address,
                now=now,
            )
        except LoginRefused:
            raise Refusal("bad-credentials") from None
    return answer(user, now)


async def changed(request: Request, form: PasswordForm, visitor: Visitor) -> Entered:
    """Тело смены: адрес — до ядра; отказ поля — 422 с `loc` и `type`."""
    address = client_address(request)
    now = datetime.now(UTC)
    with core_refusals():
        try:
            user = await change_password(
                get_engine("api"),
                request.app.state.login_redis,
                visitor.actor.user_id,
                form.current,
                form.new,
                address,
                now=now,
            )
        except ChangeRefusedError as refused:
            raise invalid(("body", refused.field), refused.code) from None
        except SignedOutError:
            raise Refusal("signed-out") from None
    return answer(user, now)


def answer(user: User, now: datetime) -> Entered:
    """Пропуск, выданный в `now`, и «кто я» по строке учётки после входа или смены."""
    visitor = Visitor(user.actor(), user.email, user.must_change_password, user.session_epoch)
    return Entered(pass_=pass_form(issue_pass(user, now=now)), me=me_of(visitor))


def client_address(request: Request) -> str:
    """Адрес клиента после слоя прокси uvicorn. Пустой или не адрес — 500 `internal` и строка ERROR
    с номером запроса до места в окне: общее окно неразобранных закрыло бы вход всем, а повтор без
    починки прокси не поможет. В бою адрес самого доверенного прокси — строка ERROR без отказа:
    клиента он не назвал, окно адреса у всех одно, но вход с самой машины идёт так же."""
    host = request.client.host if request.client else ""
    if not is_address(host):
        log.error("вход: адрес клиента не разобран — запрос отклонён, пароль не сверялся")
        raise Refusal("internal")
    if config.app.env == "prod" and is_trusted_proxy(host):
        log.error(
            "вход: адрес клиента — доверенный прокси, X-Forwarded-For без адреса клиента; окно"
            " попыток по адресу одно на всех"
        )
    return host


def is_address(host: str) -> bool:
    """`host` — адрес IPv4 или IPv6; текста ошибки разбора с присланной строкой в журнале нет."""
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def is_trusted_proxy(host: str) -> bool:
    """`host` — адрес из `API_TRUSTED_PROXIES`, сам или в сети списка."""
    address = ipaddress.ip_address(host)
    return any(address in ipaddress.ip_network(item) for item in config.api.trusted_proxies)


def invalid(loc: tuple[str, str], code: str) -> RequestValidationError:
    """422 `invalid` одной записью `errors` — ключи `loc` и `type`, введённого нет."""
    return RequestValidationError([{"loc": loc, "type": code, "msg": "", "input": None}])


@contextmanager
def core_refusals() -> Iterator[None]:
    """Отказы ядра входа — виды договора: окно — `too-many-attempts` с паузой в `Retry-After`,
    Redis не ответил — `unavailable`."""
    try:
        yield
    except TooManyAttempts as full:
        raise Refusal("too-many-attempts", headers={"Retry-After": str(full.pause)}) from None
    except LoginUnavailable:
        raise Refusal("unavailable") from None
