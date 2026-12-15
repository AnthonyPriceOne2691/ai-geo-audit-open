# Verify report — самопроверка Python по одной порче

**Date:** 2026-12-15
**Verifier:** agent:lead-session — приёмка нового режима: тесты, CI и одно чтение рискованной
части; чтение — вторая проверяющая.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T12:14:37Z) — дайджест ниже: 57
утверждений, 29 без номера примера. 15 из них — внутри подставных тестов, 14 держатся критериев
К2–К8.

**Commit:**
- Код — `scripts/mutation_recheck.py` (новый, 306 строк) и `py_recheck` в
  `scripts/lint/mutation_verdict.sh`; запись `scripts/lint/adapted.json`, строка таблицы и «Разбор» в
  `delivery/STACK-ACCEPTANCE.md`.
- Тесты — `backend/tests/test_mutation_recheck.py` (новый, 30 случаев) и
  `backend/tests/test_mutation_shards.py` под новый путь.
- Хеши ниже — до перекладки на main, соответствие — в «Перекладке».

Класс S, `kind: bugfix`: спека — `spec.md`, задачи — `tasks.md`, журнал гипотез — `diagnosis.md`.

## Повтор и правка

- Симптом — проба CI 2026-12-15 (прогон 49507904266, доля 2): самопроверка 624,8 с при пределе
  240 с, «не уложилась», доля не судится.
- Причина — `diagnosis.md` (H1 подтверждена журналом копий баз той пробы): чистый прогон объединения
  тестов выборки, 590,8 с.
- Красное, на архивах коммитов тестов:
  - `30f857b`, A1800–A1809 — 19 из 19 случаев;
  - `7fa02f5`, первая сессия родителя без порчи — 4 из 22; `f5d2fe2` — слова сбоя сбора;
  - `61618bc`, срок стража и повтора (К7) — 1 из 30, «страж чистоты: timeout», как в пробе CI;
  - `16e95ed`, находки чтения — 8 из 27. «Код 1 без упавшего теста» зелёный и до правки: его держит
    ручная порча 23.
- Зелёное — архив финальной вершины `9bbd04e` (код `14b4d7f`), 2026-12-15 13:02:50–13:04:06Z, с настоящим
  conftest и базой: `test_mutation_recheck.py` и `test_mutation_shards.py` — 83 из 83. Без базы на
  архиве `880be31` (12:08:35–12:09:33Z) — те же 83 из 83.

## Настоящий mutmut

Архив финальной вершины `9bbd04e`, тот же прогон, настоящий conftest, Postgres и Redis в своих
контейнерах. Прежний такой прогон, архив `aaaf68b` (код `1225e81`), 11:50:42–11:51:31Z, дал то же:
80 из 80 тестов и 9 из 9.

- `mutmut run` по десяти именам `config/audit_params.py` (тесты `test_config_audit.py`) — 9 порч,
  все убиты, 5 с. Десятого, `x__checked__mutmut_3`, в файле нет.
- Прогонщик по этим девяти — 9 из 9 `killed`, код 0, 8 с. Две из них — в `x__checked`: её зовёт
  импорт конфига, и без чистого сбора страж связи ронял бы импорт.
- Порядок сессий по журналу копий: `list_all_tests`, `fail`, дальше на каждую порчу — порча, без
  порчи, порча.
- Базы: копий разом — одна и шаблон; после прогона копий 0, шаблон снят. Контейнеры сняты с томами,
  списки — как до прогона. Пик Postgres — 143 МиБ, Redis — 11 МиБ.

## Ручные порчи

Копия архива `aaaf68b`, 2026-12-15 11:47:04–11:50:42Z. 30 порч: 28 — прогонщика, 2 — `py_recheck`.
Каждая — на своих прицельных тестах без `-x`, выжившая — всем файлом; контроль без порчи до и
после — 27 из 27.

- Убиты своей причиной — 28: исход порчи, стражи связи и чистоты, порядок из отчёта, пропуск,
  повтор, чистый сбор, сроки CPU и стены, потоки, `gc.freeze`, процесс mutmut для баз, уборка на
  выходе, коды 3 и 4, метки баз и код прогонщика в `py_recheck`.
- Выжили две: страж не сверяет порядок (25) и повтор принимает любой упавший тест (28). Код верен,
  не хватало тестов. `d64f642` добавил по тесту, обе порчи убиты, файл — 29 из 29.
- После правки срока, архив `880be31`, 12:09:33–12:11:04Z: короткий срок у стража (31) и у повтора
  (32) — обе убиты тестом К7, контроль до и после — 30 из 30.

## Время (К9)

- Проба CI 2026-12-15, прогон 49529050029, доля 2, прогонщик версии `0b35b0f` (без повтора порчи):
  основной счёт — 594 из 621, самопроверка — 81 с вместо прежних 625 с. Подтверждены 9 из 10; у
  `config.audit_params.x__checked__mutmut_1` — «страж чистоты: timeout», гейт не судил.
- Причина — `diagnosis.md`, H2: срок стража считался по тестам до упавшего, а mutmut пишет тесту
  только время тела, без фикстур. Правка `14b4d7f` — срок один у всех трёх прогонов, К7.
- После правки, прогон 49537452022, доля 1 другого набора (`config`, `psi_parse`): счёт — 664 из 665,
  самопроверка — 18 с (12:37:54–12:38:12Z), «10 убитых перепрогнаны последовательно, живых нет»;
  после прогона копий баз 0, шаблон снят.
- Та же доля 2, где были 81 с и 9 из 10, прогон 49537389211: счёт — 594 из 621, самопроверка — 104 с
  (12:49:28–12:51:12Z), «10 убитых перепрогнаны последовательно, живых нет»; `x__checked__mutmut_1`
  подтверждена, её прогон под порчей и повтор шли 29 и 28 с. После прогона копий баз 0, шаблон снят.
- Предел 240 с остаётся: на машине в полтора раза медленнее доля 2 — около 156 с. Это вывод, не замер.

## Находки чтения

- Вторая проверяющая нашла, что живая порча получала `killed`, когда pytest переставил тесты, когда
  страж чистоты пропустил убивший тест и когда фикстура упала один раз. Мусор родителя, собранный в
  ребёнке, давал ложный «страж чистоты». Исправлено в `1225e81`: порядок — из отчёта ребёнка,
  пропущенный — не прошёл, повтор порчи, `gc.freeze`.
- Слова «предел джобы» о 240 с заменены: это предел самопроверки (`MUTATION_RECHECK_SEC`).
- Исполнитель нашёл до чтения: страж связи первой сессией ронял под `fail` импорт
  (`audit = AuditSettings()` конфига), а не тест. Исправлено в `fe4bb28`, К5 и К6 подписаны заново.

## Проверки

На вершине `9bbd04e` поверх main `f87a5cb`, до этого отчёта, 2026-12-15:

- Хуки по диапазону `origin/main..HEAD`: стадия pre-commit — 25 Passed (12:52:29–12:52:41Z), стадия
  pre-push — 6 Passed (12:53:26–12:53:33Z).
- Доктор контура окружением джобы `gates` в клоне без хуков (12:53:01–12:53:15Z): AUTO 42 · WEAK 15 ·
  ABSENT 0 · TOOL 3 · SKIP 16 · DEAD 0. `mutation_verdict.sh` и `mutation_shard.sh` — «адаптирован
  намеренно».
- Гейт `delivery_check --diff-base origin/main` — 0 ошибок. Предупреждение о классе S (3 файла) —
  решение ведущей, причина в STATUS.
- Скан текста ветки — совпадения только в строке автора коммитов (известное ложное).

## Исполнение рисковых путей

- `scripts/mutation_recheck.py`: прогнан настоящим mutmut 3.8.1 на девяти порчах с базой — 9 из 9
  `killed`, копий баз после прогона 0 at=2026-12-15T13:04:06Z.
- `scripts/lint/mutation_verdict.sh`, `py_recheck`: прогнан тестами A1808 с подставными mutmut и
  прогонщиком at=2026-12-15T13:03:52Z; долей CI — «Время (К9)».

## Ревью рисковых мест

- Новый модуль — `mutation_recheck` и его тесты `test_mutation_recheck`: свой скрипт гейта вне замка
  канона, продукт его не зовёт. Риск — ложное «убита»: держат страж связи, страж чистоты и повтор
  порчи. Всё иное — свой статус, суд его «не подтверждает», а не засчитывает.
- Цепочка гейтов — `scripts/lint/mutation_verdict.sh`: в `py_recheck` вместо `mutmut run` —
  прогонщик. Нет python рядом с mutmut, код ≠ 0, срок самопроверки или метка базы — «не судит».
  `recheck_pick`, `recheck_judge` и порог доли не тронуты.
- Производительность — `json.loads` статистики mutmut один раз в родителе, `json.dumps` отчёта — на
  каждого ребёнка. Порч в выборке не больше 10, прогонов на порчу до трёх.
- Ребёнок — `fork` процесса с загруженным pytest: до каждого `fork` поток один, выход `os._exit`,
  зависший снимается по сроку стены. Копии баз — правилом `mutation_db.py`, оно не тронуто.
- Безопасность — сети, данных клиентов и секретов нет; в вывод идут имена порч и тестов.
- **интеграция** — риска нет, потому что сети эта поставка не зовёт: класс поднимает код 6в-5 из
  того же запроса; разобран в отчёте `2026-12-15-ch1-06c5-publish`.

## Чего проверки не видят

- Порчу функции, которую зовёт только импорт модуля: ребёнок от `fork` модуль заново не
  импортирует. Без прямого вызова в тестах она `survived` — так же судит и основной прогон mutmut
  (последнее — чтение кода 3.8.1, не проба).
- Подпроцесс, который запустил тест под порчей: по сроку стены прогонщик снимает ребёнка, а не всю
  группу, и подпроцесс остаётся (проба 2026-12-15 12:41Z). Внешний `timeout` снимает и прогонщик, и
  ребёнка. На вердикт не влияет: порча — `timeout`, «не подтвердила». Правка — в Ч4.1б
  (`decisions.md`).
- Отчёт ребёнка, снятого по сроку, читать нельзя — он мог не дописаться. Правило «только при кодах
  0 и 1» держит код, своего теста у него нет.

## Перекладка на main

- Ветка переложена с `ff967a9` (main `70e150e`) на main `f87a5cb`, поверх сдачи «Суда». Хеши выше — до
  перекладки, соответствие: `076fe33` → `649b2f3`, `30f857b` → `4ae05f5`, `7fa02f5` → `a680eed`,
  `f5d2fe2` → `018fd17`, `fe4bb28` → `f6ac4c8`, `aaaf68b` → `4d645da`, `16e95ed` → `25d9722`,
  `1225e81` → `a64e078`, `d64f642` → `49ee9ef`, `61618bc` → `2f1d70c`, `14b4d7f` → `6831c7f`,
  `880be31` → `b32a5f9`.
- `scripts/mutation_recheck.py`, `scripts/lint/mutation_verdict.sh`, `scripts/lint/mutation_shard.sh` и
  оба файла тестов те же байт в байт.

## Verdict

- [x] READY FOR HANDOFF — чтение второй проверяющей и ведущей, 2026-12-15.

## Assertion digest (ревью ожиданий, не кода)

База: `2f29808` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **57**, из них без ссылки на пример спеки:
**29**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert x_add(0) == 1
-	assert x_add(1) == 2
-	assert x_add(2) == 3
-	assert not FLAG, "сосед оставил состояние"
-	assert one == 1
-	assert x_add(1) == 2
A1800	assert (code, seen) == (0, [("killed", KILLED)]), out
A1800	assert runs[-3:] == [("test_add", KILLED), ("test_add", ""), ("test_add", KILLED)], out
A1801	assert (code, seen) == (0, [("survived", ALIVE)]), out
A1802	assert code == 0, out
A1802	assert [(status.startswith("страж чистоты"), name) for status, name in seen] == [
A1803	assert (code, seen) == (0, [("killed", KILLED), ("тестов нет в статистике", gone)]), out
A1804	assert (code != 0, seen, [mutant for _, mutant in runs]) == (True, [], ["fail"]), out
A1804	assert ("страж связи" in out, "не доказала ничего" in out) == (True, True), out
A1805	assert (code != 0, runs, "не доказала ничего" in out) == (True, [], True), out
A1806	assert (code, seen) == (0, [("timeout", LOOP)]), out
A1806	assert (code, seen) == (0, [("killed", KILLED)]), out
A1806	assert 31 <= int(read(limit)) <= 33, read(limit)
A1807	assert (code, seen) == (0, [("killed", KILLED)]), out
A1807	assert runs[1:] == [("test_add", KILLED), ("test_add", ""), ("test_add", KILLED)], out
A1807	assert (code, seen) == (0, [("killed", KILLED)]), out
A1807	assert code == 0, out
A1807	assert [(status.startswith("страж чистоты"), name) for status, name in seen] == [
-	assert (code, said) == (0, [True]), out
-	assert not FLAG
-	assert wide == 1 or not FLAG
-	assert (code, [status.startswith("страж чистоты") for status, _ in seen]) == (0, [True]), out
-	assert x_add(1) == 3
-	assert (code, [status.startswith("страж чистоты") for status, _ in seen]) == (0, [True]), out
-	assert x_add(1) == 2
-	assert (code, [status.startswith("повтор порчи") for status, _ in seen]) == (0, [True]), out
-	assert not FLAG
-	assert (code, seen) == (0, [(said, ALIVE)]), out
-	assert len(ONCE.read_text()) != 3
-	assert len(ONCE.read_text()) != 1
-	assert (code, seen) == (0, [(f"повтор порчи: упал другой тест — {T}test_a", ALIVE)]), out
-	assert x_add(1) == 2
-	assert (code, seen) == (0, [("killed", KILLED)]), out
-	assert x_add(1) == 2
-	assert (code, seen) == (0, [("survived", ALIVE)]), out
-	assert (code, seen) == (0, [("killed", KILLED)]), out
-	assert [mutant for _, mutant in runs] == ["fail", KILLED, "", KILLED], out
-	assert (code, seen, runs) == (4, [], []), out
-	assert said == (True, False), out
-	assert (code != 0, seen, [mutant for _, mutant in runs]) == (True, [], ["fail"]), out
-	assert ("проба-поток" in out, "не доказала ничего" in out) == (True, True), out
A1808	assert (said in out, (tmp_path / "ran").exists()) == (True, False), out
A1808	assert read(tmp_path / "called").strip() == f"{tmp_path}/scripts/mutation_recheck.py", out
A1809	assert code == 0, out
A1809	assert [row for row in rows if row[1] in {"build", "sweep"}] == [
A1809	assert sessions == [*mine, (False, KILLED), (False, ALIVE)], rows
A1809	assert seen[0][0] != "killed", seen
A1809	assert read(run / "failed" / f"{KILLED}.txt").startswith("копия базы не создана"), out
A1809	assert sessions == [*mine, *judged], rows
A1809	assert seen == [("killed", KILLED), ("survived", ALIVE)], out
A1809	assert drops == [label for _, label in sessions if not broken or label != broken], rows
A1809	assert read(run / "report.txt").startswith("базы гейта:"), out
```

Примеры спеки (`delivery/active/spec.md`): A1800 A1801 A1802 A1803 A1804 A1805 A1806 A1807 A1808 A1809.

Привязаны к примерам: **A1800 A1801 A1802 A1803 A1804 A1805 A1806 A1807 A1808 A1809**. Остальные 29 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 29

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 2f29808 (сдача «Суда»); ручные поля — на handoff -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 3 code (+10 outside breakers §3.4) / +970/-18 (net +952) |
| commits | 27 до коммита сдачи |
| time_to_accepted_spec | 0.1h |
| rework_after_done | 0 — после вердикта код не менялся |
| harness_hardened | yes — backend/tests/test_mutation_recheck.py (новый оракул), scripts/lint/adapted.json, scripts/lint/mutation_verdict.sh |
| implement_retries | 1 — первая сессия родителя без порчи (`fe4bb28`): страж связи под `fail` ронял импорт, нашла своя проба |
| verify_fails_before_green | 2 — чтение второй проверяющей (`1225e81`) и проба CI 49529050029: одна порча из десяти не подтверждена, «страж чистоты: timeout» (`14b4d7f`) |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

**Убрано (CONSTITUTION, п. 10):** копии архивов, контейнеры с томами и журналы прогонов. После
слияния — рабочая копия, ветка и её бандлы.
