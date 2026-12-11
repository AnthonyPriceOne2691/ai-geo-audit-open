"""Помощники тестов пропуска (Ч1.7б, Ч1.7в): учётка `U`, секрет `S`, настройки входа, поля `p`,
подпись подделок и отказ чтения. Фикстуры тоже здесь — модули тестов берут их импортом по именам.

`P` — пароль `U`. Секрет `S` — 64 латинских знака: им же подписаны подделки HS512, а PyJWT 2.15.1
с ключом короче 64 байт у HS512 даёт `InsecureKeyLengthWarning`, под `filterwarnings = error` —
ошибку теста. Фразы отказов — литералами спеки, а не словарём модуля: правка текста в коде видна
тестам.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass

import jwt
import pytest
from pydantic import SecretStr

from ai_geo_audit import config
from ai_geo_audit.access import passwords
from ai_geo_audit.access.passes import PassRefused, read_pass

#: `P` — «сосна-река-гора-ветер», пароль учётки `U`.
P = "сосна-река-гора-ветер"
#: `S` — секрет подписи тестов, 64 латинских знака; другой секрет — тоже 64.
S = "k" * 64
OTHER = "v" * 64
#: Фразы отказов — спека, «Обозначения».
PHRASES = {
    "expired": "Пропуск просрочен — войдите заново",
    "invalid": "Пропуск не принят — войдите заново",
    "revoked": "Пропуск больше не действует — войдите заново",
}


@dataclass
class Holder:
    """`PassHolder` тестов: учётка, хеш пароля, счётчик сеансов, флаг активности."""

    id: int
    password_hash: str
    session_epoch: int
    is_active: bool


def use_secret(
    monkeypatch: pytest.MonkeyPatch, secret: str, *, term_hours: int = 12, idle_minutes: int = 60
) -> None:
    """Настройки входа: секрет `secret`, алгоритм HS256, срок входа и простой — по умолчанию 12 ч
    и 60 мин, как в спеке; окружение не влияет."""
    access = config.AccessSettings(
        jwt_secret=SecretStr(secret),
        jwt_algorithm="HS256",
        jwt_ttl_hours=term_hours,
        session_idle_minutes=idle_minutes,
    )
    monkeypatch.setattr(config, "access", access)


@pytest.fixture(autouse=True)
def signing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Секрет подписи — `S`, срок входа 12 ч, простой 60 мин."""
    use_secret(monkeypatch, S)


@pytest.fixture(scope="module")
def password_hash() -> str:
    """`H` — `hash_password(P)`, один раз на модуль."""
    return passwords.hash_password(P)


@pytest.fixture
def holder(password_hash: str) -> Holder:
    """`U` — учётка 7, хеш `H`, счётчик сеансов 0, активна."""
    return Holder(id=7, password_hash=password_hash, session_epoch=0, is_active=True)


def stamp_of(secret: str, epoch: int, password_hash: str) -> str:
    """Отпечаток по формуле спеки: HMAC-SHA256 от `<счётчик>:<хеш>` на ключе HMAC(секрет, метка),
    первые 16 знаков hex."""
    key = hmac.new(secret.encode(), b"ai-geo-audit stamp key v1", hashlib.sha256).digest()
    return hmac.new(key, f"{epoch}:{password_hash}".encode(), hashlib.sha256).hexdigest()[:16]


def fields_of_p(now: int, holder: Holder) -> dict[str, object]:
    """Поля `p`, выданного в секунду `now`, — как их называет спека."""
    return {
        "sub": "7",
        "iat": now,
        "exp": now + 3600,
        "aud": "ai-geo-audit:api",
        "auth_time": now,
        "purpose": "access",
        "stamp": stamp_of(S, holder.session_epoch, holder.password_hash),
    }


def signed(fields: dict[str, object], *, key: str = S, algorithm: str = "HS256") -> str:
    """«Подписан `S`»: поля — подписью PyJWT, по умолчанию секретом `S` и HS256."""
    return jwt.encode(fields, key, algorithm=algorithm)


def payload(token: str) -> dict[str, object]:
    """Поля пропуска без проверки подписи."""
    return dict(jwt.decode(token, options={"verify_signature": False}))


def refusal(token: str) -> PassRefused:
    """Отказ чтения — исключение `PassRefused`."""
    with pytest.raises(PassRefused) as caught:
        read_pass(token)
    return caught.value
