# Tasks — Ч3.5а «Пауза и отмена»

Критерий → тесты по спеке v0.3.3. Файлы — `backend/tests/`.

| Пример | Тест |
|---|---|
| A1751 | `test_audits_actions.py::test_a1751_allowed_follows_the_table` |
| A1752 | `test_audits_actions.py::test_a1752_cancel_is_a_role_check` |
| A1753 | `test_audits_actions.py::test_a1753_user_pauses_a_queued_audit` |
| A1754 | `test_audits_actions.py::test_a1754_pause_of_running_frees_the_slot` |
| A1755 | `test_audits_actions.py::test_a1755_user_pause_needs_the_switch` |
| A1756 | `test_audits_actions.py::test_a1756_pause_from_other_statuses_is_a_conflict` |
| A1757 | `test_audits_actions.py::test_a1757_user_resumes_a_user_pause` |
| A1758 | `test_audits_actions.py::test_a1758_manager_pause_is_lifted_only_by_managers` |
| A1759 | `test_audits_actions.py::test_a1759_switch_off_leaves_user_pauses_to_managers` |
| A1760 | `test_audits_actions.py::test_a1760_pause_without_columns_is_for_managers` |
| A1761 | `test_audits_actions.py::test_a1761_resumed_audit_continues_first_from_its_stage` |
| A1762 | `test_audits_actions.py::test_a1762_manager_cancels` |
| A1763 | `test_audits_actions.py::test_a1763_user_cannot_cancel` |
| A1764 | `test_audits_actions.py::test_a1764_cancel_from_other_statuses_is_a_conflict` |
| A1765 | `test_audits_actions.py::test_a1765_retry_returns_to_queue_from_its_stage` |
| A1766 | `test_audits_actions.py::test_a1766_retry_with_the_same_audit_running` |
| A1767 | `test_audits_queue_cancel.py::test_a1767_cancels_waiting_and_paused_up_to_max_id` |
| A1768 | `test_audits_queue_cancel.py::test_a1768_more_than_expected_is_a_conflict` |
| A1769 | `test_audits_queue_cancel.py::test_a1769_a_user_cannot_cancel_the_queue`<br>`test_audits_queue_cancel.py::test_a1769_unfit_values_from_a_manager_are_refused_before_the_database` |
| A1770 | `test_settings_values.py::test_a1770_user_pause_takes_only_true_and_false` |
| A1771 | `test_audits_actions.py::test_a1771_switch_is_for_managers` |
| A1772 | `test_audits_actions.py::test_a1772_switch_off_keeps_existing_pauses` |
| A1773 | `test_audits_actions_races.py::test_a1773_pause_waits_for_the_batch` |
| A1774 | `test_audits_actions_races.py::test_a1774_two_pauses_at_once`<br>`test_audits_actions_races.py::test_a1774_user_resume_and_manager_cancel_at_once`<br>`test_audits_actions_races.py::test_a1774_manager_cancel_and_the_job_done_at_once`<br>`test_audits_actions_races.py::test_a1774_manager_cancel_first_and_the_job_loses_its_done`<br>`test_audits_actions_races.py::test_a1774_a_claim_first_and_the_manager_pause_waits_for_it`<br>`test_audits_actions_races.py::test_a1774_manager_pause_holds_and_a_claim_of_the_same_waits`<br>`test_audits_actions_races.py::test_a1774_manager_pause_and_a_claim_at_once_end_in_an_allowed_state` |
| A1775 | `test_audits_actions_races.py::test_a1775_queue_cancel_holds_and_a_claim_waits`<br>`test_audits_actions_races.py::test_a1775_a_claim_first_leaves_fewer_to_cancel`<br>`test_audits_actions_races.py::test_a1775_queue_cancel_and_a_claim_at_once` |
| A1776 | `test_audits_actions_races.py::test_a1776_row_held_longer_than_the_limit` |
| A1777 | `test_worker_pause.py::test_a1777_pause_refuses_the_next_attempt_before_its_request`<br>звонок задачи в конце — `test_worker_audit_run.py`, A525 (4) |
| A1778 | `test_worker_pause.py::test_a1778_cancel_drops_the_answer_in_flight` |
| A1779 | `test_worker_pause.py::test_a1779_answer_in_flight_is_kept_on_pause` |
| A1780 | `test_worker_pause.py::test_a1780_resumed_audit_continues_without_repeats`<br>`test_worker_pause.py::test_a1780_an_answer_within_the_margin_is_written`<br>`test_worker_pause.py::test_a1780_an_open_attempt_past_its_limit_is_taken_again`<br>`test_worker_pause.py::test_a1780_the_new_job_goes_on_from_the_stage_of_the_row` |
| A1781 | `test_audits_ring_after.py::test_a1781_after_commit_rings_once_when_the_outcome_needs_it` |
| A1782 | `test_audits_ring_after.py::test_a1782_an_unreachable_redis_is_a_log_line_without_its_address` |
| A1783 | `test_audits_actions.py::test_a1783_journal_actions` |
| A1784 | `test_audits_actions.py::test_a1784_no_journal_without_the_action` |
| A1785 | `test_migrations_audit_pause.py::test_a1785_up_adds_the_pause_columns_and_the_new_actions`<br>`test_migrations_audit_pause.py::test_a1785_down_on_an_empty_journal_removes_them`<br>`test_migrations_audit_pause.py::test_a1785_down_with_new_actions_in_the_journal_is_refused_in_words`<br>`test_audits_models.py::test_the_base_keeps_the_pause_columns_whole` |
| A1786 | `test_audits_actions.py::test_a1786_refusals_before_the_database`<br>`test_audits_actions.py::test_a1786_a_disabled_account_is_signed_out_before_the_database` |
| A1787 | `test_worker_pause.py::test_a1787_after_pause_the_job_writes_nothing_of_its_own`<br>`test_worker_pause.py::test_a1787_a_batch_after_pause_keeps_its_answers_and_loses_its_state`<br>`test_worker_pause.py::test_a1787_the_started_answer_is_written_and_asked_once`<br>`test_worker_pause.py::test_a1787_review_and_cancelled_hold_no_answer`<br>`test_worker_pause.py::test_a1787_a_failed_audit_keeps_the_answer_and_a_done_one_does_not`<br>`test_worker_pause.py::test_a1787_an_answer_waits_for_an_uncommitted_cancel` |
| A1788 | `test_worker_pause.py::test_a1788_parallel_attempts_against_a_pause_send_only_what_they_took`<br>`test_worker_pause.py::test_a1788_attempts_waiting_for_the_pause_are_all_refused` |
| A1789 | `test_audits_actions_races.py::test_a1789_the_switch_is_read_from_the_base_in_the_action` |
| A1790 | `test_audits_actions_races.py::test_a1790_a_retry_against_an_uncommitted_same_audit_is_same_audit_in_words`<br>`test_audits_actions_races.py::test_a1790_two_retries_of_the_same_target_at_once` |

Тесты сверх спеки (без номера примера, L386):

- `test_audits_actions.py::test_retry_while_the_start_lock_is_held_is_busy` — повтор при занятом замке `AUDIT_START` — `busy` словами `BUSY` (Ч3.1б).
- `test_audits_actions.py::test_an_action_on_a_missing_audit_is_not_found` — действие над несуществующим аудитом — `not-found` «аудита № N нет».
- `test_audits_actions.py::test_the_lock_limit_lives_only_in_the_action_transaction` — предел ожидания 5 с — только в транзакции действия (L302).
- `test_audits_models.py::test_a464_steps_and_marks_come_with_0008_and_go_with_its_downgrade` (прежний пример Ч3.1в) — среди новых колонок `audits` — и три колонки паузы.
- `test_audits_actions_races.py::test_the_loser_reads_the_row_again_under_the_lock` — проигравший судит перечитанную под замком строку, не карту сессии (L386).
- `test_audits_actions.py::test_a_disabled_manager_and_a_pause_without_a_reason_give_nothing` — отключённый Руководитель и пауза Юзера без причины: действий нет.
- `test_audits_actions.py::test_an_unfit_switch_value_is_refused_in_words` — негодное значение выключателя — отказ словами, версии и записи нет.
- `test_audits_actions.py::test_an_unfit_switch_in_the_base_stops_only_a_user` — негодный выключатель в базе не закрывает отмену Руководителю (решение 15).
- `test_audits_actions.py::test_another_database_error_is_not_called_busy` — `busy` — только ожидание замка: нарушение внешнего ключа уходит как есть.
- `test_audits_actions_author.py::test_an_action_is_logged_under_the_account_that_made_it` — пауза, снятие, отмена и повтор — в журнале смен Ч3.9б с номером учётки, а не сменой сервиса (решение 16).
- `test_audits_actions_author.py::test_a_cancelled_queue_is_logged_under_the_manager` — отмена очереди: у каждого аудита автор — Руководитель (решение 16).
- `test_audits_queue_cancel.py::test_an_empty_queue_cancels_nothing_and_writes_no_entry` — ждущих нет: исход 0, записи нет (решение 4).
- `test_audits_queue_cancel.py::test_the_queue_is_read_again_under_the_lock_and_listed_by_number` — отмена очереди судит перечитанные строки (L386), номера по возрастанию.
- `test_audits_queue_cancel.py::test_an_audit_claimed_while_the_cancel_waits_is_not_counted` — взятый, пока отмена ждала строку, не отменён и не сосчитан.
- `test_audits_actions_races.py::test_an_attempt_is_inserted_past_an_uncommitted_action` — вставка попытки действия и отмены очереди не ждёт (L255).
- `test_audits_actions_races.py::test_the_queue_cancel_and_the_switch_are_busy_past_the_limit` — предел ожидания у отмены очереди и выключателя.
- `test_audits_actions_races.py::test_a_switch_changed_at_the_same_moment_is_a_conflict` — выключатель меняют разом — `conflict` (решение 5).
- `test_worker_pause.py::test_a_failed_attempt_is_taken_again_up_to_the_limit_of_tries` — следующая попытка после «не удался», «попытки исчерпаны» с записанным закрытием истёкшей (решение 8).
- `test_worker_pause.py::test_unfit_limits_of_an_attempt_are_refused_before_the_database` — негодные пределы `take` — отказ до базы (L353).

Урок L471 (пришёл со сдачей Ч3.7): номер ревизии — от головы основы, 0018 после 0017; пробные
ревизии подняты на номер, колонки паузы — в списке `LATER`; свои тесты откатывают до явного номера.

## Сдача

- [x] Фаза `handoff`, метрики §9 и «Убрано» — в отчёте, наблюдение §13.1 — до 2026-12-23; перенос в
      архив одним коммитом со строками `archive/INDEX.md` и подписью необратимого.
- Уроки этой поставки — L519, L520.
