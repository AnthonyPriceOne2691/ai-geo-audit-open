"""Ворота входа: путь вне поимённого списка открытых — только с годным пропуском.

Пропуск читается только из `X-Access-Token`: `Authorization` занят паролем сайта, адрес оседает
в журналах. Список открытых — точные строки с причинами, без шаблонов, и зависит от режима: в бою
— здоровье и вход, в разработке и тестах — ещё схема и две консоли API (A51). Пропуск годен, только
если строка `users` есть и пропуск с ней сверен: подъём счётчика сеансов, смена пароля и
отключение гасят его сразу. Вошедшего ворота кладут в состояние запроса; зависимость закрытого
роутера берёт его оттуда, нет его — `signed-out`. Поверх неё — `working_user` (временный пароль —
`change-password`) и `needs(право)` (нет права — `permission` с названием права).
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import Request, Security
from fastapi.security import APIKeyHeader

from ai_geo_audit import config
from ai_geo_audit.access.models import User
from ai_geo_audit.access.passes import PassRefused, check_pass, read_pass
from ai_geo_audit.access.refusals import NoRightError
from ai_geo_audit.access.rights import Actor, Right, require
from ai_geo_audit.api.contract import Refusal
from ai_geo_audit.storage.engine import get_engine
from ai_geo_audit.storage.session import session_scope

log = logging.getLogger("ai_geo_audit.api")

TOKEN_HEADER = "X-Access-Token"  # noqa: S105 -- имя заголовка, не секрет
#: Открытые без пропуска пути — точной строкой и с причиной.
OPEN_PATHS: dict[str, str] = {
    "/api/health": "здоровье: его спрашивают сторож и проверка контейнера, у них нет пропуска",
    "/api/auth/login": "вход: пропуск выдаёт он сам, у входящего его ещё нет (Ч1.9б)",
}
SCHEMA_PATH = "/api/openapi.json"
SWAGGER_PATH = "/api/docs"
REDOC_PATH = "/api/redoc"
#: Схема и консоли API — открыты только в разработке и тестах; в бою их нет (A51).
CONSOLE_PATHS: dict[str, str] = {
    SCHEMA_PATH: "схема API: её читают консоли разработки; в бою её нет",
    SWAGGER_PATH: "консоль API: только в разработке и тестах; в бою её нет",
    REDOC_PATH: "вторая консоль API: только в разработке и тестах; в бою её нет",
}


def consoles_on() -> bool:
    """Схема и консоли API — в `dev` и `test`, в `prod` их нет: «настройкой» из решения
    проверяющего читается режим `APP_ENV`, своей настройки нет."""
    return config.app.env != "prod"


def open_paths() -> dict[str, str]:
    """Список открытых по режиму: в бою — здоровье и вход, иначе — ещё схема и две консоли."""
    return OPEN_PATHS | CONSOLE_PATHS if consoles_on() else dict(OPEN_PATHS)


@dataclass(frozen=True, slots=True)
class Visitor:
    """Вошедший: учётка под `Actor`, почта, признак «сменить пароль» и счётчик сеансов, прочитанный
    воротами: по нему выход гасит сеансы только один раз."""

    actor: Actor
    email: str
    must_change_password: bool
    session_epoch: int

    @property
    def name(self) -> str:
        """Имя вошедшего — его почта (A41 Ч1.3а, A42 Ч1.3)."""
        return self.email


VisitorCheck = Callable[[str], Awaitable[Visitor | None]]


async def visitor_for(token: str) -> Visitor | None:
    """Вошедший по пропуску или `None`: пропуск прочитан, строка `users` есть и сверена с ним.
    Причина отказа — строкой журнала процесса с номером учётки, если он прочитан; текста пропуска
    в журнале нет. Строка читается одной короткой транзакцией движка процесса; сбой базы уходит
    наружу — ворота отвечают `internal`, вход не открывается."""
    try:
        claims = read_pass(token)
    except PassRefused as refused:
        log.info("пропуск отклонён: %s", refused)
        return None
    async with session_scope(get_engine("api")) as session:
        user = await session.get(User, claims.user_id)
        if user is None:
            log.info("пропуск отклонён: учётки нет, учётка %d", claims.user_id)
            return None
        try:
            check_pass(claims, user)
        except PassRefused as refused:
            log.info("пропуск отклонён: %s, учётка %d", refused, claims.user_id)
            return None
        return Visitor(user.actor(), user.email, user.must_change_password, user.session_epoch)


#: Схема входа для схемы API: заголовок пропуска. Сама проверка — в воротах.
_pass_header = APIKeyHeader(name=TOKEN_HEADER, auto_error=False)


async def signed_in(request: Request, _token: str | None = Security(_pass_header)) -> Visitor:
    """Зависимость закрытого роутера: вошедший — из состояния запроса; нет его — отказ."""
    visitor = getattr(request.state, "visitor", None)
    if not isinstance(visitor, Visitor):
        raise Refusal("signed-out")
    return visitor


async def working_user(visitor: Visitor = Security(signed_in)) -> Visitor:
    """Вошедший без временного пароля: с признаком «сменить пароль» — отказ `change-password` на
    любом маршруте, кроме маршрутов входа."""
    return working(visitor)


def working(visitor: Visitor) -> Visitor:
    """Тело `working_user` без декоратора зависимости — его видят порчи."""
    if visitor.must_change_password:
        raise Refusal("change-password")
    return visitor


@dataclass(frozen=True, slots=True)
class Needs:
    """Зависимость «нужно право»: поле `right` читают обходы без вызова. Право — `require`
    Ч1.7в по роли и личным правам; нет его — `permission` с фразой, что называет право."""

    right: Right

    async def __call__(self, visitor: Visitor = Security(working_user)) -> Visitor:
        return allowed(visitor, self.right)


def allowed(visitor: Visitor, right: Right) -> Visitor:
    """Тело `Needs` без декоратора зависимости — его видят порчи. Отключённую учётку ворота не
    пропускают: отказ `require` о ней вышел бы наружу сбоем, а не входом."""
    try:
        require(visitor.actor, right)
    except NoRightError as refused:
        raise Refusal("permission", detail=str(refused)) from refused
    return visitor


def needs(right: Right) -> Needs:
    """Зависимость маршрута с правом `right`."""
    return Needs(right)


#: Маршруты входа под голым `signed_in` — поимённым списком (метод, путь).
SIGN_IN_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/api/auth/me"),
        ("POST", "/api/auth/renew"),
        ("POST", "/api/auth/logout"),
        ("POST", "/api/auth/password"),
    }
)
