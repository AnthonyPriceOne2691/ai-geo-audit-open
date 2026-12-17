# Verify report — Ч3.9в1 «Создание аудита по HTTP»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа CI — строкой в описании запроса.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-16T10:53:30Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T12:09:59Z на `c37004a`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: третья, 2026-12-16.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

Вердикт ведущей — её коммитом поверх сдачи: @@ВЕРДИКТ@@

Чтение риска — третья проверяющая, 2026-12-16: «да» на `decfe71e`, после правки цены проверки ввода (`test_audits_cost.py`), и на `8c043cdb`.
Стык с Ч3.4 (`ca9f481b`) прочитан отдельно: «да», находок нет, тесты этим чтением не гонялись. Условие — прогон с базой на этой вершине (ниже).

## Прогоны

Всё — 2026-12-16, pytest на своих Postgres 16 и Redis, один процесс, без мутаций.

- Свои файлы на `47062290`: 75 тестов зелёные, файлов 5 из 5.
- Соседние — ревизии, модели, аудиты, маршруты, настройки, сторож Ч3.4: 1372 из 1373 зелёные, файлов 54 из 54; красный один и не от этой поставки — A966.
- Красное до кода, `65325a6c`, те же свои файлы: сбор кончился ошибкой у 4 файлов из 5 — модулей поставки ещё нет.
- Без базы, до стыка с Ч3.4 (`decfe71e`; после него в коде сервиса другой только `api/app.py`): 215 тестов зелёные; цена проверки ввода — на прежнем коде
  красная, на новом 5 из 5.
- `mypy src`, `ruff check` и `ruff format` — чисто на `ca9f481b`; после него до `47062290` — два коммита, в них только файлы тестов: счёт видов отказа, адрес Redis и примеры создания без сторожа Ч3.4.

## План → тест

Таблица «пример → критерий → тест» — в `tasks.md`; примеры A971–A977 и A979–A981, все с тестами.

| Обещано спекой | Где держится |
|---|---|
| Создание у трёх ролей, карточка в ответе, звонок после фиксации (К1, К8) | `test_api_audits_create.py`, `test_audits_create_launch.py` |
| Ключ запроса: повтор, чужое тело, сутки, уборка (К2, К3) | `test_request_keys.py`, `test_audits_create_launch.py` |
| Два запроса разом под замком (К3, К7) | `test_audits_create_launch.py`, `test_api_audits_create.py` |
| Причины разом теми же словами, что у создания (К4) | `test_audits_launch.py` |
| Параметры обхода по роли (К5) | `test_audits_launch.py`, `test_api_audits_create.py` |
| Набор — своими словами, версия судится ещё раз под замком (К6) | `test_audits_launch.py` |
| Сбои записи и фиксации, занятый замок, недоступный Redis (К8, К9) | `test_api_audits_create.py`, `test_audits_create_launch.py` |
| Цена проверки ввода (находка чтения риска) | `test_audits_cost.py` |
| Договор отказов у сервиса и клиента | `contracts/api-refusals.json`, `contract.test.ts` |
| Вход, создание и повтор через web | `scripts/stack_oracle_audits.py`; проба — `test_oracle_audits_probe.py` |

## Стык с Ч3.4

Поставка сведена со сторожем зависших аудитов. Остановка приложения — сторож, клиенты Redis, движок;
сбой закрытия одного не отменяет остальных (`test_api_app.py`, A981 и соседний пример входа). Шаг
оракула судит предел очереди по правилу Ч3.4: он следует за живыми копиями воркера. Звонок, который
не ушёл, за создание повторит сторож. В примере A1817 `alembic check` стоит на голове: на ревизии ниже
головы alembic отвечает отказом.

## Ревью рисковых мест

- **Безопасность** (`auth`, `password`, `secret`). Маршрут стоит под `Security(working_user)`: без
  пропуска — 403 `signed-out`, с временным паролем — `change-password`, создания нет. Автор — из
  пропуска (`visitor.actor.user_id`), в теле его нет: `CreateBody` лишнее поле не берёт. «Без robots.txt»
  и предел страниц судит сервер, `rules.can_crawl` по роли вошедшего (A977), форма их только прячет.
  Ключ и отпечаток — не секреты, тела запроса в базе и журнале нет. Имени ключа настроек, адреса и
  пароля Redis нет ни в ответе, ни в журнале (A981 и тест ненайденного ключа настроек).
- **Транзакция БД** (`commit`, `rollback`). Аудит, строка журнала «— → в очереди» и строка ключа пишутся
  одной транзакцией `create_audit`: сбой до фиксации не оставляет ничего, ключ свободен (A980). Чтения
  до создания — своей короткой транзакцией, `launch` закрывает её в `finally` до проверки полей. Исход
  фиксации неизвестен — 500, и повтор тем же ключом сверяет его по базе. Второй раз ключ сверяется под
  замком `AUDIT_START` (A973). Вставка ключа берёт у `users` и `audits` только `FOR KEY SHARE`.
- **Производительность** (`json.dumps`, `json.loads`). Цену ввода судило чтение риска: метка домена из
  4000 разных знаков считалась 2,7 с в цикле событий единственного процесса api. Теперь метка длиннее 63
  знаков и адрес страницы длиннее 4096 отказаны до разбора, а `field_reasons` и `check_params` идут в
  потоке (`asyncio.to_thread`). Осталось линейное: тело в 1 МБ годных страниц — около 2,7 с в потоке.
  `fingerprint` сериализует тело не больше 1 МБ — предел слоя входа; `json.loads` — только в тестах.
- **Интеграция** (`httpx`, `urllib`). Внешних вызовов в коде сервиса нет. `httpx` — клиент тестов,
  `urllib` — проба оракула: ходит в web по сети стека. Redis — свой: `ring_client` без повторов, срок 2 с
  на соединение и на ответ, поэтому недоступная очередь держит ответ не дольше этих сроков.
- **Деньги**: риска нет, потому что слово «цена» здесь — время проверки ввода (`test_audits_cost.py`) и
  цена решений; денег поставка не касается.
- **Новые модули** — `audit_create`, `launch`, `request_keys` и ревизия `0027_request_keys`. Главный
  риск — второй аудит после обрыва: его держат сверка ключа до проверок и под замком, уникальность
  «учётка, ключ» в базе и прежнее правило «такой же аудит».

## Исполнение рисковых путей

`runtime_paths` в STATUS — `backend/migrations/versions/`.

- `backend/migrations/versions/` — ревизия `0027`: вверх, вниз с живыми ключами и снова вверх,
  `alembic` подпроцессом на Postgres 16 (`test_request_keys.py`), `pytest tests/test_request_keys.py`, at=2026-12-16 (11:21Z). Под ролью migrate —
  джоба `stack`.

## Не прогнано

- Порчи: новый код судят доли mutmut и Stryker в CI, на машине их не было.
- Оракул стека через web — джоба `stack`. Проба `oracle_audits_probe.py` прогнана у живого api
  (`test_oracle_audits_probe.py`), без web и воркера.
- Полного pytest на машине не было: названы файлы поставки и соседние, остальное судит CI.

## Известные красные

Один, и не от этой поставки: `test_status_writes.py`, A966. Страж записи статуса нашёл развёртку в
`audits/returns.py:104` (Ч3.4), а в его списке `SPREADS` этого места нет. На основе `d63877b` без поставки
ответ стража тот же (проба 2026-12-16T11:29Z). Статуса среди этих колонок нет; правка — три строки
теста, она у ведущей.

## Откуда взято

Строки дайджеста без примера — 47. «Спека» — ожидание из `spec.md`; «устройство» — выбрано под
реализацию, спека его не задаёт.

| Тест | Строк | Ожидание | Откуда взято |
|---|---|---|---|
| `test_api_app.py`, закрытие клиента звонка | 1 | соединений было два — звонка и сторожа, после остановки — ни одного | правило A37: соединения не живут до конца процесса |
| `test_api_limits.py`, A58 | 1 | видов отказа 18 | счёт `contract.KINDS`: два вида — отсюда, один — Ч3.11; набор видов тот же тест сверяет с образцами договора |
| `test_api_audits_create.py`, помощник причин | 2 | 400 `audit-refused`, `detail` — причины через «; » | спека, «Договор», строка «причины отказа» |
| `test_api_audits_create.py`, помощник 422 | 1 | 422 `invalid` | спека, «Договор» |
| `test_api_audits_create.py`, схема тела | 4 | место и код у незнакомого поля, края `set_id`, тела не объектом; поля схемы — поля ввода и `set_id` | спека, «Договор» и К1; коды — pydantic |
| `test_api_audits_create.py`, отпечаток | 3 | порядок ключей не важен, разный смысл — разный отпечаток, длина 64 | спека, «Договор»: sha256 канонического JSON; одиночный суррогат — устройство |
| `test_api_audits_create.py`, ключ настроек не задан | 2 | 500 `internal` без имени ключа | спека, К9 |
| `test_api_audits_create.py`, доступ | 3 | `signed-out`, `change-password`, аудитов ноль | спека, К1: маршрут под `working_user`; A656 |
| `test_api_routes.py`, A52 | 2 | в `dev` маршрутов 35, запросов 76; в `prod` — 32 и 64 | счёт `create_app()`: у основы на один маршрут и два запроса меньше |
| `test_audits_cost.py`, метка домена | 3 | отказ до punycode; имя со сложенными знаками — годно | устройство: правка по чтению риска, предел 63 — DNS |
| `test_audits_cost.py`, адрес страницы | 3 | 4096 — годен, 4097 — «длиннее», управляющий знак судится раньше длины | устройство: предел до разбора, `decisions.md` |
| `test_audits_cost.py`, поток | 1 | обе проверки полей идут не в потоке цикла событий и после отката чтений | устройство: `decisions.md` |
| `test_audits_create_launch.py` и `test_audits_launch.py`, транзакция | 2 | после исхода транзакции нет | договор `launch` и `create_audit`: сессия без транзакции до и после |
| `test_audits_launch.py`, годный ввод | 1 | причин нет у трёх ролей | спека, К4 и К5 |
| `test_audits_launch.py`, слова причин | 3 | те же слова, что у `check_params`, поле — то же | спека, К4; равенство словам создания — устройство |
| `test_audits_launch.py`, пара страны и языка | 3 | страна судится и без языка, язык — только при годной стране | устройство: причина говорит о том поле, которое можно поправить |
| `test_audits_launch.py`, негодная настройка пар | 2 | причина без поля, в конце | устройство: поправит Админ, а не создающий |
| `test_audits_launch.py`, текст отказа | 1 | причины через «; » | спека, «Договор» |
| `test_oracle_audits_probe.py` | 3 | секретов в ответе пробы нет; «воркер не взял» — словом; предел очереди — до N или `null` | устройство пробы оракула; предел — правило Ч3.4 |
| `test_request_keys.py`, ограничения | 2 | чужая учётка — можно, остальное — отказ по имени ограничения | спека, К2 |
| `test_request_keys.py`, откат | 2 | вниз с живыми ключами и вверх, аудиты целы | спека, «Откат» |
| `test_stack_oracle_audits.py` | 2 | строка удачи шага; при пределе меньше N и `null` шаг зелёный | устройство оракула; предел — правило Ч3.4 |

## Assertion digest (ревью ожиданий, не кода)

База: `d63877b` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **138**, из них без ссылки на пример спеки:
**47**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert (pong, before, after) == (True, 2, 0)
-	assert (response.status_code, body["kind"], body["retry"]) == (400, "audit-refused", False)
-	assert body["detail"] == "; ".join(reason["text"] for reason in body["reasons"])
-	assert (response.status_code, response.json()["kind"]) == (422, "invalid")
A971	assert (made.status_code, made.headers["cache-control"]) == (201, "no-store")
A971	assert card == read.json()
A971	assert (card["id"], card["status"], card["domain"], card["place"]) == (
A971	assert card["set"] == {"id": site.set_id, "name": NAME, "version": 1}
A971	assert (card["queries"], card["logs_ai_bots"], card["page_limit"]) == (
A971	assert await fetch(JOURNAL) == [(1, None, "queued", user)]
A971	assert await fetch(KEYS) == [(user, K1, 1)]
A971	assert rings() - before == 1
A972	assert (reply.status_code, reply.json()) == (201, first.json())
A972	assert wrong(reused) == [{"loc": ["header", HEADER], "type": "key_reused"}]
A972	assert (await count(), len(await fetch(KEYS)), rings() - before) == (1, 1, 0)
A972	assert (await site.post("m", country="PL")).json()["id"] == 2
A972	assert wrong(await site.post("u", key)) == [{"loc": ["header", HEADER], "type": kind}]
A972	assert await count() == 0
-	assert wrong(await site.post("u", **changes)) == [{"loc": loc, "type": kind}]
-	assert wrong(listed)[0]["loc"] == ["body"]
-	assert wrong(bare) == [{"loc": ["body", "set_id"], "type": "missing"}]
-	assert list(audit_create.CreateBody.model_fields) == [*params.KEYS, "set_id"]
-	assert print_of({"a": 1, "b": [2]}) == print_of({"b": [2], "a": 1})
-	assert len({print_of(text) for text in texts}) == len(texts)
-	assert all(len(print_of(text)) == 64 for text in texts)
A973	assert await dbtools.lock_waiters(locks.AUDIT_START, at_least=2) == 2
A973	assert sorted(reply.status_code for reply in replies) == codes
A973	assert len(numbers) == 1
A973	assert await count() == 2
A974	assert (await site.post("u")).status_code == 409
A974	assert (again.status_code, again.json()["id"] != 1, await count()) == (201, True, 2)
A975	assert told(refused) == [
A975	assert (await count(), await fetch(KEYS)) == (0, [])
A975	assert authtools.refused(await site.post("u", domain=None, mode="fast"), "audit-refused") == []
A976	assert [told(reply) for reply in found] == [
A976	assert await count() == 0
A977	assert told(await site.post("u", ignore_robots=True)) == [robots]
A977	assert told(await site.post("u", page_limit=crawl["page_limit"])) == [limit]
A977	assert told(await site.post("u", domain="", **crawl)) == [domain, limit, robots]
A977	assert (reply.status_code, reply.json()["ignore_robots"]) == (201, True)
A977	assert reply.json()["page_limit"] == crawl["page_limit"]
A977	assert form.json()["crawl"] is True
A979	assert authtools.refused(await site.post("m", K2), "same-audit") == []
A979	assert paused["detail"] == said
A979	assert paused["audit"] == {"id": 1, "status": "paused", "domain": "example.org"}
A979	assert len(await fetch(KEYS)) == 1
A980	assert authtools.refused(failed, "internal") == []
A980	assert (await count(), await fetch(KEYS)) == (0, [])
A980	assert (await site.post("u")).status_code == 201
A980	assert authtools.refused(lost, "internal") == []
A980	assert (again.status_code, again.json()["country"], await count()) == (201, "PL", 2)
A980	assert authtools.refused(busy, "busy") == []
A980	assert (await count(), await fetch(KEYS)) == (0, [])
-	assert authtools.refused(failed, "internal") == []
-	assert "AUDIT_PAGE_LIMITS" not in failed.text
A981	assert (made.status_code, made.json()["status"]) == (201, "queued")
A981	assert said == ["звонок не ушёл: аудит № 1 ждёт следующего события"]
A981	assert mark not in err and "127.0.0.1:1" not in err
-	assert authtools.refused(out, "signed-out") == []
-	assert authtools.refused(await site.post("n"), "change-password") == []
-	assert await count() == 0
-	assert (len(contract.KINDS), set(contract.KINDS)) == (18, ids)
-	assert (dev.findings, dev.routes, dev.requests) == ([], 35, 76)
-	assert (prod.findings, prod.routes, prod.requests) == ([], 32, 64)
-	assert str(refused.value) == "метка длиннее 63 знаков — поправьте домен"
-	assert page_path(f"https://{host}/", None) is PageRefusal.UNPARSED
-	assert folded.canon == normalize_domain("é" * 40 + ".example").canon
-	assert page_path(edge, "site.example") == "/a"
-	assert page_path(edge + "f", "site.example") is PageRefusal.TOO_LONG
-	assert page_path(edge + "f\n", "site.example") is PageRefusal.CONTROL
-	assert seen == [("причины", False, False), ("создание", False, False)]
-	assert not session.in_transaction()
A971	assert (done, done.ring) == ((1, "queued", CREATED.format(1), True, False), True)
A971	assert await fetch(KEYS) == [(mine.user_id, KEY, F1, 1)]
A971	assert (bare.number, bare.written, bare.replay) == (2, True, False)
A971	assert await fetch(JOURNAL) == [(1, None, "queued", mine.user_id), (2, None, "queued", None)]
A971	assert len(await fetch(KEYS)) == 1
A972	assert (again, again.ring) == ((1, "done", words, False, True), False)
A972	assert (await count(), len(await fetch(KEYS))) == (1, 1)
A973	assert await dbtools.lock_waiters(locks.AUDIT_START, at_least=2) == 2
A973	assert [outcome.number for outcome in done] == [1, 1]
A973	assert sorted((o.written, o.replay) for o in done) == [(False, key == KEY), (True, False)]
A973	assert (await count(), len(await fetch(KEYS))) == (1, 1)
A980	assert (await count(), await fetch(KEYS), await fetch(JOURNAL)) == (0, [], [])
A980	assert (await run(committed, v1, mine)).written
A980	assert (again.number, again.replay, await count()) == (1, True, 1)
A980	assert (await count(), await fetch(KEYS)) == (0, [])
A976	assert not isinstance(refused.value, create.AuditSetError)
-	assert [said(role, **extra) for role in Role for extra in ({}, filled)] == [[]] * 6
A975	assert [reason.field for reason in found] == list(params.KEYS) == list(BAD)
-	assert said(**{field: BAD[field]}) == [(field, str(refused.value))]
A975	assert said(**bad, priority_pages=pages) == [domain]
A975	assert said(**bad, priority_pages=[*pages, "https://two.example/x"]) == [
A975	assert said(**bad, priority_pages=["https://a.example/", "https://a.example:81/"])[1] == port
A975	assert foreign == [("priority_pages", text)]
-	assert [text for _, text in found] == words, given
-	assert [field for field, _ in found] == [fields.get(text) for text in words]
-	assert said(language="", country="DE") == [language, ("country", params.NO_COUNTRY)]
-	assert said(language="", country="UA") == [language]
-	assert said(language="xx", country="") == [("country", params.COUNTRY)]
-	assert said(pairs=None) == [(None, BAD_LOCALES)]
-	assert said(pairs=[], mode="fast") == [("mode", params.MODE), (None, params.NO_LOCALES)]
A977	assert said(ignore_robots=True) == [robots]
A977	assert said(page_limit=OTHER_LIMIT) == [limit]
A977	assert [field for field, _ in said(**crawl, domain="")] == [
A977	assert said(**crawl) == [limit, robots]
A977	assert [said(role, **crawl) for role in (Role.manager, Role.admin)] == [[], []]
A977	assert said(page_limit=OTHER_LIMIT + 1) == wrong
-	assert (str(refused), refused.reasons) == ("раз; два", reasons)
-	assert not session.in_transaction()
A976	assert await go(committed, archived, request) == [("set_id", not_now.format(OTHER))]
A976	assert await go(committed, draft, request) == [("set_id", not_now.format("Набор В"))]
A976	assert await go(committed, 999, request, mode="fast") == [
A976	assert (await go(committed, set_id, request)).written
A976	assert await fetch("SELECT check_set_version_id FROM audits") == [(v2,)]
A976	assert gone == [("set_id", words)]
A976	assert [field for field, _ in two] == ["set_id", "set_id"]
A976	assert "ghost" in two[0][1]
A976	assert [field for field, _ in await go(committed, builtin, request)] == [None]
A976	assert await count() == 0
A972	assert (first.written, again.number, again.replay) == (True, first.number, True)
-	assert len(secrets) == 2 and not any(secret in str(found) for secret in secrets)
A971	assert found == {"audit": found["audit"]} | step.wanted(found["audit"], step.at_once(found))
A971	assert (found["audit"], await count()) == (1, 1)
-	assert found == {"audit": 1} | step.wanted(1, step.at_once(found)) | {"taken": False}
-	assert step.at_once({"limit": shown}) == expected
-	assert refused == {name: name.split(" ")[0] for name in cases}
-	assert await refused_by(("request_keys", good | {"user_id": manager})) is None
A972	assert await fetch(ROWS) == [(mine.user_id, KEY, ROUTE, F1, 2)]
A972	assert seen == [2, None, None]
A972	assert str(refused.value) == "ключ запроса занят другим запросом — повторите с новым ключом"
A974	assert await within(committed, lambda s: request_keys.seen(s, mine)) == number
A974	assert await within(committed, lambda s: request_keys.seen(s, other)) is None
A974	assert await fetch(ROWS) == [
-	assert (check.returncode, down.returncode, again.returncode) == (0, 0, 0)
-	assert (gone, audits, rows) == (True, [(1,), (2,)], [])
-	assert said == "аудит № 7: вход 200, создание и повтор 201, воркер взял; список, карточка 200"
-	assert step(json.dumps(GOOD | {"limit": limit})).startswith("аудит № 7: ")
```

Примеры спеки (`delivery/active/spec.md`): A971 A972 A973 A974 A975 A976 A977 A979 A980 A981.

Привязаны к примерам: **A971 A972 A973 A974 A975 A976 A977 A979 A980 A981**. Остальные 47 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 47

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base d63877b -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 40 code (+6 outside breakers §3.4) / +1997/-215 (net +1782) |
| commits | 10 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 — после вершины проверки код не менялся |
| harness_hardened | yes — backend/tests/test_api_audits_create.py (новый оракул), backend/tests/test_audits_cost.py (новый оракул), backend/tests/test_audits_create_launch.py (новый оракул), backend/tests/test_audits_launch.py (новый оракул) |
| implement_retries | 1 — цена проверки ввода: чтение риска, красный тест `test_audits_cost.py`, затем правка. Задуманные красные не в счёте |
| verify_fails_before_green | 2 — чтение риска: метка домена из 4000 знаков держала цикл событий 2,7 с; полный набор в CI на верхе стопки: счёт видов отказа (A58) и адрес с меткой пароля (A122) |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Сдача

Сдача 2026-12-16 — исполнитель. Основа — `d63877b`; вердикт, READY и файлы подписи необратимого ставит
ведущая своим коммитом поверх.

- Перенос `delivery/active/` → `delivery/archive/2026-12-16-ch3-09v1-create/` одним коммитом, `.gitkeep` остался; урок —
  L566 в `archive/INDEX.md` (номер — от ведущей).
- Коммит сдачи код не меняет.
- Номер ревизии — 0027 от головы этой основы. Чужая ревизия раньше — сдвигается эта: файл,
  `down_revision`, ревизии-пробы, `dbtools.HEAD`, `BELOW` в `test_request_keys.py`, README.
- Гейт на коммите исполнителя: 2 ошибки до подписей: READY и подпись необратимого, обе ставит ведущая; предупреждение — активной поставки больше нет.
- Порядок: после Ч3.4 и Ч3.11; Ч3.5б и Ч3.9в2 — после этой.
- Слова отказа на экране — по слову владельца 2026-12-16T11:01:13Z: «слова экранов — по советам
  ведущей»; живут константами `audits/params.py` и `audits/address.py`.
- Наблюдение §13.1 — до 2026-12-24, сигнал — `observe_signal` в STATUS.
- Убрано: сценарии прогонов и черновики в репозиторий не входят; свои контейнеры сняты с томами. Ветки и
  копии поставки снимаю после слияния.
