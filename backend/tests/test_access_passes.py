"""Пропуск входа: выдача и чтение (A145–A150, A153, A166).

Без базы и без сети. `U` — учётка 7 с хешем `H` от `P` (Ч1.7а1), счётчик сеансов 0, активна; `p` —
её пропуск, выданный сейчас. Учётка, секрет `S`, настройки входа, поля `p`, подпись и фикстуры — в
`passtools.py`, общие с тестами продления Ч1.7в. Подделки («подписан `S`») собирает помощник теста
тем же PyJWT: поля, не названные в строке, — как у `p`, отпечаток — формулой спеки. Чтение — по
настоящим часам, время в строке — от «сейчас». Фразы отказов и тексты секрета — литералами спеки, а
не словарями модуля: правка текста в коде видна тестам. Тесты без номера — сверх спеки, строками
decisions 2026-12-07: форма отпечатка и учётки, время не `int`, получатель списком, секрет вида
ключа, точный предел срока входа, явный `now`, формула отпечатка.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import jwt
import passtools
import pytest
from jwt.utils import base64url_decode, base64url_encode
from passtools import (
    OTHER,
    PHRASES,
    Holder,
    P,
    S,
    fields_of_p,
    payload,
    refusal,
    signed,
    stamp_of,
    use_secret,
)
from pydantic import SecretStr

from ai_geo_audit import config
from ai_geo_audit.access import passwords
from ai_geo_audit.access.passes import SecretMissingError, issue_pass, read_pass
from ai_geo_audit.access.refusals import SignedOutError

#: Фикстуры пропуска — общие, из `passtools`: pytest ищет фикстуры по именам в пространстве
#: модуля.
signing, password_hash, holder = passtools.signing, passtools.password_hash, passtools.holder
#: Назначение секрета в отказах: что подписывает и как получить.
SIGNING = "подпись пропусков: openssl rand -hex 32"
#: Ключ вида PEM: правило секрета его пропускает — 32 байта есть, заглушки нет.
PEM = "-----BEGIN PUBLIC KEY-----\n" + "A" * 64 + "\n-----END PUBLIC KEY-----\n"

Forgery = Callable[[int, Holder], str]


def without(name: str) -> Forgery:
    """Подделка: поля `p` без поля `name`."""

    def build(now: int, holder: Holder) -> str:
        fields = fields_of_p(now, holder)
        del fields[name]
        return signed(fields)

    return build


def changed(
    change: Callable[[int], dict[str, object]], *, key: str = S, algorithm: str = "HS256"
) -> Forgery:
    """Подделка: поля `p`, поверх — `change(now)`; подпись — `key` и `algorithm`."""

    def build(now: int, holder: Holder) -> str:
        return signed({**fields_of_p(now, holder), **change(now)}, key=key, algorithm=algorithm)

    return build


def unsigned(now: int, holder: Holder) -> str:
    """`alg: none`: поля `p`, подписи нет."""
    return jwt.encode(fields_of_p(now, holder), "", algorithm="none")


def sub_swapped(now: int, holder: Holder) -> str:
    """`p` после подписи: `sub` 7 заменён на 8, подпись прежняя."""
    head, body, signature = issue_pass(holder).split(".")
    fields = json.loads(base64url_decode(body))
    fields["sub"] = "8"
    swapped = base64url_encode(json.dumps(fields, separators=(",", ":")).encode()).decode()
    return ".".join((head, swapped, signature))


#: Подделки A146–A150: случай — сборка по секунде «сейчас» и учётке, причина отказа и кто отказал:
#: PyJWT (`True`, его ошибка — причиной исключения) или свои проверки (`False`, причины нет).
FORGERIES: dict[str, tuple[Forgery, str, bool]] = {
    "no-exp": (without("exp"), "invalid", True),
    "no-iat": (without("iat"), "invalid", True),
    "no-sub": (without("sub"), "invalid", True),
    "no-auth_time": (without("auth_time"), "invalid", True),
    "no-stamp": (without("stamp"), "invalid", True),
    "aud-foreign": (changed(lambda now: {"aud": "foreign:api"}), "invalid", True),
    "aud-none": (without("aud"), "invalid", True),
    "purpose-second-factor": (changed(lambda now: {"purpose": "second-factor"}), "invalid", False),
    "purpose-none": (without("purpose"), "invalid", True),
    "sub-abc": (changed(lambda now: {"sub": "abc"}), "invalid", False),
    "sub-empty": (changed(lambda now: {"sub": ""}), "invalid", False),
    "sub-number": (changed(lambda now: {"sub": 7}), "invalid", True),
    "auth-after-iat": (changed(lambda now: {"auth_time": now + 1}), "invalid", False),
    "auth-float": (changed(lambda now: {"auth_time": now - 0.5}), "invalid", False),
    "auth-string": (changed(lambda now: {"auth_time": str(now)}), "invalid", False),
    "alg-none": (unsigned, "invalid", True),
    "hs512": (changed(lambda now: {}, algorithm="HS512"), "invalid", True),
    "other-secret": (changed(lambda now: {}, key=OTHER), "invalid", True),
    "sub-swapped": (sub_swapped, "invalid", True),
    "exp-this-second": (changed(lambda now: {"exp": now}), "expired", True),
    "iat-future": (changed(lambda now: {"iat": now + 3600}), "invalid", True),
    "beyond-login-term": (
        changed(lambda now: {"auth_time": now - 45000, "exp": now + 1800}),
        "invalid",
        False,
    ),
    "beyond-idle": (changed(lambda now: {"exp": now + 61 * 60}), "invalid", False),
}


def forge(case: str, holder: Holder) -> str:
    """Подделка случая `case`, собранная в эту секунду."""
    build, _reason, _by_library = FORGERIES[case]
    return build(int(time.time()), holder)


def secret_refusal(call: Callable[[], object]) -> str:
    """Текст отказа секрета — исключения `SecretMissingError`."""
    with pytest.raises(SecretMissingError) as caught:
        call()
    return str(caught.value)


def test_a145_read_gives_user_and_moments(holder: Holder) -> None:
    """A145: `read_pass(p)` — `PassClaims`: учётка 7, `issued_at` и `auth_time` — момент выдачи."""
    now = datetime.now(UTC)
    moment = datetime.fromtimestamp(int(now.timestamp()), UTC)
    claims = read_pass(issue_pass(holder, now=now))
    assert (claims.user_id, claims.issued_at, claims.auth_time) == (7, moment, moment)


def test_a145_expires_after_idle(holder: Holder) -> None:
    """A145: `read_pass(p).expires_at` — момент выдачи + 60 мин."""
    now = datetime.now(UTC)
    moment = datetime.fromtimestamp(int(now.timestamp()), UTC)
    assert read_pass(issue_pass(holder, now=now)).expires_at == moment + timedelta(minutes=60)


def test_a145_field_names(holder: Holder) -> None:
    """A145: имена полей `p` — ровно `aud`, `auth_time`, `exp`, `iat`, `purpose`, `stamp`, `sub`:
    прав в пропуске нет."""
    names = ["aud", "auth_time", "exp", "iat", "purpose", "stamp", "sub"]
    assert sorted(payload(issue_pass(holder))) == names


def test_a145_audience_and_purpose(holder: Holder) -> None:
    """A145: `aud` и `purpose` у `p` — `ai-geo-audit:api` и `access`."""
    found = payload(issue_pass(holder))
    assert (found.get("aud"), found.get("purpose")) == ("ai-geo-audit:api", "access")


def test_a145_no_hash_in_fields(holder: Holder) -> None:
    """A145: в полях `p` нет ни хеша `H`, ни восьми его знаков подряд."""
    values = [str(value) for value in payload(issue_pass(holder)).values()]
    h = holder.password_hash
    pieces = {h[i : i + 8] for i in range(len(h) - 7)}
    assert [piece for piece in pieces for value in values if piece in value] == []


def test_a146_without_exp(holder: Holder) -> None:
    """A146: подписан `S`, нет `exp` — «не принят»; не `KeyError` и не 500."""
    assert refusal(forge("no-exp", holder)).reason == "invalid"


@pytest.mark.parametrize("case", ["no-iat", "no-sub", "no-auth_time"])
def test_a146_without_field(holder: Holder, case: str) -> None:
    """A146: подписан `S`: нет `iat`; нет `sub`; нет `auth_time` — «не принят» в каждом случае."""
    assert refusal(forge(case, holder)).reason == "invalid"


def test_a146_without_stamp(holder: Holder) -> None:
    """A146: подписан `S`, нет `stamp` — «не принят»: пропусков без отпечатка не бывает."""
    assert refusal(forge("no-stamp", holder)).reason == "invalid"


@pytest.mark.parametrize("case", ["aud-foreign", "aud-none"])
def test_a146_audience(holder: Holder, case: str) -> None:
    """A146: подписан `S`, `aud` чужой или его нет — «не принят»."""
    assert refusal(forge(case, holder)).reason == "invalid"


@pytest.mark.parametrize("case", ["purpose-second-factor", "purpose-none"])
def test_a146_purpose(holder: Holder, case: str) -> None:
    """A146: подписан `S`, `purpose` — `second-factor` или нет — «не принят»: другое назначение."""
    assert refusal(forge(case, holder)).reason == "invalid"


@pytest.mark.parametrize("case", sorted(FORGERIES))
def test_a146_refusal_texts(holder: Holder, case: str) -> None:
    """A146: текст каждого отказа A146–A150 — одна из двух фраз, вид `signed-out`; текст
    библиотеки — только в причине исключения: её ошибка — причиной, когда отказала она."""
    build, reason, by_library = FORGERIES[case]
    refused = refusal(build(int(time.time()), holder))
    assert (refused.reason, str(refused), refused.kind) == (reason, PHRASES[reason], "signed-out")
    assert isinstance(refused, SignedOutError)
    assert isinstance(refused.__cause__, jwt.InvalidTokenError) is by_library


@pytest.mark.parametrize("case", ["sub-abc", "sub-empty", "sub-number"])
def test_a147_sub_not_a_number(holder: Holder, case: str) -> None:
    """A147: подписан `S`, `sub` — `"abc"`, `""` или число 7 — «не принят»."""
    assert refusal(forge(case, holder)).reason == "invalid"


def test_a148_auth_after_iat(holder: Holder) -> None:
    """A148: подписан `S`, `auth_time` позже `iat` на секунду — «не принят»."""
    assert refusal(forge("auth-after-iat", holder)).reason == "invalid"


@pytest.mark.parametrize("case", ["auth-float", "auth-string"])
def test_a148_auth_not_integer(holder: Holder, case: str) -> None:
    """A148: подписан `S`, `auth_time` дробное или строкой — «не принят»."""
    assert refusal(forge(case, holder)).reason == "invalid"


def test_a149_alg_none(holder: Holder) -> None:
    """A149: `alg: none`, подписи нет — «не принят»."""
    assert refusal(forge("alg-none", holder)).reason == "invalid"


def test_a149_hs512(holder: Holder) -> None:
    """A149: подписан `S` алгоритмом HS512 — «не принят»: алгоритм — только HS256 из настройки."""
    assert refusal(forge("hs512", holder)).reason == "invalid"


def test_a149_other_secret(holder: Holder) -> None:
    """A149: подписан другим секретом — «не принят»."""
    assert refusal(forge("other-secret", holder)).reason == "invalid"


def test_a149_sub_swapped(holder: Holder) -> None:
    """A149: в `p` после подписи `sub` 7 заменён на 8 — «не принят»."""
    assert refusal(forge("sub-swapped", holder)).reason == "invalid"


def test_a149_algorithm_from_settings(holder: Holder, monkeypatch: pytest.MonkeyPatch) -> None:
    """A149: настройки собраны в обход проверки (`model_construct`) с `HS512`, секрет 64 байта;
    `read_pass(issue_pass(U))` — принят, заголовок — `HS512`: алгоритм из настройки и у выдачи, и у
    чтения."""
    access = config.AccessSettings.model_construct(
        jwt_secret=SecretStr(S), jwt_algorithm="HS512", jwt_ttl_hours=12, session_idle_minutes=60
    )
    monkeypatch.setattr(config, "access", access)
    token = issue_pass(holder)
    assert jwt.get_unverified_header(token)["alg"] == "HS512"
    assert read_pass(token).user_id == 7


def test_a150_exp_this_second(holder: Holder) -> None:
    """A150: подписан `S`, `exp` — текущая секунда — «просрочен»: допуск по времени — 0."""
    assert refusal(forge("exp-this-second", holder)).reason == "expired"


def test_a150_iat_in_future(holder: Holder) -> None:
    """A150: подписан `S`, `iat` — через час — «не принят»: пропуск из будущего."""
    assert refusal(forge("iat-future", holder)).reason == "invalid"


def test_a150_beyond_login_term(holder: Holder) -> None:
    """A150: подписан `S`, `auth_time` −12 ч 30 мин, `exp` +30 мин — «не принят»: дальше срока
    входа."""
    assert refusal(forge("beyond-login-term", holder)).reason == "invalid"


def test_a150_beyond_idle(holder: Holder) -> None:
    """A150: подписан `S`, `exp` — `iat` + 61 мин — «не принят»: дальше срока простоя."""
    assert refusal(forge("beyond-idle", holder)).reason == "invalid"


def test_a166_stamp_needs_secret(holder: Holder, monkeypatch: pytest.MonkeyPatch) -> None:
    """A166: отпечаток `H` при другом секрете — другой: без секрета его не посчитать."""
    first = read_pass(issue_pass(holder)).stamp
    use_secret(monkeypatch, OTHER)
    assert read_pass(issue_pass(holder)).stamp != first


def test_a166_stamp_follows_epoch_and_hash(holder: Holder) -> None:
    """A166: отпечаток `p` — 16 знаков hex; отпечатки `U` при счётчике 1 и при новом хеше того же
    `P` — не равны ему."""
    stamp = read_pass(issue_pass(holder)).stamp
    epoch = read_pass(issue_pass(replace(holder, session_epoch=1))).stamp
    rehashed = replace(holder, password_hash=passwords.hash_password(P))
    assert re.fullmatch(r"[0-9a-f]{16}", stamp)
    assert stamp not in (epoch, read_pass(issue_pass(rehashed)).stamp)


def test_a153_empty_secret_at_issue(holder: Holder, monkeypatch: pytest.MonkeyPatch) -> None:
    """A153: пустой `JWT_SECRET`, `issue_pass(U)` — `SecretMissingError`: имя и
    `openssl rand -hex 32`."""
    use_secret(monkeypatch, "")
    assert secret_refusal(lambda: issue_pass(holder)) == "JWT_SECRET: не задано — " + SIGNING


def test_a153_secret_31_bytes(holder: Holder, monkeypatch: pytest.MonkeyPatch) -> None:
    """A153: секрет 31 байт — `SecretMissingError` «короче 32 байт»."""
    use_secret(monkeypatch, "k" * 31)
    assert secret_refusal(lambda: issue_pass(holder)) == "JWT_SECRET: короче 32 байт — " + SIGNING


@pytest.mark.parametrize(
    "secret", [pytest.param("k" * 32, id="latin-32"), pytest.param("щ" * 16, id="cyrillic-16")]
)
def test_a153_secret_32_bytes_issues(
    holder: Holder, monkeypatch: pytest.MonkeyPatch, secret: str
) -> None:
    """A153: секрет — 32 латинских знака; 16 кириллических букв, 32 байта — пропуск выдан: длина
    секрета — в байтах."""
    use_secret(monkeypatch, secret)
    assert read_pass(issue_pass(holder)).user_id == 7


def test_a153_placeholder_secret(holder: Holder, monkeypatch: pytest.MonkeyPatch) -> None:
    """A153: секрет `CHANGE_ME_` и 40 знаков — `SecretMissingError` «заглушка из .env.example»."""
    use_secret(monkeypatch, "CHANGE_ME_" + "x" * 40)
    text = "JWT_SECRET: стоит заглушка из .env.example — " + SIGNING
    assert secret_refusal(lambda: issue_pass(holder)) == text


def test_a153_empty_secret_at_read(holder: Holder, monkeypatch: pytest.MonkeyPatch) -> None:
    """A153: пустой секрет, `read_pass(p)` — `SecretMissingError` с именем `JWT_SECRET`."""
    token = issue_pass(holder)
    use_secret(monkeypatch, "")
    assert secret_refusal(lambda: read_pass(token)) == "JWT_SECRET: не задано — " + SIGNING


@pytest.mark.parametrize(
    "stamp",
    [
        pytest.param(7, id="number"),
        pytest.param("", id="empty"),
        pytest.param("A" * 16, id="upper"),
        pytest.param("a" * 15, id="short"),
        pytest.param("g" * 16, id="not-hex"),
    ],
)
def test_stamp_of_wrong_form_refused(holder: Holder, stamp: object) -> None:
    """Сверх спеки: отпечаток — строка из 16 знаков `[0-9a-f]`; числом,
    пустой, заглавными, из 15 знаков или не hex — «не принят», а не `TypeError` у сверки Ч1.7в."""
    fields = {**fields_of_p(int(time.time()), holder), "stamp": stamp}
    assert refusal(signed(fields)).reason == "invalid"


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda now: {"iat": str(now)}, id="iat-string"),
        pytest.param(lambda now: {"exp": now + 1800.5}, id="exp-float"),
        pytest.param(lambda now: {"auth_time": True}, id="auth_time-true"),
    ],
)
def test_time_fields_must_be_int(
    holder: Holder, change: Callable[[int], dict[str, object]]
) -> None:
    """Сверх спеки: PyJWT приводит время через `int()`, поэтому поля
    времени сверяются на `int`: `iat` строкой, `exp` дробное и `auth_time` = true — «не принят»,
    а не `TypeError` у сверки пределов."""
    now = int(time.time())
    assert refusal(signed({**fields_of_p(now, holder), **change(now)})).reason == "invalid"


def test_audience_list_refused(holder: Holder) -> None:
    """Сверх спеки: `aud` — список из нашего и чужого — «не принят»:
    получатель сверяется строго, `strict_aud`."""
    fields = {**fields_of_p(int(time.time()), holder), "aud": ["ai-geo-audit:api", "foreign:api"]}
    assert refusal(signed(fields)).reason == "invalid"


@pytest.mark.parametrize(
    "sub",
    [
        pytest.param("+7", id="plus"),
        pytest.param("07", id="leading-zero"),
        pytest.param(chr(0x667), id="arabic-indic-seven"),
        pytest.param("7\n", id="newline"),
    ],
)
def test_sub_of_wrong_form_refused(holder: Holder, sub: str) -> None:
    """Сверх спеки: учётка — десятичное число цифрами ASCII без знака и
    ведущих нулей: `+7`, `07`, семёрка U+0667 и `7` с переводом строки — «не принят», хотя `int()`
    их берёт."""
    fields = {**fields_of_p(int(time.time()), holder), "sub": sub}
    assert refusal(signed(fields)).reason == "invalid"


def test_key_shaped_secret_is_not_a_refusal(
    holder: Holder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Сверх спеки: секрет вида ключа PEM проходит правило секрета, но
    PyJWT его не берёт — `InvalidKeyError` выходит из чтения как есть, а не «не принят»: ошибка
    ключа — не вина человека."""
    token = signed(fields_of_p(int(time.time()), holder))
    use_secret(monkeypatch, PEM)
    with pytest.raises(jwt.InvalidKeyError):
        read_pass(token)


def test_login_term_limit_is_inclusive(holder: Holder) -> None:
    """Сверх спеки: `exp` ровно на сроке входа от `auth_time` — принят, секундой дальше — «не
    принят»: предел включительный, срок входа — `JWT_TTL_HOURS` в секундах."""
    now = int(time.time())
    fields = {**fields_of_p(now, holder), "iat": now - 1800, "exp": now + 1800}
    term_start = now + 1800 - 12 * 3600
    assert read_pass(signed({**fields, "auth_time": term_start})).user_id == 7
    assert refusal(signed({**fields, "auth_time": term_start - 1})).reason == "invalid"


def test_explicit_now_is_the_moment(holder: Holder) -> None:
    """Сверх спеки: явный `now` — момент выдачи, а не часы; доли секунды отбрасываются, а не
    округляются: при допуске 0 округлённый вверх `iat` выглядел бы пропуском из будущего."""
    second = int(time.time()) - 600
    claims = read_pass(issue_pass(holder, now=datetime.fromtimestamp(second + 0.7, UTC)))
    assert claims.issued_at == datetime.fromtimestamp(second, UTC)


def test_stamp_formula(holder: Holder) -> None:
    """Сверх спеки: отпечаток выданного пропуска — по формуле спеки: HMAC-SHA256 от
    `<счётчик>:<хеш>` на ключе HMAC(секрет, «ai-geo-audit stamp key v1»), первые 16 знаков hex."""
    assert read_pass(issue_pass(holder)).stamp == stamp_of(S, 0, holder.password_hash)
