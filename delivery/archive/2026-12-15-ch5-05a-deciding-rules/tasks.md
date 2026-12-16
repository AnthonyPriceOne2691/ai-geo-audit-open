# Tasks — ch5-05a-deciding-rules (Ч5.5а «Решающие правила», класс M)

Спека — Ч5.5 v0.2.6 (`spec.md`), сдача а: п. 1–8, примеры A1470–A1478, A1482, A1483, A737, A739
и A23. По слову владельца 2026-12-14 (новый режим) плана нет: критерии — здесь, решения и итоги —
строкой в описании PR. Тесты без сети и базы: правила — чистые функции над словарём фактов,
движок — над подставным поставщиком Ч5.1а. Коммиты — по путям, под `TZ=UTC`: открытие, тесты
(красное — на архиве коммита), код, verify.

## Критерии → тесты

| Пример | Критерий (пересказ спеки) | Тест |
|---|---|---|
| A1470 | пара (б): у «правила + модель» «Ошибка» и «Внимание» правила — итог, «ОК» — «Нет данных» `model_part`, сбой правила — `failed`; девять случаев (п. 1) | `test_checks_rules_model.py::test_a1470_rule_and_model` |
| A1471 | реестр: сверка не пишет строк о кодах 13, 18, 20.1, 21; правила — уровня страницы, без порогов и отметки; повтор кода — отказ сборки; страница с исходом обхода не `read` — «Нет данных», `not_collected`, у каждого правила, прочитанная судится (п. 2) | `test_checks_registry.py::test_a1471_reconcile_has_no_rows_for_the_codes`, `::test_a1471_rules_are_page_level_without_thresholds`, `::test_a1471_repeated_code_refuses_the_build`, `::test_a1471_unread_page_is_not_collected`, `::test_a1471_read_page_is_judged` |
| A1472 | мета-теги: страница без изъянов — «ОК» (п. 4) | `test_content_meta.py::test_a1472_clean_page_is_ok` |
| A1473 | мета-теги: нет, пусто, несколько, повтор — у title, description и h1 (п. 4) | `test_content_meta.py::test_a1473_each_tag_missing_empty_many_repeated` |
| A1474 | мета-теги: сведение, title = h1, description = title, порядок причин, пустые не «совпадают» (п. 4) | `test_content_meta.py::test_a1474_pairs_and_order_of_reasons` |
| A1475 | массовая генерация: `same_text` (п. 5) | `test_content_text.py::test_a1475_same_text` |
| A1476 | alt-тексты: число без `alt`, деталь «без alt: N из M», картинок нет — `empty` (п. 6) | `test_content_text.py::test_a1476_images_without_alt` |
| A1477 | даты: тип статьи, обновление раньше публикации, Microdata без дат (п. 7) | `test_content_dates.py::test_a1477_article_dates` |
| A1478 | даты: запись, предел 40 знаков, календарь, смещение с двоеточием и без, `null` — даты нет, допуск, расхождение источников (п. 7) | `test_content_dates.py::test_a1478_date_records`, `::test_a1478_null_is_no_date` |
| A1482 | вредная разметка: правила Ч5.5а не падают, строк страницы в детали нет (п. 3, «Безопасность») | `test_content_hostile.py::test_a1482_hostile_markup_never_raises` |
| A1483 | движок и оценка: строка 13 «правила + модель» и строка 28 «правила», затем `score` над `scored` (п. 1) | `test_checks_rules_model.py::test_a1483_engine_and_score` |
| A737 | Ч5.1, пара П4: «Нет данных» у `model_part` | `test_checks_engine.py::test_a737_no_data_by_coverage_and_method` (правка) |
| A739 | Ч5.1, пара П6 и реестр: `RULES` — из `checks/registry.py` | `test_checks_engine.py::test_a739_live_registry_over_f5` (правка) |
| A23 | в коде и тестах нет имён, доменов и данных из стоп-листа | скан перед выкладкой |

Тесты сверх таблицы (факты страницы и статья для них — `content_sample.py`, оснастку Ч5.1а не
правим):

- `test_checks_rules_model.py::test_a1470_site_rule_coverage_and_method` — правило сайта, охват и
  способ у пары (б);
- `::test_rule_finding_on_page_keeps_its_own_basis` — вывод правила на странице держит своё
  основание;
- `::test_scored_hides_only_rules_and_model` — `scored` прячет только «правила + модель»;
- `test_checks_engine.py::test_rules_and_model_with_a_rule_reads_thresholds_first` — порог раньше
  способа у «правила + модель» с правилом;
- `test_content_dates.py::test_a1478_publication_in_markup_and_meta` — дата публикации в разметке
  и в мета-теге;
- `test_content_markup.py` — имя типа после последнего `/` или `#`, вложенные объекты на один
  уровень по порядку, сведение строк (`casefold`, пробелы), счёт — целое от нуля.
- по выжившим порчам: `test_content_dates.py::test_tolerance_of_moments_is_24_hours` — допуск между
  датами, `::test_edges_of_the_record` — края записи даты, `::test_detail_names_every_source_and_reason`
  — деталь называет каждый источник и причину; `test_checks_engine.py::test_verdict_names_the_code_and_the_unit`
  — вывод называет код строки и единицу; `test_checks_rules_model.py::test_measure_of_the_site_rule_keeps_the_unit_in_words`
  — мера правила сайта держит единицу словами;
- по чтению риска: `test_checks_rules_model.py::test_long_key_page_path_fits_the_detail_limit` —
  слова итога с длинным путём ключевой страницы — до предела детали;
  `test_checks_registry.py::test_read_page_rule_gets_facts_and_thresholds` — правило прочитанной
  страницы получает факты и пороги как есть (живая порча `on_read`);
- при переносе на основу с Ч5.1б: `test_checks_summary.py::test_rules_and_model_error_is_counted_but_not_scored`
  — «Ошибка» строки «правила + модель» в счёте итогов есть, в оценке блока и сайта — нет (пара П7, К12
  Ч5.1б); `test_checks_stage.py::test_a761_every_page_of_the_row_area_gets_a_row` — у строки `96` теперь
  три вывода страниц (пара П10).

Меняет подписанное: Ч5.1а, порядок причин у способа «правила + модель» — при правиле в реестре
сначала порог, потом способ (пара (б) спеки, п. 1). Тест Ч5.1а
`test_unjudged_before_missing_threshold` держит прежний порядок на способе «модель». Ч5.1б: К12 —
сводка берёт статус через `scored` (пара П7); A761 — у строки `96` три вывода страниц (пара П10).

Уроки этой поставки — L528, L529.

## Шаги

- [x] T0: открытие — `delivery/active/` отдельным коммитом: спека v0.2.3 побайтно, plan, tasks,
      decisions, eval-smoke, STATUS; уроки — по гейту на implement; ревизии у Ч5.5а нет.
- [x] T1: красный — тесты по таблице и заготовки модулей; на архиве коммита красных 48, падают на
      своих ожиданиях.
- [x] T2: код — `checks/engine.py` (пара (б)), `checks/score.py` (`scored`), `checks/registry.py`,
      `checks/rules.py`, `checks/content/` (`markup`, `meta`, `text`, `dates`), README «Правила
      проверок». Реестр заводит первая слитая поставка из Ч5.3–Ч5.5 (п. 2): если раньше слилась
      другая — Ч5.5а дописывает свои модули в список. Вызов `scored` в `checks/summary.py` (пара
      П7) — поздняя из Ч5.5а и Ч5.1б2 вливает раннюю.
- [x] T3: verify — обе стадии хуков, тесты пакета `checks` дважды, гейт, скан, дайджест, отчёт;
      после чтения риска — правки по нему, спека v0.2.4, всё заново.
- [x] T4: сдача — архив, уроки, метрики. Судья — CI запроса, номер прогона — в его описании.
