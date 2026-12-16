# Tasks — Ч5.1б «Запись и этап» (`ch5-01b-checks-stage`)

Новый режим по слову владельца 2026-12-14: критерии и примеры — `spec.md`, здесь — тест каждого
примера. Тесты — на настоящем Postgres своими `TEST_DATABASE_URL` и `TEST_REDIS_URL`; весь набор —
в CI.

Урок этой поставки — L515; литерал прежней головы в тесте ревизии — случай L480.

### `test_checks_models.py`

| Пример | Критерий | Тест |
|---|---|---|
| A750 | К1 | `test_a750_check_tables_come_over_the_main_head_and_go_with_the_downgrade` |
| A750 | К1 | `test_a750_check_models_are_in_schema_and_follow_the_rules` |
| A751 | К2 | `test_a751_raw_result_rows_are_refused_by_their_own_constraint` |
| A751 | К2 | `test_a751_result_without_a_basis_is_refused_by_not_null` |
| A764 | К6 | `test_a764_a_page_unit_is_absent_at_ok_and_named_by_the_list` |

### `test_checks_record.py`

| Пример | Критерий | Тест |
|---|---|---|
| A752 | К3 | `test_a752_a_result_is_written_only_while_the_job_holds_the_audit` |
| A753 | К4 | `test_a753_pages_go_in_batches_of_the_caller_transaction` |
| A760 | К5 | `test_a760_result_rows_keep_their_recommendation_over_a_new_revision` |
| A764 | К6 | `test_a764_record_writes_the_unit_of_each_page_finding` |

### `test_checks_stage.py`

| Пример | Критерий | Тест |
|---|---|---|
| A754 | К7 | `test_a754_the_stage_gives_every_check_of_the_set_a_result` |
| A755 | К8 | `test_a755_a_stopped_stage_goes_on_from_its_place` |
| A756 | К9 | `test_a756_a_failing_rule_is_no_data_and_the_stage_goes_on` |
| A757 | К10 | `test_a757_a_database_error_leaves_no_half_written_check` |
| A758 | К11 | `test_a758_the_job_timeout_leaves_the_stage` |
| A761 | К13 | `test_a761_every_page_of_the_row_area_gets_a_row` |
| A762 | К14 | `test_a762_each_audit_keeps_the_threshold_of_its_revision` |

### `test_checks_summary.py`

| Пример | Критерий | Тест |
|---|---|---|
| A759 | К12 | `test_a759_the_summary_is_the_score_over_the_written_statuses` |
| A759 | К12 | `test_a759_an_audit_without_results_has_no_score` |
| A759 | К12 | `test_a759_a_number_beyond_bigint_is_refused` |

### `test_checks_rules.py`

| Пример | Критерий | Тест |
|---|---|---|
| A763 | К15 | `test_a763_a_rule_off_the_area_of_its_row_is_named` |

### Хуки

| Пример | Критерий | Тест |
|---|---|---|
| A23 | К16 | хук сканера слов, обе стадии |

Тесты сверх примеров:
- `test_checks_models.py::test_other_raw_result_rows_are_refused_by_their_own_constraint`
- `test_checks_models.py::test_the_basis_kind_follows_the_status_of_a_result_and_of_a_page`
- `test_checks_models.py::test_nul_in_a_detail_is_not_taken_by_the_base`
- `test_checks_models.py::test_an_audit_or_a_result_with_rows_under_it_is_not_deleted`
- `test_checks_record.py::test_page_counts_come_from_the_tally_and_a_site_result_has_none`
- `test_checks_summary.py::test_blocks_share_rows_and_go_in_the_order_of_their_first_place`
- `test_checks_rules.py::test_rules_by_the_area_of_their_rows_give_no_line`
- `test_checks_stage.py::test_the_job_deadline_stops_the_count_in_the_middle_of_a_rule`
- `test_checks_stage.py::test_a_rule_may_await_the_loop_inside_the_engine`
- `test_checks_stage.py::test_a_long_key_page_path_is_cut_to_the_detail_limit`
- `test_checks_stage.py::test_a_page_finding_keeps_its_own_unit`
- `test_checks_basis.py::test_the_unit_of_a_rule_finding_is_a_unit_or_none`
