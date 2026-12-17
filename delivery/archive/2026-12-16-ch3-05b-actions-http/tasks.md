# Tasks — Ч3.5б «Пауза, снятие, отмена и повтор по HTTP»

Критерий → тесты. Действия с аудитом — `backend/tests/test_api_audit_actions.py`; очередь и
выключатель — `test_api_queue_actions.py`; ключ у маршрутов — `test_api_action_keys.py`; таблица
прав — `test_api_action_table.py`; ядро ключа и ревизия — `test_request_keys.py`.

| Пример | Критерий | Тест |
|---|---|---|
| A983 | К1, К4, К7 | `test_api_audit_actions.py::test_a983_an_action_from_another_status_changes_nothing` |
| A984 | К1, К4, К8 | `::test_a984_pause_and_resume_answer_with_the_card`, `::test_a984_the_user_does_not_pause_while_the_switch_is_off` |
| A985 | К1, К7, К9 | `::test_a985_retry_returns_a_failed_audit_to_the_queue`, `::test_a985_a2034_retry_meets_the_same_audit`, `::test_a985_retry_under_a_busy_lock_is_busy`; строки о пределе запусков — Ч3.9в2 |
| A986 | К1, К4 | `::test_a986_the_manager_cancels_and_the_user_does_not` |
| A987 | К2 | `test_api_queue_actions.py::test_a987_cancels_exactly_what_was_confirmed`, `::test_a987_more_than_confirmed_cancels_nothing`, `::test_a987_the_user_does_not_cancel_the_queue`, `::test_a987_a2030_a_bad_confirmation_is_422` |
| A988 | К6 | `test_api_action_keys.py` — три теста `test_a988_…`: подряд, разом, дольше предела; ядро — `test_request_keys.py::test_a988_a_claim_waits_for_the_first_and_gives_up` |
| A989 | К3, К5 | `test_api_queue_actions.py::test_a989_the_switch_is_a_setting_for_the_managers` |
| A2030 | К1–К3 | `test_api_audit_actions.py::test_a2030_each_route_needs_a_pass_and_a_lasting_password`, `::test_a2030_a_bad_number_is_422`, `test_api_queue_actions.py::test_a987_a2030_a_bad_confirmation_is_422`, `::test_a2030_the_switch_takes_only_true_and_false` |
| A2031 | К6 | `test_api_action_keys.py::test_a2031_a_key_is_needed_and_is_a_uuid`, `::test_a2031_the_key_of_another_request_is_reused` |
| A2032 | К6, К7 | `::test_a2032_a_refusal_does_not_take_the_key`, `::test_a2032_an_old_key_and_a_foreign_key_are_free` |
| A2033 | К4, К5 | `test_api_action_table.py` — три теста `test_a2033_…`: список и карточка, сами маршруты, негодное значение выключателя |
| A2034 | К9 | `test_api_audit_actions.py::test_a985_a2034_retry_meets_the_same_audit`; создание — `test_api_audits_create.py::test_a979_the_same_audit_is_named` |
| A2035 | К7, К8 | `test_api_action_keys.py::test_a2035_an_unreachable_redis_does_not_undo_the_action`, `::test_a2035_a_failure_after_the_commit_is_answered_by_the_same_key` |
| A2036 | К4, К6 | `test_api_audit_actions.py::test_a2036_the_role_is_read_on_every_request` |
| A2037 | К2, К6 | `test_api_queue_actions.py::test_a2037_the_same_key_answers_the_same_number` |
| A2038 | К10 | образцы — A984 и A988 маршрутами; набор видов — `test_api_health.py`; клиент — `frontend/src/api/contract.test.ts` |

Сверх примеров, без номера:

- `test_request_keys.py` — ровно один исход у строки ключа; занять, узнать, откатить; число
  отменённых — только своей строке; нет аудита — своим классом; ревизия 0028 вниз и вверх;
- `test_api_audits_live.py` — пауза и снятие у живого сервера с одними ключами настроек api;
- список и карточка (A950, A956, A962) — `actions` и `queue.actions` по роли;
- обход `create_app()` — счёт маршрутов и запросов (A52), объявленный доступ (A656).
