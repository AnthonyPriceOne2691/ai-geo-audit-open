# Active delivery status

- **slug:** ch3-04-audit-life
  <!-- Ч3.4 «Жизнь аудита и разбор зависших» — одна функция по слову владельца 2026-12-14. Основа —
       вершина дня 16.12 `e606741`: в ней Ч3.5а, Ч3.7, Ч3.9а/б, Ч3.11, Ч5.1б, Ч4.8б и Ч5.6б. Ревизия
       базы — 0025, следующая за головой основы; при слиянии сдвигает ведущая. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- L — гонки возврата с живой задачей, паузой и вторым проходом; остановка чужой задачи командой
       копии; ревизия базы; цикл в процессе `api`. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
- **builder:** agent:ch1-09-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-16T08:33:45Z) — v0.3.6, 023057c9c423
  <!-- Раздел «Решает владелец» (5a09a5e595b8) — «да» владельца на все пять вопросов, 2026-12-16
       08:17:04Z, передала ведущая. v0.3.6 — ответ владельца и строки чтения кода. -->
- **human_ok_plan:** yes (by=agent:lead-session at=2026-12-16T08:33:45Z)
- **asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-16T09:51:00Z)
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest на настоящем Postgres 16 и тестовом Redis: отметка жизни (A1815–A1817); возврат, остановка и счёт (A1818–A1829) — часть на настоящем воркере процессом, с SIGKILL и бесконечным циклом; сообщения слово в слово и после фиксации (A1830–A1833); звонок (A1834, A1835); гонки двумя соединениями (A1831, A1836); договор API (A1837, A1838); предел и цикл прохода (A1839); один сайт — захват, звонок, прогноз, `waits_for` (A1885)
- **artifact_oracle:** `scripts/stack_oracle.py` — стек поднимается, migrate кладёт ревизию жизни аудита ролью миграций, `api` со сторожем healthy, воркер проходит проверку старта с порогами; возврат и сообщения судят тесты
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-ch3-04-new`
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** backend/src/ai_geo_audit/worker/, backend/src/ai_geo_audit/api/, backend/migrations/versions/
  <!-- Возврат и остановка застрявшего видны только на настоящем процессе воркера; сторож живёт
       циклом `api`; ревизию под настоящими ролями исполняет стек CI. -->
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. Новых пакетов, адресов сервера и платных вызовов
       поставка не вносит; ревизия базы снимается вниз. -->
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч3.4 (`quality`) и первый запрос на слияние после него: `tests` — набор не меньше числа CI на вершине сдачи, A1815–A1839 и A1885 зелёные; `stack` — `api` со сторожем и воркер healthy
- **observe_until:** 2026-12-23 — неделя от сдачи
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
