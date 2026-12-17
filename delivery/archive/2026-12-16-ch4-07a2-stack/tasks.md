# Tasks — ch4-07a2-stack

По слову владельца 2026-12-14 (новый режим) задачи — тесты по примерам спеки: критерий → тесты.
Тесты с номерами — доля а2 набора r2, подписанного ведущей со спекой v0.3.2 (2026-12-14T11:18:17Z);
раскладка а1 и а2 — строка разреза в шапке `spec.md`; тесты без номера — дописаны в а2. Сначала
красным коммитом, потом код; К7 — так же, после первого прогона а1. Пути —
`backend/tests/`; стенд (`-m stand`) идёт шагом джобы `stack` против поднятого стека; доли набора
`tests-shard`, полный список их суммы `tests` и порчи снимают метки `chromium` и `stand` явно.

## Примеры спеки → тесты

| Пример | Критерий | Тесты |
|---|---|---|
| A1430 | К2 | `test_stack_browser.py::test_a1430_each_spoiled_browser_service_is_a_finding`<br>`test_stack_browser.py::test_a1430_a_sound_browser_service_has_no_findings` |
| A1437 | К7 | `test_stack_browser_stand.py::test_a1437_the_browser_has_only_loopback` |
| A1438 | К7 | `test_stack_browser_stand.py::test_a1438_the_worker_enters_only_with_the_generation_key` |
| A1439 | К6, К7 | `test_stack_browser_stand.py::test_a1439_the_sandbox_is_on_under_the_built_profile`<br>`test_stack_browser_stand.py::test_a1439_the_built_profile_is_attached_to_the_service` |
| A1440 | К9 | `test_deploy_browser.py::test_a1440_a_prod_overlay_without_browser_limits_is_a_finding`<br>`test_deploy_browser.py::test_a1440_the_resource_check_counts_the_browser_limit`<br>`test_deploy_browser.py::test_a1440_a_foreign_or_missing_profile_stops_before_the_service`<br>`test_deploy_browser.py::test_a1440_the_profile_is_taken_without_start_or_run`<br>`test_deploy_browser.py::test_a1440_a_foreign_or_unloaded_apparmor_profile_stops_before_the_service`<br>`test_deploy_browser.py::test_a1440_browser_without_a_key_does_not_start`<br>`test_deploy_browser.py::test_a1440_the_browser_image_comes_from_the_server_file`<br>`test_deploy_browser.py::test_a1440_up_installs_and_enables_the_reset_unit`<br>`test_deploy_browser.py::test_a1440_a_reset_unit_not_enabled_is_a_refusal_after_changes` |
| A1469 | К8 | `test_render_reset.py::test_a1469_links_in_the_volume_do_not_lead_the_write_out`<br>`test_stack_browser_stand.py::test_a1469_a_reset_gives_a_new_container_and_key_after_the_old_is_gone` |
| A1501 | К8 | `test_render_reset.py::test_a1501_compose_commands_share_the_deploy_project_and_files`<br>`test_render_reset.py::test_a1501_no_ready_when_ps_fails_or_misses_a_live_container`<br>`test_render_reset.py::test_a1501_the_key_is_nowhere_in_logs_output_or_args`<br>`test_render_reset.py::test_a1501_requests_during_a_reset_merge_into_one` |

## Тесты сверх спеки, без номера

- `test_ci_marks.py::test_the_suite_jobs_deselect_the_chromium_and_stand_marks`
- `test_ci_marks.py::test_the_chromium_and_stand_marks_run_in_their_steps`
- `test_ci_marks.py::test_the_run_marks_are_registered`
- `test_ci_marks.py::test_the_marked_files_are_the_files_of_their_step` — случай `stand`: правило
  пришло с Ч4.7а3, метка в его список — здесь
- `test_ci_marks.py::test_mutation_runs_deselect_the_chromium_and_stand_marks`
- `test_deploy_browser.py::test_the_prod_overlay_gives_browser_limits_journal_and_server_image`
- `test_deploy_browser.py::test_the_profiles_container_is_named_as_a_one_off_of_the_deploy`
- `test_deploy_browser.py::test_the_compose_profile_path_is_where_the_deploy_puts_it`
- `test_deploy_browser.py::test_the_deploy_writes_the_browser_image_line`
- `test_deploy_browser.py::test_the_key_has_one_name_in_the_service_the_stack_and_the_reset`
- `test_deploy_browser.py::test_the_server_memo_names_the_digests_the_profile_and_the_reset_unit`
- `test_deploy_live.py::test_the_live_overlay_check_gives_every_image_of_the_deploy`
- `test_deploy_live.py::test_the_live_up_digests_are_every_digest_flag_of_up`
- `test_deploy_verify_browser.py::test_the_skipped_name_is_the_key_of_the_reset`
- `test_deploy_verify_browser.py::test_generation_key_of_browser_is_not_compared_and_not_said`
- `test_deploy_verify_browser.py::test_other_variables_of_browser_are_still_compared`
- `test_render_protocol.py::test_worker_and_service_take_the_same_limit_strings`
- `test_render_reset.py::test_an_empty_ps_without_a_live_container_is_a_first_generation`
- `test_render_reset.py::test_ready_is_the_new_key_for_the_worker_only`
- `test_render_reset.py::test_ready_waits_until_no_old_container_is_found`
- `test_render_reset.py::test_no_ready_when_the_new_service_is_not_healthy_or_the_old_stays`
- `test_render_reset_unit.py::test_reset_units_are_one_path_unit_and_its_service`
- `test_render_reset_unit.py::test_the_path_unit_watches_the_request_without_a_trigger_limit`
- `test_render_reset_unit.py::test_the_service_runs_the_reset_once_without_a_start_limit`
- `test_render_reset_unit.py::test_no_generation_key_in_the_unit_files`
- `test_render_reset.py::test_a_docker_refusal_is_not_a_gone_container`
- `test_render_reset.py::test_the_older_docker_wording_is_a_gone_container`
- `test_render_reset.py::test_a_folder_in_place_of_a_file_is_moved_aside`
- `test_render_reset.py::test_what_can_not_be_taken_is_a_refusal_in_words`
- `test_render_reset.py::test_ready_that_can_not_be_written_is_a_refusal_in_words`
- `test_render_reset_unit.py::test_a_failed_reset_pauses_before_the_next_start`
- `test_deploy_browser.py::test_a_ready_that_can_not_be_taken_is_a_refusal_after_changes`
- `test_stack_browser.py::test_every_volume_the_worker_writes_has_its_folder_in_the_image`
- `test_stack_browser.py::test_a_spoiled_folder_of_the_worker_volume_is_found`
- `test_stack_browser.py::test_browser_rules_follow_db_connections_in_order`
- `test_stack_browser.py::test_each_further_browser_condition_is_a_finding`
- `test_stack_browser.py::test_other_forms_of_a_sound_browser_are_not_findings`
- `test_stack_browser.py::test_apparmor_is_only_the_profile_of_the_service`
- `test_stack_browser.py::test_under_prod_the_browser_journal_is_judged_by_journald`
- `test_stack_browser.py::test_segments_sees_no_default_network_under_network_mode_none`
- `test_stack_oracle_up.py::test_the_step_images_are_the_images_of_the_deploy`
- `test_stack_oracle.py::test_the_oracle_raises_its_stack_without_the_browser` (К7)
- `test_stack_oracle_up_browser.py::test_k7_the_browser_image_is_built_and_the_stack_is_left_to_the_stand`
- `test_stack_oracle_up_browser.py::test_k7_the_browser_of_the_first_and_second_up_is_judged`
- `test_stack_oracle_up_browser.py::test_k7_without_the_runner_temp_the_stack_is_not_left`
- `test_stack_oracle_up_browser.py::test_k7_without_the_built_profile_red_before_any_command`
- `test_stack_oracle_up_browser.py::test_k7_a_stub_left_at_the_end_is_red_and_the_stack_is_not_left`
- `test_stack_stand.py::test_k7_the_stand_runs_on_the_left_stack_and_its_teardown_follows`
- `test_stack_stand.py::test_k7_teardown_left_behind_is_red_after_a_green_stand`
- `test_stack_stand.py::test_k7_without_the_handoff_red_without_the_stand`
- `test_stack_stand.py::test_k7_a_late_stand_is_red_and_the_teardown_still_runs`
- `test_stack_stand.py::test_k7_outside_a_pull_request_the_stand_is_skipped_in_words`
- `test_stack_stand.py::test_k7_without_a_command_the_wrapper_refuses`
- `test_stack_stand.py::test_k7_the_stand_step_stands_between_the_oracle_and_the_live_runs`

С номерами прежних спек выката и оракула (их строки — в архиве):

- `test_deploy_rehearsal.py::test_rehearsal_without_all_digests_is_refused_before_any_command`
- `test_deploy_up.py::test_registry_answer_is_a_refusal_in_words` — случай `browser-denied` (A187)
- `test_registry_rehearsal.py::test_k4_containers_checked_against_digest_image_ids` (A1917)
- `test_deploy_rehearsal.py::test_a187_without_rehearsal_the_ci_machine_still_needs_the_digests`
- `test_stack_oracle.py::test_a73_a87_a179_rules_step_wants_all_services_and_rules`

Урок этой поставки — L545.
