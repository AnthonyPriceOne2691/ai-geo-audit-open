# Tasks — Ч4.4 «Запрос и запись страниц»

Новый режим по слову владельца 2026-12-14: на каждый критерий — тест. Критерий — пример спеки
(`spec.md`, «Acceptance examples»); тест — файл и имя в `backend/tests/`.

| Критерий | Тесты |
|---|---|
| A770 — прочитанная страница: код, заголовки, цепочка, копия | `test_crawl_page_fetch.py::test_a770_read_page_is_recorded_with_headers_and_copy` |
| A771 — перенаправления внутри сайта — свои шаги; смена схемы на том же пути | `test_crawl_page_fetch.py::test_a771_redirects_inside_the_site_are_own_steps`, `::test_a771_scheme_change_on_the_same_path_is_read` |
| A772 — перенаправление вон с сайта — конец без запроса | `test_crawl_page_fetch.py::test_a772_redirect_out_of_the_site_ends_without_a_request` |
| A773 — цикл, предел перенаправлений, пустой `Location` | `test_crawl_page_fetch.py::test_a773_cycle_through_a_fragment_ends_before_a_second_request`, `::test_a773_redirects_over_the_limit_end_without_the_next_request`, `::test_a773_empty_location_is_as_without_it` |
| A774 — ответ с ошибкой — запись без тела | `test_crawl_page_fetch.py::test_a774_error_answer_is_recorded_without_its_body` |
| A775 — не HTML без тела; HTML — как пришёл | `test_crawl_page_fetch.py::test_a775_not_html_is_recorded_without_its_body`, `::test_a775_html_is_read_as_it_came` |
| A776 — плохой сертификат — находка, и после перенаправления | `test_crawl_page_fetch.py::test_a776_bad_certificate_is_a_finding_without_a_second_request`, `::test_a776_bad_certificate_after_a_redirect_keeps_the_chain` |
| A777 — внутренний адрес, сбой соединения, имя не распознано | `test_crawl_page_fetch.py::test_a777_name_leading_inside_is_refused_without_retry`, `::test_a777_reset_connection_asks_for_a_retry`, `::test_a777_unresolved_name_asks_for_a_retry` |
| A778 — срок ответа и срок адреса | `test_crawl_page_fetch.py::test_a778_drip_body_is_cut_at_the_response_deadline`, `::test_a778_chain_longer_than_the_address_deadline_is_cut` |
| A779 — потолок тела, бомба, нераспаковываемое тело | `test_crawl_page_fetch.py::test_a779_body_over_the_cap_is_cut_and_marked`, `::test_a779_gzip_bomb_is_cut_at_the_cap`, `::test_a779_body_that_does_not_unpack_is_not_read` |
| A780 — куки не хранятся и не шлются | `test_crawl_page_fetch.py::test_a780_cookies_are_neither_kept_nor_sent` |
| A781 — заголовки парами, по порядку, с повторами | `test_crawl_page_fetch.py::test_a781_headers_are_pairs_in_order_with_repeats` |
| A782 — строка страницы целиком; у выгрузки копии нет | `test_audits_page_store.py::test_a782_a_page_is_written_whole_and_an_export_row_has_no_copy` |
| A783 — записанный путь не пишется второй раз, и в гонке | `test_audits_page_store.py::test_a783_a_written_path_is_not_written_again`, `::test_a783_two_writes_of_one_path_at_once_make_one_row` |
| A784 — закрытие шага страницы со строкой; путь уже записан | `test_audits_page_store.py::test_a784_a_closed_page_step_is_done_with_its_row`, `::test_a784_a_step_of_a_written_path_is_done_with_the_written_row` |
| A785 — попытки: «повтор поможет» и последняя попытка | `test_audits_page_store.py::test_a785_a_failure_worth_a_retry_leaves_no_row_until_the_next_attempt`, `::test_a785_the_last_attempt_writes_its_failure` |
| A786 — откат закрытия; брошенная попытка; исчерпанные попытки | `test_audits_page_store.py::test_a786_a_close_rolled_back_leaves_nothing_and_the_next_attempt_writes_once`, `::test_a786_a_given_up_page_is_written_failed_with_the_words` |
| A787 — счёт строк по исходам у аудита | `test_audits_page_store.py::test_a787_pages_are_counted_by_outcome_for_their_audit` |
| A788 — негодный вход — отказ, транзакция вызывающего жива | `test_audits_page_store.py::test_a788_unfit_input_is_refused_and_the_caller_goes_on` |
| A789 — ревизия таблицы, модель, ограничения, ключ без каскада | `test_audits_page_table.py::test_a789_pages_come_with_their_revision_and_go_with_its_downgrade`, `::test_a789_the_page_model_is_in_schema_and_follows_the_rules`, `::test_a789_raw_page_insert_is_refused_by_its_own_constraint`, `::test_a789_an_audit_with_pages_is_not_deleted` |
| A790 — перенаправление на другую страницу сайта — две строки | `test_audits_page_store.py::test_a790_a_redirect_to_another_page_of_the_site_makes_two_rows`, `::test_a790_a_redirect_on_the_same_path_makes_one_row`, `::test_a790_a_redirect_that_ends_away_makes_one_row`, `::test_a790_a_written_target_gets_no_second_row`, `::test_a790_a_failed_target_gets_its_own_failed_row` |
| A23 — стоп-лист | скан перед выкладкой |

Сверх спеки, без номера примера:
- значение целиком после перенаправлений —
  `test_crawl_page_fetch.py::test_value_whole_after_redirects`;
- адрес не страницы — без пути, `test_crawl_page_fetch.py::test_address_not_a_page_has_no_path`;
- перенаправления до предела доходят до цели —
  `test_crawl_page_fetch.py::test_redirects_up_to_the_limit_reach_the_target`;
- `Location` из одного якоря — цикл,
  `test_crawl_page_fetch.py::test_location_with_only_a_fragment_is_a_cycle`;
- цель второго шага судится до запроса —
  `test_crawl_page_fetch.py::test_second_step_target_is_judged_before_its_request`;
- относительный `Location` — от адреса своего шага,
  `test_crawl_page_fetch.py::test_relative_location_is_joined_to_its_own_step`;
- тело ровно в потолок — целое, `test_crawl_page_fetch.py::test_body_exactly_at_the_cap_is_whole`;
- срок адреса держит и последнее тело —
  `test_crawl_page_fetch.py::test_address_deadline_holds_the_last_body`;
- копия без отметки времени — `test_crawl_page_fetch.py::test_copy_has_no_timestamp`;
- у срока адреса нет умолчания — `test_crawl_page_fetch.py::test_address_deadline_has_no_default`;
- последний запрос без ответа — без кода и заголовков,
  `test_crawl_page_fetch.py::test_last_request_without_an_answer_has_no_code_or_headers`;
- протокольная ошибка — «повтор поможет»,
  `test_crawl_page_fetch.py::test_protocol_error_asks_for_a_retry`;
- путь, чей последний запрос без ответа, — без кода,
  `test_audits_page_store.py::test_a_path_whose_last_request_has_no_answer_has_no_code`;
- строка пути шага — последний ответ на её пути, без отметки «обрезана»,
  `test_audits_page_store.py::test_the_step_row_takes_the_last_answer_on_its_path_and_no_mark`;
- сбой на цели с «повтор поможет» повторяет шаг целиком,
  `test_audits_page_store.py::test_a_failure_on_the_target_worth_a_retry_retries_the_whole_step`;
- второе закрытие закрытого шага ничего не меняет,
  `test_audits_page_store.py::test_a_second_close_of_a_closed_step_changes_nothing`.

Тесты, задетые таблицей страниц: голова ревизий и номера ревизий-проб — `dbtools.py`,
`probe_revisions/`; очистка таблиц с ключом на аудит — `reference_sample.py`, `test_sets_models.py`.

Уроки этой поставки — L431, L432, L433.
