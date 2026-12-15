# Active delivery status

- **slug:** ch3-12b-queue-card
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
       описание PR. Ветка стоит на сдаче Ч2.5 `7d28ee5` (внутри — Ч3.12а, Ч2.3 и Ч2.4): открытие —
       перед тестами; что изменил перенос — `decisions.md`.
       Verify — 2026-12-15: весь набор, tsc и eslint, широкий набор порч и проба в браузере — на
       вершине переноса; дайджест и ревью рисков — `verify-report.md`; приёмку ведёт ведущая. -->
- **builder:** agent:front2-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-14T11:02:45Z)
  <!-- Спека — подписанная v0.4.6 (`8ad15a33ee5d`, yes (by=agent:lead at=2026-12-11T11:29:07Z)),
       чистая для открытого репозитория, с правкой строк 237 и A804: при одной странице листалки
       нет (`05d68a9662cd`). В файле — она же без даты вехи и вариантов решений владельца
       (`f0f2b8e43934`): правила и примеры не менялись, запись — `decisions.md`. -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — Vitest и jsdom, подменный `fetch`, поддельные часы: числа и страницы (A803, A804, A814, A815), опрос и сбои (A807, A808), слои (A813), тени и шапка (A816, A850), карточка (A817–A820, A852–A854), ярусы и перенос — правилами с диска (A810, A829); вид — пробой в Chrome без окна
- **artifact_oracle:** frontend/scripts/check-dist.mjs
- **ci-oracles:** deployed
  <!-- Джоба `frontend` на каждом запросе; доля порч TS — на запросах, по изменённым файлам. -->
- **worktree:** отдельная рабочая копия `front-2` (вне репозитория)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** frontend/src/audits/
  <!-- Раскладку таблицы на телефоне, обрезку домена и перенос в карточке jsdom не видит: пробой в
       Chrome без окна на `vite preview` сборки вершины (A810, A829, L264); блок «Исполнение
       рисковых путей» — в verify-report. -->
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. Подпись объявления — окном
       `scripts/sign_irreversible.sh` по поставке: запускает ведущая, касается владелец. Новых
       пакетов, адресов сервера и платных вызовов нет. -->
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния (`quality`): `frontend` — набор Vitest не меньше числа CI вливания перед сдачей, A803, A804, A807, A808, A810, A813–A820, A850 и A852–A854 зелёные, оракул сборки `check:dist` — без узла сети; порчи — не в сигнале (L315)
- **observe_until:** 2026-12-23 — неделя после слияния: оно — вечером дня сдачи или утром следующего; уедет позже — дата правится на вершине слияния
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
