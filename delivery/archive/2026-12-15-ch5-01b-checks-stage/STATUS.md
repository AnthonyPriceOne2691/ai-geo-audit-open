# Active delivery status

- **slug:** ch5-01b-checks-stage
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** M
  <!-- Поставка — функция целиком (новый режим по слову владельца 2026-12-14): ревизия итогов,
       запись под замком задачи, этап исполнителя и сводка — одним PR. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
- **builder:** agent:rules-7d-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-15T14:08:09Z)
  <!-- Спека `02cfb5d405d7`: с парой о ключах правила оценки — их ставит Ч5.1а. Прежняя подпись
       ведущей — 2026-12-14T09:20:56Z. -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest: ревизия и ограничения итогов, запись под замком задачи, этап с продолжением с места, сводка, сверка области правила (примеры A750–A764)
- **artifact_oracle:** `scripts/stack_oracle.py` — стек поднимается, api healthy; живой шаг — нет: этапа в бою нет до Ч4.5 (`eval-smoke.md`)
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия — клон открытого репозитория из бандла main от ведущей
  <!-- Тесты — только со своими `TEST_DATABASE_URL` и `TEST_REDIS_URL`: свои контейнеры на 5478 и
       6478, порты — только `127.0.0.1`, в слоте центра. -->
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** backend/migrations/versions/0020_check_results.py
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. Ревизия итогов: её откат после первых записей
       в бою снимает таблицы с выводами — это строка README и окно необратимого на выкате.
       Подпись объявления — окном владельца на эту поставку, окна просит ведущая. -->
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния (`quality`): `tests` зелёный, набор не меньше числа CI вершины сдачи — в сообщении сдачи
- **observe_until:** 2026-12-22 — 7 суток после слияния в main (дата слияния по UTC + 7)
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
