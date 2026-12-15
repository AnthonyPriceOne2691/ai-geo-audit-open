# Verify report — ch3-09b-card

**Verifier:** agent:lead-session — приёмка нового режима (слово владельца 2026-12-14): тесты, CI и
одно чтение рискованной части.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T14:06:42Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T14:06:42Z на `5e389d9`: меньше спеки нет — A962–A970 с
тестами; чтение риска — „да“ четвёртой; дайджест — подпись ведущей. Судья — CI запроса, номер прогона
— в его описании.

Дайджест ведущая пересобрала сама на вершине переноса `af8afcd` от `23d67c3`, построчно тот же.

Чтение риска — четвёртая проверяющая, 2026-12-15: на `0fd2cb4` — «да» после двух правок ([П]1 —
числа карточки не сверял ни один тест; [П]2 — факт у ни разу не взятого был 0, а не `null`); на
`5e389d9` обе закрыты, «да» без обязательных правок. Перенос на Ч2.3 `23d67c3` прочитан отдельно:
«да» на `b905ddd`; три замечания к словам внесены, «да» на `af8afcd`.

## Прогоны

| Что | Где | Итог |
|---|---|---|
| 23 файла поставки с базой | `34cc415` на `f87a5cb`, 13:20:26Z | 625 из 626; красный — засев пробы оракула, две ошибки: автор записи журнала и аудит без приоритетной страницы |
| те же правки, 7 файлов | 13:23:01Z | 52 из 53; вторая ошибка засева |
| проба и факт работы | `5e389d9`, 13:25:51Z | 5 из 5 |
| 35 файлов на пробном слиянии Ч3.9а, Ч1.8б, Ч2.3 и этой поставки | одноразовый клон, 13:32:39Z | 933 из 933 |
| 46 файлов на основе Ч2.3 `23d67c3` | `b905ddd`, 13:59:48Z | 1198 из 1203; пять красных — тесты Ctrl-C из №17: сценарий прогона запускал pytest фоном, и оболочка гасила ему Ctrl-C |
| те же тесты Ctrl-C и три файла со словами по замечаниям чтения | `af8afcd`, 14:05:40Z | 114 из 114 |

Порча в тесте чисел карточки — цели и сделанные местами: `test_audits_card.py` красный, 13:20:29Z.

Прогон CI на вершине сдачи — один; этот отчёт едет в том же коммите, поэтому чисел CI здесь нет: они
в описании запроса. Шаг оракула через web и доли порч первым увидит он.

## План → тест

| Обещано планом | Где держится |
|---|---|
| Карточка у трёх ролей, форма и параметры ввода (A962) | `test_api_audits_card.py`, `test_audits_card.py` |
| Числа карточки те же, что в списке | `test_audits_card.py` — литералы трёх аудитов и сверка с `read_list` |
| Негодный номер — 422, чужой — 404 (A963) | `test_api_audits_card.py` |
| Строка журнала на каждом пути записи, `by`, замки `hold` и учётки (A964) | `test_audit_transitions.py`, `test_audits_status.py` |
| Запрет правки, откат только на пустом, `TRUNCATE` роли (A965) | `test_audit_transitions.py`, `test_stack_oracle_roles.py` |
| Страж записи статуса (A966) | `test_status_writes.py` |
| Время окончания и факт, пол нуля, `null` у не взятого (A967) | `test_audits_timeline.py` |
| Порядок «Завершённых» (A968) | `test_audits_timeline.py` |
| Причина словами (A969) и страж шаблонов (A970) | `test_audits_reasons.py` |
| Число запросов списка прежнее (A961) | `test_audits_listing.py` |
| Обходы маршрутов Ч1.9 с карточкой | `test_api_app.py`, `test_api_routes.py`, `test_api_walks.py` |
| Список и карточка через web — долг Ч3.9а | `scripts/stack_oracle_audits.py`; проба — `test_oracle_audits_probe.py`, красные ответы — `test_stack_oracle_audits.py` |

## Пары к подписанным спекам

| Спека в архиве | Пары | sha256 после |
|---|---|---|
| `2026-12-08-ch3-01b-audit-status` | П1–П3 — `by` у `change_status`, настройка автора, строка журнала | `16dabd4a8668` |
| `2026-12-04-ch3-01-audit-create` | П4 — строку «— → в очереди» пишет триггер | `0115e74951cb` |

## Assertion digest (ревью ожиданий, не кода)

База: `23d67c3` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **48**, из них без ссылки на пример спеки:
**22**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A962	assert (response.status_code, response.json()) == (
A962	assert authtools.refused(out, "signed-out") == []
A962	assert authtools.refused(flagged, "change-password") == []
A962	assert [(r.status_code, r.json()["id"]) for r in roles] == [(200, 1)] * 3
A962	assert roles[0].json() == roles[1].json() == roles[2].json()
A963	assert (response.status_code, response.json()) == (
A963	assert (response.status_code, response.json()) == (
-	assert (dev.findings, dev.routes, dev.requests) == ([], 25, 56)
-	assert (prod.findings, prod.routes, prod.requests) == ([], 22, 44)
A964	assert await fetch(JOURNAL) == [
-	assert (inserted, blocked, written) == ("INSERT 0 1", "55P03", True)
-	assert [row[1:3] + row[4:] for row in await fetch(JOURNAL)] == [
-	assert found == 1
A965	assert (str(refused.value), await fetch(JOURNAL)) == (APPEND_ONLY, before)
A965	assert (check.returncode, refused.returncode, NOT_EMPTY in refused.stderr) == (0, 1, True)
A965	assert kept == (dbtools.HEAD, before)
A965	assert (emptied, down.returncode, gone, again.returncode, back) == ([], 0, True, 0, True)
-	assert one is not None and two is not None
-	assert (one.set_id, one.set_name, one.version, one.started_at, one.item.repeat) == (
-	assert one.reason == "Этап «Обход сайта»: сбой — подробности в журнале сервиса"
-	assert (two.item.place, two.reason, three) == (1, None, None)
-	assert (counts, set(seen), still) == ([2, 2, 1], {("REPEATABLE READ", True)}, False)
-	assert {n: (i.progress, i.fact, i.finished_at) for n, i in items.items()} == {
-	assert items == {item.id: item for item in listed}
A969	assert reasons.in_words(AuditStatus.FAILED, reason) == expected
A969	assert said == [None] * 6
A970	assert drift({name: getattr(home[name], name, None) for name in TEMPLATES}) == []
A970	assert drift(worker | {"SOFT_LATE": "этап {}: мягкий срок истёк"}) == ["SOFT_LATE"]
A964	assert (rolled, pair) == (
A964	assert (stale, written, left) == (
A964	assert await fetch(TRAIL) == [("queued", "paused", None, ANY), ("paused", "queued", 1, moment)]
A964	assert (refused, lost, sent) == ([BAD_BY.format(by) for by in unfit], NO_STATUS, [])
A967	assert finished == {1: (2100, t(11)), 3: (None, None), 5: (60, t(10, 3))}
A967	assert current == {2: (600, None), 4: (0, None), 6: (None, None)}
-	assert (finished, current) == ({7: (None, t(10, 40))}, {8: (None, None)})
A968	assert [i.id for i in (await read(committed, View.FINISHED)).items] == [12, 10, 9, 13]
-	assert found == {"audit": found["audit"]} | step.wanted(found["audit"])
-	assert len(given) == 1 and given[0] not in str(found)
-	assert {name.split(".")[0] for name in names} & own == set()
-	assert said == "аудит № 7: список 200, место 1; карточка 200; чужой номер 404"
-	assert sent == [(command, {"env": {"ENV": "stack"}, "stdin": b"probe"})]
-	assert str(failure.value) == f"{name} — {got}, а не {GOOD[name]}"
-	assert str(failure.value).split("; ") == [
-	assert str(failure.value) == f"проба аудитов — {why}"
-	assert done == "current_user audit_app; команд 6 — у каждой 42501; alembic current = heads"
A966	assert problems(envguard.ROOT / "backend" / "src" / "ai_geo_audit") == []
A966	assert problems(tmp_path) == expected
A966	assert problems(tmp_path) == [
```

Примеры спеки (`delivery/active/spec.md`): A155 A23 A950 A951 A952 A953 A954 A955 A956 A957 A958 A959 A960 A961 A962 A963 A964 A965 A966 A967 A968 A969 A970 A971 A972 A973 A974 A975 A976 A977 A978 A979 A980 A981 A982 A983 A984 A985 A986 A987 A988 A989.

Привязаны к примерам: **A962 A963 A964 A965 A966 A967 A968 A969 A970**. Остальные 22 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 22

## Ревью рисковых мест

- Безопасность (`auth`, `password`): карточка стоит под тем же `Security(access.working_user)`, что
  список: без пропуска — 403 `signed-out`, с временным паролем — `change-password`, трём ролям ответ
  один (A962). Наружу не идёт вид сбоя: `reasons.in_words` знает пять шаблонов воркера, незнакомый
  текст — общие слова (A969). Автор смены статуса — номер учётки в `author_id`, `by` проверяется до
  базы (`_author`: целое от 1 до 2^63−1, не `bool`). Пропуск пробы `oracle_audits_probe.py` из
  контейнера api не выходит: тест ищет его в ответе пробы.
- Транзакция БД (`commit`, `rollback`, `transaction`): строку журнала пишет триггер `audits` той же
  транзакцией, что статус: сбой вставки откатывает и статус — путь записи статуса у воркера теперь
  зависит от `audit_transitions`. Автор — `set_config('ai_geo_audit.author', …, true)`, живёт до
  конца транзакции, в следующую не переходит. Вставка берёт у строки аудита и учётки только
  `KEY SHARE`: с замками `hold` и захвата не спорит (случай L255). `read_card` читает одним снимком
  `SNAPSHOT` и в `finally` зовёт `session.rollback()`.
- Ревизия `0016_audit_transitions`: три функции и три триггера, прежние таблицы не меняет. Откат —
  только на пустом журнале, иначе отказ `NOT_EMPTY` до снятия триггеров: после первого аудита на
  сервере схему меняет только ревизия вперёд. Поэтому необратимое объявлено поверхностями.
- Производительность (`re.compile`): выражения `PATTERNS` собираются один раз при импорте, по пяти
  шаблонам. Карточка — два запроса. У списка число запросов прежнее (A961), а сам запрос дороже:
  `timeline.attach` собирает журнал каждого аудита вида `LATERAL` с индексом
  `ix_audit_transitions_audit_id_id`. Проба 3 шага 0: на малом засеве — доли миллисекунды, на
  вдесятеро большем — единицы; больше не мерили.
- Интеграция (`httpx`, `urllib`): в коде сервиса внешних вызовов нет. `httpx` — клиент тестов;
  `urllib` — проба оракула, ходит в `web` по сети `front` и прокси не берёт (`ProxyHandler({})`).

## Исполнение рисковых путей

- `backend/migrations/versions/` — ревизия `0016` поднята и откачена `alembic` подпроцессом на
  Postgres 16: пустой журнал — вверх, вниз, вверх; со строками — отказ словами и журнал цел
  (`test_audit_transitions.py`, `test_migrations.py`), at=2026-12-15T13:59:48Z. Под ролью migrate — джоба
  `stack`.
- `backend/src/ai_geo_audit/api/` — живой сервер `python -m ai_geo_audit.api` подпроцессом, к нему
  ходит сама проба оракула: список, карточка, чужой номер, без пропуска
  (`test_oracle_audits_probe.py`), at=2026-12-15T13:59:48Z. Через web — шаг оракула, джоба `stack`.

## Известные красные

Нет. Возможная плавающая краснота — шаг аудитов оракула: заведённый аудит стоит «в очереди» до конца
прогона, и звонок воркеру, запоздавший после шага A513, мог бы взять его в работу. Тогда шаг скажет
«card — […running…], а не […queued…]». Пробой не показано, это вывод по чтению.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base origin/main; MANUAL — исполнитель на сдаче -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 42 code (+12 outside breakers §3.4) / +1780/-96 (net +1684) |
| commits | 23 — 22 до сдачи и коммит сдачи; основа — вершина Ч2.3 `23d67c3`, перекладка под TZ=UTC |
| time_to_accepted_spec | 0.0h по скрипту — спека подписана до открытия поставки |
| rework_after_done | 0 |
| harness_hardened | yes — шаг аудитов оракула стека (`stack_oracle_audits.py`), страж записи статуса (`test_status_writes.py`), страж шаблонов причины (`test_audits_reasons.py`) |
| implement_retries | 2 — засев пробы оракула: автор записи журнала, затем приоритетная страница. Задуманные красные не в счёте |
| verify_fails_before_green | 3 — [П]1 и [П]2 чтения четвёртой; номера шага аудитов не стояли в `STEP_EXAMPLES` (нашёл исполнитель по уроку L212) |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Убрано исполнителем: контейнеры прогонов — `docker rm -f -v` после каждого слота, томов 7 → 7;
одноразовый клон пробного слияния. Рабочая копия `open-ch3-09b-root` и прежние ветки — после слова
ведущей «опубликовано».
