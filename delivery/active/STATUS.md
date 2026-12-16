# Active delivery status

- **slug:** ch3-05b-actions-http
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, в репозиторий не входят)
- **class:** M
  <!-- Ч3.5б — действия с аудитом и очередью по HTTP: шесть маршрутов поверх ядра Ч3.5а, ключ
       запроса у пяти, `actions` и выключатель в списке и карточке, ревизия 0028 поверх таблицы
       ключей Ч3.9в1. Пакетов новых нет; экран — Ч3.12в. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** implement
- **builder:** agent:front2-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-16T08:51:39Z)
  <!-- Спека v0.1 `d3f192ba9574`: договор и примеры A983–A989 подписаны в спеке Ч3.9 2026-12-11,
       подпись — и на пять отличий в конце `spec.md`. -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest на настоящих Postgres 16 и Redis: шесть маршрутов у трёх ролей, таблица прав против списка, карточки и самих маршрутов, ключ запроса подряд и разом, отказы и откат, недоступный Redis (A983–A989, A2030–A2038); образцы отказов — те же у сервиса и клиента
- **artifact_oracle:** `scripts/stack_oracle.py` — маршруты собраны в образ и поднимаются в стеке; действия проверяет живой сервер api в тестах: пауза и снятие с одними ключами настроек api
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия, ветка `ch3-05b-actions-http` поверх Ч3.9в1
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
  <!-- Порядок слияния: после Ч3.9в1 — её таблица ключей и создание здесь основа. Номер ревизии —
       0028 — сразу за ревизией Ч3.9в1; чужая раньше — сдвигается эта. -->
- **runtime_paths:** backend/migrations/versions/
  <!-- Колонка и проверка в таблице ключей; исполнение — `migrate` в джобе `stack` и тесты
       вниз-вверх на настоящем Postgres. -->
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. -->
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч3.5б (`quality`): `tests` — A983–A989 и A2030–A2038 зелёные, `stack` — зелёный; после выката — пауза и снятие на боевом аудите отвечают 200, в журнале api нет «звонок не ушёл»
- **observe_until:** 7 суток после слияния в main (дата слияния по UTC + 7); дату ставит коммит сдачи
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
