# Active delivery status

- **slug:** ch3-07-forecast
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- Функция целиком по слову владельца 2026-12-14: прогноз срока аудита по режиму — ключи
       срока, прогноз длительности, дата готовности, поля списка и карточки, маршрут формы,
       записанный при создании прогноз. -->
- **kind:** feature
- **phase:** handoff
- **builder:** agent:worker-queue-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-15T13:04:09Z)
  <!-- Подпись — на v0.2.4, sha256 8444bba5a06c; в ветке — её пересказ,
       sha256 49500eb2314e: ссылки на документы заказчика сказаны своими словами, критерии
       прежние (decisions, Д11). Владелец 2026-12-15T10:17:17Z — «да» паре «что видит заказчик» и
       значениям ключей: пара в v0.2.4 прежняя. Р1–Р8 — подпись ведущей
       2026-12-15T09:40:00Z. Значения ключей — в окружении сервера, в репозитории их нет. -->
- **human_ok_plan:** yes (by=agent:lead-session at=2026-12-15T14:15:35Z)
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest: примеры A1731–A1749 спеки на условных наборах ONE и TWO, с базой — на настоящем Postgres; HTTP-образцы — приложением сервиса
- **artifact_oracle:** `scripts/stack_oracle.py` — стек поднимается с ключами срока у api и worker, migrate кладёт ревизию колонки прогноза под ролью миграций, api healthy
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-ch3-07` (клон открытого репозитория из бандла корня)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** backend/migrations/versions/, docker-compose.yml
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** стенд и бой после слияния: у новых аудитов прогноз записан при создании (`forecast_seconds` не `NULL`); ждущий берётся захватом не позже своей даты, если идущие кончаются в срок; отказов старта «не задан `AUDIT_FORECAST_…`» в бою нет; сразу после выката прогноз срочного и экономного при пределе по умолчанию сверен с таблицей сроков ТЗ — ключи не перепутаны местами
- **observe_until:** 2026-12-23
  <!-- Срок — слово ведущей 2026-12-15; прежний — 2027-01-01. -->
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
