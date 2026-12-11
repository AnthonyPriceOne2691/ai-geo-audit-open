# Eval smoke — Ч3.2в «Выкат стека с копиями worker» (срез 3: A514)

Выведено из acceptance спеки, прогоняется на verify. Здесь — чем держится каждая часть A514; числа
прогонов — в `verify-report.md`.

Окружение тестов:
- выкат — `deploy.py` на подставных исполнителях: вызовы `docker` и `docker compose` сверяются,
  подставной отвечает по модели состояния — у worker три копии по `deploy.replicas` основного
  файла (`raised`), копия в промежутке выход → старт — запись пробы 6 Ч3.2б (L344);
- ответ подставного `docker container inspect` — исполнением формата запроса (`INSPECT_FORMAT`,
  `OURS_FORMAT`), как у docker 29;
- живой шаг в тестах — подставная машина шага, состояние — `stack()` по JSON (L344).

В CI — джобы `tests` (тесты) и `stack` (живой шаг `scripts/stack_oracle_up.py` на машине CI).

- [x] A514 (1) — разовый старт проверяет конфиг migrate, api и worker: «worker — годен, проверено
      имён: N». Тесты: `test_deploy_up.py`
      (`test_first_start_of_migrate_api_and_worker_then_its_networks_dropped`),
      `test_deploy_one_off.py` (`test_three_compose_files_only_in_the_one_off_run`).
- [x] A514 (2) — заглушка `CHANGE_ME` в `WORKER_REDIS_URL`: отказ, названы worker и `REDIS_URL`,
      стек не тронут. Тест: `test_deploy_up.py` (`[worker-placeholder]`).
- [x] A514 (3) — `depends_on: !reset []` и у worker. Тесты: `test_deploy_one_off.py` (вид файла,
      случаи `worker` и `worker-сброс` подставного `compose run`).
- [x] A514 (4) — лимит worker в сумме — `mem_limit × deploy.replicas`: 768m при трёх копиях, 256m
      при одной; «уже запущено» считает контейнеры, как прежде. Тесты: `test_deploy_check.py`.
- [x] A514 (5) — страж на числах основного файла и кода: срок команды подъёма (`WAIT_TIMEOUT` +
      30 с) не меньше худшего случая — 3 × 90 + 20 + 20 = 310 ≤ 330. Тест:
      `test_deploy_verify_copies.py` (`test_a514_raise_limit_covers_the_copies_recreated_one_by_one`).
- [x] A514 (6) — `verify` после `up`:
      - все копии `healthy` — зелёные «здоровье» с «worker — копий 3 из 3» и «режим»;
      - на каждую поломку — ровно одна красная причина с номером копии: «worker-2 — unhealthy»,
        «worker-3 — unhealthy» (копия судится по здоровью, а не по `Running`), «worker — копий 2
        из 3», «у worker-3 Id образа — не образ по ссылке конфига», «у worker-1 нет
        LOG_FORMAT=json»; окружение и порты — тоже по каждой копии; db, api и migrate — как
        прежде;
      - сверх строки примера (L345): копий по compose меньше одной — своя причина «здоровье»
        («worker — копий по compose 0, нужно от 1», «… не число, нужно от 1»), а не «копий 0 из
        0» в зелёной строке; контейнер проекта `…-worker-0` — лишняя копия, «копий 4 из 3».

      Тесты: `test_deploy_verify_copies.py`, `test_deploy_verify.py`.
- [x] A514 (7) — живой шаг CI: три `up` репетиции, у worker три копии. Шаг судит копии по именам,
      а не счётом: `NAMES` несёт `ai-geo-audit-worker-1`…`-3`; после первого `up` каждая — на
      наложении, после второго — Id прежние, после смены пароля — новые; нет копии — «нет
      контейнера» с её именем, ноль копий — три такие строки. Число имён против `deploy.replicas`
      основного файла держит страж-тест; число копий против compose судит `verify` (A514 (6),
      L345). Итог шага — прежняя строка «сверено строк: 9, красных: 0». Тесты:
      `test_stack_oracle_up.py`, `test_stack_oracle_up_password.py`; живьём — джоба `stack` на
      `33327a4` зелёная (прогон 48312410405).
- [x] A23 — скан по новым и изменённым файлам.

Живой шаг (§12.6) — джоба `stack` CI, глазами оператора:
- четыре `up` (три удачных и отказ разового migrate) и пять `verify` репетиции от root; у worker
  три копии на боевом наложении;
- после второго `up` того же SHA Id трёх копий прежние; после смены пароля роли сервиса — новые у
  api, db и копий worker, прежние у redis, web и migrate;
- каждая `verify` после удачного `up` — «сверено строк: 9, красных: 0»; число копий worker против
  compose судит её строка «здоровье» (A514 (6), L345).

Прогон и время — в `verify-report.md`, «Исполнение рисковых путей».
