# Tasks — ch3-07-forecast

Критерии и примеры — `spec.md` (v0.2.4: подпись ведущей 2026-12-15T13:04:09Z, слово владельца
2026-12-15T10:17:17Z). Номер примера A… — тот же, что в имени теста. Ожидания — от условных
наборов `params_sample` (ONE, TWO), не литералами ТЗ; тесты с базой — на настоящем Postgres своими
`TEST_DATABASE_URL`.

## Критерий → тесты

| Пример | Критерий | Тест |
|---|---|---|
| A1731 | К1 | `backend/tests/test_config_audit.py::test_a1731_forecast_keys_parse_like_audit_params_and_refuse_without_value` |
| A1732 | К2 | `backend/tests/test_startup_checks.py::test_a1732_api_and_worker_need_forecast_keys_at_start`, `backend/tests/test_deploy_copies.py::test_a1732_env_example_carries_the_forecast_keys_without_values`, `::test_a933_compose_takes_the_audit_keys_with_an_empty_default` |
| A1733 | К3 | `backend/tests/test_audit_forecast.py::test_a1733_seconds_take_the_pair_of_the_mode`, `::test_a1733_the_spec_numbers_and_swapped_pairs` |
| A1734 | К4 | `backend/tests/test_audit_forecast.py::test_a1734_forecast_is_the_upper_bound_by_the_page_limit_for_any_status` |
| A1735 | К5 | `backend/tests/test_audit_forecast.py::test_a1735_forecast_rounds_up_to_a_whole_second` |
| A1736 | К6 | `backend/tests/test_audit_forecast.py::test_a1736_running_ready_at_is_read_plus_forecast_minus_fact_and_may_pass`, `::test_a1736_running_ready_at_does_not_jump_between_two_reads` |
| A1737 | К7 | `backend/tests/test_audit_forecast.py::test_a1737_queued_with_a_free_slot_is_ready_after_its_own_forecast` |
| A1738 | К8 | `backend/tests/test_audit_forecast.py::test_a1738_queued_take_the_earliest_freed_slot_one_after_another`, `::test_a1738_a_continued_audit_with_fact_over_forecast_waits_nothing` |
| A1739 | К9 | `backend/tests/test_audit_forecast.py::test_a1739_queued_go_in_the_order_of_the_claim`, `::test_a1739_dates_follow_the_given_order` |
| A1740 | К10 | `backend/tests/test_audit_forecast.py::test_a1740_a_late_running_audit_frees_its_slot_at_the_read_moment` |
| A1741 | К11 | `backend/tests/test_audit_forecast.py::test_a1741_queued_wait_until_running_drop_below_n` |
| A1742 | К12 | `backend/tests/test_audit_forecast.py::test_a1742_only_queued_and_running_have_a_date_and_pause_holds_no_slot`, `backend/tests/test_api_forecast.py::test_a1742_paused_and_finished_have_a_forecast_and_no_date` |
| A1743 | К13 | `backend/tests/test_api_forecast.py::test_a1743_list_items_carry_forecast_and_ready_at_from_one_snapshot`, `::test_a1743_the_queue_of_a1738_by_its_journal` |
| A1744 | К14 | `backend/tests/test_api_forecast.py::test_a1744_card_and_list_agree_and_the_running_date_stands_still` |
| A1745 | К15 | `backend/tests/test_audit_forecast.py::test_a1745_before_launch_places_a_new_audit_as_the_claim_would`, `::test_a1745_before_launch_with_a_free_slot_is_read_plus_forecast`, `backend/tests/test_api_forecast.py::test_a1745_the_form_places_a_new_audit_into_the_queue` |
| A1746 | К16 | `backend/tests/test_api_forecast.py::test_a1746_form_forecast_answers_three_roles_and_writes_nothing`, `::test_a1746_unfit_form_is_422_by_the_contract` |
| A1747 | К17 | `backend/tests/test_audits_create.py::test_a1747_creation_writes_the_forecast_and_later_keys_do_not_move_it`, `::test_a1747_without_a_forecast_key_creation_names_it_before_the_base` |
| A1748 | К18 | `backend/tests/test_migrations.py::test_a1748_forecast_column_comes_and_goes` |
| A1749 | К13, К16 | `backend/tests/test_audit_forecast.py::test_a1749_without_n_only_the_running_have_a_date`, `backend/tests/test_api_forecast.py::test_a1749_unfit_n_leaves_dates_only_to_the_running` |

Тест счёта ключей параметров аудита (`test_config_audit.py`, без номера) — двенадцать: шесть
параметров, два ключа правила оценки (Ч5.1а) и четыре ключа срока.

Без номера — `test_audit_forecast.py::test_snapshot_needs_no_key_the_api_start_does_not_require`:
N и снимок читаются в окружении, где есть только ключи, которых требует старт api. HTTP-образцы
идут в том же окружении (`api_probes.use_database`).

Заметки к коду:
- Факт без округления — `timeline.attach_worked`, тем же запросом журнала, что `duration.fact`; поле
  ответа прежнее. Нет строки создания или аудит ни разу не брали — факт `NULL` (правило Ч3.9б), в
  счёт модели — ноль.
- Значения ключей — слово владельца, вписываются в окружение сервера до выката; в репозитории —
  только имена и условные наборы `params_sample`.
- Даты HTTP-образцов — точные: время чтения подменяет `timeline.READ_AT` (`decisions.md`, Д9).
- Venv копии одолжен: проверки и pytest — с `PYTHONPATH` на `backend/src` этой копии.

Уроки по затронутым путям:
- L139 — новая причина отказа старта (ключи срока у api и worker) сверена со входом прежних
  строк: тесты старта берут окружение `full_env` с набором `params_sample`, где ключи срока есть;
  A902 снимает все ключи и по-прежнему ждёт первым `AUDIT_PAGE_LIMITS` — создание читает пределы
  ввода раньше пары срока.
- L297 — номера «создан: № 1» и «№ 2» в A1747 держит `arrange`: сдвиг счётчика аудитов
  (`setval(…, 1, false)`) до вставок, а не оснастка.
- L250 — не применим: в `dbtools.py` правка только `HEAD`, очистку таблиц поставка не трогает.

## Стыки выката — строкой в PR

Слово ведущей 2026-12-15 (её [М] к v0.2.1): ключи срока — имена «задаёт владелец».
- `.env.example`: у каждого ключа — строка «ключ=» без значения в блоке параметров аудита и
  `# ключ=CHANGE_ME` под «## задаёт владелец»; `env-init` выката общий по пометкам — кода не
  трогать.
- `docker-compose.yml`: `${ключ:-}` в окружении api и worker.
- `deploy/README.md`, шаг 3: четыре имени — в список владельца и в цикл заглушек для серверов
  после `env-init`; «значения владелец вписывает до выката».
- `scripts/stack_oracle_compose.py` (`AUDIT_PARAMS`) и `scripts/deploy_live.py` — значения набора
  ONE; `scripts/stack_oracle.py` и `scripts/deploy_check_live.py` — списки имён.
  `scripts/stack_oracle_up.py` — без правки: сверяет присутствие своих трёх строк «дошёл до api».
- Тесты списков: `test_deploy_env.py` (OWNER), `test_config.py`, `test_deploy_copies.py` (A933),
  `test_stack_rules.py` (`API_KEYS`, `WORKER_KEYS`), `test_deploy_verify.py` (`OWNERS` — порядок
  блока «сервер» образца).
- Сверх списка: `deploy/worker_copies.py` (`NUMBER_KEYS` — ключи срока поиск журналов не ищет:
  это числа), `test_stack_rules_keys.py` (счёт ключей: api 12, worker 8), `test_deploy_live.py`
  (имён владельца 21).
- 6в-5, проба слияния 2026-12-15 (`git merge-tree` с `78c7b61`): `deploy/README.md` и
  `scripts/stack_oracle.py` сходятся сами, конфликт — только в `delivery/active/`. Её репетиция
  берёт значения владельца из `AUDIT_PARAMS` — ключи срока доходят без правки. Перед сдачей —
  повтор на её вершине.
- Памятка выката — раздел «Выкат по шагам» ветки 6в-5: до `up` владелец вписывает в файл сервера
  значения четырёх ключей срока, без них api и worker не стартуют (слово ведущей 2026-12-15).

Меняет подписанное — строкой в PR: A182 (6а-2, правка имён окружения) — имён файла владельца в
образце 21 вместо 17: добавились четыре ключа срока; сверка целым числом — прежняя. A956 и A962
(Ч3.9а, Ч3.9б) — `ready_at` и `duration.forecast` вместо `null`: их спеки отдали эти поля Ч3.7.
Пути схемы и счёт маршрутов (A51, A52) — с `/api/forecast`: 26 и 58 в `dev`, 23 и 46 в `prod`.
Подписанное не меняют, но правятся: тесты A464, A912 и A913 — колонка прогноза у прежних строк
`NULL`; каталог после шага вниз сверяется с новой базой на ревизии ограничений (Д8). Тест A965 —
откат журнала смен до ревизии `0015` явным номером, а не шагом `-1` (Д14).

## Шаги

- [x] Т1. Открытие — `delivery/active/` отдельным коммитом.
- [x] Т2. Тесты по таблице — одним коммитом, красные: функции, ключи и колонка — по причине «нет
      кода»; HTTP-образцы — по причине «зависимость не в main».
- [x] Т3. Код — ключи срока и проверка старта, прогноз и дата готовности, колонка и ревизия,
      запись при создании, стыки выката; маршрут формы и поля списка и карточки — после Ч1.9а,
      Ч3.9а и Ч3.9б.
- [x] Т4. Verify — отчёт с дайджестом утверждений, исполнение рисковых путей.
- [x] Т5. Handoff — перенос в архив, уроки (L470, L471, L472), метрики, «убрано».
