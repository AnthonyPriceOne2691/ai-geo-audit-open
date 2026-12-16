# Tasks — ch5-05b-navigation (Ч5.5б «Навигация и признаки», класс M)

Спека — Ч5.5 v0.2.8 (`spec.md`), сдача б: п. 9–13а, примеры A1479–A1482, A1484–A1491, A1493 и A23.
По слову владельца 2026-12-14 (новый режим) плана нет: критерии — здесь, решения и итоги — строкой в
описании PR. Тесты без сети, с базой — только ревизия (A1493): правила — чистые функции над словарём
фактов, движок — над подставным поставщиком Ч5.1а. Коммиты — по путям, под `TZ=UTC`: открытие, тесты
(красное — на архиве коммита), код, verify.

## Критерии → тесты

| Пример | Критерий (пересказ спеки) | Тест |
|---|---|---|
| A1479 | навигация: тупик, крошки от двух кликов, обе причины одной «Ошибкой»; на обрезанных фактах отсутствие — «Нет данных», о непрочитанной странице — тоже (п. 9) | `test_checks_navigation.py::test_a1479_navigation`, `::test_a1479_cut_facts_are_not_an_error`, `::test_a1479_an_unread_page_is_not_a_dead_end` |
| A1480 | перелинковка: входящих нет — «Ошибка», кроме главной; ключа нет — `empty` (п. 10) | `test_checks_navigation.py::test_a1480_inbound` |
| A1481 | профили бренда: хост списка, его поддомен, `sameAs` не у `Person`; обрезка; запись ключа и отказы без значения; старт worker без ключа (п. 11) | `test_checks_navigation.py::test_a1481_profiles`, `::test_a1481_without_the_key_the_page_fails_and_the_log_names_the_class`, `::test_a1481_the_key_reads_hosts`, `::test_a1481_a_bad_list_refuses_without_the_value`, `test_startup_checks.py::test_a1481_worker_without_the_profile_places_names_the_key` |
| A1482 | вредная разметка: правила Ч5.5б не падают, строк страницы в детали нет («Безопасность») | `test_content_hostile.py::test_a1482_hostile_markup_never_raises` (дополнен) |
| A1484 | персоны: `Person` верхнего уровня и в свойствах на уровень вглубь (п. 12) | `test_content_signs.py::test_a1484_persons` |
| A1485 | автор: вид, имя, профиль, `rel` и мета-тег, один шаг по `@id`, и с именем рядом (п. 3, 12) | `test_content_signs.py::test_a1485_author`, `::test_author_without_a_type_is_described_by_its_id` |
| A1486 | сведения о компании: слова путей и поля организации; договор `path_words` и `has_words` (п. 12) | `test_content_signs.py::test_a1486_company`, `test_content_company.py::test_a1486_path_words`, `::test_a1486_has_words` |
| A1487 | прозрачность: ссылки на политики (п. 12) | `test_content_signs.py::test_a1487_policies` |
| A1488 | геосущности: адрес, координаты, зона, местная организация (п. 12) | `test_content_signs.py::test_a1488_geo` |
| A1489 | разговорные запросы: заголовки второго уровня (п. 12) | `test_content_signs.py::test_a1489_questions` |
| A1490 | блоки резюме: начало заголовка (п. 12) | `test_content_signs.py::test_a1490_summaries` |
| A1491 | движок: у семи строк «правила + модель» — «Нет данных» `model_part`, правило звалось (п. 12) | `test_content_signs.py::test_a1491_signs_give_no_verdict_before_the_model` |
| A1493 | единица «месяцы»: слово, пределы, ревизия трёх ограничений и её откат (п. 13а) | `test_reference_file.py::test_a1493_months_out_of_their_bounds_are_refused`, `::test_a1493_months_within_their_bounds_pass`, `test_reference_models.py::test_a1493_months_come_with_the_revision_and_go_with_the_downgrade`, `::test_a1493_the_downgrade_is_refused_while_a_row_is_in_months`, `test_checks_models.py::test_a1493_a_result_and_a_page_in_months_are_taken` |
| A23 | в коде и тестах нет имён, доменов и данных из стоп-листа; площадки — условные | скан перед выкладкой |

Тесты сверх таблицы:

- `test_checks_navigation.py` — каждый признак обрезки по одному, тело, срезанное пределом ответа,
  чужая обрезка ничего не меняет,
  крошки во всех местах разметки, страница без глубины, каждое правило содержания и навигации о
  непрочитанной странице;
- `test_content_company.py` — запрос после «?» не читается, слова элемента идут подряд, каждый
  элемент списка находится своим путём, списки не пересекаются;
- `test_content_signs.py` — автор словами, пустой автор, статья из Microdata, каждый тип
  организации, каждый элемент политик, списки слов сведены.

Меняет подписанное:

- ключ `AUDIT_PROFILE_HOSTS` дописан в списки ключей worker, владельца и образца окружения —
  `test_config.py`, `test_config_audit.py` (ключей тринадцать), `test_deploy_copies.py` (A933),
  `test_deploy_env.py`, `test_stack_rules.py`, `test_stack_rules_keys.py` (у worker — девять),
  `params_sample.py`; прежние ключи и их суждения те же;
- `test_reference_file.py` (A305): в отказе «единица — …» — ещё и `months`;
- `test_api_reference.py` (A1190): в словах единиц — девятое, «мес.»; `test_reference_load.py`
  (A309): пустой манифест образа — подменой, у пакета он заполнен; строки примеров те же;
- `test_content_hostile.py` (A1482): к правилам Ч5.5а добавлены правила Ч5.5б.

## Шаги

- [x] T0: открытие — `delivery/active/` отдельным коммитом: спека побайтно, plan, tasks,
      decisions, eval-smoke, STATUS.
- [x] T1: красный — тесты по таблице и заготовки модулей, три пары коммитов «тест → код».
- [x] T2: код — `checks/navigation.py`, `checks/content/` (`company`, `people`, `headings`,
      `markup`), реестр, ключ площадок, единица «месяцы» с ревизией, хеш справочника v3 в
      манифесте — своим коммитом, README «Правила проверок» и «Выкат».
- [x] T3: verify — обе стадии хуков, тесты пакета `checks`, гейт, скан, дайджест, отчёт.
- [x] T4: сдача — архив, уроки, метрики. Судья — CI запроса, номер прогона — в его описании.

Уроки этой поставки — L530, L531, L532.
