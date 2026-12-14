# Active delivery status

- **slug:** ch3-02b-fix-idle-life
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** S
  <!-- Правка одного рода в оракуле стека: готовность A513 — по регистрации этой жизни контейнера
       (помощник и вызов) и её тесты на модели стека. -->
- **kind:** bugfix
- **repro_test:** backend/tests/test_stack_oracle_worker.py::test_a513_one_copy_killed_by_a512_is_idle_by_the_registration_of_its_life
- **diagnosis:** active/diagnosis.md
- **phase:** implement
- **builder:** agent:worker-queue-session
- **verifier:** agent:lead-session
- **human_ok_spec:** deferred (reason=мини-спека — tasks.md; подпись ведущей — на verify)
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет; класс S — мини-спека и тесты в tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest на модели стека: шаги A512 и A513 при одной копии worker, как в CI, и правило жизни регистрации на ключах прежней и этой жизни
- **artifact_oracle:** `scripts/stack_oracle.py` — джоба `stack` CI: стек без числа копий worker, A512 и A513 зелёные
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-a513` (рабочее дерево клона открытого репозитория)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** none reason=правка оракула стека и его теста; путей исполнения продукта поставка не трогает
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — push ветки правки)
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** джоба `stack` CI на main после слияния и на запросах стража и переносов: A512 и A513 зелёные при одной копии worker; строки «живых регистраций 2» в журналах джобы нет
- **observe_until:** 2026-12-21 — неделя прогонов CI после слияния
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
