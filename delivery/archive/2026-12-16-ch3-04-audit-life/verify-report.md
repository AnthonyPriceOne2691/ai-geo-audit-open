# Verify report — Ч3.4 «Жизнь аудита и разбор зависших»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа CI — строкой в описании запроса.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-16T09:51:00Z) — 204 утверждения, 50 без номера примера

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T12:09:28Z на `392f8ef`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: r5, 2026-12-16.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

Чтение риска — r5: гонки возврата, остановка чужой задачи, процесс `api`, ревизия. На `977e1c6` — одна
правка до слияния (номер процесса задачи читался дважды) и две мелкие; внесены в `afeb2f8`, разница
перечитана — «да», находок нет, условие — зелёный прогон новых тестов с базой: выполнено на `25ef1aa`,
139 из 139, `test_watch_returns.py` среди них.

Подписано ведущей на `5576cd9`, 2026-12-16T08:33:45Z: спека v0.3.6 (`023057c9c423`), план
(`424e292536c5`), решения (`dcae03c6e860`), дайджест. Раздел спеки «Решает владелец» — «да» владельца
на пять вопросов, 08:17:04Z. После подписи поставка перенесена на `e606741`, а тесты усилены под выжившие
порчи: спека, план и решения — те же суммы, строки подписанного дайджеста — те же 201, добавились три
(две без номера примера, источник — в таблице под дайджестом); их ведущая приняла 09:51:00Z.

## Прогоны

Свои контейнеры Postgres 16 и Redis. Полного набора с базой на машине не было ни на одной вершине: его
гоняет CI. На основе `e606741` с базой прогнан только добор — последняя строка.

| Что | На чём | Итог |
|---|---|---|
| до переноса: 86 новых тестов и соседние файлы | `30f4b64`, 2026-12-15T15:27:41Z | 84 из 86 новых и 739 из 740 прежних; три красных — ошибки тестов |
| файлы с исправленными тестами | `9b3db05`, 2026-12-15T15:30:59Z | 73 из 73 |
| 108 файлов тестов из 262 на вершине вечера `5a02734` | `9557ae2`, 2026-12-15T18:02:22Z | 2873 из 2879; один красный — клиент Redis сторожа не закрывался, исправлен код; пять — тесты соседей под новые правила |
| 27 файлов, затронутых правками, и типы | `977e1c6`, 2026-12-15T18:17:15Z | 606 из 606, типы — 190 файлов без ошибок |
| типы; 5 файлов тестов воркера; 8 файлов, на которых стоят именные порчи | `25ef1aa` на основе `5045e7c`, 2026-12-16T09:40:29Z | типы — 211 файлов без ошибок; 81 из 81; 139 из 139 |
| 41 именная порча из 47: время вышло | там же | убито 34; выжили шесть (№ 5, 7, 16, 17, 23, 37), № 32 висела до срока в 150 с. Тесты усилены (`80163c7`); № 16 показала лишнее условие в `_judge` — оно снято, порча сменена |
| проба CI всей вершины дня, полный набор с базой (запрос №76) | до `25138ff`, 2026-12-16T10:46Z | три красных этой поставки, все — тесты: сторож зависаний не подключён в `test_worker_stage_retries.py` (`25138ff`); места `returns._put` нет в списке стража статуса (A966; `99c5764`, там же — затёртая метка сторожа в `test_worker_stages.py`); A1019 ждал сбоя сразу, а сбой этапа теперь сперва возвращает аудит — правка отдельным коммитом поверх сдачи: тот же файл меняет соседняя поставка |
| затёртая метка `pytestmark` | `99c5764` | в `test_worker_stages.py` стояли две строки `pytestmark = …`: вторая молча затёрла первую, и сторож зависаний не работал, хотя в файле назван. Страж `test_every_worker_test_module_uses_the_hang_dump_guard` ищет любую такую строку, а не последнюю; то же может случиться в любом файле с двумя метками. Метка файла — одна: `pytest.mark.usefixtures` принимает несколько имён |
| добор: № 5, 7, 15, 16, 17, 23, 32, 37, 42–47; 6 файлов, где перенос задел код или номер | 2026-12-16T11:16–11:20Z, под сторожем памяти: 14 порч из 14 убиты (№ 5, 7, 15, 16, 17, 23, 32, 37, 42–47), не судила — 0; с базой — 205 passed за 81 с: стражи записи статуса и сторожа зависаний, модели и миграция, ритм, запросы карточки, этап проверок и A1019 (его правка — коммитом поверх сдачи) |

## План → тест

Примеры A1815–A1839 и A1885 — по строке на тест в `tasks.md`.

## Меняет подписанное

Строками — раздел спеки «Меняет подписанное»; архив прежних поставок не правится. У Ч3.7 в архиве
строки о двух аудитах одного сайта нет, снимать нечего: модель слотов описана в `README.md`.

## Assertion digest (ревью ожиданий, не кода)

База: `e6067414123688aad1c8b75f4a36f7d5585f3400` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **204**, из них без ссылки на пример спеки:
**50**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert (read.status_code, set(before), after) == (200, {"idle"}, [])
-	assert (pong, before, after) == (True, 2, 0)
-	assert cards == listed
A1837	assert continued.written
A1837	assert await field(api, "after_hang") == expected
A1838	assert seen == [2, 3, None]
A1838	assert (before, during, known, four, await limit(api)) == (3, 3, 2, 2, 3)
-	assert await limit(api) == 3
A1885	assert (running, resting) == (nobody | {2: 1}, nobody | {2: 1})
A1885	assert (due, await field(api, "waits_for")) == (nobody, nobody)
A1885	assert (both, after) == ({1: 2, 2: None, 4: 2}, {1: None, 2: None, 4: 1})
-	assert body["total"] == 1
-	assert body["queue"]["limit"] in (None, sample.parallel_default)
A1885	assert fc().ready(READ, 2, lines) == {1: at("12:01:40"), 2: at("12:02:40"), 3: at("12:01:00")}
A1885	assert (found[4], found[5]) == (at("12:06:00"), at("12:04:20"))
A1885	assert fc().ready(READ, 1, lines)[2] == at("12:01:00")
A1885	assert fc().ready(READ, 2, lines)[2] == at("12:01:00")
A1885	assert [found.site for found in snap.lines] == ["a.example.org"]
A1815	assert claimed.number is not None
A1815	assert await stages.execute(work, time.monotonic()) is Outcome.DONE
A1815	assert [0 <= found < FRESH for found in seen] == [True, True]
A1815	assert kept == [True, False, True, True]
A1815	assert ((await row())["beat_at"] - begun).total_seconds() >= 0.3
A1816	assert claimed.number is not None
A1816	assert (found["status"], found["job_id"], found["returns"]) == ("running", job(2), 1)
A1816	assert 0 <= found["age"] < FRESH
A1816	assert (first[name]["status"], first[name]["returns"]) == ("running", 0)
A1816	assert 0 <= first[name]["age"] < FRESH
A1816	assert {name: found["status"] for name, found in second.items()} == {
A1816	assert world.commands() == []
A1817	assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
A1817	assert (names, after) == (COLUMNS, before)
A1817	assert life == {"a": (0, False, None), "b": (0, False, None)}
A1817	assert 0 <= raised["a"]["age"] < 60
A1817	assert raised["b"]["beat_at"] is None
A1885	assert [claimed.number for claimed in took] == [first, third, None]
A1885	assert (took[2].words, took[2].running, took[2].limit) == (NOT_YET, 2, 3)
A1885	assert await status(second) == "queued"
A1885	assert not await _waiting(world.engine)
A1885	assert world.rings() == 0
A1885	assert await _waiting(world.engine)
A1885	assert world.rings() == 1
A1885	assert (await take(world.engine, job(3))).number == second
A1885	assert (await take(world.engine, job(1))).number == second
A1885	assert (await take(world.engine, job(2))).number == third
A1885	assert (waits.number, waits.words) == (None, NOT_YET)
A1885	assert (await take(world.engine, job(3))).number == first
A1885	assert (await status(first), world.rings()) == ("queued", 1)
A1885	assert (await take(world.engine, job(2))).number == first
A1885	assert await status(second) == "queued"
A1885	assert took == [third, None]
A1885	assert claimed.number == first
A1885	assert left is None
A1885	assert sorted(str(claimed.number) for claimed in took) == sorted([str(first), "None"])
A1885	assert await status(second) == "queued"
A1885	assert not await _waiting(world.engine)
A1885	assert (await take(world.engine, job(1))).number == second
A1885	assert [claimed.number for claimed in (both, later, due)] == [None, None, first]
A1885	assert both.words == later.words == NOT_YET
-	assert (await take(world.engine, job(1))).words == NO_WAITING
-	assert len(await rows()) == 1
A1834	assert world.rings() == 1
A1834	assert claimed.number == (await row("b"))["id"]
A1835	assert rings == {
A1835	assert world.rings() == 1
A1835	assert world.rings() == 1
-	assert found == {"audit": found["audit"]} | wanted
-	assert not (await session.execute(select(exists().where(ready())))).scalar_one()
-	assert step.at_once({"list": [200, 1, [[1, 1]], shown, ["no-store"]]}) == expected
-	assert step.at_once({}) == 2
-	assert found is not None, text
A1830	assert text == expected
A1830	assert "example" not in text
A1830	assert text == STOPPED.format(number=(await row())["id"], at=stamped(text), log=log)
A1830	assert claimed.number is not None
A1830	assert await stages.execute(work, time.monotonic()) is Outcome.LATER
A1830	assert world.alerts() == []
A1830	assert "Продолжение 2 из 2:" in text
A1830	assert (seen, len(world.alerts())) == (["queued"], 1)
A1832	assert (early, later, len(world.alerts())) == ([], 1, 2)
A1832	assert told == [NO_WORKER.format(at=stamped(told[0]))]
A1832	assert world.alerts() == []
-	assert world.alerts() == []
A1833	assert (refused, len(world.alerts())) == (False, 1)
A1833	assert (await row())["status"] == "running"
A1833	assert said == [f"сторож: проход сорван, подряд 1: {kind}"]
A1833	assert redis_fakes.PASSWORD not in caplog.text
A1833	assert (cut, len(texts)) == ({"a": "queued", "b": "running"}, 1)
A1833	assert (after, len(world.alerts())) == ({"a": "queued", "b": "queued"}, 2)
-	assert {name: found["status"] for name, found in (await rows()).items()} == {
-	assert said[0] == f"сторож: аудит № {first} не разобран: ValueError"
-	assert said[-1] == "сторож: проход сорван, подряд 1: ValueError"
-	assert "текст сбоя" not in caplog.text
A1839	assert said(caplog)[:3] == [("1", "ValueError"), ("2", "ValueError"), ("3", "ValueError")]
A1839	assert "текст сбоя" not in caplog.text
A1839	assert (four, unknown, known) == (([], 2), None, 2)
A1839	assert (len(five), seven, again, len(world.alerts())) == (1, 1, 1, 2)
A1839	assert five[0] == BROKEN.format(at=at, since=begun.strftime("%Y-%m-%d %H:%M"))
-	assert (len(asked), len(set(asked))) == (2, 1)
A1839	assert took < 5
A1839	assert (len(started), told) == (2, 1)
A1839	assert said(caplog) == [("1", "TimeoutError"), *((str(n), loop.TAIL) for n in range(2, 6))]
A1839	assert world.watcher.copies == 0
A1839	assert took < 1
A1839	assert daemons == [True]
A1839	assert (before, closed) == ([], [True])
-	assert closed == [True]
-	assert watch_limits.LOST_SECONDS >= 2 * (LONGEST_STEP_SECONDS + watch_limits.BEAT_SECONDS)
-	assert 2 * max(signs) <= copies.FRESHNESS_SECONDS
-	assert storage_engine.TASK_IDLE_IN_TRANSACTION_SECONDS < watch_limits.STUCK_SECONDS
-	assert passage.NO_WORKER_SECONDS > 2 * copies.FRESHNESS_SECONDS
-	assert loop.PASS_LIMIT_SECONDS < watch_limits.PASS_EVERY_SECONDS
-	assert len(returns.RESUME_AFTER_SECONDS) == returns.LIMIT
-	assert returns.LIMIT + 1 == 3
-	assert "три раза" in reasons.HUNG_OUT
-	assert "три раза" in reasons.WORDS[reasons.HUNG_OUT]
-	assert f"больше {watch_limits.LOST_SECONDS // 60} минут" in notices.LOST
-	assert f"{watch_limits.STUCK_SECONDS // 60} минут" in notices.STUCK
-	assert f"больше {passage.NO_WORKER_SECONDS // 60} минут" in notices.NO_COPIES
-	assert (loop.FAILED_IN_ROW, notices.FIVE_FAILED.split()[0]) == (5, "Пять")
A1819	assert [f"{problem.env_name} — {problem.why}" for problem in found] == expected
A1819	assert [problem for problem in others if problem.env_name.startswith("CRAWL_")] == []
A1819	assert (done.returncode, START in done.stderr) == (1, True), done.stderr
A1818	assert kept == ("queued", "b", T0, 1, True)
A1818	assert (world.rings(), world.commands()) == (1, [])
A1818	assert (claimed.number, again["stage"], again["job_id"]) == (found["id"], "b", job(2))
A1819	assert {name: (r["status"], r["returns"]) for name, r in found.items()} == {
A1819	assert (world.commands(), world.alerts()) == ([], [])
A1821	assert (found["status"], found["returns"], found["hung"]) == ("queued", 1, True)
A1821	assert world.commands() == [("w1", job(1))]
A1821	assert (seen, world.commands()) == (["queued"], [("w1", job(1))])
-	assert (found["status"], len(world.alerts())) == ("queued", 1)
-	assert said[:2] == [
A1821	assert [claim is not None and claim.state for claim in paid] == [ClaimState.TAKEN] * 2
A1821	assert await stages.execute(old, 0.0) is Outcome.LOST
A1821	assert (third, without_age(await row())) == (None, before)
A1821	assert claimed.number == number
A1821	assert (queued, running) == (True, True)
A1823	assert first == ("running", [], [])
A1823	assert second == ("running", [("w1", job(1))], [])
A1823	assert ((await row())["status"], len(world.alerts())) == ("queued", 1)
A1823	assert "обработчик застрял" in world.alerts()[0]
A1823	assert held == ("running", [])
A1823	assert ((await row())["status"], world.commands()) == ("queued", [("w1", job(1))])
-	assert seen == [[], [], [("w1", job(1))]]
-	assert ("обработчик пропал" in alert, "застрял" in alert, world.commands()) == (True, False, [])
A1823	assert storage_engine.TASK_IDLE_IN_TRANSACTION_SECONDS == 300
A1823	assert (held, after) == ("running", "queued")
A1823	assert limits == ["0", "5min"]
A1824	assert (early, late, again) == ([], [("w1", job(1))], [("w1", job(1))])
A1824	assert world.commands() == []
A1824	assert world.commands() == []
A1824	assert (back, world.commands()) == ([], [("w1", job(1))])
A1825	assert (after, world.alerts(), world.commands()) == (before, [], [])
A1826	assert (found["status"], found["reason"], found["hung"]) == (
A1826	assert (world.commands(), world.rings()) == ([("w1", job(1))], 1)
A1826	assert alert.splitlines()[0].endswith(f"СБОЙ: аудит № {found['id']} остановлен")
A1827	assert changed.written
A1827	assert held == (0, False, None, None)
A1827	assert life == (0, False, None, None)
A1827	assert claimed.number is not None
A1827	assert outcome is Outcome.QUEUED
A1827	assert (found["status"], found["returns"], found["hung"]) == ("queued", 0, False)
A1827	assert world.alerts() == []
-	assert Held._fields == ("holds", "words")
A1831	assert (found["status"], found["returns"], len(world.alerts())) == ("queued", 1, 1)
-	assert (await change_status(session, target, status)).written
-	assert (await hold(session, (await row())["id"], job(1))).holds
-	assert (await take(world.engine, job(2))).number is not None
A1836	assert len(found[0]) == 1
A1836	assert [life(await row())] == changed
A1836	assert (world.alerts(), world.commands()) == ([], [])
A1836	assert (found["status"], found["returns"], world.alerts()) == ("running", 0, [])
-	assert (before, (await row())["beat_at"] is None) == (None, False)
A1836	assert claimed.number is not None
A1836	assert await outcome(fails) == (Outcome.LATER, 1)
A1836	assert await outcome(hangs_then_fails) == (Outcome.LOST, 1)
A1822	assert (found["returns"], found["hung"], found["stage"]) == (1, True, "b")
A1822	assert await watchtools.value(STEPS) == "/a 1 done, /b 1 failed, /b 2 done"
A1822	assert process.poll() is None
A1822	assert horse not in workertools.children(process.pid)
A1822	assert len(world.alerts()) == 1
A1822	assert sent == [(77, signal.SIGKILL)]
-	assert claimed.number is not None, claimed
A1828	assert (found["hung"], len(world.alerts())) == (False, 1 if n == 3 else 0)
A1828	assert taken.number == (await row("next"))["id"]
A1828	assert (early.number, early.words) == (None, NOT_YET)
A1828	assert outcomes == [Outcome.LATER, Outcome.LATER, Outcome.FAILED]
A1828	assert 55 < pauses[0] <= 60
A1828	assert 295 < pauses[1] <= 300
A1828	assert (last["status"], last["reason"]) == ("failed", "этап a: сбой ValueError")
A1828	assert "СБОЙ: аудит №" in text
A1828	assert "ValueError" not in text
A1828	assert "example" not in text
A1828	assert "текст сбоя" not in caplog.text
-	assert await run(world, 1) is Outcome.FAILED
-	assert await run(world, 1) is Outcome.FAILED
-	assert await run(world, 1) is Outcome.FAILED
-	assert claimed.number is not None
A1829	assert (found["status"], found["reason"], found["returns"]) == ("failed", reason, 0)
A1829	assert f"СБОЙ: аудит № {found['id']} остановлен" in text
-	assert await run(world, 1) is Outcome.FAILED
-	assert beat.strftime("%Y-%m-%d %H:%M") not in text
-	assert time.monotonic() < end, "не случилось в срок"
```

Примеры спеки (`delivery/active/spec.md`): A1815 A1816 A1817 A1818 A1819 A1820 A1821 A1822 A1823 A1824 A1825 A1826 A1827 A1828 A1829 A1830 A1831 A1832 A1833 A1834 A1835 A1836 A1837 A1838 A1839 A1885.

Привязаны к примерам: **A1815 A1816 A1817 A1818 A1819 A1821 A1822 A1823 A1824 A1825 A1826 A1827 A1828 A1829 A1830 A1831 A1832 A1833 A1834 A1835 A1836 A1837 A1838 A1839 A1885**. Остальные 50 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 50

### Откуда ожидание у строк без номера примера

| Строки | Откуда |
|---|---|
| `set(before), after) == (200, {"idle"}, [])` | критерий A37 Ч1.9б со строкой «Меняет подписанное»: до остановки одно или два соединения, все свободны |
| `(pong, before, after) == (True, 2, 0)` | критерий 9 Ч1.9б со строкой «Меняет подписанное»: два клиента Redis — входа и сторожа |
| `cards == listed`; `body["total"] == 1`; `queue.limit in (None, N)`; `step.at_once(…)` | Ч3.9а и Ч3.9б, A950 и A962 со строками «Меняет подписанное»: предел — не больше N или `null` |
| `await limit(api) == 3`; `(len(asked), len(set(asked))) == (2, 1)` | критерий 9, A1838: предел — меньшее из N и числа копий; адрес Redis — один на процесс |
| `words == NO_WAITING`; `not … exists().where(ready())`; `len(await rows()) == 1` | критерий 11, A1885: второй аудит сайта не берут, звонка нет |
| `found == {"audit": …} \| wanted`; `world.alerts() == []`; `beat.strftime(…) not in text` | критерий 6: сообщение — по тексту владельца, без лишнего |
| `said[0]`, `said[-1]`, `said[:2]`, `"текст сбоя" not in …`; `found["status"], len(alerts) == ("queued", 1)` | критерии 6 и 10: сбой одного аудита прочих не держит; строка журнала — класс сбоя; возврат — раньше сбоя команды (чтение кода r5) |
| `closed == [True]` | «Меняет подписанное», критерий 9 Ч1.9б: клиент сторожа закрыт остановкой |
| пороги: `LOST_SECONDS`, `STUCK_SECONDS`, `FRESHNESS_SECONDS`, `NO_WORKER_SECONDS`, `PASS_LIMIT_SECONDS`, предел простоя | раздел «Функция»: «умер» — два самых долгих шага с периодом отметки; прочие — порядок порогов, страж без номера |
| `LIMIT + 1 == 3`, «три раза», «больше N минут», «Пять» | тексты владельца, вопросы 2–4: числа в словах сходятся с пределами |
| `seen == [[], [], [("w1", job(1))]]` | пример A1823: команда — со второго прохода подряд при той же отметке; новая отметка начинает счёт заново |
| `("обработчик пропал" in alert, "застрял" in alert, …) == (True, False, [])` | тексты владельца, вопросы 1 и 2: живой копии нет — «пропал», команду слать некому |
| `Held._fields == ("holds", "words")` | A485 Ч3.3а: форма ответа охраны прежняя |
| прочие: `claimed.number is not None`, `run(world, 1) is Outcome.FAILED`, `.written`, `.holds`, «не случилось в срок», `(before, … is None) == (None, False)` | подготовка: шаг до утверждения прошёл, сам пример — следующей строкой с номером |

## Ревью рисковых мест

«Остаётся» — вывод по коду, пробой не проверено.

- **Транзакция БД (`commit`, `rollback`), гонки и замки.** Возврат (`returns.judge_hung`) берёт строку
  без ожидания и заново сверяет под замком статус, номер задачи и отметку: пауза, отмена, второй
  проход и запись живой задачи его обгоняют (A1831, A1836). Возврат, счёт, пометка и смена статуса —
  одна фиксация; команда копии и сообщение — только после неё (A1821, A1830). Занятая строка не
  ждётся, команда задаче под замком — со второго прохода подряд при той же отметке (A1823). Задачу,
  что держит замок молча, обрывает база: простой в транзакции 300 с — только у движка задачи. Сбой
  этапа и проход сторожа разом дают одно продолжение (A1836). Остаётся: `api` умер или оборван между
  фиксацией и постановкой — сообщения нет, статус и журнал смен целы; копия команд не слушает, а
  задача под замком ходит в базу — аудит стоит до потолка задачи.
- **Остановка чужой задачи.** Команда адресна: имя копии и номер задачи, копия сверяет номер у себя.
  Сигнал получает только группа процесса задачи, её номер читается один раз (`AuditWorker.kill_horse`,
  A1822): rq послал бы его группе самой копии. Живую копию с задачей сторож не трогает до 15 минут без
  отметки (A1819).
- **Деньги: повтор платного запроса.** Новая задача берёт этап с места, сделанные шаги не повторяются
  (A1820, A1822); открытую попытку она ждёт по правилу Ч3.5а. Остаётся: запрос, ушедший в миг смерти
  обработчика, повторится — не больше, чем запросов шло разом, на один возврат; возвратов — два.
- **Интеграция (`httpx`, `urllib`): процесс `api` и Redis.** Внешних вызовов поставка не добавляет:
  `httpx` — клиент тестов, `urllib` — проба оракула. Сторож — задача цикла событий: Redis — в
  потоке-демоне со сроком 5 с, проход — не дольше 30 с, сбой прохода запросы не роняет (A1839).
  Остановка `api` ждёт отмены прохода, а не потока; клиента Redis закрывает она же или, при живом
  хвосте, его поток. Соединений базы у прохода — одно за раз, из общего пула процесса.
- **Безопасность (`password`, `permission`).** В сообщениях и журнале сторожа — номер аудита, этап и
  класс сбоя; адреса сайта, адреса Redis и пароля нет (A1830, A1833). Новых маршрутов нет, права у
  полей `after_hang` и `waits_for` — списка и карточки.
- **Новый модуль: `0025_audit_life`.** Вверх — четыре колонки и проверка счёта; идущим ставится отметка
  этого мига, прочие строки целы. Таблица аудитов заперта на время правки. Вниз — колонки снимаются,
  строки целы (A1817). Остаётся: после отката аудиты, которых ждал срок продолжения, берутся сразу.
- **Новый модуль: `watch` (`loop`, `passage`, `notices`), `copies`, `ready`, `returns`, `watch_limits`.**
  Своих настроек нет: пороги — константы, их порядок держит страж в `test_watch_loop.py`.
- **Производительность (`.all()`, `json.loads`, `re.compile`).** `waits_for` — подзапрос на строку
  страницы списка, захват и звонок — по ждущим, проход читает идущие: аудитов «в очереди» и «в работе»
  — десятки. `json.loads` и `re.compile` — только в тестах.

## Исполнение рисковых путей

- `backend/src/ai_geo_audit/worker/` — настоящий воркер процессом: SIGKILL процессу задачи и бесконечный
  цикл, аудит кончает следующая задача (`test_watch_returns.py`, A1820 и A1822), at=2026-12-16T09:40:29Z.
- `backend/src/ai_geo_audit/api/` — `create_app()` со сторожем на настоящих базе и Redis
  (`test_api_app.py`, `test_api_audits_life.py`), at=2026-12-16T09:40:29Z.
- `backend/migrations/versions/` — ревизия вверх и вниз подпроцессом `alembic` на Postgres 16, идущий и
  ждущий аудиты целы (`test_audits_beat.py`, A1817), at=2026-12-16T09:40:29Z. Под ролью migrate — джоба `stack`.

## Известные красные

Известных красных нет. Не прогонялось на машине: полный набор с базой на основе `e606741` — его судит CI.

Шаг аудитов оракула стека (A950, A962) поставка меняет, на машине он не запускался: судит джоба `stack`.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base e6067414123688aad1c8b75f4a36f7d5585f3400 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 59 code (+7 outside breakers §3.4) / +3554/-167 (net +3387) |
| commits | 10 — 9 до сдачи и коммит сдачи; основа — `e606741`, перекладка под TZ=UTC |
| time_to_accepted_spec | 0.0h по скрипту — спека подписана до коммита открытия |
| rework_after_done | 0 |
| harness_hardened | yes — backend/tests/test_api_audits_life.py (новый оракул), backend/tests/test_audits_beat.py (новый оракул), backend/tests/test_audits_one_site.py (новый оракул), backend/tests/test_watch_alerts.py (новый оракул) |
| implement_retries | 3 — красные первого прогона (три ошибки тестов), прогона 108 файлов (клиент Redis и пять ожиданий соседей) и шесть выживших порч 16.12. Задуманные красные не в счёте |
| verify_fails_before_green | 2 — чтение риска: двойное чтение номера процесса задачи; гейт мёртвого кода: `kill_horse` зовёт только rq (нашла соседняя полоса) |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Убрано исполнителем: контейнеры прогонов — `docker rm -f -v` после каждого слота, томов 7 → 7; копии
`open-ch3-04` и `open-ch3-04-api`; пробная копия переноса. Рабочая копия `open-ch3-04-new`, бандлы и
черновики — после слова ведущей «опубликовано».
