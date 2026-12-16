# Active delivery status

- **slug:** ch4-07a3-publish-browser
  <!-- Ч4.7а3 «Публикация образа browser» — малая поставка между Ч4.7а1 и Ч4.7а2, разрез — решение
       ведущей 2026-12-15. Публикация учится третьему образу раньше, чем он понадобится выкату;
       сам выкат не меняется. Ветка — от main со слитой Ч4.7а1. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- L: джоба с правом записи в реестр публикует новый пакет сама, сразу после слияния. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
  <!-- Новый режим по слову владельца 2026-12-14: спека — критерии приёмки и тесты, плана нет,
       решения и итоги — строкой в описании PR. -->
- **builder:** agent:parts-4-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-15T14:56:40Z)
  <!-- Спека v0.2, sha256 7fa5e7ae3b65. -->
- **human_ok_plan:** yes (by=agent:lead-session at=2026-12-15T15:53:01Z)
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest без Docker и без сети: разбор `publish.yml`, сборка и тесты образа browser, сверка списка и отправка, репетиция по реестру — на подставных командах (A1912–A1919)
- **artifact_oracle:** `scripts/stack_oracle_publish.py` — джоба `publish` на main: три образа прогона в реестре, их дайджесты в итоге; на запросе образ browser и тесты Chromium на нём — джоба `tests`
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия открытого репозитория
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
  <!-- Слово владельца на новый пакет в реестре, открытый образ browser, —
       2026-12-16T08:17:04Z (spec.md, «Нужно от владельца», 1): публикация идёт сама сразу
       после слияния. -->
- **runtime_paths:** deploy/**, scripts/**, .github/workflows/**
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. Подпись объявления — своим окном владельца на
       эту поставку; окна просит ведущая. -->
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый push в main после слияния Ч4.7а3 — джоба `publish`: три дайджеста в итоге и строка «репетиция по реестру — ок: образ browser — скачан по дайджесту»; джоба не дольше 40 минут; затем `docker pull` образа browser без входа
- **observe_until:** 2026-12-23 — неделя публикаций на main после слияния Ч4.7а3: джоба `publish` с тремя образами, её время и скачивание образа browser без входа
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
  <!-- Пределы — по слову владельца 2026-12-14 (новый режим). -->
- **waivers:** none
