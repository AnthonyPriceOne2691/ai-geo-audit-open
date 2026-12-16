# Tasks — ch1-06b-proxy (6б «Прокси хоста»)

Критерии и примеры — `spec.md`. Тест — `файл::имя` в `backend/tests/`; шаг 2 — после слияния 6в-4в,
имена тестов шага 2 уточняются с кодом. Строки «стенд» держит поставка 6б-2, строки «сервер» —
пробы ведущей; здесь — тесты, которые их кормят.

## Критерий → тесты

| Пример | Шаг | Тест |
|---|---|---|
| A199, первая | 1 | `test_proxy_conf.py::test_a199_password_covers_the_whole_tls_server` |
| A199, вторая и третья | 2 | `test_proxy_probes.py::test_a199_probes_without_password_expect_401_everywhere`, `::test_a199_probes_with_password_expect_the_page_and_health`, `::test_a199_proxy_journal_without_the_probes_is_red_not_silence` |
| A199, пятая | 2 | `test_proxy_password.py::test_a199_good_bcrypt_and_apr1_files_pass`, `::test_a199_bad_password_file_is_named_without_values` (и bcrypt дороже 7), `::test_a199_missing_file_and_empty_password_are_named`, `::test_a199_link_instead_of_password_file_is_refused`; `test_proxy_install.py::test_a208_no_certificate_and_bad_passwords_are_refused_before_writing`, сборка — `test_proxy_conf.py::test_a199_build_takes_only_a_site_name_and_a_loopback_web` |
| A199, шестая | 2 | `test_proxy_password.py::test_a199_proxy_password_creates_both_files_once`, `::test_a199_only_plain_text_left_also_refuses_a_second_password`, `::test_a199_bad_htpasswd_answer_writes_nothing`, `::test_a199_forget_password_removes_only_the_plain_text`; `test_proxy_probes.py::test_a199_after_forget_password_probes_with_password_are_skipped`, `::test_a199_password_file_is_red_in_verify` |
| A200, первая | 1 | `test_proxy_conf.py::test_a200_forwarded_headers_are_set_only_at_server_level` |
| A200, вторая | 2 | `test_proxy_probes.py::test_a200_request_id_and_client_address_are_the_proxy_ones` — `client` api не подставной и равен адресу строки журнала прокси с тем же номером |
| A201, первая | 1 | `test_proxy_conf.py::test_a201_log_format_has_no_query_or_secrets_and_errors_from_crit` |
| A202, первая | 1 | `test_proxy_conf.py::test_a202_tls_versions_ciphers_and_sessions` |
| A202, вторая | 2 | `test_proxy_probes.py::test_a202_client_without_tls_1_1_says_not_checked`, `::test_a202_cipher_name_and_term_of_the_certificate`, `::test_a202_certificate_waiting_for_its_renewal_is_not_red`, `::test_a202_real_handshake_reads_cipher_names_and_term`, `::test_a202_tls_1_1_refusal_is_only_the_server_version_signal`, `::test_a202_only_the_server_version_answer_is_a_refusal`, `::test_a202_client_that_cannot_build_the_version_is_not_a_refusal`, `::test_a202_broken_connection_and_plain_port_are_not_a_refusal` |
| A203, первая | 1 | `test_proxy_conf.py::test_a203_headers_snippet_is_always_and_included_where_needed` |
| A203, вторая | 2 | `test_proxy_probes.py::test_a203_each_answer_has_the_three_headers_once` |
| A204, первая | 1 | `test_proxy_conf.py::test_a204_plain_port_only_serves_the_challenge_and_redirects` |
| A204, вторая | 2 | `test_proxy_probes.py::test_a204_plain_port_redirects_and_unknown_challenge_is_404` |
| A205, первая | 1 | `test_proxy_conf.py::test_a205_no_default_server_and_only_the_site_name` |
| A205, вторая | 2 | `test_proxy_install.py::test_a205_a208_machine_refusals_come_before_any_write`, `::test_a205_our_ipv6_port_needs_its_own_default_server`, `::test_a205_default_server_is_written_in_several_ways`, `::test_a205_answer_to_an_unknown_name_must_stay_the_same`, `::test_a205_answer_to_an_unknown_name_is_judged_after_the_rollback_too`; `test_proxy_probes.py::test_a205_answer_of_the_machine_to_an_unknown_name` |
| A206, первая | 1 | `test_proxy_conf.py::test_a206_rate_zone_and_limit_at_server_level` |
| A206, вторая | 2 | `test_proxy_probes.py::test_a206_burst_gets_429_by_the_contract_and_then_200` |
| A207, первая | 1 | `test_proxy_conf.py::test_a207_body_limit_and_refusals_match_the_contract` |
| A208, первая | 2 | `test_proxy_install.py::test_a208_install_runs_the_steps_in_order`, `::test_a208_same_file_is_left_without_reload`, `::test_a208_second_install_keeps_a_copy_of_the_previous_file`, `::test_a205_a208_machine_refusals_come_before_any_write`, `::test_a208_our_shared_name_without_prefix_is_refused`, `::test_a208_no_certificate_and_bad_passwords_are_refused_before_writing`, `::test_a208_file_without_tls_needs_no_certificate`, `::test_a208_broken_machine_config_is_left_untouched`, `::test_a208_foreign_file_at_our_link_is_refused` |
| A208, вторая | 2 | `test_proxy_install.py::test_a208_failed_config_test_restores_the_old_file_without_reload` |
| A208, третья | 2 | `test_proxy_install.py::test_a208_failed_reload_restores_the_old_file` |
| A208, четвёртая | 2 | `test_proxy_install.py::test_a208_other_sites_changed_rolls_back_by_count`, `::test_a208_rollback_that_did_not_help_is_said_aloud` |
| A208, пятая | 2 | `test_proxy_install.py::test_a208_rollback_is_one_step`, `::test_a208_rollback_without_a_copy_is_refused`, `::test_a208_rollback_by_hand_names_the_change_against_its_own_start`; после `cert` — `test_proxy_cert.py::test_a208_rollback_after_cert_takes_the_link_off`, `::test_a208_rollback_right_after_cert_takes_the_link_off`, `::test_a208_failed_install_after_cert_returns_the_plain_port`, `::test_a208_shifted_sites_after_cert_return_the_plain_port`, `::test_a208_rollback_of_the_second_install_returns_the_first` |
| Обрыв посреди шага («Прогоны») | 2 | `test_proxy_install.py::test_a208_cut_install_goes_again_and_keeps_the_true_copy`, `::test_a208_silent_command_after_the_write_restores_the_old_file`, `::test_a208_cut_check_of_other_sites_is_done_by_the_next_install`, `::test_a208_cut_mark_stays_until_a_reload`, `::test_a208_cut_rollback_is_finished_by_the_next_install` |
| A199, A208, A209 — команды | 2 | `test_proxy_commands.py` — `::test_a199_password_command_writes_both_files_and_shows_no_value`, `::test_a208_install_builds_from_the_clone_and_the_server_file`, `::test_a199_bad_server_file_is_refused_before_any_command`, `::test_a209_cert_command_passes_the_owner_words`, `::test_a199_password_file_group_is_the_nginx_group` |
| A209, первая | 2 | `test_proxy_cert.py` — `::test_a209_live_certificate_is_named_and_certbot_is_not_called`, `::test_a209_expired_certificate_is_refused_without_certbot`, `::test_a209_issue_runs_the_steps_in_order`, `::test_a209_every_certbot_call_is_ours`, `::test_a209_directory_hooks_refuse_before_any_step`, `::test_a209_directory_hooks_after_owner_word_go_on`, `::test_a209_shared_cli_keys_refuse_before_any_step`, `::test_a209_shared_cli_with_os_package_keys_or_owner_word_goes_on`, `::test_a209_accounts_more_than_one_need_the_account_flag`, `::test_a209_no_account_is_the_owner_word`, `::test_a209_certbot_failure_stops_the_next_step`, `::test_a209_install_refusal_comes_before_certbot`, `::test_a209_acme_folder_must_be_a_folder`, `::test_a209_plain_only_of_the_real_template_keeps_only_the_plain_port`, `::test_a209_plain_only_refuses_a_template_it_cannot_cut` |
| A210, первая | 1 | `test_proxy_conf.py::test_a210_timeouts_and_read_timeout_above_web` |
| A210, вторая | 2 | `test_proxy_probes.py::test_a210_slow_client_is_closed_in_time`, `::test_a210_slow_answer_is_408_and_does_not_reach_api` |
| Вторые строки A199–A206, A210 вместе | 2 | `test_proxy_probes.py::test_a199_to_a210_good_proxy_is_all_ok` |
| A199–A210 — `verify --proxy` на машине: журналы, страница, образец отказа, пароль | 2 | `test_proxy_verify.py` — `::test_a199_to_a210_proxy_on_the_machine_is_all_ok`, `::test_a199_to_a206_lines_before_the_probes_are_not_judged`, `::test_a206_rotated_proxy_log_is_read_from_its_start`, `::test_a199_unread_journal_is_a_refusal_not_silence`, `::test_a199_every_journal_is_read_after_a_pause`, `::test_a203_web_past_the_proxy_is_asked_at_its_own_port`, `::test_a199_page_not_read_is_a_refusal`, `::test_a199_journal_web_that_sees_nothing_is_red`, `::test_a208_proxy_not_installed_is_one_red_row`, `::test_a199_dead_proxy_is_red_by_the_error_name`, `::test_a199_bad_password_file_is_red_beside_the_probes`, `::test_a199_verify_flag_says_every_row_and_red_once` |
| A199–A207, A210 — порчи файла | 1 | `test_proxy_conf.py::test_a199_to_a210_spoiled_proxy_conf_is_red_with_the_name` |
| Памятка прокси | 2 | `test_deploy_memo.py::test_a199_to_a210_memo_proxy_steps_are_in_order_and_wait_for_the_owner` |
| A23 | 1, 2 | скан перед выкладкой — `eval-smoke.md` |

## Тесты сверх спеки

- `test_proxy_password.py::test_a199_no_service_folder_names_env_init`,
  `test_proxy_cert.py::test_a209_no_service_folder_names_env_init_before_any_step` — каталога
  `/etc/ai-geo-audit` нет: отказ «сначала env-init» до любого шага.
- `test_web_conf.py::test_a79_a83_a84_api_location_and_its_refusals_follow_the_spec` — раздел
  «прокси» файла договора: три образца web сверяются по своим `id`, образец прокси хоста —
  свой тест.
- `frontend/src/api/contract.test.ts` — строка `proxy-rate-limited` в таблице образцов.
- `test_proxy_password.py::test_a199_replace_writes_a_new_password_and_hash` — замена пароля
  поверх прежнего: прежнего хеша в файле нет, открытый текст 600, затем `forget-password`.
- `test_web_conf.py::test_web_temporary_files_fit_into_a_sized_tmp_within_the_memory_limit`,
  `::test_web_temporary_files_spoiled_limits_are_red_with_the_name` — временные файлы web: предел
  файла одного ответа, размер `/tmp`, предел памяти контейнера.

- `test_proxy_install.py::test_a208_silent_sites_are_counted` — чужие сайты, что молчат и до, и
  после, названы числом: сверка их не видит.

## Порчи по строкам примеров

Каждая — по одной, на копии файла в тесте, красное с именем испорченного:
- `auth_basic` только в `location`; лишний `auth_basic off` — A199;
- файл паролей: bcrypt цены 12 проходит; `proxy password` без явной цены — A199
  (`test_proxy_password.py`);
- сборка: имя сайта с `;` или `}`, адрес web `0.0.0.0:<порт>` проходят — A199
  (`test_proxy_conf.py`);
- `$proxy_add_x_forwarded_for`; свой `proxy_set_header` в `location`; снят
  `Authorization ""` — A200;
- `client` api — один адрес шлюза на всех, а не адрес машины пробы — A200
  (`test_proxy_probes.py`);
- `$request_uri` или `$args` в формате; журнал ошибок с `error` — A201;
- `TLSv1.1` в списке; лишний шифр; `ssl_session_tickets on` — A202;
- свой `add_header` в `location` без сниппета; `includeSubDomains`; снят `always` — A203;
- `proxy_pass` в блоке обычного порта — A204;
- `default_server` или `_` в нашем файле; сервер по умолчанию машины сверяется по номеру порта без
  адреса; ответ на чужое имя после установки не сверяется — A205;
- откат после `cert` возвращает файл одного обычного порта — A208;
- порог срока сертификата 30 дней; отпечаток сертификата на чужое имя не берётся — A202, A205;
- каталога `/etc/ai-geo-audit` нет, а отказ снят или стоит после папки ответа — A199, A209;
- журнал читается без паузы после проб; порт web мимо прокси — обычный порт — A199, A203;
- снят `limit_req`; `limit_req_status 503` — A206;
- предел прокси 2 МБ; текст 429 поправлен только в файле прокси — A207;
- пределы ожидания по умолчанию; `proxy_read_timeout` короче предела web — A210.

## Ход

- [x] T0 — открытие: `delivery/active/`, коммит до тестов
- [x] T1 — `test_proxy_conf.py` красный на архиве коммита тестов; образец `proxy-rate-limited` в
  договоре — тест web и таблица фронта зелёные
- [x] T2 — шаг 2: ветка на новом main после слияния 6в-4в — слияние main `70e150e` в ветку
  `bf5deac` без конфликтов; тесты прокси и выката без базы — 1231 passed
- [x] T3 — файл прокси и сниппет — тесты шага 1 зелёные
- [x] T4а — модули рядом со скриптом выката, каждый до 500 строк, тесты прямым импортом:
  `proxy_site` (сборка, файл паролей, `proxy password`), `proxy_install` (установка и откат),
  `proxy_cert` (`cert`), `proxy_http` и `proxy_probes` (`verify --proxy`); порчи кода — красные
- [x] T4б — подключение команд в `deploy/deploy.py`: `proxy <действие>` и `cert` — своим модулем
  `proxy_commands.py` (сборка файла из клона и файла сервера, группа nginx машины), в скрипте —
  сессия, замок и флаги; `env_values`, `file_verdicts`, `preflight` не тронуты. Красное до кода —
  `f40672a`. Заодно — оборванная установка, молчащая команда после записи, пауза до сверки чужих
  сайтов и дом пользователя процесса для общего `cli.ini` (decisions). `verify --proxy` — с
  пробами журналов, в T4в
- [x] T4в — `verify --proxy` — модуль `proxy_verify.py` и флаг скрипта (красное — `a9ae684`); блок
  слушает только IPv4, сервер по умолчанию — по сокету, ответ на чужое имя до и после (`f8b3a04`);
  откат после `cert` (`2b96972`)
- [x] T5 — памятка прокси; стенд в оракуле — поставкой 6б-2 (решение ведущей 2026-12-15)
- [x] T7 — три правки памятки из «Остаётся» 6в-5 (main `022614a` влит `ff7ac6f`): выходы копий при
      `up` — отбор метками `service=worker` и `oneoff=False`
      (`test_deploy_memo.py::test_a213_memo_exits_of_an_up_are_only_of_the_copies`, красный до
      правки — `c77670c`); второй сеанс до `up` — фразой в шаге 2 «Выката по шагам»; общая причина
      падения после перезапуска — Redis или файл мастер-ключа
- [x] T6 — verify, eval-smoke, описание PR со строкой сверки, сдача. Закрыта 2026-12-15: архив
      `2026-12-15-ch1-06b-proxy`, урок L517, метрики §9; слияние запроса — ведущей
