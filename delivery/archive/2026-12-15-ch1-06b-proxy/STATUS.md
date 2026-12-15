# Active delivery status

- **slug:** ch1-06b-proxy
  <!-- 6б «Прокси хоста» — блок nginx хоста перед стеком на петле: пароль сайта, TLS, заголовки,
       пределы, установка с откатом, сертификат, памятка прокси. Новый режим 14.12: поставка —
       функция целиком; спека — критерии и тесты; план, tasks, verify-report и eval-smoke —
       короткие, под гейт. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- L — первый вход из интернета, права файлов паролей и сертификата, перезагрузка общего
       nginx машины: чтение риска — третья проверяющая (выкат, сеть и права). -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
  <!-- Открытие 2026-12-14 от main `fc35984` открытого репозитория. Шаг 1 — спека, тесты файла
       прокси и всё, что не трогает `deploy/deploy.py`; шаг 2 — код в `deploy/` после слияния
       6в-4в, ветка перекладывается на новый main (решение ведущей 2026-12-14). -->
- **builder:** agent:hands2-session
- **verifier:** agent:reviewer3-session
- **human_ok_spec:** yes (by=human:owner at=2026-12-15T12:58:48Z)
  <!-- Подписана спека с суммой 4c16d65d7577; после подписи по его же слову внесены предел
       соединения web (строка A210) и раздел «Решения владельца при подписи». -->
- **human_ok_plan:** yes (by=human:owner at=2026-11-20T08:32Z)
  <!-- Новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и
       tasks.md. Подход — срезы плана 6б, подписанного владельцем 2026-11-20T08:32Z; отклонённые
       подходы plan.md — его пересказ (решение ведущей 2026-12-14). -->
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest без Docker и без сети: разбор файла прокси и сниппета, сверка с файлом договора и файлом web, пробы `verify --proxy`, установка, откат и `cert` на подставных командах
- **artifact_oracle:** `scripts/stack_oracle.py` — джоба `stack` на запросе на слияние: web с пределом временных файлов и размером `/tmp` поднимается и отдаёт страницу; стенд прокси — живой `proxy install`, `proxy rollback` и пробы `verify --proxy` — поставкой 6б-2, до неё прокси на сервер не ставится
- **ci-oracles:** deployed
- **worktree:** отдельный клон `open-6b` (вне репозитория)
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
- **observe_signal:** первый `proxy install` на сервере по слову владельца — `verify --proxy` зелёный по всем строкам, чужие сайты отвечают теми же кодами, что до установки; пробное продление сертификата проходит
- **observe_until:** 2026-12-30 — неделя после первого `proxy install` на сервере; если его к 2026-12-30 нет, срок пересматриваем: прокси ставится после 6б-2 и словом владельца
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
