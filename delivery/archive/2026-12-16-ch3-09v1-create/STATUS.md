# Active delivery status

- **slug:** ch3-09v1-create
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, в репозиторий не входят)
- **class:** M
  <!-- Ч3.9в1 — создание аудита по HTTP: маршрут `POST /api/audits`, ключ запроса с таблицей
       `request_keys` (ревизия 0027), все причины отказа разом, параметры обхода по роли, звонок
       очереди после фиксации. Пакетов новых нет. Список, карточка и форма — уже слиты. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
- **builder:** agent:ch3-09-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-16T10:21:21Z)
  <!-- Спека v0.1 `14e3d1fe3555` (у `0f83bcb1e86c` — другой номер ревизии в «Откате»).
       Предмет и примеры A971–A977, A979–A981 подписаны в спеке Ч3.9
       2026-12-11; подпись — на пять отличий от неё в конце `spec.md`. Шесть строк слов экрана —
       в списке владельцу, слияние они не держат. -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest на настоящих Postgres 16 и Redis: ключ запроса и его таблица, создание под ключом, причины разом, маршрут у трёх ролей, гонки под замком, сбои до и после фиксации, недоступный Redis (A971–A977, A979–A981); образцы отказов — те же у сервиса и клиента
- **artifact_oracle:** `scripts/stack_oracle.py` — на поднятом стеке через web: вход, создание и его повтор одним ключом, взятие воркером, список и карточка (A971, A972)
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-ch3-11-form`, ветка `ch3-09v1-create`
  <!-- Тесты бэкенда — только со своими `TEST_DATABASE_URL` и `TEST_REDIS_URL`, контейнеры с `--rm` и
       tmpfs, по заявке на машину; база — по хешу пути копии. -->
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
  <!-- Порядок слияния: после Ч3.11 (форма и общее правило обхода) и всей очереди 16.12. Номер
       ревизии — 0027 от головы цепочки 0026. Стык с Ч5.1в, она тоже правит
       `audits/create.py`: незаданный ключ её настроек — `AuditUnsetError`, и ключ — в параметры
       `test_an_unset_settings_key_is_its_own_class`; делает тот, кто сливается вторым. -->
- **runtime_paths:** backend/migrations/versions/
  <!-- Новая таблица с внешними ключами на `users` и `audits`; исполнение — `migrate` в джобе `stack`
       и тесты вверх-вниз-вверх на настоящем Postgres. -->
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. -->
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч3.9в1 (`quality`): `tests` — A971–A977 и A979–A981 зелёные, `stack` — шаг «вход, создание, список и карточка аудита через web» зелёный; после выката — «Запустить» на экране создаёт аудит, в журнале api нет «звонок не ушёл»
- **observe_until:** 2026-12-24 — неделя после слияния; слияние уедет позже — дата правится на его вершине
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
