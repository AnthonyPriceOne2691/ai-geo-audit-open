# Verify report — Ч5.2а1 «Разбор страницы»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T18:04:17Z)

Дайджест пересобран ведущей на `389ba74`: 65 строк, 16 без номера примера, совпал с отчётом побайтно. К 62 строкам,
принятым 2026-12-14T09:07:36Z, добавились три строки A1932 — ожидания из примера спеки.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T18:04:17Z на `389ba74`: меньше спеки нет — примеры A1130–A1136,
A1138–A1142 и A1932 с тестами, остальные примеры общей спеки — у следующей поставки Ч5.2; чтение
риска — «да» на `389ba74`. Условие — зелёный CI запроса.

## Ревью рисковых мест

Чтение третьей проверяющей, 2026-12-14, вершина 68f5aa3 против базы 3112aa4, без своих прогонов.

- **производительность** — `json.loads` в `markup._load`: вложенность считается до разбора
  (`DEPTH_MAX` 64), скрипт сверх `SCRIPT_MAX` пропускается, `NaN` и бесконечность отвергаются.
  `json.dumps` в `page._size` и `_fit`: словарь до `DICT_MAX`, урезка с конца, циклы конечны.
  Регулярки на чужом тексте линейны: `_TOKENS` с захватом без возврата, `_NUMBER`, `_WORD`,
  `_REFRESH`; `_META` смотрит только первые 1024 байта. Метку кодировки `decode._codec` берёт
  только из `WHATWG` (36 кодировок стандарта, кодеки стандартной библиотеки на C) и `AS_BROWSER`,
  иное — следующий источник. До правки метка пропускала любой текстовый кодек Python. `punycode`
  бросал `UnicodeDecodeError` и рос квадратично: проба на коде до правки — 20 000 знаков за
  0,021 с, 40 000 за 0,08 с, 80 000 за 0,28 с. Тест `test_python_only_codec_falls_to_default` —
  `punycode`, `utf-7`, `unicode_escape`, `raw_unicode_escape` в заголовке и в `<meta>`; на
  прежнем `decode` 16 тестов красные. `test_whatwg_codec_reads_from_header` проходит по всему
  списку.
- **безопасность** — класс поднят словом `authors` (ссылки `rel="author"` в `collect` и `page`):
  входа, прав и секретов в диффе нет. Чужой ввод разобран в строке выше.
- **интеграция** — `urlsplit` из `urllib.parse` в `page.py` только разбирает адреса, запросов
  нет. Адреса идут через `_address` Ч4.3в, только `WEB_SCHEMES`; от внешних ссылок хранятся хост
  и число. Когда этап пойдёт по `canonicals`, `hreflang`, `scripts` чужой страницы, ходить можно
  только транспортом защиты обхода — на будущее, Ч5.2б и правила.
- **деньги** — слово «Цена» стоит в строке теста `test_facts_page.py` (счёт чисел): риска нет,
  денег в коде нет.
- **новый модуль** — `facts/*` и `crawl/elements.py` — функции без состояния между страницами.
  `OpenElements` и `attr_map` вынесены из `links.py`, поведение то же. Строки фактов чистит
  `_strings` (NUL, одиночные суррогаты) и в JSON-LD — `jsonb` их примет.

## Assertion digest (ревью ожиданий, не кода)

База: `fa4895d` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **65**, из них без ссылки на пример спеки:
**16**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A1131	assert (f["titles"], f["charset_from"]) == (["Привет"], source)
A1131	assert (f["charset"], f["charset_from"], f["titles"]) == ("koi8-r", "meta", ["Привет"])
A1131	assert (f["titles"], f["charset_from"]) == (["a\ufffd\ufffdb"], "default")
-	assert (f["charset_from"], f["titles"]) == ("default", ["Привет"])
-	assert (f["charset"], f["charset_from"], f["titles"]) == ("utf-8", "default", ["a-�"])
-	assert (f["charset"], f["charset_from"]) == (name, "header")
-	assert (f["charset"], f["charset_from"]) == (charset, "header")
-	assert (f["charset"], f["titles"]) == ("cp1252", ["€ 5"])
A1141	assert {"текст", "ссылки", "скрипты"} <= set(f["cut"])
A1141	assert f["cut"].index("текст") < f["cut"].index("ссылки") < f["cut"].index("скрипты")
A1141	assert len(json.dumps(f, ensure_ascii=False).encode()) <= 1024 * 1024
A1932	assert f.get("cut", []) == cut
A1932	assert (links["internal"], links["menu"]) == (["/a", "/m"], ["/m"])
A1932	assert (links["external"]["count"], len(links["external"]["hosts"])) == (hosts, 100)
A1142	assert "\x00" not in dumped and "\\u0000" not in dumped
A1142	assert f["titles"] == ["дватри"]
A1142	assert json.loads(dumped) == f
A1142	assert f["words"] >= 1
-	assert time.monotonic() - started < 10
-	assert len(paths) < LINKS
-	assert (kept, f["json_ld"]["types"], f["cut"]) == (paths[: len(kept)], ["A"], ["ссылки"])
-	assert 0 < len(kept) < len(paths) and size(f) <= DICT_MAX
-	assert "internal" not in f.get("links", {}) and kept == items[: len(kept)]
-	assert (0 < len(kept) < len(items), f["cut"]) == (True, ["ссылки", "JSON-LD"])
-	assert size(f) <= DICT_MAX
-	assert ("lang" in f, f["titles"], f["cut"]) == (False, ["раз"], ["lang"])
A1136	assert found == (types, items, broken)
A1136	assert (f.get("json_ld", {}).get("types", []), "JSON-LD" in f["cut"]) == ([], True)
A1130	assert (f["lang"], f["titles"], f["descriptions"]) == ("ru", ["Главная"], ["Про нас"])
A1130	assert (robots["noindex"], robots["nofollow"], robots["nosnippet"]) == (False, False, False)
A1130	assert f["canonicals"] == [{"address": URL, "path": "/p", "in_head": True}]
A1130	assert len(f["hreflang"]) == 2
A1130	assert f["pagination"]["next"] == URL + "?page=2"
A1130	assert [level for level, _ in f["headings"]] == [1, 2, 2]
A1130	assert (f["words"], f["numbers"]) == (120, 3)
A1130	assert (f["images"]["count"], f["images"]["no_alt"]) == (3, 1)
A1130	assert f["json_ld"]["types"] == ["Article"]
A1130	assert (f["times"], f["authors"]) == (["2026-11-01"], ["https://site.example/anna"])
A1130	assert f["nosnippet_blocks"] == 1
A1130	assert {tag: f["semantic"][tag] for tag in tags} == dict.fromkeys(tags, 1)
A1130	assert f["scripts"] == ["https://site.example/a.js"]
A1130	assert f["styles"] == ["https://site.example/s.css"]
A1130	assert f.get("cut", []) == []
A1134	assert facts(head).get("titles", []) == titles
A1134	assert facts('<meta name="description" content="Раз &amp; два">')["descriptions"] == [
A1135	assert facts(body).get("headings", []) == headings
A1135	assert (len(f["headings"]), len(f["headings"][0][1])) == (200, 300)
A1135	assert {"заголовки", "текст заголовка"} <= set(f["cut"])
A1138	assert (f.get("words", 0), f.get("numbers", 0)) == (words, numbers)
A1138	assert facts("<p>Раз  Два</p>")["text_digest"] == facts("<p>раз\nдва </p>")["text_digest"]
A1139	assert (images.get("count", 0), images.get("no_alt", 0)) == (count, no_alt)
A1139	assert facts('<img src="a">')["images"]["no_alt_src"] == ["https://site.example/a"]
A1139	assert (f["images"]["no_alt"], len(f["images"]["no_alt_src"])) == (150, 100)
A1139	assert "картинки" in f["cut"]
-	assert facts(body)["images"]["no_alt"] == 1
A1140	assert links["internal"] == ["/a", "/b", "/c", "/m"]
A1140	assert links["external"] == {"count": 1, "hosts": ["other.example"]}
A1140	assert (links["nofollow"], links["menu"]) == (1, ["/m"])
A1132	assert {key: robots.get(key) for key in expected} == expected
A1132	assert ["X-Robots-Tag", "otherbot: noindex"] in raw
-	assert facts("", headers)["robots"]["noindex"] is True
A1133	assert found == expected
-	assert facts(page)["canonicals"][0]["address"] == URL + "?a=1&section=2"
A1133	assert [c.get("path") for c in f["canonicals"]] == ["/p"]
A1133	assert f["refresh"] == {"seconds": 0, "address": "https://site.example/new"}
```

Примеры спеки (`delivery/archive/2026-12-14-ch5-02a1-page-facts/spec.md`): A1130 A1131 A1132 A1133 A1134 A1135 A1136 A1137 A1138 A1139 A1140 A1141 A1142 A1143 A1144 A1145 A1146 A1147 A1148 A1149 A1150 A1151 A1152 A1153 A1154 A1155 A1932.

Привязаны к примерам: **A1130 A1131 A1132 A1133 A1134 A1135 A1136 A1138 A1139 A1140 A1141 A1142 A1932**. Остальные 16 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 16

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 3112aa4 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 15 code (+10 outside breakers §3.4) / +1394/-30 (net +1364) |
| commits | 13 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 (handoff not declared yet) |
| harness_hardened | yes — backend/tests/facts_sample.py (новый оракул), backend/tests/test_facts_decode.py (новый оракул), backend/tests/test_facts_limits.py (новый оракул), backend/tests/test_facts_markup.py (новый оракул) |
| implement_retries | 1 — ruff (I001, SIM905) на правке меток кодировок `decode.py` до коммита 0833ac8; красных прогонов тестов на коде после 3ef89ef в журнале сессии нет |
| verify_fails_before_green | 2 — чтение риска на 4c0b327: метки кодировок вне стандарта WHATWG Encoding, правка 4c4f256 и 0833ac8; хук мёртвого кода стадии pre-push на df1c7ca: семь имён, что зовут не по имени, правка 568cee1. Не в счёт: 16545d7 — правило ведущей для всех полос о тексте подписи, не «нет» по вершине. Прогона CI на вершине сдачи ещё нет: выкладывает ведущая |
| est_token_or_cost | n/a — платных вызовов нет: разбор без сети и модели |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Перекладка 2026-12-15

Основа — Ч4.1б `fa4895d` вместо `3112aa4`: Ч4.3в уже в ней. Руками — `README.md` (раздел «Факты
страницы» встал перед «Проверками», оба целиком) и `delivery/archive/INDEX.md` (список основы и строка
L430). `dead-code-allowed.json` слился сам, семь строк поставки те же. Остальные коммиты по `git
range-diff` не изменились; хеши выше — прежней ветки.

Строки дайджеста — те же 62, побайтно. Прогоны без базы at=2026-12-15T16:13:02Z: факты и ссылки страницы —
174 теста, обход и перечень уроков — 90, все зелёные. Файлов 10 из 257; полный набор судит CI.
Ruff, mypy, слои, мёртвый код — зелёные; гейт поставки — ошибок 0.

## Признак «хосты» 2026-12-15

Задание ведущей: сверх 100 чужих хостов страница получала признак «ссылки», хотя свои ссылки у неё
целы. Граф Ч5.2б по этому признаку снимает вывод о сиротах со всего сайта. Теперь признак — «хосты».
Пара к спеке — п. 5 и пример A1932; в базе фактов ещё нет, версия набора прежняя.

Тест `test_a1932_foreign_hosts_do_not_cut_own_links` на коде `f81aefc` красный при 101 хосте
(«ссылки» вместо «хосты») и зелёный при 100, после правки зелёный в обоих случаях. Прогоны без базы
at=2026-12-15T16:42:01Z: факты и ссылки страницы — 176 тестов, обход и перечень уроков — 90, все
зелёные. Файлов 10 из 257; полный набор судит CI. Дайджест: прежние 62 строки побайтно и три строки
A1932, без номера примера — те же 16. Ruff, mypy, слои — зелёные. Мера против `fa4895d` — +1408/-30
(net +1378) на 15 файлах кода.

## Убрано

Бандл verify на 4c0b327 из папки полосы — заменён бандлом 68f5aa3. До слияния остаются бандл 68f5aa3
и отчёт к нему в папке полосы вне git, ветка `ch5-02-facts` и копия полосы: в ней идёт вторая
поставка Ч5.2. Сносятся после слова ведущей «опубликовано».
