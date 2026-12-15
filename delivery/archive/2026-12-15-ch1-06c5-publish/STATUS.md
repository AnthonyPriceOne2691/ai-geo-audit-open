# Active delivery status

- **slug:** ch1-06c5-publish
  <!-- 6в-5 «Публикация, памятка и наблюдения» — срезы 4–5 подписанной 6в: A180, A195 (вторая),
       A213, A23. Новый режим 14.12: поставка — функция целиком; спека — критерии и тесты; план,
       tasks, verify-report и eval-smoke — короткие, под гейт (решение ведущей 2026-12-14). -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- L — публикация образов с правом записи в реестр и выкат: чтение риска — третья
       проверяющая (выкат, сеть и права). -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
  <!-- Открытие 2026-12-14 от main `fc35984` открытого репозитория; main `70e150e` с 6в-4в влит
       2026-12-15 (`8219abf`), T3 и T6 — поверх. -->
- **builder:** agent:hands2-session
- **verifier:** agent:reviewer3-session
- **human_ok_spec:** yes (by=human:owner at=2026-11-20T08:32Z)
- **human_ok_plan:** yes (by=human:owner at=2026-11-20T08:32Z)
  <!-- Строки примеров 6в (A180, A195, A213, A23) и план 6в со срезами 4–5 подписаны владельцем
       2026-11-20T08:32Z; новых строк нет (решение ведущей 2026-12-14). Первая публикация пакетов
       — словом владельца отдельным пунктом в часовое окно. -->
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest без Docker и без сети наружу: разбор `publish.yml`, публикация оракула и репетиция по реестру на подставных командах, разбор и суд команд памятки
- **artifact_oracle:** `scripts/stack_oracle.py` — джоба `stack` на запросе на слияние: команды разовых наблюдений из памятки и восстановление копии по её рецепту в шаге живого подъёма; джоба `publish` на main: push проверенных образов и репетиция по реестру
- **ci-oracles:** deployed
- **worktree:** отдельный клон `open-6c5` (вне репозитория)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **waivers:** none
- **runtime_paths:** deploy/**, scripts/**, .github/workflows/**
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** `file_length_baseline.txt` [exemption] `deploy/deploy.py` 3064 → 3070 — снимок равен длине файла (A290), в пределах слова владельца 2026-12-07 (потолок 3100); +6 — вход `up --rehearsal` с дайджестами
- **observability:** 1
- **observe_signal:** первый push в main после слияния 6в-5 — джоба `publish`: строка итога с дайджестами обоих образов и «репетиция по реестру — ок»; затем `docker pull` без входа по слову владельца о публичности пакетов
- **observe_until:** 2026-12-23 — неделя после слияния 6в-5 (сдача 2026-12-15): первая джоба
  `publish` на main и скачивание образов без входа (`observe_signal`)
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
