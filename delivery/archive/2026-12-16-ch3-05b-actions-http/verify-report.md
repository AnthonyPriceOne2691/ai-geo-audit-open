# Verify report — Ч3.5б «Пауза, снятие, отмена и повтор по HTTP»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**Чтец:** третья проверяющая — права, ключи, гонки и ревизия: «да» на `a374415c` (2026-12-16), блокирующих
находок нет. Затем поставка переложена на основу с Ч3.4, вершина — `9b163a4d`. Новый стык —
`api/audits.py`: `actions` этой поставки и `queue.limit` из Ч3.4. Стык прочитан
той же проверяющей на `9b163a4d`: «да», находок нет. Код с тех пор не менялся: вершина `329507a9`
отличается от неё только тестами и документами.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-16T13:02:07Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T13:02:20Z на `67bc3ce`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: третья, 2026-12-16.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

## Прогоны на машине

Свои контейнеры Postgres 16 и Redis 7.4, один процесс pytest. Это не весь набор: он — в CI.

| Что | На чём | Итог |
|---|---|---|
| красный набор, 5 файлов | `1b13d525` | код 2: сбор оборван — у `test_request_keys.py` и `test_api_action_keys.py` нет имени `Done`; остальные три файла на нём не исполнялись |
| пять файлов поставки | `329507a9` | 108 из 108, пропусков 0 |
| соседние: список, карточка, создание, живой сервер, маршруты, виды отказов, жизнь аудита (Ч3.4), срок, пределы — 14 файлов | `329507a9` | 236 из 236, пропусков 0 |
| ядро: действия, статус, запуск, гонки, цена ввода — 8 файлов | `329507a9` | 191 из 191, пропусков 0 |
| ревизии, модели и файлы отчётов — 8 файлов | `329507a9` | 388 из 388, пропусков 0 |
| хуки обеих стадий на диапазоне | `329507a9`, 2026-12-16T12:49Z | код 0 |

Тесты шли 2026-12-16 11:42–11:46Z на том же дереве до перекладки на сдачу Ч3.9в1: вне `delivery/`
разницы нет. Красный набор — тем же днём, с тем же деревом вне `delivery/`.

Первая проба CI на всей стопке нашла красное в четырёх местах, все — в тестах: звонок сторожа Ч3.4
в счёте звонков, засев не по образцу договора, примеры срока без учётки, прежнее ожидание негодного
выключателя. Исправлено до сдачи.

## Исполнение рисковых путей

- `backend/migrations/versions/`: прогнал `python -m pytest tests/test_request_keys.py
  tests/test_migrations.py` на настоящем Postgres 16; увидел: оба файла зелёные, в группах «пять
  файлов» и «ревизии» at=2026-12-16T11:46:31Z:
  - вниз с 0028: строка ключа без аудита снята, строка с аудитом цела, номер снова обязателен;
  - вверх снова: номер необязателен, есть число отменённых; модель и база не расходятся.

## Assertion digest (ревью ожиданий, не кода)

База: `c37004abccdb3b49832472e7c2d61a2912342574` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **158**, из них без ссылки на пример спеки:
**29**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert found.status_code == 200, found.text
-	assert found.status_code == 200, found.text
-	assert (response.status_code, response.json()["kind"]) == (422, "invalid"), response.text
-	assert all(set(error) == {"loc", "type"} for error in errors)
A988	assert [found.status_code for found in (first, again)] == [200, 200]
A988	assert first.json() == again.json()
A988	assert (len(await fetch(TRANSITIONS)), len(await entries()), rings() - before) == (1, 1, 1)
A988	assert [found.status_code for found in both] == [200, 200]
A988	assert (len(await fetch(TRANSITIONS)), len(await entries())) == (1, 1)
A988	assert told(found) == IN_PROGRESS
A988	assert authtools.refused(found, "in-progress") == []
A988	assert (await statuses(), await entries()) == ({1: "queued"}, [])
A988	assert (await site.act("u", 1, "pause", K)).status_code == 200
A2031	assert wrong(found) == [{"loc": ["header", HEADER], "type": kind}]
A2031	assert await statuses() == {1: "queued"}
A2031	assert (await site.act("m", 1, "pause", K)).status_code == 200
A2031	assert await statuses() == before
A2031	assert (await site.cancel_queue("m", {"expected": 2, "max_id": 2}, other)).status_code == 200
A2031	assert wrong(found) == [{"loc": ["header", HEADER], "type": "key_reused"}]
A2031	assert (await statuses())[3] == "queued"
A2032	assert told(await site.act("m", 1, "resume", K)) == CONFLICT
A2032	assert authtools.refused(missing, "not-found") == []
A2032	assert await fetch(KEYS) == []
A2032	assert (await site.act("m", 1, "pause")).status_code == 200
A2032	assert (await site.act("m", 1, "resume", K)).status_code == 200
A2032	assert await statuses() == {1: "queued"}
A2032	assert (await site.act("u", 1, "pause", K)).status_code == 200
A2032	assert (await site.act("m", 2, "pause", K)).status_code == 200
A2032	assert (await site.act("m", 1, "resume")).status_code == 200
A2032	assert (await site.act("u", 1, "pause", K)).status_code == 200
A2032	assert await statuses() == {1: "paused", 2: "paused"}
A2032	assert [found for found in await fetch(KEYS) if found[0] == user] == [(user, K, 1)]
A2035	assert (found.status_code, found.json()["status"]) == (200, "paused")
A2035	assert "звонок не ушёл: аудит № 1 ждёт следующего события" in said
A2035	assert MARK not in caplog.text
A2035	assert "127.0.0.1" not in caplog.text
A2035	assert told(failed)[:2] == (500, "internal")
A2035	assert "база недоступна" not in failed.text
A2035	assert (again.status_code, again.json()["status"]) == (200, "paused")
A2035	assert (len(await fetch(TRANSITIONS)), len(await entries()), rings() - before) == (1, 1, 1)
A2033	assert shown == TABLE[who, switch]
A2033	assert {number: card["actions"] for number, card in cards.items()} == shown
A2033	assert (queue["user_pause"], queue["actions"]) == (switch, QUEUE_ACTIONS[who])
A2033	assert {n for n, reason in reasons.items() if reason == "person"} == {
A2033	assert {reasons[n] for n in (QUEUED, WORKING, REVIEW, BROKEN, DONE, CANCELLED)} == {None}
A2033	assert found.status_code in {403, 409}, (number, action, found.text)
A2033	assert await statuses() == before
A2033	assert found.status_code == 200, (number, action, found.text)
A2033	assert found["queue"]["user_pause"] is False
A2033	assert shown == {number: _USER_OFF[number] for number in CURRENT}
A2033	assert [r.event for r in caplog.records if getattr(r, "setting", "") == "user_pause"] == [
A2033	assert await fetch("SELECT count(*) FROM setting_versions WHERE name = 'user_pause'") == [(1,)]
A983	assert told(await site.act("m", 1, action)) == CONFLICT
A983	assert await statuses() == {1: status}
A983	assert (await fetch(TRANSITIONS), await entries(), await fetch(KEYS)) == ([], [], [])
A983	assert rings() == before
A984	assert rings() == before
A984	assert rings() == before + 1
A984	assert (found.status_code, found.headers["cache-control"]) == (200, "no-store")
A984	assert found.json() == await site.card(who, number)
A984	assert (found.json()["status"], found.json()["pause_reason"]) == ("paused", "person")
A984	assert (resumed.status_code, resumed.json()["status"]) == (200, "queued")
A984	assert resumed.json()["pause_reason"] is None
A984	assert rings() == before + 2
A984	assert await fetch(TRANSITIONS) == [
A984	assert await entries() == [
A984	assert (await site.switch("m", {"user_pause": False})).status_code == 200
A984	assert (told(refused), authtools.refused(refused, "pause-off")) == (PAUSE_OFF, [])
A984	assert told(await site.act("u", 2, "resume")) == PAUSE_OFF
A984	assert await statuses() == {1: "queued", 2: "paused"}
A984	assert (await site.act("m", 1, "pause")).status_code == 200
A985	assert (found.status_code, card["status"]) == (200, "queued")
A985	assert (card["started_at"], card["reason"], card["stage"]["name"]) == (None, None, "b")
A985	assert await fetch(TRANSITIONS) == [(1, "failed", "queued", user)]
A985	assert await entries() == [(f"user:{user}", "audit_retried", "audit:1", details)]
A985	assert rings() == before + 1
A985	assert told(found) == (409, "same-audit", words)
A985	assert found.json()["audit"] == {"id": 1, "status": "queued", "domain": "example.org"}
A985	assert authtools.refused(found, "same-audit") == []
A985	assert await statuses() == {1: "queued", 2: "failed"}
A985	assert (await fetch(TRANSITIONS), await entries()) == ([], [])
A985	assert authtools.refused(found, "busy") == []
A985	assert (await statuses(), await fetch(TRANSITIONS), await entries()) == ({1: "failed"}, [], [])
A985	assert (await site.act("u", 1, "retry", key)).status_code == 200
A986	assert told(refused) == CANCEL_ROLE
A986	assert refused.headers["x-access-refusal"] == "permission"
A986	assert (found.status_code, card["status"]) == (200, "cancelled")
A986	assert card["finished_at"] is not None
A986	assert card["pause_reason"] is None
A986	assert rings() == before + 1
A986	assert await statuses() == {1: "cancelled", 2: "cancelled", 3: "cancelled", 4: "queued"}
A986	assert [found[1:3] for found in await entries()] == [
A2030	assert authtools.refused(out, "signed-out") == []
A2030	assert authtools.refused(flagged, "change-password") == []
A2030	assert (await statuses(), await entries()) == ({1: "queued"}, [])
A2030	assert wrong(await site.act("m", number, action)) == [{"loc": ["path", "id"], "type": kind}]
A2036	assert (await site.act("m", 1, "cancel", key)).status_code == 200
A2036	assert told(await site.act("m", 2, "cancel")) == CANCEL_ROLE
A2036	assert (again.status_code, again.json()["status"]) == (200, "cancelled")
A2036	assert again.json()["actions"] == ["repeat"]
A2036	assert len(await entries()) == 1
A2036	assert (await site.card("m", 2))["actions"] == ["pause"]
A2033	assert may == [["pause"], ["pause", "cancel"], ["pause", "cancel"]]
A2033	assert bodies[0] == bodies[1] == bodies[2]
A2034	assert paused["detail"] == said + " или отмените его"
A2034	assert (await site.post("u", K2)).json()["detail"] == said
-	assert may == [[["pause"]] * 2, [["pause", "cancel"]] * 2, [["pause", "cancel"]] * 2]
-	assert queue == [[], ["cancel-queue", "user-pause"], ["cancel-queue", "user-pause"]]
-	assert bodies[0] == bodies[1] == bodies[2]
-	assert [answer.status_code for answer in found] == [200, 200], [a.text for a in found]
-	assert [answer.json()["status"] for answer in found] == ["paused", "queued"]
-	assert [headers_wrong(headers_of(answer)) for answer in found] == [[], []]
-	assert (len(contract.KINDS), set(contract.KINDS)) == (20, ids)
A987	assert (found.status_code, found.json()) == (200, {"cancelled": 5})
A987	assert found.headers["cache-control"] == "no-store"
A987	assert {number for number, status in now.items() if status == "cancelled"} == {
A987	assert (now[399], now[401]) == ("running", "queued")
A987	assert await entries() == [(author, "queue_cancelled", None, details)]
A987	assert rings() == before
A987	assert (await site.act("m", 399, "pause")).status_code == 200
A987	assert told(await site.cancel_queue("m", SEEN)) == CONFLICT
A987	assert (await statuses(), await fetch(KEYS)) == (before, kept)
-	assert told(await site.cancel_queue("u", SEEN)) == QUEUE_ROLE
-	assert (await statuses(), await fetch(KEYS)) == (before, [])
A987	assert wrong(found) == [{"loc": ["body", field], "type": kind}]
A987	assert await statuses() == {1: "queued"}
A2037	assert (await site.cancel_queue("m", SEEN, key)).json() == {"cancelled": 5}
A2037	assert (again.status_code, again.json()) == (200, {"cancelled": 5})
A2037	assert (await statuses())[50] == "queued"
A2037	assert len(await entries()) == 1
A989	assert (off.status_code, off.json()) == (200, {"user_pause": False})
A989	assert off.headers["cache-control"] == "no-store"
A989	assert told(await site.switch("u", {"user_pause": True})) == SWITCH_ROLE
A989	assert (await site.listing("u"))["queue"]["user_pause"] is False
A989	assert (await site.switch("m", {"user_pause": False})).json() == {"user_pause": False}
A989	assert [found[1:] for found in await entries()] == [
A989	assert (await site.switch("a", {"user_pause": True})).json() == {"user_pause": True}
A989	assert (await site.listing("u"))["queue"]["user_pause"] is True
A2030	assert wrong(await site.switch("m", body)) == [{"loc": ["body", field], "type": kind}]
A2030	assert await entries() == []
-	assert (dev.findings, dev.routes, dev.requests) == ([], 41, 88)
-	assert (prod.findings, prod.routes, prod.requests) == ([], 38, 76)
-	assert no == (Refused.PAUSE_OFF, PAUSE_OFF)
-	assert (counts, set(seen), still) == ([3, 6, 1], {("REPEATABLE READ", True)}, False)
-	assert await refused_by(("request_keys", fresh | {"audit_id": None, "cancelled": 0})) is None
-	assert seen == [Done(2, None), None, None]
-	assert await within(committed, lambda s: request_keys.seen(s, mine)) == known
-	assert await request_keys.claim(session, mine, audit_id=2) is None
-	assert await fetch(ROWS) == []
-	assert claims == [None, Done(2, None)]
-	assert await within(committed, lambda s, g=given: request_keys.claim(s, g)) is None
-	assert again == [Done(None, 5), Done(None, 0), Done(None, 0)]
-	assert await fetch(ROWS) == []
A988	assert await within(committed, lambda s: request_keys.claim(s, mine, audit_id=1)) is None
A988	assert len(await fetch(ROWS)) == 1
-	assert (down.returncode, again.returncode, check.returncode) == (0, 0, 0)
-	assert left == [(mine.user_id, KEY, ROUTE, F1, 1)]
-	assert (nullable, back) == ([("audit_id", "NO")], [("audit_id", "YES"), ("cancelled", "YES")])
```

Примеры спеки (`delivery/active/spec.md`): A2030 A2031 A2032 A2033 A2034 A2035 A2036 A2037 A2038 A983 A984 A985 A986 A987 A988 A989.

Привязаны к примерам: **A2030 A2031 A2032 A2033 A2034 A2035 A2036 A2037 A983 A984 A985 A986 A987 A988 A989**. Остальные 29 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 29

## Без примера — откуда ожидание

Всего 158 утверждений, 29 без номера. Основа c37004ab (сдача Ч3.9в1), вершина 329507a9.

| Утверждения | Откуда ожидаемое |
|---|---|
| помощники тестов: чтение списка и карточки отвечает 200 — 2 строки | «Договор»: сами ожидания — в тестах, что помощников зовут |
| список трёх ролей — 3 строки (`test_api_audits_list.py`) | «Отличия от подписанного», п. 1: тело у ролей одно, кроме `actions` и `queue.actions`; значения — таблица «Кто что может» Ч3.5а |
| 422 без введённого — 2 строки (`actiontools.py`, общая сверка) | «Договор»: в ответе 422 — только `loc` и `type` |
| пауза и снятие на живом сервере — 3 строки | «Тесты — файлы»: живой сервер, одни ключи настроек api |
| право на отмену очереди раньше ключа — 2 строки | «Договор»: у отмены очереди `permission` — сразу после формы |
| обход маршрутов — 2 строки: 41 и 88, 38 и 76 | было 35 и 76, 32 и 64; шесть маршрутов, у каждого — свои запросы обхода |
| видов отказа в договоре — 1 строка: 20 | «Договор»: свои `pause-off` и `in-progress`; у Ч3.9в1 под поставкой — 18 |
| число запросов карточки — 1 строка | карточка читает ещё и выключатель паузы: на один запрос больше в том же снимке |
| ключ запроса — 9 строк (`test_request_keys.py`) | К6 и «Ревизия базы»: ключ занимает первая работа, исход — аудит или число, строка старше суток не действует, чужая учётка не мешает |
| негодный выключатель в базе — 1 строка (`test_audits_actions.py`) | `decisions.md`: читается как «выключено» и в действиях; слова — образец `pause-off` |
| ревизия вниз и вверх — 3 строки | «Ревизия базы и откат»: строки без аудита сняты, номер снова обязателен |

## Ревью рисковых мест

Классы по диффу — безопасность (права и ключ запроса), общие данные под гонкой, транзакция,
производительность, интеграция, ревизия базы.
Строки — по коду на `329507a9`.

**Права.**
- Действие судит ядро, роль — из базы на каждый запрос: у маршрута своей таблицы нет
  (`audit_actions.py:116`). Экрану в `actions` уходит ответ той же функции `allowed`; сверка «что
  предложено, то и принято» — по семи статусам, трём ролям, выключателю и автору паузы (A2033).
- Отмена очереди: право — раньше ключа, судом и словами ядра (`audit_actions.py:127`):
  разжалованный не получит и прежнего числа.
- Автор — из пропуска; тело и адрес учётку не называют. Чужой ключ не виден: поиск — по учётке и
  ключу вместе (`request_keys.py:107`).

**Ключ запроса.**
- Занимается первым запросом транзакции; отказ и сбой её откатывают, и ключ свободен (A2032).
- Повтор работы не делает и звонка не даёт; карточка собирается заново по нынешней роли (A2036).
- Отпечаток — маршрут с номером аудита и тело; у действий тело не читается, отпечаток один.
- В таблице — sha256 тела, самого тела нет; число отменённых — не тайна.

**Гонки.**
- Два запроса с одним ключом: второй ждёт вставку первого до 5 с; первый зафиксирован — прежний
  исход, откатился — работа его (`request_keys.py:135`, A988).
- Старая строка под замком другого запроса: уборка её обходит, вставка упирается в неё, ответ —
  `in-progress`, а не двойная работа (`request_keys.py:153`).
- Два разных ключа к одному аудиту: порядок держит замок строки аудита в ядре; второй судится по
  новому статусу — `conflict`.
- Отмена очереди: не больше `expected` и не выше `max_id`; ждущих стало больше — `conflict`, ничего
  не отменено (A987).
- Звонок — после фиксации, вне транзакции; Redis недоступен — ответ прежний (A2035).

**Транзакция БД.** Ключ, действие, журнал смен и журнал действий — в одной транзакции, фиксирует её
маршрут (`acted`, `cancelled`, `switched` в `audit_actions.py`). Отказ и сбой до `commit()` откатывают
всё вместе с ключом; повтор отмены очереди отдаёт прежнее число без записи. Замки ждут не дольше
своего срока: `lock_timeout` ставится на транзакцию, в пул он не утекает.

**Производительность.** Список читает выключатель одним запросом на ответ, а не на строку; `actions`
считает функция без базы. Опасное место — ожидание: запрос, который ждёт чужой ключ или замок,
держит соединение до 10 с, и десяток таких разом заняли бы пул процесса (5 и ещё 5). Экран второго
запроса до ответа первого не шлёт, срок ожидания конечен; своего предела на учётку здесь нет.

**Интеграция.** Наружу поставка не ходит; сосед один — Redis очереди. Звонок — в потоке, срок ответа
2 с, без повторов; сбой — строка журнала, действие уже записано, ждущего возьмёт сторож (A2035).

**Ревизия.** Добавляет колонку и проверку, номер аудита — необязательный. Вниз снимает только ключи
отмены очереди: повтор старой отмены после отката сделал бы работу заново, но не больше
подтверждённого.

**Остаётся.**
- Негодное значение выключателя в базе: список и действия читают его как «выключено» и пишут строку
  журнала, переключение отвечает 500 `internal`.
- Фиксация прошла, а чтение карточки упало — ответ 500; повтор тем же ключом отдаёт карточку (A2035).
- Числа действий одной учётки ничто, кроме общего предела прокси, не держит.
- Один ключ разом у создания и у действия: вставка ключа у создания упрётся в единственность и, по
  чтению, ответит 500 вместо 422. Нужна ошибка клиента — один ключ на два разных запроса; повтор
  отвечает 422. Наш экран ключ на каждый запрос берёт новый.
- Роль читается в начале запроса, а ждать замков он может до 10 с: действие человека, которого за эти
  секунды разжаловали, пройдёт.
- Аудит «в очереди», который ждёт срока после сбоя этапа, держит свой сайт (Ч3.4). Пауза и отмена сайт
  освобождают, но звонка не дают — он только у «в работе»: следующего на этом сайте возьмёт сторож,
  до минуты.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base c37004abccdb3b49832472e7c2d61a2912342574 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 42 code (+6 outside breakers §3.4) / +1703/-169 (net +1534) |
| commits | 6 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 |
| harness_hardened | yes — backend/tests/actiontools.py (новый оракул), backend/tests/test_api_action_keys.py (новый оракул), backend/tests/test_api_action_table.py (новый оракул), backend/tests/test_api_audit_actions.py (новый оракул) |
| implement_retries | 2 — примеры и число видов после перекладки на Ч3.4 и Ч3.9в1; красное пробы CI |
| verify_fails_before_green | 1 — проба CI на стопке поставок: красное в четырёх местах, все — в тестах |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Сдача

Сдача 2026-12-16 — исполнитель; READY, вердикт и файлы подписи необратимого кладёт ведущая.

- Перенос `delivery/active/` → `delivery/archive/2026-12-16-ch3-05b-actions-http/` одним коммитом,
  `.gitkeep` остался; урок — L551 в `archive/INDEX.md`.
- Чтение риска — третья проверяющая: права, ключи, гонки и ревизия, «да»; две
  границы — в «Остаётся».
- Ревизия — 0028, сразу за ревизией Ч3.9в1. Чужая ревизия сольётся раньше — сдвигается эта вместе с
  пробами цепочки, `dbtools.HEAD` и литералами откатов `test_request_keys.py`.
- Дальше: предел запусков у «Продолжить» и второй аргумент карточки — Ч3.9в2; кнопки на экране —
  Ч3.12в, выключатель на экране — Ч3.12д.
- Наблюдение §13.1 — до 2026-12-23, сигнал — `observe_signal` в STATUS.
- Судья — CI запроса, номер прогона — в его описании.

## Убрано

Свои контейнеры Postgres и Redis сняты после прогона; журналы, красный снимок и черновики — вне git
этой поставки. Ветки, копии и бандлы снимаю после слияния.
