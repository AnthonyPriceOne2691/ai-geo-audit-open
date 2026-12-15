# Active delivery status

- **slug:** ch1-08b-login
  <!-- Ч1.8б «Вход и счётчик» — вторая сдача Ч1.8 «Вход без HTTP и первый админ»: вход ядром,
       окна попыток в Redis, сто неудач подряд, всплеск и тревоги входа, снятие окна в
       `user-reset`. Поставка — функция целиком по слову владельца 2026-12-14. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- L — вход и пароли: сверка хеша, отказ одними словами, предел попыток, закрытие учётки
       сотней неудач; ревизия базы. Чтение риска — третья проверяющая. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** implement
- **builder:** agent:hands-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=human:owner at=2026-12-14T11:04:46Z)
- **human_ok_plan:** deferred (reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md; подпись — к handoff)
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest на настоящем Postgres 16 и тестовом Redis: вход ядром, окна попыток, Redis недоступен, молчит и полон, тревоги в исходящих
- **artifact_oracle:** n/a reason=вход без маршрута; стек его не зовёт, по HTTP — Ч1.9б
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `ch1-05c` (вне репозитория); ветка — клон `b8-45` от main `70e150e`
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
- **observe_signal:** первый запрос на слияние после слияния Ч1.8б (`quality`): `tests` — набор не меньше, чем на вершине сдачи
- **observe_until:** неделя после слияния — дату ставит сдача
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
