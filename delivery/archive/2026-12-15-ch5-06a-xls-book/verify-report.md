# Verify report — Ч5.6а «Книга и её проверка»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T13:12:48Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T14:28:34Z: yes — чтения третьей, r4 и r5 «да», замечания закрыты;
на ветке общего запроса с Ч2.4 тесты книги `test_reports_*` — 134 из 134, без базы. Сливать — при зелёном
CI запроса. Подпись необратимого — владельца, на тот же текст объявления; перенесена побайтно по его слову
2026-12-15T14:17:26Z.

## Образец книги

«Да» владельца образцу книги (`sample-full.xlsx` и `sample-tricky.xlsx`): by=human:owner
at=2026-12-15T10:17:17Z. Образец подписан до правки суда атрибутов ячеек. После неё обе книги
пересобраны на коде коммита 88ae677 этой ветки (архивом коммита) и сверены скриптом с подписанными:
видимое равно подписанному образцу — листы, ячейки и их значения, видимые стили, ширины колонок,
закрепление и фильтр, по 330 записей в каждой книге. Все 10 частей архива каждой книги равны по
имени, сжатию, CRC и размеру; отличаются только даты частей в заголовках архива — время сборки,
поэтому суммы файлов разные.

| Книга | sha256 подписанной | sha256 пересобранной |
|---|---|---|
| `sample-full.xlsx` | `23e5a8f213d0510757ff63b7bc8a22952c6480599468b03aea025ee475ae5001` | `95cfdedca91d078e4f5d8d7956520f2082351ef7c03fbf6f4b211da77609e7ca` |
| `sample-tricky.xlsx` | `b0a722e51e05e87b7e9efacadecbac46a78d30c7177a8968f8e3ea7be6bb8134` | `008aaa9e44cfb3c28cba9b9fb35dd46874ad70712ccd5ae9e3af558157ff73b7` |

После предела размера (код `024d235`) обе книги пересобраны ещё раз, 2026-12-15T13:08:48Z: видимое —
по 330 записей — и все 10 частей архива те же, что у подписанных.

## Предел размера файла

Число `xls.SIZE_LIMIT` — 12 МиБ — по пробе 2026-12-15: сборка, проверка стоп-листом и запись книги в
базу одним значением `bytea` через `asyncpg` в одном процессе; допустимо 128 МиБ — половина предела
памяти копии worker. База процесса до сборки — 79 МиБ.

| Файл | Прогонов | Пик после сборки, МиБ | Пик после записи, МиБ |
|---|---|---|---|
| 12,0 МиБ | 4 | 93–95 | 120, 123, 123, 123 |
| 13,0 МиБ | 3 | 95–96 | 126, 126, 126 |
| 15,9 МиБ | 1 | 98 | 135 |

Взято 12: при 13 до допустимого остаётся 2 МиБ. Мерено на машине разработки (macOS), не в
контейнере: пик в контейнере с пределом памяти копии не мерен, эту сверку держит б — тестом джобы
`stack`.

## Assertion digest (ревью ожиданий, не кода)

База: `b1f0ea2` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **121**, из них без ссылки на пример спеки:
**27**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A1012	assert row.pages is not None
A1012	assert read[0] < count * limit, read
A1012	assert read[0] == count * limit, read
A1004	assert xfs is not None
A1004	assert {str(sample.value(cell))[:1] for cell in risky} == set(DANGER)
A1004	assert cell.get("t") == "inlineStr"
A1004	assert int(str(cell.get("s"))) in quoted
A1004	assert not [
A1004	assert expected <= read
A1005	assert "-x\ufffd\ufffd\ufffd\ufffd" in texts
A1005	assert {"\tтаб", "\rстрока", "a\r\nb"} <= texts
A1005	assert {sample.PASSPORT.site, sample.CHECKS[0].basis_text, "ж" * (LIMIT - 1) + "…"} <= texts
A1005	assert sample.ASTRAL * ((LIMIT - 1) // 2) + "…" in texts
A1004	assert "_x0041_" in texts
A1004	assert b">_x005F_x0041_</t>" in sample.parts(body)["xl/worksheets/sheet2.xml"]
A1004	assert f">{written}</t>" in cells.text("A1", text)
A1004	assert sample.shown(written) == text
-	assert cut == kept
-	assert len(cut.encode("utf-16-le")) // 2 <= LIMIT
-	assert "\r" not in xml
-	assert xml.count("&#13;") == 2
-	assert ' s="1"' in xml
-	assert cells.number("B2", number) == f'<c r="B2"><v>{shown}</v></c>'
-	assert cells.column(index) == letters
A1004	assert cells.cell("H2", Decimal(value)) == ""
A1004	assert (line[0], line[7], line[8]) == ("1.1", None, None)
-	assert shown == cells.clean(value)
-	assert len(shown.encode("utf-16-le")) // 2 <= LIMIT
-	assert cells.cell("A1", None) == ""
-	assert cells.cell("A1", "") == ""
-	assert ' s="1"' in cells.text("A1", "\nстрока")
-	assert ' s="1"' not in cells.text("A1", "a\nb")
-	assert cells.cell("H2", value) == ""
-	assert cells.cell("H2", value).startswith('<c r="H2"><v>')
A1009	assert (verdict.ok, verdict.reason) == (False, _at(sheet, cell))
A1009	assert verdict.ok is False
A1009	assert re.fullmatch(_at("Сводка", "A[0-9]+"), str(verdict.reason))
A1009	assert (verdict.ok, verdict.reason) == (False, f"{FOUND} — часть docProps/core.xml")
A1009	assert (verdict.ok, verdict.reason) == (False, f"{FOUND} — часть xl/workbook.xml")
A1009	assert (verdict.ok, verdict.reason) == (True, None)
A1009	assert (verdict.ok, verdict.reason) == (False, _at("Проверки", "P3"))
A1009	assert inspect(body, parse(sample.STOPLIST)).ok
A1009	assert (verdict.ok, verdict.reason) == (False, _at("Страницы", "C2"))
-	assert (verdict.ok, verdict.reason) == (False, "файл не читается")
-	assert (verdict.ok, verdict.reason) == (False, "файл не читается")
-	assert (verdict.ok, verdict.reason) == (False, f"{FOUND} — часть {SHEET}")
-	assert (verdict.ok, verdict.reason) == (False, f"{FOUND} — часть {SHEET}")
-	assert (verdict.ok, verdict.reason) == (False, f"{FOUND} — часть {SHEET}")
-	assert (verdict.ok, verdict.reason) == (False, f"{FOUND} — имя части архива")
A1010	assert parse(sample.STOPLIST).found(text) is True
A1010	assert parse(sample.STOPLIST).found(text) is False
A1010	assert parse("zzрф\n").found("azzрфa") is True
A1010	assert str(refused.value) == "стоп-лист не задан: строка 2 — неизвестная разметка"
-	assert "zz" not in shown
A1010	assert parse(f"{entry}\n").found(text) is True
A1010	assert (parse(f"{entry}\n").found(f"a{entry}"), parse(f"{entry}\n").found("a.zzw")) == (
A1010	assert parse(sample.STOPLIST).found(_quoted("/zzканарейка", times)) is True
A1010	assert parse(sample.STOPLIST).found(_quoted("/zzканарейка", 4)) is False
A1010	assert parse("zzиван zzпетров\n").found(text) is True
A1000	assert lines[0] == CHECK_HEAD
A1000	assert len(lines) == 1 + len(sample.CHECKS)
A1000	assert line[:7] == [
A1000	assert line[7:10] == [check.value, check.threshold, check.unit]
A1000	assert line[10:14] == expected
A1000	assert line[14:] == [check.detail, check.recommendation]
A1000	assert site
A1000	assert all(len(line) <= 10 or line[10:14] == [None] * 4 for line in site)
A1000	assert cells["H2"].get("t") is None
A1000	assert cells["H2"].findtext(f"{sample.MAIN}v") == "0.8"
A1000	assert cells["I2"].findtext(f"{sample.MAIN}v") == "2.5"
A1000	assert cells["K3"].findtext(f"{sample.MAIN}v") == "12"
A1001	assert pairs["Сайт"] == "example.test"
A1001	assert pairs["Номер аудита"] == 42
A1001	assert (pairs["Набор проверок"], pairs["Версия набора"]) == ("Базовый", 3)
A1001	assert (pairs["Редакция справочника"], pairs["Режим"]) == (7, "экономный")
A1001	assert (pairs["Язык"], pairs["Страна"]) == ("ru", "KZ")
A1001	assert (pairs["Файл собран (UTC)"], pairs["Версия файла"]) == ("2026-12-11 10:00:00", 1)
A1001	assert pairs["Скрыто ячеек"] == 0
A1001	assert (pairs["Оценка сайта"], pairs["Проверено"], pairs["Всего проверок"]) == (58, 4, 6)
A1001	assert [pairs[words[s]] for s in ("ok", "attention", "error", "no_data")] == [2, 1, 1, 2]
A1001	assert lines[head + 1 :] == [
A1001	assert list(found)[:2] == ["Сводка", "Проверки"]
A1001	assert _pairs(found["Сводка"])["Скрыто ячеек"] == sum(1 for _ in sample.page_rows()) > 0
A1001	assert line == ["Оценка сайта", "—", NO_SCORE]
A1002	assert lines[0] == PAGE_HEAD
A1002	assert [line[:4] for line in lines[1:]] == [
A1002	assert {line[3] for line in lines[1:]} == {words["error"], words["attention"], words["no_data"]}
A1002	assert key == sorted(key)
A1002	assert own == check.pages.error + check.pages.attention + check.pages.no_data
A1003	assert names == ["Страницы", "Страницы 2", "Страницы 3"]
A1003	assert [r for r, _ in numbered["Страницы"]] == list(range(1, 11))
A1003	assert numbered["Страницы 2"][1][0] == 2
A1003	assert numbered[name][0][1] == PAGE_HEAD
A1003	assert len(numbered[name]) <= 10
A1003	assert joined == whole[1:]
A1002	assert sheet.freeze_panes == "A2"
A1002	assert sheet.auto_filter.ref == f"A1:H{sheet.max_row}"
A1000	assert sorted(widths) == list(range(1, len(head) + 1))
A1000	assert min(texts) > max(others)
A1000	assert sorted(_widths(found["Сводка"])) == [1, 2, 3, 4, 5]
A1000	assert [title for title in head if by_title[title] < len(title)] == []
A1000	assert by_title[title] >= max(len(word) for word in listed.values()), title
A1012	assert inspect(build(sample.full()), parse(sample.STOPLIST)).ok
A1012	assert list(tmp_path.iterdir()) == []
A1006	assert not [name for name in found if any(word in name.lower() for word in banned)]
A1006	assert "spreadsheetml.sheet.main+xml" in types
A1006	assert "macroEnabled" not in types
A1006	assert b"definedName" not in found["xl/workbook.xml"]
A1006	assert not [name for name, part in found.items() if b"hyperlink" in part.lower()]
A1006	assert core.findtext("{http://purl.org/dc/elements/1.1/}creator") == "AI GEO Audit"
-	assert book.sheetnames == ["Сводка", "Проверки", "Страницы", "Страницы 2", "Страницы 3"]
-	assert len(book.defined_names) == 0
-	assert list(head) == CHECK_HEAD
-	assert book["Проверки"].freeze_panes == "A2"
-	assert book["Проверки"].auto_filter.ref == f"A1:P{1 + len(sample.CHECKS)}"
A1810	assert str(refused.value) == TOO_LARGE
A1810	assert sample.parts(build(sample.full(), size_limit=len(whole))) == sample.parts(whole)
A1810	assert str(refused.value) == TOO_LARGE
A1810	assert 0 < read[0] < total
A1810	assert list(tmp_path.iterdir()) == []
A1810	assert 0.8 < read[0] * entropy / SIZE_LIMIT < 1.1
```

Примеры спеки (`delivery/active/spec.md`): A1000 A1001 A1002 A1003 A1004 A1005 A1006 A1007 A1008 A1009 A1010 A1011 A1012 A1013 A1014 A1015 A1016 A1024 A1710 A1810.

Привязаны к примерам: **A1000 A1001 A1002 A1003 A1004 A1005 A1006 A1009 A1010 A1012 A1810**. Остальные 27 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 27

## Ревью рисковых мест

Чтение 2026-12-15: третья проверяющая и r4 — на `9653c4e`, замечания закрыты в ветке; предел размера —
r5 на `d06b758`, «да»: свой прогон 89 из 89 и шесть ручных порч, пять красные, шестая — предел без размера
записи — лишнего файла не выпускает. Код вершины сдачи тот же. Спеку и утверждения предела прочла ведущая.

- **безопасность** — гейт поднял слово `AUTHOR`: это имя сервиса в свойствах книги, входа и прав в
  диффе нет. Что может сломаться по сути: в файл для клиента попадёт запись стоп-листа или формула.
  Где держится:
  - запись судит одно место, `StopList.found`: текст как есть, проценты до трёх раз, `+` пробелом,
    второй вид домена; `readback.inspect` проходит им текст и атрибуты всех частей архива и их
    имена. Не прошло — «не выпущен», запись в причине не печатается;
  - текст, который таблица приняла бы за формулу, `cells.text` пишет строкой со стилем
    `quotePrefix`; формул писатель не пишет;
  - DTD в части книги — отказ `_refuse_doctype`, «файл не читается»;
  - пустой стоп-лист — отказ `StopListError`, а не выпуск без проверки.
- **производительность** — что может сломаться: большая книга займёт память копии worker. Где
  держится: `_Bounded` останавливает сборку на записи, что перешла бы `SIZE_LIMIT`, поток страниц
  дальше не читается (A1810); страницы читаются один раз. Числа — в разделе «Предел размера файла».
  `re.compile` — три образца в `cells.py` и `readback.py`: вложенных повторов в них нет, время
  разбора растёт с длиной текста линейно — по чтению образцов, не по замеру. В контейнере пик не
  мерен: это сверяет б.
- **интеграция** — риска нет, потому что `urllib` — это `urllib.parse.unquote`, разбор строки;
  сети, внешних вызовов и базы в диффе нет.
- **деньги** — риска нет, потому что денежного кода в поставке нет: в общем диффе запроса класс поднял код
  права `billing` в тесте `rights.test.tsx` экрана Ч2.4. Цен, платежей и сумм книга не считает.
- **новый модуль** — `reports/`: его не импортирует ни один модуль `src` вне него, процессы api и
  worker — тоже. Выпуск книги — этап Ч5.6в.

## Harness metrics (this shipment)

<!-- scripts/delivery_metrics.py --base b1f0ea2 на вершине до сдачи; ручные поля — исполнитель -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 16 code (+8 outside breakers §3.4, с `INDEX.md` коммита сдачи — +9) / +2136/-0 (net +2136) |
| commits | 17 до сдачи и коммит сдачи |
| time_to_accepted_spec | 0.0h по скрипту: спека подписана владельцем 2026-12-14T11:04:46Z до открытия; предел размера — его слово 2026-12-15T12:58:48Z |
| rework_after_done | 0 — сдача одна |
| harness_hardened | yes — backend/tests/measure_book.py, backend/tests/reports_sample.py, backend/tests/test_reports_cells.py, backend/tests/test_reports_readback.py (новые оракулы) |
| implement_retries | 1 — гейт сложности на обработчиках разбора листа → класс `_Sheet` (`ace3480`); задуманное красное тестов не в счёте |
| verify_fails_before_green | 2 — чтение третьей проверяющей: перевод строки в начале, число вне `double`, запись вне ячеек → `bdba0a9`, `ace3480`; чтение r4: `README.md` отстал от кода → `88ae677`. CI вершины сдачи ещё не было |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Убрано исполнителем 2026-12-15: контейнер пробы записи, томов Docker до и после — одинаково; книги
проб и черновые клоны. Бандлы прежних вершин — по слову ведущей; рабочая копия, ветка и бандл
вершины сдачи — до её слова «опубликовано».
