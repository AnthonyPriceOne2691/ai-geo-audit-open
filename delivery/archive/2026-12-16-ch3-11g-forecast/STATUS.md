# Active delivery status

- **slug:** ch3-11g-forecast
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, в репозиторий не входят)
- **class:** M
  <!-- Ч3.11г — строка «Готов примерно к …» под режимом в форме создания: клиент маршрута
       `GET /api/forecast` (Ч3.7), строка и её перечитывание. Только фронт: сервер, база, договор
       отказов и пакеты не меняются. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
- **builder:** agent:ch3-09-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-16T10:02:40Z)
  <!-- Спека v0.2 `40124643cb16`. Предмет и примеры A1425–A1427 подписаны в спеке Ч3.11 v0.1.3;
       подпись — на четыре отличия от неё в конце `spec.md`, среди них подсказки режимов (A2059).
       Слова срока владелец подписал 2026-12-15, слова подсказок решил 2026-12-16T11:01:13Z. -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — vitest и jsdom с подменным `fetch`: путь и вид ответа прогноза, строка под режимом, такт, сбои, пояс браузера и подсказки режимов (A1425–A1427, A2059)
- **artifact_oracle:** `frontend/scripts/check-dist.mjs` — сборка фронта в джобе `frontend`; маршрут прогноза на поднятом сервисе проверила Ч3.7
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-ch3-11g-land`, ветка `ch3-11g-land`
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
  <!-- Порядок слияния: после Ч3.11 (форма) и Ч3.7 (маршрут); с Ч3.9в1 общих файлов кода нет. -->
- **runtime_paths:** none reason=только строка и подсказки в форме: сервер, база, выкат и права не меняются; вид формы — проба в браузере в отчёте
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. -->
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч3.11г (`quality`): джоба `frontend` — A1425–A1427 и A2059 зелёные; после выката — под выбранным режимом видна дата, в журнале web нет 422 на `/api/forecast`
- **observe_until:** 2026-12-24 — неделя после слияния; слияние уедет позже — дата правится на его вершине
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
