# Verify report — Ч5.1б «Запись и этап» (`ch5-01b-checks-stage`)

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T12:47:37Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T14:08:09Z — на `2d44f58` (перенос на `db82f49`).
Риск читала пятая проверяющая: ветку до `1071abe`, «да» 2026-12-15; после неё менялись только спека
и отчёт. Вершина сдачи `45485e0` — та же поставка на main `478d9e7`: строки `backend/src` и ревизия
итогов те же, кроме номера ревизии (сверено при сдаче). Тесты правлены под новую основу: списки
`TRUNCATE` — с таблицами журнала и страниц аудита, `refused_on` — с журналом; утверждения прежние.
Утверждения прочитаны ведущей; судья — CI запроса, слияние — при зелёном.

## Ревью рисковых мест

Риск читала пятая проверяющая: дифф `1017ef5..67d771d`, затем вершина с правками (запись чтения
2026-12-14, сумма dc51a29ef06c; вердикт — «да», [П] нет). Её находки [П]1–[П]2 и [М]1–[М]5 закрыты
в этой поставке: тестами через `run_checks`, правкой кода и строками `decisions.md`. Ниже — разбор
по классам, которые поднял гейт (§12.5): что может сломаться и что это держит.

- **Транзакция БД** (`_write`, `hold`, `record`). `_write` в `stage.py` — `hold` (FOR NO KEY
  UPDATE), `claim_step`, `record`, `finish_step` и одна фиксация на проверку; `hold`, `record` и
  шаги сами не фиксируют, выход без фиксации и исключение — откат при закрытии сессии: половины
  записи нет (A752, A753, A755, A757, A758). Отказ ограничения базы — детерминированный сбой:
  повтор задачи падает на той же проверке. Так падали бы длинный путь ключевой страницы в
  `detail` (теперь `clean` в `site.py`, тест `test_a_long_key_page_path_is_cut_to_the_detail_limit`)
  и повтор пути у поставщика (первичный ключ вывода страницы — строка договора `Supplier`).
- **Счёт вне записи** (`greenlet_spawn`). `evaluate` идёт до открытия сессии записи, под
  `greenlet_spawn`: на счёте нет ни транзакции записи, ни замка строки аудита. Срок задачи
  прерывает счёт в главном потоке (`test_the_job_deadline_stops_the_count_in_the_middle_of_a_rule`),
  поставщик ждёт базу через `await_only` (`test_a_rule_may_await_the_loop_inside_the_engine`).
  Запись этапа ждёт замок строки аудита без своего предела, до срока задачи, поэтому поставщик
  строку аудита не запирает — строка договора `Supplier`.
- **Производительность** (`BATCH`, `summary`). Выводы страниц уходят пачками по `BATCH`, в
  пределе параметров драйвера; пачки не видны до фиксации (A753). Сводка — один запрос итогов по
  `audit_id` под уникальным индексом `(audit_id, code)`; внешние ключи покрыты первичным ключом и
  уникальным индексом; замок строки аудита держится только на записи одной проверки.
- **Новый модуль и ревизия** (`checks/models.py`, `0020_check_results.py`). Колонки и ограничения
  модели и ревизии совпадают построчно, A750 сверяет модели с базой; перечисления — строкой с
  CHECK. Откат ревизии снимает обе таблицы итогов, после выката это потеря итогов: строка в README
  и подпись необратимого. Удалить аудит с итогами база не даёт (`RESTRICT`). Номер ревизии делят
  ещё две ветки — поздняя к слиянию сдвигает свой номер и пробные ревизии.
- **Веса не по уровням важности** (`weights_of`, `config/importance.py`; 2026-12-15, находка
  чтения пятой проверяющей). Пропущенный или лишний уровень роняет сборку конфига с именем ключа у
  api, worker и `ops.config_check`, а запись настройки в базу — отказ до записи. Держат
  `test_weights_not_by_importance_levels_are_refused_by_the_check`,
  `test_weights_not_by_importance_levels_stop_the_process_itself` и `BAD_RULES` настроек.

## Исполнение рисковых путей

- `backend/migrations/versions/0020_check_results.py`: прогнал
  `pytest -q -rA tests/test_checks_models.py::<узел>`, узел —
  `test_a750_check_tables_come_over_the_main_head_and_go_with_the_downgrade`,
  на своём Postgres 16 (127.0.0.1:5478, том tmpfs): alembic `upgrade` до головы main,
  `upgrade head`, `check`, `downgrade` на голову main, снова `upgrade head` — коды 0, таблицы
  итогов и выводов страниц и проверки перечислений есть после подъёма и сняты откатом;
  PASSED at=2026-12-14T11:17:31Z. На основе `478d9e7` — тот же узел в прогоне с базой на вершине
  `713aaf2`: файлов 56 из 247, среди них все с откатом ревизий; прошло 1482 из 1482,
  at=2026-12-15T15:57:49Z. Обе стадии хуков там же — код 0 и 0.

## Assertion digest (ревью ожиданий, не кода)

База: `478d9e7` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **84**, из них без ссылки на пример спеки:
**25**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert fitting(measured).unit is Unit.MILLISECONDS
-	assert refused.value.args == (verdict.UNIT_KIND,)
A750	assert {what: run.stderr for what, run in runs.items() if run.returncode} == {}
A750	assert (TABLES & before, TABLES - made, enums) == (set(), set(), ENUM_CHECKS)
A750	assert (head, down_head, TABLES & left, enums_left) == (dbtools.HEAD, PRIOR, set(), set())
A750	assert TABLES - made_again == set()
A750	assert (TABLES - set(schema.metadata.tables), ENUMS - enums) == (set(), set())
A750	assert models.model_problems(schema.metadata) == []
A750	assert await models.enum_drift(conn, schema.metadata) == []
A751	assert await refused_by(*BASE, OWNER, *rows) == constraint
A751	assert await not_null(*BASE, OWNER, result(basis=None)) == ("23502", "basis")
-	assert await refused_by(*BASE, OWNER, *rows) == constraint
-	assert found == (decisive if basis in DECISIVE else [KIND, PAGE_KIND, None, None])
-	assert found == [
A764	assert found == [CKP + "unit", CKP + "numbers", None]
A752	assert (written, paused, foreign) == (
A752	assert advice == [("92", BY_CODE["92"]["recommendation"])]
A752	assert ([tuple(item) for item in pages], bare[0]) == ([(written.result_id, 100)], 86)
A753	assert (sizes, before, await pages_count()) == ([1000, 1000, 700], 0, 2700)
A760	assert rows == [
A760	assert ([r["created_at"] is not None for r in before], after) == ([True] * 4, before)
-	assert counts == [
A764	assert [(item["page"], item["status"], item["unit"]) for item in found] == [
A763	assert reconcile(rows, rules) == [
-	assert reconcile(rows, rules) == []
A754	assert number is not None
A754	assert await checks(committed, number, rules) is Ending.DONE
A754	assert sorted(found) == sorted(CODES)
A754	assert set(found.values()) <= {status.value for status in Status}
A754	assert sorted(item["target"] for item in await fetch(STEPS)) == sorted(CODES)
A755	assert number is not None
A755	assert await checks(committed, number, rules) is Ending.STOPPED
A755	assert sorted(await statuses()) == sorted(CODES[:3])
A755	assert await checks(committed, number, rules) is Ending.DONE
A755	assert sorted(await statuses()) == sorted(CODES)
A755	assert all(calls[code] == before.get(code, 0) for code in CODES[:3])
A755	assert {code: after[code] for code in first} == first
A756	assert number is not None
A756	assert await checks(committed, number, broken) is Ending.DONE
A756	assert (row["status"], row["basis"]) == ("no_data", "failed")
A756	assert len(await statuses()) == len(CODES)
A756	assert hits[0] == 0
A756	assert MARKER not in caplog.text
A757	assert number is not None
A757	assert sorted(await statuses()) == sorted(CODES[:4])
A757	assert fifth not in [item["target"] for item in await fetch(STEPS)]
A757	assert await checks(committed, number, rules) is Ending.DONE
A757	assert sorted(await statuses()) == sorted(CODES)
A758	assert number is not None
A758	assert sorted(await statuses()) == sorted(CODES[:3])
A758	assert fourth not in [item["target"] for item in await fetch(STEPS)]
-	assert number is not None
-	assert sorted(await statuses()) == sorted(CODES[:3])
-	assert fourth not in [item["target"] for item in await fetch(STEPS)]
-	assert (ending, freed) == (Ending.DONE, [True])
A761	assert number is not None
A761	assert await checks(committed, number, rules, mixed) is Ending.DONE
A761	assert {code: pages[code] for code in ("92", "98", "92.1", "93", "94")} == {
A761	assert all(pages[code] == 0 for code in CODES if code not in ("92", "98", "92.1", "93", "94"))
A761	assert all(item["pages"] == item["statuses"] for item in found)
A761	assert sum(item["ok_basis"] + item["bare"] for item in found) == 0
-	assert number is not None
-	assert await checks(committed, number, rules, slow) is Ending.DONE
-	assert [(item["basis"], item["detail"]) for item in found] == [
-	assert [item["page"] for item in found] == ["/", LONG]
-	assert number is not None
-	assert await checks(committed, number, timed) is Ending.DONE
-	assert [(item["total"], item["page"]) for item in found] == [("mb", "ms")] * 3
A762	assert number is not None
A762	assert ending is Ending.DONE
A762	assert [(item["low"], item["high"]) for item in found] == [
A754	assert number is not None
A754	assert await run_checks(work, rules=rules, facts=AreaSupplier()) is Ending.DONE
A759	assert (found.counts, list(found.blocks.items()), found.site) == (
A759	assert [type(status) for status in found.counts] == [Status] * len(Status)
A759	assert (found.counts, found.site.value, found.site.words) == (
A759	assert str(refused.value) == "номер аудита — целое"
-	assert (found, list(found.blocks)) == (
-	assert (good.returncode, good.stderr) == (0, "")
-	assert (done.returncode, done.stdout) == (1, ""), done.stdout + done.stderr
-	assert done.stderr == f"{head}\n  {LEVELS_LINE}\n"
-	assert done.returncode != 0
-	assert (done.stdout + done.stderr).strip() == f"{head}\n  {LEVELS_LINE}"
-	assert refusal(bad.value) == [f"  {WEIGHTS} — нужны веса уровней {needed} — все и без лишних"]
```

Примеры спеки (`delivery/active/spec.md`): A23 A750 A751 A752 A753 A754 A755 A756 A757 A758 A759 A760 A761 A762 A763 A764.

Привязаны к примерам: **A750 A751 A752 A753 A754 A755 A756 A757 A758 A759 A760 A761 A762 A763 A764**. Остальные 25 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 25

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 478d9e7 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 40 code (+9 outside breakers §3.4) / +1848/-59 (net +1789) |
| commits | 5 — перенос тремя коммитами, запись прогона и коммит сдачи; до переноса в ветке 27 коммитов от вершины Ч5.1а |
| time_to_accepted_spec | n/a по скрипту — спеку подписала ведущая 2026-12-14T09:20:56Z, до переноса; пару о ключах — 2026-12-15T14:08:09Z |
| rework_after_done | 0 (handoff not declared yet) |
| harness_hardened | yes — backend/tests/test_checks_models.py (новый оракул), backend/tests/test_checks_record.py (новый оракул), backend/tests/test_checks_rules.py (новый оракул), backend/tests/test_checks_stage.py (новый оракул) |
| implement_retries | n/a — красные оракулы до verify по журналу не считались; правки по чтению — строкой ниже |
| verify_fails_before_green | 3 — возвраты по чтению: пятой проверяющей 2026-12-14 (находки [П]1–[П]2), четвёртой (ключи api, теперь в Ч5.1а) и пятой 2026-12-15 (уровни весов). Прогоны CI — в описании PR |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Убрано

Исполнителем: свои контейнеры прогонов — `docker rm -f -v` после каждого слота, томов до и после
поровну; одноразовые клоны, временные сценарии и прежние бандлы ветки.
