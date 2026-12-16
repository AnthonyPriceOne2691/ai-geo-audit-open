# Active delivery status

- **slug:** ci-mutation-stats
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** M
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
  <!-- Открыта 2026-12-15: ветка `ci-mutation-stats` поверх 77fd180e (запрос №58). Задание ведущей
       2026-12-15: статистика порч Python один раз на запрос, порчи между долями — по весу. -->
- **builder:** agent:front3-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-16T09:52:30Z)
  <!-- Спека v0.4 `ec57bbc571db`: 2026-12-16 к п. 4 дописано «порча без тестов — в первую»; до правки —
       `c59dc3fe0a2b`, подпись 2026-12-15T18:28:23Z. -->
- **human_ok_plan:** yes (by=agent:lead-session at=2026-12-15T18:28:23Z)
  <!-- План v0.3 `b1a0a84391e4`. -->
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest слияния, деления и суммы на подставных частях; гейт с настоящим mutmut на игрушечном проекте; контракт `quality.yml` с порчами-копиями
- **artifact_oracle:** `.github/workflows/quality.yml` — джобы `stats-shard`, `mutation-shard` и `mutation` в прогоне CI: пять частей, двенадцать долей со счётом, «каждая ровно в одной»
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия (вне репозитория)
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **waivers:** none
- **runtime_paths:** .github/workflows/quality.yml
- **irreversible_surfaces:** none reason=сдача сама не публикует и не выкатывает: выкладка запроса, CI и слияние — шаги ведущей
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** джобы `stats-shard` и `mutation-shard` запросов с кодом Python после слияния: ни одна доля не исчерпала бюджет, сумма сходится с полным списком порч
- **observe_until:** 2026-12-23 — неделя после слияния
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
