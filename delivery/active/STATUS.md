# Active delivery status

- **slug:** ch1-09a-pass-rights-session
  <!-- Ч1.9а «Пропуск, права и сеанс по HTTP» — одна функция по слову владельца 2026-12-14, со
       стражем записей хеша (A687) по решению ведущей 2026-12-14. Основа — черновая: ветка
       Ч1.8а до переноса на `fc35984`; после нового main со слитой Ч1.8а — перекладка под
       TZ=UTC и мера от main. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- L — вход и права: ворота пропуска, права на маршрутах, выход на всех устройствах, ревизия
       журнала действий, страж записей хеша пароля. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** implement
- **builder:** agent:ch1-09-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=human:owner at=2026-12-09T20:24:42Z)
  <!-- Подпись владельца под спекой Ч1.9; блок нового режима в начале spec.md — подпись ведущей
       2026-12-14T09:05:59Z. -->
- **human_ok_plan:** deferred (reason=новый режим по слову владельца 2026-12-14: плана нет, plan.md минимальный — уроки и отклонённые подходы; подпись до handoff — ведущей)
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest на настоящем Postgres 16 и тестовом Redis: ворота пропуска и права по HTTP, обходы маршрутов `create_app()` и оракул прав, продление и выход при условии, ревизия действий журнала и её откат подпроцессом `alembic`, страж записей хеша обходом кода
- **artifact_oracle:** `scripts/stack_oracle.py` — стек поднимается, migrate кладёт ревизию действий журнала под ролью миграций, api healthy; маршруты, ворота и права судят тесты на `create_app()`
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-ch1-09a`
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** backend/src/ai_geo_audit/api/, backend/migrations/versions/
  <!-- Ворота и права маршрутов — их отказ виден только запросом; ревизию действий журнала под
       настоящими ролями исполняет стек CI. -->
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. Подпись объявления — окно владельца по этой
       поставке; запускает ведущая. -->
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч1.9а (`quality`) и первый запрос на слияние после него: `tests` — набор не меньше числа CI на вершине сдачи, A650–A665, A686 и A687 зелёные; `stack` — migrate с ревизией действий журнала без красных
- **observe_until:** неделя после слияния — дату ставит сдача
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
