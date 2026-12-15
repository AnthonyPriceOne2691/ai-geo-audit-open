# Tasks — ch4-07a1-browser

По слову владельца 2026-12-14 (новый режим) задачи — тесты по примерам спеки: критерий → тесты.
Тесты — доля а1 набора r2, подписанного ведущей вместе со спекой v0.3.2 (2026-12-14T11:18:17Z);
раскладка а1 и а2 — строка разреза в шапке `spec.md`. Сначала красным коммитом, потом код. Пути —
`backend/tests/`; тесты с Chromium (`-m chromium`) идут своим шагом CI против Chromium образа
службы; основной pytest джобы `tests` снимает метку явно.

## Примеры спеки → тесты

| Пример | Критерий | Тесты |
|---|---|---|
| A1431 | К1 | `test_dockerfiles.py::test_a1431_each_spoiled_browser_dockerfile_is_red`<br>`test_dockerfiles.py::test_a1431_a_sound_browser_dockerfile_is_green` |
| A1432 | К3 | `test_render_protocol.py::test_a1432_a_broken_frame_ends_the_session`<br>`test_render_protocol.py::test_a1432_the_first_frame_is_cut_before_json`<br>`test_render_protocol.py::test_a1432_the_key_is_never_in_a_frame`<br>`test_render_protocol.py::test_a1432_other_protocol_versions_are_named` |
| A1433 | К4 | `test_render_service.py::test_a1433_only_the_generation_key_opens_a_session`<br>`test_render_service.py::test_a1433_a_second_session_is_refused`<br>`test_render_service.py::test_a1433_a_foreign_peer_is_cut_before_the_first_frame`<br>`test_render_service.py::test_a1433_a_health_probe_does_not_spend_the_session` |
| A1434 | К4 | `test_render_service.py::test_a1434_each_session_gets_a_new_process_and_browser` |
| A1435 | К5 | `test_render_service.py::test_a1435_markup_is_rendered_without_a_single_request` |
| A1502 | К6 | `test_seccomp_browser.py::test_a1502_the_built_profile_is_the_source_plus_the_list`<br>`test_seccomp_browser.py::test_a1502_a_foreign_source_digest_builds_nothing`<br>`test_seccomp_browser.py::test_a1502_each_spoiled_build_is_red` |

Примеры Ч4.7а2 (A1430, A1437–A1440, A1469, A1501) и функций Ч4.7б и Ч4.7в — в их PR; гейт
называет их «без ссылки в тестах» до тех пор.

## Тесты сверх спеки, без номера

- `test_dockerfiles.py::test_a_backend_user_by_name_leaves_the_uid_unchecked_and_is_red`
- `test_dockerfiles.py::test_further_spoiled_browser_dockerfile_is_red`
- `test_dockerfiles.py::test_a_browser_image_outside_the_scan_list_is_named`
- `test_dockerfiles.py::test_playwright_or_node_in_the_backend_image_is_red`
- `test_dockerfiles.py::test_playwright_in_the_main_dependencies_reaches_the_backend_image`
- `test_dockerfiles.py::test_the_browser_image_takes_the_base_fixes_of_the_backend_image`
- `test_dockerfiles.py::test_a_new_base_fix_of_the_backend_image_is_red_for_the_browser_image`
- `test_dockerfiles.py::test_base_fixes_count_only_in_the_final_stage`
- `test_render_chromium.py::test_the_session_chromium_is_headless_with_the_sandbox_and_the_path_of_the_image`
- `test_render_chromium.py::test_the_drawing_takes_the_error_classes_of_playwright`
- `test_render_chromium.py::test_the_browser_is_closed_when_the_session_breaks`
- `test_render_protocol.py::test_only_the_first_frame_has_the_small_limit`
- `test_render_protocol.py::test_break_reasons_are_distinct_words`
- `test_render_protocol.py::test_messages_come_back_as_they_were_sent`
- `test_render_protocol.py::test_a_stream_byte_by_byte_gives_the_same_messages`
- `test_render_protocol.py::test_service_refusals_are_codes_named_by_the_worker`
- `test_render_protocol.py::test_limits_are_read_from_their_keys_at_call_time`
- `test_render_protocol.py::test_an_unset_limit_is_refused_by_its_name`
- `test_render_client.py::test_a_link_in_place_of_the_socket_is_refused_before_connect`
- `test_render_client.py::test_a_path_that_is_not_a_socket_is_refused_before_connect`
- `test_render_client.py::test_a_foreign_service_uid_is_refused_before_the_first_frame`
- `test_render_client.py::test_another_generation_is_refused_by_compare_digest`
- `test_render_client.py::test_an_entry_is_hello_session_and_end_with_a_new_challenge`
- `test_render_client.py::test_no_service_asks_for_a_retry`
- `test_render_client.py::test_a_service_closing_before_the_proof_asks_for_a_retry`
- `test_render_client.py::test_the_client_names_both_protocol_versions`
- `test_render_client.py::test_the_peer_uid_of_a_socket_pair_is_this_process_uid`
- `test_render_service.py::test_chromium_of_a_session_runs_headless_with_its_sandbox`
- `test_render_service.py::test_nothing_in_the_service_turns_the_sandbox_off`
- `test_render_service.py::test_the_service_takes_the_key_from_one_name`
- `test_render_service.py::test_a_dropped_session_ends_the_service`
- `test_render_service.py::test_the_key_never_leaves_the_service`
- `test_render_service.py::test_the_service_does_not_start_without_a_key`
- `test_render_protocol.py::test_limits_below_the_floor_are_refused_with_words`
- `test_render_protocol.py::test_limits_at_the_floor_are_good`
- `test_render_protocol.py::test_an_off_schema_frame_is_named_by_its_own_words`
- `test_render_protocol.py::test_the_first_frame_must_be_the_entry`
- `test_render_protocol.py::test_too_long_frames_are_named_with_both_numbers`
- `test_render_protocol.py::test_a_stream_cut_inside_a_message_is_a_break`
- `test_render_protocol.py::test_nothing_is_kept_after_a_break`
- `test_render_protocol.py::test_messages_per_render_are_counted_from_the_entry_to_the_render`
- `test_render_protocol.py::test_a_frame_is_compact_json_in_utf_8_after_its_length`
- `test_render_client.py::test_a_swapped_socket_or_service_does_not_ask_for_a_retry`
- `test_render_client.py::test_an_unreadable_path_or_peer_asks_for_a_retry_with_the_os_words`
- `test_render_client.py::test_a_silent_service_is_given_up_after_the_entry_term`
- `test_render_client.py::test_another_message_in_place_of_the_proof_is_another_generation`
- `test_render_client.py::test_renders_go_one_by_one_and_are_counted`
- `test_render_client.py::test_a_break_in_a_render_asks_for_a_retry`
- `test_render_client.py::test_a_dead_connection_asks_for_a_retry_on_send_and_receive`
- `test_render_client.py::test_a_reset_connection_is_the_end_of_the_stream`
- `test_render_service.py::test_a_result_within_the_frame_goes_as_it_is`
- `test_render_service.py::test_a_screen_over_the_frame_is_a_failed_render_without_bytes`
- `test_render_service.py::test_a_dom_over_the_frame_is_cut_at_a_character_with_one_mark`
- `test_render_service_log.py::test_a_session_leaves_two_lines_and_no_socket`
- `test_render_service_log.py::test_a_broken_entry_is_logged_and_does_not_spend_the_session`
- `test_render_service_log.py::test_two_entries_before_a_session_give_one_session`
- `test_render_service_log.py::test_a_broken_session_is_logged_with_its_reason`
- `test_render_service_log.py::test_a_socket_error_in_a_session_is_a_broken_session`
- `test_render_service_log.py::test_a_foreign_error_in_a_session_is_logged_with_its_traceback`
- `test_render_service_log.py::test_a_foreign_peer_is_logged_with_what_is_known`
- `test_render_service_log.py::test_a_socket_that_does_not_bind_is_closed_and_the_mask_is_back`
- `test_render_service_log.py::test_a_connection_accepted_after_the_session_is_closed`
- `test_render_service_log.py::test_a_refusal_to_a_gone_worker_is_not_an_error`
- `test_render_service_log.py::test_the_sweep_goes_on_past_a_folder_and_a_vanished_file`
- `test_render_service_log.py::test_a_link_to_an_unreadable_target_is_swept_and_the_service_listens`
- `test_render_service_log.py::test_the_sweep_never_takes_the_current_folder`
- `test_render_service_log.py::test_a_socket_removed_by_someone_else_does_not_fail_the_exit`
- `test_render_entry.py::test_a_whole_second_has_three_zero_digits_of_milliseconds`
- `test_render_entry.py::test_a_journal_line_keeps_only_the_extra_fields`
- `test_config.py::test_a_render_limit_below_one_is_refused`
- `test_seccomp_browser.py::test_the_repo_pins_the_list_the_docker_tag_and_both_digests`
- `test_seccomp_browser.py::test_the_list_holds_no_forbidden_call`
- `test_seccomp_browser.py::test_the_apparmor_profile_is_the_default_plus_one_rule`
- `test_ci_marks.py::test_the_tests_job_deselects_the_chromium_mark`
- `test_ci_marks.py::test_the_chromium_mark_runs_in_its_own_step`
- `test_ci_marks.py::test_the_chromium_mark_is_registered`
- `test_ci_marks.py::test_marks_sound_forms_have_no_problems`
- `test_ci_marks.py::test_marks_copies_are_red_and_named`
- `test_ci_marks.py::test_mutation_runs_deselect_the_chromium_mark`
  <!-- Контракт меток вынесен из `test_ci_contract.py` в свой файл: предел длины тестов 1000
       строк (хук `file-length`); правила и копии — без правки. -->

## Смежное

- `test_image_scan.py`: в списке скана — образ `browser` (К1).
- Сверки одного имени ключа поколения и имени профиля AppArmor с правилами стека — Ч4.7а2: им
  нужен `ops/stack_browser.py`; здесь имена сверяются литералом.

## Пробы открытия (до кода, по «можно» ведущей 2026-12-14)

- [x] Playwright 1.65.2 против chromium Debian trixie-security (проба 2026-12-14, мак arm64,
      Docker 29.9.3; `--network none`, `--cap-drop ALL`, no-new-privileges, корень только для
      чтения): запуск по пути к файлу без `playwright install`. Профиль Docker по умолчанию —
      «Chromium sandboxing failed!»; с chroot, clone, unshare — песочница есть: рендереры под
      двумя фильтрами seccomp и во вложенных PID-пространствах; с `setns` — то же, он не нужен.
      keyctl и io_uring_setup — EPERM. Перехват (К7, К13): обработчик видит только первый запрос
      цепочки — 302 из `route.fulfill` браузер проходит сам, мимо обработчика, и без сети
      получает отказ; перенаправления — забота worker (Ч4.7а2 и дальше), браузеру — конечный ответ.
- [x] Память и время: страница-образец — 0,05 с, браузер около 210 МБ RSS, рендерер около
      120 МБ; страница 600 строк (12 016 px) — снимок всей страницы 0,95 с, PNG 3,2 МБ; 20 000
      строк (400 016 px) — снимок не снят, память контейнера дошла до предела 2 ГиБ: высота
      снимка и `mem_limit` — К8 и К13–К14. Образ службы — 1385 МБ, образ тестов — 1414 МБ.
- [x] Тесты `chromium` в образе тестов под собранным профилем: 3 из 3, 8 прогонов подряд по
      2–3 с; без профиля — 3 из 3 красные «Chromium sandboxing failed!».
- [ ] AppArmor — ветка-проба на раннере CI (ждёт слова владельца): нужен профиль — файл и тест
      здесь, загрузка на сервер — Ч4.7а2, строкой ведущей и владельцу до кода.
- [x] Шрифты Debian: fonts-dejavu-core 2.37-8, fonts-liberation 1:2.1.5-3 — версии выпуска
      trixie, не trixie-security; журнала изменений в образе нет, дата — по архиву Debian.

Уроки этой поставки — L514, L467, L468, L469, L494.
