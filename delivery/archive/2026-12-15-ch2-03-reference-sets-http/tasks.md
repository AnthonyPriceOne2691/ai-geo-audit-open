# Tasks — Ч2.3 «Справочник и наборы по HTTP»

Тесты по примерам спеки — красный коммит до кода, затем код. Критерии — `spec.md`, «Критерии
приёмки»; у каждого теста номер примера — в имени и в начале докстринга.

| Пример | Критерии | Тест |
|---|---|---|
| A1190 | К2, К3 | `backend/tests/test_api_reference.py::test_a1190_active_revision_reads_as_contract_rows` |
| A1191 | К8 | `backend/tests/test_api_reference.py::test_a1191_not_loaded_reads_empty_and_refuses_edits_in_words` |
| A1192 | К2 | `backend/tests/test_api_reference.py::test_a1192_check_card_has_its_texts_and_unknown_codes_are_not_found` |
| A1193 | К2, К3 | `backend/tests/test_api_reference_write.py::test_a1193_preview_reports_old_and_new_and_writes_nothing` |
| A1193 | К2, К3 | `backend/tests/test_reference_edit.py::test_a1193_preview_and_write_name_the_new_revision_number` |
| A1194 | К2 | `backend/tests/test_api_reference_write.py::test_a1194_changes_write_revision_2_from_an_edit` |
| A1195 | К5 | `backend/tests/test_api_reference_write.py::test_a1195_a_stale_revision_is_a_conflict_and_two_at_once_write_once` |
| A1195 | К5 | `backend/tests/test_reference_edit.py::test_a1195_stale_and_not_loaded_are_their_own_refusal_classes` |
| A1196 | К3, К6 | `backend/tests/test_api_reference_write.py::test_a1196_all_data_reasons_come_at_once_in_order_of_changes` |
| A1197 | К7 | `backend/tests/test_api_reference_write.py::test_a1197_a_body_out_of_schema_is_invalid` |
| A1197 | К7 | `backend/tests/test_api_reference_write.py::test_a1197_a_number_in_a_wrong_form_is_invalid_before_the_data_layer` |
| A1198 | К8 | `backend/tests/test_api_reference_write.py::test_a1198_a_failure_at_commit_is_unavailable_with_retry` |
| A1198 | К8 | `backend/tests/test_api_reference_write.py::test_a1198_a_failure_while_writing_is_internal_without_its_text` |
| A1198 | К8 | `backend/tests/test_api_reference_write.py::test_a1198_a_held_lock_is_busy_with_retry_after` |
| A1198 | К8 | `backend/tests/test_reference_edit.py::test_a1198_a_held_lock_is_the_busy_refusal_class` |
| A1199 | К1 | `backend/tests/test_api_reference_rights.py::test_a1199_reference_routes_by_role` |
| A1200 | К12 | `frontend/src/api/client.test.ts` — «A1200, A1218 [договор]: причины отказа и пауза до повтора» — A1200 |
| A1200 | К12 | `backend/tests/test_api_refusal_kinds.py::test_a1200_a43_and_this_file_together_judge_every_sample` |
| A1200 | К12 | `backend/tests/test_api_refusal_kinds.py::test_a1200_new_kinds_are_in_code_and_in_the_samples` |
| A1200 | К12 | `backend/tests/test_api_refusal_kinds.py::test_a1200_refusal_response_carries_reasons_in_order` |
| A1200 | К12 | `backend/tests/test_api_refusal_kinds.py::test_a1200_rejected_sample_names_its_reasons_and_conflict_is_plain` |
| A1201 | К4, К10 | `backend/tests/test_api_sets.py::test_a1201_limits_out_of_range_are_invalid` |
| A1201 | К4, К10 | `backend/tests/test_api_sets.py::test_a1201_list_is_ordered_counted_and_paged` |
| A1202 | К4 | `backend/tests/test_api_sets.py::test_a1202_catalog_has_checks_metrics_and_answers` |
| A1202 | К4 | `backend/tests/test_api_sets.py::test_a1202_catalog_without_reference_keeps_the_catalogs` |
| A1203 | К4 | `backend/tests/test_api_sets.py::test_a1203_archived_card_shows_the_last_archived_version` |
| A1203 | К4 | `backend/tests/test_api_sets.py::test_a1203_builtin_card_lists_the_whole_revision_and_catalogs` |
| A1203 | К4 | `backend/tests/test_api_sets.py::test_a1203_card_shows_versions_with_sorted_codes` |
| A1203 | К4 | `backend/tests/test_api_sets.py::test_a1203_unknown_and_malformed_ids` |
| A1204 | К4, К6 | `backend/tests/test_api_sets_write.py::test_a1204_body_out_of_schema_is_invalid` |
| A1204 | К4, К6 | `backend/tests/test_api_sets_write.py::test_a1204_create_makes_draft_1_behind_the_gate` |
| A1204 | К4, К6 | `backend/tests/test_api_sets_write.py::test_a1204_data_rules_refuse_in_words` |
| A1204 | К4, К6 | `backend/tests/test_api_sets_write.py::test_a1204_without_reference_is_rejected_like_the_reference_route` |
| A1205 | К4, К5 | `backend/tests/test_api_sets_write.py::test_a1205_a_sign_and_models_out_of_schema_are_invalid` |
| A1205 | К4, К5 | `backend/tests/test_api_sets_write.py::test_a1205_save_draft_by_its_sign` |
| A1205 | К4, К5 | `backend/tests/test_api_sets_write.py::test_a1205_save_from_the_active_starts_a_new_draft_and_other_draft_conflicts` |
| A1205 | К4, К5 | `backend/tests/test_sets_drafts.py::test_a1205_a_stale_sign_is_the_stale_refusal_class` |
| A1206 | К4, К5 | `backend/tests/test_api_sets_write.py::test_a1206_discard_by_sign_and_whole_set_without_publications` |
| A1207 | К4, К5 | `backend/tests/test_api_sets_write.py::test_a1207_publish_repeat_and_two_at_once` |
| A1208 | К4, К5, К6 | `backend/tests/test_api_sets_write.py::test_a1208_archive_by_active_number_and_repeats` |
| A1208 | К4, К5, К6 | `backend/tests/test_api_sets_write.py::test_a1208_archive_refusals_are_rejected_in_words` |
| A1209 | К4, К6 | `backend/tests/test_api_sets_write.py::test_a1209_copy_from_a_published_version` |
| A1209 | К4, К6 | `backend/tests/test_api_sets_write.py::test_a1209_description_new_same_and_builtin` |
| A1210 | К8 | `backend/tests/test_api_sets_write.py::test_a1210_a_failure_at_commit_is_unavailable` |
| A1210 | К8 | `backend/tests/test_api_sets_write.py::test_a1210_a_failure_while_writing_is_internal` |
| A1210 | К8 | `backend/tests/test_api_sets_write.py::test_a1210_a_step_of_a_missing_set_is_not_found` |
| A1210 | К8 | `backend/tests/test_api_sets_write.py::test_a1210_held_lock_is_busy` |
| A1210 | К8 | `backend/tests/test_sets_drafts.py::test_a1210_other_active_missing_set_busy_and_not_loaded_classes` |
| A1211 | К1 | `backend/tests/test_api_sets_rights.py::test_a1211_sets_routes_by_role` |
| A1212 | К9 | `backend/tests/test_api_change_journal.py::test_a1212_a_written_edit_is_one_journal_entry_with_keys_only` |
| A1213 | К9 | `backend/tests/test_api_change_journal.py::test_a1213_a_journal_failure_rolls_back_the_reference_edit` |
| A1213 | К9 | `backend/tests/test_api_change_journal.py::test_a1213_a_journal_failure_rolls_back_the_set_step` |
| A1214 | К9 | `backend/tests/test_api_change_journal.py::test_a1214_each_set_step_writes_its_own_entry_and_no_write_writes_none` |
| A1215 | К9 | `backend/tests/test_migrations_change_actions.py::test_a1215_a_downgrade_over_a_change_entry_is_refused_in_words` |
| A1215 | К9 | `backend/tests/test_migrations_change_actions.py::test_a1215_the_change_actions_revision_comes_up_and_goes_down_on_an_empty_journal` |
| A1216 | К11 | `backend/tests/test_api_change_limit.py::test_a1216_a_reference_edit_and_a_set_step_at_once_pass_one` |
| A1216 | К11 | `backend/tests/test_api_change_limit.py::test_a1216_other_actions_and_old_entries_do_not_count` |
| A1216 | К11 | `backend/tests/test_api_change_limit.py::test_a1216_the_61st_write_in_an_hour_is_refused_with_retry_after` |
| A1216 | К11 | `backend/tests/test_api_change_limit.py::test_a1216_two_writes_at_the_limit_at_once_pass_one` |
| A1217 | К11 | `backend/tests/test_api_change_limit.py::test_a1217_preview_and_no_write_are_free_and_the_window_moves` |
| A1218 | К12 | `frontend/src/api/client.test.ts` — «A1200, A1218 [договор]: причины отказа и пауза до повтора» — A1218 |
| A1218 | К12 | `backend/tests/test_api_refusal_kinds.py::test_a1218_refusal_with_its_own_retry_after_goes_out_as_given` |
| A1218 | К12 | `backend/tests/test_api_refusal_kinds.py::test_a1218_too_many_changes_sample_has_a_retry_after_pattern` |
| A1219 | К13 | `backend/tests/test_api_routes.py::test_a1219_reference_and_sets_routes_are_exactly_the_contract` |

Правки готовых тестов слоя данных — подклассы отказов и номер новой редакции:
`test_reference_edit.py`, `test_sets_drafts.py`, `test_sets_create.py`. Общий выдуманный
справочник примеров — `backend/tests/reference_http_sample.py`. Правки по строкам PR — A51 Ч1.3б
(`test_api_app.py`), A52 (`test_api_walks.py`), A58 (`test_api_limits.py`), `test_api_health.py`
и образцы видов — `contracts/api-refusals.json`, `frontend/src/api/contract.test.ts`,
`frontend/src/test/contract.ts`. Номер ревизии — `dbtools.HEAD` и пробы ревизий
`backend/tests/probe_revisions/` сдвигаются вместе с ревизией действий правок.

По чтению риска четвёртой (2026-12-15): [П]1 — правка справочника и шаг набора одной учётки
разом, их ставит друг за другом только замок строки учётки, — тест A1216 выше; [М]1 — замок
строки учётки в крючке, не дождались — у обоих писателей 503 `busy` (К8) —
`backend/tests/test_api_change_lock.py::test_the_account_row_held_past_the_wait_is_busy_for_both_writers`,
без номера примера: примеры A1198 и A1210 называют замки справочника и наборов.

Уроки этой поставки — L502, L503.
