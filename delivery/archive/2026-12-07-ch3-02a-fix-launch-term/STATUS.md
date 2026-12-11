# Active delivery status

- **slug:** ch3-02a-fix-launch-term
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git; ревизия 212443d)
- **class:** S
  <!-- Класс S, kind bugfix — решение ведущей 2026-12-07 по образцу
       `2026-11-23-ch1-06a1-fix-mutants-root`: правка одного рода в тестовой обвязке Ч3.2а —
       помощник `workertools.untraced()` и две строки тестов (A506 (5), A501 (4)). Мини-спека — в
       tasks.md. Проверяющая — ведущая. -->
- **kind:** bugfix
- **repro_test:** backend/tests/test_worker_health.py::test_a506_command_on_a_closed_port_and_a_silent_queue
  <!-- Красный — под `taskpolicy -b` с `pytest --cov` на коде main: 6,916 с при границе 6
       (2026-12-07T12:35:49Z), та же строка, что в CI 47814385782 (6,029 с). После правки — зелёный в
       тех же условиях (diagnosis.md). -->
- **diagnosis:** active/diagnosis.md
- **phase:** handoff
  <!-- Открытие 2026-12-07: ветка `ch3-02a-fix-launch-term` — от main `938848e`. Окно подписи
       необратимого — коммит ведущей `ff4906d`; фаза implement — до кода. Фаза verify — коммитом
       исполнителя с отчётом; вердикт — коммитом проверяющей поверх (`67fe201`). Сдача — коммитом
       исполнителя 2026-12-07, перенос в архив тем же коммитом. -->
- **builder:** agent:worker-queue-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=human:owner at=2026-12-07T12:51:22Z)
  <!-- Подпись владельца 2026-12-07 — одним списком ведущей с v5 Ч3.2б: мини-спека — tasks.md,
       строки 3–40, sha256 `bc575b03cc5e`. Вносит исполнитель коммитом открытия — решение ведущей. -->
- **human_ok_plan:** n/a
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest: тест-повтор — команда здоровья подпроцессом против молчащего «Redis», время «от запуска» — на окружении без `COVERAGE_*`; A501 (4) входа воркера — так же
- **artifact_oracle:** n/a reason=поставка ничего не собирает: правка тестов
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `worker-queue`
  <!-- Копия полосы «Воркер и очередь». Тесты — со своими `TEST_DATABASE_URL` и `TEST_REDIS_URL`
       (127.0.0.1:5493 и 127.0.0.1:6493, проект compose `aga-wq`). -->
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **waivers:** none
- **runtime_paths:** none reason=правка тестов; путей исполнения, чей отказ не виден тестам, поставка не трогает
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** прогоны CI после слияния — на main и на запросах: A506 (5) и A501 (4) зелёные, в том числе в джобах `tests` дольше 800 с; строк `assert … <= 6` и `assert … <= 7` у этих тестов в журналах нет
- **observe_until:** 2026-12-14 — неделя прогонов CI после слияния
  <!-- Срок — от сдачи 2026-12-07, в расчёте на слияние в тот же день (решение ведущей). -->
- **circuit_breakers:** max_loc_diff=2500 max_files_touched=50
  <!-- Предел 2500 строк вместе с тестами и 50 файлов — слово владельца 2026-11-19. Прогноз — около
       30 по мере (× 3 у тестов), файлов — три тестовых и документы поставки. -->
