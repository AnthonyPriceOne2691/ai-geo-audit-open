# Tasks — ch1-06b2-proxy-stand (6б-2 «Стенд прокси»)

Критерии и примеры — `spec.md`, строки «(6б-2)». Живьём их судит шаг `step_live_up` в джобе `stack`
на запросе; тесты ниже держат сам шаг: порядок, причину каждого красного, уборку и маску.
Тест — `файл::имя` в `backend/tests/`.

## Критерий → тесты

| Пример | Что делает стенд | Тест |
|---|---|---|
| A199–A206, A210 — вторые строки | `verify --proxy` против nginx машины: 11 строк, «не проверено» — только TLS 1.1 | `test_stack_oracle_proxy.py::test_a199_to_a210_stand_runs_the_memo_order_and_searches_the_password`, `::test_a202_only_tls_1_1_may_be_unchecked` |
| A199 — замена пароля | прежний — 401, новый — 200 | `::test_a199_to_a210_stand_runs_the_memo_order_and_searches_the_password`, `::test_a208_every_red_names_itself_and_the_stand_is_cleaned` |
| A201, вторая | метка в строке запроса с паролем и без; журналы доступа и ошибок | `::test_a201_query_string_is_searched_in_both_proxy_logs` |
| A205, вторая | чужое имя до установки и после — сертификат и коды сервера машины | `::test_a205_unknown_name_is_answered_by_the_machine_server` |
| A207, вторая | тело на байт больше предела и ровно в предел; web остановлен: `/api` и `/` | `::test_a207_helper_asks_the_site_with_the_named_password_and_waits_for_504`, `::test_a208_every_red_names_itself_and_the_stand_is_cleaned` |
| A210, третья | api на паузе: 504 web через 30–31 с | `::test_a210_early_or_late_504_is_red_and_api_goes_on` |
| A208 | установка, откат и повторная установка на настоящем nginx | `::test_a208_rollback_must_leave_no_names_in_nginx` |
| A208 — обрыв и отказ | мелочи чтения риска 6б | `test_proxy_commands.py::test_a208_bad_file_of_a_killed_install_is_removed_by_the_next_command`; `test_proxy_install.py::test_a208_cut_return_never_leaves_a_link_to_nothing`, `::test_a208_rollback_that_did_not_load_keeps_the_first_reason` |
| A208 — `http2` у чужих сайтов | чужие сайты стенда — с `http2`, их файл читается раньше нашего: установка проходит и печатает предупреждение; чужой сайт выбирает `h2` до установки и после | `test_proxy_install.py::test_a208_http2_of_other_sites_is_said_and_does_not_stop_the_install`, `::test_a208_only_http2_of_our_port_is_forgiven`; `test_stack_oracle_proxy.py::test_a208_foreign_site_still_speaks_http2` |
| Место в живом шаге | после `verify --journal`, до четвёртого `up`; вывод — в поиске пароля | `test_stack_oracle_up.py`, `test_stack_oracle_up_memo.py` |

## Тесты сверх спеки

- `test_stack_oracle_proxy.py::test_stand_is_built_beside_the_runner_sites_and_taken_off`,
  `::test_stand_refuses_before_any_write`, `::test_cleanup_without_a_stand_touches_nothing`,
  `::test_stand_that_did_not_start_is_taken_off` — помощник правит nginx машины от root: не на
  машине джобы, не от root или nginx занят — отказ до записи; снимается только заведённое.
- `::test_a199_site_is_locked_over_http2_too` — с `http2` у чужих сайтов nginx отдаёт его и нам:
  без пароля `/` и `/api/health` закрыты и по нему.
- `::test_a199_red_reason_survives_a_failed_cleanup`,
  `::test_a183_every_red_of_the_stand_is_masked_before_the_cleanup`,
  `::test_a183_helper_hides_both_passwords_and_their_headers`,
  `::test_a183_password_is_searched_in_every_place_and_not_shown` — журнал джобы открытый: значений
  в нём нет, а причина красного есть.

## Ход

- [x] T1 — шаг стенда и помощник root-части (красное `550302d`, код `d0e00a4`); ответ на чужое имя
      (`f61bf28` → `3306c52`)
- [x] T2 — подключение к живому подъёму (`c9fc3c5` → `38e062f`)
- [x] T3 — причина отказа в красном и две маски (`c922f0b` → `00c20ef`)
- [x] T4 — сверка со спекой: строка запроса, тело ровно 1 МиБ, страница 502, 504 не позже 31 с
      (`4600438` → `3b98327`)
- [x] T5 — три мелочи чтения риска 6б (`1ac182b` → `43d9420`)
- [x] T6 — чужой `listen … http2` рядом с нашим: проба, правка `proxy install`
      (`d4404f6` → `9120f2f`), случай на стенде (`c69265d` → `786ed93`); по чтению риска — только
      наш порт, вход по `http2`, полный список путей стенда (`b65767c` → `ce2616b`)
- [x] T7 — verify, eval-smoke, чтение риска, описание PR. Сдана 2026-12-16: архив
      `2026-12-16-ch1-06b2-proxy-stand`, урок L495, метрики §9; слияние запроса — ведущей
- [ ] T8 — первый живой прогон в CI запроса; версия nginx — в журнале шага
