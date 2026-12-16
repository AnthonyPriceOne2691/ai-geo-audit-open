"""Ключи сервисов по HTTP (Ч1.12б): состояние, запись и снятие — праву «Ключи API».

Значения ключа и пароля нет нигде, кроме тела запроса и шифротекста: в схемах они `SecretStr`, в
ответе — подсказка и отпечаток, в журнале — отпечатки. Порядок правки: право → схема тела → имя →
правило значения → пароль вошедшего → запись: негодное значение отвечает до пароля и места в окне
не берёт. Сверка пароля — общая со сменой пароля (`access/password_check.py`): окна и счёт неудач
одни. Правка идёт со знаком `expected` — отпечатком, что видел человек, — и под замком заново
читает учётку: сброшенная, закрытая или лишённая права ключа не меняет.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Request, Security
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access import journal, password_check
from ai_geo_audit.access.models import JournalAction
from ai_geo_audit.access.refusals import NoRightError, SignedOutError
from ai_geo_audit.access.rights import Right
from ai_geo_audit.api import auth, changes
from ai_geo_audit.api.access import Visitor, needs
from ai_geo_audit.api.contract import Refusal, RequestModel
from ai_geo_audit.api.reference import moment
from ai_geo_audit.api.settings import rejected
from ai_geo_audit.settings import changes as edits
from ai_geo_audit.settings import keys, registry
from ai_geo_audit.storage.engine import get_engine

router = APIRouter(prefix="/api/keys")
Keys = Annotated[Visitor, Security(needs(Right.keys))]
#: Знак правки: отпечаток из чтения, у незаданного ключа — `null`; поле обязательно.
Expected = Annotated[str, Field(max_length=auth.FIELD_LIMIT)] | None
Secret = Annotated[SecretStr, Field(max_length=auth.FIELD_LIMIT)]


class DropForm(RequestModel):
    """Снятие ключа: знак и текущий пароль вошедшего."""

    expected: Expected
    password: Secret


class KeyForm(DropForm):
    """Запись ключа: ещё само значение; его правила судит реестр."""

    value: Secret


class KeyOut(BaseModel):
    """Состояние ключа: задан ли, подсказка, отпечаток, открывается ли, кто и когда вписал."""

    name: str
    word: str
    is_set: bool
    hint: str | None
    fingerprint: str | None
    readable: bool | None
    changed_at: str | None
    changed_by: str | None


class KeysOut(BaseModel):
    items: list[KeyOut]


class KeyWritten(BaseModel):
    key: KeyOut
    outcome: str
    written: bool


@router.get("")
async def read_keys(_visitor: Keys) -> KeysOut:
    """Состояние каждого ключа по порядку реестра, без значений."""
    return await keys_of()


@router.post("/{name}")
async def write_key(name: str, form: KeyForm, request: Request, visitor: Keys) -> KeyWritten:
    """Запись ключа после пароля: новый ключ берёт следующий вызов сервиса."""
    return await key_set(name, form, request, visitor)


@router.post("/{name}/drop")
async def remove_key(name: str, form: DropForm, request: Request, visitor: Keys) -> KeyWritten:
    """Снятие ключа после пароля; не задан — «не был задан»."""
    return await key_dropped(name, form, request, visitor)


async def keys_of() -> KeysOut:
    """Чтение состояния ключей своей сессией."""
    async with changes.fresh_session() as session:
        return KeysOut(items=await items(session))


async def items(session: AsyncSession) -> list[KeyOut]:
    """Ключи реестра для ответа; автор и время — у заданного, по последней записи о нём."""
    states = await keys.states(session)
    subjects = [journal.key(state.name) for state in states]
    last = await journal.last_changes(session, JournalAction.key_set, subjects)
    return [item(state, last.get(journal.key(state.name))) for state in states]


def item(state: keys.KeyState, last: journal.Change | None) -> KeyOut:
    """Состояние ключа для ответа; у незаданного прежнего автора нет: он вписал уже снятый."""
    stamp: dict[str, Any] = {"changed_at": None, "changed_by": None}
    if state.is_set and last is not None:
        stamp = {"changed_at": moment(last.at), "changed_by": last.author}
    return KeyOut(
        name=state.name,
        word=state.word,
        is_set=state.is_set,
        hint=state.hint,
        fingerprint=state.fingerprint,
        readable=state.readable,
        **stamp,
    )


async def key_set(name: str, form: KeyForm, request: Request, visitor: Visitor) -> KeyWritten:
    """Запись: имя и правило значения — до пароля, затем одна транзакция под замком."""
    spec, value = known(name), form.value.get_secret_value()
    if problem := registry.key_problem(value):
        raise rejected(f"{spec.word} — {problem}")
    guard = await confirmed(form, request, visitor)

    async def work(session: AsyncSession) -> KeyWritten:
        done = await edits.set_key(session, name, value, expected=form.expected, guard=guard)
        return await answered(session, visitor, JournalAction.key_set, done)

    return await changed(work)


async def key_dropped(name: str, form: DropForm, request: Request, visitor: Visitor) -> KeyWritten:
    """Снятие тем же порядком."""
    known(name)
    guard = await confirmed(form, request, visitor)

    async def work(session: AsyncSession) -> KeyWritten:
        done = await edits.drop_key(session, name, expected=form.expected, guard=guard)
        return await answered(session, visitor, JournalAction.key_dropped, done)

    return await changed(work)


def known(name: str) -> registry.KeySpec:
    """Строка реестра ключа; имени нет — `not-found`, до пароля."""
    spec = registry.key(name)
    if spec is None:
        raise Refusal("not-found")
    return spec


async def confirmed(form: DropForm, request: Request, visitor: Visitor) -> edits.Guard:
    """Пароль вошедшего: адрес — до места в окне; неверный — 422 `password_wrong`. Итог — допуск,
    который под замком правки сверяет учётку ещё раз."""
    address, user_id = auth.client_address(request), visitor.actor.user_id
    with auth.core_refusals():
        try:
            verified = await password_check.confirm(
                get_engine("api"),
                request.app.state.login_redis,
                user_id,
                form.password.get_secret_value(),
                address,
                now=datetime.now(UTC),
            )
        except password_check.WrongPasswordError:
            raise auth.invalid(("body", "password"), password_check.WRONG) from None
        except SignedOutError:
            raise Refusal("signed-out") from None

    async def guard(session: AsyncSession) -> None:
        await password_check.hold(session, user_id, verified, Right.keys)

    return guard


async def answered(
    session: AsyncSession, visitor: Visitor, action: JournalAction, done: edits.KeyChange
) -> KeyWritten:
    """Запись журнала о правке и ответ — в той же транзакции; повтор журнала не пишет."""
    if done.written:
        subject = journal.key(done.name)
        await changes.noted(session, visitor.actor.user_id, action, subject, done.details())
    found = next(one for one in await items(session) if one.name == done.name)
    return KeyWritten(key=found, outcome=done.outcome, written=done.written)


async def changed(work: changes.Work[KeyWritten]) -> KeyWritten:
    """Правка ключа одной транзакцией; отказы допуска и знака — видами договора."""
    try:
        return await changes.committed(work)
    except edits.KeyChanged as refused:
        raise Refusal("conflict") from refused
    except SignedOutError as refused:
        raise Refusal("signed-out") from refused
    except NoRightError as refused:
        raise Refusal("permission", detail=str(refused)) from refused
