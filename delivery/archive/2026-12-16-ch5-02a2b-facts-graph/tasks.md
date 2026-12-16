# Tasks — Ч5.2а2 «Факты в базе» и Ч5.2б «Граф и поставщик»

Новый режим по слову владельца 2026-12-14: на каждый критерий — тест. Критерий — пример спеки
(`spec.md`, «Acceptance examples»); тест — файл и имя в `backend/tests/`. Тесты с базой — на
настоящем Postgres тестов.

## Ч5.2а2

| Критерий | Тесты |
|---|---|
| A1137 — Microdata: тип и имена свойств своего `itemscope`, вложенный — свой элемент | `test_facts_markup.py::test_a1137_microdata_nested_itemscope` |
| A1143 — проход разбирает только «прочитана» без строки `raw` нынешней версии; второй запуск — ни одного разбора; «кончен» | `test_facts_parse_pass.py::test_a1143_parses_read_pages_once` |
| A1144 — сбой разбора — строка с причиной словами без текста исключения; прочие идут; одна строка журнала со счётом по классам | `test_facts_parse_pass.py::test_a1144_failures_kept_as_reasons` |
| A1145 — `hold` не держит — «остановлен» без записи; `stop` перед пачкой — «остановлен»; обрыв до фиксации — пачка заново, строк по одной | `test_facts_parse_pass.py::test_a1145_hold_lost_writes_nothing`, `::test_a1145_stop_before_second_batch`, `::test_a1145_break_before_commit_reparses` |
| A1146 — версия 0 разбирается заново; `raw` и `rendered` — две строки; отказ словами до запроса; ревизия вверх, вниз, вверх; одна строка на «аудит, путь, вид»; внешний ключ без каскада | `test_facts_parse_pass.py::test_a1146_old_version_parsed_again`; `test_facts_store.py::test_a1146_versions_and_views`, `::test_a1146_refuses_before_query`; `test_facts_table.py::test_a1146_facts_revision`, `::test_a1146_facts_model_is_in_schema`, `::test_a1146_raw_insert_refused_by_its_constraint`, `::test_a1146_audit_with_facts_is_not_deleted` |
| свойство — любой вход `page_facts` без исключения, словарь проходит `json.dumps` и `json.loads`, JSON не больше 1 МиБ | `test_facts_limits.py::test_page_facts_property` |

## Ч5.2б

| Критерий | Тесты |
|---|---|
| A1147 — глубина от `/`, недостижимая без глубины, сироты, ссылка на себя не в счёте | `test_facts_graph.py::test_a1147_depth_inbound_orphans` |
| A1148 — шаг перенаправления — 0 кликов; путь без записи — `uncrawled` | `test_facts_graph.py::test_a1148_redirect_costs_no_click` |
| A1149 — причины неиндексируемой по порядку | `test_facts_indexable.py::test_a1149_reasons` |
| A1150 — `same_*` среди индексируемых, сведение пробелов и регистра | `test_facts_supplier.py::test_a1150_same_values_among_indexable` |
| A1151 — наборы `indexable` и `recorded`; без строки фактов и со строкой сбоя — «ничего» | `test_facts_supplier.py::test_a1151_page_sets` |
| A1152 — приоритетные в порядке аудита; «выборка» — пусто; пустой аудит — `site()` «ничего» | `test_facts_supplier.py::test_a1152_priority_sample_empty`, `::test_a1152_empty_audit` |
| A1153 — `site()` — числа по записи | `test_facts_supplier.py::test_a1153_site_counts` |
| A1154 — `evaluate` над поставщиком; ошибка базы выходит из `evaluate` | `test_facts_supplier.py::test_a1154_evaluate_over_supplier` |
| A1155 — движок передаёт набор правила; правило сайта `pages` не зовёт | `test_checks_engine.py::test_a1155_engine_passes_page_set`; прежние примеры движка — `test_checks_engine.py`, `test_checks_stage.py` |
| A1930 — неполный граф: входящие 0 и «сирота» неизвестны, у `site()` нет `orphans` | `test_facts_graph.py::test_a1930_partial_graph_keeps_only_found_links`, `::test_a1930_links_whole`; `test_facts_supplier.py::test_a1930_partial_graph_hides_orphans` |
| A1931 — закрытый robots.txt путь без записи граф неполным не делает | `test_facts_graph.py::test_a1931_unrecorded_page_keeps_graph_whole`; `test_facts_supplier.py::test_a1931_robots_closed_link_keeps_orphans` |
| A1932 — признак «хосты» | Ч5.2а1: `test_facts_limits.py::test_a1932_foreign_hosts_do_not_cut_own_links` |
| A23 — стоп-лист | скан перед выкладкой |

Сверх спеки, без номера примера:
- открытые элементы разметки — общий вход тега `OpenElements.enter` у ссылок Ч4.3в и у фактов:
  поведение ссылок прежнее, `test_crawl_links.py` и `test_crawl_frontier.py` зелёные без правки;
- Microdata: имена вне своего элемента, пустые свойства без типа, закрытие внешнего элемента,
  `<template>`, предел элементов — `test_facts_markup.py::test_microdata_scopes`,
  `::test_microdata_limit`;
- граф без главной — глубины нет ни у кого, сироты считаются —
  `test_facts_graph.py::test_graph_without_main_page_has_no_depths`;
- у каждого исхода записи, кроме «прочитана», — свои слова; причины идут в порядке спеки —
  `test_facts_indexable.py::test_reasons_in_order_and_every_outcome_has_words`;
- два аудита одного сайта с теми же путями: у каждого свои факты, граф и счёт повторов —
  `test_facts_supplier.py::test_two_audits_keep_their_own_facts`;
- память: граф держит номера, а не строки ссылок; счёт `uncrawled` стоит на пределе —
  `test_facts_graph.py::test_graph_holds_numbers_not_links`,
  `::test_uncrawled_count_stops_at_its_cap`; пачки прохода и поставщика режет вес —
  `test_facts_parse_pass.py::test_heavy_batch_is_cut`,
  `test_facts_supplier.py::test_facts_are_read_in_batches_of_bounded_weight`;
- `pages()` вне `greenlet_spawn` — отказ словами до чтения, `site()` и `priority()` базу не
  читают — `test_facts_supplier.py::test_pages_outside_the_bridge_refused`.

## Уроки

Уроки этой поставки — L574, L575, L576, L577, L585.

- `JSONB` в SQLAlchemy пишет `None` как JSON `null`, а не SQL `NULL`: проверка «факты или причина
  сбоя» падала на строке сбоя только на настоящем Postgres, прогон без базы этого не ловил.
  Лекарство — `JSONB(none_as_null=True)`.
