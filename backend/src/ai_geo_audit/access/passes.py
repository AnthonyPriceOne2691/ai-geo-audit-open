"""Пропуск входа: выдача, чтение, сверка с учёткой и продление (A145–A153, A166).

Подпись — PyJWT; алгоритм — из `JWT_ALGORITHM` и у выдачи, и у чтения (A149); допуск по времени —
0, умолчание PyJWT (A150). Поля `sub`, `iat`, `exp`, `aud`, `auth_time`, `purpose` и `stamp` — все
обязательны (A146); прав в пропуске нет (A145). Простой — `SESSION_IDLE_MINUTES`, срок входа —
`JWT_TTL_HOURS`: `exp` — меньшее из «`iat` + простой» и «`auth_time` + срок входа» у выдачи и у
продления, чтение дальше этого не принимает (A151). Момент выдачи и продления — с поясом: наивный —
`TypeError`, это ошибка вызывающего, а не отказ человеку. Отпечаток — HMAC-SHA256 от
`<счётчик>:<хеш>` на ключе, выведенном из секрета подписи, на каждый вызов (A166); сверка с учёткой
— `check_pass`, отпечатки — за постоянное время (A152). Отказы — `PassRefused`: «просрочен», «не
принят» и «не действует», текст библиотеки — только в причине исключения. Секрет — правилом
проверки старта `secret_problem()`, при выдаче, чтении и сверке, в любом режиме (A153).
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from hmac import compare_digest
from typing import Any, Literal, Protocol

import jwt

from ai_geo_audit import config
from ai_geo_audit.access.refusals import SignedOutError
from ai_geo_audit.config.startup_checks import SIGNING_PURPOSE, ConfigError, secret_problem

#: Получатель и назначение пропуска входа (ASVS 9.2.2, 9.2.3): пропуск «после пароля, до кода»
#: получит у Ч1.16 своё назначение. Не из `SERVICE_NAME`: смена имени погасила бы все пропуска.
AUDIENCE = "ai-geo-audit:api"
PURPOSE = "access"
#: Поля пропуска — все обязательны при разборе (A146).
FIELDS = ("aud", "auth_time", "exp", "iat", "purpose", "stamp", "sub")
#: Метка ключа отпечатка: ключ выведен из секрета подписи, а не равен ему.
STAMP_LABEL = b"ai-geo-audit stamp key v1"
#: Фразы отказов — спека, «Обозначения»; «не действует» — отказ сверки с учёткой (A152).
PHRASES = {
    "expired": "Пропуск просрочен — войдите заново",
    "invalid": "Пропуск не принят — войдите заново",
    "revoked": "Пропуск больше не действует — войдите заново",
}
#: Текст `TypeError` на наивный момент выдачи или продления — спека, «In scope».
NAIVE_NOW = "now — только с поясом, например datetime.now(UTC)"
#: Учётка — десятичное число без знака и ведущих нулей, цифры ASCII; `fullmatch`, а не `$`: тот
#: пропускает перевод строки в конце.
_SUB = re.compile(r"[1-9][0-9]*")
_STAMP = re.compile(r"[0-9a-f]{16}")

Reason = Literal["expired", "invalid", "revoked"]


class PassHolder(Protocol):
    """Чей пропуск: учётка, хеш пароля, счётчик сеансов, флаг активности. Строка `users` Ч1.7г
    подходит по именам."""

    id: int
    password_hash: str
    session_epoch: int
    is_active: bool


@dataclass(frozen=True, slots=True)
class PassClaims:
    """Прочитанный пропуск: учётка, моменты выдачи, входа и конца (UTC), отпечаток."""

    user_id: int
    issued_at: datetime
    auth_time: datetime
    expires_at: datetime
    stamp: str


class PassRefused(SignedOutError):  # noqa: N818 -- имя отказа из спеки (A146–A152)
    """Пропуск не годится: `reason` — `expired`, `invalid` или `revoked`, `str()` — фраза спеки."""

    def __init__(self, reason: Reason) -> None:
        super().__init__(PHRASES[reason])
        self.reason = reason


class SecretMissingError(ConfigError):
    """Секрет подписи негоден: не задан, заглушка или короче 32 байт (A153)."""


def issue_pass(holder: PassHolder, *, now: datetime | None = None) -> str:
    """Пропуск входа `holder`; `now` — момент выдачи с поясом, по умолчанию — часы. Наивный `now` —
    `TypeError` первой проверкой, до секрета и сборки."""
    iat = _seconds(now)
    return _signed(_secret(), holder, iat=iat, auth_time=iat)


def read_pass(token: str) -> PassClaims:
    """Прочитать пропуск: подпись, поля, время и пределы; негодный — `PassRefused`. Ловится только
    ошибка пропуска (`InvalidTokenError`): ошибка ключа — не вина человека и выходит как есть."""
    secret = _secret()
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[config.access.jwt_algorithm],
            audience=AUDIENCE,
            options={"require": list(FIELDS), "strict_aud": True},
        )
    except jwt.ExpiredSignatureError as error:
        raise PassRefused("expired") from error
    except jwt.InvalidTokenError as error:
        raise PassRefused("invalid") from error
    if not _within_rules(claims):
        raise PassRefused("invalid")
    return PassClaims(
        user_id=int(claims["sub"]),
        issued_at=_moment(claims["iat"]),
        auth_time=_moment(claims["auth_time"]),
        expires_at=_moment(claims["exp"]),
        stamp=claims["stamp"],
    )


def check_pass(claims: PassClaims, holder: PassHolder) -> None:
    """Сверить прочитанный пропуск с учёткой: та же учётка, она активна, отпечаток совпал — иначе
    «не действует» (A152). Отпечатки сверяются всегда и за постоянное время: `compare_digest`
    взят в пространство модуля, его подменяет тест-шпион."""
    expected = _stamp(_secret(), holder.session_epoch, holder.password_hash)
    same_stamp = compare_digest(claims.stamp, expected)
    if not (claims.user_id == holder.id and holder.is_active and same_stamp):
        raise PassRefused("revoked")


def renew_pass(token: str, holder: PassHolder, *, now: datetime | None = None) -> str:
    """Новый пропуск вместо `token`: прочитать, сверить с учёткой и выдать с прежним `auth_time` —
    продление не двигает срок входа (A151, A152). `now` — момент продления с поясом, по умолчанию —
    часы; наивный — `TypeError` первой проверкой. Негодный пропуск — `PassRefused`, нового нет."""
    iat = _seconds(now)
    claims = read_pass(token)
    check_pass(claims, holder)
    return _signed(_secret(), holder, iat=iat, auth_time=int(claims.auth_time.timestamp()))


def _seconds(now: datetime | None) -> int:
    """Момент выдачи или продления — целые секунды UTC: дробь отбрасывается, при допуске 0
    округлённый вверх `iat` выглядел бы пропуском из будущего. Наивный момент (`tzinfo` нет или
    `utcoffset()` — `None`) — `TypeError`: машина прочла бы его своим поясом."""
    if now is None:
        now = datetime.now(UTC)
    elif now.tzinfo is None or now.utcoffset() is None:
        raise TypeError(NAIVE_NOW)
    return int(now.astimezone(UTC).timestamp())


def _signed(secret: str, holder: PassHolder, *, iat: int, auth_time: int) -> str:
    """Поля и подпись пропуска — одни у выдачи и продления: `auth_time` у выдачи — `iat`, у
    продления — прежний."""
    claims = {
        "sub": str(holder.id),
        "iat": iat,
        "exp": min(iat + _idle_seconds(), auth_time + _term_seconds()),
        "aud": AUDIENCE,
        "auth_time": auth_time,
        "purpose": PURPOSE,
        "stamp": _stamp(secret, holder.session_epoch, holder.password_hash),
    }
    return jwt.encode(claims, secret, algorithm=config.access.jwt_algorithm)


def _secret() -> str:
    value = config.access.jwt_secret.get_secret_value()
    problem = secret_problem("JWT_SECRET", value, SIGNING_PURPOSE)
    if problem is not None:
        raise SecretMissingError(f"{problem.env_name}: {problem.why}")
    return value


def _idle_seconds() -> int:
    return config.access.session_idle_minutes * 60


def _term_seconds() -> int:
    return config.access.jwt_ttl_hours * 3600


def _stamp(secret: str, epoch: int, password_hash: str) -> str:
    key = hmac.new(secret.encode(), STAMP_LABEL, hashlib.sha256).digest()
    return hmac.new(key, f"{epoch}:{password_hash}".encode(), hashlib.sha256).hexdigest()[:16]


def _within_rules(claims: dict[str, Any]) -> bool:
    """Свои проверки там, где PyJWT 2.15.1 пропускает: время — `int` (не `bool`, не строка и не
    дробное), назначение, учётка и отпечаток — строки своей формы, `auth_time` не позже `iat`,
    `exp` не дальше простоя от `iat` и срока входа от `auth_time`."""
    iat, exp, auth = claims["iat"], claims["exp"], claims["auth_time"]
    if not all(type(value) is int for value in (iat, exp, auth)):
        return False
    return (
        claims["purpose"] == PURPOSE
        and _form(_SUB, claims["sub"])
        and _form(_STAMP, claims["stamp"])
        and auth <= iat
        and exp <= iat + _idle_seconds()
        and exp <= auth + _term_seconds()
    )


def _form(pattern: re.Pattern[str], value: object) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _moment(seconds: int) -> datetime:
    return datetime.fromtimestamp(seconds, UTC)
