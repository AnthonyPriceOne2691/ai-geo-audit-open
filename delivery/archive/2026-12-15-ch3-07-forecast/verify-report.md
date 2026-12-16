# Verify report — ch3-07-forecast

**Verifier:** agent:lead-session — приёмка нового режима (слово владельца 2026-12-14): тесты, CI и
одно чтение рискованной части.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T14:34:18Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей: yes (by=agent:lead-session at=2026-12-15T14:46:30Z) на `c79035f`. Условие — полный
набор тестов зелёный в CI запроса.

Чтение риска — четвёртая проверяющая, 2026-12-15. На `57bfc83` — «нет»: две обязательные правки и
четыре мелочи, закрыты в `6feeb94` — там «да» и две мелочи (дата идущего не сверялась с внешней
точкой; номер ревизии — перед самым слиянием), обе учтены. На `07858f9` (К13, К14, К16) — «да» без
замечаний. Перекладка на Ч3.9б со сдачей и пересказ спеки — «да» на `0c2dec2`; слияние с вечерней
основой — «да» на `c40ba9f`, две мелочи внесены в `1651dc3`. Там одна обязательная правка: сверку
пар ключей после выката браузером не сделать — команда из контейнера api в `c79035f`, на ней «да» с
тем же условием о CI. Ещё мелочь — старый номер ревизии в теле коммита `4489491`, файл — `0017`.
Записи чтения: `07858f9` — sha256 2bcdd83b4f6e, с `0c2dec2` по `c79035f` — sha256 3749ac5baaeb.

## Прогоны

| Что | Где | Итог |
|---|---|---|
| красный: тесты до кода | `09ea407`, архив коммита, 12:48Z | 13 падений и 2 ошибки, каждое по своей причине |
| широкий набор соседей | `f7344c6`, 12:51Z | 713 из 716; красные A464, A912, A913 — новая колонка, правка `6feeb94` |
| файлы выката и стека | `f7344c6`, 12:53Z | 1426 из 1426 |
| пути и экраны; соседние файлы | `b8535ef` на Ч3.9б `de079ba`, 13:12:46Z | 146 из 146; 768 из 768 |
| девять точечных порч нового кода | там же, 13:13:27Z | убиты все |
| пути и экраны на новой Ч3.9б | `27507d8` на `5e389d9`, 13:30:45Z | 223 из 223 |
| пути и экраны; соседние; выкат и стек | `0c2dec2` на Ч3.9б `4b15118`, 14:16:44Z | 56 файлов, 233, 768 и 849 — все зелёные |
| задетое слиянием с вечерней основой и свои файлы | `c40ba9f`, 14:29:43Z | 38 файлов, 1633 из 1633 |
| 88 файлов, что на ветке ещё не шли, A965 среди них | `1651dc3`, 14:33:51Z | 2422 из 2424; два красных — `test_envguard.py`: вложенный прогон получает адрес базы, но не Redis, и идёт на порт по умолчанию, а он на машине не поднят |
| остальные 47 файлов и повтор `test_envguard.py` с адресом своего Redis | `c79035f`, 14:44:42Z | 1784 из 1784; в повторе трёх файлов — 36 из 36 |

Охват: файлов тестов на ветке 215, полного прогона на машине не было. После слияния с вечерней
основой шли 173 файла из 215: все зелёные, а два красных `test_envguard.py` прошли в повторе, где
вложенному прогону передан адрес своего Redis. Остальные 42 шли до слияния: 35 — на `0c2dec2`,
7 — на `f7344c6`. Полный набор на вершине запроса — условие вердикта и чтения риска; его судит
джоба `tests` CI, итог — в описании запроса.

## Assertion digest (ревью ожиданий, не кода)

База: `e2d78cbb465f094d464b444f3ffe63df2efd3881` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **92**, из них без ссылки на пример спеки:
**16**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	took = expect(ONE, AuditMode.ECONOMY, pages)
-	assert (first[1]["ready_at"], first[1]["duration"]["forecast"]) == (None, took)
-	URGENT = expect(ONE, AuditMode.URGENT, ONE.page_limit_default)
-	ECONOMY = expect(ONE, AuditMode.ECONOMY, ONE.page_limit_default)
-	assert response.status_code == 200, response.text
A1743	assert (ONE.parallel_default, URGENT < ECONOMY) == (2, True), "на этом стоит расклад по слотам"
A1743	assert len(one) == len(thirty) > 0, (one, thirty)
A1743	assert third == {n: (after((n + 1) // 2 * ECONOMY), ECONOMY) for n in range(21, 31)}
A1743	assert await terms(api, ALL) == {31: (after(URGENT), URGENT)} | {
A1743	assert await terms(api, ALL) == {
A1742	assert current | finished == {n: (None, 500 + n) for n in states}
A1744	assert [{key: card[key] for key in items[0]} for card in cards] == items
A1744	assert seen == [
A1745	assert found == [
A1749	assert (listed, complaints(caplog)) == (
A1749	assert (card["ready_at"], card["duration"]["forecast"], complaints(caplog)) == (None, URGENT, 1)
A1749	assert (form, complaints(caplog)) == ({"ready_at": None, "forecast": URGENT}, 1)
A1746	assert [(r.status_code, r.headers["cache-control"]) for r in roles] == [(200, "no-store")] * 3
A1746	assert [(set(b), b["forecast"]) for b in bodies] == [({"ready_at", "forecast"}, URGENT)] * 3
A1746	assert before.replace(microsecond=0) <= min(reads) <= max(reads) <= done, (before, reads, done)
A1746	assert authtools.refused(out, "signed-out") == []
A1746	assert authtools.refused(flagged, "change-password") == []
A1746	assert await ask(func.count(Audit.id)) == 0
A1746	assert (response.status_code, response.json()["kind"]) == (422, "invalid")
A1746	assert response.json()["errors"] == [
-	assert (dev.findings, dev.routes, dev.requests) == ([], 26, 58)
-	assert (prod.findings, prod.routes, prod.requests) == ([], 23, 46)
-	def expect(sample: params_sample.Sample, mode: AuditMode, pages: int) -> int:
A1733	assert got == {mode: expect(sample, mode, pages) for mode in (URGENT, ECONOMY)}
A1733	assert SPEC_PAGES in ONE.page_limits
A1733	assert (spec, swapped) == ((103, 144), (144, 103))
A1734	assert fc().of_audit(mode, pages, None) == expect(sample, mode, pages)
A1734	assert fc().of_audit(mode, pages, 500) == 500
A1734	assert {fc().forecast_of(item) for item in lines} == {expect(sample, ECONOMY, SPEC_PAGES)}
A1735	assert (page * SPEC_PAGES % 1000, page * 1000 % 1000) == (57, 0)
A1735	assert fc().seconds(URGENT, SPEC_PAGES) == base + page * SPEC_PAGES // 1000 + 1
A1735	assert fc().seconds(URGENT, 1000) == base + page
A1736	assert fc().ready(READ, 2, [line(1, RUNNING, fact=60)]) == {1: at("12:00:43")}
A1736	assert fc().ready(READ, 2, [line(1, RUNNING, fact=200)]) == {1: at("11:58:23")}
A1736	assert dates == [{1: at("12:00:42"), 2: at("12:02:25")}] * 2
A1737	assert fc().ready(READ, 2, lines) == {1: at("12:00:43"), 2: at("12:02:24")}
A1738	assert fc().ready(READ, 2, a1738()) == {
A1738	assert fc().ready(READ, 2, lines) == {1: READ}
A1739	assert waiting == [(3, True), (2, False), (1, False)]
A1739	assert [number for number, _ in waiting] == claimed
A1739	assert (snap.read_at, snap.parallel) == (now, 3)
-	assert (limit, len(dates), None in dates.values()) == (ONE.parallel_default, 1, False)
A1739	assert (first[1], first[2]) == (at("12:01:43"), at("12:04:07"))
A1739	assert (second[2], second[1]) == (at("12:02:24"), at("12:04:07"))
A1740	assert fc().ready(READ, 1, lines) == {1: at("11:58:23"), 2: at("12:01:43")}
A1741	assert fc().ready(READ, 1, lines)[3] == at("12:04:07")
A1742	assert (dates[1], dates[2], dates[3]) == (at("12:00:43"), None, at("12:01:43"))
A1742	assert {dates[10 + n] for n in range(len(others))} == {None}
A1742	assert len(others) == 4
A1745	assert (urgent, economy) == (at("12:04:07"), at("12:06:24"))
A1745	assert fc().ready(READ, 2, lines) == before
A1745	assert fc().before_launch(READ, 2, [], ECONOMY, SPEC_PAGES) == at("12:02:24")
A1749	assert dates == {1: at("12:00:43"), 2: at("12:02:24"), 5: None, 3: None, 4: None}
A1749	assert fc().before_launch(READ, None, lines, URGENT, SPEC_PAGES) is None
A1749	assert [fc().forecast_of(item) for item in lines] == [103, 144, 144, 103, 144]
A1749	assert fc().seconds(URGENT, SPEC_PAGES) == 103
-	assert (counts, set(seen), still) == ([2, 5, 1], {("REPEATABLE READ", True)}, False)
A1747	one = expect(ONE, economy, ONE.page_limit_default)
A1747	two = expect(TWO, economy, TWO.page_limit_default)
A1747	assert (first, second) == ((created(1), False, 0), (created(2), False, 0))
A1747	assert rows == [
A1747	assert fc().of_audit(economy, ONE.page_limit_default, one) == one
A1747	assert (unset, fc().of_audit(economy, limit_one, unset)) == (
A1747	expect(TWO, economy, ONE.page_limit_default),
A1747	assert (said, made[0][1]) == ((f"не задан `{key}`", False, 0), "queued")
-	assert sorted(AUDIT_KEYS) == sorted(fields()) and len(fields()) == 12
A1731	assert key in fields() and key in params_sample.KEYS
A1731	assert unset.value.args == (f"не задан `{key}`",)
A1731	assert refused == {raw: ([f"  {key} — {NOT_NUMBER}"], False) for raw in A1731_BAD}
A1731	assert config.need(config.AuditSettings(), name) == 7
A1732	assert [key for key in FORECAST if f"{key}=" not in lines] == []
A1732	assert [key for key in FORECAST if f"# {key}=CHANGE_ME" not in owner] == []
A1732	assert [line for line in lines if line.lstrip("# ").startswith(tuple(FORECAST))] == [
-	assert count == (21 if owner is None else 2)
A1748	assert len(found) == 1, "ревизии прогноза нет"
A1748	assert {what: run.stderr[-800:] for what, run in runs.items() if run.returncode} == {}
A1748	assert (head, model, kept, below, gone, back) == (dbtools.HEAD, [], True, before, 0, 1)
A1748	assert tries == {0: ("23514", FORECAST_CHECK), 1: ("ok", "")}
-	assert dbtools.alembic("upgrade", to).returncode == 0
-	assert (found, after) == (expected, [row | LATER for row in before])
-	assert (down, again) == (limits, expected)
-	assert {service: len(names) for service, names in READERS.items()} == {"api": 12, "worker": 8}
A1732	assert found == [sc.Problem(key, sc.UNSET)], (process, found)
A1732	assert re.search(r"[0-9]", str(refusal.value)) is None, refusal.value
A1732	assert prod(monkeypatch, "reference", **env) == []
A1732	assert prod(monkeypatch, "accounts", **env) == []
A1732	assert prod(monkeypatch, "migrate", **env | {"DATABASE_URL": DSN_MIGRATE}) == []
```

Примеры спеки (`delivery/active/spec.md`): A1731 A1732 A1733 A1734 A1735 A1736 A1737 A1738 A1739 A1740 A1741 A1742 A1743 A1744 A1745 A1746 A1747 A1748 A1749.

Привязаны к примерам: **A1731 A1732 A1733 A1734 A1735 A1736 A1737 A1738 A1739 A1740 A1741 A1742 A1743 A1744 A1745 A1746 A1747 A1748 A1749**. Остальные 16 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 16

## Откуда ожидание у утверждений без примера

| Строка дайджеста | Где | Откуда ожидаемое |
|---|---|---|
| 10, 11 | `test_api_audits_list.py`, A956 | К13, К4, К12: у аудита на паузе даты нет, прогноз — по его пределу; число — `expect` |
| 12, 13 | `test_api_forecast.py`, общие числа файла | К3, К4: прогноз срочного и экономного по пределу по умолчанию набора ONE; число — `expect` |
| 14 | `test_api_forecast.py`, помощник чтения | статус 200 — условие, без которого тело не читается; сам пример — у вызвавшего теста |
| 35, 36 | `test_api_routes.py`, A52 | К16: один новый маршрут под входом; у основы 25/56 и 22/44, плюс маршрут и два его запроса — 26/58 и 23/46 |
| 37 | `test_audit_forecast.py`, `expect` | формула К3 и К5, записанная в тесте отдельно от кода |
| 56 | `test_audit_forecast.py`, снимок при ключах старта api | К2 и К13: N — умолчание набора, дата есть у одного аудита; ключ, которого старт api не требует, снимку не нужен |
| 71 | `test_audits_card.py`, чтение карточки одним снимком | К14: у ждущего к двум запросам карточки — N, время чтения и очередь; без карточки — один |
| 80 | `test_config_audit.py` | К1: шесть параметров, два ключа правила оценки (Ч5.1а) и четыре ключа срока — 12 |
| 88 | `test_deploy_live.py`, A182 | К2: 14 имён владельца, два ключа Ч5.1а, один Ч4.3в и четыре ключа срока — 21 |
| 93 | `test_migrations_audit_limits.py` | подъём прошёл — условие, без которого сверка строк не судит |
| 94, 95 | `test_migrations_audit_limits.py`, A912 и A913 | К18: у прежних строк прогноз `NULL`; после шага вниз каталог — как у новой базы на той же ревизии |
| 96 | `test_stack_rules_keys.py` | К2: у основы api 8 и worker 4 (с правилом оценки Ч5.1а), плюс по четыре ключа срока — 12 и 8 |

## Ревью рисковых мест

- Безопасность (`auth`, `password`, `secret`, `парол`): новый адрес один — `GET /api/forecast`,
  ворота — `Security(access.working_user)` на роутере `api/forecast.py`: без пропуска — отказ входа,
  со сменой пароля — отказ смены, трём ролям — одно тело (A1746). Ответ — два поля, `ready_at` и
  `forecast`: чужих аудитов, доменов и очереди в нём нет. Параметры — `ForecastQuery` с
  `extra="forbid"`; у 422 наружу — `loc` и `type`, введённого нет. Обходы маршрутов видят адрес сами
  (A51, A52, A656). Значений ключей срока в репозитории нет: в `.env.example` строки пустые, в
  тестах и оракуле — условные наборы. Прочие токены класса — имена отказов входа в тестах.
- Транзакция БД (`commit`, `rollback`, `transaction`): `read_prelaunch` и `read_card` читают в
  `SNAPSHOT` (REPEATABLE READ READ ONLY) и всегда кончают `rollback` в `finally`; N, момент чтения и
  очередь — из одного снимка. `create_audit` считает прогноз `_forecast` до первого запроса: не
  заданный ключ отказывает раньше замка, а `forecast_seconds` пишется той же вставкой, что аудит
  (A1747). Ревизия `0017_audit_forecast` добавляет колонку без умолчания и без переписи строк; откат
  снимает записанные прогнозы — это сказано в её докстринге (A1748).
- Производительность (`.all()`, `re.compile`, `re.search`): `snapshot` читает всю очередь — «в
  работе» и «в очереди» — одним запросом с журналом `LATERAL` на строку; число запросов от числа
  аудитов не растёт (A1743), но время чтения растёт с длиной очереди. Модель слотов — куча на N
  элементов, `heapq`. Карточка читает очередь только у идущего и ждущего. `re.compile` и
  `re.search` — в тестах.
- Интеграция (`httpx`): риска нет, потому что `httpx` — клиент тестов к приложению в процессе;
  внешних вызовов и платных запросов в диффе нет.
- Что ломается тихо: факт, отброшенный в `snapshot`, двигал бы дату идущего с каждым чтением, а
  список и карточка по-прежнему совпадали бы. Поэтому A1744 сверяет дату со стартом аудита, а не
  только два ответа друг с другом. Негодное N — не сбой: `current_parallel` отдаёт `None`, даты
  остаются у идущих, строка ERROR одна (A1749).

## Исполнение рисковых путей

- `backend/migrations/versions/` — ревизия `0017` поднята, откачена и поднята снова `alembic`
  подпроцессом на своём Postgres 16 (порт на 127.0.0.1): у прежних аудитов прогноз `NULL`, после
  отката колонки нет (`test_migrations.py`, `test_migrations_audit_limits.py`),
  at=2026-12-15T14:29:43Z. Под ролью migrate — джоба `stack`.
- `docker-compose.yml` — четыре ключа срока у api и worker: `docker compose config` и правила стека
  (`test_stack_rules.py`, `test_deploy_copies.py`), at=2026-12-15T14:29:43Z. Живой стек с
  ключами — джоба `stack` CI запроса: api и worker без них не стартуют.

## Известные красные

Нет.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base origin/main; MANUAL — исполнитель на сдаче -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 51 code (+5 вне предохранителей §3.4) / +1529/-150 (net +1379) |
| commits | 16 — с коммитом сдачи |
| time_to_accepted_spec | 0.0h по скрипту — спека подписана до открытия поставки |
| rework_after_done | 0 |
| harness_hardened | yes — `test_audit_forecast.py` и `test_api_forecast.py` (новые оракулы); снимок судится в окружении, где есть только ключи старта api |
| implement_retries | 2 — три теста прежних ревизий не знали новую колонку (широкий прогон); A965 откатывал базу шагом `-1` (нашла полоса фронта). Задуманное красное не в счёте |
| verify_fails_before_green | 1 — «нет» четвёртой на `57bfc83`: две обязательные правки |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Убрано исполнителем: контейнеры прогонов — `down -v` после каждого окна, тома прежние; архивы
красного прогона и порч; временные файлы. Рабочая копия `open-ch3-07` и прежние ветки — после слова
ведущей «опубликовано».
