# Tasks — Ч4.1б «Сеть наружу у воркера и память чтения карт»

Новый режим по слову владельца 2026-12-14: на каждый критерий — тест. Критерий — пример спеки
(`spec.md`, «Acceptance examples»), тест — файл и имя в `backend/tests/`. Стенды стека и выката —
контейнеры, слотом центра; в CI — джобы `stack` и `tests`.

## Сеть наружу

| Критерий | Тесты |
|---|---|
| A530 — правила стека на основном compose: worker в `data` и `out` — годно | `test_stack_rules_egress.py::test_a530_worker_in_data_and_out_is_clean` |
| A531 — по одной поломке сетей — ровно одна находка с сервисом, текст по К1 | `test_stack_rules_egress.py::test_a531_each_network_break_is_one_violation_with_its_text` |
| A532 — стенд: из worker маршрут наружу есть; у api, migrate, db, redis — `ENETUNREACH` < 1 с; обычная сеть — только у web и worker | `test_stack_oracle_hardening.py::test_a532_worker_has_a_route_out_and_db_and_redis_have_none` (шаг оракула стека) |
| A533 — стенд: защита адресов в контейнере worker отказывает до соединения на `db`, `redis`, метаданных, шлюзе `out` | `test_stack_oracle_hardening.py::test_a533_guard_refuses_every_inner_address_from_worker`, `::test_a533_without_the_out_gateway_is_red_before_any_request` (шаг оракула стека) |
| A534 — потолок ответа у верхней границы 16 МиБ держит копию; старт выше — отказ с именем ключа | `test_net_client.py::test_a534_ceiling_holds_worker_copy`, `test_config_check.py::test_a534_ceiling_above_bound_refused`; копия worker в контейнере — проба К13 (R1, R2) |
| A535 — pre-push гоняет тест снимка секретов по диффу; висящий тест воркера печатает стеки и падает | `test_ci_contract.py::test_a535_secrets_baseline_test_runs_on_push_without_the_session_conftest`, `::test_a535_secrets_hook_wakes_on_the_baseline_and_active_delivery_docs`, `test_hang_dump.py::test_a535_hanging_worker_test_dumps_stacks_and_exits_past_the_watch` |
| A536 — разовый старт заводит и снимает `out`; `out` у api — отказ правил `--prod` до старта | `test_deploy_up.py::test_first_start_of_migrate_api_and_worker_then_its_networks_dropped`, `test_deploy_egress.py::test_a536_up_refuses_out_at_api_at_the_prod_rules_before_the_start`, `::test_a536_rules_record_is_the_module_answer_on_out_at_api` |
| К14 — README корня и выката: сети, выход, защита адресов, секреты worker | чтение |

## Память чтения карт

| Критерий | Тесты |
|---|---|
| A1510 — страницы карты сверх бюджета — «не дочитан: страницы карты больше N МиБ» в фактах карты | `test_crawl_sitemap_memory.py::test_a1510_pages_over_the_budget` (ровно бюджет — полная; страница сверх — конец) |
| A1511 — индекс индексов: очередь и виденные адреса не больше предела файлов | `test_crawl_sitemap_memory.py::test_a1511_index_queue_bounded`; срез индекса не переписывает причину конца — `::test_url_limit_end_stays_after_a_cut_index` |
| A1512 — отсевы по всему файлу индекса, годные — по кругу семей, повтор один раз | `test_crawl_sitemap_memory.py::test_a1512_two_passes_families`; остаток ровно по годным — `::test_index_of_exactly_the_rest_is_read_whole`, виденный адрес семье хода не даёт — `::test_seen_address_gives_its_family_no_turn` |
| A1513 — адрес 2047 — страница, 2048 и строка текстовой карты 2048 — отсев | `test_crawl_sitemap_memory.py::test_a1513_address_2048_in_a_record_of_any_kind`, `::test_a1513_text_map_line_2048`, `::test_a1513_address_2048_in_reading` |
| A1514 — короче 2048, после очистки — 2048 и длиннее — отсев | `test_crawl_sitemap_memory.py::test_a1514_page_long_after_percent_encoding`, `::test_a1514_index_file_long_after_percent_encoding`, `::test_a1514_text_line_long_after_cleaning` |
| A1515 — тексты записи чтения — первые 511 и «…» | `test_crawl_sitemap_memory.py::test_a1515_reason_signs_and_lines_are_512_at_most` |
| A1516 — строка `Sitemap` 513+: годная — полный адрес в очередь, срез в записи; негодная — срез | `test_crawl_sitemap_memory.py::test_a1516_sitemap_line_of_513_and_more` |
| A1517 — конечный адрес ответа 2048 и длиннее после процент-кодирования — пустой, признак | `test_crawl_sitemap_memory.py::test_a1517_final_url_over_the_bound` |
| A1518 — перенаправление на адрес 2048 и длиннее — «не прочитан: адрес перенаправления…» | `test_crawl_sitemap_memory.py::test_a1518_redirect_over_the_bound` |
| A1519 — разбор карты у потолка с записями вне BMP — не выше четырёх потолков | `test_crawl_sitemap_memory.py::test_a1519_astral_records_within_four_ceilings` (как есть, gzip, `lastmod`, поиск после ошибки, текстовая карта); края бюджета — `::test_records_within_the_budget_are_not_truncated`, `::test_giant_field_is_charged_to_the_budget`, `::test_giant_token_is_charged_to_the_budget`, `::test_expat_buffer_is_charged_four_times_the_token`, `::test_long_comment_inside_the_map_is_not_charged`, `::test_inflated_over_the_ceiling_is_exactly_the_ceiling` |
| A1520 — ASCII-карта у потолка с ошибкой и без — не выше четырёх потолков, без копий тела | `test_crawl_sitemap_memory.py::test_a1520_ascii_map_both_paths_without_body_copies`; строка текстовой карты без копии — `::test_text_map_line_of_the_whole_body_is_not_copied`, `::test_text_line_long_by_bytes_is_long_by_signs` |
| A1521 — верхние настройки — не выше трёх четвертей лимита копии | `test_crawl_sitemap_memory.py::test_a1521_upper_settings_fit` (модули — проба К13, прочее — из констант кода и tracemalloc; лимит — из `docker-compose.prod.yml`; семьи — в месте К12); индекс у потолка с семьями обоих проходов и свежим телом — не выше четырёх потолков — `::test_index_with_families_within_four_ceilings`; место семей — только у индекса — `::test_families_share_only_at_an_index` |
| A1522 — карта за десятью перенаправлениями по 10 МиБ gzip — прочитана, тело шага — не больше 64 КиБ | `test_crawl_sitemap_hostile.py::test_a1522_bodies_of_redirect_steps_are_not_kept`, `test_net_transport.py::test_a1522_redirect_body_is_64_kib_at_most` |
| A1523 — карта за перенаправлением с телом больше 64 КиБ — целиком | `test_crawl_sitemap_hostile.py::test_a1523_map_after_a_long_redirect_body_is_whole` (несжатое, страница HTML, gzip) |
| A1524 — двенадцать файлов подряд без сборщика циклов — одно тело | `test_crawl_sitemap_hostile.py::test_a1524_bodies_of_read_files_are_let_go`, `::test_a1524_redirect_steps_of_read_files_are_let_go` |
| A1525 — длинный адрес пространства имён — не выше четырёх потолков; длиннее 128 КиБ — стоп | `test_crawl_sitemap_hostile.py::test_a1525_long_namespace_is_kept_once`, `::test_a1525_namespace_over_128_kib_stops_the_parse` |
| A1526 — тег длиннее 128 КиБ — стоп с признаком, адреса после — поиском | `test_crawl_sitemap_hostile.py::test_a1526_long_tag_stops_the_parse`; края 64 КиБ — `::test_tag_waiting_for_its_end_over_64_kib` |
| A1527 — сотни тысяч имён — «обрезан», не выше четырёх потолков | `test_crawl_sitemap_hostile.py::test_a1527_new_names_are_charged_to_the_budget`; бюджет уже почти занят — `::test_a1527_nearly_full_budget_takes_no_more`; имена сущностей — `::test_a1527_names_of_skipped_entities_are_not_kept`; DTD, буфер, поле и поиск после ошибки — `::test_memory_expat_keeps_is_charged_once_and_whole` |
| A1528 — объявления атрибутов в DTD — отказ, записи — поиском | `test_crawl_sitemap_hostile.py::test_a1528_attribute_declarations_are_refused` |
| A23 — стоп-лист | скан перед выкладкой |

Прежние примеры Ч1.5б, Ч3.2б/в, Ч4.1а, Ч4.2, Ч4.3а и Ч4.3б — зелёные; тексты меняются только там,
где спека называет («Что меняется в подписанном»): A572 Ч4.3а — запись поиска в 64 КиБ теперь в
отсеве «2048 знаков и длиннее» (`test_crawl_sitemap_parse.py::test_a572_record_longer_than_64_kib_is_dropped`);
A575 Ч4.3б — путь 2049 знаков в отсеве «2048 знаков и длиннее», а не `too_long`
(`test_crawl_sitemap_read.py::test_a575_one_own_page_and_drops_by_reason`).

Уроки этой поставки — L522, L523, L524: `delivery/archive/INDEX.md`.
