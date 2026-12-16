# Active delivery status

- **slug:** ci-tests-shards
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** M
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
  <!-- Открыта 2026-12-15: ветка `ci-tests-shards` от main 022614a; сдача — поверх
       5a02734 (запрос №40). Слово владельца 2026-12-15, через ведущую: разрезать `tests` на
       параллельные доли отдельной поставкой. -->
- **builder:** agent:front3-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-15T13:56:53Z)
  <!-- Спека v0.1 `05eed99f8ae2`. -->
- **human_ok_plan:** yes (by=agent:lead-session at=2026-12-15T13:56:53Z)
  <!-- План v0.1 `fc0e73d72c01`. -->
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest деления и суммы на подставных каталогах, контракт `quality.yml` с порчами-копиями
- **artifact_oracle:** `.github/workflows/quality.yml` — джобы `tests-shard` и `tests` в прогоне CI запроса: пять зелёных долей, сумма «собрано N, прошло N, пропущено 0»
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия `open-front-3` (вне репозитория)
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
- **observe_signal:** джобы `tests-shard` и `tests` на main после слияния: самая долгая доля до 10 минут, сумма сходится с полным списком
- **observe_until:** 2026-12-23 — неделя после слияния
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
