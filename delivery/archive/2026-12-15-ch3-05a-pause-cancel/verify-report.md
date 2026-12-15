# Verify report — Ч3.5а «Пауза и отмена»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**Чтецы:** третья проверяющая — права и гонки: «да» на `a07e6cc`, затем на разницу до `a995c87`,
на автора смены статуса и на перенос `626bc5d` (2026-12-15), замечаний нет; r4 — видимые тексты:
«да» на `a07e6cc`, её [М]2 исправлен в `92967fb`, [М]1 — строка Ч3.5б.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T14:46:13Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T14:46:13Z на `626bc5d`: примеры A1751–A1790 с тестами, чтение
прав и гонок — «да», дайджест подписан. Судья — CI запроса, номер прогона — в его описании.

## Прогоны на машине

Свои контейнеры Postgres 16 и Redis, код — архив коммита. Это не полный pytest: из 222 файлов
тестов здесь — названные, весь набор — в CI.
Первые пять строк — до переноса на Ч3.7, остальные — после.

| Что | На чём | Итог |
|---|---|---|
| красный набор, 8 файлов | `3526369`, конец 2026-12-15T11:06:16Z | 5 файлов падают на импорте, 14 тестов — на колонках, ревизии и настройке, 144 прошли |
| 8 файлов поставки и 21 соседний | `16fdf0a`, конец 2026-12-15T13:03:27Z | 764 из 764 |
| два файла, изменённые после | дерево `c4fcbea`, конец 2026-12-15T13:05:55Z | 52 из 52 |
| 31 именная порча кода | `16fdf0a`, конец 2026-12-15T13:05:24Z | убиты 29, живы 2 |
| те же 2 порчи на исправленных тестах | дерево `c4fcbea`, конец 2026-12-15T13:06:00Z | убиты 2 из 2 |
| 39 файлов после переноса | код `363cce9`, конец 2026-12-15T14:29:44Z | 878 из 880, 2 упали — оба теста исправлены, код прежний |
| три файла с исправленными тестами | `7ff4800` и A965 из Ч3.7, конец 2026-12-15T14:31:21Z | 65 из 65 |
| тест автора смены без правки кода | `3a4c40a`, конец 2026-12-15T14:31:30Z | 5 из 5 падают: автор — сервис |
| 35 именных порч кода | `7ff4800`, конец 2026-12-15T14:34:42Z | убиты 35 из 35 |
| 47 файлов из 222 на слиянии с Ч3.7 `1651dc3` | `626bc5d`, конец 2026-12-15T14:55:22Z | 1442 из 1442, пик 269 МБ |
| ещё два файла с откатом базы ниже 0018: `test_sets_models.py`, `test_sets_steps.py` (L471) | `813a4d8`, конец 2026-12-15T14:55:42Z | 81 из 81 |

Две живые порчи первого прогона убирали перечитывание строки под замком (`populate_existing`) у
действия и у отмены очереди. Слабы были тесты, код верен: прочитанный объект никто не держал, и
строка читалась заново сама.

Два упавших после переноса: мой тест чужой ошибки базы ждал прежнее имя внешнего ключа — первым
теперь срабатывает ключ журнала смен; A965 поставки Ч3.9б откатывал базу на один шаг, а не на
названную ревизию, — исправлен в Ч3.7. Порчи на слиянии не повторялись: файлы `audits`, `worker`,
`access`, `queue` и ревизии с `7ff4800` не менялись.

После `626bc5d` влиты ещё две вершины Ч3.7 — `c79035f` и её сдача `4875ddd`: в них памятка выката
`deploy/README.md` и `delivery/`. Код и тесты те же, что на `626bc5d`.

## Дайджест

`BASE=1651dc3 LINT_SPEC=delivery/active/spec.md bash scripts/lint/assert_digest.sh` на `626bc5d`,
снят до 2026-12-15T14:56:00Z; вывод ниже — дословно, основа в клоне названа веткой. После вливания main снимается
заново.

## Assertion digest (ревью ожиданий, не кода)

База: `base-ch3-07-3` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **189**, из них без ссылки на пример спеки:
**28**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A1751	assert found == {
A1752	assert found == [False, True, True, False, True]
-	assert (found, can_cancel(off)) == ([()] * len(AuditStatus), False)
-	assert allowed(ACTORS["u"], Seen(_S.PAUSED, None, Role.user), True) == ()
A1753	assert acted == changed(number, _S.PAUSED, ring=False)
A1753	assert await paused_columns(number) == ("person", 1, "user")
A1753	assert await entries() == [entry("u", "audit_paused", number, '{"role": "user"}')]
A1754	assert acted == changed(number, _S.PAUSED, ring=True)
A1754	assert (await state())["a"][1:4] == ("paused", job(1), "b")
A1754	assert await paused_columns(number) == ("person", 3, "manager")
A1755	assert (no, before) == ((Refused.PAUSE_OFF, PAUSE_OFF), [])
A1755	assert statuses == {"a": "queued", "b": "paused", "c": "paused"}
A1756	assert (no, await state(), await entries()) == ((Refused.CONFLICT, CONFLICT), before, [])
A1757	assert acted == changed(number, _S.QUEUED, ring=True)
A1757	assert await paused_columns(number) == (None, None, None)
A1757	assert (await entries())[1] == entry("u2", "audit_resumed", number, '{"role": "user"}')
A1758	assert (kind, kept) == (Refused.CONFLICT, ("person", 3, "manager"))
A1758	assert acted.status is _S.QUEUED
A1759	assert (no, acted.status) == ((Refused.PAUSE_OFF, PAUSE_OFF), _S.QUEUED)
A1760	assert (kind, acted.status) == (Refused.CONFLICT, _S.QUEUED)
A1761	assert claimed.number == numbers["a"]
A1761	assert (await state())["a"][1:4] == ("running", job(2), "b")
A1762	assert [(a.status, a.ring) for a in acted] == [
A1762	assert await paused_columns(numbers["c"]) == (None, None, None)
A1762	assert cancels == [
A1763	assert (no, (await state())["a"][1], await entries()) == (
A1764	assert (kind, await state(), await entries()) == (Refused.CONFLICT, before, [])
A1765	assert acted == changed(number, _S.QUEUED, ring=True)
A1765	assert ((await state())["a"][1:], reason) == (("queued", job(1), "b", None), None)
A1765	assert await entries() == [
A1766	assert (kind, statuses, await entries()) == (Refused.SAME_AUDIT, ["failed", "queued"], [])
A1766	assert words.startswith(f"аудит № {first} не возвращён: такой же аудит уже идёт: № {second}")
-	assert (kind, (await state())["a"][1]) == (Refused.BUSY, "failed")
-	assert (no, await entries()) == ((Refused.NOT_FOUND, f"аудита № {number + 1} нет"), [])
A1771	assert (off, first, again, on) == (False, ((False, 1), 1), ((False, 1), 1), True)
A1771	assert await entries() == [
A1771	assert (caught.value.kind, caught.value.words) == (Refused.PERMISSION, SWITCH_ROLE)
A1772	assert kept == [("paused", ("person", 1, "user"))] * 2
A1772	assert [acted.status for acted in lifted] == [_S.QUEUED] * 2
-	assert (acted.status, (await state())["b"][1]) == (_S.CANCELLED, "queued")
-	assert [e[1] for e in await entries()] == ["audit_cancelled"]
A1770	assert str(caught.value) == "Пауза для Юзеров — да или нет"
A1770	assert (await current(committed), await entries()) == ((True, 0), [])
A1783	assert {action: journal.WORDS[action] for action in NEW_WORDS} == NEW_WORDS
A1783	assert caught.value.constraint_name == "ck_audit_log_action"
A1784	assert ((await state())["a"][1], await entries()) == ("queued", [])
A1786	assert (str(caught.value), sent) == (words, [])
A1786	assert (str(caught.value), sent) == (DISABLED, [])
-	assert (inside, after) == ("5s", "0")
-	assert ((await state())["a"][1], await entries()) == ("queued", [])
-	assert await fetch(CHANGES) == [(number, *change)]
-	assert await cancel(committed, "m", 2, numbers["b"]) == 2
-	assert await fetch(CHANGES) == [
A1773	assert (held.holds, waiters, before, paused) == (
A1773	assert (lost, answer.holds) == (Held(False, f"аудит № {number} сейчас «на паузе»"), True)
A1774	assert (found, log) == ((AuditStatus.PAUSED, Refused.CONFLICT, 1), ["audit_paused"])
A1774	assert resume_first == (AuditStatus.QUEUED, AuditStatus.CANCELLED, 1)
A1774	assert cancel_first == (AuditStatus.CANCELLED, Refused.CONFLICT, 1)
A1774	assert log == [
A1774	assert (waiters, cancelled, (await state())["a"][1]) == (1, Refused.CONFLICT, "done")
A1774	assert await entries() == []
A1774	assert (acted.status, acted.ring, waiters) == (AuditStatus.CANCELLED, True, 1)
A1774	assert held == Held(False, f"аудит № {number} сейчас «отменён»")
A1774	assert [e[1] for e in await entries()] == ["audit_cancelled"]
A1774	assert (waiters, acted) == (1, changed(number, AuditStatus.PAUSED, ring=True))
A1774	assert (await state())["a"][1:4] == ("paused", job(1), "a")
A1774	assert await paused_columns(number) == ("person", ACTORS["m"].user_id, "manager")
A1775	assert (found, waiters, claimed.number) == (2, 1, None)
A1775	assert after == {"a": "cancelled", "b": "cancelled"}
A1775	assert (claimed.number, found) == (numbers["a"], 1)
A1775	assert after == {"a": "running", "b": "cancelled"}
A1775	assert [n for n, status in after.items() if status == "running"] == taken
A1775	assert list(after.values()).count("cancelled") == found == 3 - len(taken)
-	assert (step.attempt, step.written) == (1, True)
A1776	assert (kind, (await state())["a"][1], await entries()) == (Refused.BUSY, "queued", [])
A1776	assert 4.5 <= waited < 10, waited
-	assert (before, after) == (AuditStatus.PAUSED, AuditStatus.CANCELLED)
-	assert caught.value.kind == Refused.CONFLICT
A1774	assert (acted.status, waiters, claimed.number) == (AuditStatus.PAUSED, 1, None)
A1774	assert (await state())["a"][1:3] == ("paused", None)
A1774	assert await paused_columns(number) == ("person", ACTORS["m"].user_id, "manager")
A1774	assert (paused, status) == (AuditStatus.PAUSED, "paused")
A1774	assert (claimed.number, job_id, started is None) in {
A1774	assert await paused_columns(number) == ("person", ACTORS["m"].user_id, "manager")
A1789	assert (off, paused, await user_pause(committed)) == (
A1789	assert {name: row[1] for name, row in (await state()).items()} == {
A1790	assert (waiters, kind, words) == (1, Refused.SAME_AUDIT, same)
A1790	assert (
A1790	assert (acted.status, busy, after) == (
A1790	assert [e[1] for e in await entries()] == ["audit_retried"]
A1776	assert found == [(Refused.BUSY, BUSY)] * 2
A1776	assert ((await state())["a"][1], await user_pause(committed), await entries()) == (
-	assert (waiters, found, await entries()) == (1, (Refused.CONFLICT, CONFLICT), [])
A1785	assert await refused_by(*BASE, audit(**changes)) == constraint
A1767	assert found == 5
A1767	assert after == dict.fromkeys("abcde", "cancelled") | {
A1767	assert [(e[0], e[1], e[2]) for e in log] == [("user:3", "queue_cancelled", None)]
A1767	assert json.loads(log[0][3]) == {
A1768	assert (kind, untouched, found) == (Refused.CONFLICT, (before, []), 4)
A1768	assert (after["d"], after["e"], after["i"]) == ("cancelled", "paused", "queued")
A1769	assert (no.kind, no.words, sent) == (Refused.PERMISSION, QUEUE_ROLE, [])
A1769	assert (statuses(await state()), await entries()) == (before, [])
A1769	assert (sent, statuses(await state()), await entries()) == ([], before, [])
A1769	assert WORDS[field] == no.args[0]
-	assert (found, statuses(await state()), await entries()) == (
-	assert (before, found) == ("queued", 2)
-	assert statuses(await state()) == {"a": "cancelled", "b": "cancelled"}
-	assert json.loads((await entries())[-1][3])["numbers"] == [numbers["a"], numbers["b"]]
A1775	assert (waiters, found) == (1, 1)
A1775	assert statuses(await state()) == {"a": "running", "b": "cancelled"}
A1775	assert json.loads((await entries())[0][3])["numbers"] == [numbers["b"]]
A1781	assert rang == RINGS
A1781	assert {name: outcome.ring for name, outcome in found.items()} == {
A1782	assert lines == [NOT_SENT.format(number)]
A1782	assert MARK not in caplog.text
A1782	assert "127.0.0.1:1" not in caplog.text
A1785	assert up.returncode == 0, up.stdout + up.stderr
A1785	assert columns == ["pause_reason", "paused_by", "paused_role"]
A1785	assert foreign == ["FOREIGN KEY (paused_by) REFERENCES users(id) ON DELETE RESTRICT"]
A1785	assert accepted == ["ок"] * len(NEW_ACTIONS)
A1785	assert check.returncode == 0, check.stdout + check.stderr
A1785	assert dbtools.alembic("upgrade", BEFORE_PAUSE).returncode == 0
A1785	assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
A1785	assert listed(up[2]) == sorted([*listed(before[2]), *NEW_ACTIONS])
A1785	assert (down, refused) == (before, ["CheckViolationError"])
A1785	assert down[:2] == ([], [])
A1785	assert dbtools.alembic("upgrade", PAUSE).returncode == 0
A1785	assert down.returncode != 0
A1785	assert REFUSED.format(2) in down.stderr, down.stderr
A1785	assert (after, kept) == (before, 3)
A1770	assert (first, same, off) == (Versioned(True, 0), Versioned(True, 0), Versioned(False, 1))
A1770	assert refused == [(USER_PAUSE,)] * 3
A1770	assert await rows(session) == [("user_pause", 1, False)]
-	assert step.state is ClaimState.DONE, step
-	assert claimed.number is not None, claimed
A1777	assert (outcome, platform.sent) == (Outcome.LOST, ["q1"])
A1777	assert (await state())["a"][1:4] == ("paused", job(1), "a")
A1777	assert await attempts(committed, number) == {"q1": "done"}
A1778	assert (outcome, platform.sent) == (Outcome.LOST, ["q1", "q2"])
A1778	assert (await state())["a"][1] == "cancelled"
A1778	assert await attempts(committed, number) == {"q1": "done", "q2": "running"}
A1779	assert (outcome, platform.sent) == (Outcome.LOST, ["q1", "q2"])
A1779	assert (await state())["a"][1] == "paused"
A1779	assert await attempts(committed, number) == {"q1": "done", "q2": "done"}
A1780	assert (claimed.number, outcome, again.sent) == (number, Outcome.DONE, ["q3"])
A1780	assert await attempts(committed, number) == {"q1": "done", "q2": "done", "q3": "done"}
-	assert claimed.number == number, claimed
-	assert first is not None and first.written, first
A1780	assert found is not None and (found.state, found.written) == (ClaimState.RUNNING, False)
A1780	assert written is True
A1780	assert await fetch(REASONS, number, "q1") == [(1, "done", None)]
A1780	assert late is not None and (late.state, late.attempt, late.written) == (
A1780	assert stale is False
A1780	assert await fetch(REASONS, number, "q1") == [
A1780	assert (lost, ended, ran) == (Outcome.LOST, Outcome.DONE, [job(1)])
A1780	assert (before.sent, again.sent) == (["q1"], ["q2", "q3"])
-	assert step is not None and (step.attempt, step.written) == (attempt, True), step
-	assert third is not None and (third.attempt, third.written) == (TRIES, True), third
-	assert spent is not None and (spent.state, spent.written) == (ClaimState.EXHAUSTED, False)
-	assert await fetch(REASONS, number, "q1") == [
-	assert (str(caught.value), sent) == (words, [])
A1787	assert await grab(work, "q1") is not None
A1787	assert (lost, await state()) == ([Outcome.LOST, Outcome.LOST, None], before)
A1787	assert await attempts(committed, number) == {"q1": "running"}
A1787	assert step is not None and step.written, step
A1787	assert (answered, state_written) == (True, Outcome.LOST)
A1787	assert (await state())["a"][3] == "a"
A1787	assert await attempts(committed, number) == {"q1": "done"}
A1787	assert step is not None and step.written, step
A1787	assert (claimed.number, written) == (number, [True])
A1787	assert asked is not None and asked.written is False, asked
A1787	assert await fetch(REASONS, number, "q1") == [(1, "done", None)]
A1787	assert step is not None and step.written, step
A1787	assert (written, await attempts(committed, number)) == (kept, {"q1": after})
A1787	assert step is not None and step.written, step
A1787	assert (waiters, written) == (1, False)
A1787	assert await attempts(committed, number) == {"q1": "running"}
A1787	assert step is not None and step.written, step
A1787	assert (written, (await state())["a"][1]) == (False, status)
A1787	assert await attempts(committed, number) == {"q1": "running"}
A1788	assert await stages.answer(work, step.number, {"page": target})
A1788	assert (sorted(sent), at_pause) == (sorted(rows), len(rows))
A1788	assert set(rows.values()) == {"done"}
A1788	assert {f"p{i:02}" for i in range(10)} <= set(rows)
A1788	assert (await state())["a"][1] == "paused"
A1788	assert step is not None and step.written, target
A1788	assert await stages.answer(work, step.number, {"page": target}), target
A1788	assert (waiters, refused) == (10, [None] * 10)
A1788	assert await attempts(committed, number) == dict.fromkeys(flying, "done")
```

Примеры спеки (`delivery/active/spec.md`): A1751 A1752 A1753 A1754 A1755 A1756 A1757 A1758 A1759 A1760 A1761 A1762 A1763 A1764 A1765 A1766 A1767 A1768 A1769 A1770 A1771 A1772 A1773 A1774 A1775 A1776 A1777 A1778 A1779 A1780 A1781 A1782 A1783 A1784 A1785 A1786 A1787 A1788 A1789 A1790.

Привязаны к примерам: **A1751 A1752 A1753 A1754 A1755 A1756 A1757 A1758 A1759 A1760 A1761 A1762 A1763 A1764 A1765 A1766 A1767 A1768 A1769 A1770 A1771 A1772 A1773 A1774 A1775 A1776 A1777 A1778 A1779 A1780 A1781 A1782 A1783 A1784 A1785 A1786 A1787 A1788 A1789 A1790**. Остальные 28 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 28

Без примера — 28. Проверки сверх спеки названы в `tasks.md`, «Тесты сверх спеки»; остальные —
условия соседней проверки:
- отказы и права (8): отключённый Руководитель и пауза без причины (2), занятый `AUDIT_START`,
  аудита нет, негодный выключатель в базе (2), предел 5 с только в транзакции действия, чужая ошибка
  базы не зовётся `busy`. Ожидание — таблица прав спеки, договор Ч3.9, слова A1776 и решение 15;
- автор смены статуса (3): номер учётки в журнале смен. Ожидание — Ч3.9б и решение 16;
- замки и перечитывание (8): вставка попытки мимо незафиксированного действия, перечитанная строка
  у действия (2) и у отмены очереди (3), выключатель меняют разом, пустая очередь. Ожидание —
  правила L255 и L386, решения 4 и 5;
- попытка шага (5): следующая после «не удался» до предела (4), негодные пределы до базы. Ожидание —
  правила шагов Ч3.1в, решение 8 и L353;
- условия (4): платформа-подделка пропускает только сделанный шаг, захват и попытка взяты (3).

## Ревью рисковых мест

Классы — гейт на диффе от `1651dc3` (Ч3.7): безопасность (права ролей, слова отказов), транзакция БД
(`commit`, `rollback`, `begin_nested`), производительность (`json.loads`) и новые модули
(`actions.py`, ревизия паузы, семь файлов тестов). Строки — по коду `626bc5d`.
«Остаётся» — вывод по коду, пробой не проверено.

**Безопасность: кто что может.**
- Судья один — `allowed` (`audits/actions.py:142`): таблица по статусу, роли, выключателю и тому,
  кто поставил паузу; тест держит свою копию таблицы (A1751). Отмена и выключатель — проверка роли
  `can_cancel` (`:153`), личные права её не меняют (A1752).
- Роль берётся из `Actor` запроса, а выключатель — из базы в самой транзакции и только для Юзера:
  негодное значение в базе Руководителя не задевает (`_act`, `:232`; A1789, решение 15).
  Вчерашний «да» из кэша паузу Юзеру не даст.
- Отключённой учётке отказ до базы на всех трёх входах (`_signed_in`, `:208`; A1786). Учётку
  отключают в другой транзакции: отключение в миг действия его не отменяет. Остаётся: свежесть
  `Actor` держит сеанс Ч1.7, здесь он не перечитывается.
- Порядок отказа не выдаёт лишнего: Юзеру у отмены — «нет права», и при негодных числах тоже
  (`cancel_queue`, `:171`; A1769).
- Остаётся: `put_setting` роль не проверяет и журнал не пишет. Страница настроек не должна писать
  `user_pause` мимо `set_user_pause` (`:184`) — её поставке.
- Журнал смен статуса (Ч3.9б) знает, кто сменил: `_saved_change` и `_cancel_queue` передают номер
  учётки (`by`, решение 16; тест на пять случаев). Других смен от человека в коде нет, прочие вызовы
  `change_status` — воркер и захват, автор у них — сервис. Автор живёт до конца транзакции, но
  каждая смена ставит его заново.
- Запись колонок паузы — второй UPDATE — лишней строки в журнал смен не даёт: триггер пишет только
  при другом статусе.

**Транзакция БД: гонки и замки.**
- Строка аудита — `FOR NO KEY UPDATE` и перечитана под замком (`:239`, `:240`, у отмены очереди
  `:324`, `:325`): проигравший судит свежий статус (A1774, A1775), вставка попытки не ждёт.
- Граница после паузы — фиксация строки попытки: `take_in` (`worker/stages.py:134`) держит аудит и
  берёт шаг одной транзакцией до запроса. Попытка зафиксирована раньше паузы — запрос уходит и
  ответ пишется; позже — нет ни строки, ни запроса (A1777, A1787, A1788).
- Порядок замков везде один: сначала строка аудита, потом шаг. Остаётся: держит его чтение и
  предупреждение в docstring `take_in` и `answer_in`, а не тест; нарушить может этап Частей 4–7,
  который зовёт обе функции в одной своей транзакции.
- `begin_nested` в `_saved_change` (`:299`): нарушение индекса «такого же» откатывает только точку
  сохранения, слова берутся следующим запросом (A1790). Прочие ошибки базы уходят как есть:
  `busy` — только код 55P03 (`:227`).
- `commit` и `rollback` в `actions.py` нет: их делает вызывающий, он же зовёт `after_commit`
  после фиксации. Остаётся: вызывающий, что позвонит до фиксации, разбудит воркер рано — маршрутам
  Ч3.5б.
- Предел ожидания 5 с живёт только в транзакции (`_bounded`, `:221`); после неё у соединения его
  нет (A1776).

**Деньги: повтор платного запроса.**
- Открытую попытку новая задача не повторяет, пока не прошли срок запроса и 10 с запаса
  (`ANSWER_MARGIN_SECONDS`, `:51`, по часам базы; A1780). Ответ, пришедший позже, не пишется, а
  запрос уходит второй раз: за него платят дважды. Предел держит то, что этап обрывает запрос сам
  в названный срок, — это условие к поставкам Частей 4–7.

**Производительность.** Риска нет: `json.loads` — только в тестах, разбор записи журнала. Отмена
очереди меняет аудиты по одному под замком строк; число ограничено подтверждением `expected`.

**Новый модуль: ревизия паузы (`*_audit_pause.py`).**
- Вверх — три колонки с NULL, внешний ключ, две проверки `audits` и проверка действий `audit_log`
  шире; строки не трогает (A1785). На время правки таблицы заперты.
- Вниз — счёт записей новых действий до первой правки схемы; есть — отказ словами, ничего не
  снято.
- Прежние действия журнала берутся из main на день слияния и при откате остаются все: тест сверяет
  проверку до ревизии, после неё и после отката по каталогу Postgres (A1785).
- Номер — следующий за головой main в день слияния; придёт раньше чужая ревизия — сдвигаем свою.

**Соседка по запросу.**
- **интеграция** — риска нет, потому что сети эта поставка не зовёт: класс поднимает запрос страниц
  Ч4.4 из того же запроса на слияние; разобран в отчёте `2026-12-14-ch4-04-pages`.

## Исполнение рисковых путей

- `backend/migrations/versions/`: прогнал `pytest tests/test_migrations_audit_pause.py` подпроцессом
  `alembic` на своей базе Postgres 16 (в наборе 47 файлов из 222 на `626bc5d`, ревизия 0018), увидел 3 из 3:
  вверх — три колонки и шесть действий журнала; вниз на пустом журнале — сняты; вниз с записями —
  отказ словами, ничего не снято at=2026-12-15T14:55:22Z
- `backend/migrations/versions/` на стеке (ролью миграций) — джоба `stack` CI, после выкладки.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 4875ddd; MANUAL — исполнитель на сдаче -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 32 code (+10 outside breakers §3.4) / +2974/-34 (net +2940) |
| commits | 27 — 26 до сдачи и коммит сдачи; основа — вершина сдачи Ч3.7 `4875ddd`, слияния и коммиты под TZ=UTC |
| time_to_accepted_spec | 0.0h по скрипту — спека v0.2 подписана до открытия поставки, v0.3.3 — 2026-12-15T11:39:23Z |
| rework_after_done | 0 |
| harness_hardened | yes — таблица прав своей копией (`test_audits_actions.py`), гонки двумя соединениями (`test_audits_actions_races.py`), автор смены статуса (`test_audits_actions_author.py`) |
| implement_retries | 2 — тесты перечитывания под замком не ловили две порчи (`c4fcbea`); тест чужой ошибки базы ждал прежнее имя внешнего ключа после переноса (`7ff4800`). Задуманные красные не в счёте |
| verify_fails_before_green | 2 — порчи на `16fdf0a` (живы 2 из 31) и набор после переноса на `363cce9` (красных 2 из 880). Прогонов CI запроса ещё не было |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Убрано исполнителем: контейнеры прогонов — `docker rm -f -v` после каждого слота. Архивы прогонов,
одноразовый клон репетиции, ветки проб и бандлы — вне git, снимаются после слияния.
