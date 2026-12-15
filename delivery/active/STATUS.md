# Active delivery status

- **slug:** ci-recheck-killed-only
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** S
  <!-- Правка одного рода в суде самопроверки гейта порч (`recheck_judge`): подтверждает только
       убитый по правилу основного счёта. Задание ведущей 2026-12-15, находка второй
       проверяющей. -->
- **kind:** bugfix
- **repro_test:** backend/tests/test_mutation_shards.py::test_a1791_python_recheck_without_kill_is_not_judged
- **diagnosis:** active/diagnosis.md
- **phase:** verify
  <!-- Открыта 2026-12-15: ветка `ci-recheck-killed-only` от main 70e150e. Слияние — после
       запроса пределов: оба трогают `scripts/lint/adapted.json`. -->
- **builder:** agent:front3-session
- **verifier:** agent:lead-session
- **human_ok_spec:** deferred (reason=спека правлена после подписи 2026-12-15T09:39:05Z: путь вне репозитория — словами; ждёт новой подписи ведущей)
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет; класс S — спека и тесты в tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest гейта порч без сети и базы: `recheck_judge` со статусами перепрогона по половинам, `py_recheck` и `ts_recheck` с подставными mutmut и Stryker
- **artifact_oracle:** `scripts/lint/check_mutation_gate.sh` — шаги «Mutation testing» долей и сумм в CI запроса: самопроверка зелёная только на убитых
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-front-3` (вне репозитория)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** none reason=правка суда самопроверки гейта порч и его тестов; путей исполнения продукта поставка не трогает
- **irreversible_surfaces:** none reason=сдача сама не публикует и не выкатывает: выкладка запроса, CI и слияние — шаги ведущей
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** шаги «Mutation testing» долей Python и TS в CI на main после слияния: самопроверка — «живых нет» только при убитых; строки «не подтвердила» в журналах нет или она называет порчу и статус
- **observe_until:** неделя после слияния — дату ставит сдача
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
