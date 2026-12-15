# Active delivery status

- **slug:** ch5-05a-deciding-rules
  <!-- Ч5.5а «Решающие правила» — первая из трёх сдач Ч5.5 (спека v0.2.6, «Мера и разрез»);
       Ч5.5б «Навигация и признаки» и Ч5.5в «Новые факты и межстраничное» — своими сдачами.
       Ветка открыта поверх Ч5.1а, 2026-12-15 перенесена на основу с Ч5.1б «Запись итогов и этап». -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** M
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
- **builder:** agent:speed-lane-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead at=2026-12-11T13:47:20Z)
  <!-- Спека Ч5.5 v0.2.3 `fa0f2fe4587c`. Пункты владельцу 1–4 подписаны им
       2026-12-14T11:04:46Z; Ч5.5а касается п. 1 — граница правила и модели, — он совпал с
       подписанной спекой. v0.2.4 `58ae9e954272` — непрочитанная страница и две записи даты, по
       чтению риска, — подпись ведущей 2026-12-15T14:13:49Z. v0.2.5 `759c493f052c` — уточнения
       Ч5.5б, v0.2.6 `7b1ecad72bde` — место пары П7 (К12 Ч5.1б) и пара П10 (A761) — подпись
       ведущей 2026-12-15T14:45:34Z. -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет, критерии и тесты — spec.md и tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest без сети и базы: правила над словарём фактов, движок и оценка над подставным поставщиком Ч5.1а (A1470–A1478, A1482, A1483, A737, A739)
- **artifact_oracle:** n/a reason=входа в процесс у Ч5.5а нет: правила зовёт движок проверок, его зовут тесты
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** none reason=правила и движок зовут только тесты; ревизии и выката у Ч5.5а нет
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
- **model_surface:** n/a reason=модель продукт не вызывает: «Нет данных» до ИИ-части — без вызова модели
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния Ч5.5а (`quality`): `tests` — A1470–A1478, A1482, A1483 зелёные; доли порч `checks/content/` и `checks/engine.py` — на запросе поставки
- **observe_until:** 2026-12-23 — 7 суток после слияния в main (слияние 2026-12-16 по UTC + 7)
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
