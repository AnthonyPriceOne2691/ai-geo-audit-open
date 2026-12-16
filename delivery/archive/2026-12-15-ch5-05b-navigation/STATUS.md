# Active delivery status

- **slug:** ch5-05b-navigation
  <!-- Ч5.5б «Навигация и признаки» — вторая из трёх сдач Ч5.5 (спека v0.2.8, «Мера и разрез»);
       Ч5.5а «Решающие правила» — в main раньше, Ч5.5в «Новые факты и межстраничное» — своей
       сдачей. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** M
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
- **builder:** agent:parts-2-3-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-15T16:53:38Z)
  <!-- Спека Ч5.5 v0.2.8: v0.2.6 Ч5.5а и правки по чтению риска — обход до предела, автор по `@id`,
       срезанное тело, «в JSON-LD», признак обрезки «хосты»; подпись ведущей.
       Пункты владельцу 1–4 подписаны им 2026-12-14T11:04:46Z; Ч5.5б касаются п. 1 — граница правила
       и модели — и п. 3 — список площадок профилей. -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest без сети, с базой — только ревизия: правила над словарём фактов, движок над подставным поставщиком Ч5.1а, ключ площадок — сборка конфига и старт worker; единица «месяцы» — файл справочника и ревизия на тестовой базе (A1479–A1482, A1484–A1491, A1493)
- **artifact_oracle:** `scripts/stack_oracle.py` — стек с ключом площадок поднимается, worker здоров; правила зовёт движок проверок, его зовут тесты
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** docker-compose.yml, backend/migrations/versions/0021_months_unit.py
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. Ревизия — список единиц в трёх ограничениях,
       строк не трогает; откат при строке с «месяцами» — отказ базы. -->
- **model_surface:** n/a reason=модель продукт не вызывает: «Нет данных» до ИИ-части — без вызова модели
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч5.5б (`quality`): `tests` — A1479–A1482, A1484–A1491, A1493 зелёные; доли порч `checks/navigation.py` и `checks/content/` — на запросе поставки
- **observe_until:** 2026-12-23 — 7 суток после слияния в main (слияние 2026-12-16 по UTC + 7)
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
