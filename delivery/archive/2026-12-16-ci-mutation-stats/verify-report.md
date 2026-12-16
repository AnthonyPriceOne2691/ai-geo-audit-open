# Verify report — CI: статистика порч Python один раз на запрос

**Date:** 2026-12-16
**Verifier:** agent:lead-session — приёмка нового режима: тесты, CI и одно чтение рискованной части;
чтение — вторая проверяющая.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-16T10:26:13Z)

**Commit:** код и тесты — `3aeb3c7f` (восемь коммитов исполнителя одним) и `b91a1641`, порчи без тестов —
в первую долю. База — `1836341a`, запрос №71. Красные тесты — `39cf896e`, `434ba4b3`, `e9fc989b`,
код к ним — `690bc0ec`, `1d8a2ba6`, `cb29234b`: хеши до сборки в один коммит.

Класс M, `kind: feature`. Спека v0.4 `ec57bbc571db` и план v0.3 `b1a0a84391e4`.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T10:36:12Z на `bd08e5d`: меньше спеки нет, кроме A1929 — по часам пробы срок не
короче, потому что части ждали машин; замер даст первый запрос с кодом Python. Исходы всех 1004 порч
совпали поимённо. Чтение риска — вторая проверяющая, «да» после правки `b91a164`. Условие — зелёный CI.

## Красное и зелёное

- Красное до кода: три коммита тестов — `39cf896e`, `434ba4b3`, `e9fc989b` — стоят перед своим кодом;
  сколько в каждом красных, отдельно не снято.
- Порчи без тестов в первую долю: на прежнем делении новый тест красный, 1 из 16 тестов деления и суммы
  (2026-12-16T09:51Z); с правкой `test_mutation_stats.py` целиком зелёный (10:07:25Z).
- Ручные порчи `mutation_run.py` и гейта на архиве: 13, убиты все; одна («один файл на все порчи»)
  выжила в выбранном тесте и убита соседним `left_amid`. 2026-12-15 18:10:48–18:13:13Z.

## Проба CI (A1928, A1929)

Запрос №70, прогоны 49761409640 и 49761409611: порчи 16 файлов запроса Ч5.1б двумя способами на одном
дереве. Новый способ — те же джобы `quality.yml`, что пойдут после слияния; прежний — джоба пробы, в
поставку не входит. Проба шла до правки `b91a1641`; порч без тестов в ней нет, так что деление с правкой
было бы тем же.

| Что | Прежний способ | Новый |
|---|---|---|
| Порч с исходом | 1004 | 1004 |
| Убито и выжило; без тестов и по времени — ни одной | 958 и 46 | 958 и 46 |
| Самая долгая доля | 2754 с | 417 с |
| Самая долгая часть статистики | — | 432 с |
| Машинное время всех джоб | 21 606 с | 4568 с: части 1818, доли 2750 |
| От старта первой джобы до конца последней, с очередью за машинами | 3884 с | 3688 с |

- A1928: исход равен у всех 1004 порч, по именам; живые — одни и те же 46. Сумма джобы `mutation`:
  958 из 1004, 95 % при пороге 60 %.
- A1929: самая долгая часть и самая долгая доля подряд — 849 с против 2754 с, на 31,8 минуты короче.
  По часам этой пробы обещанных 5 минут нет: от начала `stats-shard` до конца долей — 3688 с. Часть 5
  получила машину в 10:03:25Z, когда остальные четыре уже кончились к 09:36:49Z, а доли ждут все пять.
  Оба способа шли рядом, и машин не хватало обоим (вывод по временам джоб). Замер без соседа даст
  первый запрос с кодом Python после слияния.
- Статистика: функций 1107 и 1107. Тестов меньше у 19, больше у 77. У 18 из 19 пропал один и тот же тест —
  ему mutmut приписал вызовы при импорте (вывод: части начинаются с других тестов); у
  `storage.engine.dispose_engine` — четыре теста.
  На исходы порч пробы это не повлияло.
- Проверка убивших тестов без порчи: от 2,6 до 9,6 с на долю, 38–46 тестов у 75–83 порч; предел решения —
  минута. До порч — 21–24 быстрых теста вместо 1103–1172, от 1,8 до 3,4 с.
- Самопроверка: 10 убитых в каждой из двенадцати долей убиты снова.
- Догона статистики («Found … new tests», «Running stats») и полного чистого прогона в журналах
  двенадцати долей нового способа нет.
- Выжили у горячих файлов, у обоих способов одни: `config/audit_params.py` — `_no_repeats` 4,
  `protocol_limits` 4, 12, 15, 16; `settings/registry.py` — `_score_rule` 14, 18, 20, 21, `key_word` 4.

## Находки чтения

Вторая проверяющая прочла `3aeb3c7f`: «да» после одной правки, завышенного зелёного нет. Чужой коммит,
потерянная, повторённая или рваная часть, другие настройки, лишний или недостающий тест — отказ;
пропавшая связь «функция — тест» счёт только снижает. Три файла тестов — 191 из 191 без базы.

- Исправлено в `b91a1641`: порчи без тестов весят ноль и все уходили в самую лёгкую долю; когда порч с
  тестами меньше, чем долей, доля из одних «no tests» краснела «не просудил ничего» — ложное красное.
- Не меняется: запрос, удаливший файл `src`, красит гейт и по-прежнему, и по-новому — дефект прежний.
- Не меняется: служба, упавшая и поднявшаяся посреди доли, — «убита» засчитана, а убивший тест потом
  зелёный. Это ловит только самопроверка, выборкой.

## Проверки

На вершине `b91a1641`, 2026-12-16 10:11:05–10:16:18Z:

- Хуки от `1836341a`: стадия коммита — 26 Passed, стадия выкладки — 6 Passed, красных нет; гейт поставки
  прогнан отдельно — 0 ошибок, 0 предупреждений.
- Коммит сдачи поверх неё — документы и комментарий в `quality.yml`: хуки обеих стадий без красных
  (10:31–10:32Z).
- Доктор контура окружением джобы `gates` в клоне без хуков: AUTO 41 · WEAK 16 · ABSENT 0 · TOOL 3 ·
  SKIP 16 · DEAD 0.
- Скан добавленных строк — совпадения только в строке автора коммитов.

## Исполнение рисковых путей

- `.github/workflows/quality.yml`: джобы `stats-shard`, `mutation-shard` и `mutation` прогнаны запросом
  №70, все зелёные: сумма 958 из 1004 при пороге 60 % at=2026-12-16T10:25:28Z
- `scripts/mutation_stats.py`, `scripts/mutation_run.py`, `scripts/lint/mutation_py.sh`,
  `scripts/lint/mutation_verdict.sh` — тот же прогон: «порч 1004, по долям 82 + 82 +
  85 + … + 82; каждая ровно в одной» at=2026-12-16T10:25:28Z

## Ревью рисковых мест

- Новый прогонщик подменяет внутренние имена mutmut 3.8.1 (`get_mutant_runner`, `PytestRunner`,
  `ForkRunner`); версия — в замке, обновление проверяет A1924.
- Ложное зелёное: потерянная порча, порча без исхода, убитая сбоем службы — отказ доли или красная сумма.
- Цепочка гейтов: `scripts/lint/mutation_py.sh`, `scripts/lint/mutation_verdict.sh`, запись — в
  `scripts/lint/adapted.json`. Без `MUTATION_STATS` ход прежний (A1925); порог 60 % и самопроверка — те
  же. Опасен пропуск порчи: полный список доли сверяется со счётом гейта, а `sum` — с планами всех долей.
- Производительность: `json.loads` пяти частей и `json.dumps` плана — по разу на долю; слияние и деление
  1004 порч в пробе заняли около 1,5 с (доля 2, 10:17:48.9–10:17:50.4Z).
- Транзакция БД: риска нет, потому что слово `commit` в диффе — поле части `git_commit` в тесте; база у
  порч прежняя, копия на сессию.
- Безопасность: слова `credential` и `secret` в диффе — `persist-credentials: false` и пометки публичного
  пароля стенда у служб `stats-shard`; своих секретов, прав и сети у джобы нет.

## Чего проверки не видят

- Зависимость убившего теста от соседа по сессии — только самопроверка, 10 порч доли.
- Прогретый процесс: исход отдельной порчи может отличаться от прежнего способа; список расхождений —
  в пробе.

## Assertion digest (ревью ожиданий, не кода)

База: `1836341a` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **58**, из них без ссылки на пример спеки:
**6**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A1927	assert (done.returncode, named) == (7, True), done.stdout + done.stderr
A1927	assert not list(tmp_path.glob("*.counts"))
A1920	assert done.returncode == 0, done.stdout + done.stderr
A1920	assert json.loads(out.read_text(encoding="utf-8")) == {
A1920	assert "готовая статистика — тестов 2, функций с тестами 2" in done.stdout
A1921	assert (done.returncode, said in done.stderr, out.exists()) == (1, True, False), done.stderr
A1921	assert done.returncode == 1
A1921	assert "stats-2.json не читается" in done.stderr, done.stderr
A1922	assert (done.returncode, said in done.stderr, out.exists()) == (1, True, False), done.stderr
A1922	assert (done.returncode, "нет ни одного теста" in done.stderr) == (1, True), done.stderr
-	assert done.returncode == 0, done.stderr
A1926	assert [one.returncode for one in done] == [0, 0], done[0].stderr
A1926	assert first["full"] == second["full"] == everything
A1926	assert sorted(first["mine"] + second["mine"]) == everything
A1926	assert [sum(SLOW in name for name in own["mine"]) for own in (first, second)] == [2, 1]
A1926	assert [sum(FAST in name for name in own["mine"]) for own in (first, second)] == [0, 5]
A1926	assert done[0].stdout.splitlines() == ["9", *first["mine"]]
A1926	assert "доля 1/2 — порч 3 из 9, вес 24 с из 46" in done[0].stderr
A1926	assert [one.returncode for one in done] == [0] * 7, done[0].stderr
A1926	assert mine == [[f"{BARE}__mutmut_1", *fast[0]], *fast[1:], [], []]
A1926	assert plan(tmp_path, 1)["full"] == sorted(MUTANTS["src/pkg/b.py"])
A1926	assert [(one.returncode, one.stdout) for one in done] == [(0, "0\n")] * 2
A1926	assert "файлов без порч 1: src/pkg/const.py" in done[0].stderr
A1927	assert (done.returncode, done.stdout, said in done.stderr) == (1, "", True), done.stderr
-	assert done.returncode == 0, done.stderr
A1927	assert done.returncode == 0, done.stderr
A1927	assert done.stdout.splitlines() == [
A1927	assert (done.returncode, "порч 0, по долям 0 + 0" in done.stdout) == (0, True), done.stderr
A1927	assert (done.returncode, said in done.stderr) == (1, True), done.stdout + done.stderr
A1927	assert (done.returncode, f"без исхода: {SLOW}__mutmut_" in done.stderr) == (1, True)
A1927	assert plan(tmp_path, 1)["outcomes"] == {}
A1925	assert (asked.stdout, nothing) == (f"python={str(python).lower()}\n", not python)
A1925	assert (done.returncode, done.stdout, "не прочитан" in done.stderr) == (1, "", True)
-	assert (done.returncode, "список тестов пуст" in done.stderr) == (1, True), done.stderr
-	for name, line in (("a", "assert a.f(1) == 2"), ("b", "b.f(1)")):
-	out.write("\n\ndef test_a_slow():\n    time.sleep(0.1)\n    assert a.f(1) == 2\n")
-	assert done.returncode == 0, done.stdout + done.stderr
A1924	assert (own.returncode, said in own.stdout) == (0, False), own.stdout + own.stderr
A1924	assert (ready.returncode, said in ready.stdout) == (0, True), ready.stdout + ready.stderr
A1924	assert codes == expected
A1924	assert sorted(set(codes.values())) == [0, 1]
A1924	assert sorted(merged["duration_by_test"]) == [
A1924	assert sorted(clean(own)) == ["test_a", "test_a_slow", "test_b"]
A1924	assert (done.returncode, clean(ready)) == (0, ["test_a", "test_b", "test_a"]), done.stdout
A1924	assert (said in done.stdout, "убивших тестов 1 у порч 2" in done.stdout) == (True, True)
A1924	assert (done.returncode, clean(tmp_path)) == (0, ran + ran), done.stdout + done.stderr
A1924	assert "убивших тестов 2 у порч 4" in done.stdout
A1924	assert (done.returncode, said in out) == (1, True), out
A1924	assert not list(tmp_path.rglob("*.counts"))
A1926	assert done.returncode == 0, done.stdout + done.stderr
A1926	assert (done.returncode, sizes) == (0, [1, 1, 1, 1, 0]), done.stderr
A1926	assert found == {name: {0: "survived", 1: "killed"}[code] for name, code in expected.items()}
A1926	assert ran == [["test_a"] * 2, ["test_a"] * 2, ["test_b"], ["test_b"], []]
A1924	assert done.stdout == "['quick'] ['quick']\n", done.stderr
A1921	assert (done.returncode, "нет части 2 из 2" in done.stderr, codes) == (1, True, {}), done.stderr
A1927	assert (done.returncode, said in out) == (1, True), out
A1927	assert not list(tmp_path.rglob("*.counts"))
A1923	assert (done.returncode, "набор тестов разошлись" in out, said in out) == (1, True, True), out
```

Примеры спеки (`delivery/active/spec.md`): A1920 A1921 A1922 A1923 A1924 A1925 A1926 A1927 A1928 A1929.

Привязаны к примерам: **A1920 A1921 A1922 A1923 A1924 A1925 A1926 A1927**. Остальные 6 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 6

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 1836341a; ручные поля — на handoff -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 7 code (+10 outside breakers §3.4) / +1327/-5 (net +1322) |
| commits | 2 до коммита сдачи; у исполнителя до сборки ведущей — 9 |
| time_to_accepted_spec | n/a — коммиты собраны в один, часы по git не видны |
| rework_after_done | 0 |
| harness_hardened | yes — .github/workflows/quality.yml, backend/tests/test_mutation_stats.py (новый оракул), scripts/lint/adapted.json, scripts/lint/mutation_py.sh |
| implement_retries | 1 — находка чтения: порчи без тестов (`b91a1641`) |
| verify_fails_before_green | 0 — в пробе, запрос №70, джобы поставки зелёные |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

**Убрано (CONSTITUTION, п. 10):** клоны доктора, копии архивов и временные сценарии. После слияния —
ветки `ci-mutation-stats*`, ветки пробы и их бандлы.
