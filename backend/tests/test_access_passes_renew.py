"""Продление пропуска, сверка с учёткой и простой из настройки (A151, A152) — Ч1.7в.

Без базы и без сети. `U`, `S`, `p`, поля `p`, подпись и фикстуры — `passtools.py`, как у тестов
выдачи и чтения Ч1.7б. «Подписан `S`» в строке продления — пропуск, собранный тестом: поля, не
названные в строке, — как у `p`, `exp` — `iat` + простой или меньше, отпечаток верный. Выдача и
продление — с явным `now` с поясом, чтение — по настоящим часам; «сейчас» — секунда теста. Строк
`=30` у A151 три — выдачи, продления и чтения: у каждой свой тест (L316). Фразы отказов —
литералами спеки. Тесты без номера — утверждения спеки без примера, строками decisions 2026-12-08:
тест-шпион сверки, отказ наивному `now` у выдачи и продления, `now` со смещением +05:00.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone, tzinfo

import passtools
import pytest
from passtools import PHRASES, Holder, P, S, fields_of_p, refusal, signed, stamp_of, use_secret

from ai_geo_audit.access import passes, passwords
from ai_geo_audit.access.passes import PassRefused, check_pass, issue_pass, read_pass, renew_pass

#: Фикстуры пропуска — общие, из `passtools`: pytest ищет фикстуры по именам в пространстве
#: модуля.
signing, password_hash, holder = passtools.signing, passtools.password_hash, passtools.holder
#: Текст `TypeError` на наивный `now` — спека, «In scope».
NAIVE = "now — только с поясом, например datetime.now(UTC)"


def second() -> tuple[int, datetime]:
    """«Сейчас» теста: секунда и тот же момент с поясом UTC."""
    now = int(time.time())
    return now, datetime.fromtimestamp(now, UTC)


def signed_s(now: int, holder: Holder, *, iat: int, auth_time: int, exp: int) -> str:
    """«Подписан `S`» строки продления: поля `p` секунды `now` с `iat`, `auth_time` и `exp`."""
    return signed({**fields_of_p(now, holder), "iat": iat, "auth_time": auth_time, "exp": exp})


def refused(call: Callable[[], object]) -> PassRefused:
    """Отказ сверки или продления — исключение `PassRefused`: нового пропуска нет."""
    with pytest.raises(PassRefused) as caught:
        call()
    return caught.value


def rehashed(holder: Holder) -> Holder:
    """`U` с новым хешем того же `P`: соль новая."""
    return replace(holder, password_hash=passwords.hash_password(P))


#: Учётка после события строки A152: новый хеш, счётчик 1, учётка 8, отключена.
CHANGES: dict[str, Callable[[Holder], Holder]] = {
    "new-hash": rehashed,
    "epoch-1": lambda holder: replace(holder, session_epoch=1),
    "account-8": lambda holder: replace(holder, id=8),
    "disabled": lambda holder: replace(holder, is_active=False),
}


class NoOffset(tzinfo):
    """Пояс без смещения: `utcoffset()` — `None`, момент с ним наивный."""

    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        return None

    def dst(self, dt: datetime | None) -> timedelta | None:
        return None

    def tzname(self, dt: datetime | None) -> str | None:
        return None


#: Наивные моменты: без `tzinfo` и с поясом без смещения.
NAIVE_MOMENTS = [
    pytest.param(lambda: datetime.now(UTC).replace(tzinfo=None), id="no-tzinfo"),
    pytest.param(lambda: datetime.now(UTC).replace(tzinfo=NoOffset()), id="no-offset"),
]


def test_a151_read_at_59_minutes(holder: Holder) -> None:
    """A151: `issue_pass(U, now=−59 мин)`, чтение сейчас — принят."""
    moment = datetime.now(UTC) - timedelta(minutes=59)
    assert read_pass(issue_pass(holder, now=moment)).user_id == 7


def test_a151_expired_after_61_minutes(holder: Holder) -> None:
    """A151: `issue_pass(U, now=−61 мин)`, продлений не было — «просрочен»: простой дольше
    60 мин."""
    found = refusal(issue_pass(holder, now=datetime.now(UTC) - timedelta(minutes=61)))
    assert (found.reason, str(found)) == ("expired", PHRASES["expired"])


def test_a151_renew_gives_idle_from_now(holder: Holder) -> None:
    """A151: `renew_pass`, `S`: `iat` −10 мин, `auth_time` −30 мин — `exp` — сейчас + 60 мин."""
    now, moment = second()
    token = signed_s(now, holder, iat=now - 600, auth_time=now - 1800, exp=now + 3000)
    assert read_pass(renew_pass(token, holder, now=moment)).expires_at == moment + timedelta(
        minutes=60
    )


def test_a151_renew_keeps_auth_time(holder: Holder) -> None:
    """A151: тот же новый пропуск — `auth_time` прежний: −30 мин."""
    now, moment = second()
    token = signed_s(now, holder, iat=now - 600, auth_time=now - 1800, exp=now + 3000)
    renewed = read_pass(renew_pass(token, holder, now=moment))
    assert renewed.auth_time == moment - timedelta(minutes=30)


def test_a151_renew_stops_at_login_term(holder: Holder) -> None:
    """A151: `renew_pass`, `S`: `iat` −10 мин, `auth_time` −11 ч 30 мин — `exp` — `auth_time` +
    12 ч."""
    now, moment = second()
    auth = now - (11 * 3600 + 1800)
    # `exp` у `S` — `iat` + 20 мин, ниже потолка входа: прежний пропуск ответом не пройдёт.
    token = signed_s(now, holder, iat=now - 600, auth_time=auth, exp=now + 600)
    renewed = read_pass(renew_pass(token, holder, now=moment))
    assert renewed.expires_at == datetime.fromtimestamp(auth, UTC) + timedelta(hours=12)


def test_a151_renew_of_expired_pass(holder: Holder) -> None:
    """A151: `renew_pass` пропуска, выданного 61 мин назад, — «просрочен»; нового пропуска нет."""
    token = issue_pass(holder, now=datetime.now(UTC) - timedelta(minutes=61))
    found = refused(lambda: renew_pass(token, holder))
    assert (found.reason, str(found)) == ("expired", PHRASES["expired"])


def test_a151_renew_with_login_term_setting(
    holder: Holder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A151: `JWT_TTL_HOURS=2`; продление: `iat` −10, `auth_time` −90 мин — `exp` — `auth_time` +
    2 ч."""
    use_secret(monkeypatch, S, term_hours=2)
    now, moment = second()
    auth = now - 5400
    # `exp` у `S` — `iat` + 20 мин, ниже потолка входа: прежний пропуск ответом не пройдёт.
    token = signed_s(now, holder, iat=now - 600, auth_time=auth, exp=now + 600)
    renewed = read_pass(renew_pass(token, holder, now=moment))
    assert renewed.expires_at == datetime.fromtimestamp(auth, UTC) + timedelta(hours=2)


def test_a151_issue_with_idle_setting(holder: Holder, monkeypatch: pytest.MonkeyPatch) -> None:
    """A151: `SESSION_IDLE_MINUTES=30`; `issue_pass(U)` — `exp` — `iat` + 30 мин."""
    use_secret(monkeypatch, S, idle_minutes=30)
    claims = read_pass(issue_pass(holder))
    assert claims.expires_at - claims.issued_at == timedelta(minutes=30)


def test_a151_two_renewals_in_a_row(holder: Holder) -> None:
    """A151: два `renew_pass` подряд одного пропуска — оба годны, `auth_time` у обоих один."""
    token = issue_pass(holder)
    first, again = read_pass(renew_pass(token, holder)), read_pass(renew_pass(token, holder))
    assert first.auth_time == again.auth_time == read_pass(token).auth_time


def test_a151_renew_with_idle_setting(holder: Holder, monkeypatch: pytest.MonkeyPatch) -> None:
    """A151: `SESSION_IDLE_MINUTES=30`; `renew_pass`, `S`: `iat` −10, `auth_time` −30 мин — `exp` —
    сейчас + 30 мин."""
    use_secret(monkeypatch, S, idle_minutes=30)
    now, moment = second()
    token = signed_s(now, holder, iat=now - 600, auth_time=now - 1800, exp=now + 1200)
    assert read_pass(renew_pass(token, holder, now=moment)).expires_at == moment + timedelta(
        minutes=30
    )


def test_a151_read_takes_idle_from_setting(holder: Holder, monkeypatch: pytest.MonkeyPatch) -> None:
    """A151: `SESSION_IDLE_MINUTES=90`; `read_pass(issue_pass(U))` — принят: чтение берёт простой из
    настройки."""
    use_secret(monkeypatch, S, idle_minutes=90)
    assert read_pass(issue_pass(holder)).user_id == 7


def test_a151_read_refuses_beyond_idle_setting(
    holder: Holder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A151: `SESSION_IDLE_MINUTES=30`; подписан `S`, `exp` — `iat` + 31 мин — «не принят»: дальше
    срока простоя."""
    use_secret(monkeypatch, S, idle_minutes=30)
    now = int(time.time())
    found = refusal(signed({**fields_of_p(now, holder), "exp": now + 31 * 60}))
    assert (found.reason, str(found)) == ("invalid", PHRASES["invalid"])


def test_a152_check_accepts_own_pass(holder: Holder) -> None:
    """A152: `check_pass(read_pass(p), U)` — принят: отказа нет."""
    check_pass(read_pass(issue_pass(holder)), holder)


@pytest.mark.parametrize("change", sorted(CHANGES))
def test_a152_check_refuses(holder: Holder, change: str) -> None:
    """A152: тот же `p`: у `U` новый хеш того же `P` (соль новая — отпечаток другой), счётчик
    сеансов 1 (так гасят выход и «выйти везде»), учётка 8 с теми же хешем и счётчиком (пропуск
    чужой учётки), `U` отключена — «не действует», вид `signed-out`."""
    claims = read_pass(issue_pass(holder))
    found = refused(lambda: check_pass(claims, CHANGES[change](holder)))
    assert (found.reason, str(found), found.kind) == ("revoked", PHRASES["revoked"], "signed-out")


@pytest.mark.parametrize("change", ["new-hash", "disabled"])
def test_a152_renew_refuses_after_change(holder: Holder, change: str) -> None:
    """A152: `renew_pass(p, U)` после смены хеша или отключения — «не действует»; нового пропуска
    нет."""
    token = issue_pass(holder)
    found = refused(lambda: renew_pass(token, CHANGES[change](holder)))
    assert (found.reason, str(found)) == ("revoked", PHRASES["revoked"])


def test_check_compares_stamps_through_compare_digest(
    holder: Holder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера (решение ведущей 2026-12-07): сверка отпечатков идёт через `compare_digest` из
    пространства `passes` — за постоянное время — с отпечатком пропуска и отпечатком учётки по
    формуле спеки. Порчу «`==` вместо `compare_digest`» убивает этот шпион."""
    calls: list[tuple[str, str]] = []
    real = passes.compare_digest

    def spy(given: str, expected: str) -> bool:
        calls.append((given, expected))
        return real(given, expected)

    monkeypatch.setattr(passes, "compare_digest", spy)
    claims = read_pass(issue_pass(holder))
    check_pass(claims, holder)
    assert calls == [(claims.stamp, stamp_of(S, 0, holder.password_hash))]


@pytest.mark.parametrize("moment", NAIVE_MOMENTS)
def test_issue_refuses_naive_now(
    holder: Holder, monkeypatch: pytest.MonkeyPatch, moment: Callable[[], datetime]
) -> None:
    """Без номера (спека, «In scope»; решение ведущей 2026-12-08): наивный `now` у `issue_pass` —
    `TypeError` с текстом спеки, первой проверкой: при пустом секрете — он, а не отказ секрета.
    Текст сверяется целиком."""
    use_secret(monkeypatch, "")
    with pytest.raises(TypeError) as caught:
        issue_pass(holder, now=moment())
    assert str(caught.value) == NAIVE


@pytest.mark.parametrize("moment", NAIVE_MOMENTS)
def test_renew_refuses_naive_now(
    holder: Holder, monkeypatch: pytest.MonkeyPatch, moment: Callable[[], datetime]
) -> None:
    """Без номера (спека, «In scope»; решение ведущей 2026-12-08): наивный `now` у `renew_pass` —
    `TypeError` с текстом спеки, первой проверкой: до чтения пропуска и секрета. Текст сверяется
    целиком."""
    token = issue_pass(holder)
    use_secret(monkeypatch, "")
    with pytest.raises(TypeError) as caught:
        renew_pass(token, holder, now=moment())
    assert str(caught.value) == NAIVE


def test_aware_now_in_other_offset_is_the_same_moment(holder: Holder) -> None:
    """Без номера (спека, «In scope»: в пропуске — секунды UTC): `now` со смещением +05:00 —
    постоянным, не поясом машины и без базы поясов — даёт те же секунды, что тот же момент в UTC,
    и у выдачи, и у продления."""
    _now, moment = second()
    plus_five = moment.astimezone(timezone(timedelta(hours=5)))
    issued = read_pass(issue_pass(holder, now=plus_five))
    # Первый пропуск — с тем же `now`: по часам он встал бы на секунду позже продления.
    renewed = read_pass(renew_pass(issue_pass(holder, now=plus_five), holder, now=plus_five))
    assert (issued.issued_at, renewed.issued_at) == (moment, moment)
