# Active delivery status

- **slug:** ch4-08b-key-record-stage
  <!-- Ч4.8б — сдачи б и в спеки Ч4.8 v0.2.18 одной поставкой (решение ведущей 2026-12-15): ключ,
       таблица замеров, вид шага, этап по выборке. Ветка — поверх вечерней вершины
       main 2026-12-15, где Ч4.8а уже в архиве. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** M
  <!-- Класс M · П: секрет в окружении worker, ревизия базы, правила защиты compose. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
- **builder:** agent:speed-lane-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=human:owner at=2026-12-14T11:04:46Z)
  <!-- Подпись владельца — v0.2.14 `b06c392f4533`: в ней секрет, правила compose и обе сдачи.
       v0.2.15 `2adaee537167` — три пары без нового поведения: нарочно плотное тело в «Чего защита
       не ловит», сумма пары к Ч3.1в, строка версии; вместе с парой к архивной спеке Ч3.1в
       (`ec21c6e00f7b` → `893d5d5002a0`, вид шага `speed`) — подпись ведущей 2026-12-15T13:04:09Z; файл
       архива по новому режиму не меняется, пара — строкой в decisions.md.
       v0.2.16 `70096023caea` — негодный знак в ответе Google строкой в «Сверке с ТЗ» — подпись
       ведущей 2026-12-15T13:21:21Z. v0.2.17 `3423fee60eed` — остановка воркера посреди этапа —
       подпись ведущей 2026-12-15T14:08:38Z. v0.2.18 `8054895c2676` — договор этапа Ч3.5а: ответ
       запроса, начатого до паузы, и открытая попытка — подпись ведущей 2026-12-15T16:29:25Z. -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest без сети наружу: ключ из настроек и окружения и правила compose (A1062), запись, шаг и стратегии на настоящих фиксациях (A1063–A1068), этап по выборке над подделкой Google с часами теста (A1069–A1074)
- **artifact_oracle:** `scripts/stack_oracle.py` — стек поднимается, migrate кладёт ревизию `audit_speed` под ролью миграций, worker здоров без ключа PageSpeed
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** backend/migrations/versions/, docker-compose.yml
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
- **model_surface:** n/a reason=модель продукт не вызывает: замер скорости — запрос к Google без модели
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч4.8б (`quality`): `tests` — A1062–A1074 зелёные; `stack` — ревизия `audit_speed` и worker без ключа без красных; доли порч `speed/store.py` и `speed/stage.py` — на запросе поставки; этап в бою не зовут до Ч4.8в
- **observe_until:** 2026-12-23 — 7 суток после слияния в main (слияние 2026-12-16 по UTC + 7)
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
