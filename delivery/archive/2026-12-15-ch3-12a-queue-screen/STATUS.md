# Active delivery status

- **slug:** ch3-12a-queue-screen
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, в репозиторий не входят)
- **class:** M
  <!-- Класс по работе: экран из готовых модулей клиента, темы и сеанса, без новых пакетов,
       адресов и узлов сети; мера — гейтом на вершине. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
  <!-- Новый режим (2026-12-14): критерии и тесты — spec.md и tasks.md, решения — decisions.md и
       описание PR. Ветка стоит на main `f87a5cb` (в нём Ч1.10а): открытие — перед тестами,
       код и тесты — как до переноса; гейт — с `--diff-base` этого main. -->
  <!-- Verify — 2026-12-15: весь набор, tsc и eslint на main, порчи «равнозначные» — заново до
       перекладки на main; дайджест и ревью рисков — `verify-report.md`; приёмку ведёт
       ведущая. -->
- **builder:** agent:front2-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-14T11:02:45Z)
  <!-- Спека — подписанная v0.4.6 (`8ad15a33ee5d`, yes (by=agent:lead at=2026-12-11T11:29:07Z)),
       чистая для открытого репозитория, с правкой строк 237 и A804: при одной странице листалки
       нет (`05d68a9662cd`). -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T09:54:06Z)
  <!-- Дайджест на `3c6585a`: 64 утверждения, без примера 8 — держатся. Края формы — по договору
       спеки: время — ISO 8601 в UTC до секунд с `Z`, доли секунды не по договору; `id` —
       безопасное целое, 2^53 − 1 годно. Отмена до запроса — обычная семантика сигнала; левый
       край — правило «Таблицы» в `UI_RULES.md`. После перекладки на main `f87a5cb` утверждения те же
       построчно. -->
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — Vitest и jsdom, подменный `fetch`: договор списка и время (A800, A809); запрос, таблица, пустота и сбой до данных (A801, A802, A805, A806, A811); временная рамка на главной странице (A855)
- **artifact_oracle:** frontend/scripts/check-dist.mjs
- **ci-oracles:** deployed
  <!-- Джоба `frontend` на каждом запросе; доля порч TS — на запросах, по изменённым файлам. -->
- **worktree:** отдельная рабочая копия `front-2` (вне репозитория)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** none reason=спека, «Уроки по путям», L236: у а проб нет, поведение держат тесты
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. Подпись объявления — окном
       `scripts/sign_irreversible.sh` по поставке: запускает ведущая, касается владелец. Новых
       пакетов, адресов сервера и платных вызовов нет. -->
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния (`quality`): `frontend` — набор Vitest не меньше числа CI вливания перед сдачей, A800–A802, A805, A806, A809, A811 и A855 зелёные, оракул сборки `check:dist` — без узла сети; порчи — не в сигнале (L315)
- **observe_until:** 2026-12-22 — неделя после слияния; днём слияния считала день сдачи; уедет — дату правлю при пересборке на main
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
