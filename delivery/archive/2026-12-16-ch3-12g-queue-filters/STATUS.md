# Active delivery status

- **slug:** ch3-12g-queue-filters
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
       описание PR. Первая сдача — г1 «Статус, режим, набор»; г2 «Кто запустил» — отдельной
       поставкой после Ч3.9в2. Ветка — от вершины, где уже есть Ч3.12б, Ч3.9а, Ч2.3 и Ч2.5. -->
- **builder:** agent:front2-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-15T16:58:10Z)
  <!-- Спека v0.2 (`9e71932672f0`) подписана для г1. В файле — она же с шапкой подписанной версии и
       без вариантов решения владельца о г2: правила и примеры г1 не менялись (`decisions.md`). -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — Vitest и jsdom, подменный `fetch`, поддельные часы: запрос и ряд отборов (A1897, A1898), смена отбора и вида (A1899, A1900), пусто и сброс (A1901), опрос и возврат (A1902, A1903), список наборов и его сбой (A1904, A1905), числа всей очереди (A1906); раскладка — правилами с диска и пробой в Chrome без окна (A1907)
- **artifact_oracle:** frontend/scripts/check-dist.mjs
- **ci-oracles:** deployed
  <!-- Джоба `frontend` на каждом запросе; доля порч TS — на запросах, по изменённым файлам. -->
- **worktree:** отдельная рабочая копия `front-2` (вне репозитория)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** frontend/src/audits/
  <!-- Раскладку отборов, ширину страницы и контраст jsdom не видит: пробой в Chrome без окна на
       `vite preview` сборки вершины (A1907, L264); блок «Исполнение рисковых путей» — в
       verify-report. -->
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. Подпись объявления — окном
       `scripts/sign_irreversible.sh` по поставке: запускает ведущая, касается владелец. Новых
       пакетов, адресов сервера и платных вызовов нет. -->
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния (`quality`): `frontend` — набор Vitest не меньше числа CI вливания перед сдачей, A1897–A1907 зелёные, оракул сборки `check:dist` — без узла сети; порчи — не в сигнале (L315)
- **observe_until:** 2026-12-23 — неделя после слияния 16.12; уедет — дата правится на вершине слияния
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
