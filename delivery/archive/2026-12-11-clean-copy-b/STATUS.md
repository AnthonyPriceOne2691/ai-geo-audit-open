# Active delivery status

- **slug:** clean-copy-b
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- Класс L — шапка спеки: две сдачи по порядку — (б1) и (б2) — и архивная часть; необратимое —
       публикация нового публичного репозитория. Сводит (б) сессия b2, каждую часть читает ведущая. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
  <!-- Старт (б) — 2026-12-10, слово ведущей после подписи владельца. Ветка `clean-copy-b` — от
       вершины (а) `52ce96f` (копия `clean-copy`); следом — шов «механизма» двумя коммитами (тесты,
       затем код); ветки «одновременных», «параметров» и «справочника» — от шва. -->
- **builder:** agent:clean-copy-hands
- **verifier:** agent:lead-session
- **human_ok_spec:** yes (by=human:owner at=2026-12-10T21:46:02Z)
  <!-- Спека здесь — v2.1 с показа владельцу и строкой предела хука стража в «Чего защита не
       ловит», sha256 `19cac8149273`; строку одобрил владелец — поле ниже. -->
- **human_ok_spec_pair:** yes (by=human:owner at=2026-12-14T11:04:46Z)
- **human_ok_plan:** yes (by=agent:lead at=2026-12-11T09:03:02Z)
  <!-- Подписаны ведущей (09:03:02Z): plan.md `ea9b1a41842b` — эта редакция; tasks.md после подписи
       дополнялся по ходу (б). -->
- **asserts_reviewed_by:** yes (by=agent:lead at=2026-12-11T13:03:49Z)
  <!-- Чтение без примера: 135 из 238 утверждений дайджеста на вершине сдачи и десять
       многострочных вне его прочла вторая проверяющая 2026-12-11; две правки — A516, A344 —
       внесены до сдачи. -->
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest: примеры A900–A940 спеки (б); полный набор на настоящем Postgres и Redis
- **artifact_oracle:** `scripts/stack_oracle.py` — стек поднимается на условных значениях окружения, api healthy
- **ci-oracles:** deployed
  <!-- CI закрытого репозитория (б) не судит (спека, «Порядок», шаг 2): гейты, обе стадии хуков,
       скан черновиков, полный набор и доктор контура — на машине; первый CI — у корня в новом
       репозитории. -->
- **worktree:** отдельная рабочая копия `clean-copy`; руки — в своих копиях, ветки от шва
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
- **runtime_paths:** deploy/**, docker-compose.yml, docker-compose.prod.yml, backend/migrations/versions/
- **irreversible_surfaces:** публикация репозитория (новый публичный репозиторий — создание и первый push корня)
  <!-- Строка — как в `delivery/CONSTITUTION.md`; поверхность одна — спека, «Объявление
       необратимого». Подпись — `scripts/sign_irreversible.sh` на вершине (б2) после проверок
       ведущей 1, 2, 4 и 5; до неё `scripts/check_irreversible_signature.sh` здесь отказывает —
       так задумано. -->
- **model_surface:** n/a reason=модель продукт не вызывает
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** спека, «Наблюдение после выката»: `verify` зелёный, строка копий «как задано»; журналы api и worker без отказов старта; лимит вне вариантов файла сервера — отказ; новая голова ревизий и общие ограничения `audits`; шаг «Страж корня» в CI нового репозитория
- **observe_until:** дату ставит ведущая при выкате основы: сутки после выката и до первого слитого переноса
- **circuit_breakers:** max_loc_diff=2500 max_files_touched=50
  <!-- Предел сдачи — слово владельца 2026-11-19; папка `delivery/` в предел не идёт (спека, «Мера
       и разрез»). По черновикам (б1) ≈51 файл, (б2) ≈53 — разгрузку решает ведущая на воротах. -->
- **waivers:** max_files_touched=202 max_runtime_paths=4 reason=(б) — одна поставка по спеке: значения ТЗ уходят из кода в окружение по всему дереву, и основа нового репозитория собирается одним корнем; ревизия базы и выкат исполнены набором, стек compose — оракулом CI на первом запросе, сервер — выкатом основы под наблюдением by=human:owner at=2026-12-11T14:10:44Z
