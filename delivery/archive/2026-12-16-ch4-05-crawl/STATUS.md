# Active delivery status

- **slug:** ch4-05-crawl
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- Функция целиком по слову владельца 2026-12-14: этап «обход» исполнителя — цикл обхода
       сайта до лимита, пачки с отметкой, продолжение после обрыва, здоровье сайта, вес копий. -->
- **kind:** feature
- **phase:** handoff
- **builder:** agent:worker-queue-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-16T13:02:21Z)
- **human_ok_plan:** yes (by=agent:lead-session at=2026-12-16T10:34:30Z)
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest: примеры A1711–A1730 спеки на настоящем Postgres и Redis, сайт — подменой транспорта клиента защиты, без сети; до зависимостей засев тестов падает с причиной «зависимость не в main»
- **artifact_oracle:** `scripts/stack_oracle.py` — стек поднимается, migrate кладёт ревизию записи обхода под ролью миграций, api healthy
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-ch4-05` (клон открытого репозитория из бандла корня)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** backend/migrations/versions/
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния (`quality`): джоба `tests` — A1711–A1730 и страж списка этапов зелёные, джоба `stack` — migrate кладёт ревизию записи обхода под ролью миграций. В бою обхода не видно, пока список этапов пуст: причину конца у каждого обхода и отсутствие повторных запросов смотрит отдельная правка, что внесёт этап
- **observe_until:** 2026-12-23 — 7 суток после слияния в main (слияние 2026-12-16 + 7)
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
