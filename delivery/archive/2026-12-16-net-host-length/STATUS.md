# Active delivery status

- **slug:** net-host-length
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** S
  <!-- Одна причина и один модуль: длина имени сайта до `urlsplit`. Задание ведущей 2026-12-16,
       находка третьей проверяющей; основа — e6067414. -->
- **kind:** bugfix
- **repro_test:** backend/tests/test_crawl_links.py::test_a2055_a_link_with_a_long_host_is_dropped_before_it_is_folded
- **diagnosis:** active/diagnosis.md
- **phase:** handoff
- **builder:** agent:speed-lane-session
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=agent:lead-session at=2026-12-16T09:52:30Z)
  <!-- sha256 спеки c6abfaa134ba. -->
- **human_ok_plan:** n/a reason=новый режим по слову владельца 2026-12-14: плана нет; класс S — спека и тесты в tasks.md
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — чистые тесты `net/url_parts.py` и `crawl/links.py`: длины строк, сведённых к форме Unicode, без часов; случайные адреса против `urlsplit`
- **artifact_oracle:** `backend/tests/test_crawl_links.py` — `page_links` целиком на странице с такой ссылкой и `<base href>`
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** none reason=код разбора адреса; ревизий, compose и выката поставка не трогает
- **irreversible_surfaces:** none reason=сдача сама не публикует и не выкатывает: выкладка запроса, CI и слияние — шаги ведущей
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния (`quality`): `tests` — A2055 зелёный; в журнале worker этап обхода не снят сторожем на чтении ссылок
- **observe_until:** 2026-12-30 — две недели, срок уточняет слияние
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
- **waivers:** none
