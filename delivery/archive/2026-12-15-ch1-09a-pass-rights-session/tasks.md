# Tasks — Ч1.9а «Пропуск, права и сеанс по HTTP»

По слову владельца 2026-12-14 (новый режим): критерий → пример → тест. Тесты — в `backend/tests/`,
кроме клиента фронта; имена — по черновику полосы, при открытии сверяются с кодом.

| Пример | Критерий | Тест |
|---|---|---|
| A650 | К1, К2 | `test_api_session.py::test_a650_me_is_the_role_and_its_rights_in_order` |
| A651 | К2 | `test_api_session.py::test_a651_me_and_the_routes_ask_one_function_with_own_rights` |
| A652 | К2 | `test_api_rights.py::test_a652_each_role_gets_its_rights_by_http` |
| A652 | К2 | `test_api_rights.py::test_a652_working_user_probe_lets_every_role_in` |
| A653 | К1 | `test_api_visitor.py::test_a653_any_bad_pass_is_one_signed_out_with_the_reason_in_the_log` |
| A654 | К6 | `test_api_session.py::test_a654_me_answers_with_the_must_change_password_flag` |
| A654 | К6 | `test_api_rights.py::test_a654_must_change_password_closes_the_probes` |
| A655 | К1 | `test_api_visitor.py::test_a655_database_down_while_reading_the_account_is_internal` |
| A656 | К3 | `test_api_walks.py::test_a656_every_route_of_create_app_declares_its_access` |
| A656 | К3 | `test_api_walks.py::test_a656_a_route_without_access_and_a_bare_signed_in_are_named` |
| A657 | К4 | `test_api_walks.py::test_a657_rights_asked_by_routes_and_exceptions_are_exactly_all_rights` |
| A657 | К4 | `test_api_walks.py::test_a657_an_exception_whose_right_has_a_route_is_extra` |
| A657 | К4 | `test_api_walks.py::test_a657_a_right_without_a_route_and_without_an_exception_is_named` |
| A658 | К7 | `test_api_walks.py::test_a658_get_routes_do_not_change_the_database` |
| A658 | К7 | `test_api_walks.py::test_a658_a_get_that_writes_is_named_by_its_path` |
| A659 | К2 | `test_api_rights.py::test_a659_both_new_samples_are_in_the_contract_file` |
| A659 | К2 | `test_api_rights.py::test_a659_the_service_answers_by_the_new_samples` |
| A659 | К2 | frontend/src/api/client.test.ts — «F23 [договор]: отказы доступа из файла образцов» |
| A660 | К8 | `test_api_session.py::test_a660_renew_gives_a_new_pass_for_an_hour_and_keeps_the_entry_end` |
| A661 | К8 | `test_api_session.py::test_a661_renew_does_not_move_the_end_of_the_entry` |
| A662 | К8 | `test_api_session.py::test_a662_renew_without_a_good_pass_is_signed_out` |
| A663 | К5, К9 | `test_api_session.py::test_a663_logout_ends_every_device_and_is_written_down` |
| A664 | К9 | `test_api_session.py::test_a664_a_second_logout_with_the_same_pass_is_signed_out` |
| A665 | К5, К10 | `test_journal_actions.py::test_a665_the_actions_revision_comes_up_and_goes_down_on_an_empty_journal` |
| A665 | К5, К10 | `test_journal_actions.py::test_a665_a_downgrade_over_a_new_action_entry_is_refused_in_words` |
| A686 | К9 | `test_api_session.py::test_a686_two_logouts_at_once_end_the_sessions_once` |
| A687 | К11 | `test_hash_writers.py::test_a687_the_writes_in_both_trees_are_the_list` |
| A687 | К11 | `test_hash_writers.py::test_a687_each_of_the_twelve_writes_in_the_probe_is_named` |
| A687 | К11 | `test_hash_writers.py::test_a687_a_list_line_without_a_write_is_extra` |

Тесты сверх спеки, без номера:

- `test_api_visitor.py::test_a_good_pass_reaches_the_route_with_the_email_as_name` — годный
  пропуск доходит до маршрута, имя — почта (утверждения A41 Ч1.3а и A42 Ч1.3 о `probe-visitor`).
- Правки A51 и A52 Ч1.3б — `test_api_app.py`, `test_api_routes.py`; A42 Ч1.3 —
  `test_api_contract.py` (строки в PR, `spec.md`).

## Уроки main после перекладки

Гейт на вершине после перекладки на main `70e150e` (2026-12-15) назвал два урока по тронутым
путям сверх списка плана.
- L418 — применён: записи снимка секретов — только две строки подписанной спеки (`spec.md`,
  коммит открытия); план и прочие файлы поставки прошли сканер до показа, записей снимка у них нет.
- L450 — не применим: правка `README.md` — раздел «Вход по HTTP»; снятия ролей и журнала под
  замком она не касается.

Уроки этой поставки — L457, L458.
