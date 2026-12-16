# Active delivery status

- **slug:** ch1-12b-settings-keys
  <!-- Ч1.12б «Настройки и ключи по HTTP, смена мастер-ключа» — одна функция по новому режиму.
       Основа — вершина ночной цепочки 2026-12-15 `2fc6e6a` (слово ведущей): main, каким он
       станет, когда цепочка пройдёт CI. Номер ревизии — 0024, по голове 0023 основы. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- L — ключи платных сервисов по HTTP, пароль ещё раз перед их сменой, перешифровка всех ключей
       новым мастер-ключом, ревизия перечня действий журнала. Чтение риска — третья проверяющая. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
- **builder:** agent:hands-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-15T17:46:17Z)
- **human_ok_plan:** yes (by=agent:lead-session at=2026-12-15T16:51:13Z)
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest на настоящем Postgres 16 и тестовом Redis: маршруты настроек и ключей на `create_app()`, матрицы «учётка × адрес», пароль ещё раз и окна попыток, журнал и предел в одной транзакции с записью, правки разом под замком, команда `ops.settings` в процессе и подпроцессом
- **artifact_oracle:** `scripts/stack_oracle.py` — стек поднимается, migrate кладёт ревизию действий под ролью миграций, api healthy; смену мастер-ключа на поднятых api и двух копиях worker держит живая проба до сдачи
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия (вне репозитория)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** backend/src/ai_geo_audit/api/, backend/src/ai_geo_audit/ops/, backend/migrations/versions/
  <!-- Пути, чей отказ виден только исполнением: маршруты на стеке, команда после перезапуска
       процессов, ревизия. `settings/`, `access/` и `storage/locks.py` держат тесты. -->
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч1.12б (`quality`) и первый запрос на слияние после него: `tests` — набор не меньше числа CI на вершине сдачи, A1860–A1884, A1933 и A1934 зелёные; `stack` — migrate с ревизией действий настроек и ключей без красных
- **observe_until:** 2026-12-23
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
