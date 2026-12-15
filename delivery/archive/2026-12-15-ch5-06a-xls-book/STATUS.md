# Active delivery status

- **slug:** ch5-06a-xls-book
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** M
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
- **builder:** agent:xls-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=human:owner at=2026-12-14T11:04:46Z)
  <!-- К10 — предел размера файла с отказом: слово владельца 2026-12-15T12:58:48Z;
       текст спеки с ним — подпись ведущей 2026-12-15T13:12:48Z. -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest без базы: книга из данных отчёта по «Виду файла» (A1000–A1003), ячейки и коды знаков (A1004, A1005), состав архива (A1006), проверка собранного (A1009), стоп-лист (A1010), без временных файлов (A1012), отказ файлу больше предела (A1810); тесты сверх спеки — по `tasks.md`
- **artifact_oracle:** n/a reason=книга в а из продукта не выходит: её выпускает этап Ч5.6в; образец файла владелец смотрит до слияния
- **ci-oracles:** deployed
- **worktree:** отдельный клон `ch5-06a` на вершине ch5-01a; черновая основа — копия `ch5-06`
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** none reason=книгу `reports.xls.build` и проверку `reports.readback.inspect` зовут только тесты: выпуск книги — этап Ч5.6в; модуль `reports` не импортирует ни один модуль `src` вне него, процессы api и worker — тоже
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
- **new_dependency:** openpyxl reason=независимое чтение книги в тестах (только группа разработки, в образ не идёт); рассмотрены своё чтение `reports/readback.py` — оно не независимо от писателя — и чтение без библиотеки — потому что тесту нужен сторонний читатель by=agent:lead-session
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч5.6а (`quality`) и первый запрос на слияние после него: `tests` — набор не меньше числа CI на вершине сдачи, тесты `test_reports_*` зелёные; порчи — не в сигнале
- **observe_until:** 2026-12-24 — неделя после слияния и два дня запаса: сигнал — строка `observe_signal` выше
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
