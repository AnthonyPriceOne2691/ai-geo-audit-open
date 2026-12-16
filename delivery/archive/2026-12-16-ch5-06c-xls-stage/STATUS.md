# Active delivery status

- **slug:** ch5-06c-xls-stage
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
- **builder:** agent:xls-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-15T16:55:24Z)
- **human_ok_plan:** yes (by=agent:lead-session at=2026-12-15T18:58:05Z) — по `tasks.md`: плана нет, новый режим по слову владельца 2026-12-14
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest с базой и Redis: этап выпускает версию 1 одной фиксацией с шагом (A1017, A1018), остановка и срок посреди сборки (A1019), одна тревога о невыпущенном файле (A1020, A1021), стоп-лист из настройки (A1022), команда пересборки (A1023); тесты сверх спеки — по `tasks.md`
- **artifact_oracle:** n/a reason=выпущенную книгу открывает `openpyxl` и судит проверка собранного в тестах A1017 и A1023; на живом аудите файл выйдет, когда «файл» встанет в боевой список
- **ci-oracles:** deployed
- **worktree:** рабочая копия `open-ch5-06c`
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** docker-compose.yml
  <!-- Том стоп-листа виден только стеку: чтение файла в контейнере — джоба `stack`. Код этапа,
       команды и строку старта тесты исполняют целиком. -->
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч5.6в (`quality`) и первый запрос на слияние после него: джоба `stack` — копии worker живы с томом стоп-листа, живой подъём зелёный; `tests` — `test_reports_*` зелёные; порчи — не в сигнале
- **observe_until:** 2026-12-23 — 7 суток после слияния в main (слияние 2026-12-16 + 7)
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
