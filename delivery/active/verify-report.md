# Verify report — Ч5.6б «Запись и сверка с базой»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** deferred (reason=дайджест ниже ждёт чтения ведущей)

## Ревью рисковых мест

Чтение r4: 2026-12-15 на `269ecce` (одно [П] — запись оставалась в «Основании») и разница до `0ba9916`
— «да» 2026-12-15T14:26:44Z. После переноса на Ч5.5а — статус строки для оценки через `scored` и места
конфликтов: «да» 2026-12-15, открытых замечаний нет.

- **безопасность** (`readback`, `hide`, `stoplist`) — собранный архив судится как чужой: состав
  частей — по списку типов, DTD и сущности отклоняются, имена частей и атрибуты проверяются наравне
  с текстом. Запись стоп-листа ищется в тексте, в кодах знаков и в формах адреса. В данных сайта
  ячейка скрывается целиком, с деталью — и «Основание»; в наших текстах запись не выпускает файл.
  Причина отказа не несёт ни записи, ни текста ячейки. Держат A1008, A1009, A1710.
- **производительность** (`source`, `recount`, `oracle_book`) — страницы идут потоком пачками по
  1000 и в память целиком не берутся, листы читаются обратно тоже потоком; в памяти лежит тело
  книги, его размер ограничен писателем. Пик у предела размера меряет шаг оракула в контейнере с
  боевым пределом worker: выше половины — красное. Пересчёт — один запрос с группировкой. Держит
  A1012; <строка с пиком из джобы `stack`>.
- **данные** (`0022`, `report_files`) — ревизия только добавляет таблицу; откат теряет файлы,
  записанные после выката.
- **транзакция БД** (`source.report_data`, `recount.recount`, `state.file_state`) — только чтение в
  транзакции вызывающего: модуль не фиксирует и не откатывает. Что может сломаться: между чтением
  данных и пересчётом строки сменились бы, и сверка назвала бы верный файл негодным. Одну сессию от
  чтения до сверки держит этап — это договор для Ч5.6в.
- **интеграция** (`scripts/stack_oracle_book.py`, `scripts/oracle_book/`) — внешних сервисов нет: шаг
  ходит в Docker и в базу своего стека. Адрес базы — окружением контейнера, не строкой команды;
  контейнер разовый, его имя — в уборке прогона.

## Исполнение рисковых путей

- `backend/migrations/versions/0022_report_files.py`: прогнал `pytest tests/test_reports_files_table.py
  tests/test_migrations.py` в составе набора со своей базой, увидел: ревизия встаёт поверх прошлой
  головы и снимается вниз, ограничения отказывают сырым строкам, аудит с файлом не удаляется;
  at=2026-12-15T18:32Z. В этом прогоне ревизия стояла под прежним номером, 0021; после сдвига
  менялись только номера, их судит джоба `tests` запроса.

## Красное и зелёное

- Запись в детали и «Основание», битое сжатие части — коммит тестов `0e589d7` на прежнем коде
  (`269ecce`), `tests/test_reports_hidden.py tests/test_reports_readback.py`: 5 упали — четыре места,
  где запись осталась в «Основании», и `zlib.error` из `inspect` вместо «файл не читается»;
  at=2026-12-15T14:26:15Z. Тест от базы до `inspect` на прежнем коде не гоняли.
- Вершина `0ba9916`, 20 файлов со своей базой: 676 passed, 0 failed; at=2026-12-15T14:25:31Z.
  Хеши — до перекладки на main.
- Статус строки для оценки — `test_an_error_of_rules_and_model_is_counted_and_not_scored` на коде без
  `scored`: 1 упал, 8 прошли; at=2026-12-15T18:17:50Z.
- Вершина `890d83e` (основа с Ч5.5а), весь набор со своей базой: файлов 268 из 268, прошло 8348, упало 5,
  ошибок подготовки 3; at=2026-12-15T18:32Z. Не от кода: три теста Chromium — Playwright на машине нет;
  два `test_deploy_copy_*` — в клоне нет `backend/.venv`; два `test_a31_*` — идут на общий Redis,
  его порт закрыт. Своя одна: `test_a104` — лишняя строка `new_dependency` в STATUS, снята.

## Verdict

- [ ] READY FOR HANDOFF

## Assertion digest (ревью ожиданий, не кода)

База: `2fc6e6a` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **142**, из них без ссылки на пример спеки:
**79**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A1013	assert {what: run.stderr for what, run in runs.items() if run.returncode} == {}
A1013	assert (TABLE in before, TABLE in made, enums) == (False, True, ENUM_CHECKS)
A1013	assert (head, down_head, TABLE in left, enums_left) == (dbtools.HEAD, PRIOR, False, set())
A1013	assert TABLE in made_again
A1013	assert (TABLE in schema.metadata.tables, ENUMS - enums) == (True, set())
A1013	assert models.model_problems(schema.metadata) == []
A1013	assert await models.enum_drift(conn, schema.metadata) == []
A1013	assert await refused_by(*BASE, OWNER, *rows) == constraint
A1013	assert found == ["fk_report_files_audit_id_audits", None]
A1013	assert ids == [41, 42, 43]
-	assert found[sheet][row][column] == HIDDEN
-	assert _hidden(found["Сводка"]) == 1
-	assert found == clean
-	assert inspect(body, stoplist).ok
-	assert found[sheet][row][column] == HIDDEN
-	assert _hidden(found["Сводка"]) == 2
-	assert found[sheet] == clean[sheet]
-	assert inspect(body, stoplist).ok
-	assert _hidden(sample.table(body)["Сводка"]) == 0
-	assert not verdict.ok
-	assert (verdict.reason or "").startswith(f"в файле запись стоп-листа — лист книги «{sheet}»")
-	assert found["Страницы"][1][2] == HIDDEN
-	assert _hidden(found["Сводка"]) == 1
-	assert inspect(body, stoplist).ok
-	assert sample.table(body) == sample.table(build(sample.full()))
-	assert _hidden(sample.table(body)["Сводка"]) == 0
-	assert (verdict.ok, verdict.reason) == (
-	assert taken == []
-	assert len(taken) == sum(1 for _ in sample.page_rows())
-	assert file_name(domain, DAY, version) == name
-	assert len(name.encode()) <= 255
-	assert name == f"{'a' * 63}.{'b' * 63}.{'c' * 63}-{digest}_2026-12-11_v{version}.xlsx"
-	assert ALLOWED.fullmatch(name)
-	assert name == f"{fits}_2026-12-11_v1.xlsx"
-	assert len(name.encode()) == 255
-	assert len(name.encode()) == 255
-	assert name == f"{'a' * 227}-{digest}_2026-12-11_v1.xlsx"
A1015	assert found == (date(2026, 12, 10), None)
A1015	assert await refused_by(*BASE, audit(id=10), ("report_files", row)) is None
-	assert verify(body, sample.full()).ok
-	assert verify(body, sample.full(), recount=_recount()).ok
-	assert pairs["Оценка сайта"] == total.score.value
-	assert (pairs["Проверено"], pairs["Всего проверок"]) == (total.score.checked, total.score.total)
-	assert [pairs[words[s]] for s in STATUSES] == [getattr(total.counts, s) for s in STATUSES]
-	assert (row[0], row[5]) == (check.code, words[check.status])
-	assert (None if row[10] is None else counts) == check.pages
-	assert count == 1
-	assert count == 1
-	assert count == 1
-	assert row is not None
-	assert count == 1
-	assert (verdict.ok, verdict.reason) == (False, reason)
-	assert (verdict.ok, verdict.reason) == (False, FORMULA + _at("Прочее", "A2"))
-	assert count == 1
-	assert (verdict.ok, verdict.reason) == (False, reason)
A1024	assert found == (BASE + _at("Проверки", "K3"), DATA + _at("Страницы", f"A{last + 1}"))
-	assert shown(path) == letters
-	assert shown(KEPT[case]) == KEPT[case]
-	assert shown("/a/b?c=d&e=f#g") == "/a/b?c=d&e=f#g"
-	assert shown(path) == path
-	assert shown("/%CE%B1%CE%B2") == "/αβ"
-	assert shown("/%D0%B8%CC%86") == "/и\u0306"
-	assert shown("/%E0%A4%95%E0%A4%BF%E0%A4%82") == "/\u0915\u093f\u0902"
-	assert shown(path) == expected
-	assert shown(path) == path
-	assert (verdict.ok, verdict.reason) == (False, "файл не читается")
-	assert (verdict.ok, verdict.reason) == (False, "файл не читается")
-	assert (verdict.ok, verdict.reason) == (False, "файл не читается")
-	assert found.value is not None
A1024	assert (reason, found) == (None, Recount(data.summary, PAGES))
A1024	assert (pages, found.pages) == (dataclasses.replace(PAGES["12"], error=6), PAGES)
A1024	assert reason == BASE.format("Проверки", "K3")
A1024	assert (data.checks[0].code, data.checks[0].pages) == ("11", None)
A1024	assert found.pages == PAGES | {"11": extra}
A1024	assert reason == BASE.format("Проверки", "K2")
A1024	assert (data.summary.counts.error, found.summary.counts.error) == (3, 2)
A1024	assert reason == BASE.format("Сводка", "B19")
A1024	assert (found.summary.score.value, found.summary.blocks[0].score.value) == (
A1024	assert reason == BASE.format("Сводка", cell)
-	assert (Counter(known) - Counter(seen), "check_result_pages" in query) == (Counter(), True)
-	assert ("pages_error" in query, "pages_ok IS NOT NULL" in query) == (False, True)
-	assert RESULT["12"]["status"] == "error"
-	assert (reason, found.summary) == (None, data.summary)
-	assert (found.summary.score.checked, found.summary.counts.error) == (4, 2)
-	assert (found.summary.score.value, found.summary.blocks[0].score.value) == expected
-	assert (speed[:2], levels["11"] != levels["12"]) == (["11", "12"], True)
-	assert (value(CODES, swapped), value(speed, swapped)) != expected
-	assert found.summary.counts == Counts(ok=2, attention=1, error=2, no_data=8)
-	assert isinstance(said, tuple)
A1014	assert [check.code for check in data.checks] == CODES
A1014	assert (passport.site, passport.audit_id, passport.check_set) == (SHOWN, number, NAME)
A1014	assert (passport.set_version, passport.edition) == (1, 1)
A1014	assert passport.mode == "экономный"
A1014	assert (passport.language, passport.country, passport.file_version) == ("uk", "UA", 1)
A1014	assert before <= passport.built_at <= after
A1014	assert list(data.checks) == [expected_check(code) for code in CODES]
A1014	assert data.summary == Summary(
A1014	assert ([block.name for block in data.summary.blocks], site.total) == (
A1014	assert [(page.code, page.path) for page in pages] == [(code, path) for code, _, path in STREAM]
A1014	assert statuses == [("12", "error")] * 5 + [("12", "attention"), ("12", "no_data")] + [
A1014	assert (first.path, taken, len(rest)) == (STREAM[0][2], [2], len(STREAM) - 1)
A1014	assert sizes == [2, 2, 1, 1, 1, 0, 2, 0, 0, 1, 0, 0]
-	assert str(refused.value) == (
A1014	assert str(refused.value) == "проверок без итога — 1 из 13"
-	assert data.passport.file_version == 3
A1011	assert (kinds - {None}, {item["status"] for item in RESULTS}) == (
A1011	assert ({c.scope for c in data.checks}, {c.importance for c in data.checks}) == (
A1011	assert (data.words.status, data.words.importance, data.words.scope) == (
A1011	assert [check.basis_text for check in data.checks] == [
A1011	assert [page.basis_text for page in pages] == [basis_text(*key) for key in STREAM]
A1710	assert (data.hidden.cells, inspect(body, stoplist)) == (6, Verdict(ok=True))
-	assert decide(AuditStatus.DONE, None, READY) == FileState(State.READY, None, 2, READY.name)
-	assert found == FileState(State.WITHHELD, WITHHELD.reason, 1, WITHHELD.name)
-	assert decide(AuditStatus.DONE, None, None) == FileState(State.NONE)
-	assert decide(AuditStatus.RUNNING, FILE_STAGE, last) == FileState(State.BUILDING)
-	assert decide(AuditStatus.RUNNING, stage, last) == FileState(State.NONE)
-	assert decide(status, stage, last) == FileState(State.NONE)
-	assert (found.reason is not None) == (found.state is State.WITHHELD)
-	assert (found.version is not None) == (found.state in (State.READY, State.WITHHELD))
A1016	assert found == [
A1016	assert found == (
-	assert str(refused.value) == "аудита № 99 нет — перечитайте аудиты"
A1012	assert step.book_problems(GOOD | change, 256 * MIB) == ([problem] if problem else [])
A1012	assert [config[at + 1] for at, word in enumerate(config) if word == "-f"] == [
A1012	assert [command[at + 1] for at, word in enumerate(command) if word == "-f"] == [
A1012	assert command[-7:] == ("run", "--rm", "-T", "--no-deps", "--name", "стек-book", "book")
A1012	assert env["BOOK_MEM_LIMIT"] == str(256 * MIB)
A1012	assert run.docker.containers == ["стек-book"]
A1012	assert "секрет" not in " ".join(command)
A1012	assert said == "книга 12.0 МиБ: пик 128.0 МиБ, допустимо 128 МиБ; кэш файлов 3.0 МиБ"
A1012	assert list(service) == ["book"]
A1012	assert found["extends"] == {"file": "docker-compose.yml", "service": "worker"}
A1012	assert found["mem_limit"] == found["memswap_limit"] == "${BOOK_MEM_LIMIT:?предел копии worker}"
A1012	assert found["volumes"] == ["./scripts/oracle_book:/oracle_book:ro"]
A1012	assert found["command"] == ["python", "/oracle_book/oracle_book.py"]
A1012	assert (reason, 0.95 * MIB <= len(body) <= MIB) == (None, True)
A1012	assert (reason or "").startswith("в файле запись стоп-листа — лист книги «Сводка»")
-	assert book.memory(root) == {"peak": None, "limit": None, "cache": 7}
-	assert book.memory(root) == {"peak": MIB, "limit": 256 * MIB, "cache": 7}
A1012	assert found["size"] == found["stored"]
A1012	assert step.book_problems(found, 256 * MIB) == []
A1012	assert asked == [xls.SIZE_LIMIT]
```

Примеры спеки (`delivery/active/spec.md`): A1007 A1008 A1011 A1012 A1013 A1014 A1015 A1016 A1024 A1710.

Привязаны к примерам: **A1011 A1012 A1013 A1014 A1015 A1016 A1024 A1710**. Остальные 79 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 79
