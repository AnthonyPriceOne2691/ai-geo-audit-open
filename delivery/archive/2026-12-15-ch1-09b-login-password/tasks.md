# Tasks — Ч1.9б «Вход и смена пароля по HTTP»

Тесты по примерам спеки; файлы — `backend/tests/`. Ниже таблицы — тесты сверх спеки без номера и
прежние строки, чьи входы задела поставка.

| пример | тест |
|---|---|
| A666 | `test_api_login.py::test_a666_a_right_password_gives_a_pass_and_me` |
| A667 | `test_api_login.py::test_a667_every_refusal_has_the_same_words` (шесть случаев) |
| A668 | `test_api_login.py::test_a668_the_eleventh_attempt_is_429_with_the_core_pause` |
| A669 | `test_api_login.py::test_a669_without_redis_the_sign_in_is_503_and_unchecked` |
| A670 | `test_api_login.py::test_a670_a_body_off_the_schema_or_type_is_422_before_the_core` (семь случаев; тип тела держит умолчание FastAPI) |
| A671 | `test_api_login.py::test_a671_a_one_time_password_opens_only_the_sign_in_routes` |
| A672 | `test_api_login.py::test_a672_the_two_new_samples_are_in_the_file_and_their_429_is_its_own_kind` |
| A673 | `test_api_login.py::test_a673_no_password_and_no_pass_in_the_log_or_the_journal` |
| A674 | `test_api_login_live.py::test_a674_the_window_counts_the_first_untrusted_address_from_the_right` |
| A675 | `test_api_login_live.py::test_a675_an_untrusted_connection_header_is_not_read` |
| A676 | `test_api_password.py::test_a676_a_change_is_a_new_sign_in_and_the_old_pass_dies` |
| A677 | `test_api_password.py::test_a677_the_one_time_chain_opens_the_work_after_the_change` |
| A678 | `test_api_password.py::test_a678_a_wrong_current_is_422_journaled_and_counted` |
| A679 | `test_api_password.py::test_a679_new_equal_to_current_is_refused_before_window_and_check` |
| A680 | `test_api_password.py::test_a680_the_rule_refuses_before_the_counter_and_the_hash` (четыре случая) |
| A681 | `test_api_password.py::test_a681_ten_wrong_changes_close_the_account_window`; `test_api_password.py::test_a681_the_address_window_is_shared_with_the_sign_in` |
| A682 | `test_api_password.py::test_a682_an_expired_one_time_password_is_not_a_password` |
| A683 | `test_api_password.py::test_a683_two_changes_at_once_one_wins` («разом» держит барьер, а не нагрузка) |
| A684 | `test_api_password.py::test_a684_without_redis_the_change_is_503_and_nothing_changes` |
| A685 | `test_api_login.py::test_a685_one_open_path_by_its_exact_string` (три случая) |
| A688 | `test_api_password.py::test_a688_the_hundredth_failure_of_a_change_locks_and_ends_the_passes`; `test_api_password.py::test_a688_a_locked_account_does_not_change_and_its_passes_die`; `test_api_password.py::test_a688_a_successful_change_zeroes_the_failures` |
| A689 | `test_api_login.py::test_a689_an_empty_or_unparsed_address_closes_the_sign_in_before_the_window` (два случая) |
| A23 | прежний тест стоп-листа |

Сверх спеки, без номера:

- `test_api_app.py::test_shutdown_closes_the_login_redis_client` — критерий 9: клиента Redis входа
  заводит запуск, закрывает остановка (на настоящем Redis).
- `test_api_login.py::test_a_silent_redis_closes_the_sign_in_within_the_client_term` — критерий
  9: Redis молчит — вход по маршруту отвечает 503 быстрее 1,5 с.
- `test_api_password.py::test_a_change_from_an_unparsed_address_is_refused_before_the_window` —
  критерий 5: у смены пароля неразобранный адрес — тот же отказ, что у входа в A689.
- `test_api_login.py::test_a_proxy_that_names_no_client_is_an_error_line_and_the_sign_in_goes_on` —
  критерий 5: в бою адрес клиента — сам доверенный прокси — строка ERROR, вход идёт (четыре случая).
- `test_api_password.py::test_an_account_closed_during_the_check_keeps_its_password` — между
  сверкой и записью учётка набрала сотую неудачу или её выключили: смены нет, хеш прежний (два
  случая).
- `test_api_password.py::test_a_change_leaves_no_password_and_no_pass_in_the_log_or_the_journal` —
  у смены пароля ни паролей, ни пропусков нет ни в логе, ни в журнале действий, как у входа в A673.

Прежние строки, чьи входы задеты (сверка входов, спека «Тесты»):

- A43 — `test_api_health.py::test_a43_every_answer_is_its_sample` — без видов входа;
  `test_api_health.py::test_a43_login_answers_are_their_samples` — виды входа в области
  запуска.
- A51 — `test_api_app.py`: пути схемы и список открытых — с `/api/auth/login` и
  `/api/auth/password`.
- A52 — `test_api_routes.py::test_a52_every_route_of_the_app_is_listed_or_gated`: со списком
  Ч3.9а в main — 10 маршрутов и 26 запросов в `dev`, 7 и 14 в `prod`.
- A58 — `test_api_limits.py`: видов в коде двенадцать.
- A687 — `test_hash_writers.py`: строка списка `password_change._change`.
- F24 — `frontend/src/api/contract.test.ts`: образец `too-many-attempts` и строка `rate-limited`
  различимы по виду.

Урок этой поставки — L508: `delivery/archive/INDEX.md`.
