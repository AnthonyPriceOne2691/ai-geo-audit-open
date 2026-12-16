# Tasks — Ч5.6в «Файл XLS: этап, тревога и пересборка»

По слову владельца 2026-12-14 (новый режим): задачи — тесты по примерам спеки. Файлы тестов — в
`backend/tests/`; тесты с базой — на своих базе и Redis.

| К | Пример | Тест |
|---|---|---|
| К1 | A1017 | `test_reports_stage.py::test_a1017_the_stage_releases_version_1` |
| К1 | A1017 | `test_reports_stage.py::test_a1017_a_repeat_neither_builds_nor_writes` |
| К1 | A1017 | `test_reports_stage.py::test_a1017_the_file_stage_never_stands_without_checks_before_it` |
| К1 | A1017 | `test_reports_stage.py::test_a1017_the_executor_runs_the_ready_stage_to_the_end` |
| К3 | A1018 | `test_reports_stage.py::test_a1018_a_failure_before_the_commit_leaves_nothing` |
| К3 | A1019 | `test_reports_stage.py::test_a1019_a_stop_asked_before_the_build` |
| К3 | A1019 | `test_reports_stage.py::test_a1019_a_job_that_lost_the_audit_writes_nothing` |
| К3 | A1019 | `test_reports_stage.py::test_a1019_a_stop_between_two_batches` |
| К3 | A1019 | `test_reports_stage.py::test_a1019_the_job_deadline_between_two_batches` |
| К3 | A1019 | `test_reports_stage.py::test_a1019_a_check_without_a_result_stops_the_audit` |
| К2 | A1020 | `test_reports_stage.py::test_a1020_a_stoplist_entry_withholds_the_file_and_alerts_once` |
| К2 | A1020 | `test_reports_stage.py::test_a1020_a_repeat_of_the_stage_does_not_alert_again` |
| К4 | A1021 | `test_reports_stage.py::test_a1021_a_book_over_the_size_limit_is_withheld_once` |
| К4 | A1021 | `test_reports_stage.py::test_a1021_an_exception_of_our_code_withholds_without_its_text` |
| К4 | A1021 | `test_reports_stage.py::test_a1021_failures_around_our_code_go_out_to_the_executor` |
| К5 | A1022 | `test_reports_setting.py::test_a1022_without_a_fit_stoplist_the_file_is_withheld` |
| К5 | A1022 | `test_reports_setting.py::test_a1022_the_startup_names_the_problem_and_the_worker_starts` |
| К5 | A1022 | `test_reports_setting.py::test_a1022_a_fit_stoplist_gives_no_startup_line` |
| К5 | A1022 | `test_reports_setting.py::test_a1022_the_stoplist_is_read_at_every_build` |
| К5 | A1022 | `test_reports_setting.py::test_a1022_the_path_comes_from_the_environment` |
| К6 | A1023 | `test_reports_rebuild.py::test_a1023_after_the_cause_is_gone_the_command_releases_version_2` |
| К6 | A1023 | `test_reports_rebuild.py::test_a1023_an_audit_finished_without_versions_gets_version_1` |
| К6 | A1023 | `test_reports_rebuild.py::test_a1023_a_withheld_version_is_code_1_without_an_alert` |
| К6 | A1023 | `test_reports_rebuild.py::test_a1023_an_unfinished_audit_is_refused_in_words` |
| К6 | A1023 | `test_reports_rebuild.py::test_a1023_two_commands_at_once_give_two_versions_in_a_row` |
| К6 | A1023 | `test_reports_rebuild.py::test_a1023_a_check_without_a_result_is_the_reason_of_the_version` |
| К5 | A1022 | `test_config.py` — строка `REPORT_STOPLIST_FILE` в таблице настроек |
| К8 | A23 | скан стоп-листа по новым и изменённым файлам — строкой в PR |

## Тесты сверх примеров

- `test_reports_stage.py::test_the_ready_stage_asks_the_process_flag` — К3: этап исполнителя видит
  флаг остановки своего процесса.
- `test_reports_stage.py::test_a_stop_inside_a_check_of_the_book_ends_the_stage` — К3: остановку
  просят на первом или третьем куске архива каждой из двух проверок — кусок не читается.
- `test_reports_stage.py::test_the_job_deadline_inside_a_check_of_the_book` — К3: срок задачи застал
  проверку — к исполнителю, следующий кусок не читается.
- `test_reports_readback.py::test_a_large_sheet_is_read_by_chunks_and_each_is_asked_about` — К3: об
  остановке спрашивают и внутри одного листа, не реже раза на 64 КиБ файла.
- `test_reports_setting.py::test_a_byte_order_mark_does_not_weaken_the_first_entry` — К5: файл с
  меткой порядка байтов — первая запись та же, домен ищется в обоих видах.
- `test_reports_stoplist.py::test_an_unseen_character_before_an_entry_changes_nothing` — К5: невидимый
  знак перед доменом, пояснением и словом с границей в любой строке списка.
- `test_reports_stage.py::test_the_alert_goes_after_the_commit` — К2: в миг постановки тревоги
  другое соединение уже видит версию и шаг.
- `test_reports_rebuild.py::test_a_missing_audit_is_refused_in_words` — К6: аудита с номером нет —
  отказ словами, код 2.
- `test_reports_rebuild.py::test_an_audit_taken_back_before_the_write_is_refused` — К6: аудит ушёл
  из «готов», пока книга собиралась, — отказ под замком строки, записи нет.
- `test_reports_rebuild.py::test_without_closed_check_steps_the_day_of_the_name_is_the_day_of_the_build`
  — К6: закрытых шагов проверок у аудита нет — в имени файла день сборки по UTC.
- `test_reports_rebuild.py::test_the_markup_line_number_goes_to_the_log_and_not_to_the_reason` — К5,
  К6: номер строки с неизвестной разметкой — в журнале, в причине и выводе его нет.
- `test_reports_rebuild.py::test_a_failure_of_the_command_is_its_class_and_code_3` — К6: база не
  ответила — код 3 и класс сбоя без текста.
- `test_reports_rebuild.py::test_a_wrong_call_is_code_2_before_the_base` — К6: негодный вызов — код
  2 до базы.
- `test_reports_rebuild.py::test_the_command_runs_as_a_module` — К6: `python -m` подпроцессом —
  настоящие журналы, крючки и проверка старта; без базы — код 3 без трассировки.
- `test_worker_entry.py` — К5: прежним тестам старта без строк журнала дан годный список — без него
  worker теперь пишет предупреждение.
- `test_checks_models.py` — удаление аудита в сырых строках: журнал переходов очищен до проверки, и
  отказывает сам внешний ключ.
- `test_deploy_env.py`, `test_deploy_memo.py`, `test_deploy_live.py`, `test_deploy_check_live.py` —
  прежние сверки имён владельца: новый ключ `REPORT_STOPLIST_HOST_FILE` есть в образце, памятке и
  живых шагах.
