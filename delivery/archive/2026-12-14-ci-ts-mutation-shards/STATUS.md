# Active delivery status

- **slug:** ci-ts-mutation-shards
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** S
  <!-- Малая поставка CI до Ч5.8а (решение ведущей 2026-12-11): порчи TS — записями матрицы долей,
       сумма TS — в `mutation`; код — `quality.yml` и тесты контракта, мера плана ≈+94. Спеку и
       план подписала ведущая; спеку читала четвёртая, план — вторая. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
  <!-- Открыта 2026-12-11: ветка `ci-ts-mutation-shards` — от вершины `9e46cb7` (decisions); в
       main нового репозитория — переносом по очереди ведущей. Verify 2026-12-14: CI 1 и CI 2
       запроса №5, разбор ложного убийства T5 — `verify-report.md`. -->
- **builder:** agent:front3-session
- **verifier:** agent:lead-session
  <!-- Назначена вторая 2026-12-11 (читала план); ведущая переназначила 2026-12-14, как в сдачах
       14.12 по новому режиму: приёмка — тесты, CI и приёмка ветки переноса r5. -->
- **human_ok_spec:** yes (by=agent:lead at=2026-12-11T10:37:06Z)
  <!-- Спека v0.2 `2f5608444716` побайтно; «да» четвёртой на правки [М]1–[М]6. Вида владельца
       нет: время, воркеры и пороги прежние, проверки только добавляются. -->
- **human_ok_plan:** yes (by=agent:lead at=2026-12-11T11:06:44Z)
  <!-- Подписан v0.2 `0dcde1b2b749` («годен» второй после [М]1–[М]2); в `plan.md` — тот же текст
       с заголовком путей к подписанным текстам, `8667284071fe` (decisions). -->
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest контракта CI без сети и базы: проверки долей и суммы TS и копии A890 (а)–(л) в `test_tests_job.py`; `FRONT_COMMANDS` с `mutation-shard` в `test_ci_contract.py`; джоба `frontend` без порч в `test_ci_contract_front.py`; доля TS-половины без файлов на копии гейта в `test_mutation_shards.py`
- **artifact_oracle:** `scripts/lint/check_mutation_gate.sh` — гейт порч в долях и суммах прогона CI запроса: восемь долей с именами, суммы Python и TS словами; проба в четырёх файлах `frontend/src` и её снятие (`eval-smoke.md`)
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-front-3` (вне репозитория)
  <!-- Прогоны pytest — словом ведущей, место на маке — «можно» центра (заявка — длительность и пик
       памяти). -->
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **waivers:** none
- **runtime_paths:** .github/workflows/quality.yml
  <!-- Путь один — CI запроса; доли не обязательные проверки, защита main не меняется. -->
- **irreversible_surfaces:** none reason=сдача сама не публикует и не выкатывает: выкладка запроса, CI и слияние — шаги ведущей; в новый репозиторий — переносом по её очереди
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый запрос с правкой `frontend/src` после слияния (Ч5.8а): четыре доли TS судят свои файлы, сумма TS судит порог по сумме счёта, время доли — до 1800 с (слово владельца 2026-12-11; по A890 — 300 с)
- **observe_until:** 2026-12-21 — неделя после слияния
  <!-- Сигнал — первый запрос с правкой `frontend/src` (Ч5.8а); ляжет слияние позже
       2026-12-14 — дату сдвигает строка ведущей. -->
- **circuit_breakers:** max_loc_diff=2500 max_files_touched=50
  <!-- Предел 2500 строк вместе с тестами и 50 файлов, порог «сказать ведущей» — 2300; точка
       тревоги поставки — 165 (план, «Оценка объёма»). -->
