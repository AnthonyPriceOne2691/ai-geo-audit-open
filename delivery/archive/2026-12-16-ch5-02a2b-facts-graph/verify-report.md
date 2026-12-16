# Verify report — Ч5.2а2 «Факты в базе» и Ч5.2б «Граф и поставщик»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-16T09:57:28Z)

## Прогоны

- С базой, основа e6067414, at=2026-12-16T11:05:07Z, вершина 5a6fdaaa: файлов 88 из 323, набор по
  тронутым путям; тестов 2481, все прошли, пропусков нет. Набор `chromium` не входил.
- Проба с одним движком на процесс, как у фикстур цепочки, at=2026-12-16T11:16:42Z: прежний
  `store.py` — `test_written_batch_is_released` без очистки кеша зелёный, с очисткой красный; новый
  — зелёный в обоих случаях.
- Память поставщика, `tracemalloc`, на машине с базой, at=2026-12-16T11:16:57Z: 13 страниц с JSON-LD
  у предела в 8 МиБ, пачки по 3 — прирост `pages()` 33 МиБ; проход разбора и первый проход — пик 42.
- С базой, основа e6067414, at=2026-12-16T10:36:48Z, вершина f44381c5: файлов 88 из 323, тестов 2481
  — прошло 2479, упали 2: `test_judged_batch_is_released` и `test_written_batch_is_released`.
  Причина — SQLAlchemy держала пачку; правка — `36795be8`.
- Проба без базы, at=2026-12-16T10:54:22Z: мост с ответом — живых пачек 0, 1, 1, со словарём
  вызывающего — 0, 0, 0; кеш запросов со значениями в INSERT — одна и после сборки мусора, с доводом
  — ни одной.
- С базой, прежняя основа, at=2026-12-15T17:23:27Z, вершина 4308103: файлов 61 из 263, тестов 1607 —
  прошло 1606, упал 1. Упавший — `test_a1146_audit_with_facts_is_not_deleted`: удаление аудита
  первым отклонял ключ журнала смен статуса, а не ключ фактов. Тест снимает ключ журнала в той же
  транзакции, как тест страниц.
- С базой, at=2026-12-15T17:26:57Z, код 64b9f97: файлов 6 из 263 — граф, пределы, проход, запись,
  поставщик, таблица; тестов 70, все прошли.
- Память графа, `tracemalloc`, выдуманный сайт в 2000 страниц по 300 ссылок,
  at=2026-12-15T17:26:22Z: строки ссылок — 51 МиБ, номера — 2 МиБ; 5000 страниц по 300 ссылок на
  номерах — 5 МиБ.
- Память прохода разбора, контейнер Linux с лимитом 256 МиБ на базовом образе worker, пачка — две
  страницы с JSON-LD у предела и страница в 10 МиБ со знаком вне BMP. Код с пачками в 8 МиБ,
  at=2026-12-16T08:29:37Z: снят по лимиту на первой, код 137. Нынешний, at=2026-12-16T09:05:02Z:
  семь форм третьей страницы, 12 пачек в двух запусках, пик на 81 МиБ выше импорта, с модулями
  worker, около 98 МиБ, — около 179; самая тяжёлая форма — незакрытые теги с разными именами. До
  правки по третьему чтению r4 — 114 и около 212. Это худшая из проверенных форм, а не доказанный
  предел. Настройки — заглушкой; запись в базу и чтение поставщика в замер не вошли.
- Формы одной страницы в 2 МиБ знаков, пик `tracemalloc` на машине, at=2026-12-16T09:13:00Z, 22
  формы: слова, узлы и теги без конца, ссылки, заголовки, метатеги, Microdata, атрибуты и прочие —
  от 5 до 38 МиБ. Тяжелее прочих — незакрытые теги с разными именами, 38, Microdata, 33, сущности,
  32. До правки по третьему чтению r4 заголовок из узлов давал 71, разные имена — 57.
- Без базы, основа 5045e7c0, at=2026-12-16T09:03:11Z: граф 22, пределы 20, разметка 12, страница 25,
  индексируемые 2, robots 16, кодировки 96, открытые элементы 1, ссылки страницы Ч4.3в 62 — все
  прошли.
- Полный набор судит CI запроса.

## Исполнение рисковых путей

- `backend/migrations/versions/`: прогнал `pytest tests/test_facts_table.py` на настоящем Postgres —
  ревизия 0025 над головой 0024, `alembic check`, откат и снова вверх; таблица снята и заведена,
  аудит на месте (A1146, `test_a1146_facts_revision`) at=2026-12-16T11:05:07Z. Прогон файла на
  вершине 5a6fdaaa — 18 тестов, все прошли. Под ролью миграций ревизию кладёт джоба `stack` CI.
  Номер — следующий за головой main на день слияния.

## Чтение риска

Проверяющая r4, 2026-12-15 и 2026-12-16: «да», [П] 0, [М] 0 на коде `570e82d2` и на бумагах `2467c66e`.
До того вернула три вершины: `72ddde9` — [П] 2, [М] 5; `1a4474b1` — [М] 2; `2f0ca8f8` — [М] 3. Все
закрыты тестом и правкой. После «да» ветка перенесена на новую основу: код фактов, проверок и обхода
байт в байт прежний, у ревизии сменилась только прежняя голова; строку ревизии, цепочку и списки
очистки r4 прочла на `f44381c5`. Прогон с базой на этой вершине дал два красных о памяти, и «да» r4
сняла. Правку — `36795be8`, `store.py` и `supplier.py` — прочла заново: «да» на
`5a6fdaaa` после зелёного повтора. Её же находка, [П]: на цепочке с одним движком тестов на процесс
`test_written_batch_is_released` был слеп — закрыто в `5a6fdaaa`. Условие r4: тот же тест зелёный в CI
запроса, на основе с таким движком; красный там — «да» снято.

## Найдено и закрыто в поставке

- Срок задачи внутри разбора страницы записывался ей причиной сбоя, и задача шла дальше. Теперь он
  выходит к исполнителю.
- Страница, на которую ведут через перенаправление, считалась «без входящих»: ложная ошибка сайту.
- Меню было пустым у сайта, где главная только перенаправляет.
- Память разбора: страница в 2 МиБ из пустых списков JSON-LD, узлов в один знак или тегов с разными
  именами весила в десятки раз больше себя. Объекты JSON-LD — до 8 МиБ, текст — буфером, имена —
  номерами; пачки — по весу тел и фактов.
- ISO-2022-JP с незакрытой последовательностью на стыке кусков роняла страницу: такое тело читается
  целиком.
- Тест удаления аудита с фактами ловил ключ журнала смен статуса, а не ключ фактов.
- Отданная пачка фактов жила до конца чтения следующей: `greenlet_spawn` держит прошлый ответ
  `await_only`. Поставщик пишет пачку в свои словари, ответа нет. Красный тест —
  `test_judged_batch_is_released`.
- Факты первой записанной страницы жили столько же, сколько движок: кеш запросов SQLAlchemy держит
  первый INSERT вместе со значениями. Запрос теперь без значений, строка идёт доводом. Красный тест
  — `test_written_batch_is_released`.

## Известно

- Замеры памяти — разбор в контейнере без базы и поставщик на машине с базой, одной формой страниц.
  Полный пик копии worker покажет первый прогон на сервере, порог тревоги — 224 МиБ из 256. По счёту
  r4 путь с двумя видами фактов по 1 МиБ — до 85 МиБ поверх модулей; второй вид придёт с браузером,
  тогда его мерят в контейнере.
- В запросе №76 цепочки из двух тестов красным был один. Там движок тестов один на процесс, и кеш,
  прогретый соседними тестами, скрывал удержание первой страницы; причину назвала r4. Тест теперь
  начинает с пустого кеша. На основе с таким движком он впервые пойдёт в CI запроса.
- Тот же приём — значения в `insert().values()` — есть в `audits/page_store.py`: вывод по коду,
  пробы не было. Поставка этого файла не трогает.
- 179 МиБ — самая тяжёлая из проверенных форм, а не доказанный предел.
- Проход разбора и поставщик в бою ещё никто не зовёт: этапы вносит та из поставок, что сливается
  последней (`decisions.md`).
- Предупреждение ворот «примеры появились позже тестов» об A1137: спека переехала в архив со сдачей
  Ч5.2а1 и вернулась сюда копией; подписана 2026-12-11T16:12:17Z.

## Утверждения без номера примера

Без номера — 50 из 128. Откуда ожидание, по группам:

- **Память и пределы — 19.** П. 5, 9, 10 и 14 спеки.
  - `test_facts_limits.py` — 8: объекты JSON-LD до 8 МиБ в памяти, объект тяжелее снят со всеми после
    него, словарь до 1 МиБ, обычный каталог цел и без признака. Порог пика стоит между замерами
    прежнего и нынешнего кода; формы «мелкие куски» на прежнем были красными.
  - `test_facts_graph.py` — 3: строк ссылок граф не держит, счёт `uncrawled` стоит на пределе.
  - `test_facts_parse_pass.py` — 3 и `test_facts_supplier.py` — 4: состав пачек выписан в параметрах
    теста по счёту и весу его страниц; страница тяжелее предела идёт одна; отданная пачка отпущена до
    чтения следующей. Итог пачками сверяется с итогом одной пачкой.
  - `test_facts_markup.py` — 1: Microdata — первые 100 и признак.
- **Сверка с простым образцом — 11.** Ожидание даёт другой, простой код: открытые элементы — список
  имён (4, `test_crawl_elements.py`), декодирование кусками — декодирование целиком (3,
  `test_facts_decode.py`), пробелы — `split` и склейка (1), дайджест длинного текста — разный у
  разных текстов и один при разном регистре (2). Имена Microdata — по п. 4 (1).
- **Граф и индексируемые — 8.** П. 10: входящая через цепочку перенаправлений, цель приоритетного —
  не сирота, без главной глубин нет (4). П. 11: причины по порядку, свои слова у каждого исхода (4).
- **Поставщик — 8.** П. 12–14: меню главной, что перенаправляет (1), и круг из двух перенаправлений
  — меню пусто (1); отказ вне `greenlet_spawn` до чтения (1); два аудита одного сайта держат свои
  факты и счёт (4); заготовка тестов дошла до конца прохода (1).
- **Разбор не бросает — 2.** П. 1 и 6: любые байты и заголовки — словарь без потерь через JSON, до
  1 МиБ.
- **Срок задачи — 2.** П. 9: срок выходит к исполнителю, строки сбоя нет, следующий запуск страницу
  разбирает.

Снятых и переименованных тестов нет.

## Ревью рисковых мест

- деньги (`price`): риска нет, потому что трат и цен в коде поставки нет: слово — ключ товара в
  образцах разметки тестов, `test_plain_catalog_is_kept_whole` и `test_microdata_scopes`.
- транзакция БД (`session.begin`, `commit`, `rollback`): пачка пишется одной транзакцией под сверкой
  `hold` — задача потеряла аудит, и строк нет (A1145). Разбор идёт вне транзакции. `store` фиксаций
  не делает — их ставит вызывающий. Что может сломаться: две задачи на одном аудите; их разводит
  `hold`.
- производительность (`.all()`, `json.dumps`, `re.compile`): `.all()` в `parse_pass` — по запросу с
  `LIMIT` пачки; `json.dumps` меряет вес фактов одной страницы; регулярные выражения линейны по
  длине. Граф держит массивы целых. Риск, который остаётся: полный пик копии worker не измерен.
- цепочка гейтов (`scripts/lint/`): из `dead-code-allowed.json` сняты три строки — коду нашлись
  вызовы; новых исключений нет. Слой `facts` встал рядом с `reports` в `.importlinter`.
- общий код со ссылками обхода: `OpenElements` в `crawl/elements.py` переписан на номера имён; его
  сверяют 62 теста ссылок и случайные последовательности против простого списка.
- новый модуль: `parse_pass`, `store`, `graph`, `indexable`, `supplier`, `models`, ревизия
  `0025_audit_page_facts` — разобраны выше; `0026_*` и `0027_*` — сдвинутые номера проб цепочки.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T11:23:44Z на `3d54f1e`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: r4, 2026-12-16.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

Вердикт кладёт ведущая: числа прогона с базой и «да» чтения риска. Условие — зелёный CI запроса.

## Assertion digest (ревью ожиданий, не кода)

База: `e6067414` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **128**, из них без ссылки на пример спеки:
**50**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A1155	assert said(evaluate(check_row(row), rules={row: rule}, facts=facts, marks={}))[0] is (
A1155	assert facts.asked == [PageSet.INDEXABLE, PageSet.RECORDED]
-	assert elements.push(tag) == depth
-	assert elements.close(tag) == found
-	assert [elements.inside(name) for name in TAGS] == [name in plain for name in TAGS]
-	assert len(elements.stack) == len(plain)
-	assert decode_mod.decode(body, headers, len(whole)).text == whole
-	assert whole.startswith(start) and 100 < len(start) <= 100 + 2 * 7
-	assert (found.text, found.charset) == (body.decode("iso2022_jp", "replace"), "iso2022_jp")
A1147	assert [graph.node(path) for path in ("/", "/a", "/b", "/c", "/d", "/q")] == [
A1147	assert (graph.node("/none"), graph.uncrawled) == (None, 0)
A1148	assert (depths(first, "/old", "/new"), first.node("/z"), first.uncrawled) == ([1, 1], None, 1)
A1148	assert first.node("/new") == Node(depth=1, inbound=1, orphan=False)
A1148	assert depths(second, "/a", "/old", "/new") == [1, 1, 1]
A1148	assert second.node("/new") == Node(depth=1, inbound=2, orphan=False)
A1148	assert [graph.node(path) for path in ("/new", "/gone", "/r1", "/r2")] == [
A1148	assert [graph.node(path) for path in ("/ru/", "/about/")] == [
-	assert graph.node("/c") == Node(depth=1, inbound=1, orphan=False)
-	assert [graph.node(path) for path in ("/d", "/q/")] == [
-	assert [graph.node(path) for path in ("/a", "/b")] == [
-	assert (empty.node("/"), empty.uncrawled) == (None, 0)
A1930	assert [graph.node(path) for path in ("/", "/a", "/b", "/q")] == [
A1930	assert (graph.orphans, graph.uncrawled) == (None, 1)
A1931	assert graph.node("/b") == Node(depth=None, inbound=0, orphan=True)
A1931	assert (graph.orphans, graph.uncrawled) == (1, 1)
-	assert (graph.node(paths[0]), peak < 2 * MIB) == (Node(None, 299, False), True)
-	assert link_graph(pages, priority=[], whole=True).uncrawled == 2
-	assert link_graph([*pages, read("/b", "/z")], priority=[], whole=True).uncrawled == 2
A1932	assert links_whole(**{**seen, **page}) is whole
A1149	assert found == [
-	assert reasons("/x", Outcome.READ, both) == ["noindex", "canonical на другую страницу: /b"]
-	assert reasons("/x", Outcome.READ, two) == []
-	assert (reasons("/x", Outcome.READ, page("")), reasons("/x", Outcome.READ, None)) == ([], [])
-	assert words == {
-	assert [item["@type"] for item in kept] == [f"T{i}" for i in range(len(kept))]
-	assert (f["json_ld"]["types"], f["cut"]) == ([f"T{i}" for i in range(4)], ["JSON-LD"])
-	assert 0 < len(kept) < 4 and size(f) <= DICT_MAX
-	assert peak < 30 * 1024 * 1024, peak / 1024 / 1024
-	assert (kept, f["json_ld"]["types"], f["cut"]) == (["A", "B"], ["A", "B", "C"], ["JSON-LD"])
-	assert (f["json_ld"]["items"], "cut" in f, size(lists) > 512 * 1024) == (lists, False, True)
-	assert (f["words"], "текст" in f.get("cut", [])) == (count, False)
-	assert peak < limit * 1024 * 1024, peak / 1024 / 1024
-	assert squeezed(sample) == " ".join(sample.split())
-	assert ends[0] != ends[1]
-	assert facts((text + "раз").upper())["text_digest"] == ends[0]
-	assert json.loads(text) == found
-	assert len(text.encode()) <= DICT_MAX
A1137	assert facts(PRODUCT)["microdata"] == [
-	assert facts(page).get("microdata") == items
-	assert (len(found["microdata"]), found["cut"]) == (100, ["Microdata"])
A1143	assert (first, second, len(parsed), len(calls)) == (PassEnd.FINISHED, PassEnd.FINISHED, 2, 2)
A1143	assert sorted(rows) == [("/", "raw"), ("/a", "raw")]
A1143	assert {row["version"] for row in rows.values()} == {FACTS_VERSION}
A1143	assert (root["titles"], root["links"]["internal"]) == (["Главная"], ["/a"])
A1143	assert rows["/a", "raw"]["facts"]["titles"] == ["A"]
A1144	assert ended == PassEnd.FINISHED
A1144	assert {path: (row["facts"] is None, row["failure"]) for (path, _), row in rows.items()} == {
A1144	assert [(r.audit, r.pages, r.failures) for r in records] == [  # type: ignore[attr-defined]
A1144	assert MARK not in caplog.text
-	assert [(r.ended, r.pages, r.failures) for r in records] == [  # type: ignore[attr-defined]
-	assert (left, ended, sorted(await facts_rows())) == ({}, PassEnd.FINISHED, [("/", "raw")])
-	assert (ended, len(kept), alive) == (PassEnd.FINISHED, 3, [0, 0, 0, 0])
A1145	assert (ended, await facts_rows()) == (PassEnd.STOPPED, {})
A1145	assert (ended, sorted(await facts_rows()), len(asked)) == (PassEnd.STOPPED, [("/", "raw")], 2)
-	assert (ended, seen) == (PassEnd.FINISHED, turns)
-	assert sorted(path for path, _ in await facts_rows()) == ["/", "/a", "/b"]
A1145	assert (left, ended, len(calls)) == ({}, PassEnd.FINISHED, 2)
A1145	assert sorted(rows) == [("/", "raw"), ("/a", "raw")]
A1146	assert (ended, [url.rsplit(".org", 1)[1] for url in calls]) == (PassEnd.FINISHED, ["/"])
A1146	assert (root["version"], root["facts"]["titles"], root["written_at"] > T0) == (
A1146	assert (rows["/a", "raw"]["facts"], rows["/a", "raw"]["written_at"]) == ({}, T0)
A1146	assert written == [True, True, True, True, False, True, True, True]
A1146	assert raw == [
A1146	assert rendered == [("/", {"words": 2})]
A1146	assert sorted(rows) == [
A1146	assert (rows["/b", "raw"]["version"], rows["/b", "raw"]["written_at"] > T0) == (
A1146	assert (rows["/c", "raw"]["version"], rows["/c", "raw"]["facts"]) == (newer, {"words": 9})
A1146	assert (rows["/d", "raw"]["facts"], rows["/d", "raw"]["failure"]) == (None, REASON)
A1146	assert [(outcome, sent) for outcome, sent, _ in seen] == [
A1146	assert (kept, sorted(path for path, _ in await facts_rows())) == (
-	assert await parse_pages(sessions(engine), number, job(1), stop=never) is PassEnd.FINISHED
-	assert (empty.site(), empty.priority()) == (None, ("/",))
A1152	assert (facts.site(), await listed(facts, ALL)) == (None, [])
A1150	assert [found[path].get("same_title") for path in ("/a", "/b", "/c", "/d")] == [1, 1, 0, None]
A1150	assert (found["/d"]["indexable"], found["/d"]["not_indexable"]) == (False, ["noindex"])
A1151	assert [path for path, _ in indexable] == ["/", "/a", "/e", "/f"]
A1151	assert [path for path, _ in recorded] == ["/", "/a", "/e", "/f", "/x"]
A1151	assert (found["/e"], found["/f"]) == (None, None)
A1151	assert (a["titles"], a["rendered"], a["outcome"], a["status"], a["final_path"]) == (
A1151	assert (a["depth"], a["inbound"], a["orphan"], a["indexable"], a["redirects"]) == (
A1151	assert (x["outcome"], x["status"], x["not_indexable"], "titles" in x) == (
A1152	assert facts.priority() == ("/b", "/zz")
A1152	assert [(path, None if seen is None else seen["titles"]) for path, seen in priority] == [
A1152	assert await listed(facts, SAMPLE) == []
A1153	assert facts.site() == {
A1153	assert (found["/old"]["redirects"], found["/old"]["final_path"], found["/new"]["depth"]) == (
A1153	assert (found["/a"]["in_menu"], found["/b"]["in_menu"], found["/d"]["orphan"]) == (
A1148	assert site is not None
A1148	assert (site["menu"], site["orphans"], site["no_depth"]) == (["/about"], 0, 0)
A1148	assert (found["/ru/"]["depth"], found["/ru/"]["orphan"]) == (0, False)
A1148	assert {path: seen["in_menu"] for path, seen in found.items()} == {
-	assert site is not None
-	assert (site["outcomes"], site["menu"]) == ({"redirect": 2}, [])
A1930	assert {"inbound", "orphan"}.isdisjoint(found["/b"])
A1930	assert (found["/a"]["inbound"], found["/a"]["orphan"]) == (1, False)
A1930	assert facts.site() == {
A1931	assert (found["/b"]["inbound"], found["/b"]["orphan"]) == (0, True)
A1931	assert site is not None
A1931	assert (site["orphans"], site["uncrawled"]) == (1, 1)
-	assert (facts.site(), await listed(facts, ALL)) == expected
-	assert (first, second) == (batches, batches)
-	assert expected[1][3][1]["depth"] == 1 and expected[1][1][1]["same_title"] == 2
-	assert ([path for path, _ in found], len(kept), alive) == (["/", "/a", "/b"], 3, [0, 0, 0])
A1154	assert [(seen.page, seen.finding.status) for seen in verdict.pages] == [
A1154	assert (verdict.finding, verdict.tally) == (
-	assert await parse_pages(sessions(committed), number, job(2), stop=never) is PassEnd.FINISHED
-	assert [
-	assert [(path, seen["titles"], seen["inbound"]) for path, seen in again.items()] == [
-	assert again == before
A1146	assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
A1146	assert (head, TABLE in made) == (dbtools.HEAD, True)
A1146	assert (down_head, TABLE in left, kept) == (BELOW, False, [10])
A1146	assert (head_again, TABLE in made_again) == (dbtools.HEAD, True)
A1146	assert (TABLE in schema.metadata.tables, f"{TABLE}.view" in enums) == (True, True)
A1146	assert models.model_problems(schema.metadata) == []
A1146	assert await models.enum_drift(conn, schema.metadata) == []
A1146	assert await verdict(*BASE, OWNER, *rows) == expected
A1146	assert (refused, left) == ("fk_audit_page_facts_audit_id_audits", 1)
```

Примеры спеки (`delivery/active/spec.md`): A1130 A1131 A1132 A1133 A1134 A1135 A1136 A1137 A1138 A1139 A1140 A1141 A1142 A1143 A1144 A1145 A1146 A1147 A1148 A1149 A1150 A1151 A1152 A1153 A1154 A1155 A1930 A1931 A1932.

Привязаны к примерам: **A1137 A1143 A1144 A1145 A1146 A1147 A1148 A1149 A1150 A1151 A1152 A1153 A1154 A1155 A1930 A1931 A1932**. Остальные 50 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 50

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base e6067414 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 42 code (+8 outside breakers §3.4) / +3151/-115 (net +3036) |
| commits | 43 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 (handoff not declared yet) |
| harness_hardened | yes — backend/tests/facts_db.py (новый оракул), backend/tests/test_crawl_elements.py (новый оракул), backend/tests/test_facts_graph.py (новый оракул), backend/tests/test_facts_indexable.py (новый оракул) |
| implement_retries | n/a — журнал сессии implement не сохранён; по коммитам правки `fix` и `perf`: память прохода и графа, отпущенная пачка, перенаправления и срок задачи, стык кусков, глубины и заголовок |
| verify_fails_before_green | 5 — чтение риска на `72ddde9` ([П] 2, [М] 5), `1a4474b1` ([М] 2) и `2f0ca8f8` ([М] 3); прогон с базой 2026-12-15T17:23:27Z — тест удаления аудита с фактами; прогон с базой 2026-12-16T10:36:48Z — два теста об отпущенной пачке, один из них красный и в запросе №76 цепочки |
| est_token_or_cost | n/a — расход сессии поставка не считает |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Убрано исполнителем

- снято: контейнеры замеров, черновики переносов, архивы красных прогонов;
- после слияния: рабочая копия с веткой, временные ссылки, бандлы прежних вершин.
