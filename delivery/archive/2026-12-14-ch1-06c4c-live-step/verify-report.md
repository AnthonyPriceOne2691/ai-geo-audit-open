# Verify report — 6в-4в «Живой шаг 6в-4»

**Date:** 2026-12-14
**Verifier:** agent:reviewer3-session — приёмка по слову владельца 2026-12-14 (новый режим):
тесты, CI и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в
описании PR.
**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-14T13:45:40Z)
  <!-- Чтение без примера: 26 из 53 утверждений дайджеста на d2ef440 (база c3fcf10) прочла
       ведущая 2026-12-14. Десять — `assert logs is not None, LOGS`: страж импорта модуля шага, не
       ожидание. Шестнадцать — устройство заглушки и шага живого выката: коды ответов заглушки,
       порядок и повторное закрытие заглушки, тексты шага («пересоздание api: …», строка
       канарейки), вызов docker от root и режимы машины. Тексты — шага, не клиента; чисел ТЗ нет;
       спеке не противоречат. Правок нет. -->
**CI run:** запрос №4, прогон 49296124115 на вершине `372d960` — 11 из 11; прогон шёл на
слиянии `372d960` с main `c3fcf10` (коммит прогона `d502796`): `tests` — 5523 passed за
847,02 с; `stack` — 13:22:15Z → 13:29:06Z, 6 мин 52 с
**Commit:** в открытом репозитории — тексты поставки `064904b`, код и тесты шага `0b6ab63`, T4
закрыт переносом `92b8d39`; вливание main `c3fcf10` — `372d960` (ведущая); фаза verify — сверка
поверх. База меры — merge-base с main. Прежняя история (старая копия) — открытие `9b7388b`,
красные и код среза 3 — по архиву 2026-12-10.

Состав 6в-4в — срез 3 подписанной 6в-4: живой шаг 6в-4 джобы `stack` — заглушка канарейки на
петле (A190, третья строка; A550), строка по записи после четвёртого `up` (A549), значений нет в
выводе шага, в `.deploy/` и в истории (A183), `verify --logs --rehearsal` (A195, первая строка),
пересоздание api и `verify --journal --rehearsal` (A196), строка о хранилище в выводе шага
(A548). Подпись спеки и плана — слово владельца 2026-12-08T13:03:35Z (STATUS).

## Тесты

- На новой базе: 218 passed по пяти файлам тестов шага и вызова — `test_stack_oracle_up.py`,
  `test_stack_oracle_up_password.py`, `test_stack_oracle_up_teardown.py`,
  `test_stack_oracle_logs.py`, `test_stack_oracle_deploy.py` — на `0b6ab63`, база `9386943`,
  2026-12-14T12:21:52Z, свои контейнеры на 127.0.0.1, слот центра.
- На вершине сверки: 218 passed за 11,93 с — `372d960`, 2026-12-14T13:35:23Z → 13:35:37Z, тот
  же набор и контейнеры, слот центра.
- В CI: джоба `tests` прогона 49296124115 — 5523 passed за 847,02 с, конец —
  2026-12-14T13:36:42Z.
- Красные до кода и пары находок — по прежней истории 2026-12-10 (tasks.md, T4).

## CI по вершинам

Итоги — сообщения ведущей и журналы джоб `stack` и `tests` у неё; время джоб — по отметкам
начала и конца. Вершина прогона запроса — слияние вершины ветки с main (L288).

| Вершина | Прогон | Итог |
|---|---|---|
| `372d960` | 49296124115 | 11 из 11, слияние с main `c3fcf10` (коммит прогона `d502796`): `gates`, `delivery`, `frontend`, `image-scan`, `mutation`, четыре доли; `tests` — 5523 passed за 847,02 с; `stack` — 13:22:15Z → 13:29:06Z, 6 мин 52 с |

## Живой шаг 6в-4 — строка шага

Из журнала джобы `stack` прогона 49296124115 (L34); время — прогона запроса, не main (L400).
Шаг «Оракул стека» — с 13:22:22Z; строка живого шага 6в-4 — 13:27:22Z, после строки A185 A183
в 13:25:53Z: на живой подъём — около 89 с из 6 мин 52 с джобы. Строка дословно, без отметок
времени раннера:

```
2026-12-14T13:27:22Z A401 A188 A194 A190 живой подъём: четыре up и семь verify — ок: четыре up и
    семь verify репетиции: первый — копии нет, стек на наложении, api здоров, сверено строк: 9,
    красных: 0, канарейка — доставлено, verify — ок, дошли до api 3, снимок соседа с выката —
    пропало 0, новых 0, канарейка по записи — доставлено; второй — Id 6 прежние, ревизия прежняя и в
    строке «выкат», копия 600 и PGDMP, канарейка — токен не принят, verify — ок; заглушка: запросов
    2 того вида, снята; третий — смена пароля роли сервиса: verify до up — красное окружение у api,
    db и копий worker, check — пары сходятся, отказ только у меток образов репетиции, Id db, api и
    копий worker новые, Id redis, web и migrate прежние, прежним адресом — 28P01, канарейка — нет
    связи, verify — ок; verify --logs — журналы: строк просмотрено 122, совпадений 0; api
    пересоздан, verify --journal — журнал api: Id прежний и новый — 3; четвёртый — разовый migrate:
    код 255, Id api прежний, ревизия ffffffffffff, копий 3, строка «отказ», журнал migrate — строка
    ошибки, verify — красная ревизия, канарейка — запись прежнего выката; хранилище journald:
    постоянное — у всех 10 сверок; значений файла сервера, прежней пары и имени соседа в выводе,
    истории и .deploy — 0
```

## Product oracles
- [x] PASS — A23: сканер `scan_diff.py` против main на `372d960` — добавленных строк 3364,
      строк сообщений 40, коммитов 4, совпадений 13 — новых 0: 12 — строки автора 4 коммитов
      (имя дважды и почта); одно — адрес ssh GitHub в строке A187 копии подписанной спеки,
      побайтно. Даты коммитов — только `+0000`. Слова совпадений в этом отчёте — пересказом: он
      сам идёт в скан
- [x] PASS — eval-smoke — `eval-smoke.md`: все пять строк живого шага отмечены по строке шага
      выше; ветки A550 вне репетиции — тестами `test_a550_*`

## Сверка с ТЗ (п. 12)

- **Исполняет 6в-4в:** проверка после выката — живьём на репетиции джобы `stack`: канарейка
  (A190, третья строка), журналы (A195, первая строка) и журнал сервиса после пересоздания
  контейнера (A196); значений нет в выводе (A183).
- **Сверх ТЗ:** заглушка канарейки на петле (A550), строка по записи (A549), строка о хранилище
  в выводе шага (A548).
- **Меньше ТЗ нет:** на сервере — 6в-5, по разрезу плана.

## Ревью рисковых мест

Чтение риска третьей на `d2ef440` (дифф к `c3fcf10`, журналы прогона 49296124115),
2026-12-14T13:44Z: [П] и [М] нет.

- **безопасность** — риска нет, потому что токен в пути запроса к заглушке не выходит из шага:
  `Stub.log_message` молчит, `mismatched()` и `removed()` называют части без значений; заглушка
  слушает петлю (`Stub.start`, `127.0.0.1`, порт от системы), а `deploy.py` берёт её адрес
  только при `--rehearsal` и только `http://127.0.0.1:<порт>`. Шаг пишет в открытый журнал CI;
  в журнале `stack` прогона 49296124115 — стоп-лист 0, строк вида токена бота 0, A172 «поиск
  секретов после всех шагов — ок»; в строке шага значений файла сервера, прежней пары и имени
  соседа в выводе, истории и `.deploy` — 0.
- **производительность** — риска нет, потому что ожидания шага ограничены: `Answer.timeout = 5`;
  `Stub.close()` — `join(timeout=5)` и проверка порта `timeout=1`; `recreate()` зовёт `up --wait`
  через `root()` с пределом 300 с. Живой подъём `step_live_up_on_core` в CI — 13:25:53Z →
  13:27:22Z (89 с), джоба `stack` — 6 мин 52 с при `timeout-minutes: 30`.
- **интеграция** — опасна расхождением числа копий worker со стеком main. Держат:
  `stack_oracle_up.py` берёт `COPIES` из `stack_oracle_check`; тест
  `test_a514_worker_copies_of_the_step_are_the_copies_of_its_server_file` — `"deploy" not in
  worker` и `OWNER["AUDIT_PARALLEL_DEFAULT"] == str(COPIES)`, в строке CI — «Id 6 прежние» (4 + 2
  копии); подпись шага в `DEPLOY_STEPS` («четыре up и семь verify») совпадает со строкой шага в
  CI; после вливания main `c3fcf10` (`372d960`) в `stack` — «итог: шагов 50, красных 0» и
  «шагов 10, красных 0».
- **новый модуль** — `scripts/stack_oracle_logs.py` (210 строк: `Stub`, `record`, `listed`,
  `recreate`, `clean_line`, `ids_line`, `stored`); зовёт его только `stack_oracle_up.py`, тесты —
  `test_stack_oracle_logs.py`. Модуль побайтно равен принятому 2026-12-10 (`b372398`, прежняя
  история). `listed()` при сбое `ls` даёт красное с меткой, а не «новых 0». Остаток приёмки
  2026-12-10 известен: порчи S3-3 и S3-4 живы (слабые, пар не брали).

Перенос против принятого `b372398` сверен третьей: `stack_oracle_logs.py`,
`test_stack_oracle_logs.py`, `test_stack_oracle_up_teardown.py` — побайтно;
`stack_oracle_deploy.py` и `test_stack_oracle_up_password.py` — та же правка; `stack_oracle_up.py`
и `test_stack_oracle_up.py` отличаются только `COPIES` и текстами (номера прогонов закрытого
репозитория — пересказом с датой). Скан стоп-листа по плюсовым строкам дельты — 0.

## Verdict

- [x] READY FOR HANDOFF

Вердикт третьей — READY, 2026-12-14T13:44Z: тесты — 5523 passed за 847,02 с (джоба `tests`),
`stack` — красных 0, чтение риска чистое. Дайджест подписала ведущая 2026-12-14T13:45:40Z
(`asserts_reviewed_by`).

## Assertion digest (ревью ожиданий, не кода)

База: `c3fcf10445174de44a439a04158a2d77a233ff6f` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **53**, из них без ссылки на пример спеки:
**26**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A550	assert logs is not None, LOGS
A550	assert (whys, stub.asked, left) == ([None, "токен не принят", "ответ 503 без ok"], [[]] * 3, [])
A550	assert after == "нет связи"
A550	assert TOKEN.partition(":")[2] not in "".join(capfd.readouterr())
-	assert logs is not None, LOGS
-	assert (first, ok["ok"], second, third, stub.asked) == (200, True, 401, 503, [[]] * 3)
-	assert TOKEN in str(unauthorized["description"])
-	assert logs is not None, LOGS
-	assert (code, body["ok"], stub.asked) == (400, False, [wrong])
-	assert logs is not None, LOGS
-	assert (stub.close(), done) == (left, ["shutdown"] * alive + ["server_close", "join 5"])
-	assert logs is not None, LOGS
-	assert stub.close() == []
-	assert (stub.close(), stub.close()) == ([], [])
A550	assert logs is not None, LOGS
A550	assert (host, address.rpartition(":")[0]) == ("127.0.0.1", "http://127.0.0.1")
-	assert logs is not None, LOGS
-	assert entered.wait(timeout=5)
-	assert (held, done) == (False, [[]])
-	assert logs is not None, LOGS
-	assert logs.removed(SimpleNamespace(asked=asked, close=lambda: list(left))) == wrong
A549	assert logs is not None, LOGS
A549	assert logs.record(rows, rec.SHA, prior=prior) == []
-	assert logs is not None, LOGS
-	assert logs.record(rows, rec.SHA, prior=prior) == [f"нет «канарейка: {said} {SHORT}, …»"]
A195	assert logs is not None, LOGS
A195	assert logs.clean_line([journal.PERSISTENT, row, "итог: ок"]) == row
A195	assert logs is not None, LOGS
A195	assert str(red.value) == f"verify --logs: {why}"
A196	assert logs is not None, LOGS
A196	assert logs.ids_line([journal.PERSISTENT, row, "итог: ок"]) == row
A196	assert logs is not None, LOGS
A548	assert logs is not None, LOGS
A548	assert logs.stored(said, 2) == line
A548	assert logs is not None, LOGS
A548	assert str(red.value) == f"хранилище journald: {why}"
A196	assert logs is not None, LOGS
A196	assert (ident, rooted) == (NEW_ID, [(argv, IMAGES)])
A196	assert docker.calls == [*lists, ("root",), *lists, ("inspect", "--format", "{{.Id}}", API)]
-	assert logs is not None, LOGS
-	assert docker.calls[-1] == ("root",)
-	assert logs is not None, LOGS
-	assert str(red.value) == f"пересоздание api: {why}"
-	assert logs is not None, LOGS
-	assert str(red.value) == f"пересоздание api: docker {kind} — код 1: {DAEMON}"
A548	assert machine.order() == [*head, *middle, "leaks", "close", "clean"]
A548	assert machine.stub.given == bot
A548	assert (renew, down) == ((RENEW, images), (DOWN, images))
A548	assert [env for argv, env in machine.rooted if argv[1:2] == ("up",)] == [STUBBED] * 3 + [{}]
A548	assert verifies == [plain] * 4 + flagged + [plain]
-	assert (machine.modes()[-1], ("stub", "close") in machine.calls) == ("clean", True)
-	assert "roots" not in machine.modes()
-	assert machine.modes()[-1] == "clean"
```

Примеры спеки (`delivery/active/spec.md`): A187 A190 A195 A196 A546 A547 A548 A549 A550.

Привязаны к примерам: **A195 A196 A548 A549 A550**. Остальные 26 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 26

## Сдача — исполнитель

- Вердикт третьей — READY на `d2ef440` (2026-12-14T13:44Z), блок рисков — `696cf8b`; дайджест
  подписала ведущая 2026-12-14T13:45:40Z (`4b4c1ec`).
- Коммит сдачи — поверх `4b4c1ec`: архив `delivery/archive/2026-12-14-ch1-06c4c-live-step/`,
  уроки L442–L447 в `archive/INDEX.md`, STATUS — фаза handoff и `observe_until`, T6.
- Слияние запроса №4 — ведущей, словом владельца, в свою очередь; ветка сливается без `active/`.

## Проверка коммита сдачи — исполнитель

Коммит сдачи собран дважды: пробным проходом с заготовками этого раздела и раздела A23 — и
заново с итогами. Гейт поставки по окну от main открытого репозитория судит архивируемую поставку
(phase=handoff): ошибок 0, предупреждение одно — активной поставки нет (idle), как и должно быть
после сдачи; мера — files=7, net_loc=993. Пробный проход поймал строку T6 с уроками диапазоном:
гейт §2.2a читает только названные номера — в T6 они теперь перечислены. Хуки коммита — код 0;
хуки обеих стадий на всех файлах, доктор контура и чистый клон — после коммита, строкой ведущей.

## Повтор скана A23 на коммите сдачи — исполнитель

Скан по индексу коммита сдачи до коммита (`a23_staged3.py`, база — main открытого репозитория):
добавленных строк 3648 — новых совпадений 0; файлов A/M/R 19 — новых 0; коммитов
7 и коммит сдачи — дат не в `+0000` нет, совпадений в сообщениях 0.

## Убрано исполнителем на сдаче (CONSTITUTION, п. 10)

- Контейнеры тестов переноса и вершины сверки сняты с томами, тома — как до (6 → 6).
- Пробное слияние с main — временной веткой клона переноса, снята; её коммиты не попали в
  выданную ветку.
- Черновики 6в-4в вне git — в рабочей копии исполнителя — до слияния; после — снять сверкой с
  историей ветки.
- Остаются до слияния: клон переноса, копия `ch1-05c` и ветка поставки в прежней истории; после
  слияния — снять, кроме того, что ведущая оставит под следующую работу «рук».

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base origin/main -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 7 code (+11 outside breakers §3.4) / +1119/-126 (net +993) |
| commits | 8 — с коммитом сдачи: тексты `064904b`, код и тесты `0b6ab63`, T4 `92b8d39`, вливание main `372d960` (ведущая), verify `d2ef440`, ревью рисков `696cf8b`, подпись дайджеста `4b4c1ec`, сдача; скрипт до коммита сдачи — 7 |
| time_to_accepted_spec | 0.0h — скрипт: в ветке переноса спека и план приехали подписанными (слово владельца 2026-12-08T13:03:35Z), коммит текстов `064904b` — первый |
| rework_after_done | 0 — после вердикта READY третьей на `d2ef440` правок кода нет: блок рисков, подпись дайджеста и сдача — документы. Скрипт печатает заготовку «handoff not declared yet» — строка поправлена руками |
| harness_hardened | yes — новые оракулы `backend/tests/test_stack_oracle_logs.py`, `backend/tests/test_stack_oracle_up_teardown.py`; живой шаг 6в-4 джобы `stack` (`scripts/stack_oracle_logs.py`, вызов — `scripts/stack_oracle_up.py`). Скрипт считает оракулом и `delivery/active/ch1-06c-spec.md` — это копия подписанной спеки пары |
| implement_retries | 0 — в ветке переноса код и тесты одним коммитом, зелёные с первого прогона (218, 2026-12-14T12:21:52Z); в прежней истории красные среза 3 и пар находок — задуманные (tasks, T4) |
| verify_fails_before_green | 0 — первый прогон запроса №4 (49296124115) — 11 из 11; чтение риска третьей — с первого раза, [П] и [М] нет; отказов pre-push до передачи ведущей — 0 |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.
