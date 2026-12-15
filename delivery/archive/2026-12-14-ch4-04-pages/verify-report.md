# Verify report — Ч4.4 «Запрос и запись страниц»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-14T09:33:06Z)

## Verdict

- [x] READY FOR HANDOFF

## Assertion digest (ревью ожиданий, не кода)

База: `fc35984` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **143**, из них без ссылки на пример спеки:
**21**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A774	assert content(found["/"]) == row("/", READ)
A774	assert content(found["/x"]) == row("/x", missing("/x"), "export")
A774	assert gzip.decompress(found["/"]["copy"]) == HTML
A774	assert [page["created_at"] for page in found.values()] == [now, now]
A774	assert tuple(root) == (found["/"]["id"], "read", OK, True)
A774	assert tuple(export) == (found["/x"]["id"], "error", NOT_FOUND, True)
A783	assert tuple(again) == (*tuple(first)[:3], False)
A783	assert (list(found), content(found["/"])) == (["/"], row("/", READ))
A783	assert (tuple(took)[1:], waiting) == (("read", OK, True), 1)
A783	assert tuple(outcome)[1:] == (str(kept.outcome), kept.status, written)
A783	assert (list(found), content(found["/y"])) == (["/y"], row("/y", kept))
A784	assert closed == (1, 1, "done", made, True)
A784	assert again == (1, 1, "done", result, made, False)
A784	assert (list(found), content(found["/"])) == (["/"], row("/", READ))
A784	assert closed == (1, 1, "done", "сделан: шаг № 1, попытка 1", True)
A784	assert (list(found), content(found["/x"])) == (["/x"], row("/x", missing("/x"), "export"))
A784	assert await stored() == [(1, 1, "done", done(found["/x"], "error", NOT_FOUND), None, None)]
A770	assert closed == [
A770	assert (list(found), content(found["/"])) == (["/"], row("/", READ))
A770	assert (await stored())[1][3] == done(found["/"], "read", OK)
A785	assert closed[1] == (2, 2, "done", "сделан: шаг № 2, попытка 2", True)
A785	assert (list(found), content(found["/"])) == (["/"], row("/", RESET))
A785	assert (await stored())[1][3] == done(found["/"], "failed", None)
A786	assert after == ({}, [(1, 1, "running", None, None, None)])
A786	assert (list(found), content(found["/"])) == (["/"], row("/", READ))
A786	assert [step[:3] for step in await stored()] == [(1, 1, "failed"), (2, 2, "done")]
A786	assert (claim.state, claim.words.startswith("попытки исчерпаны")) == ("exhausted", True)
A786	assert (value.url, value.outcome, value.reason, value.retry) == (
A786	assert (found["outcome"], found["reason"], found["status"]) == ("failed", claim.words, None)
A786	assert (found["chain"], found["copy"]) == ([], None)
A787	assert counts == [mixed, {"read": 1}, {}]
A770	assert seen[:-2] == [
A770	assert [tuple(outcome)[1:] for outcome, _, _ in seen[-2:]] == [("read", OK, True)] * 2
A770	assert (kept, sorted(await rows())) == (len(seen), sorted(["/", NOISE]))
A790	assert closed == (1, 1, "done", "сделан: шаг № 1, попытка 1", True)
A790	assert sorted(found) == ["/new?x=1", "/old"]
A790	assert (content(found["/old"]), content(found["/new?x=1"])) == (step, target)
A790	assert await stored() == [(1, 1, "done", done(found["/old"], "redirect", MOVED), None, None)]
A790	assert counts == {"redirect": 1, "read": 1}
A790	assert (list(found), content(found["/"])) == (["/"], row("/", SCHEME))
A790	assert await stored() == [(1, 1, "done", done(found["/"], "read", OK), None, None)]
A790	assert list(found) == ["/old"]
A790	assert (old["outcome"], old["reason"], old["status"]) == ("redirect", "на чужой сайт", MOVED)
A790	assert old["chain"] == [asdict(step) for step in AWAY_END.chain]
A790	assert await stored() == [(1, 1, "done", done(old, "redirect", MOVED), None, None)]
A771	assert sorted(found) == ["/new?x=1", "/old"]
A771	assert (content(found["/new?x=1"]), found["/old"]["outcome"]) == (kept, "redirect")
A776	assert sorted(found) == ["/new", "/old"]
A776	assert (old["outcome"], old["reason"], old["status"]) == ("redirect", ELSEWHERE, MOVED)
A776	assert (old["cause"], new["cause"]) == (None, CERTIFICATE)
A776	assert (new["outcome"], new["reason"]) == ("failed", CERT_WORDS)
A776	assert (new["status"], new["chain"], new["url"]) == (None, [], f"{SITE}/new")
A776	assert (list(found), content(found["/"])) == (["/"], row("/", value))
A776	assert await stored() == [(1, 1, "done", done(found["/"], "failed", None), None, None)]
-	assert (old["status"], old["truncated"], len(old["chain"])) == (FOUND, False, 3)
-	assert (new["status"], new["truncated"], new["copy"]) == (OK, True, COPY)
-	assert (closed, await rows()) == ((1, 1, "failed", failed, True), {})
A770	assert again == (1, 1, "done", "шаг № 1 уже «сделан» — не перезаписан", False)
A770	assert (list(found), content(found["/"])) == (["/"], row("/", READ))
A789	assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
A789	assert (head, "audit_pages" in made) == (dbtools.HEAD, True)
A789	assert (down_head, "audit_pages" in left, kept) == (BELOW, False, [10])
A789	assert (head_again, "audit_pages" in made_again) == (dbtools.HEAD, True)
A789	assert ("audit_pages" in schema.metadata.tables, ENUMS - enums) == (True, set())
A789	assert models.model_problems(schema.metadata) == []
A789	assert await models.enum_drift(conn, schema.metadata) == []
A789	assert await verdict(*BASE, OWNER, *pages) == expected
A789	assert (refused, left) == ("fk_audit_pages_audit_id_audits", 1)
-	assert fetched.copy is not None
A770	assert (fetched.outcome, fetched.status) == ("read", 200)
A770	assert (fetched.url, fetched.path, fetched.final_url, fetched.final_path) == (
A770	assert [(hop.url, hop.path, hop.status, hop.location) for hop in fetched.chain] == [
A770	assert fetched.headers == (
A770	assert unpacked(fetched) == HTML
A770	assert (fetched.body_bytes, fetched.truncated) == (len(HTML), False)
A770	assert fetched.seconds >= fetched.final_seconds >= fetched.chain[0].seconds >= 0
A770	assert sent.headers["User-Agent"] == bot_headers()["User-Agent"]
A770	assert first_type(sent.headers["Accept"]) == "text/html"
A770	assert "cookie" not in sent.headers
A770	assert "accept-language" not in sent.headers
A771	assert (fetched.outcome, fetched.final_url, fetched.final_path) == ("read", WWW, "/new?x=1")
A771	assert hops(fetched) == [
A771	assert fetched.final_seconds <= fetched.seconds
A771	assert [site.asked(url) for url in (f"{SITE}/old", f"{SITE}/mid", WWW)] == [1, 1, 1]
A771	assert (fetched.outcome, fetched.final_path) == ("read", "/")
A771	assert [hop.path for hop in fetched.chain] == ["/", "/"]
A772	assert (fetched.outcome, fetched.reason) == ("redirect", reason)
A772	assert [hop.status for hop in fetched.chain] == [reply.status]
A772	assert (len(site.requests), fetched.copy) == (1, None)
A773	assert (fetched.outcome, fetched.reason) == ("redirect", "цикл перенаправлений")
A773	assert [hop.path for hop in fetched.chain] == ["/a", "/b"]
A773	assert site.asked(f"{SITE}/a") == 1
A773	assert (fetched.outcome, fetched.reason) == ("redirect", f"перенаправлений больше {limit}")
A773	assert len(fetched.chain) == limit + 1
A773	assert site.asked(f"{SITE}/r{limit + 1}") == 0
A773	assert (fetched.outcome, fetched.reason, len(site.requests)) == ("redirect", "без Location", 1)
A774	assert (fetched.outcome, fetched.status) == ("error", code)
A774	assert fetched.headers == (
A774	assert (site.read[ROOT], fetched.body_bytes, fetched.copy) == (0, 0, None)
A775	assert (fetched.outcome, fetched.status) == ("not_html", httpx.codes.OK)
A775	assert (site.read[ROOT], fetched.body_bytes, fetched.copy) == (0, 0, None)
A775	assert (fetched.outcome, unpacked(fetched)) == ("read", reply.body)
A776	assert (fetched.outcome, fetched.reason, fetched.cause, fetched.retry) == (
A776	assert (len(site.requests), site.verify) == (1, [True])
A776	assert (fetched.outcome, fetched.reason, fetched.cause, fetched.retry) == (
A776	assert ([hop.status for hop in fetched.chain], fetched.final_url) == ([301], ROOT)
A776	assert site.asked(ROOT) == 1
A777	assert (fetched.outcome, fetched.reason, fetched.retry) == (
A777	assert site.requests == []
A777	assert (fetched.outcome, fetched.reason, fetched.retry) == (
A777	assert (fetched.outcome, fetched.reason, fetched.retry) == (
A777	assert site.requests == []
A778	assert (fetched.outcome, fetched.status, fetched.reason, fetched.retry, fetched.copy) == (
A778	assert ("content-type", "text/html; charset=utf-8") in fetched.headers
A778	assert (fetched.outcome, fetched.reason, fetched.retry) == (
A778	assert [hop.url for hop in fetched.chain] == short.answered
A779	assert (fetched.outcome, fetched.truncated, fetched.body_bytes) == ("read", True, limit)
A779	assert unpacked(fetched) == body[:limit]
A779	assert (fetched.outcome, fetched.truncated, fetched.body_bytes) == ("read", True, limit)
A779	assert unpacked(fetched) == bytes(limit)
A779	assert (fetched.outcome, fetched.reason, fetched.retry) == ("failed", reason, False)
A780	assert (first.outcome, first.reason) == ("redirect", "цикл перенаправлений")
A780	assert "cookie" not in site.sent_to(f"{SITE}/check").headers
A780	assert "cookie" not in site.sent_to(f"{SITE}/b").headers
A781	assert fetched.headers == expected
A781	assert [tuple(pair) for pair in json.loads(json.dumps(fetched.headers))] == list(expected)
-	assert timeless(fetched) == PageFetch(
-	assert unpacked(fetched) == HTML
-	assert (fetched.outcome, fetched.path, fetched.final_path) == ("read", None, None)
-	assert [hop.path for hop in fetched.chain] == [None]
-	assert (fetched.outcome, len(fetched.chain)) == ("read", limit + 1)
-	assert site.asked(f"{SITE}/r{limit}") == 1
-	assert (fetched.outcome, fetched.reason, len(site.requests)) == (
-	assert (fetched.outcome, fetched.reason) == ("redirect", reason)
-	assert (len(fetched.chain), len(site.requests)) == (2, 2)
-	assert (fetched.outcome, fetched.final_url, fetched.final_path) == (
-	assert (fetched.outcome, fetched.truncated, fetched.body_bytes) == ("read", False, limit)
-	assert (fetched.outcome, fetched.reason, fetched.retry, fetched.copy) == (
-	assert fetched.copy is not None
-	assert (fetched.copy[:2], fetched.copy[4:8]) == (b"\x1f\x8b", bytes(4))
-	assert (seconds.kind, seconds.default) == (
-	assert (fetched.status, fetched.headers, len(fetched.chain)) == (None, (), 1)
-	assert (fetched.outcome, fetched.reason, fetched.retry) == (
```

Примеры спеки (`delivery/active/spec.md`): A770 A771 A772 A773 A774 A775 A776 A777 A778 A779 A780 A781 A782 A783 A784 A785 A786 A787 A788 A789 A790.

Привязаны к примерам: **A770 A771 A772 A773 A774 A775 A776 A777 A778 A779 A780 A781 A783 A784 A785 A786 A787 A789 A790**. Остальные 21 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 21

## Ревью рисковых мест

Чтение риска — третья проверяющая на `7b946d0`, 2026-12-14, по слову владельца 2026-12-14 (новый
режим): сеть наружу, транзакция и ревизия. Итог — «да», [П] нет; строкой PR — он же.

- **Держится.** Каждый шаг идёт через транспорт защиты (`guarded_client`); цель судится до запроса,
  имя и пароль в ней — отказ; куки не хранятся; плохой сертификат — без второго запроса; тело —
  потоком под потолком; срок адреса покрывает цепочку и тело; своей фиксации в `page_store` нет.
- **[М]1 — к Ч4.5, не к этой поставке:** бюджет веса копий на аудит — иначе копии всех страниц
  аудита под потолком тела ложатся в базу до замера Ч5.9. Передан полосе Ч4.5.
- **Мелочи — не здесь:** срез `reason` и `location` до 512 знаков — следующей малой правкой; у
  `Set-Cookie` хранить имена, а не значения — с ответом владельца: пример A781 подписан «заголовки
  как есть». В бою этапа страниц до Ч4.5 нет, записей со значениями не будет.

**Разбор исполнителя** — по местам диффа: что может сломаться и что держит.

- **Безопасность и сеть наружу** (`page_fetch.py`). Что может сломаться: шаг перенаправления на
  внутренний адрес; уход на чужой сайт, на закрытый robots.txt путь или на адрес с именем и паролем
  перед хостом; кука сайта, унесённая в следующий запрос; второй запрос после плохого сертификата.
  Что держит: `page_client` — клиент защиты Ч4.1а (`guarded_client`), адрес каждого шага судит
  транспорт, внутренний — «не прочитана» без ответа (A777); httpx по перенаправлениям сам не ходит
  (`follow_redirects=False`), цель судит `_target_refusal` до запроса — `own`, `allows`, цикл и
  предел шагов (A773); к отвергнутой цели — ни одного запроса, и у адреса с `credentials` (A772);
  банка кук с `DefaultCookiePolicy(allowed_domains=[])` не берёт ни одной (A780);
  `is_bad_certificate` — находка без второго запроса (A776). Заголовки ответа пишутся как есть
  (A781): это ответ сайта, заголовков своего запроса клиент в базу не пишет.
- **Транзакция БД** (`page_store.py`). Что может сломаться: своя фиксация или откат посреди пачки
  вызывающего; ошибка ключа на аудит, которого нет, — и транзакция вызывающего сорвана; две записи
  одного пути разом — дубль или перезапись. Что держит: `write_page` и `close_page` не фиксируют и
  не откатывают, исключение до фиксации — откат без строки (A786); негодный вход — отказ словами до
  базы, аудита нет — `_require_audit` до вставки, транзакция жива (A788); пути удаления аудита в
  коде нет, ключ `fk_audit_pages_audit_id_audits` — без каскада (A789). Вставка —
  `on_conflict_do_nothing` по `uq_audit_pages_audit_id_path`: вторая запись ждёт фиксации первой и
  берёт её строку с `written=False`, при откате первой пишет свою (A783, оба исхода); путь, уже
  записанный выгрузкой, шаг закрывает итогом прежней строки (A784).
- **Производительность.** Риска нет, потому что на страницу — чтение аудита по ключу и одна
  вставка (две у перенаправления на свою страницу), повтор — одно чтение по
  `uq_audit_pages_audit_id_path`; `page_counts` — `GROUP BY outcome` по тому же индексу (префикс
  `audit_id`), строк в ответе не больше пяти (A787). Тело читается потоком (`aiter_raw`) под
  потолком Ч4.1а и сжимается по ходу (`zlib.compressobj`): в памяти — копия gzip, а не тело (A779).
  `json.loads` и `json.dumps` — только в тестах.
- **Интеграция** (`httpx`). Что может сломаться: соединение, не отданное пулу при раннем выходе;
  срок, что не покрывает цепочку; тело ошибки, прочитанное целиком. Что держит: каждый ответ
  закрывается в `finally` (`response.aclose()`); срок адреса — `asyncio.timeout` на шаги и тело,
  истёк — «не прочитана» с «повтор поможет» (A778); тело ответа с кодом ошибки и не-HTML не
  читается (A774, A775); `is_bad_certificate` из `robots_read.py` теперь общий с чтением
  robots.txt — переименование без смены поведения, `test_crawl_robots_read.py` в наборе.
- **Новый модуль** — `page_fetch`, `page_store`, ревизия `0012_audit_pages`, тесты. `page_store`
  лежит в `audits`, а не в `crawl`: берёт шаги и модели аудитов (import-linter — контракт KEPT).
  Ревизии-пробы `0013_*` и `0014_half_done` — номер на один вверх, тела те же.

## Исполнение рисковых путей

`runtime_paths` в STATUS — `backend/migrations/versions/`: дифф добавил ревизию
`0012_audit_pages`.

- `backend/migrations/versions/` — ревизия `0012` исполнена тестами A789 (`alembic upgrade` до
  прежней головы, `upgrade head`, `downgrade` на прежнюю голову — таблица снята, аудит остался,
  снова `upgrade head`; модель и база без расхождений) на своих pg и redis (127.0.0.1:5479 и
  :6479, по «можно» ведущей), `pytest` с `TEST_DATABASE_URL` и `TEST_REDIS_URL`: 29 файлов,
  собрано 982, прошло 981 at=2026-12-14T09:19:03Z–09:21:51Z; упал A787 — копия аудита без
  `page_limit`, правка в `efa4107`; повтор файла — 21 из 21 at=2026-12-14T09:24:21Z–09:24:35Z.
  Код `backend/src` и ревизии на обоих прогонах тот же, что у вершины.
- Вживую на собранном стеке — джоба `stack` CI: migrate ревизии до старта api (eval-smoke). Её
  прогон — после выкладки ведущей, числа — строкой PR.
- Откат ревизии на бою не исполняется: он снимает таблицу с записями страниц и их копиями
  (README).

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base fc35984 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 21 code (+9 outside breakers §3.4) / +2287/-24 (net +2263) |
| commits | 8 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 — после вердикта READY код поставки не менялся; после него — только файлы подписи необратимого |
| harness_hardened | yes — backend/tests/page_fakes.py (новый оракул), backend/tests/test_audits_page_store.py (новый оракул), backend/tests/test_audits_page_table.py (новый оракул), backend/tests/test_crawl_page_fetch.py (новый оракул) |
| implement_retries | 2 — заходы на починку после красного своего оракула (§9.1; задуманное красное на архиве и сбои окружения не в счёт), по журналу сессии: гейт сложности на коммите кода — PLR0911 в `page_fetch.py`, шаги цепочки разнесены по помощникам; полный прогон слота — A787 красный (`page_limit` без умолчания), починка `efa4107` |
| verify_fails_before_green | 0 до выкладки — гейт поставки на вершинах verify: 0 ошибок; pre-push — зелёный; чтение риска третьей — «да» с первого раза; вердикт ведущей — READY. «Нет» CI на вершине сдачи после выкладки досчитывает ведущая |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Убрано исполнителем

- Свои pg и redis слота (127.0.0.1:5479 и :6479) сняты с томами: в `docker ps -a` и
  `docker volume ls` своих за 2026-12-14 нет.
- Ссылки на одолженные `backend/.venv` и `frontend/node_modules` сняты после хуков; пустой
  `backend/.venv`, заведённый хуком без ссылки, снят.
- Бандл verify на `7b946d0` снят по слову ведущей; остался бандл вершины `e4f6a18`.
