# Tasks — ch4-07a3-publish-browser

По слову владельца 2026-12-14 (новый режим) задачи — тесты по примерам спеки: критерий → тесты.
Сначала красным коммитом, потом код. Пути — `backend/tests/`.

## Примеры спеки → тесты

| Пример | Тесты |
|---|---|
| A1912 | `test_ci_publish.py::test_a180_publish_workflow_keeps_the_contract`<br>`test_ci_publish.py::test_a1912_profile_command_is_the_one_of_the_quality_jobs`<br>`test_ci_publish.py::test_a1912_profile_after_the_oracle_is_red`<br>`test_ci_publish.py::test_a180_publish_copies_are_red_and_named` (порча «профиля нет») |
| A1913 | `test_stack_oracle_browser.py::test_a1913_image_is_built_and_the_chromium_tests_run_on_it`<br>`test_stack_oracle_browser.py::test_a1913_red_chromium_tests_are_red_with_the_last_lines`<br>`test_stack_oracle_browser.py::test_a1913_failed_build_stops_before_the_tests`<br>`test_stack_oracle_browser.py::test_a1913_without_the_built_profile_red_before_any_command`<br>`test_stack_oracle_browser.py::test_a1913_the_limit_of_the_tests_is_a_known_one`<br>`test_stack_oracle_browser.py::test_a1913_flags_and_command_are_those_of_the_quality_step`<br>`test_stack_oracle_publish.py::test_a1913_red_browser_image_means_no_push` |
| A1914 | `test_stack_oracle_publish.py::test_a1914_role_of_the_deploy_without_an_image_is_red_before_any_push`<br>`test_stack_oracle_publish.py::test_a1914_paths_not_one_per_image_are_red_before_any_push`<br>`test_stack_oracle_publish.py::test_a1914_image_not_on_the_machine_is_red_before_any_push` |
| A1915 | `test_stack_oracle_publish.py::test_a180_a1915_green_run_pushes_exactly_the_checked_images`<br>`test_stack_oracle_publish.py::test_a180_a1915_digests_go_to_job_summary_and_step_output` |
| A1916 | `test_stack_oracle_publish.py::test_a180_a1916_push_failure_is_red_and_masked`<br>`test_stack_oracle_publish.py::test_a1916_one_failed_push_is_repeated_and_the_run_is_green`<br>`test_stack_oracle_publish.py::test_a1916_red_on_the_last_image_names_the_sent_ones` |
| A1917 | `test_registry_rehearsal.py::test_a1917_browser_image_is_pulled_by_digest_before_the_first_up`<br>`test_registry_rehearsal.py::test_a1917_browser_image_not_in_the_registry_is_red_before_the_first_up` |
| A1918 | `test_ci_marks.py::test_a1918_a_waiting_mark_has_no_tests_yet`<br>`test_ci_marks.py::test_the_suite_jobs_deselect_the_chromium_mark`<br>`test_ci_marks.py::test_mutation_runs_deselect_the_chromium_mark`<br>`test_tests_job.py::test_a106_a107_a108_a109_tests_job_keeps_the_contract` |
| A1919 | `test_stack_oracle_publish.py::test_a1919_every_image_of_the_deploy_is_in_the_publication_list` |

## Тесты правок службы, без номера

Правки перенесены из Ч4.7а2 вместе с тестами, новых примеров спека им не даёт.

- `test_render_service.py::test_a1433_a_health_probe_does_not_spend_the_session` — проба здоровья
  пишет строку отладки, предупреждения о чужом пире нет
- `test_render_service.py::test_a1433_a_foreign_peer_is_cut_before_the_first_frame` — чужой пир
  по-прежнему предупреждением
- `test_render_protocol.py::test_worker_and_service_take_the_same_limit_strings`
- `test_config.py::test_a_render_limit_below_one_is_refused`

## Тесты контракта CI, без номера

Два пробела в контракте меток нашло чтение долей джобы `tests`; закрыты здесь по слову ведущей
2026-12-15, новых примеров спека им не даёт.

- `test_tests_job.py::test_tests_job_copies_are_red_and_named` — порчи `chromium-or-true`,
  `chromium-collect-only`, `chromium-one-test`, `chromium-pipe`, `chromium-with-network`,
  `chromium-image-of-another-base`: тело шага сверяется целиком
- `test_ci_marks.py::test_the_marked_files_are_the_files_of_their_step` — файлы с меткой, снятой
  набором, равны файлам команды её шага
- `test_ci_marks.py::test_a_marked_file_outside_the_step_is_red_and_named` — пробный файл с меткой
  в четырёх её формах
- `test_ci_marks.py::test_a_step_with_other_files_is_red_and_named` — команда без файла, с
  каталогом, одним тестом или лишним файлом

## Ход

- [x] T0 — спека v0.2, подпись ведущей 2026-12-15T14:56:40Z
- [x] T1 — тесты красным коммитом
- [x] T2 — код публикации, репетиции и меток; правки службы
- [x] T3 — памятка выката: три дайджеста, сорванная отправка, красный browser
- [ ] T4 — прогон CI вершины: джобы `tests`, `stack`, `image-scan`, порчи; судья — CI
  запроса, номер прогона — в его описании
- [x] T5 — слово владельца на новый пакет 2026-12-16T08:17:04Z и подпись необратимого того же
  дня

Урок этой поставки — L518.
