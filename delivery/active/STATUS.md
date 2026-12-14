# Active delivery status

- **slug:** ch1-06a2-fix-env-names
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** S
  <!-- Правка одного рода в живом шаге выката: числа A182 — из блока «сервер» образца, а не
       литералами, и тесты шага без root. -->
- **kind:** bugfix
- **repro_test:** backend/tests/test_deploy_live.py::test_a182_live_env_init_counts_the_names_of_the_clone_sample
- **diagnosis:** active/diagnosis.md
- **phase:** implement
- **builder:** agent:worker-queue-session
- **verifier:** agent:lead-session
- **human_ok_spec:** deferred (reason=мини-спека — tasks.md; подпись ведущей — на verify)
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет; класс S — мини-спека и тесты в tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest шага `env-init` живого прогона без root: подставной `deploy.py`, блок «сервер» образца клона и малый образец
- **artifact_oracle:** `scripts/deploy_live.py` — джоба `stack` CI: шаг «A182 env-init на чистых корнях» зелёный при 27 именах блока
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-a513` (рабочее дерево клона открытого репозитория)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** none reason=правка живого шага выката в CI и его теста; путей исполнения продукта поставка не трогает
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — push ветки правки)
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** джоба `stack` CI на main после слияния и на запросах переносов: шаг «A182 env-init на чистых корнях» — «ок», строки «имён в файле сервера» в журнале джобы нет
- **observe_until:** 2026-12-21 — неделя прогонов CI после слияния
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
