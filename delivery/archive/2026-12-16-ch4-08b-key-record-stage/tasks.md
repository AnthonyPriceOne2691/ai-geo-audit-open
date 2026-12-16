# Tasks — ch4-08b-key-record-stage (Ч4.8б «Ключ, запись, шаг и этап по выборке», класс M)

Спека — Ч4.8 v0.2.18 (`spec.md`), сдачи б и в одной поставкой (решение ведущей 2026-12-15): п.
7–13, примеры A1062–A1074 и A23. По слову владельца 2026-12-14 (новый режим) плана нет: критерии —
здесь, решения и итоги — строкой в описании PR. Тесты без сети наружу: Google — подделкой Ч4.8а,
база и Redis — свои `TEST_*_URL`. Коммиты — по путям, под `TZ=UTC`: открытие, тесты (красное — на
архиве коммита), код, verify.

## Критерии → тесты

| Пример | Критерий (пересказ спеки) | Тест |
|---|---|---|
| A1062 | ключ: настройки, затем окружение; нет нигде и заглушка — «не задан»; не расшифровывается — отказ наружу (п. 7) | `test_speed_key.py::test_a1062_key_from_settings_then_environment` |
| A1062 | правила compose: необязательный секрет worker — ровно `${ИМЯ:-}` и только у него; прочие секреты — как были; старт worker без ключа (п. 7) | `test_stack_rules_speed.py::test_a1062_optional_secret_of_the_worker`, `test_startup_checks.py::test_a1062_worker_starts_without_the_speed_key` |
| A1063 | запись строки: поля, источник и отпечаток ключа, копия; «уже есть»; гонка двух сессий (п. 8, 11) | `test_speed_store.py::test_a1063_row_keeps_the_read_and_the_second_write_changes_nothing`, `::test_a1063_race_leaves_one_row` |
| A1064 | закрытие замера: строка и «сделан» одной фиксацией, повтор — «сделан» (п. 11) | `test_speed_store.py::test_a1064_measured_closes_the_step_with_the_row` |
| A1065 | повтор: сбой на первой попытке — без строки, на последней — строка `failed` (п. 11) | `test_speed_store.py::test_a1065_retry_writes_no_row_until_the_last_attempt` |
| A1066 | неисправимое — строка сразу; отказ ключа на непоследней попытке ждёт паузы (п. 11) | `test_speed_store.py::test_a1066_final_failures_write_the_row_and_a_stop_waits` |
| A1067 | стратегии аудита — один раз, гонка первой записи (п. 9) | `test_speed_store.py::test_a1067_strategies_are_chosen_once`, `::test_a1067_race_keeps_the_first_choice` |
| A1068 | чтение строк по порядку путей; таблица, колонка, вид шага; `upgrade`, `downgrade`, `upgrade` (п. 8–11) | `test_speed_models.py::test_a1068_rows_by_path_of_this_audit`, `::test_a1068_revision_up_down_up` |
| A1069 | этап: негодный вход — до запроса и записи; порядок «страница, затем стратегия»; повтор этапа — без запросов (п. 12) | `test_speed_stage.py::test_a1069_unfit_input_is_refused_before_any_request`, `::test_a1069_pages_then_strategies_and_a_second_run_asks_nothing` |
| A1070 | ключа нет — строки `key_missing` без запросов; форма не та раз и два подряд (п. 12, 13) | `test_speed_stage.py::test_a1070_without_a_key_every_page_is_not_measured`, `::test_a1070_two_bad_forms_in_a_row_close_the_rest` |
| A1071 | стоп на ключе и суточной квоте: запись ERROR, тревога, пауза; `close_unmeasured` (п. 13) | `test_speed_stage.py::test_a1071_a_stop_leaves_the_rest_for_the_next_run` и случаи рядом |
| A1072 | проходы и пауза между ними; «попытки кончились» (п. 12) | `test_speed_stage.py::test_a1072_passes_with_a_pause_between_them` |
| A1073 | обрыв, брошенная попытка — закрытая, старше срока ответа и моложе; пауза аудита, чужая задача; пауза, отмена и закрытая попытка посреди запроса; остановка воркера посреди запроса и посреди паузы (п. 12) | `test_speed_stage.py::test_a1073_*` |
| A1074 | запрос вне транзакции; предел этапа по режиму (п. 12) | `test_speed_stage.py::test_a1074_*` |
| A23 | в коде и тестах нет имён, доменов и данных из стоп-листа | скан перед выкладкой |

Правятся вместе с поставкой: слова вида шага в тестах Ч3.1в (`test_audits_steps.py`,
`test_audits_steps_edges.py`) — пара к её спеке; перечень имён блока «сервер» (`test_deploy_env.py`,
`deploy_fakes.py`); номер головы ревизий `dbtools.HEAD` и пробы цепочки; списки очистки таблиц.

Уроки этой поставки — L547, L548.

## Шаги

- [x] T0: открытие — `delivery/active/` отдельным коммитом: спека побайтно, plan, tasks, decisions,
      eval-smoke, STATUS. Местная основа — main с Ч1.9а и ветка Ч4.8а; после слияния Ч4.8а — перенос
      на main, номер ревизии — по голове main.
- [x] T1: красный — тесты по таблице и заготовки модулей; падают на своих ожиданиях.
- [x] T2: код «б» — необязательный секрет worker (`config/startup_checks.py`, `ops/stack_rules.py`),
      compose, образец окружения, списки выката и сценариев; ревизия, модель, вид шага;
      `speed/store.py`.
- [x] T3: код «в» — `speed/stage.py`; README — ключ, запись и этап.
- [x] T4: verify — обе стадии хуков, тесты поставки дважды, гейт, доктор, скан, дайджест, отчёт;
      снять `psi_parse.py::analyzed_at` из `scripts/lint/dead-code-allowed.json`: поле читает
      `write_speed`.
- [x] T5: сдача — архив, уроки, метрики. Судья — CI запроса, номер прогона — в его описании. Живая
      сверка формы ответа — после выката с ключом Google.
