# Active delivery status

- **slug:** ch3-11-create-form
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, в репозиторий не входят)
- **class:** M
  <!-- Ч3.11 — форма создания аудита целиком, одной поставкой: сервер формы (`GET /api/audit-form`,
       чтение формы и общие правила создания) и форма на экране «Аудиты» (поля, запуск с ключом
       запроса, отказы, повтор, черновик). Ревизий базы и новых пакетов нет. Само создание по HTTP —
       `POST /api/audits` — поставка Ч3.9в. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
- **builder:** agent:ch3-09-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=human:owner at=2026-12-14T11:04:46Z)
  <!-- Спека v0.2.4 `394d0749e21b` — пакет спек 14.12, часть 2, пункты 1–16 по советам ведущей.
       Заголовок примеров под гейт — пара «## Тесты» → «## Acceptance examples — тесты»,
       итог `a1eff524fe5c`: yes (by=agent:lead-session at=2026-12-14T11:45:12Z);
       текст и смысл прежние. v0.2.6 `a58884b3db11` — пары адреса формы и слова «страница» по числу:
       yes (by=agent:lead-session at=2026-12-15T15:06:22Z). v0.2.7 `5cc4251598fc` — форма перечитана
       по причине у набора и после шага раздела наборов:
       yes (by=agent:lead-session at=2026-12-15T15:52:48Z). -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest на настоящем Postgres 16: форма одним снимком, предел наборов, негодные пары, право обхода, маршрут у трёх ролей (A1400–A1405, A1429), ответ живого сервера с одними ключами api; vitest и jsdom с подменным `fetch`: тело запроса, поля, запуск, отказы, повтор и черновик (A1406–A1419); проба в браузере — обе схемы, ширина 375 и 1440 (A1411)
- **artifact_oracle:** `scripts/stack_oracle.py` — стек поднимается, api здоров, web отдаёт сборку
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-ch3-11-form`
  <!-- Тесты бэкенда — только со своими `TEST_DATABASE_URL` и `TEST_REDIS_URL` (127.0.0.1:5512 и
       127.0.0.1:6512, контейнеры с `--rm` и tmpfs, по заявке на машину); база — по хешу пути копии.
       Экран — vitest из `frontend` копии. -->
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
  <!-- Порядок слияния: после Ч3.12б (карточка, куда ведёт форма). До слияния Ч3.9в «Запустить»
       отвечает 405 `method-not-allowed`: форма показывает текст сервера, аудита нет. -->
- **runtime_paths:** frontend/src/audits/
  <!-- Раскладку полей на ширине телефона и контраст jsdom не видит: проба A1411 в Chrome без окна на
       сборке вершины; блок «Исполнение рисковых путей» — в verify-report. -->
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. -->
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч3.11 (`quality`): `tests` — A1400–A1405 и A1429 зелёные, `frontend` — A1406–A1419 зелёные; после выката — `GET /api/audit-form` под ролью сервиса отвечает 200 с формой
- **observe_until:** 2026-12-23 — неделя после слияния: оно — ночью или днём после сдачи; уедет позже — дата правится на вершине слияния
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
