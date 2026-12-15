# Verify report — Ч1.9б «Вход и смена пароля по HTTP»

**Date:** 2026-12-15
**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части (вход и права — третья проверяющая); числа прогонов, итог чтения
и решения — строкой в описании PR.
**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T13:32:13Z)
**CI run:** общий запрос №19 со сдачей Ч1.8б (решение ведущей 2026-12-15); судья — прогон на вершине
запроса, его номер и итог — в описании запроса
**Commit:** поверх сдачи Ч1.8б `e16e602`: тексты поставки `f86bd26`, код и тесты `21a4b00`, закрытие
учётки между сверкой и записью `1f074d3`, правка по чтению риска `9c09db1`, тексты после экрана
входа `20725c3`, слияние вечернего main `70907f3` — `94204fb`; сдача — коммит поверх. База меры —
`70907f3`: в нём сдача Ч1.8б, Ч3.9а, Ч3.12а и 6в-5.

Состав Ч1.9б — обе части разреза Ч1.9б «Вход по HTTP» и «Смена пароля по HTTP» одной сдачей:
`POST /api/auth/login` открытым путём (пропуск и «кто я», один отказ `bad-credentials` на любую
причину, 429 `too-many-attempts` с паузой ядра, 503 без Redis), `POST /api/auth/password` — смена
своего и разового пароля (`access/password_change.py`: правило нового, окно учётки, сверка, один
`UPDATE` по прежнему хешу), адрес клиента за прокси, клиент Redis входа в жизни приложения, счёт
неудач подряд — открытой функцией ядра. Примеры A666–A685, A688, A689 и A23. Новых зависимостей и
ревизий базы нет. Подпись спеки — слово владельца 2026-12-14T11:04:46Z; вид отказа A689 — слово
владельца 2026-12-15T10:17:17Z (STATUS).

## Тесты

- На вершине кода `20725c3`: 1005 passed за 179,63 с — тесты api, входа, доступа, учёток, журнала,
  миграций, моделей, настроек и страж записей хеша; три файла фронта (`contract.test.ts`,
  `client.test.ts`, `LoginPage.test.tsx`) — 162 passed. 2026-12-15T13:29:14Z → 13:32:21Z, свои
  контейнеры Postgres и Redis на 127.0.0.1, слот центра.
- До перекладки на сдачу Ч1.8б, тот же код: 996 passed за 182,40 с, 2026-12-15T11:16:33Z →
  11:19:41Z; правка по чтению риска — 104 passed, 12:01:28Z → 12:02:13Z. Красное — новые тесты на
  испорченных копиях src: клиент Redis входа без срока, пустой адрес без отказа, смена без условия
  «активна и не закрыта»; клон не тронут.

- Стык с Ч3.9а, вершина `94204fb`: 365 passed за 76,18 с — все `test_api_*.py`; A52 печатает 10
  маршрутов и 26 запросов в разработке, 7 и 14 в бою. 2026-12-15T13:34:28Z → 13:36Z, те же
  контейнеры, слот центра.

Чего на маке не гоняла: полный набор, весь набор фронта и порчи — судит CI общего запроса.

## Исполнение рисковых путей

- `backend/src/ai_geo_audit/api/` — дифф добавил маршруты входа и смены пароля и адрес клиента за
  прокси. Исполнено живым сервером (uvicorn подпроцессом): A674 — за доверенным прокси окно считает
  первый недоверенный адрес справа, подменный `X-Forwarded-For` нового окна не даёт; A675 —
  заголовок недоверенного соединения не читается. Оба — в прогоне на `94204fb`,
  at=2026-12-15T13:34:28Z. Живьём в стеке — джоба `stack` CI общего запроса: api healthy на образе
  его вершины.

## Product oracles
- [ ] A23: сканер `scan_diff.py` против `70907f3` на `94204fb` — добавленных строк 2026, строк
      сообщений 69, коммитов 6, совпадений 51 — новых 0: восемнадцать — строки автора шести
      коммитов, тридцать три — почты тестов на `example.test`. Адреса тестов — из документационных
      диапазонов. Даты коммитов — только `+0000`. Слова совпадений в этом отчёте — пересказом: он
      сам идёт в скан
- [ ] eval-smoke — `eval-smoke.md`: примеры спеки держат тесты по списку `tasks.md`; вход и смена
      живым сервером — A674 и A675, цепочка «разовый пароль → смена → работа» — A677

## Сверка с ТЗ (п. 12)

- **Исполняет Ч1.9б:** вход по сети для трёх ролей и смена пароля с записями в журнале — строки ТЗ
  те же, что в «Сверке с ТЗ» спеки Ч1.9 (пп. 1–4).
- **Сверх ТЗ:** предел попыток и различимые 429, адрес клиента за прокси, неудачи подряд у смены,
  гашение пропусков закрытой учётки — решениями критериев спеки.
- **Меньше ТЗ нет:** экран входа — в main (Ч1.10а), форма смены пароля на сайте — Ч1.10б, меню по
  правам — Ч1.11, по разрезу. До Ч1.10б разовый пароль меняют запросом, на сайте — страница «Сначала
  смените временный пароль»: учётки людям до неё не заводят (решение ведущей 2026-12-15).

## Ревью рисковых мест

Чтение риска третьей на `68a9548` (сдача к черновой основе), 2026-12-15: «да», [П] и [М] нет, три
мелочи — внесены в `2695b85`. Сверка разницы на `20725c3`, 2026-12-15: «да», находок нет; перенос
на сдачу Ч1.8б — без правок (`git range-diff`: четыре коммита равны, пятый — тексты). Слияние
вечернего main на `94204fb` третья не читала: код поставки в нём тот же, руками сведены импорт
маршрутов, пути схемы A51 и числа обхода A52 — их судят тесты.

- **безопасность** — опасна открытым путём входа, следом пароля и перебором. Держат: отказ один на
  любую причину (A667); ни пароля, ни пропуска в логе процесса и в журнале — у входа (A673) и у
  смены (тест без номера); место в окнах берётся до сверки (A668, A681); разовый пароль открывает
  только «кто я» и смену (A671); прежние пропуска гаснут сменой хеша (A676), у закрытой сотней —
  поднятым счётчиком сеансов (A688). Адрес — только от своего прокси (A674, A675); пустой или не
  адрес — отказ до окна (A689); прокси не назвал клиента — строка ERROR в бою (тест без номера).
- **транзакция БД** — опасна гонкой смены. Держат: хеш, снятие «сменить пароль» и запись журнала —
  один `UPDATE` по прежнему хешу и одна `session_scope` (`password_change._change`): две смены
  разом — побеждает одна (A683), учётку закрыли или выключили во время сверки — смены нет (тест без
  номера). Неудача, счётчик сеансов и запись — своей фиксацией до отказа
  (`password_change._refuse`). Argon2 идёт вне транзакции.
- **производительность** — риска нет, потому что сверок на вход и смену — одна, новый хеш — один,
  Argon2 — в своём пуле из двух потоков, число попыток держат окна; клиент Redis входа — один на
  процесс, со сроком 1 с (тест молчащего Redis). `json.dumps` и `re.compile` — только в тестах.
- **интеграция** — риска нет, потому что наружу поставка не ходит: `httpx` и `urllib` в диффе —
  клиент тестов и разбор адреса Redis теста. Стык с фронтом — файл `contracts/api-refusals.json`:
  образцы `bad-credentials` и `too-many-attempts` читают бэкенд (A43, A672) и фронт (F24).
- **новый модуль** — `access/password_change.py` (смена пароля ядром; зовёт её только
  `api/auth.py`), `entrytools.py` (помощники тестов входа по HTTP), тесты `test_api_login.py`,
  `test_api_login_live.py`, `test_api_password.py`.
- **деньги** — риска нет, потому что платных вызовов, цен и расхода дифф не касается.
- **цепочка гейтов** — риска нет, потому что `scripts/lint/`, `merge_guard` и
  `.pre-commit-config.yaml` дифф не меняет; в списке стража `test_hash_writers.py` — одна новая
  строка, `password_change._change`, с причиной.

## Чего защита не ловит

- Выход на всех устройствах во время смены пароля её не отменяет: смена требует текущий пароль и
  даёт новый пропуск.
- Неудачи смены не идут в счёт всплеска «отказы входа»: тревогу ставит сотая подряд.
- Пока прокси не называет клиента, окно адреса одно на всех: строка ERROR есть, отказа нет.

## Assertion digest (ревью ожиданий, не кода)

База: `70907f3` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **119**, из них без ссылки на пример спеки:
**17**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert found is not None
-	assert (pong, before, after) == (True, 1, 0)
-	assert list(app.state.open_paths) == ["/api/health", "/api/auth/login"]
-	assert re.fullmatch(pattern, response.headers.get(name, "")), (name, response.headers)
-	assert (len(contract.KINDS), set(contract.KINDS)) == (12, ids)
A666	assert response.status_code == 200
A666	assert set(body) == {"pass", "me"}
A666	assert read_pass(token).user_id == user.id
A666	assert before <= expires - IDLE <= after
A666	assert before <= ends - TERM <= after
A666	assert set(body["me"]) == ME_KEYS
A666	assert body["me"] == {
A666	assert await entries() == [("login", mark, mark, {"address": AD1})]
A666	assert (me.status_code, me.json()) == (200, body["me"])
A667	assert authtools.refused(response, "bad-credentials") == []
A667	assert response.json()["detail"] == REFUSED
A667	assert "x-access-refusal" not in response.headers
A667	assert await entries() == [("login_failed", None, subject, failure(shown, reason))]
A668	assert [r.status_code for r in tries] == [400] * 10
A668	assert len(quick) == 10
A668	assert authtools.refused(eleventh, "too-many-attempts") == []
A668	assert eleventh.json()["retry"] is True
A668	assert PAUSE.fullmatch(eleventh.headers.get("retry-after", "")), eleventh.headers
A669	assert authtools.refused(response, "unavailable") == []
A669	assert "retry-after" not in response.headers
A669	assert checks == []
-	assert authtools.refused(response, "unavailable") == []
-	assert (checks, took < UNAVAILABLE_WITHIN) == ([], True)
A670	assert (response.status_code, body["kind"]) == (422, "invalid")
A670	assert body["errors"] and all(set(e) == {"loc", "type"} for e in body["errors"])
A670	assert P not in response.text and "я" * 64 not in response.text
A670	assert (entrytools.keys(), await entries(), checks) == ([], [], [])
A671	assert (response.status_code, response.json()["me"]["must_change_password"]) == (200, True)
A671	assert me.status_code == 200
A671	assert authtools.refused(working, "change-password") == []
A668	assert (bad["status"], bad["body"]["kind"], bad["body"]["retry"]) == (
A668	assert (many["status"], many["body"]["kind"], many["body"]["retry"]) == (
A668	assert [s["body"].get("kind") for s in every if s["status"] == 429] == ["too-many-attempts"]
A673	assert (entered.status_code, refused.status_code) == (200, 400)
A673	assert [s for s in (P, WRONG, token) if s in said or s in journal] == []
A685	assert response.headers.get("allow") == "POST"
A685	assert problems == []
A689	assert authtools.refused(response, "internal") == []
A689	assert response.json() == {
A689	assert (entrytools.keys(), checks, await entries()) == ([], [], [])
A689	assert errors == [
-	assert response.status_code == 200
-	assert [(r["message"], r["request_id"]) for r in records if r["level"] == "ERROR"] == (
-	assert await ready(port, process), log.read_text("utf-8")[-1500:]
A674	assert (tries, eleventh, other) == ([400] * 10, 429, 400)
A674	assert await failed_addresses() == [AD1] * 10 + [AD2]
A675	assert (tries, eleventh) == ([400] * 10, 429)
A675	assert await failed_addresses() == [LOOP] * 10
A676	assert (response.status_code, set(body)) == (200, {"pass", "me"})
A676	assert before <= moment_of(body["pass"]["session_ends_at"]) - TERM <= after
A676	assert body["me"]["email"] == "u@example.test"
A676	assert authtools.refused(with_old, "signed-out") == []
A676	assert with_new.status_code == 200
A676	assert (by_old.status_code, by_new.status_code) == (400, 200)
A676	assert records == [("password_changed", mark(user), mark(user), {"address": AD1})]
A677	assert authtools.refused(before, "change-password") == []
A677	assert (changed.status_code, after.status_code) == (200, 200)
A677	assert (found["must_change_password"], found["otp_expires_at"]) == (False, None)
A678	assert (response.status_code, response.json()["kind"]) == (422, "invalid")
A678	assert field(response.json(), "current", "password_wrong")
A678	assert await entries() == [("password_change_failed", mark(user), mark(user), details)]
A678	assert (found["failed_in_row"], found["password_hash"]) == (1, user.password_hash)
A678	assert still.status_code == 200
A679	assert response.status_code == 422
A679	assert field(response.json(), "new", "password_same")
A679	assert (entrytools.keys(), checks, await entries()) == ([], [], [])
A679	assert found["password_hash"] == user.password_hash
A680	assert len("берёза-клён-14") == 14
A680	assert response.status_code == 422
A680	assert field(response.json(), "new", code)
A680	assert (entrytools.keys(), checks, await entries()) == ([], [], [])
A680	assert found["password_hash"] == user.password_hash
A681	assert codes == [422] * 10 + [429]
A681	assert eleventh_checks == 10
A681	assert after.status_code == 200
A681	assert tries == [400] * 10
A681	assert authtools.refused(response, "too-many-attempts") == []
A681	assert len(quick) == 10
A682	assert field(response.json(), "current", "password_wrong")
A682	assert (await entries())[-1] == ("password_change_failed", mark(user), mark(user), details)
A682	assert (found["failed_in_row"], found["password_hash"]) == (1, user.password_hash)
A683	assert codes == [200, 422]
A683	assert field(loser.json(), "current", "password_wrong")
A683	assert passwords.verify_password(winner, found["password_hash"])
A683	assert sorted(await entries(), key=lambda e: e[0]) == [
A683	assert found["failed_in_row"] == 0
A673	assert (wrong.status_code, changed.status_code) == (422, 200)
A673	assert [s for s in secrets if s in said or s in kept] == []
-	assert field(response.json(), "current", "password_wrong")
-	assert await entries() == [("password_change_failed", mark(user), mark(user), details)]
-	assert found["password_hash"] == user.password_hash
-	assert found["failed_in_row"] == closed.get("failed_in_row", 0)
A684	assert authtools.refused(response, "unavailable") == []
A684	assert (found["password_hash"], await entries(), checks) == (user.password_hash, [], [])
A689	assert authtools.refused(response, "internal") == []
A689	assert (entrytools.keys(), checks, await entries()) == ([], [], [])
A689	assert found["password_hash"] == user.password_hash
A688	assert field(response.json(), "current", "password_wrong")
A688	assert (found["failed_in_row"], found["session_epoch"]) == (100, user.session_epoch + 1)
A688	assert authtools.refused(gone, "signed-out") == []
A688	assert outbox() == [locked(user)]
A688	assert authtools.refused(entered, "bad-credentials") == []
A688	assert before.status_code == 200
A688	assert field(response.json(), "current", "password_wrong")
A688	assert len(checks) == 1
A688	assert await entries() == [("password_change_failed", mark(user), mark(user), details)]
A688	assert (found["failed_in_row"], found["password_hash"]) == (101, user.password_hash)
A688	assert authtools.refused(gone, "signed-out") == []
A688	assert outbox() == []
A688	assert response.status_code == 200
A688	assert (await entrytools.row(user.id))["failed_in_row"] == 0
-	assert (dev.findings, dev.routes, dev.requests) == ([], 10, 26)
-	assert (prod.findings, prod.routes, prod.requests) == ([], 7, 14)
-	expect(kinds).toEqual([
```

Примеры спеки (`delivery/active/spec.md`): A23 A666 A667 A668 A669 A670 A671 A672 A673 A674 A675 A676 A677 A678 A679 A680 A681 A682 A683 A684 A685 A688 A689.

Привязаны к примерам: **A666 A667 A668 A669 A670 A671 A673 A674 A675 A676 A677 A678 A679 A680 A681 A682 A683 A684 A685 A688 A689**. Остальные 17 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 17

### Основания утверждений без примера

Одиннадцать — в тестах без номера из списка `tasks.md` «Сверх спеки» и в помощниках тестов; шесть —
в прежних подписанных строках, чьих номеров в таблице этой спеки нет (A43, A51, A52, A58, F24).

1. `entrytools.py::row` (помощник) — `found is not None`: строка учётки есть, страж перед чтением
   колонок.
2. `test_api_app.py::test_shutdown_closes_the_login_redis_client` — `PING` клиента приложения
   отвечает, соединение с его именем одно, после остановки — ни одного. Основание — критерий 9:
   клиента входа заводит запуск, закрывает остановка.
3. `test_api_app.py::test_a51_no_schema_or_console_in_production` — открытых путей в бою два:
   здоровье и вход. Основание — A51 с правкой «Строки в PR вместо пар»: `/api/auth/login` — в обоих
   списках.
4. `test_api_health.py::is_its_sample` (помощник A43) — заголовок из `header_patterns` образца
   подходит шаблону: у 429 входа `Retry-After` — от 1 до 60. Основание — образец файла договора и
   A668.
5. `test_api_limits.py::test_a58_kinds_in_code_and_the_numbers_in_both_texts` — видов в коде
   двенадцать, набор равен файлу договора. Основание — A58 и критерий 3: десять видов Ч1.9а и два
   вида входа.
6–7. `test_api_login.py::test_a_silent_redis_closes_the_sign_in_within_the_client_term` — 503
   `unavailable`, сверок нет, быстрее 1,5 с. Основание — критерий 9, число — его же.
8–9. `test_api_login.py::test_a_proxy_that_names_no_client_is_an_error_line_and_the_sign_in_goes_on`
   — вход 200; строка ERROR с номером запроса есть только в бою и только при адресе самого прокси.
   Основание — чтение риска третьей 2026-12-15 и строка `decisions.md`.
10. `test_api_login_live.py::live` (помощник A674, A675) — сервер подпроцессом ответил здоровьем:
   страж готовности, в сообщении — хвост его журнала.
11–14. `test_api_password.py::test_an_account_closed_during_the_check_keeps_its_password` — 422
   `password_wrong`, одна запись «неудачная смена пароля» с причиной, хеш и неудачи подряд прежние.
   Основание — критерии 6 и 8: закрытая и отключённая учётка пароль не меняет; проигравшая смена —
   запись с причиной (`decisions.md`).
15–16. `test_api_routes.py::test_a52_every_route_of_the_app_is_listed_or_gated` — 10 маршрутов и 26
   запросов в разработке, 7 и 14 в бою. Основание — A52 по правилу обхода: прежние 7 и 20, 4 и 8
   плюс список Ч3.9а, вход и смена — по маршруту и два запроса на каждый.
17. `frontend/src/api/contract.test.ts`, F24 — два 429 различимы по виду: `too-many-attempts` из
   файла договора и `rate-limited` строкой теста. Основание — критерий 3 и F24.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T13:32:13Z на `20725c3`: меньше спеки нет —
A666–A685, A688 и A689 с тестами; чтение риска — третьей проверяющей, «да» на `20725c3`; дайджест
— подпись ведущей; набор с базой на маке — 1005 passed, три файла vitest — 162 passed. Судья — CI
общего запроса №19, номер прогона — в описании запроса.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 70907f3; MANUAL — исполнитель на сдаче -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 21 code (+6 outside breakers §3.4, без файлов сдачи) / +1648/-72 (net +1576) — на `94204fb` |
| commits | 6 до сдачи, со слиянием вечернего main `70907f3`; сдача — коммит поверх |
| time_to_accepted_spec | n/a — спека Ч1.9 подписана владельцем 2026-12-14T11:04:46Z до открытия поставки |
| rework_after_done | 0 — после «да» третьей на `20725c3` код не менялся; числа A51 и A52 — слиянием main |
| harness_hardened | yes — backend/tests/test_api_login.py, backend/tests/test_api_login_live.py, backend/tests/test_api_password.py (новые оракулы), backend/tests/test_hash_writers.py (строка списка) |
| implement_retries | 1 — чтение риска третьей: три мелочи → `2695b85` |
| verify_fails_before_green | 0 — красных прогонов проверки не было; красное — только на испорченных копиях src |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Убрано исполнителем: контейнеры прогонов `audit-45-pg-tr` и `audit-45-redis-tr` — `docker rm -f -v`
после каждого слота, тома до и после сверены; копии кода для красных прогонов — вне репозитория,
клон поставки ими не тронут. Клон ветки, бандлы и черновики — до слова ведущей «опубликовано».
