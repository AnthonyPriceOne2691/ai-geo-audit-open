# Verify report — Ч1.8б «Вход и счётчик»

**Date:** 2026-12-15
**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части (вход и права — третья проверяющая); числа прогонов, итог чтения
и решения — строкой в описании PR.
**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T12:40:56Z)
**CI run:** запрос №19, прогон 49533042817 на вершине `e909137` — зелёный весь, кроме `delivery`: он
ждёт сдачи и подписи необратимого; прежние прогоны — 49507655000 на `0bac79b` (доли порч 2 и 3
красные) и 49520756492 на `b52bdf9` (доля 3 красная), разбор ниже; прогон на вершине с main —
прогон 49542156153
**Commit:** в открытом репозитории — тексты поставки `dc0cdce`, код и тесты `2b67061`, уроки на
путях поставки в плане `f783f07`, правка по чтению риска третьей `0bac79b`, тесты входа по долям
порч CI `b52bdf9` и `e909137`, слияние main `f87a5cb` — `a037fca`, страж записей хеша — `2f3d29e`;
сдача — коммит поверх. База меры — main `f87a5cb`. Код перенесён из черновой ветки поверх Ч1.8а:
трёхсторонне, без конфликтов.

Состав Ч1.8б — обе части разреза Ч1.8 «Вход без HTTP и первый админ» после Ч1.8а: вход ядром
`access/login.py` (одинаковый отказ «Неверная почта или пароль», подставной хеш для незнакомой
почты), окна попыток в Redis по адресу и почте `access/attempts.py`, сто неудач подряд закрывают
учётку до `user-reset`, всплеск отказов и тревоги входа в исходящих, ревизия
`0014_login_counts` (две колонки `users`), настройки `LOGIN_*`, снятие окна почты в
`user-reset` — A617–A639 и A23. Номера примеров — те же, что в подписанной спеке Ч1.8а (часть
разреза 8б); новых номеров нет. Новых зависимостей нет. Подпись спеки — слово владельца
2026-12-14T11:04:46Z (STATUS).

## Тесты

- На вершине кода: 600 passed за 91,85 с — `2b67061` (тексты поверх — `f783f07`, код тот же),
  2026-12-15T08:55:01Z → 08:56:37Z, 16 файлов: `test_login.py`, `test_login_attempts.py`,
  `test_accounts.py`, `test_accounts_command.py`, `test_access_models.py`, `test_config.py`,
  `test_migrations.py`, `test_migration_lock.py`, `test_journal.py`, `test_models.py`,
  `test_stderr_checks.py`, `test_audits_hold.py`, `test_audits_models.py`,
  `test_reference_models.py`, `test_sets_models.py`, `test_sets_steps.py`; свои контейнеры
  Postgres и Redis на 127.0.0.1, слот центра.
- Правка [М]1 на `0bac79b`: 44 passed за 33,75 с — `test_login_attempts.py` и
  `test_accounts_command.py`, 2026-12-15T09:21:20Z → 09:21:59Z; красное — два новых теста на
  копии src, где ключ окна берётся от набранного текста: 2 failed (09:22:00Z → 09:22:08Z), клон не
  тронут; те же контейнеры, слот центра.
- Правка по долям порч на `b52bdf9`: `test_login_attempts.py` — 14 passed на исходном коде,
  2026-12-15T10:34:40Z → 10:35:10Z; там же проба нагрузки (задержка 0,12 с на попытку): прежний
  A638 падает, нынешний проходит; порчи строки ERROR входа без Redis (26, 27, 28) убиты нынешним
  A632 — 3 из 3. Новый тест соединения — 4 passed, 10:29:17Z → 10:29:34Z. Свои контейнеры на
  127.0.0.1, слот центра.
- Правка по доле 3 на `e909137`: оба файла тестов входа — 36 passed; порча 28 убита новым тестом,
  прежним тестом сброса — нет; четыре сессии pytest разом, у каждой своя база и свой номер Redis,
  по 10 повторов без порч — 40 из 40 зелёные; прежний A625 порчу `EXPIRE` без `NX` пропускал,
  новый — красный. 2026-12-15T11:29:33Z → 11:38:35Z, свои контейнеры на 127.0.0.1, слот центра.
- В CI на `e909137` (прогон 49533042817): `tests` — 5767 passed за 25 мин 34 с.
- С main `f87a5cb`, на `2f3d29e`: 950 passed за 148,20 с — тесты api, входа, доступа, учёток,
  журнала, миграций, моделей, настроек и страж записей хеша; не полный набор, он идёт в CI.
  2026-12-15T12:39:13Z → 12:41:48Z, свои контейнеры на 127.0.0.1, слот центра.

## CI по вершинам

Итоги — сообщения ведущей и журналы джоб у неё; время джоб — по отметкам начала и конца.
Вершина прогона запроса — слияние вершины ветки с main.

| Вершина | Прогон | Итог |
|---|---|---|
| `0bac79b` | 49507655000 | доля порч 2 — порча клиента входа без срока сокета висела до сторожа; доля 3 — самопроверка: порча убита в параллельном прогоне и жива в последовательном |
| `b52bdf9` | 49520756492 | tests, stack, gates, image-scan, frontend, доли порч 1, 2, 4 и все TS — зелёные; доля 3 — убито 265 из 278, выжило 13; самопроверка: `x__enter__mutmut_28` убита в параллельном прогоне и жива в последовательном; `delivery` ждёт подписи необратимого |
| `e909137` | 49533042817 | зелёный весь, кроме `delivery` — ждёт сдачи и подписи; порчи Python — убито 705 из 778 (доли: 173 из 189, 263 из 303, 261 из 278, 8 из 8), порог 60 %; самопроверка во всех четырёх долях — живых среди убитых нет |
| `2f3d29e` | прогон 49542156153 | зелёный весь, кроме `delivery` — ждёт сдачи и подписи; `tests` — 5847 passed; порчи Python — убито 705 из 778 (доли: 173 из 189, 263 из 303, 261 из 278, 8 из 8), порог 60 %; самопроверка — живых среди убитых нет |

Разбор долей порч на `0bac79b`:

- Доля 2: A632 на молчащем Redis ждал попытку без предела. Помощник `unavailable` ждёт не дольше
  `GIVE_UP_AFTER` (5 с) и отдаёт «висит» — такая порча убита отказом. Новый тест без номера
  держит срок соединения клиента входа: без него redis-py ждал бы 5 с по умолчанию. Порча
  `socket_connect_timeout=None` равнозначна: redis-py 8.1 при `None` берёт срок сокета.
- Доля 3: порча меняла только текст строки ERROR входа без Redis. Последовательный прогон её не
  убивал: A632 искал в журнале подстроку. Теперь A632 сверяет строку целиком. Какой тест упал в
  параллельном прогоне, журнал CI не называет; вывод — A638: он ждал «полокна» сном 2 с при окне
  4 с, и под нагрузкой окно адреса сходило до последней попытки. Проба нагрузки это
  подтверждает для прежнего A638. Теперь окно — 120 с, «полокна» — срок ключа окна адреса,
  урезанный до половины окна, без сна.

Разбор доли 3 на `b52bdf9`: порча 28 — `failed_in_row <` → `<=` в условии записи входа. Её не
держал ни один тест. Новый тест без номера
`test_an_account_closed_during_the_check_is_not_signed_in` её убивает. Какой тест ложно убил её в
параллельном прогоне, журнал не называет; причина не найдена: прежний A625 с задержкой 0,22 с на
сверку проходит.

## Исполнение рисковых путей

- `backend/migrations/versions/` — дифф добавил ревизию `0014_login_counts`.
  `test_login_counts_revision_comes_over_old_users_and_goes_with_its_downgrade` на своей базе:
  подъём до `0013`, учётка фиксацией, `upgrade head`, сверка моделей с базой пуста, `alembic
  check` — код 0, откат на `0013` — колонок и проверки нет, учётка на месте, снова `upgrade
  head`; 4,80 с в прогоне на `2f3d29e`, at=2026-12-15T12:39:13Z. Живьём — джоба `stack` CI:
  migrate ролью миграций до старта api на вершине `0bac79b` (прогон 49507655000), тогда ревизия
  была `0013`; после слияния main она `0014` после `0013` — прогон 49542156153.

## Product oracles
- [ ] A23: сканер `scan_diff.py` против main на `f783f07` — добавленных строк 1833, строк
      сообщений 27, коммитов 3, совпадений 19 — новых 0: девять — строки автора трёх коммитов
      (имя и почта); десять — почты тестов на `example.test`. Адреса тестов — из
      документационных диапазонов. Даты коммитов — только `+0000`. Слова совпадений в этом
      отчёте — пересказом: он сам идёт в скан
- [ ] eval-smoke — `eval-smoke.md`: примеры спеки держат тесты по списку `tasks.md`; живого шага
      нет — вход без маршрута, по HTTP — Ч1.9б

## Сверка с ТЗ (п. 12)

- **Исполняет Ч1.8б:** вход ядром для трёх ролей — строки ТЗ те же, что в «Сверке с ТЗ» спеки
  Ч1.8 (пп. 1–4).
- **Сверх ТЗ:** предел попыток по почте и адресу, сто неудач подряд, всплеск и тревоги входа,
  снятие окна в `user-reset` — решениями критериев спеки.
- **Меньше ТЗ нет:** вход по HTTP — Ч1.9б, экраны — Ч1.10, по разрезу.

## Ревью рисковых мест

Чтение риска третьей на `f783f07` (дифф к `70e150e`), 2026-12-15T09:02Z: [М]1 — вариант той же
почты не проверен тестами; [П] нет. Правка — `0bac79b`, проверка правки третьей —
2026-12-15T09:25Z: [М]1 закрыт, «да».
После слияния main — сверка разницы третьей на `2f3d29e`: «да», правок нет; код входа тот же, что на
`e909137`.

- **безопасность** — риска нет, потому что отказ один на шесть причин и сверка одна на любой
  исход: незнакомая почта сверяет подставной хеш нынешних параметров (`login._dummy_hash`,
  A619), закрытая, отключённая и с истёкшим разовым — после сверки (A621, A627, A628); пароль вне
  правила — `False` до Argon2 и у настоящего, и у подставного хеша, оракула по длине нет. Разница
  путей «есть учётка или нет» — один `UPDATE … RETURNING` в `login._refuse` на фоне Argon2. Окно
  почты — одно на почту, а не на набранный текст (`attempts.email_key`, тесты варианта почты
  без номера). В тревогах — `user:<id>`, окно и число; почт и паролей нет.
- **производительность** — риска нет, потому что место в обоих окнах берёт одна `MULTI` до
  сверки (`attempts.take_place`; A633: 20 одновременных — 10 сверок), без Redis вход закрыт за
  срок сокета и соединения 1 с (`attempts.redis_client`, A632 и тест соединения без номера),
  Argon2 — свой пул в два потока на процесс: память сверок ограничена. Очередь ждущих сверки
  держат окна и прокси Ч1.6 — в «Чего защита не ловит» подписанной Ч1.8. `json.loads` в диффе —
  только в тесте: разбор строк тревог.
- **интеграция** — опасна гонкой на сотой неудаче и ревизией базы. Держат: сотая подряд —
  `UPDATE … RETURNING` под замком строки, ровно одна тревога и при двух одновременных (A628);
  удача — `UPDATE` по сверенному хешу с `is_active` и `failed_in_row < 100`, сброс во время
  сверки — отказ (тест без номера). Ревизия `0014_login_counts` — две колонки и `CHECK
  failed_in_row >= 0`, откат снимает обе; права роли приложения покрывают новые колонки;
  `dbtools.HEAD` — `0014`, пробы — на номер выше. `user-reset` ставит неудачи подряд 0 в своей
  транзакции и снимает окно после вывода пароля (A637).
- **транзакция БД** — опасна неудачей без следа и входом по устаревшей учётке. Держат: каждое
  действие — своя `session_scope`, запись журнала в той же фиксации: в `login._refuse` — неудачи
  подряд и «неудачный вход», в `login._enter` — время входа, сброс неудач и «вход». Фиксация
  неудачи — до отказа вызывающему и до тревоги, поэтому отказ её не откатывает. Между чтением
  учётки и `UPDATE` удачи транзакция не открыта: Argon2 соединения базы не держит, а смену за
  это время ловит условие `UPDATE` — строк ноль, записи «вход» нет (тест без номера).
  `pipeline(transaction=True)` в `attempts.py` — `MULTI` Redis, а не транзакция базы.
- **новый модуль** — `access/login.py` (вход ядром), `access/attempts.py` (окна попыток и клиент
  Redis входа), `config/login.py` (настройки `LOGIN_*`); зовут их `accounts/__main__.py` и тесты
  `test_login.py`, `test_login_attempts.py`, `test_config.py`. Маршрута нет — Ч1.9б.

- **деньги** — риска нет, потому что платных вызовов, цен и расхода дифф не касается: вход ходит
  только в свои Postgres и Redis.
- **цепочка гейтов** — риска нет, потому что `scripts/lint/`, `merge_guard` и
  `.pre-commit-config.yaml` дифф не меняет. Страж `test_hash_writers.py` — тест набора: стал шире
  на две формы записи хеша, прежние двенадцать форм A687 судит так же.

## Открытое — для Ч1.9 (чтение третьей)

- Клиента Redis вход берёт у вызывающего: маршрут Ч1.9 строит его через `attempts.redis_client`
  (срок сокета и соединения — 1 с). Обычный клиент без срока на молчащем Redis повесит вход, а
  A632 этого не поймает: её тесты зовут ядро с клиентом входа.
- «Не адрес» — одно окно на всех: пустой адрес или адрес прокси от маршрута дали бы 10 попыток в
  минуту на весь сервис. Адрес — от маршрута Ч1.9 после разбора доверенных прокси, как в
  «Открытом» спеки Ч1.8.

## Assertion digest (ревью ожиданий, не кода)

База: `origin/main` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **121**, из них без ссылки на пример спеки:
**32**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
-	assert (files.get(LOGIN_COUNTS), found) == (f"{LOGIN_COUNTS}_login_counts.py", [])
-	assert (made, made_again, left) == (full, full, gone)
-	assert refused == "ck_users_failed_in_row"
-	assert (user.failed_in_row, user.last_login_at) == (0, None)
A637	assert await session.scalar(query) == 0
A637	assert [signed_in(redis_url, U, "неверный", AD1) for _ in range(10)] == ["отказ"] * 10
A637	assert signed_in(redis_url, U, "неверный", AD2) == "предел"
A637	assert cli("user-reset", U) == (0, printed(RESET, 42, "user", T2), "")
A637	assert fetch("SELECT failed_in_row FROM users") == [(0,)]
A637	assert signed_in(redis_url, U, T2, AD2) == "вход"
-	assert [signed_in(redis_url, U, "неверный", AD1) for _ in range(10)] == ["отказ"] * 10
-	assert cli("user-reset", " U@EXAMPLE.TEST ") == (0, printed(RESET, 42, "user", T2), "")
-	assert signed_in(redis_url, U, T2, AD2) == "вход"
A637	assert (ran.returncode, ran.stdout.startswith(head), ran.stderr.splitlines()) == (
A637	assert fetch("SELECT failed_in_row FROM users") == [(0,)]
A635	reason = "Input should be greater than or equal to 1"
A635	assert (done.returncode, done.stdout) == (1, ""), done.stdout + done.stderr
A635	assert done.stderr == f"{head}\n  {env_name} — {reason}\n"
A635	assert ("Traceback" in done.stderr, "input_value" in done.stderr) == (False, False)
-	assert getattr(config.LoginSettings(), field) == 1
-	assert {name: _example().get(name) for name, _ in LOGIN_FIELDS} == defaults
-	assert [(f.file, f.line, f.function) for f in writers(PROBE_PATH, KEYED)] == [
-	assert found is not None
A617	assert (entered.id, entered.must_change_password, after.last_login_at) == (user, False, NOW)
A617	assert await records(committed) == [(f"user:{user}", "login", f"user:{user}", {"address": AD1})]
-	assert (await account(committed, user)).failed_in_row == 0
-	assert len(login._dummy) == 1 and not passwords.needs_rehash(login._dummy[0])
A618	assert (words, checks, found) == (
A618	assert (await account(committed, user)).failed_in_row == 1
A619	assert (words, len(checks)) == (REFUSED, 1)
A619	assert dummy is not None and dummy.startswith(passwords.PREFIX)
A619	assert not passwords.needs_rehash(dummy)
A619	assert await records(committed) == [(None, "login_failed", None, failed(X, AD1, "нет учётки"))]
A620	assert await refused(committed, client, typed, P) == REFUSED
A620	assert {r[3]["email"] for r in found} == {"‹не почта›"}
A620	assert len(found) == 10
A620	assert any("предел попыток" in line and "‹не почта›" in line for line in logged)
A620	assert not any(typed in line for line in logged)
A621	assert (await refused(committed, client, U, P), checks) == (REFUSED, [password_hash])
A621	assert await records(committed) == [
A622	assert await refused(committed, client, A, "ж" * 300) == REFUSED
A627	assert (await refused(committed, client, A, one_time), checks) == (REFUSED, [hashed])
A627	assert (await records(committed))[-1] == (
A627	assert (await enter(committed, client, A, renewed)).id == user
A629	assert (entered.id, entered.must_change_password) == (user, True)
A630	assert passwords.needs_rehash(hashed)
A630	assert (passwords.needs_rehash(renewed), passwords.verify_password(P, renewed)) == (False, True)
-	assert await refused(committed, client, A, P) == REFUSED
-	assert passwords.verify_password(shown[0], after.password_hash)
-	assert (await records(committed))[-1][3] == failed(A, AD1, "учётку изменили во время сверки")
-	assert await refused(committed, client, A, P) == REFUSED
-	assert await records(committed) == [(None, "login_failed", f"user:{user}", details)]
-	assert (await account(committed, user)).last_login_at is None
A634	assert len(during) == 1
A634	assert during[0][0] > 0 and not during[0][1]
A628	assert await refused(committed, client, U, "неверный") == REFUSED
A628	assert (await refused(committed, client, U, P), checks) == (REFUSED, [password_hash])
A628	assert (await records(committed))[-1][3] == failed(U, AD1, "закрыта до сброса")
A628	assert outbox() == [locked(user)]
A628	assert (await enter(committed, client, U, renewed, AD2)).id == user
A628	assert await asyncio.gather(*both) == [REFUSED, REFUSED]
A628	assert ((await account(committed, user)).failed_in_row, outbox()) == (101, [locked(user)])
-	assert await refused(committed, client, U, "неверный") == REFUSED
-	assert outbox() == []
-	assert (await enter(committed, client, U, P)).id == user
-	assert await refused(engine, client, f"e{n}@example.test", P, address) == REFUSED
A631	assert 0 < burst <= 60_000 and 60_000 < quiet <= 120_000
A631	assert outbox() == [BURST]
A631	assert outbox() == [BURST, BURST]
-	assert outbox() == []
-	assert outbox() == [BURST]
A631	assert await refused(committed, client, M, P) == REFUSED
A631	assert await client.get(attempts.BURST) == b"10"
-	assert outcome.startswith("предел "), outcome
A623	assert await series(committed, client, [(A, AD1)] * 10) == ["отказ"] * 10
A623	assert (pause(outcome) > 0, quick, len(await records(committed))) == (True, [], 10)
A623	assert any("предел попыток" in r.getMessage() for r in caplog.records)
-	assert await series(committed, client, [(A, AD1)] * 10) == ["отказ"] * 10
-	assert (pause(outcome) > 0, len(quick)) == (True, 10)
A624	assert await series(committed, client, [(e, AD1) for e in emails(10)]) == ["отказ"] * 10
A624	assert pause(await attempt(committed, client, M, AD1)) > 0
A624	assert (await attempt(committed, client, M, AD2), len(quick)) == ("отказ", 1)
A625	assert [await client.pexpire(key, half) for key in keys] == [True, True]
A625	assert wrong == ["отказ"] * 10
A625	assert [0 < await client.pttl(key) <= half for key in keys] == [True, True]
A625	assert [await client.pexpire(key, 200) for key in keys] == [True, True]
A625	assert await attempt(committed, client, A, AD1) == "вход"
A626	assert (wrong, await attempt(committed, client, A, AD1)) == (["отказ"] * 9, "вход")
A626	assert again == ["отказ"] * 10
A626	assert pause(await attempt(committed, client, M, AD1)) > 0
A633	assert (len(refused), len(quick)) == (10, 10)
A633	assert all(o.startswith("предел ") for o in outcomes if o != "отказ")
A636	assert await series(committed, client, mapped) == ["отказ"] * 10
A636	assert pause(await attempt(committed, client, M, AD1)) > 0
A636	assert await series(committed, client, network) == ["отказ"] * 10
A636	assert pause(await attempt(committed, client, M, "2001:db8:1:2::ffff")) > 0
A636	assert await attempt(committed, client, M, "2001:db8:1:3::1") == "отказ"
A636	assert attempts.address_key("не-адрес") == attempts.UNPARSED
A636	assert await attempt(committed, client, U, "не-адрес") == "отказ"
A636	assert await client.get(attempts.UNPARSED) == b"1"
A636	assert any("адрес клиента не разобран" in r.getMessage() for r in caplog.records)
A636	assert (await records(committed))[-1][3]["address"] == "‹не адрес›"
-	assert await series(committed, client, network) == ["отказ"] * 10
-	assert pause(await attempt(committed, client, M, "2001:db8:1:2:8000::1")) > 0
A638	assert await series(committed, client, [(e, AD1) for e in emails(10)], short) == ["отказ"] * 10
A638	assert await client.pexpire(attempts.address_key(AD1), short.window_seconds * attempts.MS // 2)
A638	assert await series(committed, client, [(M, AD2)] * 10, short) == ["отказ"] * 10
A638	assert seconds[0] <= pause(outcome) <= seconds[1]
A638	assert pause(outcome) > seconds[2]
A632	assert (outcome, quick, took < UNAVAILABLE_WITHIN) == ("недоступен", [], True)
A632	assert errors == ["вход: Redis не ответил — вход закрыт, пароль не сверялся"]
-	assert (outcome, quick, took < UNAVAILABLE_WITHIN) == ("недоступен", [], True)
A639	assert await attempt(committed, first, A, AD1, "неверный") == "отказ"
A639	assert (await records(committed))[-1][1] == "login_failed"
A639	assert any(r.levelno == logging.ERROR and "всплеска" in r.getMessage() for r in caplog.records)
A639	assert await client.get(attempts.BURST) is None
A639	assert isinstance(entered, User) and entered.id == user
A639	assert (await records(committed))[-1][:3] == (f"user:{user}", "login", f"user:{user}")
A639	assert any("окно попыток сойдёт само" in r.getMessage() for r in caplog.records)
A639	assert await client.get(attempts.email_key(A)) == b"2"
```

Примеры спеки (`delivery/active/spec.md`): A23 A617 A618 A619 A620 A621 A622 A623 A624 A625 A626 A627 A628 A629 A630 A631 A632 A633 A634 A635 A636 A637 A638 A639.

Привязаны к примерам: **A617 A618 A619 A620 A621 A622 A623 A624 A625 A626 A627 A628 A629 A630 A631 A632 A633 A634 A635 A636 A637 A638 A639**. Остальные 32 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 32

### Основания утверждений без примера

Все 32 — в тестах без номера из списка tasks.md «Без номера» и в их помощниках; ожидания — из
критериев спеки Ч1.8б, правила почты Ч1.8, решений decisions или границ подписанных примеров.

1–3. `test_access_models.py::test_login_counts_revision_comes_over_old_users_and_goes_with_its_downgrade`
   — ревизия `0014`: коды alembic 0 (подъём до 0013, head, check, откат, снова head); файл
   ревизии по номеру и сверка моделей с базой пуста; форма «две колонки и проверка» после
   подъёма и снова после подъёма, после отката — нет, учётка на месте. Основание — критерий
   ревизии спеки (две колонки `users`, неудачи подряд не меньше 0) и образец тестов ревизий (L19).
4. `test_access_models.py::test_failed_in_row_below_zero_is_refused_by_its_check` — имя
   ограничения `ck_users_failed_in_row`: «не меньше 0» спеки, имя — по правилу имён ревизии.
5. `test_access_models.py::test_new_row_has_no_failures_in_row_and_no_last_login` — умолчания
   новой строки: неудач 0, последнего входа нет (критерий ревизии).
6–8. `test_accounts_command.py::test_a_reset_by_a_variant_of_the_email_clears_its_window` — [М]1
   третьей: 10 неудач по `u` — «отказ» ×10; `user-reset " U@EXAMPLE.TEST "` — код 0 и тот же
   вывод, что у A637; затем вход `u` новым паролем. Основание — правило почты Ч1.8 (края срезаны,
   нижний регистр) и A637. Строки 6 и 8 те же, что в тесте A637; дайджест берёт их у этого теста.
9. `test_config.py::test_login_setting_of_one_is_accepted` — 1 принята у каждой `LOGIN_*`:
   граница A635 (0 — отказ старта, 1 — принята).
10. `test_config.py::test_login_defaults_are_the_example_values` — умолчания `LOGIN_*` равны
    `.env.example` (L440; чисел в тесте нет).
11. `test_hash_writers.py::test_a_write_by_a_key_in_brackets_and_by_update_is_named` — страж записей
    хеша называет ключ в скобках (строкой, полем модели, колонкой) и `update(…)`, чтение и чужой
    ключ — нет. Основание — A687: каждая запись хеша вне списка — находка; формы — сверх его
    двенадцати, решение ведущей 2026-12-15.
12. `test_login.py::account` (помощник) — `found is not None`: учётка есть,
    страж перед чтением полей.
13. `test_login.py::test_a_success_zeroes_the_failures_in_a_row` — удача обнуляет неудачи подряд
    (критерий «сто подряд» спеки: подряд — до удачи).
14. `test_login.py::test_the_dummy_hash_is_ready_after_the_first_sign_in_of_a_known_email` —
    подставной хеш один на процесс и нынешних параметров (`needs_rehash` — нет): A619 и
    decisions «подставной хеш той же цены». В tasks.md «Без номера» его не было — дописан в
    `b52bdf9`, как и имена трёх тестов ревизии и переименованный тест колонок `users`.
15–17. `test_login.py::reset_first` (помощник `test_a_reset_during_the_check_refuses_and_keeps_the_one_time_hash`)
    — сброс во время сверки: отказ теми же словами, хеш — разового пароля, запись журнала
    «учётку изменили во время сверки». Основание — критерий удачи по сверенному хешу (UPDATE с
    `password_hash = сверенный`).
18–20. `test_login.py::test_an_account_closed_during_the_check_is_not_signed_in` — между сверкой и
    записью входа учётка набрала ровно 100 неудач подряд или её выключили: отказ теми же словами,
    запись одна — «неудачный вход» с причиной «учётку изменили во время сверки», последний вход
    пуст. Основание — критерий 2 (отключённая и закрытая учётка — те же слова, причина — только
    в записи), критерий 7 и граница A628 (сотая закрывает).
21, 22, 23. `test_login.py::test_99_failures_in_a_row_raise_no_alert_and_keep_the_account_open`
    — 99 неудач: отказ теми же словами, тревог нет, учётка открыта, вход удачен. Граница A628
    (сотая закрывает). Строка 21 та же, что в A628.
24, 25, 26. `test_login.py::failures` (помощник) и
    `test_login.py::test_the_burst_alert_comes_above_the_threshold_not_on_it` — на пороге
    всплеска тревоги нет, на пороге + 1 — одна. Граница A631: «больше `LOGIN_BURST_THRESHOLD`».
    Строка 26 та же, что в A631.
27. `test_login_attempts.py::pause` (помощник) — исход начинается с «предел »: страж разбора паузы.
28–29. `test_login_attempts.py::test_a_variant_of_the_email_counts_in_its_window` — [М]1 третьей:
    10 неудач по `a`, 11-я по « A@Example.TEST » с другого адреса — предел, сверок хеша 10.
    Основание — правило почты Ч1.8 и A623. Строка 28 та же, что в A623.
30–31. `test_login_attempts.py::test_the_far_end_of_a_64_network_is_in_the_same_window` — дальний
    край той же сети /64 в том же окне: граница A636. Строка 30 та же, что в A636.
32. `test_login_attempts.py::test_a_redis_that_takes_no_connection_closes_sign_in_within_the_connect_term`
    — соединение с Redis не устанавливается: «вход временно недоступен» быстрее 1,5 с, сверки
    нет. Основание — критерий 6 спеки (без Redis — отказ меньше чем за 1,5 с) и исход A632;
    строка та же, что в A632.

Чисел ТЗ нет; тексты — ядра входа, не клиента; спеке не противоречат.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T13:24:21Z на `2f3d29e`: меньше спеки нет — примеры
A617–A639 и A23 с тестами. Приёмка по новому режиму: красное и зелёное и блок исполнения рисковых
путей — исполнителя; чтение риска — третьей проверяющей, «да» на `2f3d29e`; дайджест (121
утверждение, 32 без примера) и план — подпись ведущей. Набор входа, доступа, учёток и ревизий с
базой на маке — 950 passed на той же вершине. Судья — CI запроса №19, прогон 49542156153: `tests`
5847 passed, порчи 705 из 778 (90 %, доли 173/189, 263/303, 261/278, 8/8), самопроверка — живых
нет. Меняет подписанное: A687 — слова и двенадцать форм прежние, страж шире на две формы.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base origin/main; MANUAL — исполнитель на сдаче -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 26 code (+6 outside breakers §3.4, без файлов сдачи) / +1650/-45 (net +1605) — на `2f3d29e` |
| commits | 8 до сдачи, со слиянием main `f87a5cb`; сдача — коммит поверх |
| time_to_accepted_spec | n/a — спека подписана владельцем 2026-12-14T11:04:46Z до открытия поставки |
| rework_after_done | 0 — после вершины `2f3d29e` код и тесты не менялись |
| harness_hardened | yes — backend/tests/test_login.py (новый оракул), backend/tests/test_login_attempts.py (новый оракул), backend/tests/test_hash_writers.py (страж шире на две формы) |
| implement_retries | 1 — `alembic check` в тесте ревизии: тип колонки `INTEGER` вместо `BigInteger` (L478) |
| verify_fails_before_green | 3 — чтение риска третьей: [М]1, вариант почты → `0bac79b`; CI 49507655000 — доли порч 2 и 3 → `b52bdf9`; CI 49520756492 — доля порч 3 → `e909137` |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Убрано исполнителем: контейнеры прогонов `audit-45-pg-tr` и `audit-45-redis-tr` — `docker rm -f -v`
после каждого слота, томов 6 до и 6 после; копии кода для красных прогонов и порч — вне репозитория,
клон поставки ими не тронут. Клон ветки, бандлы и черновики — до слова ведущей «опубликовано».
