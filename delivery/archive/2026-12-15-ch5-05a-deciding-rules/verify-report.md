# Verify report — Ч5.5а «Решающие правила»

**Date:** 2026-12-15
**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; решения и итоги — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T16:38:50Z)
<!-- Дайджест `cd099e2db73e` на `406bbed`: 78 утверждений, из них 29 без примера спеки; шесть новых
     после переноса — A761 и тест сводки. На основе `5a02734` утверждения те же: в дайджесте
     сменилась только строка базы. -->

**Commit:**
- Вершина verify — этот отчёт поверх `d25a40f`; основа — `5a02734`, main после вечерней очереди
  2026-12-15, с Ч5.1б «Запись итогов и этап». Ветка открыта поверх Ч5.1а (`b1f0ea2`) и 2026-12-15
  перенесена дважды: на цепочку с Ч5.1б (`df0328d`) и на нынешнюю основу.
- Второй перенос — без конфликтов, разница ветки с основой прежняя побайтно (`git patch-id`
  `a4625d56`). Номера коммитов ниже — нынешние; в «Прогонах» и чтениях — те, на которых шло дело.
- Коммиты после переноса: открытие `0eddbe6`; тесты `176c3ad` (красный) и `bbe1c66`; код `8640bf0`,
  README и тесты разметки `b48194f`; тесты по выжившим порчам `bcb1f56`, правка `071332c`; смещение в
  тесте `e70b4e9`; первый отчёт `d026a44`.
- Правки по чтению риска: красные `f7f95d4` и `c019b21`, код `41528a3` и `2fe26e2`, спека v0.2.4
  `8da2f34`, README `353ec2b`, тест по выжившей порче `34b2632`.
- Сводка Ч5.1б: красный `35308ae` (тест сводки и A761), код `7e6460f` — вызов `scored`; спека v0.2.6 и
  пары к спекам Ч5.1 — `d25a40f`.
- Первый перенос сменил в правилах только `checks/rules.py`: импорты и сверка «правило — область» — Ч5.1б.
  `checks/content/` и `checks/registry.py` — байт в байт, что на прочитанной вершине `9d63cfb`.
- Мера гейта — 23 файла, net_loc 1338 (+1399/−61); предел 6000 и 60.

Класс M · П. Состав — пара (б) в `checks/engine.py`, `scored` в `checks/score.py` и его вызов в
`checks/summary.py`, боевой реестр `checks/registry.py`, правила `checks/content/` (коды 13, 18, 20.1, 21), README «Правила проверок».
Входа в процесс, ревизии базы и новых зависимостей нет.

## Меняет подписанное

Ч5.1а, порядок причин у способа «правила + модель»: при правиле в реестре сначала порог, потом
способ — строка идёт порядком строки «правила» (пара (б) спеки, п. 1). Тест Ч5.1а
`test_unjudged_before_missing_threshold` держит прежний порядок на способе «модель», новый порядок —
`test_rules_and_model_with_a_rule_reads_thresholds_first`. Без правила в реестре всё прежнее.

Файлы архива по новому режиму не меняются: суммы пар — в decisions.md.

Ч5.1б, два места (пары П7 и П10, подпись ведущей 2026-12-15T14:45:34Z):
- К12 — сводка берёт статус через `scored`: «Ошибка» строки «правила + модель» в счёте итогов есть, в
  оценке блока и сайта до Части 6 — нет;
- A761 — у строки `96` три вывода страниц: у неё теперь есть правило.

## Прогоны

- **На нынешней основе** — тесты правил без базы и сети, двенадцать файлов: 299 из 299. С базой на ней
  местно не гонялось: код ветки и пакет `checks` основы прежние, набор судит CI запроса.
- **После первого переноса, с базой** — вершина `406bbed`, свои Postgres и Redis, восемнадцать файлов пакета
  `checks`: дважды подряд 392 из 392. Красное — архив `412b052`: в `test_checks_summary.py` и
  `test_checks_stage.py` упал 1 из 16 — тест сводки, на своём ожидании; с кодом зелёный.
- Ниже — прогоны до переноса; номера коммитов в них прежние.
- Красное — архив `8c5a6fa`: упали 48 случаев, каждый на своём ожидании; с кодом зелёные.
- Красное правок по чтению риска — архив `667c74f`: 17 случаев (непрочитанная страница у четырёх
  правил при четырёх исходах, длинный путь в детали); архив `32c9c06`: 2 случая (смещение без
  двоеточия, `null`). С кодом зелёные.
- Тесты пакета `checks` и `checks/content` без базы — двенадцать файлов, вершина `0860abf`,
  дважды подряд 298 из 298.
- Весь набор backend местно не гонялся: его гоняет CI запроса.
- Порчи своей обвязкой, 2026-12-15, вершина `8d2e32f`: 810 порч в функциях восьми модулей. Убиты
  754, ещё 3 роняют сборку реестра при импорте, живы 53.
- После тестов `a87a81f` и правки `6f9e262`, вершина `6f9e262` — 73 порчи: те же 53 живые и 20 порч
  `content/dates._read`, чей текст правка сменила. Убиты 70, живы 3, все равнозначны, перепробованы на этой
  вершине:
  - `content/dates` `x__record__mutmut_80` — `ljust(7, "0")[:6]` вместо `ljust(6, "0")[:6]`: первые шесть
    знаков те же при любой длине доли секунды;
  - `content/meta` `x_judge__mutmut_29` — `None` вместо `""`, когда непустого текста у тега нет: оба
    ложны, а тексты сравниваются, только когда левый непуст;
  - `engine` `x_evaluate__mutmut_10` — `_unjudged(row, None)` вместо `_unjudged(row, rule)` в ветке, где
    `rule` уже `None`.
- После правок по чтению риска, код `6235b35` — 83 порчи трёх правленых функций: `on_read` 15,
  `_model_part` 44, `content/dates._read` 24. Убиты 82; жива `rules` `x_on_read__mutmut_13` — `None`
  вместо порогов: правила Ч5.5а порогов не читают. Она настоящая: тест `0860abf` её убивает (проба той же
  порчи рукой на копии вершины).

## Проверки

- Хуки по `5a02734..` вершина: pre-commit — Passed (21), прочие пропущены по типам файлов; pre-push —
  шесть из шести без гейта поставки: его хук берёт базой `origin/main` рабочей копии, а она старее
  основы, — прогон остановлен, гейт прогнан отдельно.
- Гейт с базой `5a02734` — 0 ошибок; предупреждения: подпись необратимого — окно владельца, примеры
  Ч5.5б и Ч5.5в без тестов.
- Доктор контура окружением джобы `gates` — DEAD 0 (AUTO 43, WEAK 16, ABSENT 0, TOOL 3, SKIP 14).
- Скан A23 по диффу и сообщениям коммитов — сверх строк автора 0.

## Чего защита не ловит

- Даты Microdata правило не судит: в фактах страницы — имена свойств, без значений.
- Давность статьи — Ч5.5в: порог необязательный, его читает она.
- «ОК» у «правила + модель» до Части 6 не бывает: половина проверки — «Нет данных».

## Ревью рисковых мест

Чтение риска — четвёртая проверяющая, 2026-12-15, вершина `6b2e56f`: обязательных находок 3, к
решению по спеке 1.

- Непрочитанная страница получала «нет title» — закрыто: `on_read`, A1471, спека v0.2.4.
- Деталь итога с длинным путём выходила за предел базы — закрыто: `clean` в `_model_part` и тест.
- Две записи даты (смещение без двоеточия, `null`) — приняты спекой v0.2.4, A1478.
- Сводка Ч5.1б брала статус без `scored` — закрыто при переносе: вызов в `checks/summary.py` и тест
  сводки.
- Итог чтения — «да» на `9d63cfb`, 2026-12-15T14:23:26Z; после переноса, с вызовом `scored` и его
  тестом, — «да» на `0f61e4c`, 2026-12-15.
- На стыке с Ч5.6б: её пересчёт книги считает оценки мимо сводки и берёт статус без `scored` — числа
  разойдутся, когда обе поставки будут в main. Правит та, что сливается второй.

- **Безопасность** (`_read`, `_RECORD`, `objects`, `_model_part`). Разметка чужая, вид любой:
  `objects` и `microdata_types` проверяют вид значения до чтения, вложенность — один уровень без
  рекурсии. Дата длиннее 40 знаков до выражения не доходит, вложенных повторов в нём нет, цифры —
  только ASCII. Негодный день и смещение — «не читается» без исключения. Деталь — наши слова и
  числа, строк страницы в ней нет; исключение правила движок сводит к `failed`, в журнал идёт его
  класс. Держат A1478, A1482, A1470.
- **Производительность** (`objects`, `_nested`, `fold`). Каждое правило проходит факты страницы
  один-два раза, время растёт линейно от их размера; размер ограничен Ч5.2 — словарь до 1 МиБ, до
  100 объектов JSON-LD. Между страницами правила ничего не держат. Выводы страниц движок копит,
  как и раньше: `_model_part` добавляет один проход по ним.

- **Транзакция БД** (`checks/summary.py`). Риска нет: `summary` только читает, запись итогов и её
  транзакция — Ч5.1б, здесь не тронуты. `scored` — чистая функция над статусом и способом строки.

## Исполнение рисковых путей

`runtime_paths: none` — правила и движок зовут только тесты; этап Ч5.1б в список
этапов исполнителя ещё не внесён — его ставит Ч4.5.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 5a02734e -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 23 code (+7 outside breakers §3.4) / +1399/-61 (net +1338) |
| commits | 27 и коммит сдачи |
| time_to_accepted_spec | n/a по скрипту — ветка перенесена; спеку v0.2.3 подписали 2026-12-11, v0.2.6 — ведущая 2026-12-15T14:45:34Z |
| rework_after_done | 0 (handoff not declared yet) |
| harness_hardened | yes — backend/tests/test_checks_registry.py, test_checks_rules_model.py, test_content_dates.py, test_content_hostile.py, test_content_markup.py, test_content_meta.py, test_content_text.py (новые оракулы) |
| implement_retries | n/a — красные оракулы до verify по журналу не считались; правки по чтению — строкой ниже |
| verify_fails_before_green | 1 — возврат по чтению четвёртой проверяющей 2026-12-15 (три обязательные находки). Прогоны CI — в описании запроса |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Исполнителем: свои контейнеры прогонов — `docker rm -f -v` после каждого слота, томов до и после
поровну; архивы для красного и бандлы прежних вершин. После слияния уйдут ветки-запасы переноса.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T17:47:19Z на `e4a868c`: меньше спеки нет — примеры A1470–A1478, A1482 и
A1483 с тестами, остальные примеры общей спеки — у Ч5.5б и Ч5.5в; чтение риска — «да» на `3a0598d`,
дальше менялись только бумаги сдачи. Условие — зелёный CI запроса.

## Assertion digest (ревью ожиданий, не кода)

База: `5a02734` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **78**, из них без ссылки на пример спеки:
**29**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert (said(verdict), called) == ((Status.NO_DATA, basis), calls)
-	assert (verdict, called) == (Verdict("92", missing), 0)
-	assert verdict.code == "91"
-	assert (verdict.code, verdict.unit, asked) == ("92", "s", [row])
-	assert (marked.code, marked.unit, said(marked)) == ("99", "s", (Status.OK, Basis.MARK))
A1471	assert [line for line in lines if line.rsplit(": ", 1)[1].split(" · ")[0] in CODES] == []
A1471	assert set(CODES) <= set(RULES)
A1471	assert [(RULES[c].code, RULES[c].level, RULES[c].thresholds, RULES[c].mark) for c in CODES] == [
A1471	assert judged(code, {"outcome": outcome, "depth": 1, "inbound": 2}) == expected
A1471	assert judged(code, SEEN | {"outcome": outcome}) == expected
A1471	assert untitled == Finding(Status.ERROR, Basis.FINDING, detail="нет title")
A1471	assert found.basis is Basis.FINDING
A1471	assert found == judged(code, SEEN)
-	assert on_read(judge, facts, limits) == Finding(Status.OK, Basis.FINDING)
-	assert given == [(facts, limits)]
A1471	assert str(caught.value) == "повтор кода правила: 13" == REPEAT.format("13")
A1471	assert list(build((one, other))) == ["13", "18"]
-	assert isinstance(found, Finding)
A1470	assert one.finding == Finding(Status.ERROR, Basis.FINDING, detail=detail)
A1470	assert describe(one.finding) == detail
A1470	assert (one.tally, shown(one), called) == (
A1470	assert (calm.finding, calm.tally, shown(calm), called) == (
A1470	assert (broken.finding, shown(broken)) == (FAILED, [FAILED] * 3)
A1470	assert lines == [("сбой правила проверки", "96", 3, {"ValueError": 3})]
A1470	assert (ruleless, called) == (Verdict("96", MODEL_PART), 0)
A1470	assert mixed.finding == Finding(Status.NO_DATA, Basis.FAILED, detail=counts)
A1470	assert shown(mixed) == [FAILED, MODEL_PART, MODEL_PART]
A1470	assert (warned.finding, warned.tally) == (
A1470	assert (found.finding, found.tally, called) == (
A1470	assert calm.finding == MODEL_PART
A1470	assert (no_source.finding.basis, idle, model.finding.basis, quiet) == (
A1483	assert meta.finding == Finding(Status.ERROR, Basis.FINDING, detail=detail)
A1483	assert [(p.page, p.finding.status, p.finding.basis) for p in meta.pages] == [
A1483	assert (links.finding.status, links.tally) == (Status.ERROR, Tally(2, 0, 1, 0))
A1483	assert (found, found.words) == (Score(0, 1, 2), "проверено 1 из 2")
-	assert scored(method, status) is expected
-	assert shown(verdict) == [measured, measured, MODEL_PART]
-	assert (verdict.finding.value, verdict.finding.threshold) == (None, None)
-	assert verdict.pages[0] == PageVerdict("/a", measured)
-	assert verdict.finding == Finding(Status.ERROR, Basis.FINDING, detail=words)
-	assert verdict.finding.detail == words[: DETAIL_LIMIT - 1] + "…"
A1470	assert {code: pages[code] for code in expected} == expected
A1470	assert all(pages[code] == 0 for code in CODES if code not in expected)
-	assert await written() == {"91": Status.OK, "96": Status.ERROR}
-	assert found.counts == dict.fromkeys(Status, 0) | {Status.OK: 1, Status.ERROR: 1}
-	assert (found.site, found.site.words) == (Score(100, 1, 12), "проверено 1 из 12")
-	assert found.blocks[BY_CODE["96"]["block"]] == Score(None, 0, 1)
A1477	assert dates({"@type": "WebPage", "datePublished": "2026-03-01"}) == Finding(
A1477	assert dates(early) == error(EARLY)
A1477	assert dates(article(datePublished="2026-03-01", dateModified="2026-03-01")) == ok(BOTH)
A1477	assert judged("21", micro) == ok("дат JSON-LD и meta нет")
A1478	assert dates(article(**props)) == expected
A1478	assert dates(updated) == ok("публикация — разметка; обновление — нет")
A1478	assert dates(article(datePublished=None)) == ok("публикация — нет; обновление — нет")
A1478	assert dates(article(datePublished="2026-03-01"), **apart) == error(APART)
A1478	assert dates(article(datePublished="2026-03-05"), **cross) == ok(
-	assert dates(article(datePublished=published, dateModified=modified)) == expected
-	assert dates(article(datePublished=record)) == expected
-	assert dates(article(**days), meta=tags) == ok(
-	assert dates(unread) == error(PUBLISHED, MODIFIED)
-	assert judged("21", {**micro, **published}) == ok("публикация — meta; обновление — нет")
A1482	assert isinstance(found, Finding)
A1482	assert MARKER not in (found.detail or "")
-	assert objects(ld(item), WANTED) == ([item] if found else [])
-	assert (not seen.isdisjoint(WANTED)) is found
-	assert objects(ld(outer, buried, top), WANTED) == [inner, listed, top]
-	assert fold("\t Раз  \n ДВА ") == "раз два"
-	assert fold("STRASSE") == fold("straße")
-	assert count(value) == expected
A1472	assert meta() == OK
A1473	assert meta(**changes) == error(reason)
A1474	assert meta(titles=[" Раз  Два"], headings=[[1, "раз два"]]) == error("title совпадает с h1")
A1474	assert meta(descriptions=["РАЗ"]) == error("description повторяет title")
A1474	assert every == error("нет description", "несколько h1", "title совпадает с h1")
A1474	assert meta(titles=["  "], headings=[[1, ""]]) == error("нет title", "нет h1")
A1475	assert judged("18", facts) == expected
A1476	assert found == expected
A1476	assert describe(found) == (expected.detail or "у источника нет данных")
```

Примеры спеки (`delivery/active/spec.md`): A1470 A1471 A1472 A1473 A1474 A1475 A1476 A1477 A1478 A1479 A1480 A1481 A1482 A1483 A1484 A1485 A1486 A1487 A1488 A1489 A1490 A1491 A1492 A1493.

Привязаны к примерам: **A1470 A1471 A1472 A1473 A1474 A1475 A1476 A1477 A1478 A1482 A1483**. Остальные 29 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 29
