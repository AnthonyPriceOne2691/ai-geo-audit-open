# Verify report — ch1-09a-pass-rights-session

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:third-reviewer at=2026-12-14T10:56:54Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-14T11:27:32Z на `5656439` (код — `9af38e9`): меньше спеки нет — примеры Ч1.9а A650–A665, A686, A687 с тестами; A666–A685 и A688 — примеры Ч1.9б. Приёмка по новому режиму: красное и зелёное и блок исполнения рисковых путей — исполнителя на `9af38e9`; дайджест (10 утверждений без примера) и чтение риска — третьей; план минимальный — подпись ведущей. Свои числа — CI запроса после выкладки: судья — он, слияние — при зелёном и после 8а.

## Assertion digest (ревью ожиданий, не кода)

База: `origin/main` · сгенерировано `assert_digest.sh`

Перекладка на main `70e150e` 2026-12-15: дайджест снят заново — утверждения те же, что на
`ch1-08a-draft`, сменилась только строка базы (L403); подпись третьей держится.

Новых/изменённых утверждений: **96**, из них без ссылки на пример спеки:
**10**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert sorted(body["paths"]) == SCHEMA_PATHS
-	assert own == [{"type": "apiKey", "in": "header", "name": "X-Access-Token"}]
-	assert (response.status_code, response.json()) == (404, probes.sample("not-found")["body"])
-	assert response.headers.get("x-probe-kept") == "kept-1"
-	assert (len(contract.KINDS), set(contract.KINDS)) == (10, ids)
A652	assert (response.status_code, response.json()) == (200, {"right": right})
A652	assert [f"{right}:{authtools.EMAILS[who]}"] == probes.CALLS
A652	assert authtools.refused(response, "permission") == []
A652	assert response.json()["detail"] == no_right(right)
A652	assert probes.CALLS == []
A652	assert (response.status_code, response.json()) == (200, {"visitor": authtools.EMAILS[who]})
A654	assert authtools.refused(response, "change-password") == []
A654	assert probes.CALLS == []
A659	assert {"permission", "change-password"} <= ids
A659	assert (permission["status"], permission["headers"]) == (
A659	assert {k: v for k, v in permission["body"].items() if k != "detail"} == {
A659	assert re.fullmatch(permission["detail_pattern"], no_right("keys"))
A659	assert re.fullmatch(permission["detail_pattern"], permission["body"]["detail"])
A659	assert not re.fullmatch(permission["detail_pattern"], "Нет права на это действие")
A659	assert (change["status"], change["headers"], change["body"]) == (
A659	assert authtools.refused(refused, "permission") == []
A659	assert authtools.refused(flagged, "change-password") == []
-	assert (dev.findings, dev.routes, dev.requests) == ([], 7, 20)
-	assert (prod.findings, prod.routes, prod.requests) == ([], 4, 8)
-	assert MOMENT.fullmatch(value), value
A650	assert response.status_code == 200
A650	assert set(response.json()) == ME_KEYS
A650	assert response.json() == {
A650	assert states == ["idle"]
A651	assert rights == {"u": ["keys"], "m": ["settings"]}[who]
A651	assert sorted(str(r) for r, answer in probed.items() if answer.status_code == 200) == rights
A651	assert {r: problems for r, problems in refused.items() if r not in rights and problems} == {}
A654	assert response.status_code == 200
A654	assert response.json()["must_change_password"] is True
A660	assert response.status_code == 200
A660	assert set(response.json()) == {"pass"}
A660	assert set(given) == {"token", "expires_at", "session_ends_at"}
A660	assert given["token"] != sent["X-Access-Token"]
A660	assert read_pass(given["token"]).user_id == accounts["a"].id
A660	assert before + hour <= moment_of(given["expires_at"]) <= after + hour
A660	assert moment_of(given["session_ends_at"]) == entry + timedelta(hours=12)
A660	assert still.status_code == 200
A661	assert response.status_code == 200
A661	assert (moment_of(given["expires_at"]), moment_of(given["session_ends_at"])) == (end, end)
A662	assert (await http.post(LOGOUT, headers=sent)).status_code == 204
A662	assert authtools.refused(response, "signed-out") == []
A662	assert "pass" not in response.json()
A663	assert (out.status_code, out.content) == (204, b"")
A663	assert authtools.refused(first, "signed-out") == []
A663	assert authtools.refused(second, "signed-out") == []
A663	assert user.session_epoch == epoch + 1
A663	assert await entries() == [("logout", mark, mark, {"address": authtools.AD1})]
A663	assert fresh.status_code == 200
A664	assert first.status_code == 204
A664	assert authtools.refused(second, "signed-out") == []
A664	assert await authtools.epoch_of(committed, user) == epoch + 1
A664	assert [e[0] for e in await entries()] == ["logout"]
A686	assert waiting == 2
A686	assert sorted(a.status_code for a in answers) == [204, 403]
A686	assert authtools.refused(refused, "signed-out") == []
A686	assert await authtools.epoch_of(committed, user) == epoch + 1
A686	assert [e[0] for e in await entries()] == ["logout"]
A653	assert authtools.refused(response, "signed-out") == []
A653	assert probes.CALLS == []
A653	assert value not in err
A653	assert said, err[-1500:]
A653	assert any(authtools.mentions(message, number) for message in said), said
A655	assert (response.status_code, response.json()["kind"]) == (500, "internal")
A655	assert number in response.json()["detail"]
A655	assert probes.CALLS == []
A655	assert [(r["request_id"], bool(r.get("exc"))) for r in errors] == [(number, True)]
-	assert (response.status_code, response.json()) == (200, {"visitor": "a@example.test"})
-	assert probes.CALLS == ["a@example.test"]
A656	assert declared(create_app()) == []
A656	assert declared(app) == [
A657	assert oracle(create_app(), EXCEPTIONS) == []
A657	assert EXCEPTIONS == {
A657	assert oracle(app, EXCEPTIONS) == ["исключение лишнее: keys"]
A657	assert oracle(create_app(), fewer) == ["право без маршрута: costs"]
A658	assert {"/api/health", "/api/auth/me"} <= set(walked)
A658	assert changed == []
A658	assert changed == ["/api/probe/walk/writes"]
A687	assert {file.split("/")[1] for file in files} == {"src", "migrations"}
A687	assert {"backend/src/ai_geo_audit/access/models.py"} <= files
A687	assert guard(texts, LISTED) == []
A687	assert [(f.file, f.line, f.function) for f in found] == [
A687	assert guard([*modules(), (PROBE_PATH, PROBE)], LISTED) == [
A687	assert guard(modules(), listed) == [
A665	assert {what: run.stderr[-800:] for what, run in runs.items() if run.returncode} == {}
A665	assert files.get(ACTIONS_REVISION) == f"{ACTIONS_REVISION}_journal_actions.py"
A665	assert (head, found, below, head_again) == (dbtools.HEAD, [], BEFORE, dbtools.HEAD)
A665	assert entries == {
A665	assert down.returncode != 0
A665	assert REFUSED in down.stderr, down.stderr[-1500:]
A665	assert (head, kept) == (dbtools.HEAD, ["logout"])
A659	expect([error.kind, error.message, error.refusal, error.status]).toEqual([
```

Примеры спеки (`delivery/active/spec.md`): A650 A651 A652 A653 A654 A655 A656 A657 A658 A659 A660 A661 A662 A663 A664 A665 A666 A667 A668 A669 A670 A671 A672 A673 A674 A675 A676 A677 A678 A679 A680 A681 A682 A683 A684 A685 A686 A687 A688.

Привязаны к примерам: **A650 A651 A652 A653 A654 A655 A656 A657 A658 A659 A660 A661 A662 A663 A664 A665 A686 A687**. Остальные 10 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 10

## Ревью рисковых мест

- Безопасность (`auth`, `password`, `permission`, `secret`): ворота — `visitor_for` в
  `api/access.py`: `read_pass` → строка `users` по номеру из пропуска → `check_pass` (та же
  учётка, `is_active`, отпечаток счётчика сеансов и хеша за постоянное время). Любой отказ —
  `None` и 403 `signed-out`; в журнал процесса — фраза `PassRefused` и номер учётки, текста
  пропуска нет (A653); сбой базы — 500 `internal`, маршрут не вызван (A655). Права — `Needs` и
  `allowed` через `require` поверх `working_user`; «кто я» (`me_of`) берёт права той же
  `rights_of` (A651, A652). Голый `signed_in` — только `SIGN_IN_ROUTES`, обход A656 держит список.
  `renewed` перечитывает строку `users` и зовёт `renew_pass`: пропуск, погасший между воротами и
  продлением, нового не получает (A662). Записи `password_hash` в `backend/src` и
  `backend/migrations` держит страж `test_hash_writers.py` (A687): вне `LISTED` — красный с файлом,
  строкой и функцией; чего он не видит (`setattr` с переменной, `**поля`, склеенный SQL), сказано
  в его докстринге. `.secrets.baseline` — два ложных совпадения строк спеки (A650, A680), значений
  нет. Новой роли базы и новых прав роли приложения нет.
- Транзакция БД (`begin()`, `commit`, `rollback`, `transaction`): `end_sessions` в
  `access/sessions.py` — `UPDATE … WHERE id AND session_epoch = прочитанный воротами … RETURNING`
  и запись «выход» одной `session_scope`; строки нет — `False`, записи нет, ответ `signed-out`.
  Два выхода разом держит READ COMMITTED: ждавший замка `UPDATE` перечитывает условие по новой
  строке — A686 с замком `FOR UPDATE` и двумя ждущими в `pg_locks`. Чтения ворот и продления —
  короткие транзакции `session_scope(get_engine("api"))`, соединение после запроса — `idle`
  (A650). Откат `0013_journal_actions` — `REFUSE_IF_USED` (`DO`-блок с `RAISE EXCEPTION`) до
  правки `ck_audit_log_action`, в той же транзакции alembic: база остаётся на голове (A665).
  `rollback`, `transaction` и `commit_entry` в диффе — тестов (`test_api_session.py`,
  `test_journal_actions.py`).
- Производительность (`json.loads`, `json.dumps`, `re.compile`, `re.search`): эти токены — тестов
  (`authtools.py`, `routetools.py`, `test_api_session.py`). В коде — одно чтение `session.get(User,
  …)` по первичному ключу на каждый запрос под пропуском в `visitor_for`. Пересоздание
  `ck_audit_log_action` в `0013` один раз читает `audit_log` под замком таблицы при выкате; журнал
  входов команды мал — вывод, не проба.
- Интеграция (`httpx`): риска нет, потому что `httpx` — клиент тестов (`authtools.refused`,
  `routetools.judge`) к приложению в процессе; внешних вызовов, сети наружу и платных вызовов в
  диффе нет.

## Исполнение рисковых путей

- `backend/migrations/versions/` — ревизия `0013` исполнена на своём Postgres 16 (образ — пин CI,
  порт на 127.0.0.1) тестами A665: `pytest tests/test_journal_actions.py tests/test_migrations.py`
  со своим `TEST_DATABASE_URL`; увидел подъём, откат на пустом журнале и отказ отката словами при
  записи нового действия — 44 из 44 на вершине `9af38e9`, at=2026-12-14T11:18:37Z.
- `backend/src/ai_geo_audit/api/` — живой сервер: `python -m ai_geo_audit.api` подпроцессом на
  настоящем сокете, тест A55: `pytest tests/test_api_live.py`; увидел ответы, вывод нашего формата
  и остановку по `SIGTERM` — 2 из 2 на вершине `9af38e9`, at=2026-12-14T11:19:02Z.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base origin/main; MANUAL — исполнитель на сдаче -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 35 code (+10 outside breakers §3.4 — с `INDEX.md` коммита сдачи) / +2035/-117 (net +1918) |
| commits | 11 — 10 до сдачи (с коммитом подписи необратимого ведущей и коммитом уроков main после перекладки) и коммит сдачи; основа — main `70e150e` со слитой Ч1.8а, перенос под TZ=UTC |
| time_to_accepted_spec | n/a по скрипту — спека Ч1.9 подписана владельцем 2026-12-09T20:24:42Z до открытия; блок нового режима — подпись ведущей 2026-12-14T09:05:59Z |
| rework_after_done | 0 — код поставки после коммита verify `fb55c2a` не менялся: `58548a9` правит тест A665 (голова — `dbtools.HEAD`, откат до явного номера), `9af38e9` — комментарий A58 и имя теста F23 |
| harness_hardened | yes — backend/tests/authtools.py (новый оракул), backend/tests/routetools.py (новый оракул), backend/tests/test_api_rights.py (новый оракул), backend/tests/test_api_session.py (новый оракул) |
| implement_retries | 1 — гейт поставки на implement: ERROR «decisions.md без ни одного решения» у класса L → две записи решений в `fb55c2a`. Задуманное красное `b375678` не в счёте |
| verify_fails_before_green | 1 — возврат по чтению третьей проверяющей: [М]1 — комментарий A58 ссылался на пару, которой нет → `9af38e9`. Первый прогон CI запроса — зелёный с первого раза: `49506230109` на слиянии `85d34c2`, 15 джоб из 15; `tests` — 5790 passed, доли порч Python — 370 из 413 (89 %) при пороге 60 |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Убрано

Убрано исполнителем 2026-12-15: контейнеры прогонов `ch109a-pg` и `ch109a-redis` — `docker rm -f -v` после каждого слота, томов 6 → 6; архивы красного прогона и временные файлы scratchpad; устаревшие бандлы ветки (вершины `fb55c2a`, `5656439` и `35e866b` — с последнего выложен запрос №18). Рабочая копия `open-ch1-09a`, ветка и бандл вершины — до слова ведущей «опубликовано».
