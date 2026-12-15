# Tasks — Ч1.8б «Вход и счётчик»

Тесты по примерам спеки; файлы — `backend/tests/`. Ниже таблицы — тесты сверх спеки без номера.

| пример | тест |
|---|---|
| A617 | `test_login.py::test_a617_a_right_password_signs_in_and_journals_it` |
| A618 | `test_login.py::test_a618_a_wrong_password_is_refused_in_words_and_journaled` |
| A619 | `test_login.py::test_a619_an_unknown_email_checks_a_dummy_hash_of_the_same_cost` |
| A620 | `test_login.py::test_a620_a_typed_text_that_is_no_email_is_not_written_anywhere` |
| A621 | `test_login.py::test_a621_a_disabled_account_is_refused_after_one_check` |
| A622 | `test_login.py::test_a622_a_password_of_300_cyrillic_letters_is_refused_in_words` |
| A623 | `test_login_attempts.py::test_a623_the_eleventh_attempt_on_an_email_is_refused_without_a_check` |
| A624 | `test_login_attempts.py::test_a624_an_address_window_spans_emails` |
| A625 | `test_login_attempts.py::test_a625_the_window_leaves_with_the_key_term` |
| A626 | `test_login_attempts.py::test_a626_a_success_clears_its_email_window_but_not_the_address_one` |
| A627 | `test_login.py::test_a627_an_expired_one_time_password_is_refused_after_the_check` |
| A628 | `test_login.py::test_a628_the_hundredth_failure_in_a_row_locks_and_alerts_once`; `test_login.py::test_a628_two_failures_at_once_on_the_hundredth_alert_once` |
| A629 | `test_login.py::test_a629_a_one_time_password_in_term_signs_in_with_the_change_flag` |
| A630 | `test_login.py::test_a630_an_old_hash_is_renewed_on_sign_in` |
| A631 | `test_login.py::test_a631_a_burst_raises_one_alert_and_another_after_quiet`; `test_login.py::test_a631_refusals_by_the_limit_do_not_count_in_the_burst` |
| A632 | `test_login_attempts.py::test_a632_without_redis_sign_in_is_closed_before_the_check` |
| A633 | `test_login_attempts.py::test_a633_concurrent_attempts_check_no_more_hashes_than_the_limit` |
| A634 | `test_login.py::test_a634_the_hash_is_checked_off_the_event_loop` |
| A635 | `test_config.py::test_a635_a_zero_login_setting_refuses_the_start_by_name` |
| A636 | `test_login_attempts.py::test_a636_mapped_ipv4_and_ipv6_networks_share_a_window` |
| A637 | `test_accounts_command.py::test_a637_a_reset_clears_the_email_window`; `test_accounts_command.py::test_a637_without_redis_the_reset_is_done_and_the_window_is_left` |
| A638 | `test_login_attempts.py::test_a638_the_pause_follows_the_longest_full_window` |
| A639 | `test_login_attempts.py::test_a639_redis_failing_after_the_place_keeps_the_outcome` |
| A23 | прежний тест стоп-листа |

Без номера:

- `test_login.py::test_a_success_zeroes_the_failures_in_a_row` — удача обнуляет неудачи подряд.
- `test_login.py::test_a_reset_during_the_check_refuses_and_keeps_the_one_time_hash` — сброс во
  время сверки — отказ, хеш — разового пароля.
- `test_login.py::test_an_account_closed_during_the_check_is_not_signed_in` — сотая неудача подряд
  или выключение во время сверки — отказ, записи «вход» нет.
- `test_login.py::test_the_dummy_hash_is_ready_after_the_first_sign_in_of_a_known_email` —
  подставной хеш готов после первого входа знакомой почтой: первый запрос незнакомой почты не стоит
  двух хешей.
- `test_login.py::test_99_failures_in_a_row_raise_no_alert_and_keep_the_account_open` — 99 неудач
  подряд — тревоги нет, учётка открыта.
- `test_login.py::test_the_burst_alert_comes_above_the_threshold_not_on_it` — на пороге тревоги
  нет, на пороге + 1 — есть.
- `test_login_attempts.py::test_the_far_end_of_a_64_network_is_in_the_same_window` — край /64.
- `test_login_attempts.py::test_a_variant_of_the_email_counts_in_its_window` — почта с пробелами
  по краям и в другом регистре считается в окне той же почты.
- `test_login_attempts.py::test_a_redis_that_takes_no_connection_closes_sign_in_within_the_connect_term`
  — соединение с Redis не устанавливается: отказ быстрее 1,5 с сроком соединения клиента входа.
- `test_login_attempts.py::test_a632_without_redis_sign_in_is_closed_before_the_check[oom]` —
  `OOM` — «вход временно недоступен».
- `test_accounts_command.py::test_a_reset_by_a_variant_of_the_email_clears_its_window` —
  `user-reset` почтой с пробелами и в верхнем регистре снимает окно той же почты.
- `test_accounts.py::test_a_reset_zeroes_the_failures_in_a_row_in_its_transaction` — сброс ставит
  неудачи подряд 0 в своей транзакции.
- `test_config.py::test_login_setting_of_one_is_accepted` — 1 принята у каждой настройки.
- `test_config.py::test_login_defaults_are_the_example_values` — умолчания равны `.env.example`.
- `test_hash_writers.py::test_a_write_by_a_key_in_brackets_and_by_update_is_named` — страж записей
  хеша видит ключ в скобках и `update(…)`: так пишет перехеш входа; `login._enter` — в его списке.
- `test_access_models.py` — ревизия `0014`: колонки, ограничение неудач подряд, откат —
  `test_login_counts_revision_comes_over_old_users_and_goes_with_its_downgrade`,
  `test_failed_in_row_below_zero_is_refused_by_its_check`,
  `test_new_row_has_no_failures_in_row_and_no_last_login`; прежний
  `test_users_columns_are_the_spec_table_and_only_the_expiry_is_null` стал
  `test_users_columns_are_the_spec_table_and_only_the_two_times_are_null` — пуст может быть и
  последний вход.

Уроки этой поставки — L478, L479, L480, L507: `delivery/archive/INDEX.md`.
