# Verify report — 6в-4а «Журналы и канарейка»: срезы 0–1

**Date:** 2026-12-09
**Verifier:** agent:reviewer3-session
**asserts_reviewed_by:** human:owner at=2026-12-09T19:46:51Z
**CI run:** ветка `ch1-06c4-logs-canary` — по вершинам — раздел «CI по вершинам»: 48074944700 на
`51f5c74` (временный шаг проб T1 — success; красные — только 23 стража среза 0); 48266298305 на
`58bc07c` — красный только image-scan (CVE-2026-136270 в libc6 и libc-bin, закрыт №85); 48273872691
на красном `86d52ac` (99 = 98 стражей канарейки и страж A122); 48283419679 на `ff66acc` — зелёный;
48292390050 на `6be63e1` — 11 из 11, тестов 4785; 48321857619 на вершине сверки `5787b05` — 11 из
11, тестов 4786; 48328617460 на вершине вердикта `ead8da9` — 11 из 11, тестов 4788; подпись
дайджеста и сдача — одним push ведущей, прогон коммита сдачи — после него
**Commit:** открытие — `248bac0`, подпись — `1f11045`, окно необратимого — `613227c`; пробы T1 —
`f9307a9`, `ef03ad3`, `65b4fb4`; срез 0 — красный `51f5c74`, зелёный `b5c3ef0`, уроки `58bc07c`;
срез 1 — красный `86d52ac`, зелёный `45ad192`, уроки `50e4d7a`; вливания main — `ff66acc`
(`b26f4dd`) и `e01b77d` (`ee18ac6`); разрез и фаза verify — `6be63e1`; тесты после окна порч —
`09e930b`; сверка — `5787b05`; вердикт третьей NEED CONVERGE — `f1a0115`; тесты [Н3] и [Н4] —
`eb9891f`; вердикт третьей READY — `ead8da9`; подпись дайджеста — `f8e50e2`; сдача — коммит поверх.
База меры — merge-base (L122): `8440510` до `ff66acc`, `b26f4dd` — на `ff66acc`, `ee18ac6` — с
`e01b77d`

Состав 6в-4а — срезы 0–1 подписанной 6в-4: правки гейта — уроки §2.2a по всем путям и файлам корня,
STATUS без HTML-комментариев и блоков кода во всех проверках (сверх ТЗ), — и канарейка выката (A187,
шестая строка; A190, третья, с правкой; A549; A550). Разрез по плану на точке после срезов 0–1:
1184 > 328 (решение ведущей 2026-12-09); срезы 2–3 — 6в-4б (STATUS, «К 6в-4б»). Подпись — слово
владельца 2026-12-08T13:03:35Z на обе сдачи: спека `b13b06c23572` и план `f214ee2e665e` — v3.6.1
побайтно; копии подписанного 2026-11-20 — `ch1-06c-spec.md` (`d78fd9ddc5b7`) и `ch1-06c-plan.md`
(`f8cf10c3c1cf`). Проверяющая — третья.

## Срезы и коммиты

Мера — `net_loc` гейта после коммита против merge-base (L103): `git diff --numstat`, пути — как у
гейта. На `6be63e1` гейт дал `files=13 net_loc=1184 (+1235/-51)` (2026-12-09T13:06:07Z), на
`09e930b` — `files=13 net_loc=1186 (+1238/-52)` (14:04:47Z). Точка после срезов 0–1 — 1184 при
≈328: разрез по плану (решение ведущей 2026-12-09). Предел — 2500.
<!-- Столбец «Мера после» — тот же счёт после каждого коммита: `numstat` из
     `scripts/delivery_diff.py` и фильтр `out_of_blast_radius` из `scripts/delivery_base.py`;
     база — `8440510` до `ff66acc`, `b26f4dd` — на `ff66acc`, `ee18ac6` — с `e01b77d`. -->

| Задача | Что | Коммиты | Мера после |
|---|---|---|---|
| T0 | открытие от main `8440510`, поля подписи, окно необратимого | `248bac0`, `1f11045`, `613227c` | 0 |
| T1 | временный шаг проб П1–П3 до оракула стека | `f9307a9` | 0 |
| T1б | срез 0: стражи уроков §2.2a и полей STATUS сначала красные — 23 из 41 | `51f5c74` | 358 |
| T1 | шаг проб снят после прогона CI 48074944700; ответы П1–П3 строками decisions | `ef03ad3`, `65b4fb4` | 358 |
| T1б | срез 0: уроки §2.2a по всем путям, STATUS без комментариев и блоков кода — 41 из 41 | `b5c3ef0` | 358 |
| T1б | пересчёт уроков §2.2a на зелёном: L2 | `58bc07c` | 358 |
| T2 | срез 1: стражи канарейки сначала красные — 98 из 99 | `86d52ac` | 1001 |
| T2 | срез 1: канарейка и строка `verify`; `test_deploy_*` — 882 из 882 | `45ad192` | 1184 |
| T2 | уроки §2.2a по путям зелёного: L102, L185, L276, L347 | `50e4d7a` | 1184 |
| T2б | вливание main `b26f4dd` (№80, №85, №82) | `ff66acc` | 1184 |
| T2в | вливание main `ee18ac6` (№83, №79) | `e01b77d` | 1184 |
| T5 | разрез по плану на точке после срезов 0–1, фаза verify | `6be63e1` | 1184 |
| T5 | тесты после окна порч: один вызов `curl` на отказ (C6), вывод `curl` без строки кода (строка 2111), `-I -B` у стража длины (L213) | `09e930b` | 1186 |
| T5 | сверка: eval-smoke, verify-report | коммит сверки | 1186 |

Из чего мера на `6be63e1`:

| Часть | Мера | Откуда |
|---|---|---|
| срез 0: стражи — `test_delivery_lessons_index.py` 175, `test_delivery_status_comments.py` 183; правки гейта — вне меры (`scripts/delivery_*`, `scripts/lint/`) | 358 | `51f5c74`, `b5c3ef0` |
| срез 1: код — `deploy/deploy.py` (+177 −13) | 164 | `45ad192` |
| срез 1: тесты — `test_deploy_canary.py` 635, `deploy_fakes.py` 8; хвосты прежних тестов 19: `test_deploy_up.py` 10, `test_deploy_verify.py` 4, `test_deploy_up_verify.py` 2, `test_deploy_history.py`, `test_delivery_debt.py` и `test_url_passwords.py` — по 1 | 662 | `86d52ac`, `45ad192` |
| **6в-4а на `6be63e1`** | **1184** | |
| тесты после окна порч (к `ee18ac6`): `test_deploy_canary.py` +2 — 637 строк, файл новый; `test_delivery_debt.py` +1 −1 | 2 | `09e930b` |
| **6в-4а на `09e930b`** | **1186** | |

План — срез 0 ≈495–525 по черновику стражей в 502 строки («ужать при открытии»): факт 358, стражи
таблицами. Срез 1 ≈280–365: факт 826 — код 164 при ≈75–95, тесты 662 при ≈205–270; тесты после
окна порч — ещё 2. Доля приёмки и правок по живому шагу — после вердикта третьей. Файлов — 13 при
пределе 50: код — `deploy/deploy.py`,
тесты — 12 файлов; вне меры — шесть файлов `scripts/delivery_*`, `scripts/lint/adapted.json` и
снимок длины. `deploy/deploy.py` — 2719 строк при снимке 2719 и потолке 3100 (`[exemption]`).

## CI по вершинам

Итоги — сообщения ведущей (`gh run view`) и журналы у неё; время джоб — по отметкам начала и
конца. Вершина прогона запроса — слияние вершины ветки с main (L288).

| Вершина | Прогон | Итог |
|---|---|---|
| `51f5c74` | 48074944700 | временный шаг проб П1–П3 в джобе `stack` до оракула — success; `tests` — 23 красных, только стражи среза 0; вывод шага — вне репозитория; шаг снят `ef03ad3`, `quality.yml` — побайтно как в main |
| `58bc07c` | 48266298305 | красный только image-scan: CVE-2026-136270 в libc6 и libc-bin (deb13u4); закрыт №85 (glibc deb13u6), влит `ff66acc` |
| `86d52ac` | 48273872691 | красный срез 1: 99 = 98 новых стражей канарейки и страж A122 на `test_deploy_canary.py:616`; правка — «a550» в `ALLOWED` стража A122 с причиной, в зелёном `45ad192` (решение ведущей 2026-12-09) |
| `ff66acc` | 48283419679 | зелёный (слово ведущей 2026-12-09T11:19Z) |
| `6be63e1` | 48292390050 | 11 из 11: 4785 тестов за 878,53 с; доли порч — «мутантов нет, судить нечего»; конец 11:48:31Z (слово ведущей 11:48Z). `stack` — success, 11:32:24Z → 11:39:49Z, 445 с; у main `ee18ac6` (48291259139) — 318 с, 11:25:44Z → 11:31:02Z: +127 с, но в прогонах main живого шага нет — он идёт только на запросе (`scripts/stack_oracle_up.py:385–386`). Прежний шаг живого подъёма — одной сводкой: «A401 A188 A194 A190 живой подъём: четыре up и пять verify — ок: …первый — копии нет, стек на наложении, api здоров, сверено строк: 9, красных: 0, verify — ок, дошли до api 3, снимок соседа с выката — пропало 0, новых 0; второй — Id 4 прежние, ревизия прежняя и в строке «выкат», копия 600 и PGDMP, verify — ок; третий — смена пароля роли сервиса: verify до up — красное окружение у api, db и worker, check — пары сходятся, отказ только у меток образов репетиции, Id db и api новые, Id redis, web и migrate прежние, прежним адресом — 28P01, verify — ок; четвёртый — разовый migrate: код 255, Id api прежний, ревизия ffffffffffff, копий 3, строка «отказ», журнал migrate — строка ошибки, verify — красная ревизия; значений файла сервера, прежней пары и имени соседа в выводе, истории и .deploy — 0»; итог оракула — «итог: шагов 50, красных 0» (11:39:44Z; у 6в-3б — 45: шаги оракула 6в-4а не трогает, новые пришли с main); шаг 6в-1 «Живые env-init, put-secret, last и отказы up (A182, A183, A187)» — 10 строк «— ок», «итог: шагов 10, красных 0». Строк «канарейка: пропуск» и «заглушк» в журнале джобы — 0 (поиск ведущей по всему журналу): шаг вывод `up` не печатает (выдержка ведущей 2026-12-09T13:07Z) |
| `5787b05` | 48321857619 | 11 из 11: 4786 тестов за 980,62 с — вершина сверки: тесты после окна порч `09e930b` и сверка одной выкладкой ведущей (14:16:27Z); `stack` — 14:16:37Z → 14:23:17Z, ≈400 с (на `6be63e1` — 445 с); доли порч пустые; `gates`, `frontend`, `delivery`, `image-scan` — зелёные (слово ведущей 2026-12-09T14:34Z) |
| `ead8da9` | 48328617460 | 11 из 11: 4788 тестов за 738,97 с (+2 — параметры O5 и O1, `eb9891f`) — вершина вердикта READY, выложена 14:49:32Z; `stack` — 14:50:00Z → 14:56:39Z, ≈399 с; доли порч пустые — «мутантов нет, судить нечего»; `gates`, `frontend`, `delivery`, `image-scan` — зелёные; READY в силе (слово ведущей 2026-12-09T15:05Z) |

## Ревью рисковых мест

- **Безопасность** — `secret` в диффе: имя `.secrets.baseline` в `KNOWN_ROOT_NAMES` стража уроков
  (`backend/tests/test_delivery_lessons_index.py`) — путь из указателя, не значение. Сама тема —
  токен бота у канарейки (`deploy/deploy.py`): `send_canary` строит адрес
  `…/bot<токен>/sendMessage`, `curl_settings` кладёт адрес, чат и текст настройками `curl -K -`
  через stdin (`CURL = ("curl", "-q", "-K", "-")`: `-q` первым доводом — чужой `.curlrc` не
  читается, проба П4б); `values_why` сверяет вид токена и чата целиком (`TOKEN_RE`, `CHAT_RE` —
  как `startup_checks.py:54`) до вызова; `answer_why` судит по коду `curl` и `"ok": true`, описание
  ответа и stderr `curl` не печатает; `stub_fits` пускает адрес заглушки только
  `http://127.0.0.1:<порт>` и только на репетиции (`STUB_ENV`, A550); запись
  `.deploy/canary.json` — `ctx.files.write`, 600, каноническая, без значений (`canary`,
  `own_record`, `canary_fits` — причина `isprintable()`).
  - Что может сломаться: токен в argv `curl` (виден в `ps` и журнале процесса); токен в выводе
    через описание отказа Telegram (401) или stderr `curl`; перевод строки или кавычка в значении
    дописывает свою строку настроек `curl`; `.curlrc` пользователя меняет адрес или вывод; адрес
    заглушки уводит токен с петли; запись канарейки шире 600, не своя или с подложной причиной
    печатает чужую строку в ход `verify`.
  - Закрыто тестами (`backend/tests/test_deploy_canary.py`):
    `test_a190_address_and_body_only_in_the_curl_settings_on_stdin` — argv без токена, чата и
    текста, `-q` первым; `test_a190_reason_in_words_by_the_answer_code` и
    `test_a190_reason_in_words_by_the_curl_code` — причины словами без описания и stderr, поиск
    токена, его части после «:» и метки (`leaks`, L276);
    `test_a190_value_not_of_its_form_is_not_sent` и `test_a190_missing_token_or_chat_is_not_sent`
    — `curl` не зовётся; `test_a550_stub_address_off_the_loop_is_refused_without_it`,
    `test_a550_rehearsal_stub_off_the_loop_via_up` и
    `test_a550_stub_address_without_rehearsal_is_not_read` — заглушка только на петле и на
    репетиции (L208, L209); `test_a549_record_600_canonical_without_values_temp_name_ignored`,
    `test_a549_record_not_of_its_form_is_said_not_read` и
    `test_a549_record_not_a_600_file_is_said_not_read` — запись строго. Страж A122 знает параметр
    «a550» с причиной (`backend/tests/test_url_passwords.py`).
  - Остаётся: настоящие бот и чат — первый выкат на сервер (разовые наблюдения 6в-5); живая
    заглушка на петле — 6в-4б.
- **Транзакция БД** — `commit` в диффе: только `git commit` во временном репозитории стража уроков
  (`test_delivery_lessons_index.py`, сквозной путь от настоящего диффа). Риска нет, потому что
  кода базы дифф не трогает: ни моделей, ни ревизий, ни запросов.
- **Производительность** — `json.loads`, `json.dumps`, `re.compile` в диффе: `answer_why` разбирает
  тело ответа `curl` (`json.loads`, ответ Telegram — одна запись), `own_record` — запись канарейки;
  регулярки уровня модуля (`TOKEN_RE`, `CHAT_RE`, `STUB_RE`, `STATUS_RE`) — раз при импорте;
  `json.dumps` — в тестах (подставные ответы, вызов функции гейта в подпроцессе). Время `up`
  растёт на вызов `curl`: предел `max-time = 10`, предел исполнителя `CURL_TIMEOUT` 15 с —
  первым срабатывает предел `curl` (код 28, «нет ответа за 10 с»,
  `test_a190_reason_in_words_by_the_curl_code`); на репетиции без адреса заглушки — пропуск без
  `curl` (A550). Риска нет, потому что путь сервиса не меняется: канарейка — в `deploy.py up` после
  сверки «ок», раз на выкат.
- **Цепочка гейтов** — `scripts/lint/` и `.pre-commit-config.yaml` в диффе: срез 0 правит тела
  канона гейта — `scripts/delivery_diff.py` (`archive_index_rows` берёт имена файлов корня целиком,
  `diff_paths` — пути `merge_base..HEAD` кроме `delivery/`, `applicable_lessons` — чистое
  сопоставление), `scripts/delivery_base.py` (`field_text`: комментарии и блоки кода срезаются,
  незакрытый — ошибка с номером строки), `delivery_limits.py`, `delivery_runtime.py`,
  `delivery_check.py`, `delivery_journals.py` — с записями `scripts/lint/adapted.json` по замку
  (CQG §5.5); снимок `scripts/lint/file_length_baseline.txt` — длина `deploy/deploy.py` 2719;
  `.pre-commit-config.yaml` — только строкой в стражах (имя корня из указателя).
  - Что может сломаться: гейт меняет вердикт старых поставок архива; поле STATUS читается из
    комментария или блока кода; гейт уроков молча теряет пути; замок канона краснеет на правке.
  - Закрыто: стражи `test_delivery_lessons_index.py`
    (`test_changed_path_brings_lessons_of_its_rows`,
    `test_gate_names_lessons_of_every_path_but_delivery`,
    `test_lesson_number_in_comment_is_not_cited`) и `test_delivery_status_comments.py`
    (`test_comment_is_neither_override_nor_waiver`,
    `test_comment_does_not_raise_runtime_paths_cap`,
    `test_archive_status_comment_does_not_hide_observation`,
    `test_refactor_word_in_comment_is_not_characterization`) — 41 из 41; вердикты гейта по 49
    STATUS архива до и после правки совпали построчно, кроме прямого ответа `field()`, который
    гейт не читает (`Problem` в `2026-11-20-ch1-03b-input-limits` — внутри комментария);
    незакрытых `<!--` и блоков кода в архиве 0; замок — с шестью записями `adapted.json` DEAD 0,
    без них DEAD 6 (проверка «рук» 2026-12-08), на вершине — доктор контура (ниже). «Разбор»
    `delivery/STACK-ACCEPTANCE.md` — три находки 6в-4 со строками «Для канона»: §2.2a и A.13,
    §2.2a и §3.4, §3.4 с §3.1b, §2.2a и §13.1.
- **Новый модуль** — три новых файла тестов: `test_delivery_lessons_index.py` (175 строк),
  `test_delivery_status_comments.py` (183) и `test_deploy_canary.py` (637); кода сервиса в них
  нет; без Docker и сети наружу; новых зависимостей нет; ruff, ruff format и mypy — хуками.

## Исполнение рисковых путей

- `deploy/**` (`runtime_paths`) — исполнением; дифф задевает `deploy/deploy.py`: канарейка в
  `cmd_up` после «стек поднят, сверка — ок» и до строки истории (A187), строка по записи в
  `cmd_verify` (A549), общий строгий читатель записей `.deploy/` (`own_record`):
  - тест — pytest без Docker и сети: `test_deploy_canary.py` — 100 случаев на подставном `curl`
    (`deploy_fakes.py`); `test_deploy_*` — 885 из 885 на `e01b77d` (2026-12-09, T2в), 883 из 883
    в копии `09e930b` без трёх тестов с `git check-ignore` (контроль окна порч); строки
    изменённого кода исполнены — покрытие изменённого на вершине (ниже).
  - CI, прежний шаг живого подъёма джобы `stack` (`scripts/stack_oracle_up.py` от root, `sudo -n`,
    только на запросе), прогон 48292390050 на `6be63e1`: четыре `up --rehearsal` и пять
    `verify --rehearsal` — «ок» одной сводкой; «значений файла сервера, прежней пары и имени
    соседа в выводе, истории и .deploy — 0» (A183); итог оракула — «итог: шагов 50, красных 0»
    (11:39:44Z). Строк канарейки в журнале нет: шаг вывод `up` не печатает, а судит свои строки
    (поиск ведущей: «канарейка: пропуск» и «заглушк» — 0). Что `up --rehearsal` без адреса
    заглушки канарейку пропускает и `curl` не зовёт, журнал не показывает — это держит тест
    `test_a550_rehearsal_without_the_stub_skips_without_curl`; строки канарейки живьём — живой
    шаг 6в-4б (заглушка на петле).
  - на сервере `up` и `verify` до конца 6в не запускаются; настоящая отправка — 6в-5.

  Отметки прогонов: CI `6be63e1` at=2026-12-09T11:39:44Z (итог оракула); покрытие на `6be63e1`
  at=2026-12-09T13:40:31Z; на `09e930b` — `test_deploy_canary.py` и `test_delivery_debt.py`
  at=2026-12-09T14:00:10Z, порчи C6, C2, C15 at=2026-12-09T14:00:52Z, покрытие
  at=2026-12-09T14:01:03Z.
- Покрытие изменённого — L278. Замер против `ee18ac6` на `6be63e1`, из `backend/` рабочей копии,
  в окне ведущей (2026-12-09T13:40:20Z–13:40:31Z, тестов 481 из 481): `coverage run` со своим
  rcfile — `branch = true`, источники `deploy/` и `scripts/` абсолютными путями (L216), `patch =
  subprocess`: стражи гейта зовут `scripts/` отдельным процессом. Копии `delivery_*.py` во
  временных репозиториях сквозного стража сведены к `scripts/` (`[paths]`, несведённых копий 0).
  Изменённые операторы — операторы coverage на строках `git diff -U0 ee18ac6 HEAD` своего файла,
  ветви — с началом на этих строках. Тесты — 11 файлов: `test_deploy_canary.py`,
  `test_deploy_up.py`, `test_deploy_verify.py`, `test_deploy_up_verify.py`,
  `test_deploy_history.py`, `test_deploy_raise.py`, `test_deploy_stack.py`,
  `test_url_passwords.py`, `test_delivery_debt.py`, `test_delivery_lessons_index.py`,
  `test_delivery_status_comments.py`.

  | Файл | Изменённых операторов / покрыто | Ветвей / исполнено |
  |---|---|---|
  | `deploy/deploy.py` | 101 / 100 | 32 / 31 |
  | `scripts/delivery_base.py` | 15 / 15 | 6 / 6 |
  | `scripts/delivery_check.py` | 4 / 4 | 2 / 2 |
  | `scripts/delivery_diff.py` | 4 / 4 | 2 / 2 |
  | `scripts/delivery_journals.py` | 2 / 2 | 0 / 0 |
  | `scripts/delivery_limits.py` | 7 / 7 | 2 / 2 |
  | `scripts/delivery_runtime.py` | 1 / 1 | 0 / 0 |
  | **Всего** | **134 / 133** | **44 / 43** |

  На `6be63e1` не покрыта строка `deploy/deploy.py:2111` — «ответ без кода» (`curl` вернул 0, а
  строки с кодом ответа нет) — и ветвь 2110→2111: теста на этот случай не было. Правка (б) в
  `09e930b` (слово ведущей 2026-12-09T13:47Z): случай `no-status-line` в
  `test_a190_other_curl_failures_are_not_delivered` утверждает только «не доставлено — …» —
  формулировку «ответ без кода» подписанный перечень причин A190 не называет. Повтор на `09e930b`
  в окне ведущей (2026-12-09T14:00:52Z–14:01:03Z, тот же набор, тестов 482 из 482):
  `deploy/deploy.py` — 101 / 101, ветвей 32 / 32; всего — 134 / 134 и 44 / 44. Порча строки 2111
  (`return None`) убита этим случаем (C15, ниже).

## Shape oracles
- [x] PASS — ruff, ruff format и mypy strict — хуки каждого коммита; строки до 100 знаков; на
      `09e930b`, 2026-12-09T14:11:07Z–14:11:35Z (по «можно» ведущей, нагрузка на старте 1,97):
      стадия commit по всем файлам — прошло 31, пропущен 1 (тексты контура — файлов нет), упало 0;
      `--hook-stage pre-push` — 5 из 5; доктор контура окружением джобы `gates` — `AUTO 44 · WEAK
      15 · ABSENT 0 · TOOL 3 · SKIP 14 · DEAD 0`; гейт поставки (`delivery_check.py --require-ci
      --diff-base ee18ac6`, 14:04:47Z) — 0 ошибок, 3 предупреждения: нет verify-report и его
      блоков §12.5 и §12.6 — их даёт коммит сверки; `files=13 net_loc=1186 (+1238/-52)`; скан
      черновиков против `ee18ac6` — 52, новых 0 (Product oracles, A23). На `6be63e1` (13:06:07Z)
      — те же 0 ошибок и 3 предупреждения, `net_loc=1184`.
- [x] PASS — уроки §2.2a функцией гейта по фактическому диффу (L342): `diff_paths` против
      `ee18ac6` — путей 21, уроков 41: L2, L6, L12, L77, L79, L80, L94, L102, L103, L122, L146,
      L174, L177, L183, L185, L208, L209, L210, L211, L213, L218, L219, L220, L221, L238, L256,
      L257, L258, L261, L272, L273, L276, L312, L313, L314, L341, L342, L343, L344, L347, L355;
      гейт предупреждения §2.2a не даёт — все упомянуты; не о теме, сверено на приёмке: L146,
      L211, L238, L313 (tasks, T5). `09e930b` новых путей не добавил.
- [x] PASS — длина `deploy/deploy.py` — 2719 при снимке 2719 `[exemption]` и потолке 3100 (слово
      владельца 2026-12-07T11:41:10Z; лимит — снимок + 50); длины тестов — до 1000:
      `test_deploy_canary.py` — 637, `deploy_fakes.py` — 771, `test_delivery_status_comments.py`
      — 183, `test_delivery_lessons_index.py` — 175.

## Behavior oracles
- [x] PASS — весь набор: CI 48292390050 на `6be63e1` — 11 из 11, тестов 4785. После `6be63e1` —
      `09e930b` (тесты: утверждение в `failed_up`, случай `no-status-line`, `-B` у стража длины) и
      коммит сверки (документы): весь набор — CI после выкладки ведущей; на машине на `09e930b` —
      `test_deploy_canary.py` и `test_delivery_debt.py` 102 из 102 (рабочая копия), в копии
      `test_deploy_*` 883 из 883 (контроль окна порч) и набор покрытия 482 из 482.
- [x] PASS — красное → зелёное у каждой пары (L199): срез 0 — 23 из 41 (`51f5c74`, на коде
      `8440510`), после правки — 41 из 41 (`b5c3ef0`); срез 1 — 98 из 99 (`86d52ac`; 99-й — страж
      A122, CI 48273872691), после кода — `test_deploy_*` 882 из 882 (`45ad192`). Утверждения
      `09e930b` — без правки кода, зелёные сразу; нужны — по порче (L48): C6 и C15 (ниже).
- [x] PASS — порчи плана («Ручные порчи»: четыре §2.2a гейта уроков и четырнадцать пунктов
      канарейки, пункт с «или» — двумя вариантами) на месте в копии `git archive` вершины (L347),
      без байткода (L213: `__pycache__` копии снимался перед контролем и после каждой порчи), суд
      без `-x` (убита — код 1, строка своей причины в строках FAILED, чужих исключений нет), с
      контролем до и после серии и замером нагрузки перед каждой порчей. Окно ведущей на `6be63e1`
      2026-12-09T13:40:31Z–13:44:06Z, нагрузка на старте 2,33, пик 5,02: убиты 20 из 22 своей
      причиной — G1–G4 набором гейта, C1, C3–C5b и C7a–C14 набором канарейки; C2 — как есть
      (ниже); C6 жива и набором канарейки, и широким — закрыта правкой (а) в `09e930b`. Окно на
      `09e930b` 2026-12-09T14:00:10Z–14:00:52Z, нагрузка на старте 3,64, пик 3,5: C6 убита своей
      причиной, новая C15 (строка 2111) — тоже, C2 — как в первом окне. Итог — 23 из 23.

  | Серия | Порч | Красных |
  |---|---|---|
  | §2.2a гейта уроков: токен без «/» отбрасывается или сверяется префиксом, пути — после фильтра мер, `delivery/` не снимается (G1–G4); набор гейта — 43 теста | 4 | 4 |
  | канарейка: токен в argv, `curl` без `-q`, удача по 200 без ok, иной код `curl` или ответа — «доставлено», описание ответа или stderr `curl` в выводе, повтор при отказе, канарейка до сверки или после строки истории, заглушка вне репетиции или не на петле, репетиция без заглушки шлёт, запись 644, запись прежнего выката без пометки, сверка записи только по SHA или по исходу, строка по записи внутри `up` (C1–C14, 18 вариантов); набор `test_deploy_*` — 882 теста | 18 | 18: C2 — как есть, C6 — после (а) |
  | после `09e930b`: вывод `curl` без строки кода — «доставлено» (C15, строка 2111) | 1 | 1 |
  | **Всего** | **23** | **23** |

  Контроль до и после серии на `6be63e1`: `test_deploy_*` — 882 из 882 (три теста с `git
  check-ignore` в копии без `.git` не идут, L279), набор гейта — 43 из 43; на `09e930b` —
  `test_deploy_*` 883 из 883 до и после (882 и случай `no-status-line`). Файлы вернулись побайтно
  в обоих окнах. Байткод: в первом окне набор гейта оставлял в копии `scripts/__pycache__` после
  каждого прогона (контроль до серии, G1–G4, контроль после — по одному каталогу, снят), набор
  канарейки — нет; причина — `-I` без `-B` у подпроцесса стража длины (проба второй
  проверяющей), правка (в) в `09e930b`. Во втором окне `__pycache__` копии — 0 на всём ходу, и
  после `test_delivery_debt.py` тоже; рабочая копия — 24 каталога до и после, новых `.pyc` — 0.

### Равнозначные и выжившие порчи
- C2 (`curl` без `-q`): код 1, 90 красных; своя строка подставного — «FAILED
  tests/test_deploy_canary.py::test_a190_helper_delivers_values_of_their_form - AssertionError:
  команда без записи: curl -K -» (`answer_key` подставного ловит `curl` без `-q` первым). Суд
  сценария дал «не засчитана»: среди красных — IndexError в
  `test_a190_canary_record_not_written_does_not_stop_up` (`lines(ctx)[-1]` на пустой истории
  после оборванного `up`) — следствие той же причины. Засчитана как есть (решение ведущей
  2026-12-09T13:49Z). Повтор на `09e930b`: код 1, 91 красный (90 и `no-status-line`), та же
  строка подставного.
- C6 (второй `curl`, если первый не доставил; спека — «Предел — 10 с; одна попытка»,
  `spec.md:64`): жива своим набором (882) и широким (1055 — `test_deploy_*` и шесть файлов, что
  грузят скрипт выката): тесты отказа не считали вызовы `curl`. Правка (а) в `09e930b` —
  `failed_up` утверждает один вызов. Повтор на `09e930b`: убита своей причиной — 19 красных
  `test_a190_*` с `assert (0, 1, 2) == (0, 1, 1)`.
- Равнозначных нет.

## Product oracles
- [x] PASS — A23: сканер трёх групп шаблонов `scan_diff.py` — стоп-лист, «пояс машины» и
      список фронта — против `ee18ac6` на `09e930b` (2026-12-09T14:05:01Z, свой прогон):
      добавленных строк 4387, строк сообщений 235, коммитов 16, совпадений 52 — новых 0: три —
      подписанная копия `ch1-06c-spec.md` побайтно (адрес ssh GitHub в строке A187 и слова правила
      A23 в строке A23), одно — адрес автора временного репозитория стража
      (`test_delivery_lessons_index.py:89`, домен `.invalid`), 48 — строки автора 16 коммитов; даты
      коммитов — только `+0000`. На `6be63e1` (13:05Z) — 49 совпадений, новых 0; на вершине сверки
      — повтор. Слова совпадений в этом отчёте — пересказом: он сам идёт в скан.
- [x] PASS — eval-smoke — `eval-smoke.md` (T5): строки A187 (шестая), A190 (третья), A549, A550,
      значения (A183) и гейт — тестами срезов 0–1 и строками прежнего шага живого подъёма прогона
      48292390050; строки срезов 2–3 и живьём — в «К 6в-4б».

## Spec coverage gaps

| Пример | Чем закрыт в 6в-4а | Что — в 6в-4б или позже |
|---|---|---|
| A187, шестая строка — порядок «`verify` → канарейка → строка истории» | `test_a187_canary_after_verify_and_before_the_history_line`, `test_a187_red_verify_sends_no_canary` | — |
| A190, третья (с правкой) — одно сообщение, настройки через stdin, удача по `"ok": true` | тесты A190 (девять функций, ниже по файлу) | заглушка на петле живьём — 6в-4б; сервер — 6в-5 |
| A549 — строка отдельного `verify` по записи | тесты A549 (десять функций) | репетиция — 6в-4б |
| A550 — заглушка только на репетиции и на петле | тесты A550 (пять функций); в CI — пропуск в `up --rehearsal` прежнего шага | заглушка на репетиции — 6в-4б |
| A183 — значений файла сервера нет в выводе и записях | `leaks` в тестах канарейки; поиск значений прежнего шага живого подъёма | живой шаг 6в-4 — 6в-4б |
| Гейт — уроки файлов корня, STATUS без комментариев и блоков кода | стражи среза 0 — 41 | — |
| A195, первая строка; A196; A546–A548 — `--logs`, `--journal`, подавление journald, строка о хранилище | тестов нет | срезы 2–3 и живой шаг — 6в-4б |

Тестов A195, A196 и A546–A548 в 6в-4а нет: гейт засчитывает ссылку на пример и по eval-smoke
(`scripts/delivery_evidence.py:278`), и её дают строки раздела «К 6в-4б» — это ссылка, а не
проверка (решение 2026-12-09T10:41Z).

Без примера спеки — 44 утверждения: дайджест ниже; большая часть — стражи среза 0 (правки гейта
сверх ТЗ, примеров спеки у них нет).

## Дайджест утверждений

Против merge-base `ee18ac6` на `09e930b` (2026-12-09T14:07:14Z, `assert_digest.sh`): новых и
изменённых утверждений — 119, без примера спеки — 44, как на `6be63e1`; `09e930b` сменил одну
строку — утверждение `failed_up` (один вызов `curl`). Вывод скрипта:

## Assertion digest (ревью ожиданий, не кода)

База: `ee18ac6` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **119**, из них без ссылки на пример спеки:
**44**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert lessons(TABLE, changed) == expected
-	assert "L188" in lessons(INDEX.read_text(encoding="utf-8"), "docker-compose.prod.yml")
-	assert set(names) >= KNOWN_ROOT_NAMES
-	assert all(expected.values()), expected
-	assert missing == {path: [] for path in expected}
-	assert only_delivery
-	assert sorted(only_delivery & set(named)) == []
-	assert measures, out
-	assert files + excluded == len(paths), out
-	assert excluded >= len(CONTOUR_ROOT_NAMES) + len(FILTERED_PATHS) + 1, out
-	assert lesson in named, out
-	assert done.returncode == 0, done.stderr
-	assert [limit, heads(parsed), caught] == verdict
-	assert answer(RUNTIME_CALL, status) == cap
-	assert heads(answer(OBSERVE_CALL, [str(tmp_path), SLUG])) == [expected]
-	assert answer(JOURNALS_CALL, [status, str(tmp_path)]) is caught
-	assert isinstance(data, bytes), "настройки curl — байтами в stdin процесса"
-	assert all(found), "строка настроек curl не того вида"
-	assert stat.S_IMODE(canary_file(ctx).stat().st_mode) == 0o600
-	assert raw == canon(found)
-	assert set(found) == {"delivered", "sha", "time", "why"}
-	assert (code, len(found), len(curls(ctx))) == (0, 1, 1)
-	assert lines(ctx)[-1]["outcome"] == "выкат"
-	assert leaks(ctx, log) == []
A187	assert (code, len(at)) == (0, 1)
A187	assert ctx.runner.seen[at[0] - done] == before
A187	assert [(r["outcome"], r["sha"]) for r in lines(ctx)] == [("выкат", OLD), ("выкат", rec.SHA)]
A187	assert found[-3:] == [END, DELIVERED, "итог: ок"]
A187	assert found.index(COUNTED) < found.index(END)
A187	assert (code, curls(ctx), canary_rows(log)) == (1, [], [])
A187	assert not canary_file(ctx).exists()
A190	assert (code, len(at)) == (0, 1)
A190	assert argv == CURL
A190	assert [word for word in (TOKEN, TAIL, CHAT, "выкат") if word in shown] == []
A190	assert url_of(ctx, at[0]) == [TELEGRAM]
A190	assert {("data-urlencode", f"chat_id={CHAT}"), ("data-urlencode", f"text={TEXT}")} <= set(pairs)
A190	assert any(n.startswith("data") and v == "disable_notification=true" for n, v in pairs)
A190	assert ("max-time", "10") in pairs
A190	assert [n for n, v in pairs if n == "write-out" and "%{http_code}" in v] == ["write-out"]
A190	assert b"parse_mode" not in data
A190	assert not {"verbose", "trace", "trace-ascii"} & {name for name, _value in pairs}
A190	assert ctx.runner.timeouts[at[0]] > 10
A190	assert line == f"{NOT_DELIVERED}ответ 200 без ok"
A190	assert (record(ctx)["delivered"], record(ctx)["why"]) == (False, "ответ 200 без ok")
A190	assert line == f"{NOT_DELIVERED}{why}"
A190	assert (record(ctx)["delivered"], record(ctx)["why"]) == (False, why)
A190	assert line == f"{NOT_DELIVERED}{why}"
A190	assert line.startswith(NOT_DELIVERED) and line.endswith(said)
A190	assert (code, lines(ctx)[-1]["outcome"]) == (0, "выкат")
A190	assert [row for row in canary_rows(log) if row.startswith(DELIVERED)] != []
A190	assert tool.canary(bare, rec.SHA, VALUES, False) == DELIVERED
A190	assert len(curls(bare)) == 1
A190	assert (found["sha"], found["delivered"], found["why"]) == (rec.SHA, True, None)
A190	assert (tool.canary(bare, rec.SHA, values, False), curls(bare)) == (MISSING, [])
A190	assert (line, curls(bare)) == (UNFIT, [])
A190	assert (found["delivered"], found["why"]) == (False, UNFIT.removeprefix(NOT_DELIVERED))
A190	assert [word for word in (TOKEN, TAIL, CHAT) if word in raw] == []
A549	assert up(ctx, *GOOD)[0] == 0
A549	assert (found["sha"], found["delivered"], found["why"]) == (rec.SHA, True, None)
A549	assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", found["time"])
A549	assert [word for word in (TOKEN, TAIL, CHAT) if word in raw] == []
A549	assert [path.parent for path in temp] == [ctx.paths.deploy_dir]
A549	assert subprocess.run(argv, capture_output=True, check=False).returncode == 0
-	assert (code, canary_rows(log)) == (0, [DELIVERED])
-	assert rows(log)[-3:] == [END, DELIVERED, "итог: ок"]
-	assert record(ctx)["sha"] == rec.SHA
A549	assert (code, found[-2:]) == (0, [NO_RECORD, "итог: ок"])
A549	assert found.index(COUNTED) < found.index(NO_RECORD)
A549	assert (code, rows(log)[-2:]) == (0, [line, "итог: ок"])
A549	assert (code, rows(log)[-2:]) == (0, [PRIOR, "итог: ок"])
A549	assert (code, rows(log)[-2:]) == (0, [CURRENT, "итог: ок"])
A549	assert (code, found[-1], COUNTED in found) == (0, "итог: ок", True)
A549	assert found[-2].startswith(NOT_READ)
A549	assert (code, found[-1]) == (0, "итог: ок")
A549	assert found[-2].startswith(NOT_READ)
A549	assert "права шире 600" in found[-2]
A549	assert (code, found[-2]) == (1, CURRENT)
A549	assert found[-1] == "итог: отказ — сверка красная: здоровье — нужен `up` или разбор"
A549	assert found.index("сверено строк: 9, красных: 1") < found.index(CURRENT)
A549	assert up(ctx, *GOOD)[0] == 0
A549	assert up(ctx, *GOOD)[0] == 1
A549	assert found == [("выкат", rec.SHA), ("отказ", rec.SHA)]
A549	assert len(curls(ctx)) == 1 and record(ctx) == first
A549	assert line in rows(log)
A550	assert (code, len(at), canary_rows(log)) == (0, 1, [DELIVERED])
A550	assert url_of(ci, at[0]) == [f"{STUB}/bot{TOKEN}/sendMessage"]
A550	assert (code, len(at), canary_rows(log)) == (0, 1, [DELIVERED])
A550	assert url_of(ctx, at[0]) == [TELEGRAM]
A550	assert (code, curls(ci), canary_rows(log)) == (0, [], [SKIP])
A550	assert lines(ci)[-1]["outcome"] == "выкат"
A550	assert (code, curls(ci), canary_rows(log)) == (0, [], [OFF_LOOP])
A550	assert "a550-mark" not in everywhere(ci, log)
A550	assert (tool.canary(bare, rec.SHA, VALUES, True), curls(bare)) == (OFF_LOOP, [])
A550	assert address.strip() not in canary_file(bare).read_text(encoding="utf-8")
-	assert rows(log)[-3:] == UP_TAIL
-	assert found[-3:] == UP_TAIL
-	assert found[-3:] == UP_TAIL
A190	assert found[-3:] == UP_TAIL
-	assert rows(log)[-3:] == UP_TAIL
-	assert found[-3:] == UP_TAIL
A187	assert found[-3:] == UP_TAIL
-	assert (code, rows(log)[-3:]) == (0, UP_TAIL)
-	assert (code, "образы: ок" in found[at:], found[-3:]) == (0, True, [END, SKIPPED, "итог: ок"])
-	assert (code, rows(log)[-3:]) == (0, UP_TAIL)
A190	assert rows(log) == ["verify: начало", *GREEN, NO_RECORD, "итог: ок"]
-	assert found[-3:] == red_end(topic)
A190	assert rows(log)[-3:] == red_end(*topics)
A190	assert found[-3:] == red_end("здоровье", "режим")
A190	assert found[-3:] == red_end("здоровье", "migrate", "режим")
A190	assert rows(log)[-3:] == red_end("образы")
A190	assert rows(log)[-3:] == red_end("ревизия")
-	assert found[-3:] == red_end("окружение")
-	assert (code, rows(log)) == (0, ["verify: начало", *shown, NO_RECORD, "итог: ок"])
-	assert (code, rows(log)) == (0, ["verify: начало", *GREEN, NO_RECORD, "итог: ок"])
-	assert (code, rows(log)) == (0, ["verify: начало", *GREEN, NO_RECORD, "итог: ок"])
-	assert rows(log)[-3:] == red_end("порты")
-	assert rows(log)[-3:] == red_end("сосед")
-	assert rows(log)[-3:] == red_end("сосед")
-	assert rows(log)[-3:] == red_end("сосед")
```

Примеры спеки (`delivery/active/spec.md`): A187 A190 A195 A196 A546 A547 A548 A549 A550.

Привязаны к примерам: **A187 A190 A549 A550**. Остальные 44 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 44

Подпись владельца под 44 утверждениями без примера —
`asserts_reviewed_by: human:owner at=2026-12-09T19:46:51Z`, коммит ведущей `f8e50e2` (слово
владельца 2026-12-09T19:46:51Z); дайджест на `ead8da9` — тот же: 119, без примера 44 (раздел показа
владельцу — по файлам и строкам).

## Сверка с ТЗ (п. 12)

- **Исполняет 6в-4а:** канал тревог проверяется первым выкатом — канарейка готова в `up`, живьём —
  6в-5; токен — не в аргументах и не в выводе (A190, A183).
- **Сверх ТЗ в 6в-4а:** строка канарейки в `verify` по записи и о записи прежнего выката (A549);
  пропуск на репетиции без адреса заглушки (A550); правки гейта — уроки §2.2a по файлам корня,
  STATUS без HTML-комментариев и блоков кода во всех проверках; имя сервиса в тексте канарейки —
  подписано владельцем 2026-12-08.
- **В 6в-4б:** секреты в журналах после выката (`verify --logs`, A195, первая строка), журнал
  переживает пересоздание контейнера (`verify --journal`, A196), A546–A548, живой шаг 6в-4.
- **Меньше ТЗ нет:** A187 (шестая строка) и A190 (третья) — здесь целиком; A195 (первая) и A196 —
  в 6в-4б по разрезу плана, подпись — на обе сдачи.

## Пробы третьей проверяющей

Подготовка:
- красный среза 0 `51f5c74` принят на вершине `65b4fb4` (2026-12-09T08:47Z): 23 из 41 стражей
  красные, каждый — `AssertionError` своего дефекта; зелёный «рук» на копии — 41 из 41. Замечания:
  [Н1] — стражи `[status]` и `[plan]` номера урока в комментарии падали на красном по дефекту 1,
  своя причина — на порчах M9–M11 зелёного; [Н2] — номер урока в комментарии tasks стражами не
  задан (одно выражение `field_text` для plan, tasks и STATUS) — закрыта строкой decisions
  2026-12-09T08:49Z;
- чтение вершины сверки `5787b05` (2026-12-09T14:17Z–14:26Z): правки гейта `scripts/delivery_*`,
  канарейка и строка `verify` в `deploy/deploy.py`, тесты, отчёт, decisions 2026-12-09.

Свои прогоны на вершине сверки `5787b05` — «можно» ведущей 2026-12-09T14:26:55Z, окно
14:27:13Z–14:32:57Z, один поток, нагрузка 2,8–4,3. Клон `--no-local` из основной папки, свои
Postgres 5483 и Redis 6483 (порты только на 127.0.0.1); порчи — на копии `git archive` вершины с
`PYTHONPATH` на её `src`, суд без `-x`; байткод копии снимался перед контролем, после контроля и
после каждой порчи (подпроцессы оставляли по 10 каталогов `__pycache__` за прогон), после серий — 0;
файлы копии после серий — побайтно как на вершине:
- гейт против `ee18ac6` — `files=13 net_loc=1186 (+1238/-52)`, ошибок 0, предупреждение одно —
  `asserts_reviewed_by` deferred; хуки коммита — 31 Passed, 1 Skipped (тексты контура, файлов
  нет), pre-push — 5 Passed; доктор контура окружением джобы `gates` в клоне без хуков — AUTO 42 ·
  WEAK 15 · ABSENT 0 · TOOL 3 · SKIP 16 · DEAD 0, код 0: WEAK — прежние 9 и шесть намеренных
  адаптаций `scripts/delivery_*` этой поставки, у каждой причина в `adapted.json`;
- тесты с `-W error` — 23 файла: `test_deploy_*` (19), `test_delivery_*` (3) и
  `test_url_passwords.py` — 932 из 932; двойной прогон 11 изменённых файлов тестов в одном
  процессе, стражи исполнения выключены, — коды 0 и 0;
- покрытие изменённого — способом отчёта (rcfile: ветви, `deploy/` и `scripts/`, `patch =
  subprocess`, копии временных репозиториев сведены к `scripts/`), те же 11 файлов, 482 из 482:
  `deploy/deploy.py` — операторов 101 из 101, ветвей 32 из 32; `scripts/delivery_*` — 33 из 33 и
  12 из 12; всего 134 из 134 и 44 из 44, как в отчёте;
- дайджест утверждений против `ee18ac6` — 119, без примера 44; раздел отчёта совпадает со своим
  прогоном построчно;
- A23 против `ee18ac6`: файлов 33, добавленных строк 4915, строк сообщений 323 — совпадений 0, даты
  только `+0000`; своя сверка добавленных строк и сообщений на слова внутреннего учёта и цитаты
  согласований — 0; `scan_diff` — 55 совпадений, новых 0: 51 — строки автора 17 коммитов (имя
  дважды и почта), три — подписанная копия `ch1-06c-spec.md` (строки A187 и A23), одно — адрес
  `.invalid` автора временного репозитория стража;
- порчи — `spoil_gated.py --nox`, таблица порч третьей (вне репозитория); контроль — 924 из 924:
  набор гейта (41) и `test_deploy_*` (883 — без трёх тестов `git check-ignore`, они идут кругом в
  клоне):
  - [Н1] закрыта: M9 (plan, tasks и STATUS — сырым текстом) роняет ровно
    `test_lesson_number_in_comment_is_not_cited[status]` и `[plan]`, M10 (сырой — только STATUS) —
    только `[status]`, M11 (сырой — только план) — только `[plan]`; других падений нет;
  - повтор «рук»: C2 — 91 красный, своя строка подставного «команда без записи: curl -K -» (и
    одним тестом `test_a190_helper_delivers_values_of_their_form`); C6 — 19 красных `test_a190_*`
    с `(0, 1, 2) == (0, 1, 1)`; C15 — только `no-status-line`; как в отчёте;
  - свои: O2 (`TOKEN_RE.match`), O3 (`CHAT_RE.match`) и O4 (`STUB_RE.match`) убиты стражами вида
    значений и адреса заглушки; O6 (предел исполнителя — иной причиной) — случаем `runner-limit`;
  - живы две — O1 и O5, своим набором (883) и широким (1045: `test_deploy_*` и шесть файлов, что
    грузят скрипт выката; в копии без `.git` падают 7 тестов с `git ls-files` — те же 7 и без
    порчи):
    - O5 — `done.out.partition("\n")` вместо `rpartition` в `answer_why`: страница прокси в
      несколько строк даёт «не доставлено — ответ без кода» вместо «ответ 200 без ok». Проба на
      вершине: страница из трёх строк и код 200 — «ответ 200 без ok», при порче — «ответ без кода»
      (с кодом 407 — так же). Параметр `proxy-page` — страница в одну строку, порчу не видит;
    - O1 — `except ValueError` без `RecursionError` в `answer_why`: тело `"[" * 100_000` код
      вершины ловит — «ответ 200 без ok» (проба); при порче исключение уходит из `up` после
      сверки «ок», до строки истории. Вход искусственный — Telegram так не отвечает, — но порча —
      правдоподобный рефакторинг, а код ловит намеренно (решение ведущей 2026-12-09T14:35Z);
- весь набор локально не гоняла — его гоняет CI запроса на вершине; числа — у ведущей.

Перепроверка на `eb9891f` — «можно» ведущей 2026-12-09T14:42:40Z, окно 14:43:14Z–14:43:54Z, один
поток, нагрузка 4,0–4,2, свои Postgres 5483 и Redis 6483 на 127.0.0.1; клон перемотан на вершину,
новая копия `git archive`:
- после вердикта `f1a0115` — только `eb9891f`: `test_deploy_canary.py` (+4/−1), параметры
  `proxy-page-lines` и `deep-nesting` в `test_a190_delivered_only_with_ok_true`; `deploy/` и
  `scripts/` не тронуты;
- `test_deploy_canary.py` с `-W error` — 102 из 102; двойной прогон в одном процессе — коды 0 и 0;
- порчи, контроль — 926 из 926: O1 — красный ровно один, `[deep-nesting]` — `up` с кодом 1, строки
  канарейки в ходе нет (`(1, 0, 1) == (0, 1, 1)`: код, строки канарейки, вызовы `curl`); O5 —
  ровно один, `[proxy-page-lines]` — «ответ без кода» вместо «ответ 200 без ok». Обе убиты своей
  причиной; байткод копии после серии — 0, файл копии — побайтно как на вершине;
- гейт против `ee18ac6` — `files=13 net_loc=1189 (+1241/-52)`, ошибок 0, предупреждение одно —
  `asserts_reviewed_by` deferred; дайджест — 119, без примера 44, как на `5787b05`; A23 по новому
  коммиту — 0; своя сверка слов — 0; `scan_diff` — 3 совпадения, строки автора одного коммита.

## Verdict
<!-- Вердикт — третья проверяющая: одна строка `[x]`. -->
- [x] READY FOR HANDOFF
- [ ] NEED CONVERGE (new tasks)
- [ ] BLOCKED

Вердикт третьей проверяющей 2026-12-09T14:46:34Z на `eb9891f`: код среза 0 (`b5c3ef0`, `58bc07c`)
и среза 1 (`45ad192`, `50e4d7a`) верен — свои прогоны выше зелёные, покрытие изменённого полное,
[Н1] закрыта порчами M9–M11, [Н2] — строкой decisions 2026-12-09T08:49Z. Сходимость: вердикт NEED
CONVERGE `f1a0115` (2026-12-09T14:36:12Z на `5787b05`) — [Н3] O5 (`partition` вместо `rpartition`
в `answer_why`) и [Н4] O1 (`except` без `RecursionError`), только тесты (решение ведущей
2026-12-09T14:35Z; дыра «проверка зелёная, а сбой есть» — правка в этой поставке, слово владельца
2026-11-25T12:39:26Z); тесты «рук» `eb9891f` — обе порчи убиты своей причиной. Меньше ТЗ нет:
A195 (первая строка), A196 и A546–A548 — 6в-4б по разрезу плана, подпись — на обе сдачи.

Остаётся:
- подпись владельца под 44 утверждениями без примера — поле `asserts_reviewed_by`, через ведущую;
- CI на вершине — зелёный до сдачи, числа — ведущая; красный снимает этот вердикт;
- сдача — исполнитель; чистый клон — ведущая; публикация — словом владельца, через ведущую;
  порядок ведущей — 6в-4 сливается после Ч3.2в.

**Убрано проверяющей (CONSTITUTION, п. 10):** стеков не поднимала; свои контейнеры `rc6-pg` и
`rc6-redis` (порты только на 127.0.0.1) сняты с `-v` в 14:33:39Z и после перепроверки в 14:44:12Z,
замки баз клона и обеих копий в `$TMPDIR` — тоже. Клон и две копии `git archive` вершин — до
забора вердикта, затем сниму.

## Остаётся из Verdict — закрыто после вердикта (исполнитель)

- подпись владельца под 44 утверждениями без примера — коммит ведущей `f8e50e2`:
  `asserts_reviewed_by: human:owner at=2026-12-09T19:46:51Z`, слово владельца 2026-12-09T19:46:51Z —
  «Подписываю утверждения 6в-4а и публикацию»;
- CI на вершине вердикта `ead8da9` — 48328617460: 11 из 11, тестов 4788 — READY в силе (числа
  ведущей 2026-12-09T15:05Z, строка в «CI по вершинам»); вливания main при сдаче нет — main
  `ee18ac6`, как на `e01b77d`;
- сухой прогон сдачи, повтор A23, метрики и уборка — разделы ниже; чистый клон — ведущая;
  публикация — словом владельца 2026-12-09T19:46:51Z, через ведущую; слияние — после Ч3.2в (порядок
  ведущей); срезы 2–3 — 6в-4б.

## Сухой прогон сдачи — исполнитель

Сценарий сдачи — по образцу 6в-3б, скриптами по точным якорям: правки STATUS, tasks и отчёта;
перенос `delivery/active/*` в архив пофайлово (`git mv`, 11 файлов, `.gitkeep` на месте); снимок
секретов — `secrets_baseline.py move`: записей под `delivery/active` нет — снимок не тронут; строки
уроков L371–L373 — с проверкой номеров (в main на миг сдачи последний — L370, своих в файле нет;
L371–L373 — номера ведущей) и ячеек таблицы, номеров чужих уроков в тексте и путей `delivery/` в
ячейке путей нет; строки своего текста — не длиннее 100 знаков. Прогон сценария — временной веткой в
своей копии поверх подписи ведущей `f8e50e2`, 2026-12-09T19:55–19:57Z; первый заход остановила
сверка списка файлов до переноса — в шаблоне 6в-3б другие имена копий подписанного; список
поправлен, перенос и коммит — тем же заходом (проверки — 19:55:51–19:56:56Z, нагрузка на старте
4,82):
- гейт на коммите сценария `delivery_check.py --diff-base main` с `--require-ci` (L174) и без
  флагов — 0 ошибок, предупреждение одно — idle (после переноса активной поставки нет);
  `files=13 net_loc=1189 (+1241/-52)`, вне предохранителей 21; наблюдение §13.1 — поставок в архиве
  54, истекших без `observed.md` 0;
- pre-commit `--all-files` — 31 Passed и 1 Skipped (хуки самого коммита — тоже зелёные);
  `--hook-stage pre-push` — 5 из 5;
- доктор окружением `gates` — `AUTO 43 · WEAK 15 · ABSENT 0 · TOOL 3 · SKIP 14 · DEAD 0` — на одну
  AUTO меньше, чем на `ead8da9`: строки «поверхность модели» нет, после переноса нет активного
  STATUS;
- `scan_diff` против main — виды те же, что на `ead8da9`: в правке — известные 4 (3 совпадения в
  подписанной копии спеки и одно в тестовом адресе стража); в сообщениях — только строки автора 22
  коммитов;
- набор — не гонялся: код поставки не менялся с `eb9891f`, весь набор — CI 48328617460 на `ead8da9`
  (4788 passed) и CI коммита сдачи;
- метрики — `delivery_metrics.py --base main` на коммите прогона сверены с блоком отчёта (L76):
  `13 code (+21 outside breakers §3.4) / +1241/-52 (net +1189)`, `commits` 22 — как в блоке;
  `rework_after_done` — заготовка «handoff not declared yet», строка поправлена руками.

Ветка снята. На коммите сдачи — тот же сценарий поверх `f8e50e2`; итоги проверок на нём — ведущей в
сдаче.

## Повтор скана A23 на коммите сдачи — исполнитель

Скан трёх групп шаблонов — стоп-лист, «пояс машины» и список фронта, как у
сценария клона ведущей (рабочий инструмент вне репозитория), — против main `ee18ac6` по индексу
коммита сухого прогона: тот же сценарий сдачи, разделы сухого прогона и этот — прочерком,
at=2026-12-09T19:55:51Z: добавленных строк 5114, файлов A/M/R 34 — новых совпадений 0, «уже в
main» — 1 (строка A23 подписанной копии спеки `ch1-06c-spec.md`); сообщений коммитов против
`ee18ac6` — 22 (с коммитом прогона, его сообщение — сообщение сдачи), совпадений 0; даты — только
`+0000`. На коммите сдачи — повтор после записи разделов: итог — ведущей.

## Убрано исполнителем (CONSTITUTION, п. 10)

- Порчи окон по «можно» ведущей — на месте, по одной замене, без байткода: файл возвращается после
  каждой порчи и на сбое, в конце серии — сверка sha256 с вершиной; `git status` после серий —
  чистый.
- Своих контейнеров на машине — 0, сверено мной 2026-12-09T19:57:45Z (`docker ps -a` по имени);
  стеков 6в-4а не поднимала.
- Сухой прогон сдачи — временной веткой в своей копии: ветка снята, коммит прогона не остался ни в
  одной ветке.
- Выводы прогонов 6в-4а в scratchpad сессии (журналы наборов, хуков, гейта, покрытия и порч) — сняты
  2026-12-09T19:57:45Z: 100 записей, из них 8 каталогов; выводы проверок вершины и сдачи — до слова
  ведущей о сдаче.
- Остаются до слияния 6в-4а: копия `ch1-05c` (в ней же — 6в-4б и Ч1.8а); черновики 6в-4
  под 6в-4б: заготовка открытия, пробы П1–П3, сценарии порч, выписки уроков; черновики 6в-4а —
  показ владельцу и сценарий сдачи. Всё — вне git; после сдачи 6в-4б — снять.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base main; ручные поля — на handoff -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 13 code (+21 outside breakers §3.4: файлы поставки — 11, на коммите сдачи — в архиве, и `INDEX.md`; правки гейта `scripts/delivery_*` — 6, `scripts/lint/` — 2, `STACK-ACCEPTANCE.md`) / +1241/-52 (net +1189) — против main `ee18ac6`; код поставки не менялся с `eb9891f`, после него — документы |
| commits | 22 — с коммитом сдачи; открытие и подписи — `248bac0`, `1f11045`, `613227c`; вливания main — `ff66acc` (`b26f4dd`) и `e01b77d` (`ee18ac6`); вердикты третьей — `f1a0115` (NEED CONVERGE) и `ead8da9` (READY); подпись дайджеста — `f8e50e2` |
| time_to_accepted_spec | 0.0h — скрипт: от открытия `248bac0` до коммита полей подписи `1f11045` (2026-12-08); текст на подпись — черновики спеки и плана v2–v3.6.1 того же дня, слово владельца 2026-12-08T13:03:35Z на показе ведущей по v3.6.1 |
| rework_after_done | 0 своих — после вердикта READY `ead8da9` правок кода нет: подпись дайджеста и сдача — документы. Скрипт печатает заготовку «handoff not declared yet» — строка поправлена руками, как у 6в-3б |
| harness_hardened | yes — `backend/tests/test_delivery_lessons_index.py` и `backend/tests/test_delivery_status_comments.py` (новые оракулы гейта: уроки §2.2a по всем путям и файлам корня, STATUS без HTML-комментариев и блоков кода); `backend/tests/test_deploy_canary.py` (новый оракул канарейки: причины по коду ответа и коду `curl`, запись `.deploy/canary.json`, строка `verify`; один вызов `curl` при отказе — `09e930b`; страница прокси в несколько строк и тело глубже предела разбора — `eb9891f`). Копию подписанной спеки `ch1-06c-spec.md` скрипт по имени считает новым оракулом — она не оракул |
| implement_retries | не меньше 3 — правки после красного своего оракула, не задуманное красное: страж A122 на красном `86d52ac` (CI 48273872691 — 99 вместо 98 задуманных; «a550» в `ALLOWED` с причиной — в зелёном `45ad192`); гейт §2.2a после зелёного `b5c3ef0` — урок без ссылки (→ `58bc07c`) и после зелёного `45ad192` — четыре урока без ссылки (→ `50e4d7a`); правки по хукам до коммита не считались |
| verify_fails_before_green | 4 — каждое «нет» проверки по вершине до зелёного прогона (правило ведущей 09.12): image-scan CI 48266298305 на `58bc07c` — CVE-2026-136270 в libc6 и libc-bin, чужая причина (закрыта №85, вливание `ff66acc`); CI 48273872691 на красном `86d52ac` — сверх 98 задуманных красный страж A122 (→ `45ad192`); окно порч ведущей на `6be63e1` — жива C6, строка 2111 без теста (→ `09e930b`); вердикт третьей NEED CONVERGE `f1a0115` на `5787b05` — живы O5 и O1 (→ `eb9891f`). Не в счёт: плановый красный CI 48074944700 на `51f5c74` (ровно 23 задуманных стража среза 0); чтение красного `51f5c74` третьей — принят, [Н1] и [Н2] закрыты на verify порчами M9–M11 и строкой decisions, без правки кода; отказов pre-push на вершинах до передачи ведущей — 0 |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.
