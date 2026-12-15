# Tasks — ch1-06c5-publish (Ч1.6в-5, класс L)

Открытие 2026-12-14 от main `fc35984` открытого репозитория. Критерии и примеры — `spec.md`; тест
сначала красный, потом код; коммиты по путям, `TZ=UTC`. Уроки по тронутым путям — `plan.md`.

## Критерий → тесты

| Пример | Критерий | Тесты |
|---|---|---|
| A180, первая | К1 | `backend/tests/test_ci_publish.py::test_a180_publish_workflow_keeps_the_contract`, `::test_a180_quality_never_publishes`, `::test_a180_publish_copies_are_red_and_named`, `::test_a180_script_tests_run_on_the_server_python_minor` |
| A180, первая | К2 | `backend/tests/test_stack_oracle_publish.py::test_a180_green_run_pushes_exactly_the_checked_images`, `::test_a180_digests_go_to_job_summary_and_step_output`, `::test_a180_without_flag_nothing_is_pushed`, `::test_a180_red_step_means_no_push`, `::test_a180_only_push_to_main_on_ci_publishes`, `::test_a180_other_id_after_push_is_red`, `::test_a180_sha_of_copy_must_be_the_event_sha`, `::test_a180_no_registry_digest_is_red`, `::test_a180_push_failure_is_red_and_masked`, `::test_a180_bad_origin_is_red_before_push` |
| A180, вторая | К3 | проба ведущей после первого слияния; в CI — сверка дайджеста скачанного образа: `backend/tests/test_deploy_rehearsal.py::test_registry_rehearsal_pulls_by_sha_label_and_skips_the_canary` |
| A180, третья | К4 | `backend/tests/test_registry_rehearsal.py::test_k4_order_from_roots_to_repeat_and_cleanup`, `::test_k4_containers_checked_against_digest_image_ids`, `::test_k4_container_on_another_image_is_red_and_cleaned`, `::test_k4_first_up_without_a_line_is_red`, `::test_k4_failed_up_red_keeps_reason_and_names_cleanup_left`, `::test_k4_second_up_history_not_by_digest_is_red`, `::test_k4_up_ending_before_the_copy_line_is_red_without_kill`, `::test_k4_no_copy_line_in_time_kills_every_deploy_process`, `::test_k4_repeat_keeping_the_lock_is_red`, `::test_k4_leaked_value_is_red`, `::test_k4_images_left_are_named`, `::test_k4_only_on_push_to_main_on_ci`, `::test_k4_input_must_be_this_publication`; `backend/tests/test_deploy_rehearsal.py::test_rehearsal_with_one_digest_is_refused_before_any_command`, `::test_rehearsal_with_a_malformed_digest_is_refused_before_any_command`, `::test_registry_rehearsal_pulls_by_sha_label_and_skips_the_canary` |
| план 6в, срез 5 | К5 | `backend/tests/test_deploy_memo.py::test_memo_deploy_steps_and_their_commands_parse`, `::test_a194_memo_password_block_swaps_the_pair_without_values`, `::test_a194_memo_password_block_refuses_and_keeps_file`, `::test_memo_restore_recipe_is_owner_word_copy_wipe_load`, `::test_memo_restore_recipe_refuses_unfilled_placeholder` |
| A213; A195, вторая | К6 | `backend/tests/test_stack_oracle_observe.py::test_a213_memo_has_every_observation_in_order`, `::test_a213_no_observation_command_runs_psql`, `::test_a213_psql_in_observation_is_refused`, `::test_a213_observation_without_expected_output_is_refused`, `::test_a195_refusal_output_as_expected_is_green_with_noise`, `::test_a213_wrong_exit_code_is_red`, `::test_a213_expected_lines_apart_are_red`, `::test_a195_traceback_and_injected_value_are_red`, `::test_a213_injected_values_are_the_quoted_assignments`, `::test_a213_script_runs_command_after_compose_preamble` |
| A213 | К7 | `backend/tests/test_stack_oracle_observe.py::test_k7_plant_puts_check_row_in_own_schema`, `::test_k7_restore_runs_memo_recipe_then_up_and_finds_row`, `::test_k7_restore_takes_commands_from_memo_not_a_copy`, `::test_k7_restore_red_on_failed_recipe_step_masks_output`, `::test_k7_restore_red_without_copy_in_history`, `::test_k7_restore_red_when_up_fails_or_row_lost`, `::test_k7_observe_runs_every_memo_observation_and_is_green`, `::test_k7_observe_red_names_each_failed_observation`, `::test_k7_observe_takes_commands_from_memo_not_a_copy`; `backend/tests/test_stack_oracle_up_memo.py::test_a213_check_row_after_the_first_up_restore_and_observations_before_the_search`, `::test_a213_red_memo_command_is_red_of_the_step_and_teardown_runs`; живьём — шаг «A401 A188 A194 A190 A213» джобы `stack` |
| A23 | К8 | скан новых и изменённых файлов перед выкладкой — `eval-smoke.md` |

Сверх спеки:

- A62 в прогоне публикации — файла пробы нет в копии и в образе (находка третьей [П]1):
  `backend/tests/test_stack_oracle.py::test_a62_probe_data_is_planted_only_outside_the_publish_run`,
  `::test_a62_package_of_the_publish_run_is_the_copy_without_probe_data`.
- Наблюдения worker в памятке (решение ведущей 2026-12-15, сигналы наблюдений воркера и задачи
  аудита):
  `backend/tests/test_stack_oracle_observe.py::test_a213_worker_stub_refusal_names_the_address`,
  `::test_a213_database_counts_worker_task_connections`,
  `::test_a213_worker_exits_soft_restart_each_copy`,
  `::test_a213_memo_blocks_leave_the_operator_shell_open`,
  `::test_a213_worker_busy_reads_started_and_waiting_without_cleanup`,
  `::test_a213_worker_journal_ring_outcome_and_failed_registry`,
  `::test_a213_worker_registry_reads_failed_jobs_without_cleanup`.
- `backend/tests/test_registry_rehearsal.py::test_settle_waits_for_living_children_up_to_its_limit`
- `backend/tests/test_registry_rehearsal.py::test_serve_answers_on_loopback`

## Ход

- [x] T0: открытие — спека критериями, короткие план и tasks, STATUS.
- [x] T1: проба места проверочной строки вне схемы `alembic check` (расхождение 8) — схема
  `rehearsal`, рецепт восстановления — decisions.
- [x] T2: памятка выката и блоки разовых наблюдений; разбор и суд команд (К5, К6) — тесты, код.
- [x] T3: шаг живого подъёма — команды памятки и восстановление по рецепту (К7): после слияния
  6в-4в и main в ветку — тесты, код.
- [x] T4: `publish.yml` и публикация оракула (К1, К2) — тесты, код.
- [x] T5: репетиция по реестру (К4) — тесты, код; `up --rehearsal` с обоими дайджестами —
  decisions.
- [x] T7: наблюдения worker в памятке (решение ведущей 2026-12-15) — тесты, памятка; правки
  бандла -6: журнал по каждой копии (r4 [П]1), неотвечающая очередь заглушки (мелочь третьей),
  выходы мягким перезапуском каждой копии (красный шаг прогона 49510942498); правка бандла -7:
  перезапуск только без задач в работе и в очереди (третья и r4 [М]1), исходы звонка не меньше
  стартов за окно с перечитыванием (r4 [П]1 бандла -6), конец окна событий — на секунду позже
  «сейчас» (красный шаг прогона 49516184266), снимок длины (A290) и исключения A122; правка
  бандла -8: каждая копия после перезапуска снова слушает очередь (r4 [П]1 бандла -7), блок не
  закрывает оболочку оператора ([М]1); правка бандла -9: в списке и остановленные копии
  (третья [М]1 бандла -8), сбой перезапуска и Ctrl-C останавливают цикл и называют нетронутые
  копии (третья [М]2), выходы при выкате пишутся до `up` и `verify` после блока (r4).
- [x] T6: сверка — eval-smoke, verify-report с номером прогона, строка сверки в запросе.
  Закрыта 2026-12-15: архив `2026-12-15-ch1-06c5-publish`, уроки L492 и L493, метрики §9;
  проверка коммита сдачи, повтор A23 и уборка — в отчёте. Слияние запроса — ведущей.

## Уроки по путям T3

- L212 — применён: A213 — в наборе примеров таблицы шагов (`test_stack_oracle.py`, A76); красное
  A76 на коде T3 поймал прогон файлов, зависящих от таблицы шагов, до выкладки.
- L275, L445 — применены: `up` восстановления судит код и строку итога; сверка `up` восстановления
  в счёт сверок шага не идёт — восстановление после `stored` (decisions).
- L278, L279 — применены: тесты зовут `step_live_up`, номер шага таблицы — тестом
  `test_stack_oracle_deploy.py`; серии порч — отбором `-k` и контролем «прошло N» без порчи.
- L339 — применён: маска красного восстановления и наблюдений — и с прежней парой окружением.
- L344 — применён: подставное восстановление пишет в вывод настоящий вывод `verify` со сверкой.
- L345, L400 — к T6: строки eval-smoke — по тому, что шаг судит; время джобы `stack` — с прогоном
  запроса.
- L189 — учтён: ключ прежней пары в тесте маски — имя окружения шага, значение — переменной;
  хук секретов чист.
- L274 — не применим: новые тома `up` восстановления снимает уборка по разнице томов с началом
  шага. L184, L340, L444 — к T7 ниже.

## Уроки по путям T7

- L184 — применён: шум compose у разового worker с заглушкой не в счёт — суд ищет ожидаемые
  строки подряд в одном потоке.
- L444 — применён: копии worker в наблюдениях выходов и журнала — по Id от докера (`docker ps` по
  меткам сервиса и `dc ps -q worker`), без списка имён и без числа копий.
- L340 — проверен: каждую из 63 порч блоков worker убивает свой случай, а не случай другого
  смысла.
- L448 — рассмотрен: наблюдения памятки судят один поток по порядку (`exec 2>&1` в
  `deploy_memo.script`) — то, что видит оператор; строки отказа migrate идут в stderr, код
  судится отдельно, `Traceback` и подменённое значение — по обоим потокам.
- L163 — не применим: место шага живого подъёма в таблице оракула не меняется.

## Уроки по путям правок A290 и A122 (бандл -7)

- L355, L371, L256 — не применены до выкладки -5 и -6, и оба красных джобы `tests` прогона
  49516184266 — ровно о них: стражи всего дерева (`test_url_passwords.py`,
  `test_delivery_debt.py`) к вершине я не гоняла, снимок длины не подняла тем же коммитом, что
  файл. Теперь: снимок — `78c7b61`, исключения — `d739471`, стражи дерева — перед бандлом.
- L80, L185 — применены: два значения — в `ALLOWED` поимённо с причиной; в документах поставки
  образца адреса с паролем нет.
- L210 — применён: строка `[exemption]` снимка правлена руками, раздел прежний, пересъёмки
  `--generate` не было. L79 — не применим: исключение длины у файла уже было.
- L102 — к сдаче: рост — только в `[exemption]`, долгом не считается; сухой прогон сдачи во
  временном клоне — до коммита сдачи.
- L347 — не применим: порчи шли подряд в одной копии без базы, `test_url_passwords.py` в их
  набор не входит.
