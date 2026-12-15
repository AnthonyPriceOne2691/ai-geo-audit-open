# Active delivery status

- **slug:** ch4-07a1-browser
  <!-- Ч4.7а1 — первая половина Ч4.7а «Служба браузера» спеки Ч4.7 (v0.3.2) по разрезу под предел
       6000 (строка разреза — в шапке spec.md): образ, протокол, вход, служба, профиль seccomp
       (К1, К3–К6; A1431–A1435, A1502). Служба в стеке, стенд, сброс и выкат — Ч4.7а2. Ветка
       `ch4-07a1-browser` — от main `9386943` открытого репозитория. Тесты — доля а1 набора r2,
       подписанного ведущей вместе со спекой. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- L: новая служба с Chromium в своём образе, узкий протокол и вход по ключу поколения,
       профиль seccomp; новые пакеты — Playwright из PyPI и chromium из Debian по слову владельца
       2026-12-14. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
  <!-- Новый режим по слову владельца 2026-12-14: спека — критерии приёмки и тесты, плана нет,
       решения и итоги — строкой в описании PR. -->
- **builder:** agent:parts-4-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-14T11:18:17Z)
  <!-- Спека v0.3.1 и фразы — подпись владельца 2026-12-14T11:04:46Z; v0.3.2 и тесты r2 — подпись
       ведущей: защиты строже подписанного, по замечаниям третьей проверяющей (decisions).
       Разрез Ч4.7а на а1 и а2 — подпись ведущей 2026-12-14T11:43:35Z (строка в spec.md).
       Правки спеки парами «было → станет» — подпись ведущей 2026-12-14T13:20:31Z: строка 15
       (тесты меток — в `test_ci_marks.py`, пара cd640fe1a64a) и К1 с A1431 (chromium без
       версии, пара fcc62b4c04ef) — текст слова владельца 2026-12-14T11:04:46Z: Chromium из
       trixie-security — текущая версия при сборке; спека после пар — f79e376ff8a4.
       Третья пара К1 — «версия и дата — строкой в описании PR» из того же слова владельца
       (пара 53e5df176583) — подпись ведущей 2026-12-14T13:30:39Z; спека — c04c1587d465. -->
- **human_ok_plan:** yes (by=agent:lead-session at=2026-12-15T08:54:42Z)
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest: образ, протокол и вход по ключу поколения, служба с подставным и настоящим Chromium, профиль seccomp (A1431–A1435, A1502); тесты с Chromium (`-m chromium`) — своим шагом CI против Chromium образа службы
- **artifact_oracle:** `scripts/image_scan.py` — образ `browser` собирается в CI и проходит скан с порогом образов стека
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия открытого репозитория
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
  <!-- Пробы открытия — контейнеры и загрузки по «можно» ведущей; профиль AppArmor — по пробе на
       раннере CI: файл профиля и его тест — здесь (К6), загрузка на сервер — Ч4.7а2 (К9),
       строкой ведущей и владельцу до кода. -->
- **runtime_paths:** deploy/**, .github/workflows/
  <!-- Два пути: образ и профиль seccomp службы (`deploy/browser/`, `deploy/seccomp_browser.py`),
       сборка и скан образа и шаг Chromium в CI (`.github/workflows/`). Compose — Ч4.7а2. -->
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. Подпись объявления — окном владельца на
       поставку; окна просит ведущая. -->
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч4.7а1 (`quality`): основной pytest без метки `chromium`, шаг Chromium зелёный; образ `browser` собран и прошёл скан
- **observe_until:** 2026-12-22 — неделя прогонов CI на main после слияния Ч4.7а1: джоба `tests` с шагом Chromium, сборка и скан образа `browser`
- **new_dependency:** playwright reason=управление Chromium службы browser: только группа `browser` в образе службы, chromium — пакет Debian по пути к файлу, без `playwright install`; рассмотрены браузер в worker и клиент с `connect` к серверу Playwright (spec.md, «Отклонённые подходы», 1–2), Chromium с CDN Playwright (decisions.md) by=human:owner (по слову владельца 2026-12-14)
  <!-- chromium — пакет Debian trixie-security текущей версии при сборке, версия — в журнале
       сборки; шрифты — пакеты Debian с версией в `Dockerfile` (по слову владельца
       2026-12-14); pytest и pytest-asyncio группы `browser-test` — уже в замке, версии те же. -->
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
  <!-- Пределы — по слову владельца 2026-12-14 (новый режим). Мера — `net_loc` гейта против базы
       ветки; прогноз спеки на всю Ч4.7а — около 4166 в центре и 5237 сверху, мера красного
       коммита всей Ч4.7а — 4366 одних тестов, отсюда разрез; прогноз а1 — около 3300. -->
- **waivers:** none
