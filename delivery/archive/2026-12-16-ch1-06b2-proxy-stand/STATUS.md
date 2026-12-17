# Active delivery status

- **slug:** ch1-06b2-proxy-stand
  <!-- 6б-2 «Стенд прокси» — вторая часть спеки 6б: настоящий nginx машины джобы `stack` перед
       поднятым стеком, те же команды, что на сервере. До неё прокси на сервер не ставится.
       Новый режим 14.12: план, tasks, verify-report и eval-smoke — короткие, под гейт. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** M
  <!-- M — код оракула и три мелочи чтения риска 6б в `proxy install` и `proxy rollback`. Чтение
       риска — третья проверяющая: помощник правит nginx машины от root, красное идёт в открытый
       журнал. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
- **builder:** agent:hands2-session
- **verifier:** agent:reviewer3-session
- **human_ok_spec:** yes (by=human:owner at=2026-12-15T12:58:48Z)
  <!-- Спека 6б, подписана владельцем; здесь — её строки с пометкой «(6б-2)». Вторая строка A208
       изменена парой (сумма спеки 4f08f57eb813 → 7aa93cd9c875): «да» владельца —
       2026-12-16T08:17:04Z, передала ведущая. По живому прогону изменены ещё две строки (→
       7019f3d0c2b3): A210, незаконченные заголовки, — «да» владельца 2026-12-16 около 11:02Z,
       передала ведущая; A203, ответ на `/api/nope`, — решение ведущей 2026-12-16. -->
- **human_ok_plan:** yes (by=human:owner at=2026-11-20T08:32Z)
  <!-- Новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и
       tasks.md. Подход — срезы плана 6б, подписанного владельцем 2026-11-20T08:32Z; отклонённые
       подходы plan.md — его пересказ (решение ведущей 2026-12-14). -->
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest без root, без Docker и без nginx: порядок шага стенда, красное каждой команды со своей причиной и под маской, помощник root-части на временном каталоге
- **artifact_oracle:** `scripts/stack_oracle.py` — джоба `stack` на запросе на слияние: стенд прокси в живом подъёме — `proxy password`, `cert`, `proxy install`, `verify --proxy`, отказы 413, 502 и 504, замена пароля, `proxy rollback` и повторная установка на настоящем nginx
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-6b2` (вне репозитория)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **waivers:** none
- **runtime_paths:** deploy/**, scripts/**
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** none
- **observability:** 1
- **observe_signal:** первый `proxy install` на сервере по слову владельца — установка прошла рядом с его чужими сайтами, предупреждение nginx о `http2`, если оно есть, — строкой вывода, `verify --proxy` зелёный; до него — стенд прокси в джобе `stack` зелёный на каждом запросе
- **observe_until:** 2026-12-30 — неделя после первого `proxy install` на сервере; если его к 2026-12-30 нет, срок пересматриваем
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
