"""Ядро учёток (Ч1.8а, срез 1): правило почты, разовый пароль, первый Админ, «почта занята»,
сброс пароля и запись журнала в транзакции действия — ядро строк A601, A603, A604, A606, A607,
A609, A611 и A613; коды выхода, вывод и тревоги — срез 2, своим файлом. Края правила почты и
генератора, отключённый Админ, ядро заведения и сброс без учётки — тесты без номера.

`P` и его хеш — из Ч1.7а1 (`passtools`), `T` и `T2` — разовые пароли заведения и сброса; знаки,
которых на глаз не различить, — через `chr` (L128). Ожидания — литералами спеки (L317), числа
ядра — постоянными в начале модуля; строки базы читает запрос ORM, он сперва делает `flush`."""

from __future__ import annotations

import string
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any

import passtools
import pytest
from passtools import P
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

from ai_geo_audit.access import accounts, journal
from ai_geo_audit.access.models import AuditRecord, User
from ai_geo_audit.access.passes import PassRefused, check_pass, issue_pass, read_pass
from ai_geo_audit.access.password_rule import WeakPasswordError, check_new_password
from ai_geo_audit.access.passwords import verify_password
from ai_geo_audit.access.rights import Role

signing, password_hash = passtools.signing, passtools.password_hash

#: Длина разового пароля — знаков.
LENGTH = 16
#: Срок разового пароля — от `now` действия.
EXPIRY = timedelta(hours=72)
#: Выдач разового пароля на одно действие — не больше.
DRAWS = 3
#: Выдач в пробе набора и повторов.
SAMPLE = 1000

#: Часы действий — явным `now`.
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
#: Счётчик `id` — на 41: учётка получает номер 42, а не номер строки (L250).
SETVAL = text("SELECT setval(pg_get_serial_sequence('users', 'id'), 41)")
#: Набор разового пароля — латиница и цифры без похожих: `0`/`O`, `1`/`l`/`I`.
ALPHABET = set(string.ascii_letters + string.digits) - set("0O1lI")
#: Слово учётки `veter@example.test`; подменные выдачи — со словом учётки и две годные.
WORD = "veter"
WEAK, SECOND, THIRD = "veterK7mPq2xRt9W", "K7mPq2xRt9WbHn4D", "Hn4DbW9tRx2qPm7K"
#: Знак кельвина: `lower()` дал бы латинскую `k` (L132).
KELVIN = chr(0x212A)
#: Домен в 208 знаков — четыре метки по 50 и `test`: с ним 45 знаков до «@» — почта в 254 знака,
#: 46 — в 255; край длины почты не задевает края части до «@» и меток.
DOMAIN = ("b" * 50 + ".") * 4 + "test"

#: Строка спеки о негодной почте: не почта и почта на знак длиннее предела.
NOT_EMAILS = {"not-an-email": "не-почта", "255-in-all": f"{'a' * 46}@{DOMAIN}"}
#: Края правила почты — годные: почта целиком, часть до «@», метка домена.
GOOD_EDGES = {
    "254-in-all": f"{'a' * 45}@{DOMAIN}",
    "64-before-at": f"{'a' * 64}@example.test",
    "63-in-a-label": f"a@{'b' * 63}.test",
}
#: За краем или вне ASCII — отказ; каждый случай ломает одно (L182).
BAD_EDGES = {
    "65-before-at": f"{'a' * 65}@example.test",
    "64-in-a-label": f"a@{'b' * 64}.test",
    "kelvin": f"{KELVIN}@example.test",
    "cyrillic-letter": f"{chr(0x430)}@example.test",
    "cyrillic-domain": "a@пример.test",
    "two-at": "a@b@example.test",
}
#: ASCII, но не та форма — отказ; каждый случай ломает одно (L182).
BAD_FORMS = {
    "no-at": "a.example.test",
    "one-label": "a@localhost",
    "empty-label": "a@.test",
    "dash-at-label-edge": "a@-b.test",
    "underscore-in-label": "a@exa_mple.test",
    "dot-at-local-edge": ".a@example.test",
    "two-dots-in-local": "a..b@example.test",
}
#: Срок разового пароля в подробностях журнала — ISO UTC с «Z»: прежний (`NOW` − 72 ч) и новый.
OLD_TERM, NEW_TERM = "2026-12-07T12:00:00Z", "2026-12-13T12:00:00Z"
#: Пробелы `str.isspace` — случай на каждый (L305).
SPACES = {"space": " ", "tab": chr(0x9), "vt": chr(0xB), "ff": chr(0xC), "nel": chr(0x85)}
SPACES |= {"nbsp": chr(0xA0), "ls": chr(0x2028), "ps": chr(0x2029)}


class AfterEntryError(Exception):
    """Сбой действия после записи журнала, до фиксации."""


async def add(session: AsyncSession, email: str, role: Role) -> tuple[User, str]:
    """Заведение учётки от консоли в момент `NOW`."""
    return await accounts.add_account(session, email, role, now=NOW, author=journal.CONSOLE)


async def existing(session: AsyncSession, h: str, email: str, **fields: object) -> User:
    """Учётка до действия, зафиксирована по точке сохранения: откат после отказа её не снимет.
    Счётчик сеансов и активность — явно: пропуск читает их без запроса к базе."""
    user = User(email=email, password_hash=h, **({"session_epoch": 0, "is_active": True} | fields))
    session.add(user)
    await session.commit()
    return user


async def counts(db: AsyncSession | AsyncConnection) -> tuple[int, int]:
    """Сколько учёток и записей журнала видит `db`."""
    seen = [await db.scalar(select(func.count()).select_from(m)) for m in (User, AuditRecord)]
    return seen[0], seen[1]


async def users(session: AsyncSession, *columns: Any) -> list[tuple[Any, ...]]:
    """Учётки по колонкам `columns`, по порядку номеров."""
    return [tuple(row) for row in await session.execute(select(*columns).order_by(User.id))]


async def entries(session: AsyncSession) -> list[tuple[Any, ...]]:
    """Записи журнала по порядку: время, автор, действие, предмет."""
    record = (AuditRecord.at, AuditRecord.author, AuditRecord.action, AuditRecord.subject)
    return [tuple(row) for row in await session.execute(select(*record).order_by(AuditRecord.id))]


async def details(session: AsyncSession) -> list[Any]:
    """Подробности записей журнала по порядку."""
    return list(await session.scalars(select(AuditRecord.details).order_by(AuditRecord.id)))


def reason(check: Callable[[], object]) -> str | None:
    """Причина отказа сверки пропуска или правила нового пароля; прошла — `None`."""
    try:
        check()
    except (PassRefused, WeakPasswordError) as refused:
        return refused.reason
    return None


def drawing(monkeypatch: pytest.MonkeyPatch, *draws: str) -> None:
    """Подменный генератор `accounts.draw`: выдачи по порядку из своего кортежа (L187)."""
    queue = iter(draws)
    monkeypatch.setattr(accounts, "draw", lambda: next(queue))


async def test_a603_the_email_is_stored_trimmed_and_in_lower_case(session: AsyncSession) -> None:
    """A603 (ядро): заведение Админа с почтой `"  A@Example.TEST "` на пустой базе — почта в базе
    `a@example.test`."""
    await add(session, "  A@Example.TEST ", Role.admin)
    assert await users(session, User.email) == [("a@example.test",)]


@pytest.mark.parametrize("raw", list(NOT_EMAILS.values()), ids=list(NOT_EMAILS))
async def test_a606_a_bad_email_is_refused_and_no_account_is_made(
    session: AsyncSession, raw: str
) -> None:
    """A606 (ядро): заведение Админа с почтой «не-почта» и с почтой из 255 знаков — отказ
    «негодная почта» (`BadEmail`), учётки нет."""
    with pytest.raises(accounts.BadEmail):
        await add(session, raw, Role.admin)
    assert await users(session, User.email) == []


@pytest.mark.parametrize("raw", list(GOOD_EDGES.values()), ids=list(GOOD_EDGES))
def test_an_email_at_the_edge_of_a_limit_is_accepted(raw: str) -> None:
    """Без номера (L132, L225, L306): почта целиком в 254 знака, часть до «@» в 64, метка домена в
    63 — годны; края считаются после среза пробелов по краям."""
    assert accounts.normalize_email(f" {raw} ") == raw


@pytest.mark.parametrize("raw", list(BAD_EDGES.values()), ids=list(BAD_EDGES))
def test_an_email_past_an_edge_or_outside_ascii_is_refused(raw: str) -> None:
    """Без номера (L132, L268, L306): часть до «@» в 65 знаков, метка в 64, знак кельвина, буква
    кириллицей, домен кириллицей, две «@» — отказ `BadEmail`."""
    with pytest.raises(accounts.BadEmail):
        accounts.normalize_email(raw)


@pytest.mark.parametrize("raw", list(BAD_FORMS.values()), ids=list(BAD_FORMS))
def test_an_ascii_email_of_a_wrong_form_is_refused(raw: str) -> None:
    """Без номера (сверка T6, форма почты): ASCII без «@», домен из одной метки, пустая метка, «-» с
    края метки, «_» в метке, точка с края части до «@» и две точки подряд — отказ `BadEmail`:
    каждая проверка формы краснеет без себя."""
    with pytest.raises(accounts.BadEmail):
        accounts.normalize_email(raw)


@pytest.mark.parametrize("space", list(SPACES.values()), ids=list(SPACES))
def test_a_unicode_space_at_both_edges_is_trimmed(space: str) -> None:
    """Без номера (L305): пробел по обоим краям срезан — почта годна."""
    assert accounts.normalize_email(f"{space}a@example.test{space}") == "a@example.test"


@pytest.mark.parametrize("space", list(SPACES.values()), ids=list(SPACES))
def test_a_unicode_space_inside_is_refused(space: str) -> None:
    """Без номера (L305): тот же пробел внутри части до «@» — отказ `BadEmail`."""
    with pytest.raises(accounts.BadEmail):
        accounts.normalize_email(f"a{space}b@example.test")


def test_a611_one_time_passwords_are_plain_distinct_and_pass_the_rule() -> None:
    """A611: `SAMPLE` выдач разового пароля со словом учётки `veter` — по `LENGTH` знаков из набора
    без похожих, набор — весь; повторов нет; каждый годится `check_new_password` со словом."""
    issued = [accounts.one_time_password(WORD) for _ in range(SAMPLE)]
    shape = ({len(t) for t in issued}, set("".join(issued)), len(set(issued)))
    weak = {reason(partial(check_new_password, t, context=(WORD,))) for t in issued}
    assert (shape, weak) == (({LENGTH}, ALPHABET, SAMPLE), {None})


async def test_a613_a_draw_with_the_account_word_gives_way_to_the_next(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A613 (ядро), первый случай: почта `veter@example.test`; подменный генератор выдаёт сначала
    пароль со словом «veter», затем годный — выдан второй, учётка заведена с ним."""
    drawing(monkeypatch, WEAK, SECOND, THIRD)
    _, T = await add(session, "veter@example.test", Role.admin)
    found = await users(session, User.email, User.password_hash)
    made = [(email, verify_password(SECOND, h)) for email, h in found]
    assert (T, made) == (SECOND, [("veter@example.test", True)])


async def test_a613_weak_draws_up_to_the_limit_fail_and_nothing_is_made(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A613 (ядро), второй случай: негодные выдачи подряд — столько, сколько их разрешено, — и за
    ними годная: сбой `OneTimeFailed`, годная не взята; учётки и записи нет."""
    drawing(monkeypatch, *([WEAK] * DRAWS), SECOND)
    with pytest.raises(accounts.OneTimeFailed):
        await add(session, "veter@example.test", Role.admin)
    assert await counts(session) == (0, 0)


def test_the_last_allowed_draw_is_taken_after_weak_ones(monkeypatch: pytest.MonkeyPatch) -> None:
    """Без номера (L225, L306): негодных выдач подряд — на одну меньше предела, затем годная —
    выдана она, а не следующая."""
    drawing(monkeypatch, *([WEAK] * (DRAWS - 1)), SECOND, THIRD)
    assert accounts.one_time_password(WORD) == SECOND


async def test_a601_the_first_account_must_be_an_admin(session: AsyncSession) -> None:
    """A601 (ядро): пустая база; заведение `m` Руководителем — отказ «сначала заведите Админа»
    (`FirstAdminRequired`); учёток и записей нет."""
    with pytest.raises(accounts.FirstAdminRequired):
        await add(session, "m@example.test", Role.manager)
    assert await counts(session) == (0, 0)


async def test_an_inactive_admin_does_not_count_as_the_first(
    session: AsyncSession, password_hash: str
) -> None:
    """Без номера (план, срез 1, «пока нет действующего Админа»): в базе — только отключённый
    Админ; заведение Руководителя — отказ `FirstAdminRequired`, учётка одна, записей нет."""
    await existing(session, password_hash, "a@example.test", role=Role.admin, is_active=False)
    with pytest.raises(accounts.FirstAdminRequired):
        await add(session, "m@example.test", Role.manager)
    assert await counts(session) == (1, 0)


async def test_an_active_manager_does_not_count_as_the_first_admin(
    session: AsyncSession, password_hash: str
) -> None:
    """Без номера (план, срез 1, «пока нет действующего Админа»): отключённый Админ и действующий
    Руководитель — действующего Админа нет: заведение Юзера — отказ `FirstAdminRequired`, учёток
    две, записей нет."""
    await existing(session, password_hash, "a@example.test", role=Role.admin, is_active=False)
    await existing(session, password_hash, "m@example.test", role=Role.manager)
    with pytest.raises(accounts.FirstAdminRequired):
        await add(session, "u@example.test", Role.user)
    assert await counts(session) == (2, 0)


async def test_a604_a_taken_email_is_refused_and_the_account_stays_as_it_was(
    session: AsyncSession, password_hash: str
) -> None:
    """A604 (ядро): есть Админ `a`; заведение `A@EXAMPLE.TEST` Юзером — «почта занята»
    (`EmailTaken`); после отката транзакции действия учётка одна, роль прежняя, записи нет."""
    await existing(session, password_hash, "a@example.test", role=Role.admin)
    with pytest.raises(accounts.EmailTaken):
        await add(session, "A@EXAMPLE.TEST", Role.user)
    await session.rollback()
    found = (await users(session, User.email, User.role), await entries(session))
    assert found == ([("a@example.test", "admin")], [])


async def test_a_new_account_must_change_its_password_and_is_journaled(
    session: AsyncSession,
) -> None:
    """Без номера (план, срез 1, ядро заведения): пустая база, счётчик `id` — на 41; заведение `a`
    Админом от консоли — учётка 42, «сменить пароль», срок — `now` + `EXPIRY`, `T` годится хешу;
    запись в той же сессии: `now`, «консоль», «заведение учётки», предмет по номеру (L297)."""
    await session.execute(SETVAL)
    user, T = await add(session, "a@example.test", Role.admin)
    made = await users(session, User.id, User.role, User.must_change_password, User.otp_expires_at)
    fits = [verify_password(T, h) for (h,) in await users(session, User.password_hash)]
    assert (user.id, made, fits, await entries(session)) == (
        42,
        [(42, "admin", True, NOW + EXPIRY)],
        [True],
        [(NOW, "консоль", "account_created", "user:42")],
    )


async def test_the_creation_entry_tells_before_and_after(session: AsyncSession) -> None:
    """Без номера (план, L176; спека, «In scope»: подробности — «было → стало»): заведение Админа —
    до — пусто, после — роль, «сменить пароль» и срок разового пароля; ни пароля, ни хеша, ни
    почты."""
    await add(session, "a@example.test", Role.admin)
    after = {"role": "admin", "must_change_password": True, "otp_expires_at": NEW_TERM}
    assert await details(session) == [{"before": {}, "after": after}]


async def test_a607_a_reset_gives_a_new_password_and_revokes_the_issued_pass(
    session: AsyncSession, password_hash: str
) -> None:
    """A607 (ядро): есть `u` (учётка 42) с паролем `P`, прежним сроком и пропуском `p`; сброс `u`
    от консоли — `T2` годится хешу, `P` — нет; «сменить пароль», срок заново — `now` + `EXPIRY`;
    `check_pass(p)` — отказ; запись «сброс пароля» от консоли. Строка — заново из базы, а не из
    карты сессии: `populate_existing` (L246)."""
    await session.execute(SETVAL)
    u = await existing(session, password_hash, "u@example.test", otp_expires_at=NOW - EXPIRY)
    p = issue_pass(u, now=datetime.now(UTC))
    _, T2 = await accounts.reset_password(
        session, "u@example.test", now=NOW, author=journal.CONSOLE
    )
    query = select(User).where(User.email == "u@example.test")
    again = (await session.execute(query.execution_options(populate_existing=True))).scalar_one()
    fits = (verify_password(T2, again.password_hash), verify_password(P, again.password_hash))
    state = (again.must_change_password, again.otp_expires_at)
    assert (fits, state, reason(lambda: check_pass(read_pass(p), again))) == (
        (True, False),
        (True, NOW + EXPIRY),
        "revoked",
    )
    assert await entries(session) == [(NOW, "консоль", "password_reset", "user:42")]


async def test_the_reset_entry_tells_before_and_after(
    session: AsyncSession, password_hash: str
) -> None:
    """Без номера (план, L176): сброс учётки без «сменить пароль» и с прошлым сроком — до — они же,
    после — «сменить пароль» и срок заново; ни пароля, ни хеша, ни почты."""
    await existing(session, password_hash, "u@example.test", otp_expires_at=NOW - EXPIRY)
    await accounts.reset_password(session, "u@example.test", now=NOW, author=journal.CONSOLE)
    before = {"must_change_password": False, "otp_expires_at": OLD_TERM}
    after = {"must_change_password": True, "otp_expires_at": NEW_TERM}
    assert await details(session) == [{"before": before, "after": after}]


async def test_a_reset_zeroes_the_failures_in_a_row_in_its_transaction(
    session: AsyncSession, password_hash: str
) -> None:
    """Без номера (Ч1.8б, A637): учётка закрыта сотней неудач подряд; сброс — неудачи подряд 0 в
    сессии сброса, до её фиксации: открыта тем же действием, что выдало новый пароль."""
    u = await existing(session, password_hash, "u@example.test", failed_in_row=100)
    await accounts.reset_password(session, "u@example.test", now=NOW, author=journal.CONSOLE)
    query = select(User.failed_in_row).where(User.id == u.id)
    assert await session.scalar(query) == 0


async def test_a_reset_finds_the_account_by_its_raw_email(
    session: AsyncSession, password_hash: str
) -> None:
    """Без номера (правило почты у сброса): есть `u@example.test`; сброс по `"  U@Example.TEST "` —
    та же учётка: почта сброса идёт тем же правилом, что при заведении."""
    u = await existing(session, password_hash, "u@example.test")
    found, _ = await accounts.reset_password(
        session, "  U@Example.TEST ", now=NOW, author=journal.CONSOLE
    )
    assert found.id == u.id


async def test_a_reset_skips_a_draw_with_the_account_word(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, password_hash: str
) -> None:
    """Без номера (правило нового пароля у сброса — как у заведения): у `veter@example.test` первая
    выдача несёт слово учётки — негодна; выдан следующий годный."""
    await existing(session, password_hash, "veter@example.test")
    drawing(monkeypatch, WEAK, SECOND)
    _, issued = await accounts.reset_password(
        session, "veter@example.test", now=NOW, author=journal.CONSOLE
    )
    assert issued == SECOND


async def test_another_integrity_failure_is_not_a_taken_email(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера (покрытие изменённого): база отказала заведению иным ограничением, а не
    уникальностью почты, — отказ базы идёт как есть, а не «почта занята»: иначе любой отказ
    целостности назывался бы занятой почтой. Отказ ставит хеш не того вида — проверка хеша
    учётки."""

    async def plain(_p: str) -> str:
        return "plain-text-hash"

    monkeypatch.setattr(accounts.passwords, "hash_password_async", plain)
    with pytest.raises(IntegrityError) as refused:
        await add(session, "a@example.test", Role.admin)
    assert "ck_users_password_hash" in str(refused.value)


#: Проверка в транзакции теста, чьё имя несёт `uq_users_email` внутри (L133); уходит с откатом.
PROBE = "ck_probe_not_uq_users_email"
ADD_PROBE = text(
    "ALTER TABLE users ADD CONSTRAINT ck_probe_not_uq_users_email CHECK (email <> 'x@example.test')"
)


async def test_a_taken_email_is_told_by_the_whole_constraint_name(session: AsyncSession) -> None:
    """Без номера (план, L133): «почта занята» — по имени ограничения от драйвера целиком, а не по
    тексту отказа: отказ проверки, чьё имя несёт `uq_users_email` внутри, идёт как есть."""
    await session.execute(ADD_PROBE)
    with pytest.raises((IntegrityError, accounts.EmailTaken)) as refused:
        await add(session, "x@example.test", Role.admin)
    assert (refused.type, PROBE in str(refused.value)) == (IntegrityError, True)


async def test_a_reset_of_a_missing_account_is_refused(session: AsyncSession) -> None:
    """Без номера (план, срез 1, сброс без учётки): пустая база; сброс `x` — отказ «учётки нет»
    (`NoAccount`), записей нет."""
    with pytest.raises(accounts.NoAccount):
        await accounts.reset_password(session, "x@example.test", now=NOW, author=journal.CONSOLE)
    assert await counts(session) == (0, 0)


async def test_a609_a_failure_after_the_journal_entry_leaves_neither_account_nor_entry(
    committed: AsyncEngine,
) -> None:
    """A609: сбой после записи журнала внутри действия — ни учётки, ни записи. Действие —
    транзакция вызывающего на настоящих фиксациях: учётка и запись в ней видны, затем сбой до
    фиксации; новое соединение не видит ни той, ни другой — своей транзакции у записи нет (L247)."""
    inside = None
    with suppress(AfterEntryError):
        async with AsyncSession(committed) as action, action.begin():
            await add(action, "a@example.test", Role.admin)
            inside = await counts(action)
            raise AfterEntryError
    async with committed.connect() as conn:
        after = await counts(conn)
    assert (inside, after) == ((1, 1), (0, 0))
