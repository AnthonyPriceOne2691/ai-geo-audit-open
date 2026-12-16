# Tasks — Ч1.12б «Настройки и ключи по HTTP, смена мастер-ключа»

Тесты по примерам спеки — красный коммит до кода, затем код. Критерии — `spec.md`, «Критерии
приёмки»; у каждого теста номер примера — в имени и в начале докстринга.

| Пример | Критерии | Тест |
|---|---|---|
| A1860 | К1, К4 | `backend/tests/test_api_settings.py::test_a1860_settings_without_rows_read_as_defaults` |
| A1861 | К1, К4, К10 | `backend/tests/test_api_settings.py::test_a1861_a_new_number_is_written_and_shown_with_its_author` |
| A1861 | К1, К4, К10 | `backend/tests/test_api_settings.py::test_a1861_the_next_claim_sees_the_new_number` |
| A1862 | К1 | `backend/tests/test_api_settings.py::test_a1862_a_body_out_of_schema_is_invalid` |
| A1862 | К1 | `backend/tests/test_api_settings.py::test_a1862_a_number_out_of_range_is_rejected_in_words` |
| A1863 | К1, К5 | `backend/tests/test_api_settings.py::test_a1863_a_held_lock_is_busy_with_retry_after` |
| A1863 | К1, К5 | `backend/tests/test_api_settings.py::test_a1863_a_stale_sign_is_a_conflict_and_the_same_value_is_not` |
| A1863 | К1, К5 | `backend/tests/test_api_settings.py::test_a1863_of_two_edits_at_once_one_is_written` |
| A1864 | К6 | `backend/tests/test_api_settings.py::test_a1864_a_bad_number_for_a_bad_base_is_still_rejected` |
| A1864 | К6 | `backend/tests/test_api_settings.py::test_a1864_a_bad_value_in_the_base_is_named_and_repaired` |
| A1865 | К1 | `backend/tests/test_api_settings.py::test_a1865_300_pairs_and_an_empty_list_are_written` |
| A1865 | К1 | `backend/tests/test_api_settings.py::test_a1865_a_list_against_the_rules_is_rejected_in_words` |
| A1865 | К1 | `backend/tests/test_api_settings.py::test_a1865_a_list_out_of_schema_is_invalid` |
| A1865 | К1 | `backend/tests/test_api_settings.py::test_a1865_the_list_is_written_in_order_and_opens_the_audits` |
| A1866 | К3 | `backend/tests/test_api_settings_rights.py::test_a1866_a_setting_without_both_is_named` |
| A1866 | К3 | `backend/tests/test_api_settings_rights.py::test_a1866_every_setting_has_its_route_or_a_named_reason` |
| A1866 | К3 | `backend/tests/test_api_settings_rights.py::test_a1866_the_user_pause_has_no_common_route` |
| A1867 | К1 | `backend/tests/test_api_settings_rights.py::test_a1867_settings_routes_by_account` |
| A1868 | К2, К7 | `backend/tests/test_api_keys.py::test_a1868_key_states_come_without_values` |
| A1869 | К2, К8, К10 | `backend/tests/test_api_keys.py::test_a1869_a_key_is_set_kept_and_replaced` |
| A1870 | К7, К8 | `backend/tests/test_api_keys.py::test_a1870_a_bad_value_is_rejected_before_the_password` |
| A1870 | К7, К8 | `backend/tests/test_api_keys.py::test_a1870_a_value_over_the_schema_and_a_foreign_name` |
| A1871 | К8 | `backend/tests/test_api_keys_password.py::test_a1871_a_right_password_clears_the_window_and_keeps_the_count` |
| A1871 | К8 | `backend/tests/test_api_keys_password.py::test_a1871_a_wrong_password_is_422_journaled_and_counted` |
| A1871 | К8 | `backend/tests/test_api_keys_password.py::test_a1871_an_account_changed_while_waiting_changes_no_key` |
| A1871 | К8 | `backend/tests/test_api_keys_password.py::test_a1871_an_unparsed_address_is_refused_before_the_window` |
| A1871 | К8 | `backend/tests/test_api_keys_password.py::test_a1871_the_address_window_is_shared_with_the_sign_in` |
| A1871 | К8 | `backend/tests/test_api_keys_password.py::test_a1871_the_hundredth_failure_ends_the_passes_with_one_alert` |
| A1871 | К8 | `backend/tests/test_api_keys_password.py::test_a1871_the_window_is_one_with_the_password_change` |
| A1871 | К8 | `backend/tests/test_api_keys_password.py::test_a1871_without_redis_the_key_is_closed` |
| A1872 | К5 | `backend/tests/test_api_keys.py::test_a1872_a_stale_fingerprint_is_a_conflict` |
| A1872 | К5 | `backend/tests/test_api_keys.py::test_a1872_of_two_writes_at_once_one_is_written` |
| A1873 | К2 | `backend/tests/test_api_keys.py::test_a1873_a_key_is_dropped_once` |
| A1874 | К2 | `backend/tests/test_api_settings_rights.py::test_a1874_key_routes_by_account` |
| A1875 | К9 | `backend/tests/test_api_settings_journal.py::test_a1875_a_failure_at_commit_is_unavailable` |
| A1875 | К9 | `backend/tests/test_api_settings_journal.py::test_a1875_a_list_after_a_bad_value_is_all_added` |
| A1875 | К9 | `backend/tests/test_api_settings_journal.py::test_a1875_each_written_edit_is_one_entry_with_its_author` |
| A1875 | К9 | `backend/tests/test_api_settings_journal.py::test_a1875_without_its_entry_there_is_no_edit` |
| A1876 | К9 | `backend/tests/test_migrations_settings_actions.py::test_a1876_a_downgrade_over_a_key_entry_is_refused_in_words` |
| A1876 | К9 | `backend/tests/test_migrations_settings_actions.py::test_a1876_the_settings_actions_revision_comes_up_and_goes_down` |
| A1877 | К11 | `backend/tests/test_api_settings_journal.py::test_a1877_repeats_and_wrong_passwords_do_not_count` |
| A1877 | К11 | `backend/tests/test_api_settings_journal.py::test_a1877_the_61st_edit_of_any_kind_is_refused` |
| A1878 | К7 | `backend/tests/test_api_settings_secrets.py::test_a1878_no_value_leaves_the_request_body` |
| A1878 | К7 | `backend/tests/test_api_settings_secrets.py::test_a1878_the_body_schemas_hide_the_value_and_the_password` |
| A1879 | К12 | `backend/tests/test_ops_settings.py::test_a1879_rekey_moves_every_key_to_the_first_line` |
| A1880 | К12 | `backend/tests/test_ops_settings.py::test_a1880_an_unreadable_key_is_code_4_and_the_rest_are_done` |
| A1880 | К12 | `backend/tests/test_ops_settings.py::test_a1880_an_unreadable_row_out_of_the_registry_does_not_stop` |
| A1881 | К12 | `backend/tests/test_ops_settings.py::test_a1881_a_held_lock_is_code_1_and_nothing_changes` |
| A1881 | К12 | `backend/tests/test_ops_settings.py::test_a1881_a_rekey_and_a_key_by_http_at_once_lose_nothing` |
| A1881 | К12 | `backend/tests/test_ops_settings.py::test_a1881_a_second_rekey_catches_a_process_with_the_old_file` |
| A1882 | К13 | `backend/tests/test_ops_settings.py::test_a1882_a_bad_name_or_value_is_code_3` |
| A1882 | К13 | `backend/tests/test_ops_settings.py::test_a1882_set_shows_a_number_and_repairs_a_bad_one` |
| A1882 | К13 | `backend/tests/test_ops_settings.py::test_a1882_set_writes_the_list_from_the_input` |
| A1883 | К14 | `backend/tests/test_api_app.py::test_a51_schema_and_consoles_are_open_in_development` |
| A1883 | К14 | `backend/tests/test_api_routes.py::test_a1883_settings_and_key_routes_are_exactly_the_contract` |
| A1883 | К14 | `backend/tests/test_api_walks.py::test_a657_rights_asked_by_routes_and_exceptions_are_exactly_all_rights` |
| A1884 | К15 | `backend/tests/test_settings_contract.py::test_a1884_the_answers_have_the_form_of_the_samples` |
| A1884 | К15 | `backend/tests/test_settings_contract.py::test_a1884_the_file_names_every_answer_and_no_key_value` |
| A1933 | К1 | `backend/tests/test_api_settings_rule.py::test_a1933_the_rule_is_read_written_and_taken_by_the_next_reading` |
| A1934 | К1, К5, К6 | `backend/tests/test_api_settings_rule.py::test_a1934_a_rule_against_the_registry_is_rejected_in_words` |
| A1934 | К1, К5, К6 | `backend/tests/test_api_settings_rule.py::test_a1934_a_rule_out_of_schema_is_invalid` |
| A1934 | К1, К5, К6 | `backend/tests/test_api_settings_rule.py::test_a1934_a_stale_sign_is_a_conflict_and_a_bad_rule_is_repaired` |

Примеры Ч1.9б о смене пароля (`backend/tests/test_api_password.py`) после выноса общей сверки
остаются прежними и зелёными — К8. Второй замок той же транзакции, строка учётки, без номера примера
— `backend/tests/test_api_settings_journal.py`. Общие учётки, вызовы и прямые записи —
`backend/tests/settings_http_sample.py`; образцы ответов — `contracts/api-settings.json`. Номер
ревизии — `dbtools.HEAD` и пробы ревизий `backend/tests/probe_revisions/` сдвигаются вместе с
ревизией действий, последним шагом перед сдачей. A23 — скан перед выкладкой.

Тесты на выжившие порчи, без номеров примеров — `backend/tests/test_access_password_check.py`,
`backend/tests/test_settings_changes.py` и по одному в `test_api_keys_password.py` и
`test_ops_settings.py`. Уроки этой поставки — L504, L505: `delivery/archive/INDEX.md`.
