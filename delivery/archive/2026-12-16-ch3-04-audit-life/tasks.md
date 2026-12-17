# Tasks — Ч3.4 «Жизнь аудита и разбор зависших»

Тесты по примерам спеки; критерии — `spec.md`, «Acceptance examples». Номер примера — в имени теста и в
начале докстринга.

| Пример | Критерий | Тест |
|---|---|---|
| A1815 | К1 | `backend/tests/test_audits_beat.py::test_a1815_the_claim_and_the_stage_boundary_set_the_mark` |
| A1815 | К1 | `backend/tests/test_audits_beat.py::test_a1815_a_hold_renews_the_mark_not_more_often_than_every_15_seconds` |
| A1815 | К1 | `backend/tests/test_audits_beat.py::test_a1815_the_mark_is_the_moment_of_the_write_not_of_the_transaction` |
| A1816 | К1 | `backend/tests/test_audits_beat.py::test_a1816_a_returned_audit_is_marked_by_the_claim_and_left_alone` |
| A1816 | К1 | `backend/tests/test_audits_beat.py::test_a1816_an_empty_mark_is_set_by_the_pass_and_the_count_goes_from_it` |
| A1817 | К1 | `backend/tests/test_audits_beat.py::test_a1817_up_marks_the_running_one_and_down_leaves_the_rest` |
| A1818 | К2 | `backend/tests/test_watch_returns.py::test_a1818_a_dead_handler_returns_the_audit_to_the_queue` |
| A1819 | К2 | `backend/tests/test_watch_loop.py::test_a1819_the_worker_start_judges_the_crawl_settings` |
| A1819 | К2 | `backend/tests/test_watch_loop.py::test_a1819_the_check_command_refuses_the_same_way` |
| A1819 | К2 | `backend/tests/test_watch_returns.py::test_a1819_below_the_thresholds_nothing_is_touched` |
| A1820 | К2 | `backend/tests/test_watch_returns.py::test_a1820_a1822_the_next_job_finishes_what_the_dead_or_stuck_one_began` |
| A1821 | К3 | `backend/tests/test_watch_returns.py::test_a1821_a_stuck_handler_is_returned_and_its_copy_told_to_stop` |
| A1821 | К3 | `backend/tests/test_watch_returns.py::test_a1821_the_command_goes_only_after_the_return_is_committed` |
| A1821 | К3 | `backend/tests/test_watch_returns.py::test_a1821_the_old_job_writes_nothing_but_the_answer_it_paid_for` |
| A1822 | К3 | `backend/tests/test_watch_returns.py::test_a1820_a1822_the_next_job_finishes_what_the_dead_or_stuck_one_began` |
| A1822 | К3 | `backend/tests/test_watch_returns.py::test_a1822_a_command_without_a_job_process_leaves_the_copy_alive` |
| A1823 | К3 | `backend/tests/test_watch_returns.py::test_a1823_a_busy_row_is_not_waited_for_and_the_second_pass_stops_the_job` |
| A1823 | К3 | `backend/tests/test_watch_returns.py::test_a1823_a_person_held_the_row_for_one_pass` |
| A1823 | К3 | `backend/tests/test_watch_returns.py::test_a1823_the_base_breaks_a_silent_job_that_holds_the_row` |
| A1823 | К3 | `backend/tests/test_watch_returns.py::test_a1823_only_the_engine_of_a_job_has_the_idle_limit` |
| A1824 | К3 | `backend/tests/test_watch_returns.py::test_a1824_a_job_without_its_audit_is_stopped_after_180_seconds` |
| A1824 | К3 | `backend/tests/test_watch_returns.py::test_a1824_a_job_that_ended_between_the_passes_starts_the_count_again` |
| A1824 | К3 | `backend/tests/test_watch_returns.py::test_a1824_a_copy_gone_for_a_pass_starts_the_count_again` |
| A1825 | К4 | `backend/tests/test_watch_returns.py::test_a1825_the_waiting_are_never_touched` |
| A1826 | К5 | `backend/tests/test_watch_returns.py::test_a1826_the_third_time_the_audit_stops` |
| A1827 | К5 | `backend/tests/test_watch_returns.py::test_a1827_the_person_s_continue_resets_the_count` |
| A1827 | К5 | `backend/tests/test_watch_returns.py::test_a1827_two_soft_stops_do_not_count` |
| A1828 | К5 | `backend/tests/test_worker_stage_retries.py::test_a1828_a_failing_stage_is_continued_twice_and_then_stopped` |
| A1829 | К5 | `backend/tests/test_worker_stage_retries.py::test_a1829_where_a_retry_does_not_help_the_audit_stops_at_once` |
| A1830 | К6 | `backend/tests/test_watch_alerts.py::test_a1830_the_return_is_told_word_for_word` |
| A1830 | К6 | `backend/tests/test_watch_alerts.py::test_a1830_the_stop_is_told_word_for_word` |
| A1830 | К6 | `backend/tests/test_watch_alerts.py::test_a1830_the_hang_after_a_stage_failure_is_the_second_of_two` |
| A1830 | К6 | `backend/tests/test_watch_alerts.py::test_a1830_the_message_goes_after_the_commit` |
| A1831 | К6 | `backend/tests/test_watch_returns.py::test_a1831_two_passes_at_once_return_the_audit_once` |
| A1832 | К6 | `backend/tests/test_watch_alerts.py::test_a1832_no_worker_is_told_once_per_absence` |
| A1832 | К6 | `backend/tests/test_watch_alerts.py::test_a1832_nobody_waits_nobody_is_told` |
| A1832 | К6 | `backend/tests/test_watch_alerts.py::test_a1832_a_copy_gone_for_a_moment_starts_the_count_again` |
| A1833 | К6 | `backend/tests/test_watch_alerts.py::test_a1833_a_refused_outbox_is_tried_again_by_the_next_pass` |
| A1833 | К6 | `backend/tests/test_watch_alerts.py::test_a1833_a_redis_that_does_not_answer_skips_the_pass` |
| A1833 | К6 | `backend/tests/test_watch_alerts.py::test_a1833_a_pass_cut_after_the_first_return_loses_nothing` |
| A1834 | К7 | `backend/tests/test_audits_one_site.py::test_a1834_the_pass_rings_for_the_one_left_waiting` |
| A1835 | К7 | `backend/tests/test_audits_one_site.py::test_a1835_no_ring_without_a_reason` |
| A1835 | К7 | `backend/tests/test_audits_one_site.py::test_a1835_a_ring_already_there_is_enough` |
| A1835 | К7 | `backend/tests/test_audits_one_site.py::test_a1835_five_passes_without_copies_leave_one_ring` |
| A1836 | К8 | `backend/tests/test_watch_returns.py::test_a1836_a_change_between_the_read_and_the_lock_wins` |
| A1836 | К8 | `backend/tests/test_watch_returns.py::test_a1836_the_pass_does_not_wait_for_a_locked_row` |
| A1836 | К8 | `backend/tests/test_watch_returns.py::test_a1836_an_empty_mark_of_a_locked_row_is_not_waited_for` |
| A1836 | К8 | `backend/tests/test_watch_returns.py::test_a1836_a_stage_failure_and_a_pass_count_once_in_either_order` |
| A1837 | К9 | `backend/tests/test_api_audits_life.py::test_a1837_the_mark_lives_until_the_audit_ends` |
| A1838 | К9 | `backend/tests/test_api_audits_life.py::test_a1838_the_limit_is_what_goes_at_once` |
| A1838 | К9 | `backend/tests/test_api_audits_life.py::test_a1838_an_unknown_number_of_copies_leaves_n` |
| A1838 | К9 | `backend/tests/test_api_audits_life.py::test_a1838_without_a_watcher_the_limit_is_n` |
| A1839 | К10 | `backend/tests/test_watch_loop.py::test_a1839_a_broken_pass_is_a_log_line_and_the_loop_goes_on` |
| A1839 | К10 | `backend/tests/test_watch_loop.py::test_a1839_five_in_a_row_are_told_once_until_a_good_one` |
| A1839 | К10 | `backend/tests/test_watch_loop.py::test_a1839_a_refused_alert_is_tried_again` |
| A1839 | К10 | `backend/tests/test_watch_loop.py::test_a1839_a_hung_pass_is_cut_and_the_next_waits_for_its_tail` |
| A1839 | К10 | `backend/tests/test_watch_loop.py::test_a1839_the_stop_does_not_wait_for_a_hung_thread` |
| A1885 | К11 | `backend/tests/test_api_audits_life.py::test_a1885_whom_the_second_of_a_site_waits_for` |
| A1885 | К11 | `backend/tests/test_api_audits_life.py::test_a1885_two_hold_the_site_and_the_running_one_is_named` |
| A1885 | К11 | `backend/tests/test_audit_forecast.py::test_a1885_the_second_of_a_site_starts_after_the_first` |
| A1885 | К11 | `backend/tests/test_audit_forecast.py::test_a1885_a_site_is_held_by_every_running_audit_even_over_n` |
| A1885 | К11 | `backend/tests/test_audit_forecast.py::test_a1885_a_late_running_audit_frees_its_site_at_the_read_moment` |
| A1885 | К11 | `backend/tests/test_audit_forecast.py::test_a1885_audits_without_a_site_share_nothing` |
| A1885 | К11 | `backend/tests/test_audit_forecast.py::test_a1885_the_snapshot_carries_the_site` |
| A1885 | К11 | `backend/tests/test_audits_one_site.py::test_a1885_the_second_of_a_site_waits_and_another_site_goes` |
| A1885 | К11 | `backend/tests/test_audits_one_site.py::test_a1885_the_site_is_free_when_the_first_ends` |
| A1885 | К11 | `backend/tests/test_audits_one_site.py::test_a1885_the_first_resumed_waits_for_the_second` |
| A1885 | К11 | `backend/tests/test_audits_one_site.py::test_a1885_the_returned_first_goes_before_the_second` |
| A1885 | К11 | `backend/tests/test_audits_one_site.py::test_a1885_the_pause_after_a_stage_failure_keeps_the_site` |
| A1885 | К11 | `backend/tests/test_audits_one_site.py::test_a1885_two_claims_at_once_take_one` |
| A1885 | К11 | `backend/tests/test_audits_one_site.py::test_a1885_the_end_of_another_job_rings_nobody` |
| A1885 | К11 | `backend/tests/test_audits_one_site.py::test_a1885_two_hold_the_site_at_once` |

## Уроки сверх плана

Гейт назвал их после переноса на вершину `e606741`; план подписан раньше.

- L481 — не применим: новой таблицы нет, ревизия добавляет колонки; очистка таблиц в тестах прежняя.
- L504 — не применим: памятку серверу поставка не меняет; сверка порогов от `APP_ENV` не зависит.
- L547 — применён: разница основ `5045e7c` и `e606741` прочитана по договорам, на которых стоит
  поставка. `hold`, захват, смена статуса и договор очереди прежние. Новые этапы — замер скорости и
  файл отчёта — в боевой список не входят; замер сверяет `hold` до и после каждого запроса, значит,
  отмечает жизнь не реже одного запроса.

Уроки этой поставки — L497, L498, L499 (`delivery/archive/INDEX.md`).
