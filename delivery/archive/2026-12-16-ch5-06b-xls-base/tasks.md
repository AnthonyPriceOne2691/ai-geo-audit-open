# Tasks — Ч5.6б «Запись и сверка с базой»

По слову владельца 2026-12-14 (новый режим): задачи — тесты по примерам спеки. Файлы тестов — в
`backend/tests/`; тесты с базой — на своей тестовой базе.

| К | Пример | Тест |
|---|---|---|
| К1 | A1014 | `test_reports_source.py::test_a1014_set_checks_in_edition_order_with_the_passport` |
| К1 | A1014 | `test_reports_source.py::test_a1014_each_check_row_carries_its_result` |
| К1 | A1014 | `test_reports_source.py::test_a1014_the_summary_is_the_summary_of_the_results` |
| К1 | A1014 | `test_reports_source.py::test_a1014_pages_go_by_check_status_and_path_bytes_shown_in_letters` |
| К1 | A1014 | `test_reports_source.py::test_a1014_pages_are_read_lazily_in_batches` |
| К1 | A1014 | `test_reports_source.py::test_a1014_a_set_check_without_result_withholds_the_file` |
| К1 | A1014 | `test_reports_paths.py::test_a1014_path_letters_opened` |
| К1 | A1014 | `test_reports_paths.py::test_a1014_path_other_escapes_kept` |
| К1 | A1014 | `test_reports_paths.py::test_a1014_plain_path_unchanged` |
| К2 | A1011 | `test_reports_source.py::test_a1011_words_and_basis_texts_come_from_the_tables_of_the_screen` |
| К3 | A1007 | `test_reports_numbers.py::test_a1007_book_from_build_is_good` |
| К3 | A1007 | `test_reports_numbers.py::test_a1007_openpyxl_reads_same_numbers_as_data` |
| К3, К5 | A1008 | `test_reports_numbers.py::test_a1008_corrupted_book_not_released` |
| К4 | A1024 | `test_reports_numbers.py::test_a1024_file_against_recount_not_released` |
| К4 | A1024 | `test_reports_numbers.py::test_a1024_data_and_base_both_off_named_by_the_base` |
| К4 | A1024 | `test_reports_recount.py::test_a1024_without_drift_the_book_is_good_against_the_recount` |
| К4 | A1024 | `test_reports_recount.py::test_a1024_page_counts_of_a_result_off_its_page_rows` |
| К4 | A1024 | `test_reports_recount.py::test_a1024_a_page_row_of_a_result_without_page_counts_is_named_by_the_base` |
| К4 | A1024 | `test_reports_recount.py::test_a1024_status_counts_off_the_set_results` |
| К4 | A1024 | `test_reports_recount.py::test_a1024_scores_of_the_summary_off_the_rows` |
| К6 | A1710 | `test_reports_hidden.py::test_a1710_site_cell_with_entry_hidden_whole` |
| К6 | A1710 | `test_reports_hidden.py::test_a1710_basis_built_from_the_detail_is_hidden_with_it` |
| К6 | A1710 | `test_reports_source.py::test_a1710_entries_in_site_details_from_the_base_leave_the_file_released` |
| К6 | A1710 | `test_reports_hidden.py::test_a1710_entry_in_address_form_of_path_hidden` |
| К6 | A1710 | `test_reports_hidden.py::test_a1710_without_entries_nothing_hidden` |
| К6 | A1710 | `test_reports_hidden.py::test_a1710_entry_in_our_text_still_withholds` |
| К6 | A1710 | `test_reports_hidden.py::test_a1710_pages_stay_a_stream` |
| К7 | A1013 | `test_reports_files_table.py::test_a1013_the_table_comes_over_the_prior_head_and_goes_with_the_downgrade` |
| К7 | A1013 | `test_reports_files_table.py::test_a1013_the_model_is_in_schema_and_follows_the_rules` |
| К7 | A1013 | `test_reports_files_table.py::test_a1013_raw_rows_are_refused_by_their_own_constraint` |
| К7 | A1013 | `test_reports_files_table.py::test_a1013_an_audit_with_a_file_is_not_deleted` |
| К7 | A1013 | `test_reports_files_table.py::test_a1013_the_row_number_and_the_version_are_apart` |
| К7 | A1015 | `test_reports_name.py::test_a1015_name_is_domain_day_version` |
| К7 | A1015 | `test_reports_name.py::test_a1015_long_domain_cut_by_label_with_sum` |
| К7 | A1015 | `test_reports_name.py::test_a1015_domain_that_fits_is_not_cut` |
| К7 | A1015 | `test_reports_name.py::test_a1015_single_label_longer_than_room_cut_by_chars` |
| К7 | A1015 | `test_reports_name.py::test_a1015_not_canonical_domain_refused` |
| К7 | A1015 | `test_reports_name.py::test_a1015_version_from_one` |
| К7 | A1015 | `test_reports_name.py::test_a1015_the_day_is_the_day_of_the_last_closed_check_step_in_utc` |
| К7 | A1015 | `test_reports_name.py::test_a1015_a_row_with_the_long_name_is_taken` |
| К8 | A1016 | `test_reports_state.py::test_a1016_done_with_ready_last_is_ready` |
| К8 | A1016 | `test_reports_state.py::test_a1016_done_with_withheld_last_is_withheld_with_reason` |
| К8 | A1016 | `test_reports_state.py::test_a1016_done_without_versions_is_none` |
| К8 | A1016 | `test_reports_state.py::test_a1016_running_on_file_stage_is_building` |
| К8 | A1016 | `test_reports_state.py::test_a1016_running_before_file_stage_is_none` |
| К8 | A1016 | `test_reports_state.py::test_a1016_other_statuses_are_none` |
| К8 | A1016 | `test_reports_state.py::test_a1016_reason_only_at_withheld` |
| К8 | A1016 | `test_reports_state.py::test_a1016_file_state_reads_the_audit_and_its_last_version` |
| К8 | A1016 | `test_reports_state.py::test_a1016_withheld_last_version_gives_its_reason` |
| К9 | A1012 | `measure_book.py <проверок> <страниц>` — замер, числа строкой в PR |
| К9 | A1012 | шаг оракула `stack_oracle_book.step_book` — джоба `stack` |
| К9 | A1012 | `test_stack_oracle_book.py::test_a1012_book_answer_is_judged` |
| К9 | A1012 | `test_stack_oracle_book.py::test_a1012_fresh_container_has_the_limit_of_a_worker_copy` |
| К9 | A1012 | `test_stack_oracle_book.py::test_a1012_red_book_step_names_the_problem` |
| К9 | A1012 | `test_stack_oracle_book.py::test_a1012_silent_container_is_red` |
| К9 | A1012 | `test_stack_oracle_book.py::test_a1012_book_service_is_the_worker_with_a_memory_limit` |
| К9 | A1012 | `test_stack_oracle_book.py::test_a1012_book_is_built_near_the_target_and_is_good` |
| К9 | A1012 | `test_stack_oracle_book.py::test_a1012_a_book_with_an_entry_gives_the_reason` |
| К9 | A1012 | `test_stack_oracle_book.py::test_a1012_cgroup_files_unread_are_none` |
| К9 | A1012 | `test_stack_oracle_book.py::test_a1012_measure_stores_the_body_and_answers_in_one_line` |
| К9 | A1012 | `test_stack_oracle_book.py::test_a1012_the_target_is_the_size_limit_of_the_book` |
| К10 | A23 | скан стоп-листа по новым и изменённым файлам — строкой в PR |

## Тесты сверх примеров

- `test_reports_recount.py::test_the_recount_reads_results_and_pages_in_one_query` — К4: пересчёт
  одним запросом; слушатель считает все запросы сеанса, лишний к чтению набора и правила оценки — ровно
  один.
- `test_reports_recount.py::test_the_recount_scores_the_row_statuses_by_the_edition_importance` —
  К4: оценка с важностью редакции; перестановка важности меняет ожидание.
- `test_reports_recount.py::test_an_error_of_rules_and_model_is_counted_and_not_scored` — К4: «Ошибка»
  проверки «правила + модель» в счёте итогов есть, в оценке её нет, как у сводки.
- `test_reports_source.py::test_the_stream_is_refused_on_the_event_loop` — поток страниц на цикле
  событий сессии — отказ словами, а не зависание.
- `test_reports_source.py::test_the_deadline_breaks_a_wait_on_a_future` — предел времени теста
  отказа сам прерывает ожидание.
- `test_reports_source.py::test_the_file_version_follows_the_last_xls_version_of_the_file_language`
  — номер версии в паспорте — следующий за последней строкой XLS на языке файла.
- `test_reports_state.py::test_file_state_of_a_missing_audit_is_refused` — нет аудита — отказ.
- `test_reports_paths.py::test_latin_letters_outside_ascii_kept`,
  `::test_greek_letters_opened`, `::test_letter_with_combining_mark_opened_whole`,
  `::test_marks_in_a_row_after_letter_opened`, `::test_mark_not_after_opened_letter_kept`,
  `::test_digits_outside_ascii_kept` — граница «буквами» пути: латиница и цифры вне ASCII — процентами,
  прочие письма и знаки-модификаторы за ними — буквами.
- `test_reports_readback.py::test_parts_off_the_declared_list_not_released`,
  `::test_foreign_markup_in_any_part_not_released` — К5, состав архива и чужая разметка: «файл не
  читается».
- `test_reports_hidden.py::test_entry_in_the_basis_alone_is_our_text_and_withholds` — К6: запись в
  одном «Основании», при чистой детали, — наш текст: файл не выходит.
- `test_reports_readback.py::test_broken_compression_of_a_part_not_released` — К5: отказ `zlib` на
  битых сжатых данных части — «файл не читается», а не исключение.
- `test_reports_numbers.py::test_formula_in_a_sheet_of_another_name_not_released` — К5: формула в
  листе, которого в «Виде файла» нет.
