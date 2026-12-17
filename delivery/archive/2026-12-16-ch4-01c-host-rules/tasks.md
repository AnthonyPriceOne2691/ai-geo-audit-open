# Tasks — Ч4.1в «Правила хоста для сети worker»

Новый режим по слову владельца 2026-12-14: на каждый критерий — тест. Критерий — пример спеки
(`spec.md`, «Acceptance examples»), тест — файл и имя в `backend/tests/`.

| Критерий | Тесты |
|---|---|
| A537 — подсеть worker: годная; пересечение с `front`, сетью докера, чужим файлом compose, маршрутом; не вмещает предел копий | `test_deploy_wall.py`: `test_a537_good_worker_subnet_is_ok`, `…_overlap_names_the_key_and_the_source`, `…_over_front_is_refused`, `…_holds_the_copies_limit_with_room`, `…_spelling`, `…_both_subnets_wrong_are_both_named` |
| A537 — правила стека: у `out` нет `enable_ipv6: false` или `true` | `test_stack_rules_egress.py`: `test_a537_worker_network_the_wall_cannot_close_is_one_violation`, `…_networks_without_the_worker_are_not_judged` |
| A538 — шаг правил: первый раз, повтор, сбой посреди набора, перезапуск докера, перезагрузка, исключение резолвера, снятие | `test_deploy_wall_rules.py`: 13 тестов, набор — против модели таблицы `filter` (`iptables_model.py`) |
| A538 — выкат без правил, сверка таймера, тревога | `test_deploy_wall.py`: `test_a538_up_without_the_wall_is_refused_before_the_images`, `…_timer_alarms_once_and_says_when_the_wall_is_back` и соседние |
| A538 — проба стены на старте worker, тревога | `test_worker_wall.py` |
| A538 — настоящий iptables машины джобы, проба красная без правил | `test_stack_oracle_wall.py` (стенд без Docker), сам шаг — джобы `stack` и публикации |
| A539 — живой шаг на сервере | лист команд и отката у ведущей; до выката не идёт |
| К9 — README выката | `test_deploy_memo.py`, чтение |

Уроки этой поставки — L571, L572, L573.
