# Verify report — Ч5.4а «Скорость, вес, JavaScript»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-16T08:59:30Z)

**Commit:**
- `a4edc294` — docs(delivery): Ч5.4а — открытие на новой основе: спека v0.1.7, критерии и тесты
- `0e70442d` — feat(checks): Ч5.4а — правила скорости, веса и JavaScript
- `e95b0c90` — docs(delivery): Ч5.4а — отчёт после переноса: основа, порчи, дайджест 85/45
- Основа — `5045e7c0`. Мера гейта — 12 файлов, net_loc 1192; предел 6000 и 60.

## Перенос 2026-12-16

Основа — `5045e7c0` (Ч5.1б, Ч5.5а, Ч5.5б, Ч5.2а1), прежде — черновой перенос Ч5.1а.

- Побайтно прежние: `rules_tech/__init__.py`, `speed.py`, `words.py`, `rules_tech/registry.py`,
  `speed_facts.py`. У `test_rules_tech_speed.py` — четыре новых теста (шесть
  случаев) и шапка, у `test_rules_tech_words.py` — два случая показа числа, у тестов реестра —
  новое имя `test_rules_tech_registry.py` и шапка.
- Пришли с основой и здесь не правятся: `rules.py`, `verdict.py` (`Finding.unit`, `fitting`),
  `build` в `registry.py`. Здесь в `registry.py` — третий модуль списка.
- Четыре правила входят в реестр без `on_read`: судят замер Google, а не разбор страницы.
- Сверка «правило — область» из основы теперь видит и эти четыре правила: уровень «страница» без
  отметки, в редакции их строки — с областью страниц.

## Порчи

Генератор mutmut 3.8.1, без базы, 2026-12-16: `words.py` 48, `checks/registry.py` 6, `describe` 21,
`speed.py` 362 — 437, убито 430, живых 7. Живые равнозначны — вывод не меняется ни при
каких фактах:

- `shown`, `quantize` по образцу `Decimal(2)` вместо `Decimal(1)` — берётся только показатель;
- `pick`, начальное примечание `None` и `"XXXX"` — источник у каждой метрики есть, цикл всегда
  пишет примечание заново;
- `_strategy`, `measured=None` вместо `False` (две порчи) — поле читает только `any`;
- `_judged`, `max` без ключа (две порчи) — метрика у пар одна и та же, сравнение идёт по значению.

## Прогоны

- С базой, на коде до восьми последних случаев: файлов 26 из 280, тестов 1015, прошли все, пропусков
  нет, 43 с; свои Postgres 16 и Redis в памяти. С ними оба изменённых файла зелёные без базы — 107.
- Хуки обеих стадий на `e95b0c90` — код 0. Гейт от `5045e7c0` — ошибок 0.

## Ревью рисковых мест

Чтение риска — четвёртая проверяющая: 2026-12-14 на прежней основе и 2026-12-16 после переноса, на
`e95b0c90`, — «да», обязательных правок нет. Семь живых порч она признала равнозначными, семь новых
утверждений — выведенными из спеки и подписанных слов. Её замечания о README и отчёте закрыты
коммитом сдачи. Таблица — первого чтения; [М]1 закрыт порогом 10^80.

| Место | Что держит | Тест |
|---|---|---|
| Деньги (гейт) | Ложное: `amount` — показ числа с единицей (`words.py:42`) | — |
| Новый модуль: реестр | Модули правил — списком в коде (`MODULES`): по имени из данных или окружения модуль не ищется. Повтор кода — отказ при импорте, тихой перезаписи нет. Словарь только для чтения. Цикла импорта нет: `rules.py` не импортирует реестр | `test_a1310_tech_rules_in_registry`, `test_a1310_repeated_code_refused`, `test_build_keeps_module_order_and_reads_only`, `test_a1310_waits_for_thresholds` |
| Факты чужой формы | `_number` берёт целое (не `bool`), конечный `float` через `repr`, конечный `Decimal`; прочее — «нет» по своей части. Часть не словарь — следующий источник. `speed` не словарь — стратегий нет, «Нет данных» «… меряется на выборке». Строку «не измерена» поле CrUX не подменяет | `test_value_of_other_form_is_none`, `test_part_of_other_form_is_next_source`, `test_other_form_is_no_part`, `test_a1308_page_off_sample`, `test_not_measured_row_ignores_field` |
| Точность у границы | мс → с и байты → МБ — сдвигом в контексте 100 знаков, без деления (2⁻²⁰ = 5²⁰·10⁻²⁰). Граница — `grade` Ч5.1. Показ числа (`shown`) — наименьшая точность от 3 до 20 знаков, при которой число по ту же сторону каждой границы | `test_a1302_bound_is_still_good`, `test_collected_fractions_on_the_bound_stay_good`, `test_a1307_page_weight`, `test_a1309_javascript_scripts_in_megabytes`, `test_shown_least_precision_same_side`, `test_shown_exact_when_twenty_places_do_not_keep_side` |
| Решающая метрика | `_judged` — по порядку метрик, внутри — по порядку стратегий; `max` по рангу берёт первую из худших. У веса и JavaScript — наибольшее по стратегиям, первое из равных | `test_a1303_decisive_metric_by_order`, `test_decisive_strategy_by_order_not_by_size`, `test_a1307_heaviest_strategy`, `test_javascript_decisive`, `test_javascript_widest_strategy` |
| Порядок стратегий | Правило берёт порядок ключей `facts["speed"]`. Порядок плана аудита держит поставщик: пара П1 к Ч5.2 и её пример A1311. Если факты когда-нибудь придут из `jsonb` (там ключи по длине, а не по плану), решающая стратегия у `9` и порядок детали станут другими | у Ч5.4а — порядок словаря; порядок плана — A1311 поставщика |
| Деталь | Частей ≤ 20 и «и ещё N». Значение со страницы (причина, примечание) ≤ 80 знаков. Итог — `clean` Ч5.1: ≤ 1000 знаков, без NUL, суррогат — U+FFFD. Имя стратегии — ключ поставщика, не текст страницы | `test_detail_keeps_twenty_parts`, `test_cut_page_value`, `test_detail_goes_through_clean` |
| Пороги вне смысла | `_unfit` до чтения фактов: норма меньше порога ошибки, порог ошибки больше нуля, иначе «Нет данных», `setup` | `test_a1349_limits_out_of_sense`, `test_other_limits_above_zero` |
| Единица вывода (П6) | `Finding.unit`. `fitting` пускает только член `Unit` и переносит единицу; `describe` берёт единицу вывода раньше единицы строки. Запись единицы страницы в базу — дело Ч5.1б: `record._page_row` на 0047f06 пишет `finding.unit` | `test_the_unit_of_a_rule_finding_is_a_unit_or_none`, `test_describe_takes_unit_of_finding_first`, A1309 |
| Сбой правила | Исключение правила изолирует движок Ч5.1: страница — «Нет данных», `failed`, прочие страницы идут | `test_a1341_rule_failure_isolated` |
| Производительность | Сколько проходов на страницу: четыре правила (`9`, `10`, `11`, `8.4`), каждое читает `facts["speed"]` один раз. Итого 4 прохода по фактам страницы. За проход — стратегии плана × метрики правила (≤ 3) × источники (≤ 3) чтений словаря. `shown` — до 18 `quantize` на число, чисел в детали — стратегии × метрики плюс решающее. Это сотни операций `Decimal` на страницу, без ввода-вывода, регулярок и выборок. Страница вне выборки отвечает «Нет данных» сразу. Счёт линеен по страницам области | меры нет, по чтению |

### [М]

1. **`shown` падает на числе от 10⁹⁷.** `quantize` в контексте 100 знаков даёт `InvalidOperation`,
   когда в целой части больше 97 цифр. Проба чистым Python на копии `shown`: 1e96 проходит,
   1e97 и 1e308 — `InvalidOperation`. `_number` такое число пропускает: оно конечное.
   - Откуда может прийти: поле CrUX (внешний API) и лаборатория. Настоящих значений такого
     размера нет.
   - Что держит: изоляция движка (A1341) — страница «Нет данных», `failed`, строка журнала.
   - Что не так: по п. 3 факт годной формы не должен давать исключение.
   - Правка на выбор автора, обе дешёвые: `_number` считает |значение| от 10⁹⁰ чужой формой
     («нет» по части); или `shown` на `InvalidOperation` отдаёт точное значение. В
     `test_value_of_other_form_is_none` добавить случай `1e300`. Можно и оставить — тогда строкой в
     decisions.

   **Дополнение (после решения ведущей «правка в этой поставке»).** Порог — 10⁸⁰, а не 10⁹⁰. `shown`
   перебирает до 20 знаков дроби в контексте 100 знаков, поэтому безопасно ровно «целых цифр ≤ 80».
   Проба чистым Python: значение `Decimal` с 90 целыми цифрами на 1e-15 выше границы того же размера
   даёт `InvalidOperation`; с 81 цифрой и 1e-20 — тоже; с 80 цифрами проходит всегда. При 10⁸⁰
   `_megabytes` ещё и точен: 80 цифр плюс 14 цифр 5²⁰ — не больше 100. Случаи: 1e300; ровно 1e80
   (чужая форма); 9.99e79 проходит и показывается.

### Соседи

Согласование с Ч5.1б закрыто переносом 2026-12-16: реестр — `checks/registry.py`, сверка «правило —
область» четыре правила скорости не называет. Поставщик фактов ключа `speed` пока не даёт: пара П1
входит раньше, чем этап проверок встанет в список исполнителя, иначе страница с готовым замером
получит «… меряется на выборке».

## Скан значений

Против `5045e7c0`, на `e95b0c90`: добавленных строк 2344, совпадений 9 — все о строке автора
коммитов. Пороги тестов условные: с порогами ТЗ не совпадает ни один — сверила проверяющая.

## Исполнение рисковых путей

n/a — `runtime_paths: none`: правила зовёт только движок проверок из этапа, которого в списке
исполнителя ещё нет.

## Чего защита не ловит

- Порядок стратегий плана: правило берёт порядок ключей факта, его держит поставщик (A1311).
- Подписанные слова отчёта тест сверяет буквально, но понятны ли они читателю, не судит никто.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 5045e7c0a8dd52b297d69c1b74083edbc0a7a54d -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 12 code (+7 outside breakers §3.4) / +1196/-4 (net +1192) |
| commits | 3 и коммит сдачи |
| time_to_accepted_spec | n/a по скрипту — ветка перенесена; спеку v0.1.7 ведущая подписала 2026-12-11T16:23:11Z |
| rework_after_done | 0 (handoff not declared yet) |
| harness_hardened | yes — backend/tests/speed_facts.py (новый оракул), backend/tests/test_rules_tech_registry.py (новый оракул), backend/tests/test_rules_tech_speed.py (новый оракул), backend/tests/test_rules_tech_words.py (новый оракул) |
| implement_retries | n/a — красные оракулы до verify по журналу не считались |
| verify_fails_before_green | 1 — чтение риска 2026-12-14: число от 10^97 роняло показ; закрыто порогом 10^80. Прогоны CI — в описании запроса |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Исполнителем: свои контейнеры прогона с базой — `docker rm -f -v`, томов до и после поровну. Архив
для порч, бандлы прежних вершин и ветки переноса уйдут после слияния.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T09:48:51Z на `b09ca4f`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: r4 на `e95b0c9`, после него — только README и бумаги.
Подпись необратимого — владелец, 2026-12-14; перенос в эту ветку — его слово 2026-12-15T14:17Z. Условие — зелёный CI запроса.

## Assertion digest (ревью ожиданий, не кода)

База: `5045e7c0a8dd52b297d69c1b74083edbc0a7a54d` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **85**, из них без ссылки на пример спеки:
**45**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert [field.name for field in fields(Finding)][-2:] == ["detail", "unit"]
-	assert describe(finding, unit=row) == expected
A1310	assert {rule.code: rule.thresholds for rule in tech.RULES} == TECH
A1310	assert registry.RULES[rule.code] is rule
A1310	assert rule.level is Level.PAGE
A1310	assert f"{WAITS}: 8.4 · tbt_error_ms" in lines
A1310	assert f"{WAITS}: 8.4 · scripts_error_mb" in lines
A1310	assert (found.finding.status, found.finding.basis) == (Status.NO_DATA, Basis.SETUP)
A1310	assert str(refused.value) == "повтор кода правила: 9"
-	assert list(built) == ["2", "1", "3"]
A1340	assert [page.finding.status for page in verdict.pages] == [Status.OK]
A1341	assert found == [("/a", Status.NO_DATA, Basis.FAILED), ("/b", Status.OK, Basis.MEASURE)]
A1300	assert said(found) == (OK, Basis.MEASURE)
A1300	assert found.detail == (
A1301	assert said(site) == (ERROR, Basis.MEASURE)
A1301	assert (site.value, site.threshold) == (Decimal("3.4"), Decimal("3.3"))
A1301	assert site.detail == (
A1301	assert said(lab) == (OK, Basis.MEASURE)
A1301	assert lab.detail is not None
A1301	assert lab.detail.endswith("INP нет: только поле")
A1302	assert judged("9", speed(mobile=measured(page=values))).status is status
-	assert judged("9", speed(mobile=measured(page=values)), **limits).status is OK
A1303	assert said(found) == (ERROR, Basis.MEASURE)
A1303	assert (found.value, found.threshold, found.unit) == (
A1303	assert found.detail == (
-	assert judged("9", facts).value == Decimal("3.5")
A1304	assert said(found) == (NO_DATA, Basis.NOT_COLLECTED)
A1304	assert found.detail == words
A1305	assert said(found) == (NO_DATA, Basis.EMPTY)
A1305	assert found.detail == f"mobile: LCP нет: {NO_LAB}; CLS нет: {NO_LAB}; INP нет: только поле"
-	assert judged(code, speed(mobile=with_field)) == judged(
-	assert said(found) == (ERROR, Basis.MEASURE)
-	assert found == judged("9", facts)
-	assert judged("9", {"outcome": outcome}) == judged("9", {})
A1306	assert (found.status, found.detail, found.unit) == (expected, words, Unit.SECONDS)
A1307	assert (found.status, found.value, found.threshold) == (
A1307	assert found.unit is Unit.MEGABYTES
A1307	assert (found.status, found.value) == (ERROR, Decimal("9.06"))
A1307	assert found.detail == (
-	assert (found.status, found.value) == (ERROR, Decimal(12))
-	assert found.detail == f"mobile: вес 6,000001{NB}МБ — лаборатория"
-	assert judged("11", speed(mobile=measured(lab={"weight": size}))).status is ATTENTION
A1308	assert (found.status, found.basis, found.detail) == (
-	assert (said(found), found.detail) == ((NO_DATA, Basis.NOT_COLLECTED), words)
A1309	assert found.status is OK
A1309	assert found.detail is not None
A1309	assert "долгих задач 4" in found.detail
A1309	assert (found.status, found.value, found.threshold, found.unit) == (
A1309	assert found.status is ERROR
A1309	assert row_unit is Unit.MILLISECONDS
A1309	assert describe(found, unit=row_unit) == f"1,000001{NB}МБ; порог — 1{NB}МБ"
A1349	assert (found.status, found.basis, found.detail) == (NO_DATA, Basis.SETUP, reason)
A1349	assert [line for line in lines if not line.startswith(ORPHAN)] == []
-	assert (found.basis, found.detail) == (Basis.SETUP, f"порог {name} — больше нуля")
-	assert (found.status, found.basis, found.detail) == (NO_DATA, Basis.NOT_COLLECTED, words)
-	assert found.detail is not None
-	assert found.detail.startswith(f"mobile: LCP 2{NB}с — лаборатория")
-	assert judged("9", speed(mobile=row)).value == Decimal(2)
-	assert (found.status, found.value) == (ERROR, Decimal("3.3000001"))
-	assert said(found) == (NO_DATA, Basis.EMPTY)
-	assert found.detail is not None
-	assert found.detail.startswith(f"mobile: LCP 2{NB}с — лаборатория")
-	assert (found.status, found.basis, found.value) == (ERROR, Basis.MEASURE, Decimal(value))
-	assert found.detail is not None
-	assert found.detail.endswith(
-	assert (found.status, found.basis, found.value) == expected
-	assert (found.status, found.unit, found.value) == (ERROR, unit, Decimal(value))
-	assert (found.status, found.value, found.unit) == (ERROR, Decimal(value), unit)
-	assert judged("8.4", facts).value == Decimal(400)
-	assert said(found) == (NO_DATA, Basis.EMPTY)
-	assert found.detail == (
-	assert found.detail == "mobile: вес нет"
-	assert detail(["a", "b", "c"]) == "a; b; c"
-	assert text is not None
-	assert text.split("; ")[-1] == tail
-	assert len(text.split("; ")) == min(count, 21)
-	assert detail(["a" + chr(0) + "b"]) == "ab"
-	assert long is not None
-	assert (len(long), long[-1]) == (1000, "…")
-	assert detail([]) is None
-	assert cut(value) == expected
-	assert amount(value, unit) == expected
-	assert shown(Decimal(value), *(Decimal(bound) for bound in bounds)) == Decimal(expected)
-	assert shown(value, Decimal(1)) is value
-	assert shown(Decimal(value), Decimal(1)) == Decimal(expected)
```

Примеры спеки (`delivery/active/spec.md`): A1300 A1301 A1302 A1303 A1304 A1305 A1306 A1307 A1308 A1309 A1310 A1311 A1312 A1313 A1314 A1315 A1316 A1317 A1318 A1319 A1320 A1321 A1322 A1323 A1324 A1325 A1326 A1327 A1328 A1329 A1330 A1331 A1332 A1333 A1334 A1335 A1336 A1337 A1338 A1339 A1340 A1341 A1342 A1343 A1344 A1345 A1346 A1347 A1348 A1349.

Привязаны к примерам: **A1300 A1301 A1302 A1303 A1304 A1305 A1306 A1307 A1308 A1309 A1310 A1340 A1341 A1349**. Остальные 45 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 45
