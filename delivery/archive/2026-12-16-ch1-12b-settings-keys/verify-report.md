# Verify report — Ч1.12б «Настройки и ключи по HTTP, смена мастер-ключа»

**Date:** 2026-12-16
**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI и
одно чтение рискованной части, его сделала третья проверяющая.
**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-16T08:42:30Z) — дайджест ниже: 270 и 38
**CI run:** номер запроса и прогона — в описании запроса.
**Commit:** поверх ночной цепочки `2fc6e6a`: открытие `6e45986`, красные тесты `1c6cd1b`, код
`c462012`, тексты `816957e`, памятки README `477418e`, `f6680b4`, `02ab080`, «Правило оценки»
`b9b5b5e` и `8a40418`, сравнение значений `13c6a15`, уроки `f195466`, `e71cf2d`, `efb664f`, `053a369`,
подпись спеки `32d4ac6`, ревизия на новой основе `7eb9496`, тесты на выжившие порчи `6cc07be`;
сдача — коммит поверх. База меры — `2fc6e6a`.

Ветка переносилась дважды. До вечера 2026-12-15 она стояла на сдаче Ч2.3 `23d67c3` (вершины `bd66ed6`,
`0feac75`), затем на вечерней очереди `5a02734` (`1fc13cd`, `ca45757`, `2007c47`), теперь — на ночной
цепочке. Прогоны ниже названы вершинами, на которых шли. Код сервиса на `2007c47` и `6cc07be` один:
перенос сменил импорты `api/app.py`, номер ревизии и числа маршрутов A52 и A1883 — 34 и 74 в `dev`,
31 и 62 в `prod`.

Состав: семь маршрутов — чтение и правка трёх настроек, чтение, запись и снятие ключей; журнал пяти
новых действий; команда `python -m ai_geo_audit.ops.settings` (`set`, `rekey`); памятки README.
Примеры A1860–A1884, A1933, A1934 и A23. Новых зависимостей, таблиц и колонок нет; ревизия — пять
слов в перечне журнала. Подпись спеки v0.1.4 — ведущая, 2026-12-15T14:11:22Z; v0.1.5 — она же,
2026-12-15T17:46:17Z.

## Тесты

- Свои файлы поставки, 14: 237 из 238 — 2026-12-15T14:56:45Z → 14:59:20Z; оставшийся,
  `test_ops_settings.py`, после правки ожидания — 18 из 18, 15:26Z. Ожидание было неверным: команда и
  api в тесте — один процесс, и в потоке ошибок лежала строка доступа api; тест читает код и вывод.
- Первый прогон тех же файлов, 14:53:59Z → 14:56:06Z: 53 красных из 238 — `DISTINCT ON` через
  `select().distinct(поле)` в этой SQLAlchemy устарел, предупреждение у тестов — ошибка; чтение
  последних правок переписано на `max(id)` по предмету.
- Широкий набор — 82 файла из 82: 2402 passed за 394 с, 2026-12-15T16:40:12Z → 16:46:54Z, на
  `bd66ed6`. После него до слияния main менялась только памятка README.
- На вечерней очереди с «Правилом оценки», `1fc13cd`: 107 файлов из 107, 2873 passed, 2 failed за
  551 с, 2026-12-15T17:30:53Z → 17:40:13Z. Оба красных — повтор того же правила писал новую версию:
  «то же значение» сверялось JSON-текстом, а jsonb переставляет ключи объекта. Правка — `13c6a15`.
- Повтор 16 задетых файлов на `ca45757`: 16 из 16, 393 passed за 101 с, 2026-12-15T17:42:00Z →
  17:43:45Z. Остальные 91 файл после этой правки не повторялись: зелёными были на `1fc13cd`.
- Порчи функций риска, 916 в три полосы на `2007c47`, 2026-12-15T18:40:09Z → 19:18:12Z: проверено
  829, убито 771, выжило 58, сломанных и зависших нет. Перешифровка и маршрут настроек — 225 из 225
  убиты; проверка пароля — 37 выживших из 184. Ошибок в коде порчи не показали. Равнозначных 15:
  регистр слов SQL и имени заголовка, `None` вместо движка процесса (берётся он же), пояс у времени,
  которое asyncpg переводит сам, `synchronize_session`. На остальные 43 — тесты коммита `6cc07be`.
- Не проверены на маке 87 порч: запись настройки — 58, правка настроек — 26, команда — 3. Их, тесты
  `6cc07be` и весь набор на новой основе первым судит CI запроса: с базой на маке тесты `6cc07be` до
  сдачи не запускались.

Контейнеры Postgres и Redis свои, на 127.0.0.1, по слоту центра; тома до и после равны.

## Исполнение рисковых путей

- `backend/src/ai_geo_audit/api/` — api и две копии worker процессами, своя база: Админ вошёл, сменил
  разовый пароль, вписал три ключа — 200; чтение ключей без нужной строки файла — 200 и `readable`
  `false`. at=2026-12-15T15:27:29Z.
- `backend/src/ai_geo_audit/ops/` — та же проба: `set audits_parallel` — «2 → 4; версия 1»; `rekey` —
  «перешифровано 3, не открылись 0», повтор — «перешифровано 0». Без прежней строки файла открываются
  все. Не перезапущенный api вписал ключ прежней строкой — повторный `rekey` его нашёл:
  «перешифровано 1». Прежняя строка потеряна — код 4, не открывшиеся названы. Значений в выводе
  команд, логах процессов и журнале действий нет; строк ERROR — 0.
- Проверка файла до перезапуска (шаг 2 памятки): в `APP_ENV=dev` описку `config_check` не заметил —
  в разработке файл мастер-ключа не обязателен. В режиме боя — код 1 с номером строки, у api и у
  worker, описка в первой или второй строке; годный файл из двух строк — код 0. 15:28Z.
- `backend/migrations/versions/` — вверх, вниз и отказ вниз при записи о ключе: A1876.
- `docker compose restart` и заменённый файл секрета — один контейнер со своим файлом compose,
  16:40:07Z: файл заменён новым — без `restart` контейнер его не читает вовсе, после `restart` видит
  новую строку; контейнер тот же. Проба шла на маке, на сервере не проверено.

## Product oracles

- [x] A23: скан диффа от `2fc6e6a` и сообщений коммитов — совпадений 0
- [ ] eval-smoke — `eval-smoke.md`: живой шаг и скан сделаны, тесты в CI — на запросе

## Сверка с ТЗ (п. 12)

- **Исполняет Ч1.12б:** Руководитель и Админ меняют число аудитов разом, список стран и языков
  и правило оценки (К1); Админ вписывает, меняет и снимает ключи сервисов без доступа к коду (К2);
  «Пауза для Юзеров» общим путём не меняется (К3); рядом с числом аудитов — сколько копий worker
  задано (К4).
- **Сверх ТЗ:** К5–К15 — знак правки, починка негодного, пароль ещё раз, журнал с автором, предел
  правок, смена мастер-ключа, команда на сервере, образцы ответов.
- **Меньше ТЗ нет:** экран — Ч1.13, он берёт `contracts/api-settings.json`.

## Ревью рисковых мест

Чтение риска третьей на `bd66ed6`, 2026-12-15T16:45Z: «да» по коду, одна правка памятки README.
Шаг 3 просил увидеть только «не открылись 0» и не замечал, что перешифровки не было: новая строка
вписана второй — и после снятия прежней не открылся бы ни один ключ. Внесено в `0feac75`;
там же, 16:48Z, — «да» и ещё две фразы памятки: `false` на шаге 5 и ноль на повторе после кода 4. Сверка
разницы на `ca45757`, 2026-12-15T17:47Z: «да» по коду, находок нет. Её проба правила оценки: 21
негодное тело — 400 или 422 без записи, повтор правила в шести порядках ключей — без записи 18 из
18; `BEFORE` ревизии полон, 25 действий; пять остальных файлов риска с `0feac75` не менялись. Номер
ревизии и её прежний перечень на основе слияния сверяет сборка: перечень обязан быть равен
`access.models.JournalAction`, на `2fc6e6a` он равен.

- **безопасность** — опасна значением ключа наружу, сменой ключа чужими руками и подбором пароля.
  Держат: в схемах `api/keys.py` значение и пароль — `SecretStr`, в ответе — подсказка и отпечаток,
  в журнале — отпечатки (A1868, A1878). Пароль вошедшего — до записи (`password_check.confirm`), окна
  и счёт неудач одни со сменой пароля (A1871). Под замком учётка читается из базы заново
  (`password_check.hold`): сброшенная, закрытая или лишённая права ключа не меняет (A1871). Негодное
  значение и чужое имя отвечают до пароля (A1870). `ops/settings.py` о сбое пишет тип без текста.
- **потеря данных** — опасна перешифровка: испорченный ключ не восстановить. Держат: `changes.rekey`
  — одна фиксация, строка меняется только после расшифровки; не открылась — не тронута и названа,
  код 4 (A1880); повтор ничего не портит (A1879); запись ключа разом с `rekey` не теряется (A1881).
- **транзакция БД** — опасна встречными замками и правкой поверх чужой. Держат: порядок один —
  `SETTINGS`, затем строка учётки; предел ожидания 5 с на всю транзакцию — `busy` (A1863, A1881 и
  тест строки учётки без номера); знак сверяется под замком (A1863, A1872); запись журнала — в той же
  транзакции, без неё правки нет (A1875).
- **производительность** — риска нет, потому что правки редкие, их не больше 60 в час на учётку;
  `rekey` держит замок на время перешифровки шести строк.
- **интеграция** — риска нет, потому что наружу поставка не ходит; фронт берёт образцы файлом
  договора (A1884).
- **новый модуль** — `access/password_check.py` (вынос из `password_change.py`), `settings/changes.py`,
  `api/settings.py`, `api/keys.py`, `ops/settings.py`.
- **деньги** — платных вызовов дифф не делает; число аудитов разом, от которого зависит расход,
  ограничено реестром и `AUDIT_PARALLEL_MAX`.
- **цепочка гейтов** — риска нет, потому что `scripts/lint/` и `.pre-commit-config.yaml` дифф не
  меняет.

## Чего защита не ловит

- У веса в правиле оценки нет верхнего предела (Ч5.1б): целое больше 2^53 браузер округлит, и форма
  запишет другой вес. Нашла третья; счёт такой вес выдерживает. Предел поставит
  Ч5.1в, до экрана настроек.
- Новое правило оценки меняет оценку и у готовых аудитов: своей версии правила у аудита нет, сводка
  читает нынешнее (решение Ч5.1б). Версию правила за аудитом закрепит Ч5.1в — до первых боевых аудитов;
  статусы проверок от правила не зависят.
- Верен ли сам ключ: сервис его не спрашивают, неверный виден на первом вызове. Памятка велит
  проверить подсказку и вызовы до отзыва прежнего.
- Ключ, записанный процессом со старым файлом после повторного `rekey`: ловит ещё один `rekey` и
  чтение состояния на шаге 5.
- Число аудитов больше числа копий worker записывается: разом пойдёт столько, сколько копий; `copies`
  в ответе это показывает.

## Assertion digest (ревью ожиданий, не кода)

База: `2fc6e6a` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **270**, из них без ссылки на пример спеки:
**38**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert response.status_code == 200, response.text
-	assert response.status_code == 200, response.text
-	assert written.state.fingerprint is not None
-	assert str(wrong.value) == "подтверждение паролем: пароль не принят"
-	assert lines(caplog, logging.WARNING) == [f"подтверждение паролем: предел попыток — {said}"]
-	assert len(quick) == 2
-	assert (lines(caplog, logging.ERROR), checks) == ([line], [])
-	assert verified == user.password_hash
-	assert lines(caplog, logging.WARNING) == [f"подтверждение паролем: {said}"]
-	assert [r.__dict__["user_id"] for r in broken] == [user.id]
-	assert str(gone.value) == SIGNED_OUT
-	assert held is not None
-	assert str(stale.value) == SIGNED_OUT
-	assert found == {"FOR KEY SHARE": "прошло", "FOR NO KEY UPDATE": "55P03"}
A1868	assert (response.status_code, set(response.json())) == (200, {"items"})
A1868	assert response.headers["cache-control"] == "no-store"
A1868	assert [(item["name"], item["word"]) for item in response.json()["items"]] == WORDS
A1868	assert items.pop("openai") == {"name": "openai", "word": "OpenAI", **opened, **stamp}
A1868	assert items.pop("pagespeed") == named | closed | stamp
A1868	assert items == {name: {"name": name, "word": words[name], **NOT_SET} for name in items}
A1868	assert [part for part in (long, other, *secret) if part in response.text] == []
A1869	assert (made.status_code, set(body)) == (200, {"key", "outcome", "written"})
A1869	assert (body["outcome"], body["written"]) == ("задан", True)
A1869	assert (key["name"], key["word"], key["is_set"], key["readable"]) == (
A1869	assert (key["hint"], key["changed_by"]) == (first[-4:], "a@example.test")
A1869	assert key == await api.key()
A1869	assert await resolved(committed) == first
A1869	assert (again.status_code, again.json()) == (
A1869	assert await key_rows() == rows
A1869	assert (replaced.json()["outcome"], replaced.json()["written"]) == ("задан", True)
A1869	assert replaced.json()["key"]["fingerprint"] != key["fingerprint"]
A1869	assert await resolved(committed) == second
A1870	assert shaped(response, "rejected") == []
A1870	assert response.json()["reasons"] == [{"field": "value", "text": text}]
A1870	assert not value or value not in response.text
A1870	assert (entrytools.keys(), await journal(*ACTIONS), await key_rows()) == ([], [], {})
A1870	assert (await entrytools.row(api.people["a"].id))["failed_in_row"] == 0
A1870	assert len(over) == 1025
A1870	assert (long.status_code, long.json()["kind"]) == (422, "invalid")
A1870	assert long.json()["errors"] == [{"loc": ["body", "value"], "type": "too_long"}]
A1870	assert over[:40] not in long.text
A1870	assert [authtools.refused(response, "not-found") for response in absent] == [[], []]
A1870	assert (entrytools.keys(), await key_rows()) == ([], {})
A1872	assert [shaped(answer, "conflict") for answer in answers] == [[], [], [], []]
A1872	assert (await resolved(committed), await journal(*ACTIONS)) == (b, [])
A1872	assert waiting == 2
A1872	assert sorted(answer.status_code for answer in answers) == [200, 409]
A1872	assert await resolved(committed) == winner
A1872	assert (len(await key_rows()), len(await journal("key_set"))) == (1, 1)
A1873	assert (gone.status_code, gone.json()) == (
A1873	assert await resolved(committed) is None
A1873	assert again.json() == {"key": empty, "outcome": "не был задан", "written": False}
A1873	assert len(await journal("key_dropped")) == 1
A1871	assert (response.status_code, response.json()["kind"]) == (422, "invalid")
A1871	assert field(response.json(), "password", "password_wrong")
A1871	assert await journal() == [(mark, FAILED, mark, details)]
A1871	assert (await entrytools.row(api.people["a"].id))["failed_in_row"] == 1
A1871	assert await resolved(committed) == kept
A1871	assert response.status_code == 200, response.text
A1871	assert (window in before, window in after) == (True, False)
A1871	assert (await entrytools.row(user.id))["failed_in_row"] == 1
A1871	assert codes == [422] * 10 + [429]
A1871	assert authtools.refused(answer, "too-many-attempts") == []
A1871	assert 1 <= int(answer.headers["retry-after"]) <= 60
A1871	assert (len(checks), await resolved(committed)) == (10, None)
A1871	assert authtools.refused(response, "too-many-attempts") == []
A1871	assert len(quick) == 10
A1871	assert authtools.refused(response, "unavailable") == []
A1871	assert (checks, await resolved(committed), await journal()) == ([], kept, [])
A1871	assert field(response.json(), "password", "password_wrong")
A1871	assert (found["failed_in_row"], found["session_epoch"]) == (100, user.session_epoch + 1)
A1871	assert authtools.refused(gone, "signed-out") == []
A1871	assert outbox() == [alert]
A1871	assert authtools.refused(response, "internal") == []
A1871	assert (entrytools.keys(), checks) == ([], [])
-	assert authtools.refused(response, "signed-out") == []
-	assert await resolved(committed) is None
A1871	assert waiting == 1
A1871	assert authtools.refused(response, kind) == []
A1871	assert response.json()["detail"] == NO_KEYS
A1871	assert await resolved(committed) == kept
A1871	assert await journal("key_set", "key_dropped") == []
A1883	assert (dev.findings, dev.routes, dev.requests) == ([], 34, 74)
A1883	assert (prod.findings, prod.routes, prod.requests) == ([], 31, 62)
A1883	assert found == SETTINGS_AND_KEYS
-	assert shaped(response, "rejected") == []
A1933	assert response.status_code == 200
A1933	assert response.headers["cache-control"] == "no-store"
A1933	assert response.json() == {
A1861	assert (response.status_code, set(body), body["written"]) == (200, {"setting", "written"}, True)
A1861	assert before <= moment <= after
A1861	assert shown == {k: v for k, v in expected.items() if k != "changed_at"}
A1861	assert read == shown | {"changed_at": moment.strftime(MOMENT)}
A1861	assert await versions() == [("audits_parallel", 1, 5)]
A1861	assert (full.number, full.words) == (None, "слотов нет: в работе 3 из 3")
A1861	assert (await api.parallel(0, 5)).status_code == 200
A1861	assert done.number is not None
A1861	assert done == taken(done.number, 4, 5)
A1862	assert said(response) == [{"field": "value", "text": NEED}]
A1862	assert (await versions(), await journal("setting_changed")) == ([], [])
A1862	assert (response.status_code, response.json()["kind"]) == (422, "invalid")
A1862	assert [error["loc"] for error in response.json()["errors"]] == [["body", field]]
A1862	assert await versions() == []
A1863	assert [shaped(response, "conflict") for response in stale] == [[], []]
A1863	assert (same.status_code, same.json()["written"]) == (200, False)
A1863	assert same.json()["setting"] == (await api.settings())["audits_parallel"]
A1863	assert await versions() == [("audits_parallel", 1, 5)]
A1863	assert waiting == 2
A1863	assert sorted(answer.status_code for answer in answers) == [200, 409]
A1863	assert await versions() == [("audits_parallel", 1, 5), ("audits_parallel", 2, winner)]
A1863	assert len(await journal("setting_changed")) == 2
A1863	assert changes.LOCK_WAIT_SECONDS == 5
A1863	assert shaped(response, "busy") == []
A1863	assert await versions() == []
A1864	assert read["audits_parallel"] == DEFAULT_PARALLEL | nothing
A1864	assert read["audit_locales"] == DEFAULT_LOCALES
A1864	assert shaped(by_number, "conflict") == []
A1864	assert (repaired.status_code, repaired.json()["written"]) == (200, True)
A1864	assert (shown["value"], shown["version"], shown["problem"]) == (4, 3, None)
A1864	assert shaped(again, "conflict") == []
A1864	assert await journal("setting_changed") == [entry]
A1864	assert said(response) == [{"field": "value", "text": NEED}]
A1864	assert len(await versions()) == 1
A1865	assert response.status_code == 200, response.text
A1865	assert (shown["value"], shown["version"], shown["max_pairs"]) == (PAIRS, 1, 300)
A1865	assert (await api.settings())["audit_locales"] == shown
A1865	assert made[0] == created(1)
A1865	assert other[0] == "страна не из списка настроек — выберите страну из списка"
A1865	assert said(response) == [{"field": "value", "text": text}]
A1865	assert await versions() == []
A1865	assert (response.status_code, response.json()["kind"]) == (422, "invalid")
A1865	assert await versions() == []
A1865	assert (full.status_code, len(full.json()["setting"]["value"])) == (200, 300)
A1865	assert (empty.status_code, empty.json()["setting"]["value"]) == (200, [])
A1875	assert await journal(*ACTIONS[:4]) == [
A1875	assert response.status_code == 200, response.text
A1875	assert details == {"from": None, "to": 2, "added": [["DE", "de"]], "removed": []}
A1875	assert [authtools.refused(answer, "internal") for answer in answers] == [[], [], []]
A1875	assert left == ([], kept, [])
A1875	assert [shaped(answer, "unavailable") for answer in answers[:2]] == [[], []]
A1875	assert [answer.json()["retry"] for answer in answers[:2]] == [True, True]
-	assert [shaped(answer, "busy") for answer in answers] == [[], [], []]
-	assert left == ([], kept, [])
A1877	assert shaped(found[what], "too-many-changes") == [], what
A1877	assert 3495 <= int(found[what].headers["retry-after"]) <= 3500
A1877	assert found["wrong"].status_code == 422
A1877	assert [(answer.status_code, answer.json()["written"]) for answer in same] == [(200, False)] * 2
A1877	assert (await versions(), await resolved(committed)) == ([], kept)
A1877	assert len(await journal()) == before + 1
A1877	assert last.status_code == 200, last.text
A1877	assert shaped(over, "too-many-changes") == []
A1866	assert names
A1866	assert uncovered(names, writes, OWN_PATH) == []
A1866	assert uncovered(["audits_parallel", "quiet", "fresh"], [PARALLEL], own) == [
A1866	assert authtools.refused(response, "not-found") == []
A1866	assert set(await api.settings()) == {"audits_parallel", "audit_locales", "score_rule"}
A1866	assert await versions() == []
-	assert authtools.refused(response, kind) == []
-	assert response.json()["detail"] == words
A1867	assert passed == (who in {"a", "m", "us"})
A1867	assert len(await versions()) == (1 if passed and route != "read" else 0)
A1874	assert passed == (who in {"a", "uk"})
A1874	assert await resolved(committed) == VALUE
A1874	assert await resolved(committed, "gemini") is None
A1874	assert (entrytools.keys(), await journal(*ACTIONS)) == ([], [])
A1933	assert (await api.settings())["score_rule"] == DEFAULT_RULE
A1933	assert (response.status_code, response.json()["written"]) == (200, True)
A1933	assert shown.pop("changed_at") is not None
A1933	assert shown == {k: v for k, v in expected.items() if k != "changed_at"}
A1933	assert (again.status_code, again.json()["written"]) == (200, False)
A1933	assert (await api.settings())["score_rule"] == response.json()["setting"]
A1933	assert await values.current(session, "score_rule") == values.Versioned(RULE_TWO, 1)
A1933	assert await journal("setting_changed") == [entry]
A1934	assert shaped(response, "rejected") == []
A1934	assert response.json()["reasons"] == [{"field": "value", "text": NEED}]
A1934	assert (await versions(), await journal("setting_changed")) == ([], [])
A1934	assert (response.status_code, response.json()["kind"]) == (422, "invalid")
A1934	assert [error["loc"] for error in response.json()["errors"]] == [["body", "value", *where]]
A1934	assert await versions() == []
A1934	assert shaped(stale, "conflict") == []
A1934	assert (read["value"], read["version"], read["levels"]) == (None, None, DEFAULT_RULE["levels"])
A1934	assert read["problem"].startswith("Правило оценки: в базе ")
A1934	assert (repaired.status_code, repaired.json()["written"]) == (200, True)
A1934	assert (shown["value"], shown["version"], shown["problem"]) == (RULE_ONE, 3, None)
A1934	assert (await journal("setting_changed"))[-1][3] == details
A1878	assert codes == [200, 200, 409, 422, 400, 422, 422, 422, 404, 500, 200, 200, 200, 200]
A1878	assert "подмена: журнал" in said
A1878	assert found == {"ответы": [], "журнал процесса": [], "журнал действий": []}
A1878	assert [c for c in ciphertexts if c in outside + said + entries] == []
A1878	assert [part for part in (value, password) if part in shown] == []
A1878	assert forms[0].value.get_secret_value() == value  # type: ignore[union-attr]
A1878	assert json.loads(forms[1].model_dump_json())["expected"] is None
A1883	assert {"settings", "keys"} <= asked(create_app())
-	assert oracle(app, EXCEPTIONS) == ["исключение лишнее: costs"]
-	assert locks.REGISTRY.get("settings") == locks.SETTINGS
-	assert list(locks.REGISTRY.values()).count(locks.SETTINGS) == 1
A1876	assert {what: run.stderr[-800:] for what, run in runs.items() if run.returncode} == {}
A1876	assert files.get(SETTINGS_REVISION) == f"{SETTINGS_REVISION}_settings_actions.py"
A1876	assert (head, found, below, head_again) == (dbtools.HEAD, [], BEFORE, dbtools.HEAD)
A1876	assert entries == dict.fromkeys(NEW_ACTIONS, ("ok", "")) | {"key_renamed": foreign}
A1876	assert before == (foreign, ("ok", ""))
A1876	assert down.returncode != 0
A1876	assert REFUSED in down.stderr, down.stderr[-1500:]
A1876	assert (head, kept) == (dbtools.HEAD, ["key_set"])
A1879	assert (first.returncode, first.stderr) == (0, "")
A1879	assert first.stdout == head + f"перешифровано 4, уже текущим 0, не открылись 0{NL}"
A1879	assert (second.returncode, second.stderr) == (0, "")
A1879	assert second.stdout == head + f"перешифровано 0, уже текущим 4, не открылись 0{NL}"
A1879	assert {row[0] for row in after.values()} == {current}
A1879	assert {name: row[2:4] for name, row in after.items()} == {
A1879	assert [name for name in FOUR if after[name][1] == before[name][1]] == []
A1879	assert await journal() == [("консоль", "keys_rekeyed", None, details)]
A1879	assert await key_rows() == after
A1879	assert await opened(committed) == dict.fromkeys(FOUR, True)
A1879	assert {name: await resolved(committed, name) for name in FOUR} == values
A1880	assert (code, err) == (4, "")
A1880	assert out.splitlines() == [
A1880	assert rows["gemini"] == lost["gemini"]
A1880	assert {name for name, row in rows.items() if row[0] == current} == {
A1880	assert [pair["name"] for pair in details["keys"]] == ["anthropic", "openai", "retired"]
A1880	assert (code, err) == (0, "")
A1880	assert out.splitlines() == [
A1880	assert (await key_rows(), await journal()) == (lost, [])
A1881	assert (one, two) == (1, 2)
A1881	assert (answer.status_code, code) == (200, 0)
A1881	assert "не открылись 0" in out
A1881	assert {row[0] for row in rows.values()} == {crypto.current_master_id()}
A1881	assert await resolved(committed) == fresh
A1881	assert kept == {name: value for name, value in values.items() if name != "openai"}
A1881	assert results == [(1, "", busy + NL)] * 2
A1881	assert (await key_rows(), await versions(), await journal()) == (before, [], [])
A1881	assert (await cli("rekey"))[0] == 0
A1881	assert code == 0
A1881	assert "перешифровано 1, уже текущим 3, не открылись 0" in out
A1881	assert await resolved(committed) == stale
A1882	assert results == [(0, said, ""), (0, f"{word}: без изменений; версия 1{NL}", "")]
A1882	assert await versions() == [("audit_locales", 1, PAIRS)]
A1882	assert await journal() == [("консоль", "setting_changed", "setting:audit_locales", details)]
A1882	assert (shown["value"], shown["changed_by"]) == (PAIRS, "консоль")
A1882	assert first == (0, f"{word}: 3 → 5; версия 1{NL}", "")
A1882	assert second == (0, f"{word}: было негодное → 4; версия 3{NL}", "")
A1882	assert steps == ["журналы", "крючки", "старт api"] * 2
A1882	assert details == [
A1882	assert first == (0, f"{word}: {was} → {now}; версия 1{NL}", "")
A1882	assert again == (0, f"{word}: без изменений; версия 1{NL}", "")
A1882	assert wrong == (3, "", f"{word} — {registry.RULE_NEED}{NL}")
A1882	assert await versions() == [("score_rule", 1, now)]
A1882	assert await journal() == [("консоль", "setting_changed", "setting:score_rule", details)]
A1882	assert await cli("set", name, given=given) == (3, "", text + NL)
A1882	assert (await versions(), await journal()) == ([], [])
-	assert (code, out, steps) == (2, "", [])
-	assert (code, out, err) == (1, "", f"сбой RuntimeError — проверьте и повторите команду{NL}")
-	assert await versions() == []
-	assert (code, out) == (1, "")
-	assert err.startswith("сбой ")
-	assert await command.committed(work) == (0, ["ai-geo-audit:api"])
-	assert str(stale.value) == STALE
-	assert await changes._fingerprint(session, "openai") == written.state.fingerprint
-	assert done == changes.SettingChange("audits_parallel", Versioned(3, 0), Versioned(5, 1))
-	assert change.moved() == ([], [])
-	assert changes.waited_out(DBAPIError("SELECT 1", {}, Exception("без кода"))) is False
A1884	assert {name: (s["method"], s["path"], s["status"]) for name, s in SAMPLES.items()} == {
A1884	assert [(item["name"], item["word"]) for item in items] == WORDS
A1884	assert [item for item in shown if {"value", "password"} & set(item)] == []
A1884	assert set(found) == set(SAMPLES)
A1884	assert {name: answer.status_code for name, answer in found.items()} == dict.fromkeys(found, 200)
A1884	assert form(answer.json()) == form(SAMPLES[name]["body"]), name
-	assert await values.put_setting(session, "score_rule", RULE_TWO) == Versioned(RULE_TWO, 1)
-	assert await values.put_setting(session, "score_rule", back, expected=0) == Versioned(back, 1)
-	assert len(await rows(session)) == 1
```

Примеры спеки (`delivery/active/spec.md`): A1860 A1861 A1862 A1863 A1864 A1865 A1866 A1867 A1868 A1869 A1870 A1871 A1872 A1873 A1874 A1875 A1876 A1877 A1878 A1879 A1880 A1881 A1882 A1883 A1884 A1933 A1934 A23.

Привязаны к примерам: **A1861 A1862 A1863 A1864 A1865 A1866 A1867 A1868 A1869 A1870 A1871 A1872 A1873 A1874 A1875 A1876 A1877 A1878 A1879 A1880 A1881 A1882 A1883 A1884 A1933 A1934**. Остальные 38 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 38

### Основания утверждений без примера

Тридцать восемь: три — помощники тестов, один — общий отказ, остальные — тесты без номера примера
этой спеки; 20–38 — тесты на выжившие порчи. A1860 дайджест показывает под меткой A1933: описание
теста называет оба номера.

1–3. `settings_http_sample.py` — вход и правка помощника ответили 200, у засеянного ключа есть
   отпечаток: стражи подготовки.
4. Помощник `said` в `test_api_settings.py` — вид и форма отказа `rejected`: договор маршрутов.
5–6. `test_the_account_row_held_past_the_wait_is_busy_for_every_edit` — три правки отвечают `busy`,
   в базе и журнале ничего: «предел ожидания действует на всю транзакцию» (`decisions.md`).
7–8. Помощник `judged` в `test_api_settings_rights.py` — вид и слова отказа прав: A1867 и A1874.
9. `test_a657_an_exception_whose_right_has_a_route_is_extra` — лишнее исключение названо: A1883.
10–11. `test_the_settings_lock_is_in_the_registry_under_its_name` — замок `SETTINGS` в реестре и
   один с этим номером: «Устройство, которое видно в тестах».
12. `test_the_parser_refuses_with_code_2_before_the_work` — код 2, работа не начата: коды команды.
13–16. `test_a_failure_is_code_1_with_its_kind_only` — код 1, тип сбоя без текста, версий нет: коды
   команды и К7.
17–19. `test_the_same_rule_in_any_key_order_writes_nothing` — то же правило в прежнем и в обратном
   порядке ключей, и со старым `expected`, остаётся версией 1 и одной строкой: сосед A232, «то же
   значение — без записи».
20–30. `test_access_password_check.py` — слова строк лога и отказов из `password_check.py`: их читает
   дежурный; номер учётки у испорченного хеша (A132); окно по переданному пределу; допуск — по строке
   базы и под `FOR NO KEY UPDATE`: «Устройство, которое видно в тестах», замок строки учётки.
31–32. `test_an_account_gone_before_the_check_is_signed_out` — вид `signed-out`, ключ прежний: договор
   маршрутов ключей.
33. `test_the_command_is_named_in_the_base_as_the_service` — имя соединения по правилу
   `storage.engine.build_engine`, `<сервис>:<процесс>`.
34–38. `test_settings_changes.py` — слова устаревшего знака, итог правки с именем настройки, «прибыло и
   убыло» только у списка, ошибка базы без кода — не вышедший предел: описания `settings/changes.py`.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T08:42:30Z на `05cf13f`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: третья на `ca45757`, после него — только тесты и бумаги.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 2fc6e6a -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 43 code (+6 outside breakers §3.4) / +4225/-145 (net +4080) |
| commits | 17 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 — до этого коммита сдача не объявлялась |
| harness_hardened | yes — backend/tests/settings_http_sample.py (новый оракул), backend/tests/test_access_password_check.py (новый оракул), backend/tests/test_api_keys.py (новый оракул), backend/tests/test_api_keys_password.py (новый оракул) |
| implement_retries | 4 — `DISTINCT ON` устарел в этой SQLAlchemy; памятка мастер-ключа по чтению третьей; маршрут правила оценки по сверке с ТЗ; повтор того же правила писал версию |
| verify_fails_before_green | 2 — прогоны на маке 2026-12-15T14:53Z (53 красных) и 17:30Z (2 красных); CI запроса ещё не шёл |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Сдача

Сдача 2026-12-16 — исполнитель. Вердикт, READY и файлы подписи необратимого ставит ведущая; подпись
владельца — 2026-12-16, строка объявления та же, что в `STATUS.md`.

- Чтение риска — третья проверяющая, «да» на `ca45757`; после него менялись тесты, номер ревизии,
  импорты `api/app.py` и тексты.
- Номер ревизии сдвигает сборка цепочки: файл `versions/*_settings_actions.py`, `SETTINGS_REVISION` и
  `BEFORE` в `test_migrations_settings_actions.py`, `dbtools.HEAD`, пробы `probe_revisions/` и два
  текста этой папки — `STATUS.md` и `plan.md`.
- В описание запроса: до Ч5.1в новое правило оценки сдвигает оценку и у прошлых аудитов, статусы
  проверок не меняются. Предел веса и версию правила за аудитом ставит Ч5.1в — до экрана настроек.
- Наблюдение §13.1 — до 2026-12-23, сигнал — `observe_signal` в STATUS.
- Запись после сдачи, слияние не держит: повтор 43 порч и хвост 87 — слот на маке 2026-12-16 днём;
  находка — тестом следующей поставки.

## Убрано

Убрано исполнителем: контейнеры прогонов `audit-45-pg-tr` и `audit-45-redis-tr` — после каждого слота,
тома до и после равны; контейнер пробы `restart`; подставные процессы проб. Копии кода для порч,
бандлы, рабочие копии ветки и черновики — вне репозитория, снимаю по слову ведущей «опубликовано».
