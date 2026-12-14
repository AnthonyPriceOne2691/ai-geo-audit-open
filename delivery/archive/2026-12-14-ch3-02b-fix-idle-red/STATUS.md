# Active delivery status

- **slug:** ch3-02b-fix-idle-red
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** S
  <!-- Правка одного рода в оракуле стека: красное готовности A513 называет итог правила жизни,
       старт жизни копии и регистрации реестра; сценарий Lua отдаёт время `death`. -->
- **kind:** bugfix
- **repro_test:** backend/tests/test_stack_oracle_worker.py::test_a513_idle_red_names_the_life_start_and_every_registration
- **diagnosis:** active/diagnosis.md
- **phase:** handoff
- **builder:** agent:worker-queue-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-14T12:42:35Z)
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет; класс S — мини-спека и тесты в tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest на модели стека: красное готовности A513 с итогом правила жизни, `StartedAt` и регистрациями реестра; сценарий Lua на Redis — время `death`
- **artifact_oracle:** `scripts/stack_oracle.py` — джоба `stack` CI: A512 и A513 зелёные
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-a513-red` (рабочее дерево клона открытого репозитория)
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
- **observe_signal:** джоба `stack` CI на main после слияния и на запросах переносов: A512 и A513 зелёные; если A513 краснеет, строка называет итог правила жизни, `StartedAt` и каждую регистрацию реестра — ключ, hostname, state, `death` временем или «-», `birth`
- **observe_until:** 2026-12-21 — неделя прогонов CI после слияния
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
