# Tasks — Ч5.4а «Скорость, вес, JavaScript»

Критерии приёмки — пересказ требований и отсылка к примерам спеки v0.1.7; тесты — без сети и базы:
факты — словари помощника `tests/speed_facts.py`, пороги — «Обозначения» спеки, движок — `evaluate`
над `StubSupplier` и строкой образца Ч5.1. Сначала красный коммит с тестами, потом код; коммиты по
путям, `TZ=UTC`. П1 и A1311 — вне функции (решение ведущей 2026-12-14): у первой сдачи, что заведёт
чтение строк скорости у поставщика.

## Критерии и тесты по примерам

| Пример | Критерий | Тест |
|---|---|---|
| A1300 | Источник метрики — поле страницы раньше лаборатории; деталь — стратегия, метрика, значение, источник | `tests/test_rules_tech_speed.py::test_a1300_page_field_first` |
| A1301 | Нет поля страницы — поле сайта с отметкой «данные сайта»; нет полей — лаборатория; у INP лаборатории нет | `tests/test_rules_tech_speed.py::test_a1301_site_field_then_lab` |
| A1302 | Граница нормы — ещё «ОК», шаг за ней — «Ошибка» | `tests/test_rules_tech_speed.py::test_a1302_bound_is_still_good` |
| A1303 | Решающая метрика `9` — первая с худшим статусом по порядку «LCP, CLS, INP»; деталь — обе стратегии | `tests/test_rules_tech_speed.py::test_a1303_decisive_metric_by_order` |
| A1304 | «Не измерена» и нет строки — «Нет данных», `not_collected`, причины по стратегиям | `tests/test_rules_tech_speed.py::test_a1304_not_measured` |
| A1305 | «Измерена» без метрик — «Нет данных», `empty`, деталь — примечания | `tests/test_rules_tech_speed.py::test_a1305_measured_without_values` |
| A1306 | Время ответа: поле страницы, поле сайта, ответ сервера лаборатории | `tests/test_rules_tech_speed.py::test_a1306_server_response` |
| A1307 | Вес: выше нормы — «Внимание», от порога ошибки — «Ошибка», МБ — 1 048 576 байт; наибольший по стратегиям | `tests/test_rules_tech_speed.py::test_a1307_page_weight`, `::test_a1307_heaviest_strategy` |
| A1308 | Страница вне выборки — «Нет данных», `not_collected`, «вес меряется на выборке» | `tests/test_rules_tech_speed.py::test_a1308_page_off_sample` |
| A1309 | JavaScript: TBT и вес скриптов против порогов, долгие задачи — числом в детали; `describe` — в МБ, а не в мс строки (пара П6) | `tests/test_rules_tech_speed.py::test_a1309_javascript_ok_with_long_tasks`, `::test_a1309_javascript_tbt`, `::test_a1309_javascript_scripts_in_megabytes` |
| A1310 | Коды таблицы — в боевом реестре, уровень «страница», пороги по именам; без новых порогов — «правило ждёт порог» и `setup`; повтор кода — отказ сборки | `tests/test_rules_tech_registry.py::test_a1310_tech_rules_in_registry`, `::test_a1310_waits_for_thresholds`, `::test_a1310_repeated_code_refused` |
| A1340 | Каждое правило Ч5.4а над одной страницей годных фактов — вывод без исключения | `tests/test_rules_tech_registry.py::test_a1340_each_rule_judges_good_facts` |
| A1341 | Исключение правила на странице — у неё «Нет данных», `failed`, прочие судятся | `tests/test_rules_tech_registry.py::test_a1341_rule_failure_isolated` |
| A1349 | Свои пороги вне смысла — «Нет данных», `setup`, причина с именем порога; сверка их пропускает | `tests/test_rules_tech_speed.py::test_a1349_limits_out_of_sense` |
| A23 | Стоп-лист открытого репозитория | гейт сканера |

Набор страниц `indexable` у правил (A1310) — умолчание правила Ч5.2б: проверку поля `pages`
дописывает поздняя из двух сдач.

## Тесты сверх примеров — без номера

- `tests/test_rules_tech_speed.py::test_collected_fractions_on_the_bound_stay_good` — дробь сбора
  на границе — значением сбора, не двоичной записью.
- `tests/test_rules_tech_speed.py::test_decisive_strategy_by_order_not_by_size` — у `9` внутри
  метрики решает порядок стратегий, а не величина.
- `tests/test_rules_tech_speed.py::test_not_measured_row_ignores_field` — «не измерена» с полем
  CrUX судится как без него, у всех четырёх правил.
- `tests/test_rules_tech_speed.py::test_other_limits_above_zero` — прочие пороги больше нуля и
  судятся раньше фактов.
- `tests/test_rules_tech_speed.py::test_other_form_is_no_part` — факты другой формы — «нет» по
  части; причина — до 80 знаков.
- `tests/test_rules_tech_speed.py::test_value_of_other_form_is_none` — значение не числом, `bool`,
  не конечное — следующий источник.
- `tests/test_rules_tech_speed.py::test_part_of_other_form_is_next_source` — часть строки не
  словарём — следующий источник.
- `tests/test_rules_tech_speed.py::test_decimal_value_taken` — значение `Decimal` — как есть.
- `tests/test_rules_tech_speed.py::test_unit_of_decisive_metric` — единица вывода решающей
  метрики: CLS — число, INP — мс.
- `tests/test_rules_tech_speed.py::test_javascript_decisive` — у `8.4` TBT раньше веса скриптов.
- `tests/test_rules_tech_speed.py::test_javascript_widest_strategy` — у `8.4` наибольшее по
  стратегиям.
- `tests/test_rules_tech_speed.py::test_weight_widest_of_one_status` — у `11` при одном статусе
  стратегий значение — наибольшее.
- `tests/test_rules_tech_speed.py::test_weight_above_norm_by_less_than_default_context` — байты в МБ
  без округления контекста: доля байта за 28 знаками выше нормы — «Внимание».
- `tests/test_rules_tech_speed.py::test_detail_value_stays_on_its_side_of_the_limit` — число детали
  у границы не становится нормой.
- `tests/test_rules_tech_speed.py::test_off_sample_words_of_other_rules` — слова «… меряется на
  выборке» у `9`, `10` и `8.4`.
- `tests/test_rules_tech_speed.py::test_javascript_without_values` — `8.4` без значений — `empty`.
- `tests/test_rules_tech_speed.py::test_absent_without_note` — нет значения и примечания — «нет».
- `tests/test_rules_tech_words.py` — деталь: разделитель, 20 частей и «и ещё N», `clean`; значение
  со страницы до 80 знаков; число и единица; показ числа — наименьшая точность от трёх знаков, что
  не меняет сторону границ, половина — вверх; точное, если 20 знаков не хватило; довод предела —
  20-й и 21-й знак (урок L405).
- `tests/test_checks_basis.py::test_unit_of_finding_is_last_field`,
  `::test_describe_takes_unit_of_finding_first` — пара П6; перенос и отказ единицы в `fitting` судит
  тест основы `::test_the_unit_of_a_rule_finding_is_a_unit_or_none`.
- `tests/test_rules_tech_speed.py::test_measured_page_is_judged_whatever_the_crawl_outcome` —
  замер судится при любом исходе обхода страницы (L528).
- `tests/test_rules_tech_registry.py::test_build_keeps_module_order_and_reads_only` — сборка по
  порядку модулей, реестр только для чтения.

## Шаги

- [x] Открытие — `delivery/active/`: спека v0.1.7 побайтно, STATUS, plan, tasks, decisions,
      eval-smoke.
- [x] Сухой список долей порч по диффу против основы (`0e8769b`; на `72d0ecb` и `f0b9543` — тот же) — до
      красного коммита: сортировка путей и
      раздача по кругу на четыре доли, порчи — генератором mutmut 3.8.1, время — по формуле 274 с
      + 2,9 с на порчу. 1/4 — `basis.py`, `rules_tech/registry.py`: 183, ≈ 805 с; 2/4 —
      `registry.py`, `rules_tech/speed.py`: 361, ≈ 1321 с; 3/4 — `rules.py`, `rules_tech/words.py`:
      65, ≈ 462 с; 4/4 — `rules_tech/__init__.py`, `verdict.py`: 66, ≈ 465 с. Бюджет доли — 1800 с:
      запасного хода не нужно.
- [x] Красный коммит — тесты и заготовки модулей с одной докстрокой (без них ruff относит импорт
      ещё не созданных модулей к сторонним). На архиве коммита без базы — 5 файлов тестов, ошибки
      импорта имён, которых ещё нет: `RULES`, `UNIT_KIND`, `amount`.
- [x] Код — правила, реестр, пары П6 и П2 спеки Ч5.5, README. Зелёное на вершине без базы —
      пакет `checks`, 231 тест; ручные порчи ключевых веток — 17, живых 0.
- [x] Уроки по тронутым путям — в `plan.md`. По L405 — тест довода предела подбора точности: на
      старых тестах порчи предела «до 19» и «до 21» выживали. Зелёное без базы — 233 теста; ручные
      порчи — 20, живых 0.
- [x] Verify — отчёт с дайджестом; утверждения до переноса — прочла проверяющая,
      подписала ведущая.
- [x] Чтение риска до переноса, [М]1 — значение скорости от 10^80 по модулю — чужая форма («нет»):
      показ числа ищет до 20 знаков дроби в 100 знаках. Красное — на архиве кода `0a9770e`:
      8 случаев из 12; с порогом 10^90 — 5. Зелёное без базы — 246 тестов; ручные порчи — 24,
      живых 0. Блок ревью рисков — в
      `verify-report.md`.
- [x] Перенос 2026-12-16 на `5045e7c0`: конфликтов четыре. `rules.py` и `verdict.py` — как в основе;
      в `registry.py` — третий модуль `tech`; тесты реестра — своим файлом, имя прежнего занято тестами
      Ч5.5а; README — в разделе «Правила проверок». `speed.py`, `words.py`, реестр техники и прежние
      тесты — побайтно, кроме одного нового теста и шапок.
- [x] Слова отчёта, которых спека не даёт, — подписаны владельцем 2026-12-16T08:17:04Z, все восемь
      по «Предлагаю так»; код менять не пришлось.
- [x] Порчи после переноса — генератором mutmut 3.8.1, без базы: `words.py`, `checks/registry.py`,
      `describe`, `speed.py` — 437, убито 430; живых 7, все равнозначные, разбор —
      в `verify-report.md`. Прочих выживших закрыли четыре новых
      теста и два случая показа числа.
- [x] Сдача — чтение риска, архив, урок, метрики. Судья — CI запроса, номер прогона — в его
      описании.

Урок этой поставки — L555.
