# Verify report — ch2-03-reference-sets-http

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части (четвёртая проверяющая); числа прогонов, итог чтения и решения —
строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T13:49:41Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T13:50:21Z на `ba3fbf3`: меньше спеки нет — примеры поставки с тестами; чтение
риска — «да» четвёртой; дайджест 214/8 — подпись ведущей. Судья — CI запроса №25, номер прогона — в
описании запроса.

Вершина кода — `94870e8` на main `f87a5cb` (Ч1.9а слита, №18): тесты `6b40f49`, код `59f20b8`; по
чтению четвёртой — тесты `8297fde` и правка [М]1 `1637075`; срок повтора — тесты `39603b8`, код
`94870e8`. Перенос со сдачи Ч1.9а — под TZ=UTC; конфликт один, `frontend/src/api/client.ts` с
Ч1.10а: её чтение `Retry-After` (1…3600 с) осталось, `reasons` добавлены. Два теста фронта под слитый
договор правлены в коммите тестов, остальные пять коммитов переноса — прежние (`git range-diff`).
Прогоны до переноса названы прежними хешами: `5d9818f` — тесты, `74fac2e` — код, `3f33c61` —
тесты чтения, `bdc65b0` — правка [М]1. Дерево `backend/` `bdc65b0` отличается от вершины только
файлом main `tests/test_tests_job.py`.

Вечернее слияние — `1d67473`, вершина Ч1.9б `e7e8609`: №17, №23, №24, №19 и Ч1.9б. Конфликтов
восемь, все — перечни: маршруты (`api/app.py`, `test_api_app.py`, `test_api_routes.py`) и виды
отказов (`api/contract.py`, `contracts/api-refusals.json`, `test_api_health.py`,
`test_api_limits.py`, `contract.test.ts`); сведены объединением. `999f202` — своя ревизия
сдвинута на 0015 (урок L480). Счёт обхода A52 — по его правилу и прогоном: в `dev` маршрутов
24, запросов 54, в `prod` — 21 и 42. В дайджесте от этого изменились три
строки — число видов A58 и две строки A1219 — и прибавилась одна, без примера: A672 Ч1.9б требовал
у 429 единственный вид, git этого конфликта не видел; тест поправлен в `8a67eda`.

## Assertion digest (ревью ожиданий, не кода)

База: `e7e8609df1693c8c6571ddab9555f43a3c96a0ec` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **214**, из них без ссылки на пример спеки:
**8**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert all(set(item) == {"field", "text"} and item["field"] is None for item in found)
A1212	assert statuses == [200, 200, 409, 400, 422]
A1212	assert await journal(*ACTIONS) == [
A1212	assert "13.5" not in str(await journal())
A1213	assert authtools.refused(response, "internal") == []
A1213	assert (await revisions(), await journal(*ACTIONS)) == ([(1, "active", "file")], [])
A1213	assert authtools.refused(response, "internal") == []
A1213	assert (await snapshot(), await journal(*ACTIONS)) == (before, [])
A1214	assert written == [True, False, True, False, True, False, True, True, False]
A1214	assert gone.json()["written"] is True
A1214	assert await journal(*ACTIONS) == [
A1216	assert [shaped(answer, "too-many-changes") for answer in (edited, stepped)] == [[], []]
A1216	assert all(595 <= wait <= 600 for wait in waits), waits
A1216	assert (await revisions(), await snapshot(), len(await journal())) == before
A1216	assert other.status_code == 200, other.text
A1216	assert first.status_code == 200, first.text
A1216	assert shaped(second, "too-many-changes") == []
A1216	assert sorted(answer.status_code for answer in both) == [200, 429]
A1216	assert len(await journal(*ACTIONS)) == LIMIT
A1216	assert waiting == 2
A1216	assert sorted(answer.status_code for answer in answers) == [200, 429]
A1216	assert len(await journal(*ACTIONS)) == LIMIT
A1217	assert (preview.status_code, same.status_code, same.json()["written"]) == (200, 200, False)
A1217	assert len(await journal(*ACTIONS)) == LIMIT
A1217	assert after.status_code == 200, after.text
-	assert [shaped(answer, "busy") for answer in (edited, stepped)] == [[], []]
-	assert (await revisions(), await snapshot(), len(await journal())) == before
-	assert (len(contract.KINDS), set(contract.KINDS)) == (15, ids)
-	assert kinds == ["too-many-attempts", "too-many-changes"]
A1190	assert (response.status_code, response.headers["cache-control"]) == (200, "no-store")
A1190	assert set(body) == {"revision", "checks", "words"}
A1190	assert set(revision) == {"number", "source", "created_at", "source_date"}
A1190	assert (revision["number"], revision["source"], revision["source_date"]) == (
A1190	assert MOMENT.fullmatch(revision["created_at"]), revision["created_at"]
A1190	assert [c["code"] for c in checks] == ["91", "92", "93", "94"]
A1190	assert [c["position"] for c in checks] == [1, 2, 3, 4]
A1190	assert all(set(c) == CHECK_KEYS for c in checks)
A1190	assert (by_code["92"]["share_percent"], by_code["92"]["params"]) == ("37", PARAM_92)
A1190	assert (by_code["91"]["share_percent"], by_code["91"]["params"]) == (None, [])
A1190	assert [by_code[c]["importance"] for c in ("91", "92")] == ["critical", "important"]
A1190	assert [by_code[c]["scope"] for c in ("91", "92")] == ["site", "pages"]
A1190	assert (by_code["92"]["block"], by_code["92"]["name"]) == ("блок 92", "проверка 92")
A1190	assert (by_code["92"]["method"], by_code["92"]["coverage"]) == ("rules", "full")
A1190	assert body["words"] == WORDS
A1191	assert (read.status_code, read.json()["revision"], read.json()["checks"]) == (200, None, [])
A1191	assert shaped(answer, "rejected") == []
A1191	assert reasons(answer) == [NOT_LOADED]
A1191	assert "python" not in answer.text and "ai_geo_audit" not in answer.text
A1191	assert await revisions() == []
A1192	assert (card.status_code, set(found)) == (200, CARD_KEYS)
A1192	assert (found["code"], found["share_percent"], found["params"]) == ("92", "37", PARAM_92)
A1192	assert (found["norm"], found["error"], found["recommendation"]) == (
A1192	assert [shaped(answer, "not-found") for answer in missing] == [[], []]
A1199	assert authtools.refused(response, "signed-out") == []
A1199	assert authtools.refused(response, "change-password") == []
A1199	assert authtools.refused(response, "permission") == []
A1199	assert response.json()["detail"] == NO_SETTINGS
A1199	assert response.status_code == 200, response.text
A1199	assert await revisions() == [(1, "active", "file")]
A1193	assert (response.status_code, response.json()) == (200, {"lines": LINES, "number": 2})
A1193	assert response.headers["cache-control"] == "no-store"
A1193	assert await revisions() == ONE
A1194	assert (response.status_code, response.json()) == (200, {"lines": LINES, "number": 2})
A1194	assert await revisions() == [(1, "archived", "file"), (2, "active", "edit")]
A1194	assert await row_of(2, "92") == ("critical", Decimal("13.5"), [("max_seconds", Decimal("5"))])
A1195	assert (await post("changes", people["m"], body)).status_code == 200
A1195	assert [shaped(answer, "conflict") for answer in stale] == [[], []]
A1195	assert len(await revisions()) == 2
A1195	assert sorted(answer.status_code for answer in both) == [200, 409]
A1195	assert len(await revisions()) == 3
A1196	assert shaped(response, "rejected") == []
A1196	assert reasons(response) == [
A1196	assert await revisions() == ONE
A1197	assert response.status_code == 422
A1197	assert response.json()["errors"] == [
A1197	assert await revisions() == ONE
A1197	assert (response.status_code, found["kind"]) == (422, "invalid")
A1197	assert found["errors"] and all(set(item) == {"loc", "type"} for item in found["errors"])
A1197	assert await revisions() == ONE
A1198	assert shaped(response, "busy") == []
A1198	assert await revisions() == ONE
A1198	assert authtools.refused(response, "internal") == []
A1198	assert "подмена" not in response.text
A1198	assert await revisions() == ONE
A1198	assert shaped(response, "unavailable") == []
A1198	assert response.json()["retry"] is True
A1200	assert set(contract.KINDS) == ids
A1200	assert in_code == NEW
A1200	assert samples == NEW
A1200	assert [probes.sample(k)["body"]["kind"] for k in NEW] == list(NEW)
A1200	assert rejected["reasons_item_keys"] == ["field", "text"]
A1200	assert [sorted(item) for item in rejected["body"]["reasons"]] == [["field", "text"]]
A1200	assert conflict["headers"] == {"content-type": "application/json"}
A1200	assert set(conflict["body"]) == {"detail", "kind", "retry"}
A1218	assert "x-access-refusal" not in sample["headers"]
A1218	assert sample["headers"]["retry-after"] == "1800"
A1218	assert fits == [True, True, False, False, False, False]
A1200	assert (answer.status_code, json.loads(answer.body)) == (
A1200	assert json.loads(plain.body) == {"detail": CONFLICT, "kind": "conflict", "retry": False}
A1218	assert (limited.status_code, limited.headers["retry-after"]) == (429, "17")
A1218	assert limited.json() == {"detail": TOO_MANY, "kind": "too-many-changes", "retry": True}
A1218	assert (refused.status_code, refused.json()["reasons"]) == (
A1200	assert set(CH23_KINDS) == set(NEW)
A1219	assert (dev.findings, dev.routes, dev.requests) == ([], 24, 54)
A1219	assert (prod.findings, prod.routes, prod.requests) == ([], 21, 42)
A1219	assert set(found) == READS | WRITES
A1219	assert {key: found[key][0] for key in WRITES} == {key: {"settings"} for key in WRITES}
A1219	assert {key: found[key] for key in READS} == dict.fromkeys(READS, (set(), True))
A1201	assert [item["name"] for item in whole["items"]] == [ALL, "альфа", "Бета", "Гамма"]
A1201	assert {query: answer.json()["total"] for query, answer in found.items()} == dict.fromkeys(
A1201	assert pages == [ALL, "альфа", "Бета", "Гамма"]
A1201	assert found["?offset=8"].json()["items"] == []
A1201	assert all(set(item) == ITEM_KEYS for item in whole["items"])
A1201	assert by_name[ALL] == {
A1201	assert (by_name["Бета"]["status"], by_name["Бета"]["active"], by_name["Бета"]["draft"]) == (
A1201	assert (by_name["альфа"]["status"], by_name["альфа"]["active"], by_name["альфа"]["draft"]) == (
A1201	assert (by_name["Гамма"]["status"], by_name["Гамма"]["active"], by_name["Гамма"]["draft"]) == (
A1201	assert by_name["Гамма"]["kind"] == "custom"
A1201	assert found[""].headers["cache-control"] == "no-store"
A1201	assert (response.status_code, response.json()["kind"]) == (422, "invalid")
A1202	assert (response.status_code, response.json()) == (
A1202	assert (response.status_code, response.json()) == (
A1203	assert (response.status_code, set(body)) == (
A1203	assert (body["id"], body["name"], body["description"], body["kind"]) == (
A1203	assert all(set(v) == VERSION_KEYS for v in versions)
A1203	assert [
A1203	assert [v["platform_models"] for v in versions] == ["base", "base"]
A1203	assert MOMENT.fullmatch(versions[0]["published_at"]) and versions[0]["archived_at"] is None
A1203	assert (versions[1]["published_at"], versions[1]["archived_at"]) == (None, None)
A1203	assert (
A1203	assert [(v["version_id"], v["number"], v["status"], v["codes"]) for v in body["versions"]] == [
A1203	assert MOMENT.fullmatch(body["versions"][0]["archived_at"])
A1203	assert shaped(response, "not-found") == []
A1203	assert (response.status_code, response.json()["kind"]) == (422, "invalid")
A1211	assert authtools.refused(response, "signed-out") == []
A1211	assert authtools.refused(response, "change-password") == []
A1211	assert authtools.refused(response, "permission") == []
A1211	assert response.json()["detail"] == NO_SETTINGS
A1211	assert response.status_code == 200, response.text
A1211	assert await snapshot() == before
-	assert (response.status_code, set(body)) == (200, OUTCOME_KEYS), response.text
A1204	assert outcome(response) == (1, 0, "создан: черновик 1", True)
A1204	assert (body["set_id"], body["version_id"]) == (set_id, draft)
A1204	assert (await versions(set_id), await codes(draft)) == ([(1, "draft", 0)], ["91", "92"])
A1204	assert (shaped(response, "rejected"), reasons(response)) == ([], [reason])
A1204	assert await sets() == [ALL, "Альфа"]
A1204	assert (response.status_code, response.json()["kind"]) == (422, "invalid")
A1204	assert response.json()["errors"] == [error]
A1204	assert await sets() == [ALL]
A1204	assert (shaped(response, "rejected"), reasons(response)) == ([], [NOT_LOADED])
A1205	assert outcome(saved) == (1, 1, "сохранён: черновик 1, сохранений 1", True)
A1205	assert outcome(same) == (1, 1, "ничего не меняется", False)
A1205	assert conflict_of(stale) == []
A1205	assert (await versions(set_id), await codes(v)) == ([(1, "draft", 1)], ["91", "93"])
A1205	assert outcome(fresh) == (3, 0, "сохранён: черновик 3, сохранений 0", True)
A1205	assert conflict_of(other) == []
A1205	assert await versions(busy) == [(1, "active", 0), (2, "draft", 0)]
A1205	assert (response.status_code, response.json()["kind"]) == (422, "invalid")
A1205	assert response.json()["errors"][0]["loc"][: len(loc)] == loc
A1206	assert conflict_of(stale) == []
A1206	assert outcome(done) == (2, 1, "черновик 2 удалён", True)
A1206	assert (whole.status_code, whole.json()["set_id"], whole.json()["written"]) == (200, None, True)
A1206	assert shaped(gone, "not-found") == []
A1206	assert conflict_of(late) == []
A1207	assert outcome(done) == (2, 1, "опубликован: версия 2", True)
A1207	assert outcome(again) == (2, 1, "уже опубликован: версия 2", False)
A1207	assert await versions(first) == [(1, "archived", 0), (2, "active", 1)]
A1207	assert sorted(outcome(answer)[3] for answer in both) == [False, True]
A1207	assert await versions(second) == [(1, "active", 0)]
A1208	assert outcome(done) == (2, 0, "в архиве", True)
A1208	assert [outcome(answer)[2:] for answer in (again, seven)] == [("уже в архиве", False)] * 2
A1208	assert conflict_of(other) == []
A1208	assert (await versions(three))[-1] == (3, "active", 0)
A1208	assert [shaped(answer, "rejected") for answer in answers] == [[], [], []]
A1208	assert [reasons(answer) for answer in answers] == [
A1209	assert outcome(copy) == (1, 0, "скопирован: черновик 1", True)
A1209	assert copy.json()["set_id"] == new_id
A1209	assert await codes(c1) == ["91", "93"]
A1209	assert await fetch("SELECT description FROM check_sets WHERE id = $1", new_id) == [
A1209	assert [reasons(answer) for answer in refused] == [
A1209	assert [outcome(answer)[2:] for answer in (new, same)] == [
A1209	assert reasons(base) == ["встроенный набор не правится и не уходит в архив — сделайте копию"]
A1210	assert shaped(response, "busy") == []
A1210	assert await fetch("SELECT description FROM check_sets WHERE id = $1", set_id) == [("",)]
A1210	assert authtools.refused(response, "internal") == []
A1210	assert "подмена" not in response.text
A1210	assert await sets() == [ALL]
A1210	assert shaped(response, "unavailable") == []
A1210	assert shaped(response, "not-found") == []
A1219	assert "settings" in asked(create_app())
A1215	assert {what: run.stderr[-800:] for what, run in runs.items() if run.returncode} == {}
A1215	assert files.get(CHANGES_REVISION) == f"{CHANGES_REVISION}_change_actions.py"
A1215	assert (head, found, below, head_again) == (dbtools.HEAD, [], BEFORE, dbtools.HEAD)
A1215	assert entries == dict.fromkeys(NEW_ACTIONS, ("ok", "")) | {
A1215	assert before == {"reference_changed": ("23514", "ck_audit_log_action")}
A1215	assert down.returncode != 0
A1215	assert REFUSED in down.stderr, down.stderr[-1500:]
A1215	assert (head, kept) == (dbtools.HEAD, ["set_published"])
-	assert not session.in_transaction()
A1193	assert (preview.lines, preview.number, written.lines, written.number) == (REPORT, 2, REPORT, 2)
A1195	assert empty == [("NotLoadedRefusedError", [store.NOT_LOADED])] * 2
A1195	assert stale == [("StaleRevisionError", [STALE.format(1, 2)])] * 2
A1195	assert rule == ("FileRefusedError", ["кода 77 нет в редакции 2"])
A1198	assert found == ("ReferenceBusyError", [store.BUSY.format(1)])
A1205	assert found == (expected, said)
A1210	assert no_reference == ("SetsNotLoadedError", NOT_LOADED)
A1210	assert other == ("StaleSetError", "активна уже версия 1 — перечитайте набор")
A1210	assert missing == ("NoSetError", "набора с id 999 нет — перечитайте наборы")
A1210	assert busy == ("SetsBusyError", BUSY)
A1200	expect([error.kind, error.message, error.serverKind, error.reasons, error.retryAfter]).toEqual([
A1200	expect([error.message, error.reasons]).toEqual(['Не принято', []]);
A1218	expect([error.kind, error.status, error.retry, error.retryAfter, error.reasons]).toEqual([
A1218	expect(error.retryAfter).toBeNull();
-	expect((await failure(getHealth())).retryAfter).toBeNull();
```

Примеры спеки (`delivery/active/spec.md`): A1190 A1191 A1192 A1193 A1194 A1195 A1196 A1197 A1198 A1199 A1200 A1201 A1202 A1203 A1204 A1205 A1206 A1207 A1208 A1209 A1210 A1211 A1212 A1213 A1214 A1215 A1216 A1217 A1218 A1219.

Привязаны к примерам: **A1190 A1191 A1192 A1193 A1194 A1195 A1196 A1197 A1198 A1199 A1200 A1201 A1202 A1203 A1204 A1205 A1206 A1207 A1208 A1209 A1210 A1211 A1212 A1213 A1214 A1215 A1216 A1217 A1218 A1219**. Остальные 8 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 8

Без примера — 8, у каждого причина:

1. `reasons` в `reference_http_sample.py` — помощник всех примеров отказа `rejected`: форма
   причины `{"field", "text"}` и `field` — `null` взяты из строки `rejected` таблицы видов отказа
   спеки («`field` — `null`: слой данных причину с полем не связывает»).
2. `(len(contract.KINDS), set(contract.KINDS)) == (15, ids)` в `test_api_limits.py` — A58 Ч1.3б,
   число видов по правилу его пары: двенадцать → пятнадцать (`conflict`, `rejected`,
   `too-many-changes`) — строка PR Ч2.3; набор — из образцов `contracts/api-refusals.json` (A1200).
3. `(response.status_code, set(body)) == (200, OUTCOME_KEYS)` в `test_api_sets_write.py` —
   помощник `outcome` маршрутов записи наборов: 200 `outcome` — таблица маршрутов спеки, ключи —
   строка «`outcome`» договора ответа.
4. `not session.in_transaction()` в `test_reference_edit.py` — помощник `edit`: «предпросмотр
   закрывает свою транзакцию и при удаче, и при отказе» — строка «Слой данных справочника» спеки.
5. `[shaped(answer, "busy") for answer in (edited, stepped)] == [[], []]` в
   `test_api_change_lock.py` — К8 «замок — 503 `busy`»: замок здесь — строка учётки в крючке
   предела, его ждут оба писателя; примеры A1198 и A1210 называют замки справочника и наборов, а
   не её. Вид один у обоих — [М]1 чтения четвёртой и слово ведущей 2026-12-15.
6. `(await revisions(), await snapshot(), len(await journal())) == before` там же — «ничего не
   записано» у отказа по замку: как «редакция та же» A1198 и «набор тот же» A1210, плюс журнал —
   нет строки журнала, нет правки (К9).
7. `(await failure(getHealth())).retryAfter).toBeNull()` в `client.test.ts` — «сверх спеки»: срок
   повтора есть только у отказа с `retry`; решение ведущей 2026-12-15, decisions.
8. `kinds == ["too-many-attempts", "too-many-changes"]` в `test_api_login.py` — A672 Ч1.9б: у
   каждого 429 договора вид свой; второй — `too-many-changes` из таблицы видов отказа спеки
   (A1218). До правки — красный на слиянии `999f202`.

## Ревью рисковых мест

- Безопасность (`auth`, `password`, `permission`, `парол`): записи справочника
  (`/api/reference/preview`, `/changes`) и все шаги наборов (`POST /api/sets`, `/copies`,
  `/{set_id}/draft`, `/discard`, `/publish`, `/archive`, `/description`) — под `Settings =
  Security(needs(Right.settings))` в `api/reference.py` и `api/sets.py`. Чтения (справочник,
  карточка проверки, список, каталог, карточка набора) — под `Working = Security(working_user)`
  (К1: A1199, A1211). Учётку берут из `visitor.actor.user_id`, из тела её не берут. Журнал правки
  справочника пишет номера редакций «из» и «в» и ключи `код:поле`, без значений; шаги наборов —
  номер версии, без текстов (К9: A1212–A1215). Сбой записи — 500 без текста исключения (К8).
  `password` в `0015_change_actions.py` — имена прежних действий журнала (`password_reset`,
  `password_changed`), `auth` в `access/models.py` и `api/changes.py` — `author`. Новой роли базы
  и новых прав роли приложения нет.
- Транзакция БД (`rollback`, `commitfailederror`, `transaction`, `commit`): журнал и предел —
  крючок `after`. Писатель зовёт его после записи до фиксации, в той же транзакции
  (`reference/store.write_revision`, `sets/writes.write` — у наборов только при `outcome.written`).
  Отказ крючка (`HookRefusedError`) — откат и отказ как есть, иное падение — откат и сбой записи:
  нет строки журнала — нет правки (A1212). Предел — `within_limit`: замок строки `users` `FOR NO
  KEY UPDATE`, затем счёт записей семи действий за час. При READ COMMITTED счёт после замка видит
  запись того, кто держал замок. Правку справочника и шаг набора одной учётки разом ставит друг
  за другом только этот замок: тест A1216 держит строку учётки своей транзакцией, оба запроса
  ждут её, ответы `[200, 429]`, записей 60. Предел ожидания писатель ставит на всю транзакцию:
  55P03 на любом её запросе, и на замке строки в крючке, у обоих писателей — 503 `busy` (К8;
  `store.write_revision` и `writes._refusal`, тест `test_api_change_lock.py`, decisions
  2026-12-15). Порядок замков — замок писателя (`REFERENCE` или `CHECK_SETS`), затем строка
  `users`. Модули `access` замков писателей не берут (`pg_advisory` — только у `reference/store`,
  `sets/service` и аудитов), так что цикла нет.
  `rollback` в `reference/view.py`, `reference/edit.py` и `sets/listing.py` закрывает читающую
  транзакцию. Откат `0015_change_actions` — `DO`-блок с `RAISE EXCEPTION` до правки
  `ck_audit_log_action`, в той же транзакции alembic: база остаётся на 0015.
- Производительность (`re.compile`, `.all()`): `DECIMAL` в `api/reference.py` компилируется один
  раз в модуле, `fullmatch` на строке не длиннее `TEXT_LIMIT` (1024), без вложенных повторов;
  правок в теле — до 1000. `.all()`:
  - `view.active_view` — строки активной редакции, параметры — одним `IN`;
  - `listing.page` — все заголовки наборов в память и срез `offset…limit` в Python; наборов
    единицы и десятки — вывод, не проба;
  - `listing.card` — все версии набора, затем коды каждой показанной (открытой, иначе последней
    в архиве) версии отдельным запросом.
  Счёт предела — `count(*)` по `audit_log` с фильтром автора, действий и времени. У `audit_log`
  индекса, кроме первичного ключа, нет (`0012_audit_log.py`): чтение — полный просмотр журнала на
  каждую запись правки. Журнал мал (входы и правки команды) — вывод, не проба. `json.loads` и
  `re.compile` в тестах — тестов.
- Интеграция (`httpx`): риска нет, потому что `httpx` — клиент тестов
  (`reference_http_sample.client` — `probes.client(authtools.app())`, `test_api_change_limit.post`)
  к приложению в процессе.
  Внешних вызовов, сети наружу и платных вызовов в диффе кода нет.

## Исполнение рисковых путей

- `backend/migrations/versions/` — ревизия `0015_change_actions` исполнена на своём Postgres 16
  (образ — пин CI, порт на 127.0.0.1): `pytest tests/test_migrations_change_actions.py
  tests/test_migrations.py` в составе зелёного списка; увидел подъём до 0015, откат на журнале без
  новых действий и отказ отката словами при записи нового действия (A1215) — весь список 886 из
  886 на слиянии `999f202`, at=2026-12-15T13:47:41Z; до слияния, номером 0014, — 880 из 880 на
  `94870e8`, at=2026-12-15T12:45:50Z.
- `backend/src/ai_geo_audit/api/` — живой сервер: `python -m ai_geo_audit.api` подпроцессом на
  настоящем сокете, тест A55: `pytest tests/test_api_live.py`; увидел ответы, вывод нашего формата
  и остановку по `SIGTERM` — 2 из 2 на вершине `94870e8`, at=2026-12-15T12:45:54Z. Новые маршруты
  тест не зовёт: их гоняют тесты примеров на приложении в процессе, в тех же 880.

## Прогоны исполнителя

Свои Postgres 16 и Redis 7.4 (пины CI, 127.0.0.1, tmpfs), 2026-12-15:

- Красное поставки — тесты `5d9818f` без кода, 37 файлов: 130 failed, 693 passed, 4 errors (сбор
  модулей без `api.changes`), at=2026-12-15T11:46:15Z. A1203 `999999` на красном проходит: без
  маршрута отказ тот же, что с маршрутом, — 404 `not-found`; на зелёном его даёт маршрут карточки.
- Красное [М]1 — тесты `3f33c61` на коде `74fac2e`, `test_api_change_lock.py` и
  `test_api_change_limit.py`: 1 failed, 5 passed, at=2026-12-15T11:39:27Z; справочник ответил 500
  `internal` вместо 503 `busy`, шаг набора — `busy`.
- Самопроверка [П]1 — две порчи `within_limit` на `bdc65b0`: без `with_for_update` и с `read=True`;
  тест «правка справочника и шаг набора разом» красный на обеих — строку учётки ждут 0 вместо 2,
  at=2026-12-15T11:39:41Z.
- Зелёное — вершина `94870e8`, 38 файлов: 880 passed, пропущено 0, at=2026-12-15T12:45:50Z; до
  переноса, на `bdc65b0`, — те же 880, at=2026-12-15T11:42:51Z.
- Слияние с вершиной Ч1.9б и сдвиг ревизии, `999f202`: список поставки 886 passed, тесты
  входа, смены пароля, учёток и списка аудитов 346 из 347, упал только A672;
  после правки, на `8a67eda`, два файла — 41 из 41,
  at=2026-12-15T13:47:41Z; весь vitest — 583 passed и 1 expected fail из 584,
  `tsc --noEmit` и `eslint .` — без ошибок, at=2026-12-15T13:48:44Z.
- Красное срока повтора — тесты `39603b8` на коде `5ac4df5`, `contract.test.ts` и `client.test.ts`:
  1 failed, 137 passed, at=2026-12-15T12:45:55Z; образец `busy` (503 с `Retry-After`) — без срока.
  Тест «отказ без повтора — срока нет» на прежнем коде проходит: срок был только у 429. Условие он
  держит — порча `retryAfterOf(response)` без `body.retry`: 1 failed, 137 passed, срок 60 вместо
  `null`, at=2026-12-15T12:46:32Z.
- Фронт — вершина `94870e8`: весь vitest, 23 файла, 476 passed и 1 expected fail из 477,
  at=2026-12-15T12:46:10Z; `tsc --noEmit` и `eslint .` — без ошибок, at=2026-12-15T12:46:12Z.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base origin/main; MANUAL — исполнитель на сдаче -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 54 code (+7 outside breakers §3.4) / +3781/-138 (net +3643) |
| commits | 13 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 (handoff not declared yet) |
| harness_hardened | yes — backend/tests/reference_http_sample.py (новый оракул), backend/tests/test_api_change_journal.py (новый оракул), backend/tests/test_api_change_limit.py (новый оракул), backend/tests/test_api_change_lock.py (новый оракул) |
| implement_retries | 0 — гейт поставки и хуки на implement зелёные; задуманное красное `6b40f49` не в счёте |
| verify_fails_before_green | 1 — возврат по чтению четвёртой проверяющей: [П]1 — нет теста на правку и шаг разом, [М]1 — справочник отвечал на занятую строку учётки 500 вместо 503 → `8297fde`, `1637075`. Судья — CI запроса №25, номер прогона — в описании запроса |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Убрано

Убрано исполнителем 2026-12-15: контейнеры прогонов `ch203-pg` и `ch203-redis` — `docker rm -f -v` после
каждого слота, томов 6 → 6; архивы красных прогонов и порч; бандлы прежних вершин. Рабочая копия
`open-ch2-03`, клон Ч1.9а, в чьём `.git` она живёт, и бандл сдачи — до слова ведущей «опубликовано».
