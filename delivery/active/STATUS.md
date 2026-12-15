# Active delivery status

- **slug:** ch1-09b-login-password
  <!-- Ч1.9б «Вход и смена пароля по HTTP» — вторая сдача Ч1.9: вход почтой и паролем и смена
       своего и разового пароля маршрутами, адрес клиента за прокси, отказы входа в договоре.
       Обе части (б1 вход, б2 смена) — одной сдачей по слову владельца 2026-12-14. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- L — вход и пароли по HTTP: открытый путь входа, смена хеша, окна попыток, закрытие учётки
       сотней неудач, адрес клиента за прокси. Чтение риска — третья проверяющая. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** implement
- **builder:** agent:hands-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=human:owner at=2026-12-14T11:04:46Z)
  <!-- Вид отказа A689 — новое слово владельца at=2026-12-15T10:17:17Z; правки спеки после
       подписи — agent:lead-session at=2026-12-15T11:03:58Z (spec.md, «Подпись»). -->
- **human_ok_plan:** deferred (reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md; подпись — к handoff)
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest на настоящем Postgres 16 и тестовом Redis: маршруты входа и смены пароля на `create_app()` в области запуска, живой сервер подпроцессом за доверенным и недоверенным прокси, окна попыток, Redis недоступен и молчит, две смены разом, сотая неудача
- **artifact_oracle:** `scripts/stack_oracle.py` — стек поднимается, api healthy; вход и смену судят тесты на `create_app()` и живой сервер подпроцессом (A674, A675)
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия (вне репозитория)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** backend/src/ai_geo_audit/api/
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый запрос на слияние после слияния Ч1.9б (`quality`): `tests` — набор не меньше, чем на вершине сдачи, A666–A685, A688, A689 зелёные; `stack` — api healthy
- **observe_until:** неделя после слияния — дату ставит сдача
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
