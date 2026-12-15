# Verify report — ch3-09a-list

**Verifier:** agent:lead-session — приёмка нового режима (слово владельца 2026-12-14): тесты, CI и
одно чтение рискованной части; числа прогонов — ниже и в описании запроса №24.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T12:50:51Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T13:14:40Z на `b968053`: меньше спеки нет — A950–A961 с
тестами, CI 49543448792 зелёный; чтение риска — „да“ четвёртой; дайджест 69/25 — подпись ведущей.

Чтение риска — четвёртая проверяющая, три чтения 2026-12-15: ключи api — «да», [П] 0, [М] 0; маршрут
на `c24b8b5` — [П] 1 (фильтры через адрес не проверял ни один тест) и [М] 1 (последние годные края);
на `b968053` оба закрыты — «да».

## Прогон CI

Запрос №24, прогон 49543448792 — слияние `b968053` в `f87a5cb`, зелёный целиком; числа — из журнала,
сняла ведущая.

| Джоба | Итог |
|---|---|
| `tests` | 5876 passed, 1162 с |
| порчи Python по долям | 104/104, 88/95, 217/236, 321/326 — убито 730 из 761 (95 %); самопроверка 10 из 10 на каждой доле |
| `stack` | зелёная, 404 с |
| `delivery`, `gates`, `frontend`, `image-scan` | зелёные |

Выжившие порчи, 31, поимённо в этой сдаче не разобраны: доли портят изменённые файлы целиком, и
нетронутый код в них тоже. Тест `test_api_audits_live.py` и документы сдачи легли поверх `b968053`: их
этот прогон не видел, судит следующий.

## План → тест

| Обещано планом | Где держится |
|---|---|
| Порядок `current`: каждая граница групп и ключ внутри (A951) | `test_audits_ordering.py`, весь порядок — `test_audits_listing.py` |
| `finished` без журнала (A952) | `test_audits_listing.py`, `test_api_audits_list.py` |
| Страницы и умолчания (A953) | `test_audits_listing.py`, `test_api_audits_list.py` |
| Каждый негодный параметр отдельно (A954) | `test_api_audits_list.py` |
| Числа очереди и N без перезапуска (A955) | `test_audits_listing.py`, `test_api_audits_list.py` |
| Поля до своих сдач (A956) | `test_api_audits_list.py` |
| Процент (A957), `repeat` (A958) | `test_audits_progress.py`, `test_audits_listing.py` |
| Фильтры (A959) — чтение и адрес | `test_audits_listing.py`, `test_api_audits_list.py` |
| Страж названий этапов (A960) | `test_stage_names.py` |
| Постоянное число запросов (A961) | `test_audits_listing.py` |
| Доступ трёх ролей (A950) и обходы Ч1.9 | `test_api_audits_list.py`, `test_api_routes.py`, `test_api_walks.py` |
| Договор `attach` | `test_audits_ordering.py` |
| Живой шаг | `test_api_audits_live.py` — сервер подпроцессом с ключами одного api |

## Assertion digest (ревью ожиданий, не кода)

База: `origin/main` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **69**, из них без ссылки на пример спеки:
**25**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A950	assert authtools.refused(out, "signed-out") == []
A950	assert authtools.refused(flagged, "change-password") == []
A950	assert [r.status_code for r in roles] == [200, 200, 200]
A950	assert [item["id"] for item in roles[0].json()["items"]] == [2, 1]
A950	assert roles[0].json() == roles[1].json() == roles[2].json()
A950	assert {r.headers["cache-control"] for r in (out, flagged, *roles)} == {"no-store"}
A953	assert (response.status_code, body["items"], body["total"]) == (200, [], 0)
A953	assert (body["page"], body["limit"]) == (1, 20)
A953	assert body["queue"]["counts"] == dict.fromkeys(
A953	assert (body["queue"]["actions"], body["queue"]["user_pause"]) == ([], True)
A953	assert set(body) == {"items", "total", "page", "limit", "queue"}
A954	assert (response.status_code, response.json()) == (
-	assert (response.status_code, response.json()["limit"]) == (200, 7)
A959	assert ([item["id"] for item in body["items"]], body["total"]) == (ids, len(ids))
-	assert ([item["id"] for item in body["items"]], body["total"]) == ([3, 11, 6, 7], 9)
-	assert (response.status_code, response.json()["items"]) == (200, [])
A952	assert [(i["id"], i["results"], i["finished_at"]) for i in finished] == [(1, None, None)]
A952	assert "results" not in current[0]
A955	assert (response.status_code, body["queue"]["limit"], body["total"]) == (200, None, 1)
A956	assert first[0] == {
A956	assert second[0]["stage"] == {"name": "crawl", "title": "Обход сайта"}
A956	assert (first[1]["stage"], first[1]["pause_reason"]) == (None, "person")
-	assert found.status_code == 200, found.text
-	assert (body["total"], body["queue"]["limit"]) == (1, sample.parallel_default)
-	assert [(item["id"], item["place"]) for item in body["items"]] == [(1, 1)]
-	assert headers_wrong(headers_of(found)) == []
-	assert authtools.refused(out, "signed-out") == []
-	assert (dev.findings, dev.routes, dev.requests) == ([], 8, 22)
-	assert (prod.findings, prod.routes, prod.requests) == ([], 5, 10)
A951	assert [i.id for i in found.items] == [2, 1, 5, 4, 3, 11, 6, 7, 8]
A951	assert found.total == 9
A951	assert {i.id: i.place for i in found.items if i.place} == {5: 1, 4: 2, 3: 3}
A952	assert [(i.id, i.finished_at, i.fact) for i in found.items] == [
A958	assert sorted(i.id for i in both if i.repeat) == [8, 9]
A959	assert ([i.id for i in found.items], found.total) == (ids, len(ids))
A959	assert found.queue == plain.queue
A959	assert {i.id: i.place for i in found.items} == {
A953	assert ([i.id for i in found.items], found.total) == (list(ids), 17)
A955	assert [(q.limit, q.counts, q.waiting_max_id) for q in seen] == [(4, counts, 5), (6, counts, 5)]
A955	assert (await read(committed)).queue.waiting_max_id is None
-	assert (found.queue.limit, [i.id for i in found.items]) == (
A955	assert (found.queue.limit, [i.id for i in found.items], events) == (
A957	assert {i.id: i.progress for i in items} == {1: 75, 2: None, 3: 100, 4: 99, 5: 33}
A961	assert counted[0] == counted[1] > 0
A961	assert [i.id for p in pages for i in p.items] == expected
A961	assert [i.id for i in second.items] == expected[6:12]
-	assert set(seen) == {("REPEATABLE READ", True)}
-	assert still is False
A951	assert await order(committed, View.CURRENT) == [5, 4, 3, 2, 1]
A951	assert await order(committed, View.CURRENT) == [2, 1, 3]
A951	assert await order(committed, View.CURRENT) == expected
A951	assert await order(committed, View.CURRENT) == [2, 1, 3]
A952	assert await order(committed, View.FINISHED, Audit.started_at) == [2, 4, 1, 5, 3]
A951	assert sorted((n, place) for n, place in rows) == [(1, 3), (2, 2), (4, 1)]
-	assert (finished_at.name, fact.name) == ("finished_at", "fact")
-	assert isinstance(finished_at.type, DateTime)
-	assert finished_at.type.timezone is True
-	assert isinstance(fact.type, Integer)
-	assert len(query.selected_columns) == 1
A957	assert percent(done, targets, status) == expected
-	assert percent(done, targets, AuditStatus.DONE) == 100
-	assert percent(0, 0, status) is None
-	assert percent(7, 7, status) == 99
-	assert percent(done, targets, AuditStatus.RUNNING) == expected
-	assert (percent(2, 3, AuditStatus.CANCELLED), percent(3, 3, AuditStatus.CANCELLED)) == (66, 100)
-	assert {service: len(names) for service, names in READERS.items()} == {"api": 6, "worker": 2}
A960	assert problems(STAGES, TITLES) == []
A960	assert problems(stages, titles) == expected
-	assert spec.fit(spec.default()) is not None
```

Примеры спеки (`delivery/active/spec.md`): A155 A23 A950 A951 A952 A953 A954 A955 A956 A957 A958 A959 A960 A961 A962 A963 A964 A965 A966 A967 A968 A969 A970 A971 A972 A973 A974 A975 A976 A977 A978 A979 A980 A981 A982 A983 A984 A985 A986 A987 A988 A989.

Привязаны к примерам: **A950 A951 A952 A953 A954 A955 A956 A957 A958 A959 A960 A961**. Остальные 25 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 25

## Ревью рисковых мест

- Безопасность (`auth`, `secret`, `password`): `router` в `api/audits.py` стоит под
  `Security(access.working_user)` целиком — маршрут без пропуска и с временным паролем закрыт, это
  судят A950 и обход A656. Прав сверх входа список не спрашивает: по спеке все роли видят все
  аудиты агентства. У 422 наружу — только `loc` и `type`, введённого значения нет (A954). Новые
  ключи api — числа, не секреты.
- Транзакция БД (`transaction`, `rollback`, `commit`): `read_list` открывает соединение с
  `SNAPSHOT` — REPEATABLE READ, только чтение — и в `finally` зовёт `session.rollback()`: после
  чтения транзакции нет, это держит тест на `in_transaction()`. Записей в базу код не делает;
  `commit` в диффе — засев тестов. Обход A658 сверяет все таблицы до и после каждого GET.
- Производительность (`.all()`): `(await session.execute(_page(request))).all()` берёт не больше
  `limit` строк, `limit` ограничен ста. Число запросов не растёт с размером страницы (A961).
  Место и номер строки считаются по всем подходящим аудитам на каждом чтении: на сотнях аудитов
  это проверено, на десятках тысяч — нет.
- Интеграция (`httpx`): риска нет, потому что `httpx` — клиент тестов к приложению и к серверу на
  петле; внешних вызовов в коде поставки нет.

## Исполнение рисковых путей

- `backend/src/ai_geo_audit/api/` — живой сервер `python -m ai_geo_audit.api` подпроцессом, из ключей
  параметров в окружении только ключи api, база и Redis — свои: `pytest` девяти файлов с
  `tests/test_api_audits_live.py`; увидел 142 из 142 на коде `b968053` с этим тестом поверх,
  at=2026-12-15T12:47:08Z. Порча — api без двух ключей одновременных: тест красный, сервер поднялся,
  список ответил 500, at=2026-12-15T12:47:43Z. Через web путь не исполнен — долг Ч3.9б.
- `docker-compose.yml` — два ключа api: состав — `test_stack_rules.py`, `test_stack_rules_keys.py` и
  A933 в `test_deploy_copies.py`, подъём стека — джоба `stack` CI, прогон 49543448792, at=2026-12-15.

## Известные красные

Нет: прогон 49543448792 зелёный целиком.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base origin/main; MANUAL — исполнитель на сдаче -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 25 code (+8 outside breakers §3.4) / +1456/-31 (net +1425) |
| commits | 19 — 18 до сдачи и коммит сдачи с живым тестом; основа — main `f87a5cb`, перекладка под TZ=UTC |
| time_to_accepted_spec | 0.0h по скрипту — спека подписана до открытия поставки |
| rework_after_done | 0 — после «да» проверяющей на `b968053` код не менялся; коммит сдачи добавляет тест и документы |
| harness_hardened | yes — `test_api_audits_list.py`, `test_api_audits_live.py`, `test_audits_listing.py`, `test_audits_ordering.py` (новые оракулы); `use_database` оставляет тестам маршрутов ключи одного api |
| implement_retries | 1 — засев A961 на новой основе: у лимита страниц там нет умолчания, засев ставит его сам (`8538f99`). Задуманные красные (`f7f55c5`) не в счёте |
| verify_fails_before_green | 3 — api без ключей одновременных аудитов (чтение четвёртой на `87e2a04`); 14 падений `test_deploy_verify.py` — перечень владельца без двух ключей (`29505c1`, нашли ведущая и соседняя полоса); [П]1 и [М]1 чтения маршрута на `c24b8b5`; CI запроса №24 — зелёный с первого раза |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Убрано исполнителем 2026-12-15: контейнеры прогонов `ch309a-pg` и `ch309a-redis` — `docker rm -f -v`
после каждого слота, томов 6 → 6; бандлы промежуточных вершин. Рабочая копия `open-ch3-09a`, ветки
и бандл `87e2a04` — после слова ведущей «опубликовано».
