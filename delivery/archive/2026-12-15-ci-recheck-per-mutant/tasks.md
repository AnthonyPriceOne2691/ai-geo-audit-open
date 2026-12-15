# Tasks — самопроверка Python по одной порче

Класс S, kind bugfix: спека — `spec.md`, журнал гипотез — `diagnosis.md`. На каждый пример — тест;
в имени теста номер примера.

| Пример | Тесты |
|---|---|
| A1800 — убитая порча, страж чистоты прошёл | `backend/tests/test_mutation_recheck.py` |
| A1801 — живая порча | `backend/tests/test_mutation_recheck.py` |
| A1802 — страж чистоты упал | `backend/tests/test_mutation_recheck.py` |
| A1803 — тестов функции нет в статистике | `backend/tests/test_mutation_recheck.py` (нет ключа, пустой список) |
| A1804 — страж связи прошёл | `backend/tests/test_mutation_recheck.py` |
| A1805 — пустой выбор | `backend/tests/test_mutation_recheck.py` (пустая выборка, ни у одной порчи нет тестов) |
| A1806 — срок ребёнка | `backend/tests/test_mutation_recheck.py` |
| A1807 — быстрые первыми, первый упавший, setup фикстуры | `backend/tests/test_mutation_recheck.py` |
| A1808 — `py_recheck` зовёт прогонщик, а не `mutmut run` | `backend/tests/test_mutation_recheck.py` |
| A1809 — база: шаблон один раз, копия на сессию, уборка, метка сбоя | `backend/tests/test_mutation_recheck.py` |

Без номера, по критериям спеки: `test_code_run_at_import_is_loaded_without_a_mutant` (К5, К6),
`test_failed_collection_is_not_an_empty_choice` (К5), `test_threads_before_fork_prove_nothing` (К8),
`test_parent_garbage_is_not_collected_by_the_child` (К2),
`test_code_1_without_a_named_test_is_not_a_kill` (К3),
`test_guard_reruns_what_pytest_ran_not_the_arguments`,
`test_guard_in_another_order_is_not_a_kill`, `test_killer_skipped_by_the_guard_is_not_a_kill`,
`test_one_off_failure_is_not_a_kill` и `test_repeat_that_fails_another_test_is_not_a_kill` (К4),
`test_all_three_runs_have_the_time_of_the_whole_mutant` (К7).

Уроки по тронутым путям (`archive/INDEX.md`):
- L96, L152 — применены: убита только при коде 1 (К3); код 3 и отказ сессии до тестов (код 4) —
  свой статус, «не подтвердила».
- L308 — применён: код 1 без упавшего теста в отчёте (`pytest_runtest_logreport`) — не «убита».
- L151 — применён: страж чистоты гонит тот же порядок тестов до упавшего, не один тест (К4).
- L97 — применён: сессию, снятую по сроку, сносит уборка родителя (`finish_run` на `atexit`); клон
  с тем же pid сносит прежнюю копию — правило `mutation_db.py` не меняется.
- L101 — учтён: сессия порчи на машине CI стоит около 2 с; оценку времени даёт проба CI (К9).
- L284 — не применим: итог основного счёта поставка не трогает.
- L476 — применён: статус прогонщика, кроме `killed` и `survived`, суд «не подтверждает».
- L192, L240 — не применимы: самопроверку TS (адрес отчёта, выборка диапазоном) поставка не трогает.
- L6, L12 — применены к ручным порчам: копия — `git archive`, `PYTHONPATH` на её `src`, без байткода,
  контроль до и после.
- L238 — применён: время самопроверки судится отдельно от прогона порч (К9); машина CI бывает
  медленнее до 1,5 раза — запас к 240 с считать с этим множителем.

## Шаги

- [x] T1 — открытие: STATUS, спека, задачи, диагноз.
- [x] T2 — красное: тесты A1800–A1809; на архиве коммита тестов — красные. 076fe33 — 17 из 19:
      A1805 ×2 зелёные (без прогонщика тоже код ≠ 0) — A1804, A1805 ждут в выводе причину
      «не доказала ничего», 30f857b — 19 из 19 красных. Первая сессия родителя без порчи (К5, К6):
      7fa02f5 — 4 красных из 22, остальные 18 — на коде 43629f4; f5d2fe2 — слова сбоя сбора.
      Находки чтения второй проверяющей (К2–К4): 16e95ed — 8 красных из 27; «код 1 без имени»
      зелёный и до правки, его держит ручная порча ветки. Ручные порчи прогонщика нашли ещё две
      дыры К4 — порядок у стража и другой упавший в повторе; по тесту на каждую, код не менялся.
      Проба CI (К7): срок стража по короткому списку — 61618bc, 1 красный из 30; правка — 14b4d7f.
- [x] T3 — код: `scripts/mutation_recheck.py`, `py_recheck` в `scripts/lint/mutation_verdict.sh`;
      запись `scripts/lint/adapted.json`; «Разбор» в `delivery/STACK-ACCEPTANCE.md` со строкой
      «Для канона». Тесты «Суда» (`test_mutation_shards.py`) — под новый путь. Зелёное на архиве
      aaaf68b с настоящим conftest и базой — 80 из 80 (два файла).
- [x] T4 — verify: гейт, хуки обеих стадий, доктор контура, скан; отчёт с дайджестом. Время — две
      пробы CI, числа — в отчёте, «Время (К9)».
- [x] T5 — сдача после чтения второй проверяющей: фаза, метрики §9, наблюдение §13.1, урок L483 —
      в `archive/INDEX.md`; перенос в архив этим же коммитом (§2.3a).
