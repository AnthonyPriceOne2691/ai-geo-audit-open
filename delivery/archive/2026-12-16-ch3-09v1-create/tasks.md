# Tasks — Ч3.9в1 «Создание аудита по HTTP»

Критерий → тесты. Ключ и таблица — `backend/tests/test_request_keys.py`; создание под ключом —
`test_audits_create_launch.py`; причины и набор — `test_audits_launch.py`; маршрут —
`test_api_audits_create.py`; стек — `test_oracle_audits_probe.py`, `test_stack_oracle_audits.py` и
сам оракул.

| Пример | Критерий | Тест |
|---|---|---|
| A971 | К1, К2, К8 | `test_audits_create_launch.py::test_a971_the_audit_its_author_and_its_key_are_written_together`; маршрут — `test_api_audits_create.py::test_a971_the_user_creates_an_audit_and_the_queue_is_rung_once`, `::test_a971_the_creation_needs_a_working_user`; стек — шаг аудитов |
| A972 | К2, К3 | `test_request_keys.py::test_a972_a_kept_key_is_seen_only_by_its_own_request`, `test_audits_create_launch.py::test_a972_the_same_request_again_is_its_audit_and_no_write`, `test_audits_launch.py::test_a972_the_replay_is_judged_before_the_fields_and_the_set`; маршрут — `::test_a972_the_same_key_is_the_same_audit`, `::test_a972_a_key_is_needed_and_is_a_uuid`; стек — шаг аудитов |
| A973 | К3, К7 | `test_audits_create_launch.py::test_a973_two_at_once_are_settled_under_the_lock`; маршрут — `::test_a973_two_at_once` |
| A974 | К2 | `test_request_keys.py::test_a974_a_key_lives_for_a_day`, `::test_a974_the_next_key_sweeps_the_old_ones_of_its_account`; маршрут — `::test_a974_an_old_key_does_the_work_again` |
| A975 | К4 | `test_audits_launch.py` — семь тестов `test_a975_…`: порядок и полнота причин, равенство слов создания, страницы без годного домена, пара страны и языка, негодная настройка; маршрут и образец — `::test_a975_all_reasons_come_at_once`; клиент — `frontend/src/api/contract.test.ts` |
| A976 | К6 | `test_audits_launch.py::test_a976_the_set_goes_by_its_number_and_its_active_version`, `::test_a976_a_refusal_under_the_lock_keeps_its_field`, `test_audits_create_launch.py::test_a976_refusals_of_the_version_are_of_one_class`; маршрут — `::test_a976_the_set_is_refused_in_its_own_words` |
| A977 | К5 | `test_audits_launch.py::test_a977_crawl_settings_are_for_the_manager_and_the_admin`; маршрут, вместе с A1404 Ч3.11, — `::test_a977_crawl_settings_follow_the_role_of_the_pass` |
| A979 | К7 | маршрут и образец — `::test_a979_the_same_audit_is_named`; клиент — `contract.test.ts` |
| A980 | К2, К9 | `test_audits_create_launch.py` — три теста `test_a980_…`: сбой до фиксации, сбой на фиксации, занятый замок; маршрут — `::test_a980_failures_are_settled_by_the_same_key`, `::test_a980_a_busy_lock_is_503_and_keeps_the_key_free` |
| A981 | К8 | `test_api_audits_create.py::test_a981_an_unreachable_redis_does_not_undo_the_audit`; клиент звонка закрыт остановкой — `test_api_app.py::test_a981_shutdown_closes_the_ring_client_even_after_a_failed_close` |

Сверх примеров, без номера:

- `test_request_keys.py` — ограничения таблицы в базе; ревизия 0027 вниз с живыми ключами и снова
  вверх;
- `test_audits_cost.py` — цена проверки ввода (находка чтения риска): длинная метка отказана до
  punycode, длинный адрес страницы — до разбора, поля судятся в потоке, а не в цикле событий;
- `test_audits_create_launch.py::test_an_unset_settings_key_is_its_own_class` и маршрут
  `::test_an_unset_settings_key_is_internal` — ключ настроек не задан: 500 без его имени;
- `test_audits_launch.py::test_the_refusal_says_all_its_reasons`,
  `::test_outcomes_that_are_not_reasons_go_up` — текст отказа; занятый замок и ключ — не причины;
- `test_api_audits_create.py` — схема тела: поля ввода и `set_id`, края номера, тело не объектом;
  отпечаток по смыслу тела;
- `test_oracle_audits_probe.py` — проба стека у живого api: полный путь и «никто не взял»;
- обходы `create_app()` — счёт маршрутов и запросов (A51, A52), объявленный доступ (A656).
