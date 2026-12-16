# Verify report — CI: джоба `tests` долями

**Date:** 2026-12-15
**Verifier:** agent:lead-session — приёмка нового режима: тесты, CI и одно чтение рискованной
части; чтение — вторая проверяющая.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T16:59:28Z)

Подпись — на 51 утверждение. 45 подписаны до перекладки на Ч4.7а1 и не менялись; перекладка добавила
шесть: четыре без номера примера в `test_ci_marks.py` и два у A1890 в `test_run_summary.py`.

**Commit:** код — `1407569`, замечания чтения — `d295adf`, точная таблица времён — `4bcb3a8`; красные
тесты — `c4ba643`; chromium после суммы — `8fe840d`, версия Python долей — `343c10b`. База —
`5a02734`, запрос №40, верх цепочки запросов этого вечера.

Проба, чтение и подпись дайджеста были до перекладок, на базе `022614a`. Хеши прежние → нынешние:
`7bfa050` → `c4ba643`, `98042a0` → `1407569`, `61fc4b8` → `e522750`, `f0e7729` → `d295adf`, `9d465df`
→ `4bcb3a8`, `4216a8c` → `eb742bf`; ниже в отчёте — прежние.

Класс M, `kind: feature`. Спека v0.1 `05eed99f8ae2` и план v0.1 `fc0e73d72c01`.

## Красное и зелёное

- Красное до кода, `7bfa050`: 46 из 109 тестов четырёх файлов — нет сценария, ключа отчёта и джобы
  `tests-shard`.
- Зелёное на коде: десять файлов контрактов CI — 309 из 309, после замечаний чтения пять файлов —
  191 из 191. Без базы: тесты этих файлов её не берут.
- Ручные порчи сценария и плагина на архиве: 28. В первый раз выжили 5 — не хватало тестов на вес
  нового файла, номер доли 0, счёт между двумя сессиями и секунды отчёта. С тестами `61fc4b8` убиты
  все 28, контроль до и после зелёный.

## Проба CI (A1891, A1894, A1896)

Прогон 49558524309, 2026-12-15 14:05–14:31Z, вершина `0d0bd32`. Рядом с долями — набор подряд на одной
машине; эта временная джоба и джоба сверки в поставку не входят.

| Что | Подряд | Долями |
|---|---|---|
| Собрано и прошло | 6016 и 6016 | 6016 и 6016: 1257 + 1062 + 1137 + 1326 + 1234 |
| Пропущено | 0 | 0 |
| Покрытие, 123 файла | 7476 строк из 7511, пропущено 35 | те же 7476 и 35, построчно |
| Джоба целиком | 25 мин 33 с | самая долгая доля 7 мин 4 с, за ней сумма 42 с |

- Строки покрытия сверены по самим отчётам, артефакты `probe-serial` и `probe-sum`: джоба сверки
  печатала только «расхождений 0», а так совпали бы и пустые списки. Без исполненных строк — 13 файлов, в них нет ни одного оператора.
- Списки тестов совпали поимённо. Все пять долей зелёные с первого прогона: тестов, которые держались
  на соседнем файле, не нашлось.
- Деление этой пробы шло по оценке из журналов: файлам третьей доли досталось 435 с из 1451. Точная
  таблица — секунды файлов из набора подряд; по ней у каждой доли 290 с.
- A1896, расчёт по этой пробе: 290 с × 1659/1501 (отношение набора №17 к этому) — 321 с тестов на
  долю; установка, сбор и выгрузка — до 56 с по журналам пяти долей. Вместе около 6,5 минуты при цели
  10. Замером станет CI запроса поставки.
- Smoke S3 и S1 прошли после суммы, S2 пропущен с причиной (A1895).
- Красный `stack` этой пробы — шаг A187: main пробы старше поправки из №24.

## Находки чтения

Вторая проверяющая прочла `61fc4b8`: «да», блокирующих нет. 6000 случайных порч каталога долей дали
зелёное дважды, оба раза законно: тест целиком в другой доле; тест убран и из полного списка.

- Исправлено в `f0e7729`: при сборе без запуска строки итога нет; контракт сверяет ключи судящих
  шагов и `defaults` (свой `shell` без `-e` шаг не остановит); удаление файла остальных не двигает —
  тестом; срок артефактов — в `README.md`; тип секунд.
- Не меняется: при отмене прогона `always()` всё равно ведёт сумму. С `!cancelled()` она была бы
  пропущена, а пропущенную обязательную проверку GitHub считает пройденной. Сумма в пробе заняла 42 с.

## Перекладка на Ч4.7а1

Ч4.7а1 сняла в наборе метку `chromium` и добавила в `tests` профиль seccomp, два образа и прогон трёх
тестов chromium. Слиты руками три файла:

- `quality.yml` — фильтр `-m "not chromium"` стоит у доли и у полного списка суммы; шаги chromium
  остались в `tests`, после «Diff coverage», тела их не менялись. Предел суммы прежний, 10 минут.
- `test_smoke_ci.py` — команда S2 берётся у доли и режется `shlex`: выражение метки — одно слово.
- `test_tests_job.py` — команды доли и суммы с фильтром; предел и привязка покрытия — от этой поставки.

Чего git не показал: два правила искали набор по имени джобы `tests`, а он ушёл в `tests-shard`.

- Метки, `test_ci_marks.py`: доля без фильтра была бы зелёной. Проба — прежнее правило на таком
  `quality.yml` нарушений не нашло, новое назвало место доли. Заметили порознь исполнитель и вторая
  проверяющая.
- Версия Python тестов (A180), `test_ci_publish.py`: у доли можно было поставить другую. Теперь судятся
  обе джобы; доля с 3.13 — красная.

Добавлено: контракт называет выпавший шаг chromium, шаг до суммы долей и шаг, который глотает
красное. Семь порч-копий `quality.yml` и одна копия правила меток — красные, каждая со своей причиной.

Время суммы — расчёт, не замер: 42 с в пробе 49558524309 и 38 с шагов chromium в прогоне
49509364466 — около 80 с из 600.

## Проверки

На вершине `343c10b`, 2026-12-15 16:47:03–16:50:49Z:

- Тесты контракта CI, деления и отчёта без базы — 249 из 249.
- Хуки по диапазону поставки: pre-commit — 26 Passed; pre-push — 6 Passed и 1 Failed. Красный — гейт
  поставки: хук судит от `origin/main`, а в рабочей копии это ещё main до цепочки, и в дифф попали
  одиннадцать чужих поставок.
- Тот же гейт от `5a02734`: 0 ошибок, 0 предупреждений.
- Доктор контура окружением джобы `gates` в клоне без хуков: AUTO 41 · WEAK 16 · ABSENT 0 · TOOL 3 ·
  SKIP 16 · DEAD 0. Новое слабое место против прежних 15 — хук цепочки `secrets-baseline-test`.

## Исполнение рисковых путей

- `.github/workflows/quality.yml`: джобы `tests-shard` и `tests` прогнаны пробой CI 49558524309 at=2026-12-15T14:13:30Z.
  Шаги chromium — тем же текстом в прогоне 49509364466 at=2026-12-15T09:53:45Z; вместе с долями
  впервые пойдут в CI запроса.
- `scripts/tests_shards.py`: `files` и `sum` — та же проба; `weigh` — тестом на подставных отчётах at=2026-12-15T14:26:39Z.

## Ревью рисковых мест

- Новый модуль — `tests_shards` и его тесты `test_tests_shards`: свой сценарий CI, продукт его не
  зовёт. Риск — зелёная сумма при потерянном тесте: полный список собирается без деления, любое
  расхождение красное.
- Цепочка гейтов — `scripts/lint/adapted.json`: только запись, тела гейтов не тронуты. Порог
  покрытия изменённого прежний, 70 %, судит тот же `check_diff_coverage.sh`.
- Производительность — `json.loads` отчётов пяти долей и `json.dumps` одного отчёта на сессию: сверка
  в пробе шла около секунды.
- Безопасность — слова `credential` и `secret` в диффе — `persist-credentials: false` и пометки
  публичного пароля стенда у служб доли; своих секретов, прав и сети у джобы нет.

## Чего проверки не видят

- Доли и шаги chromium вместе в CI ещё не шли: числа первого прогона — в описании запроса.
- Ровность долей на этой базе: 80 файлов тестов из 253 в таблице времён нет, по 16 на долю, они идут с
  медианой 3 с. Предел доли — 20 минут; точную таблицу даст первый прогон.
- В пробе «Diff coverage» не судил: Python-файлов бэкенда в её диффе не было. Вторая проверяющая прогнала
  гейт на вершине пробы с базой `66d6f25`: 19 файлов сервиса, по сведённому отчёту и по отчёту набора
  подряд вывод одинаков побайтно, код 0.
- Тест, убранный из дерева: его нет ни в доле, ни в полном списке. Так было и до деления.
- Повтор одной `tests` позже суток: артефактов долей уже нет, она красная — повторяют весь прогон.

## Verdict

- [x] READY FOR HANDOFF

Вердикт — agent:lead-session, 2026-12-15T16:59:28Z. Места ручного слияния с Ч4.7а1 вторая проверяющая прочла на
`ac6a4ed`: «да», блокирующих нет. Два её замечания к контракту chromium — команда шага сверяется не
целиком; тест с меткой в другом файле не пойдёт нигде — пришли с Ч4.7а1, их закрывает Ч4.7а3. Слияние —
после зелёного CI запроса.

## Assertion digest (ревью ожиданий, не кода)

База: `5a02734` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **51**, из них без ссылки на пример спеки:
**11**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert deselect_problems(load(QUALITY), job) == []
-	assert deselect_problems(workflow) == []
-	assert "jobs/tests-shard/steps/1/run" in "\n".join(deselect_problems(workflow, "tests-shard"))
-	assert deselect_problems(workflow, "tests-shard") == []
-	assert text
-	assert path.is_file(), done.stdout + done.stderr
A1890	assert body["collected"] == NODES
A1890	assert body["ran"] == [NODES[0], NODES[1], NODES[3]]
A1890	assert body["skipped"] == [NODES[2]]
A1890	assert list(body["seconds"]) == ["test_probe.py"]
A1890	assert body["seconds"]["test_probe.py"] >= 0.1  # два теста по 0,05 с
A1891	assert (body["collected"], body["ran"], body["skipped"]) == (NODES, [], [])
A1890	assert done.returncode == 0, done.stdout + done.stderr
A1890	assert body["collected"] == ["test_probe.py::test_plain"]
A1890	assert done.returncode == 0, done.stdout + done.stderr
A1890	assert body["collected"] == ["test_outer.py::test_outer"]
A1890	assert "коды сессий: 1 0" in done.stdout, done.stdout + done.stderr
A1890	assert body["collected"] == body["ran"] == ["test_second.py::test_ok"]
A1890	assert list(body["seconds"]) == ["test_second.py"]
A1891	assert "собрано" not in done.stdout, done.stdout
A1891	assert "пропущен: test_modskip.py" in done.stdout
A1891	assert done.returncode == 1, done.stdout
-	assert done.returncode == 0, done.stdout + done.stderr
A1889	assert first == [
A1889	assert division(tmp_path, where, 2) == first
A1889	assert before == [["tests/test_a.py"], ["tests/test_b.py"]]
A1889	assert after == [["tests/test_a.py"], ["tests/test_0new.py", "tests/test_b.py"]]
A1889	assert before == [
A1889	assert division(tmp_path, where, 2) == [["tests/test_d.py"], before[1]]
A1889	assert division(tmp_path, tree(tmp_path, names, table), 2) == [
A1889	assert (tmp_path / "out.args").read_text(encoding="utf-8") == "tests/test_a.py\n"
A1889	assert "tests/test_gone.py" in done.stdout, done.stdout + done.stderr
A1889	assert done.returncode != 0
A1889	assert named in done.stdout + done.stderr
A1889	assert not target.exists()
A1889	assert sorted(name for shard in shards for name in shard) == found
A1891	assert done.returncode == 0, done.stdout + done.stderr
A1891	assert "собрано 3, прошло 3, пропущено 0" in done.stdout
A1891	assert "доля 2/2" in done.stdout
A1892	assert done.returncode == 1, done.stdout + done.stderr
A1892	assert [word for word in named if word not in done.stdout] == [], done.stdout
A1893	assert done.returncode == 1, done.stdout + done.stderr
A1893	assert f"исход долей {result!r}" in done.stdout
A1893	assert done.returncode == 1, done.stdout + done.stderr
A1893	assert "полный список пуст" in done.stdout
-	"tests/test_one.py": "from pkg import a\n\n\ndef test_a():\n    assert a(1) == 1\n",
-	"tests/test_two.py": "from pkg import a\n\n\ndef test_a():\n    assert a(0) == 2\n",
A1894	assert lines(tmp_path, "sum.json") == lines(tmp_path, "full.json")
A1894	assert lines(tmp_path, "shard-1.json") != lines(tmp_path, "full.json")
-	assert done.returncode == 0, done.stdout + done.stderr
-	assert written == {"tests/test_a.py": 1.5, "tests/test_b.py": 1.5}
```

Примеры спеки (`delivery/active/spec.md`): A1887 A1888 A1889 A1890 A1891 A1892 A1893 A1894 A1895 A1896.

Привязаны к примерам: **A1889 A1890 A1891 A1892 A1893 A1894**. Остальные 11 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 11

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 5a02734; ручные поля — на handoff -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 12 code (+10 outside breakers §3.4) / +1152/-51 (net +1101) |
| commits | 13 до коммита сдачи |
| time_to_accepted_spec | 0.1h |
| rework_after_done | 0 |
| harness_hardened | yes — .github/workflows/quality.yml, backend/tests/test_tests_shards.py (новый оракул), scripts/lint/adapted.json |
| implement_retries | 1 — замечания чтения второй проверяющей (`d295adf`) |
| verify_fails_before_green | 0 — в пробе CI 49558524309 джобы поставки зелёные с первого прогона |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

**Убрано (CONSTITUTION, п. 10):** клон доктора, копии архивов и журналы прогонов. После слияния —
ветки `ci-tests-shards*` и их бандлы.
