# Active delivery status

- **slug:** ci-recheck-per-mutant
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** S
  <!-- Самопроверка Python гейта порч — свой прогонщик по одной порче вместо `mutmut run`.
       Задание ведущей 2026-12-15 по пробе CI и записке второй проверяющей (вариант В).
       Класс S — решение ведущей 2026-12-15 при предупреждении гейта §2.2b (3 файла, 702 строки):
       правка одной функции гейта и свой скрипт на 258 строк, остальное — тесты; чтение риска и
       проба CI есть. -->
- **kind:** bugfix
- **repro_test:** backend/tests/test_mutation_recheck.py::test_a1808_py_recheck_runs_the_runner_not_mutmut_run
- **diagnosis:** active/diagnosis.md
- **phase:** implement
  <!-- Открыта 2026-12-15: ветка `ci-recheck-per-mutant` от вершины «Суда самопроверки» ff967a9
       (временно). После слияния пределов и «Суда» — перекладка на main. -->
- **builder:** agent:front3-session
- **verifier:** agent:lead-session
- **human_ok_spec:** deferred (reason=К2, К3, К4, К9, К10 и строка A1800 правлены после подписи 11:20:20Z по чтению второй проверяющей; новая подпись ведущей ждётся)
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет; класс S — спека и тесты в tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest прогонщика на подставном дереве `mutants/` (порчи, статистика mutmut, подставной conftest с правилом баз A281) и `py_recheck` с подставным mutmut
- **artifact_oracle:** `scripts/lint/check_mutation_gate.sh` — шаги «Mutation testing» долей Python в CI запроса: самопроверка доли 2 укладывается в 240 с
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-front-3` (вне репозитория)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** none reason=самопроверка гейта порч, свой скрипт гейта и тесты; путей исполнения продукта поставка не трогает
- **irreversible_surfaces:** none reason=сдача сама не публикует и не выкатывает: выкладка запроса, CI и слияние — шаги ведущей
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** шаги «Mutation testing» долей Python в CI на main после слияния: самопроверка укладывается в 240 с; «не подтвердила» и «не доказала ничего» называют порчу и статус
- **observe_until:** неделя после слияния — дату ставит сдача
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
