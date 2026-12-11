# Verify report — правка Ч3.2а: срок «от запуска» без трассировщика покрытия

**Date:** 2026-12-07
**Verifier:** agent:lead-session
**CI run:** ветка `ch3-02a-fix-launch-term`.
- `c33a2a8` — вершина T3: правка `e3a8368` и записи T1–T3. Выложена ведущей 2026-12-07T13:18:46Z,
  черновой запрос №76. Прогон 47829242057 — слияние с main `5ffadfe`, 11 из 11:
  - tests — «4069 passed in 740.76s», джоба 777 с (146663463375); строк `assert … <= 6` и
    `assert … <= 7` в журнале джобы нет;
  - stack — 306 с, gates — 92 с, image-scan — 60 с, frontend — 43 с, delivery — 11 с;
  - доли порч — 31, 26, 29 и 22 с, mutation — 7 с.

  Число тестов и строки итога — по журналу джобы tests; длительности джоб — от ведущей.
- Вершина verify — этот отчёт поверх `c33a2a8`; прогон — после выкладки.

**Commit:**
- Вершина verify — этот отчёт поверх `c33a2a8` (зелёное T3), он — поверх `e3a8368` (правка тестов,
  T2), тот — поверх `fd732c6` (фаза implement, красное T1), тот — поверх `ff4906d` (окно подписи
  необратимого, ведущая), тот — поверх `04a3be9` (открытие).
- Код — только `e3a8368`, три файла тестов; `backend/src` не тронут: дифф к `938848e` по нему
  пуст. После `e3a8368` — только документы.
- База диффа — main `938848e`.

Класс S, `kind: bugfix`: мини-спека — `tasks.md`, строки 3–40 (sha256 `bc575b03cc5e`), журнал
гипотез — `diagnosis.md`. Мини-спека — подпись владельца 2026-12-07T12:51:22Z. Окно подписи
необратимого — 2026-12-07T13:09:23Z, коммит `ff4906d`: четыре поверхности, как у Ч3.2а.

Мера — net_loc 8 (+12/−4), файлов кода 3; предел 2500.

## Повтор и правка

- Симптом — CI 47814385782 (запрос Ч1.7б, слияние с main `938848e`): A506 (5) —
  `assert 6.028707501999975 <= 6` (`backend/tests/test_worker_health.py:256`).
- Причина — по пробам `diagnosis.md` (H1–H3 и H6 подтверждены, H4 и H5 опровергнуты): срок «от
  запуска» мерил команду вместе с трассировщиком покрытия. Его ставит в дочерний процесс
  `pytest --cov` с `patch = ["subprocess"]` через `COVERAGE_*`, а `workertools.worker_env` эти
  переменные пропускает.
- Красный — на `04a3be9` до коммита окна, код = main `938848e`, под `taskpolicy -b` с
  `pytest --cov`: A506 (5) — `assert 6.354630166999414 <= 6`, A501 (4) —
  `assert 7.026156041996728 <= 7`.
- Правка — `e3a8368`: помощник `workertools.untraced()` — окружение без `COVERAGE_*`; на нём
  A506 (5) и A501 (4) судят время. Утверждения те же: код выхода, одна строка вывода, границы 6
  и 7 с.
- Зелёный — на `e3a8368` в тех же условиях: 2 из 2.

## Прогоны исполнителя

Нагрузка — первое число `uptime` на старте. Журналы — копия исполнителя, вне git,
папка пробы этой правки; суммы журналов T1 и T3 — `diagnosis.md`.

| Время, 2026-12-07 | Вершина | Что | Условия, нагрузка | Итог |
|---|---|---|---|---|
| 12:56:48Z | `04a3be9`, код = main | A506 (5), A501 (4) | `taskpolicy -b`, `pytest --cov`; 3,62 | 0 из 2: 6,35 с и 7,03 с |
| 13:12:07Z | `e3a8368` | A506 (5), A501 (4) | `taskpolicy -b`, `pytest --cov`; 2,22 | 2 из 2 |
| 13:12:57Z | `e3a8368` | оба файла тестов воркера | `pytest --cov`; 3,58 | 31 из 31 |
| 13:13:56Z | `e3a8368` | оба файла тестов воркера | `taskpolicy -b`, `pytest --cov`; 3,81 | 31 из 31 |
| 13:21:09Z | `c33a2a8` | весь набор, один поток | без `--cov`; 2,35 | 4069 из 4069, 293,37 с |
| 13:26:24Z | `c33a2a8` | покрытие двух файлов тестов воркера: «после» и «до» (`untraced` — тождество, 13:27:42Z) | `pytest --cov`; 5,39 и 3,31 | 31 из 31 дважды; исполненные строки совпали во всех файлах |

Красный, `red-20261207T125648Z.txt`:

```
== T1 красное: вершина 04a3be9be4660d0cd01cf461d157a36e121e02b2, 2026-12-07T12:56:48Z, нагрузка 3.62 4.04 4.08
== taskpolicy -b .venv/bin/python -B -m pytest -p no:cacheprovider --cov --cov-report= -q --durations=2 <A506 (5)> <A501 (4)>
>       assert silent[1] <= 6, f"{silent[1]:.1f} с"
E       AssertionError: 6.4 с
E       assert 6.354630166999414 <= 6
tests/test_worker_health.py:256: AssertionError
>       assert took <= 7, f"{took:.1f} с"
E       AssertionError: 7.0 с
E       assert 7.026156041996728 <= 7
tests/test_worker_entry.py:340: AssertionError
собрано 2, прошло 0, пропущено 0
7.77s call     tests/test_worker_health.py::test_a506_command_on_a_closed_port_and_a_silent_queue
7.03s call     tests/test_worker_entry.py::test_a501_silent_queue_is_cut_by_the_check_limit
FAILED tests/test_worker_health.py::test_a506_command_on_a_closed_port_and_a_silent_queue
FAILED tests/test_worker_entry.py::test_a501_silent_queue_is_cut_by_the_check_limit
== конец 2026-12-07T12:57:10Z
```

Зелёный, `green-20261207T131207Z.txt`:

```
== T3 зелёное: вершина e3a836821209afb1f71f3f13ff4edbb5e9d837c0, 2026-12-07T13:12:07Z, нагрузка 2.22 3.00 3.50
== taskpolicy -b .venv/bin/python -B -m pytest -p no:cacheprovider --cov --cov-report= -q --durations=2 <A506 (5)> <A501 (4)>
собрано 2, прошло 2, пропущено 0
7.08s call     tests/test_worker_health.py::test_a506_command_on_a_closed_port_and_a_silent_queue
5.94s call     tests/test_worker_entry.py::test_a501_silent_queue_is_cut_by_the_check_limit
== конец 2026-12-07T13:12:27Z
```

Оба файла тестов воркера, `files-normal-20261207T131257Z.txt` и `files-slow-20261207T131356Z.txt`:

```
== T3 оба файла (normal): вершина e3a836821209afb1f71f3f13ff4edbb5e9d837c0, 2026-12-07T13:12:57Z, нагрузка 3.58 3.24 3.56
== .venv/bin/python -B -m pytest -p no:cacheprovider --cov --cov-report= -q --durations=6 tests/test_worker_health.py tests/test_worker_entry.py
собрано 31, прошло 31, пропущено 0
9.99s call     tests/test_worker_health.py::test_a506_heartbeat_stays_fresh_under_a_long_task
5.63s call     tests/test_worker_health.py::test_a506_command_on_a_closed_port_and_a_silent_queue
5.54s call     tests/test_worker_entry.py::test_a500_worker_registers_writes_json_and_lives
5.26s call     tests/test_worker_entry.py::test_a501_silent_queue_is_cut_by_the_check_limit
5.00s call     tests/test_worker_health.py::test_a506_check_cuts_a_silent_queue_by_the_total_term
5.00s call     tests/test_worker_entry.py::test_a501_queue_check_cuts_a_silent_queue_by_its_limit
== конец 2026-12-07T13:13:44Z
== T3 оба файла (slow): вершина e3a836821209afb1f71f3f13ff4edbb5e9d837c0, 2026-12-07T13:13:56Z, нагрузка 3.81 3.32 3.56
== taskpolicy -b .venv/bin/python -B -m pytest -p no:cacheprovider --cov --cov-report= -q --durations=6 tests/test_worker_health.py tests/test_worker_entry.py
собрано 31, прошло 31, пропущено 0
12.52s call     tests/test_worker_health.py::test_a506_heartbeat_stays_fresh_under_a_long_task
7.18s call     tests/test_worker_health.py::test_a506_command_on_a_closed_port_and_a_silent_queue
7.07s call     tests/test_worker_entry.py::test_a500_worker_registers_writes_json_and_lives
6.41s call     tests/test_worker_health.py::test_a506_command_answers_by_the_registration_of_this_host
5.94s call     tests/test_worker_entry.py::test_a501_silent_queue_is_cut_by_the_check_limit
5.10s call     tests/test_worker_health.py::test_a506_check_cuts_a_dripping_queue_by_the_total_term
== конец 2026-12-07T13:15:04Z
```

Весь набор, `suite-20261207T132109Z.txt` — строки начала и итога:

```
== весь набор, один поток: вершина c33a2a85b2d1df3eb47cbb9f0c79e530050efe3a, 2026-12-07T13:21:09Z, нагрузка 2.35 3.74 3.84
== .venv/bin/python -B -m pytest -p no:cacheprovider --durations=10 (свои 5493/6493)
собрано 4069, прошло 4069, пропущено 0
4069 passed in 293.37s (0:04:53)
== код pytest: 0
== конец 2026-12-07T13:26:04Z, нагрузка 3.57 3.92 3.93
```

Покрытие «до» и «после», `cov-20261207T132624Z.txt`: сверка двух отчётов JSON `pytest --cov`;
плагин пробы — `identity_untraced.py` там же.

```
== покрытие двух файлов тестов воркера на c33a2a8, pytest --cov (строки; branch выключен)
== «после» — 2026-12-07T13:26:24Z–13:27:12Z: tests/test_worker_health.py tests/test_worker_entry.py — 31 passed in 46.52s
== «до» — 2026-12-07T13:27:42Z–13:28:32Z: то же с -p identity_untraced (workertools.untraced = тождество) — 31 passed in 47.95s
всего «до»: 1099/5291 · «после»: 1099/5291
файлов с разными исполненными строками: 0
src/ai_geo_audit/worker/health.py: «до» 59/61 · «после» 59/61
src/ai_geo_audit/worker/service.py: «до» 40/51 · «после» 40/51
src/ai_geo_audit/worker/__main__.py: «до» 23/23 · «после» 23/23
молчащий путь «после»: health._probe 11/11, health.check 6/6, health.main 4/4, service.check_queue 8/8, __main__.main 11/11 — пропущено 0
```

## Ревью рисковых мест

Классов риска гейт на правке не поднимает (`risky_classes` по путям диффа — пусто): правка трогает
только тесты. Разобраны три риска:
- **Ослабление проверки.** `untraced` снимает трассировщик только у двух прогонов, где судится
  срок: `silent_env` в `test_a506_command_on_a_closed_port_and_a_silent_queue` и `env` в
  `test_a501_silent_queue_is_cut_by_the_check_limit`. Утверждения прежние: код 1 и строка
  `NO_QUEUE` у команды здоровья, код не 0 и строка «воркер: очередь не ответила — TimeoutError» у
  входа, границы 6 и 7 с; остальные проверки вывода — те же.
- **Потеря покрытия.** Строки, которые проходят молчащие прогоны, проходят и прогоны на свободном
  порту, оставшиеся под покрытием: у команды — `_probe` до `registrations(client)`, `check` и
  `main` (`health.py`); у входа — `check_queue` с `except RedisError` (`service.py`) и `main`
  (`__main__.py`). Замер на `c33a2a8` (`cov-20261207T132624Z.txt`): два файла тестов воркера с
  `pytest --cov` — как есть и с `untraced`, подменённым тождеством, — дают одни и те же
  исполненные строки во всех файлах, 1099 из 5291 в обоих; у функций молчащего пути пропусков нет.
- **Утечка в бой.** `untraced` — помощник тестов (`backend/tests/workertools.py`), в `backend/src`
  его нет; окружение боевых процессов правка не трогает.

## Shape oracles

Числа вершины verify — своим прогоном после коммита отчёта, в сообщении ведущей с хешем: отчёт не
несёт чисел коммита, в котором лежит.
- На `c33a2a8`, 2026-12-07T13:16:17Z–13:17:06Z, нагрузка на старте 4,60:
  - гейт `--require-ci --diff-base main` — 0 ошибок, 0 предупреждений,
    `files=3 net_loc=8 (+12/-4)`;
  - хуки коммита (`pre-commit run --all-files`) — 31 Passed, 1 Skipped, 0 Failed;
    `--hook-stage pre-push` — 5 Passed, 0 Failed;
  - скан A23 (`scan_diff.py main`) — 15 совпадений, все — строка автора пяти коммитов (5 × 3); в
    230 добавленных строках — 0;
  - доктор окружением джобы `gates` — AUTO 44 · WEAK 9 · ABSENT 0 · TOOL 3 · SKIP 14 · DEAD 0;
    в копии хуки стоят, поэтому SKIP 14.

## Behavior oracles

- [x] PASS — тест-повтор: красный на `04a3be9` (код = main `938848e`), зелёный на `e3a8368`, оба
      под `taskpolicy -b` с `pytest --cov`; A501 (4) — так же.
- [x] PASS — оба файла тестов воркера на `e3a8368`: 31 из 31 с `pytest --cov` и 31 из 31 под
      `taskpolicy -b` с `pytest --cov` — прочие сроки тестов воркера держатся и на медленной машине.
- [x] PASS — весь набор на `c33a2a8`, один поток (слово ведущей 2026-12-07): 4069 из 4069 за
      293,37 с, код 0.
- [x] PASS — CI 47829242057 на `c33a2a8` (слияние с main): 11 из 11; tests — 4069 passed за
      740,76 с — по числу как весь набор исполнителя; строк `assert … <= 6` и `assert … <= 7`
      в журнале tests нет.

## Product oracles

- [x] n/a — поведение сервиса не меняется: правка тестов, `backend/src` не тронут.

## Spec coverage gaps

- Пункты «Проверка» мини-спеки — выше: тест-повтор, A501 (4), оба файла, гейт, обе стадии хуков,
  скан, доктор; CI запроса — 11 из 11, прогон 47829242057.

## Известные пределы

- Запас без трассировщика на медленной машине — по пробам `diagnosis.md`: команда здоровья под
  `taskpolicy -b` — 5,559 с (до 5,617) при границе 6, вход воркера — 5,819 с (до 6,076) при
  границе 7. Раннер CI с красным A506 (5) был быстрее `taskpolicy -b`: 6,029 с против 6,35–6,92 с
  с трассировщиком (пробы и красные прогоны). Сигнал наблюдения — строки `assert … <= 6` и
  `assert … <= 7` у этих тестов в журналах CI (`observe_signal`).
- Тесты, чувствительные ко времени, засчитываются при нагрузке ≤ 10 — как у Ч3.2а.

## Сверка с ТЗ (п. 12)

ТЗ не затронуто — мини-спека, «Сверка с ТЗ»: правка тестов; подписанные примеры A501, A506 и код не
меняются. Меньше ТЗ не сделано, сверх ТЗ — нет.

## Сверка с мини-спекой

| Пункт мини-спеки | Сделано |
|---|---|
| Должно: время «от запуска» — без `COVERAGE_*`, A506 (5) и A501 (4) | `workertools.untraced()` в обоих тестах — `e3a8368` |
| Мерка прежняя; код выхода, строка и проверки вывода — те же | в тестах поменялись только строки окружения и докстринги |
| Не меняется: `backend/src`, A501 и A506, `HEALTH_SECONDS`, `QUEUE_CHECK_SECONDS` и тесты их чисел | дифф к `938848e` по `backend/src` — пусто; `test_worker_entry.py:208–209` не тронуты |
| Прочие подпроцессы — под покрытием | прогоны A506 (1)–(4) и прочие тесты входа идут с `worker_env` без `untraced` |
| Объём — около 10 строк тестов | +12 −4, net_loc 8 |
| Проверка | «Прогоны исполнителя», Shape oracles, Behavior oracles |
| Безопасность: окружение теряет только `COVERAGE_*` | `untraced` отбрасывает только ключи с `COVERAGE_` |

## Verdict

Заполняет проверяющая коммитом поверх отчёта.

- [x] READY FOR HANDOFF
- [ ] NEED CONVERGE (new tasks)
- [ ] BLOCKED

Проверяющая — ведущая, 2026-12-07. Свои прогоны на вершине verify `997e6a5`, 13:37Z, main не
сдвинулся (`938848e` — предок вершины):
- гейт `--require-ci --diff-base 938848e` — 0 ошибок, 0 предупреждений,
  `files=3 net_loc=8 (+12/-4)`; наблюдение §13.1 — истекших без observed.md 0;
- скан A23 (`scan_diff.py 938848e`) — 18 совпадений, все — строка автора шести коммитов (6 × 3);
  в 460 добавленных строках и 47 строках сообщений — 0.

CI 47829242057 сверен по журналу джобы tests: `HEAD is now at 5ffadfe Merge c33a2a8… into
938848e…`, итог «4069 passed in 740.76s», строк `assert … <= 6` и `assert … <= 7` — 0.
Длительности джоб в отчёте — мои, из того же прогона.

Отчёт сверен с мини-спекой (подпись владельца 12:51:22Z) и окном необратимого `ff4906d`:
- красный и зелёный — дословно из журналов исполнителя, код правки — только `e3a8368` (тесты),
  `backend/src` не тронут;
- замер покрытия «до» и «после» — сверх списка, исполненные строки совпали;
- запас на медленной машине и сигнал наблюдения — в «Известных пределах».

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base main; ручные поля — на handoff -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 3 code (+6 outside breakers §3.4) / +12/-4 (net +8) |
| commits | 8 — с окном подписи и вердиктом ведущей и коммитом сдачи; прогон на нём — следующим |
| time_to_accepted_spec | n/a (no spec.md in history — class S?) |
| rework_after_done | 0 — после вердикта READY FOR HANDOFF (`67fe201`) правок нет |
| harness_hardened | no — новый оракул не добавлен: помощник `untraced` чинит мерку двух тестов |
| implement_retries | 0 — правка `e3a8368` легла с первого раза, хуки зелёные; прогон двух файлов под замедлением один раз не запустился (zsh не делит переменную с командой на слова) — повтор прогона, не правка |
| verify_fails_before_green | 0 — CI 47829242057 на `c33a2a8` — 11 из 11 с первого прогона; вердикт ведущей на `997e6a5` — READY FOR HANDOFF |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

**Убрано (CONSTITUTION, п. 10):** папки прогонов в scratchpad — сразу после каждого прогона
(красное, зелёное, оба файла, покрытие, проверки вершин); пустой журнал прогона, что не
запустился. После слияния — локальная ветка `ch3-02a-fix-launch-term` и черновики правки вне git.
Журналы прогонов в копии исполнителя (вне git) — до конца наблюдения
2026-12-14: на них ссылается отчёт.
