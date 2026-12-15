"""Маршруты входа `/api/auth` (Ч1.9а): «кто я», продление и выход — под голым `signed_in`, их
признак «сменить пароль» не закрывает (список `SIGN_IN_ROUTES`).

«Кто я» отдаёт права той же функцией `rights_of`, что их проверяет. Продление — новый пропуск с
прежним концом входа; прежний годен до своего срока. Выход гасит пропуска всех устройств учётки и
пишет запись; второй выход тем же пропуском — `signed-out`. Сроки — только у пропуска: время —
ISO 8601, UTC, секунды, `Z`. Схемы ответа — на уровне модуля: FastAPI ищет аннотации в его
пространстве имён; тела маршрутов — вызов помощника без декоратора, его видят порчи.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Request, Response, Security
from pydantic import BaseModel, ConfigDict, Field

from ai_geo_audit import config
from ai_geo_audit.access.models import User
from ai_geo_audit.access.passes import PassRefused, read_pass, renew_pass
from ai_geo_audit.access.rights import rights_of
from ai_geo_audit.access.sessions import end_sessions
from ai_geo_audit.api.access import TOKEN_HEADER, Visitor, signed_in
from ai_geo_audit.api.contract import Refusal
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
