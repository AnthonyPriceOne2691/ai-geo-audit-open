# Active delivery status

- **slug:** ch2-04-reference-screen
  <!-- Ч2.4 «Экран справочника и порогов»: таблица и карточка справочника, правка важности, доли
       и порогов пачкой с «было — станет». Ветка — на main с Ч2.3: без
       её маршрутов экран отвечал бы «нет такого адреса». -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** M
  <!-- Класс M: экран на договоре Ч2.3 — без базы, сети, секретов и новых пакетов; запись — только
       через маршруты Ч2.3. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
  <!-- Verify — 2026-12-14: отчёт с дайджестом утверждений, уроки по путям — в plan.md. -->
  <!-- Новый режим по слову владельца 2026-12-14: спека — критерии приёмки и тесты, плана нет,
       решения и итоги — строкой в описании PR. -->
- **builder:** agent:front-session
- **verifier:** agent:lead-session
  <!-- Приёмка — тесты, CI и одно чтение рискованной части; читающую назначает ведущая. -->
- **human_ok_spec:** yes (by=human:owner at=2026-12-14T11:04:46Z)
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — Vitest и jsdom, подменный `fetch`: вид ответов справочника и карточки, таблица и слова (A1650, A1651); пустой справочник и право правки (A1652, A1653); проверка числа до отправки и тело правки (A1654, A1655); отказы записи по видам договора Ч2.3 (A1656, A1657); двойное нажатие (A1658); что не уходит наружу (A1659); вид таблицы токенами и правило слоя `reference-screen` (A1660); место во временной рамке (A1661)
- **artifact_oracle:** frontend/scripts/check-dist.mjs
- **ci-oracles:** deployed
  <!-- Джоба `frontend` на каждом запросе; доля порч TS — на запросах, по изменённым файлам. -->
- **worktree:** отдельная рабочая копия открытого репозитория
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** frontend/src/
  <!-- Вид таблицы на ширине телефона (ярусы с подписями колонок) и в двух схемах jsdom не видит:
       проба в Chrome без окна на копии вершины до сдачи, окно пробы назначает ведущая. -->
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. -->
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч2.4 (`quality`): `frontend` — набор Vitest не меньше числа CI на вершине сдачи, A1650–A1661 зелёные, оракул сборки `check:dist` — без узла сети
- **observe_until:** 2026-12-24 — неделя после слияния и запас: сигнал — строка `observe_signal` выше
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
  <!-- Пределы — по слову владельца 2026-12-14 (новый режим). Мера — `net_loc` гейта против базы
       ветки. -->
- **waivers:** none
