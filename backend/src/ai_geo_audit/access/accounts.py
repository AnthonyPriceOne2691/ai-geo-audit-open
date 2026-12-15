"""Ядро учёток (Ч1.8а): правило почты, разовый пароль, заведение учётки и сброс пароля.

Правило почты одно для команды, входа и HTTP: пробелы по краям срезает `str.strip()` — все
пробелы Юникода, внутри — отказ; знаки вне ASCII — отказ до `lower()`: Kelvin `K` дал бы `k`;
длина — не больше 254 после среза; одна «@», часть до неё — 1–64 знака атомов RFC 5322 с точками
не по краям и не подряд, домен — метки `a-z0-9-` через точку, не меньше двух, метка 1–63 знака
без «-» по краям. Кириллица и домен не латиницей (не в виде `xn--`) — «негодная почта».

Разовый пароль — 16 знаков `secrets.choice` из набора без похожих (`0`/`O`, `1`/`l`/`I`): цифры
2–9, латиница без `I`, `O` и `l`; годность — правилом нового пароля со словом учётки (часть почты
до «@»); негодный — следующий, не больше трёх выдач, иначе `OneTimeFailed`. Заведение и сброс —
в сессии вызывающего: учётка, хеш и запись журнала уходят в базу одной фиксацией; печатает пароль
и ставит тревогу вызывающий — после фиксации. Пропуска, выданные до сброса, гаснут сменой хеша:
отпечаток пропуска — HMAC от счётчика сеансов и хеша. Проверка «первым — Админ» — без замка:
гонка двух заведений на пустой базе даёт лишний отказ «сначала заведите Админа», а не учётку без
Админа.
"""

from __future__ import annotations

import re
import secrets
import string
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access import journal, passwords
from ai_geo_audit.access.models import JournalAction, User
from ai_geo_audit.access.password_rule import WeakPasswordError, check_new_password
from ai_geo_audit.access.rights import Role

#: Пределы почты (RFC 5321): вся — 254, часть до «@» — 64, метка домена — 63.
MAX_EMAIL, MAX_LOCAL, MAX_LABEL = 254, 64, 63
#: Атом RFC 5322 части до «@»; точки — между атомами, не по краям и не подряд.
_LOCAL = re.compile(r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*")
#: Метка домена: латиница, цифры и «-», «-» не по краям.
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?")
#: Набор разового пароля без похожих знаков и его длина; выдач на один пароль.
ALPHABET = "23456789" + "".join(c for c in string.ascii_letters if c not in "IOl")
LENGTH, DRAWS = 16, 3
#: Срок разового пароля: после него — только сброс.
TERM = timedelta(hours=72)


class AccountError(Exception):
    """Отказ действия с учёткой — словами спеки."""

    text = "отказ"

    def __init__(self) -> None:
        super().__init__(self.text)


class BadEmail(AccountError):  # noqa: N818 -- слово спеки «негодная почта»
    text = "негодная почта"


class EmailTaken(AccountError):  # noqa: N818 -- слово спеки «почта занята»
    text = "почта занята"


class NoAccount(AccountError):  # noqa: N818 -- слово спеки «учётки нет»
    text = "учётки нет"


class FirstAdminRequired(AccountError):  # noqa: N818 -- слово спеки
    text = "сначала заведите Админа"


class OneTimeFailed(AccountError):  # noqa: N818 -- разовый пароль не выдан
    text = "разовый пароль не выдан: три негодных подряд"


def normalize_email(raw: str) -> str:
    """Почта по правилу — срезанная и в нижнем регистре; не по правилу — `BadEmail`."""
    email = raw.strip()
    if not email.isascii():
        raise BadEmail
    email = email.lower()
    if len(email) > MAX_EMAIL or email.count("@") != 1:
        raise BadEmail
    local, domain = email.split("@")
    labels = domain.split(".")
    if len(local) > MAX_LOCAL or not _LOCAL.fullmatch(local) or len(labels) < 2:
        raise BadEmail
    if any(len(label) > MAX_LABEL or not _LABEL.fullmatch(label) for label in labels):
        raise BadEmail
    return email


def one_time_password(word: str) -> str:
    """Разовый пароль, годный правилом нового пароля со словом учётки `word`: кандидат — `draw()`
    модуля, его имя ищется при каждом вызове — подмена генератора доходит и до заведения, и до
    сброса (L187); первый годный — итог, после него выдач нет."""
    for _ in range(DRAWS):
        candidate = draw()
        try:
            check_new_password(candidate, context=(word,))
        except WeakPasswordError:
            continue
        return candidate
    raise OneTimeFailed


def draw() -> str:
    """Кандидат разового пароля: `LENGTH` знаков `secrets.choice` из набора без похожих."""
    return "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))


async def add_account(
    session: AsyncSession, email: str, role: Role, *, now: datetime, author: str
) -> tuple[User, str]:
    """Учётка с разовым паролем и запись журнала «заведение учётки» — в сессии вызывающего.
    Пока нет действующего Админа — только Админ (`FirstAdminRequired`); почта уже есть —
    `EmailTaken` по уникальности базы: по имени ограничения от драйвера целиком, а не по тексту
    отказа (L133), иной отказ — как есть. Возвращает учётку и разовый пароль."""
    address = normalize_email(email)
    if role is not Role.admin and not await _admin_exists(session):
        raise FirstAdminRequired
    password = one_time_password(address.partition("@")[0])
    user = User(
        email=address,
        role=role,
        password_hash=await passwords.hash_password_async(password),
        must_change_password=True,
        otp_expires_at=now + TERM,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as clash:
        driver = getattr(clash.orig, "__cause__", None)  # отказ asyncpg под ошибкой SQLAlchemy
        if getattr(driver, "constraint_name", None) == "uq_users_email":
            raise EmailTaken from None
        raise
    changed = {"before": {}, "after": {"role": role.value, **_state(user)}}
    await journal.write(
        session,
        at=now,
        author=author,
        action=JournalAction.account_created,
        subject=journal.account(user.id),
        details=changed,
    )
    return user, password


async def reset_password(
    session: AsyncSession, email: str, *, now: datetime, author: str
) -> tuple[User, str]:
    """Новый разовый пароль, «сменить пароль» и срок заново, неудачи входа подряд — 0 (учётка,
    закрытая сотней неудач, открыта), запись журнала «сброс пароля» — в сессии вызывающего; учётки
    нет — `NoAccount`. Возвращает учётку и разовый пароль."""
    address = normalize_email(email)
    user = await session.scalar(select(User).where(User.email == address))
    if user is None:
        raise NoAccount
    before = _state(user)
    password = one_time_password(address.partition("@")[0])
    user.password_hash = await passwords.hash_password_async(password)
    user.must_change_password = True
    user.otp_expires_at = now + TERM
    user.failed_in_row = 0
    await session.flush()
    await journal.write(
        session,
        at=now,
        author=author,
        action=JournalAction.password_reset,
        subject=journal.account(user.id),
        details={"before": before, "after": _state(user)},
    )
    return user, password


def _state(user: User) -> dict[str, object]:
    """Поля учётки, что меняют заведение и сброс, — подробности журнала «было → стало» (L176):
    без пароля, хеша и почты; время — UTC до секунды, на «Z»."""
    term = user.otp_expires_at
    stamp = None if term is None else term.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"must_change_password": user.must_change_password, "otp_expires_at": stamp}


async def _admin_exists(session: AsyncSession) -> bool:
    """Есть ли действующий Админ: роль `admin` и учётка активна."""
    query = select(User.id).where(User.role == Role.admin, User.is_active.is_(True)).limit(1)
    return await session.scalar(query) is not None
