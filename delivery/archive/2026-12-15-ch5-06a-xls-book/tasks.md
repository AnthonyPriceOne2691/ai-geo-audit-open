# Tasks — Ч5.6а «Книга и её проверка»

Критерии и примеры — `spec.md`; тесты — `backend/tests/`.

| Критерий | Пример | Тест |
|---|---|---|
| К1, К3, К4 | A1000 | `test_reports_xls.py::test_a1000_checks_sheet_row_per_check_in_order` |
| К1 | A1000 | `test_reports_xls.py::test_a1000_site_scope_has_no_page_counts` |
| К1 | A1000 | `test_reports_xls.py::test_a1000_numbers_are_numeric_cells_equal_to_data` |
| К16 | A1000 | `test_reports_xls.py::test_a1000_every_column_has_width_text_columns_wide` |
| К16 | A1000 | `test_reports_xls.py::test_a1000_head_and_list_words_fit_their_columns` |
| К14, К11 | A1001 | `test_reports_xls.py::test_a1001_summary_passport_score_counts_blocks` |
| К11 | A1001 | `test_reports_xls.py::test_a1001_hidden_count_is_final_after_pages_stream` |
| К14 | A1001 | `test_reports_xls.py::test_a1001_site_without_checked_shows_dash_and_words` |
| К2, К3 | A1002 | `test_reports_xls.py::test_a1002_pages_sheet_only_problems_in_order` |
| К16 | A1002 | `test_reports_xls.py::test_a1002_pages_sheets_head_frozen_with_filter` |
| К2 | A1003 | `test_reports_xls.py::test_a1003_pages_continue_on_next_sheets_with_same_head` |
| К2 | A1003 | `test_reports_xls.py::test_a1003_row_limit_below_two_refused` |
| К7, К9 | A1004 | `test_reports_cells.py::test_a1004_dangerous_starts_are_text_with_quote_prefix` |
| К7, К9 | A1004 | `test_reports_cells.py::test_a1004_openpyxl_reads_same_strings` |
| К9 | A1004 | `test_reports_cells.py::test_a1004_xstring_in_tricky_book_shown_as_text` |
| К9 | A1004 | `test_reports_cells.py::test_a1004_xstring_code_escaped_so_table_shows_text` |
| К9 | A1004 | `test_reports_cells.py::test_a1004_non_finite_numbers_write_no_cell` |
| К9 | A1004 | `test_reports_cells.py::test_a1004_tricky_non_finite_value_and_threshold_left_empty` |
| К9 | A1005 | `test_reports_cells.py::test_a1005_bad_chars_replaced_tab_and_newlines_kept` |
| К9 | A1006 | `test_reports_xls.py::test_a1006_no_links_media_macros_or_names_author_is_service` |
| К8 | A1009 | `test_reports_readback.py::test_a1009_planted_entry_names_sheet_and_cell` |
| К8 | A1009 | `test_reports_readback.py::test_a1009_planted_block_names_summary_first` |
| К8 | A1009 | `test_reports_readback.py::test_a1009_planted_entry_in_document_properties_names_part` |
| К8 | A1009 | `test_reports_readback.py::test_a1009_planted_entry_in_attribute_names_part` |
| К8 | A1009 | `test_reports_readback.py::test_a1009_clean_book_is_good` |
| К8 | A1009 | `test_reports_readback.py::test_a1009_entry_written_in_char_codes_found` |
| К8 | A1009 | `test_reports_readback.py::test_a1009_char_codes_from_site_stay_text_good` |
| К8 | A1009 | `test_reports_readback.py::test_a1009_entry_in_address_form_of_path_found` |
| К8 | A1010 | `test_reports_stoplist.py::test_a1010_entry_found` |
| К8 | A1010 | `test_reports_stoplist.py::test_a1010_entry_not_found` |
| К8 | A1010 | `test_reports_stoplist.py::test_a1010_short_form_without_edge_catches_plain_words` |
| К8 | A1010 | `test_reports_stoplist.py::test_a1010_unknown_markup_refused_without_entry_text` |
| К8 | A1010 | `test_reports_stoplist.py::test_a1010_empty_list_refused` |
| К8 | A1010 | `test_reports_stoplist.py::test_a1010_domain_found_in_both_forms` |
| К8 | A1010 | `test_reports_stoplist.py::test_a1010_domain_without_other_form_still_its_own` |
| К8 | A1010 | `test_reports_stoplist.py::test_a1010_entry_found_in_percent_form` |
| К8 | A1010 | `test_reports_stoplist.py::test_a1010_percent_form_opened_three_times_at_most` |
| К8 | A1010 | `test_reports_stoplist.py::test_a1010_plus_in_address_read_as_space` |
| К10 | A1012 | `measure_book.py` — замер, числа строкой в PR |
| К10 | A1012 | `test_reports_xls.py::test_a1012_build_and_inspect_leave_no_files` |
| К10 | A1810 | `test_reports_xls.py::test_a1810_over_size_limit_refused_at_limit_same_book` |
| К10 | A1810 | `test_reports_xls.py::test_a1810_long_stream_refused_before_its_end_no_files` |
| К10 | A1810 | `test_reports_xls.py::test_a1810_default_limit_is_size_limit` |
| К15 | A23 | скан перед выкладкой — строкой в PR |

Тесты сверх спеки, без номера:

- `test_reports_xls.py::test_openpyxl_reads_book_in_both_modes` — книга читается в обоих режимах.
- `test_reports_cells.py::test_limit_counts_text_before_code_escape` — предел ячейки — по тексту
  данных, до кодов `_x005F_`.
- `test_reports_cells.py::test_clean_cuts_at_limit_in_utf16_units` — предел ячейки в единицах
  `utf-16`, пара суррогатов не рвётся.
- `test_reports_cells.py::test_cr_is_char_reference_and_quoted_at_start` — CR пишется ссылкой на
  знак и в начале получает `quotePrefix`.
- `test_reports_cells.py::test_numbers_without_exponent` — числа без экспоненты.
- `test_reports_cells.py::test_lf_at_start_quoted_inside_not` — перевод строки в начале текста
  получает `quotePrefix`, внутри — нет.
- `test_reports_cells.py::test_numbers_outside_double_write_no_cell` — число вне пределов `double`
  ячейки не даёт.
- `test_reports_cells.py::test_numbers_inside_double_write_a_cell` — число у края пределов `double`
  — ячейка.
- `test_reports_cells.py::test_column_letters` — буквы колонок.
- `test_reports_cells.py::test_empty_values_write_no_cell` — пустое значение ячейки не даёт.
- `test_reports_readback.py::test_unreadable_book_not_released` — нечитаемая книга не выходит.
- `test_reports_readback.py::test_doctype_in_any_part_not_released` — DOCTYPE в любой части — не
  выходит.
- `test_reports_readback.py::test_planted_outside_cells_of_sheet_names_part` — запись в листе вне
  ячеек — текст после них, атрибут строки или вида листа — «не выпущен», место — часть.
- `test_reports_readback.py::test_planted_in_cell_attributes_names_part_not_address` — запись в
  атрибуте ячейки, её текста или в адресе — «не выпущен», место — часть, адрес не печатается.
- `test_reports_readback.py::test_sheet_name_with_entry_not_printed_in_place` — имя листа с записью
  в причину не идёт, место — часть.
- `test_reports_readback.py::test_planted_in_part_name_not_printed` — имя части архива с записью —
  «не выпущен», имя не печатается.
- `test_reports_stoplist.py::test_entries_not_shown_in_repr` — записи списка не печатаются.

Уроки этой поставки — L477, L506.
