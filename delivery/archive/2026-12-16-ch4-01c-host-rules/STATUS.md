# Active delivery status

- **slug:** ch4-01c-host-rules
  <!-- Ч4.1в «Правила хоста для сети worker» — вторая стена на уровне машины поверх защиты
       адресов в процессе (Ч4.1а) и сети `out` (Ч4.1б). Спека v1.2. -->
- **stack:** delivery@2.30, cqg@3.30, okf@absent
- **stack-selftest:** external (тексты канона в корне рабочей копии, вне git)
- **class:** L
  <!-- Класс L: выкат и шаг с правами root на сервере, где работают чужие стеки. -->
- **kind:** feature
- **repro_test:** n/a reason=не bugfix
- **diagnosis:** n/a reason=не bugfix
- **phase:** handoff
  <!-- Новый режим по слову владельца 2026-12-14: спека — критерии приёмки и тесты, плана нет,
       решения и итоги — строкой в описании PR. -->
- **builder:** agent:part4-lane-session
- **verifier:** agent:lead-session
  <!-- Приёмка — тесты, CI и одно чтение рискованной части; читает третья проверяющая. -->
- **human_ok_spec:** yes (by=human:owner at=2026-12-14T11:04:46Z)
  <!-- Пакет спек 2026-12-14, часть 2, пункты 1–16: спека v1.2 (6ff37b75bb0a), имя ключа
       `WORKER_SUBNET`, IPv6 у сети worker выключен. `spec.md` = она же с заголовком примеров под
       гейт (733ea574ad09). Пару «сеть data» (К4, A537, «Чего защита не ловит»; 697d9c8c1981)
       подписала ведущая 2026-12-15T18:44:49Z. -->
- **human_ok_plan:** yes (by=agent:lead-session at=2026-12-16T09:57:28Z)
- **shape-oracles:** cqg-deployed
- **behavior-oracles:** tests-present — pytest: подсеть worker в проверке выката и правила стека (A537); шаг правил хоста на модели iptables — набор, повтор, сбой, перезапуск докера, перезагрузка, исключение резолвера, тревога; проба стены на старте worker (A538)
- **artifact_oracle:** `scripts/stack_oracle.py` — живой подъём выката на машине джобы: настоящий iptables, шаг правил, из worker мимо защиты в процессе — ответ стены (CI, джоба `stack`); на сервере — живой шаг A539
- **ci-oracles:** deployed
- **worktree:** отдельная рабочая копия открытого репозитория
- **parallel_sessions:** manual-deploy
- **hooks:** not-deployed
- **blockers:** none
  <!-- Живой шаг A539 — ведущая на сервере при выкате: команды и откат — отдельным листом. -->
- **runtime_paths:** docker-compose.yml, deploy/, backend/src/ai_geo_audit/worker/
- **irreversible_surfaces:** публикация репозитория (публичный GitHub — создание и push), выкат на общий сервер, любая трата на платных сервисах, выпуск отчёта клиенту
  <!-- Строка — как в `delivery/CONSTITUTION.md`. -->
- **model_surface:** n/a reason=модель продукт не вызывает; поверхность объявляется с первым вызовом модели — волна В3 (§14)
- **rule_enforcers:** n/a reason=model_surface не объявлена
- **canon_drift_waiver:** no
- **baseline_growth_waiver:** no
- **observability:** 1
- **observe_signal:** первый прогон CI на main после слияния (`quality`): `stack` — стена стоит, из worker внутренние адреса закрыты; на сервере после выката — A539 и семь дней таймера без тревоги «стены нет»
- **observe_until:** 2026-12-23 — неделя прогонов CI после слияния и, если выкат раньше, семь дней таймера
- **circuit_breakers:** max_loc_diff=6000 max_files_touched=60 max_runtime_paths=3 reason=новый режим: поставка — функция by=human:owner (подпись 14.12)
  <!-- Пределы — по слову владельца 2026-12-14 (новый режим). Оценка спеки — около 1 744 без
       цепочек, IPv6, перезагрузки и таймера; пересчёт — строкой в PR.
       Мера — `net_loc` гейта против базы ветки: 37 файлов и 2135. -->
- **waivers:** none
