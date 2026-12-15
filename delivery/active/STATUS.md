# Active delivery status

- **slug:** ch2-03-reference-sets-http
  <!-- Ч2.3 «Справочник и наборы по HTTP» — одна функция по слову владельца 2026-12-14. Основа —
       вершина сдачи Ч1.9а до её слияния: маршруты стоят на воротах и правах Ч1.9а, ревизия
       действий правок идёт за ревизией Ч1.9а. После слияния Ч1.9а — перенос на main под TZ=UTC
       и мера от main. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- L — права на маршрутах записи справочника и наборов, журнал правок в одной транзакции с
       записью, предел правок под замком строки учётки, ревизия списка действий журнала. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** implement
- **builder:** agent:ch1-09-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-14T11:18:17Z)
  <!-- v0.3.1 подписал владелец 2026-12-14T11:04:46Z в пакете спек, часть 2; v0.3.2 — правка
       строки PR о `store.py` сборкой «было → станет», подпись ведущей. -->
- **human_ok_plan:** deferred (reason=новый режим по слову владельца 2026-12-14: плана нет, plan.md минимальный — уроки и отклонённые подходы; подпись до handoff — ведущей)
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest на настоящем Postgres 16 и тестовом Redis: маршруты справочника и наборов на `create_app()`, матрицы «роль × адрес», строка журнала в одной транзакции с записью и откат при её сбое, предел правок с двумя записями разом, ревизия действий правок и её откат подпроцессом `alembic`; vitest клиента фронта — причины `rejected` и `Retry-After`
- **artifact_oracle:** `scripts/stack_oracle.py` — стек поднимается, migrate кладёт ревизию действий правок под ролью миграций, api healthy; маршруты, права, журнал и предел судят тесты на `create_app()`
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-ch2-03`
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** backend/src/ai_geo_audit/api/, backend/migrations/versions/
  <!-- Права маршрутов и предел правок — их отказ виден только запросом; ревизию действий правок
       под настоящими ролями исполняет стек CI. -->
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. Подпись объявления — окно владельца по этой
       поставке; запускает ведущая. -->
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч2.3 (`quality`) и первый запрос на слияние после него: `tests` — набор не меньше числа CI на вершине сдачи, A1190–A1219 зелёные; `stack` — migrate с ревизией действий правок без красных
- **observe_until:** неделя после слияния — дату ставит сдача
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
