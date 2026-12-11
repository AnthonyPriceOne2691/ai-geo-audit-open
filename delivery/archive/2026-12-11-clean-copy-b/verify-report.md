# Verify report — (б) «Чистая копия»: значения ТЗ из кода в окружение, основа нового репозитория

- **Verifier:** agent:lead-session
- **asserts_reviewed_by:** yes (by=agent:lead at=2026-12-11T13:03:49Z)

## Проверки ведущей перед публикацией

Спека (б), «Объявление необратимого»: проверки 1, 2, 4 и 5 — до подписи объявления, проверка 3 —
после коммита сдачи. Итоговая вершина (б2) стоит поверх вершины до правки тестов: правка двух
тестов (A516, A344) и строки решений по чтению утверждений. Проверки 1 и 2 прошли на вершине до
правки по всему дереву и на итоговой — по разнице; проверка 5 — на обеих вершинах целиком.

1. **Скан значений по дереву вершины — вне допусков 0.**
   - Вершина до правки тестов, at=2026-12-11T12:21Z: 1130 файлов. 496 сильных попаданий — в
     файлах, которые правит сама (б); правило сканера отдаёт их суду после (б2). Прочитаны: 16 без
     правила, 143 рисковых в архиве и 49 вне архива — построчно, 288 общих в архиве — выборкой по
     два на признак. Все — свои числа: пределы настроек, таймауты, коды HTTP, размеры, даты,
     версии, числа и номера прогонов CI, значения тестов, публичные имена ботов. Значений
     требований среди них нет.
   - Разница до итоговой вершины, at=2026-12-11T12:57Z: три файла; в добавленных строках
     попаданий 0.
2. **Скан черновиков — новых 0.** Класс кодов требований по добавленным строкам и сообщениям
   коммитов: совпадения только в строках автора коммитов. Сканер секретов: на вершине до правки —
   592 файла, новых 0, подложенный пароль ловится (код 1); на итоговой — три изменённых файла,
   новых 0. Ссылок наружу в добавленных строках — 0.
4. **Имя, at=2026-12-11T12:46:09Z.** `ai-geo-audit-open` не находится: имя новое, переадресации
   нет. Закрытый репозиторий — под прежним именем, приватный, не в архиве.
5. **Гейты и весь набор** — своим клоном, своим окружением Python и копией модулей фронта,
   окружением джоб CI:
   - итоговая вершина, at=2026-12-11T13:08:45Z: pytest 5393 из 5393 с покрытием, smoke, покрытие
     изменённого (порог 70), `npm run check`, pre-commit по всем файлам, покрытие гейтов, доктор
     контура с `CI=true` — DEAD 0, храповик снимков, новые зависимости, мёртвый код, аудит
     зависимостей — зелёные;
   - вершина до правки тестов, at=2026-12-11T12:49:13Z: pytest 5393 из 5393 с покрытием, smoke,
     покрытие изменённого (порог 70), `npm run check`, pre-commit по всем файлам, покрытие гейтов,
     храповик снимков, новые зависимости, мёртвый код, аудит зависимостей — зелёные. Доктор
     контура без переменной `CI` — DEAD 2 «хук не установлен»: в свежем клоне хуков нет, в CI это
     SKIP.

## Verdict

Проверки 1, 2, 4 и 5 на итоговой вершине (б2) зелёные; чтение утверждений — «да» второй
проверяющей после двух правок. Проверка 3 — после коммита сдачи, перед выкладкой.

- [x] READY FOR HANDOFF

## Ревью рисковых мест

Дифф (б) читали ведущая и третья проверяющая — каждую вершину (б1) и (б2); правки подписанных
строк — сборкой «было → станет» побайтно. Ниже — разбор сводящей по классам, которые поднял гейт
(§12.5): что может сломаться и что это держит.

- **Безопасность** (`put-secret`, пароль). Новые ключи — не секреты, но их значений в репозитории
  нет: заготовка блока владельца в `.env.example` пустая, compose передаёт ключи пустыми
  (`${AUDIT_PAGE_LIMITS:-}` и остальные ключи), бой без ключа не стартует и называет имя (`_unset`,
  `UNSET` в `startup_checks.py`, A900). Отказы называют ключ и причину, а не значение:
  `owner_number` в `worker_copies.py`, строка «нет в файле» в `file_verdicts` у `deploy.py`.
  Пароли и маски журналов не тронуты: в `test_stack_oracle_up_password.py` правка — число копий
  `WORKERS` условным числом.
- **Транзакция БД** (`committed`). Транзакции сервиса не менялись: `committed` — фикстура тестов
  захвата и создания аудита (A516, A518, A522, A523), где число мест берётся из настроек, а не
  литералом. Ревизия `0011_audit_limits.py` — одна транзакция alembic: `DROP CONSTRAINT IF EXISTS`
  трёх прежних ограничений, снятие умолчания `page_limit`, два общих `create_check_constraint`;
  замок `audits` ждёт в пределе `lock_timeout` из `migrations/env.py`; данные не трогаются, откат
  пуст (A910–A913). Тестовые ревизии `probe_revisions` сдвинуты на номер вверх (`0012_*`,
  `0013_half_done`): номер `0011` занят.
- **Производительность** (`re.compile`, `json.dumps`, `json.loads`). Риска нет, потому что
  регулярки компилируются на импорте (`_DIGITS` в `audit_params.py`; `DIGITS_RE`, `LIMIT_RE`,
  `DURATION_RE` в `worker_copies.py`) и разбирают короткие строки окружения и ответа `config`
  compose — раз на старт или выкат, не в цикле по данным аудита и не в async-хендлере.
  `json.dumps` в `copies_overlay` — наложение из одного ключа `deploy.replicas`; в `registry.py` —
  слово докстринга `default_of`; `json.loads` — в тестах выката, читают записи.
- **Интеграция** (`httpx`, `urllib`). Новых внешних вызовов нет: `urllib` — контекст ханка с
  импортом `worker_copies` в `deploy.py`, `httpx` — контекст ханков `test_api_app.py` и
  `test_crawl_sitemap_read.py`. Внешних сайтов касается только пауза экономного режима: `pause_for`
  в `crawl/pace.py` берёт её через `need` в момент вызова, не задана — отказ с именем ключа; пустая
  строка — «не задана» (`_economy_empty_is_unset`), вне границ — отказ сборки настроек
  (`_economy_in_bounds`), потолок задержки не ниже паузы (`_max_delay_checked`).
- **Новые модули**: `config/audit_params.py` (`AuditSettings`, `need`), `deploy/worker_copies.py`,
  ревизия `0011_audit_limits.py`; тесты — `params_sample.py`, `test_config_audit.py`,
  `test_deploy_copies.py`, `test_migrations_audit_limits.py`, `test_stack_pools_growth.py`,
  `test_stack_rules_keys.py`.

## Исполнение рисковых путей

`runtime_paths` в STATUS — `deploy/**`, `docker-compose.yml`, `docker-compose.prod.yml`,
`backend/migrations/versions/`; задеты все четыре, порог — строкой waivers (`max_runtime_paths`,
слово владельца).

- `backend/migrations/versions/` — ревизия `0011_audit_limits.py` и правка `0006_audits.py`
  исполнены на настоящем Postgres: `test_migrations_audit_limits.py` — вверх на новой базе и на
  базе стенда с прежней `0006`, вниз на шаг и снова вверх (A910–A913). Весь набор backend
  `pytest -q -p no:cacheprovider` со своими `TEST_DATABASE_URL` и `TEST_REDIS_URL` — 5393 из 5393,
  at=2026-12-11T11:41:54Z (от этого прогона до вершины (б2) — комментарии пяти тестов, тесты A516
  и A344 и документы поставки; кода вне тестов — нет); весь набор на вершине (б2) —
  проверка 5 ведущей, at=2026-12-11T13:08:45Z.
- `deploy/**` — `deploy.py` с новым модулем `worker_copies.py` (наложение копий `copies_overlay`,
  ключи `NUMBER_KEYS`, отказ `owner_number`) исполнен тестами выката на подставном исполнителе
  docker по записям сервера: `test_deploy_copies.py`, `test_deploy_check.py`,
  `test_deploy_verify_copies.py` (A514) и прочие `test_deploy_*.py` в том же наборе,
  at=2026-12-11T11:41:54Z. На сервере — выкат основы после публикации: «Наблюдение после выката»
  (`verify` зелёный, строка копий «как задано»).
- `docker-compose.yml` — семь ключей из файла сервера (`${…:-}`; пусто — «не задан», бой отказывает
  именем): `test_stack_rules_keys.py`, `test_stack_pools_growth.py` и `test_startup_checks.py`
  (A900) в том же наборе, at=2026-12-11T11:41:54Z. Стек compose целиком поднимает оракул стека —
  джоба `stack` CI нового репозитория, первый прогон — запрос стража корня.
- `docker-compose.prod.yml` — правлены только комментарии (пересказ (а)); правила `--prod` судят
  файл тестом вида в том же наборе, at=2026-12-11T11:41:54Z; подъём — та же джоба `stack`.

## Пробы правки A516 и A344

Тесты A516 и A344 переписаны до сдачи по чтению утверждений без примера; каждую правку проверили
порчей кода на своих Postgres и Redis (tmpfs, `--rm`), at=2026-12-11T13:10:50Z:

- контроль — `test_audits_claim.py` и `test_audits_params.py`: 95 из 95;
- A516, без «срочные первыми» в `QUEUE_ORDER` (`claim.py`) — тест A516 красный, после возврата
  зелёный;
- A516, порядок по времени создания наоборот — тест A516 красный, после возврата зелёный;
- A344, предел длины запроса на единицу меньше (`QUERIES` в `params.py`) —
  `test_a344_queries_folded_in_order_and_trimmed` красный: отказ на длине, которую пример
  принимает; после возврата зелёный;
- A344, другое число в тексте отказа длины — `test_a344_query_refusals_in_words` красный в своём
  случае, после возврата зелёный.

Красное — код 1 со строкой FAILED своего теста и без ERROR; после каждой порчи файл кода побайтно
равен вершине, `git status` копии чистый.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base <срез main> -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 141 code (+451 outside breakers §3.4) / +3845/-1443 (net +2402) — на вершине (б2); коммиты подписи и сдачи кода не трогают |
| commits | 47 от среза до вершины (б2): (а) — 6, (б1) — 27 (с двумя добивками (а)), (б2) — 14; затем коммит подписи и коммит сдачи |
| time_to_accepted_spec | 0.0h по скрипту — спека подписана владельцем 2026-12-10T21:46:02Z, до открытия ветки (б); план и задачи — ведущей 2026-12-11T09:03:02Z |
| rework_after_done | 0 — код поставки после вердикта не менялся. Скрипт печатает «handoff not declared yet»: фаза handoff и перенос в архив идут одним коммитом |
| harness_hardened | yes — `backend/tests/params_sample.py`, `test_config_audit.py`, `test_deploy_copies.py`, `test_migrations_audit_limits.py`, `test_stack_rules_keys.py`, `test_stack_pools_growth.py` (новые оракулы); `.pre-commit-config.yaml` — только комментарий (пересказ (а)) |
| implement_retries | 5 — заходы после красного своего оракула: весь набор на дереве шва — A2 (своя) и A290 (снимок длины `deploy.py` на строку выше: копии вынесены в `worker_copies.py`); T3 — 25 тестов выката от условных записей сервера; весь набор на вершине (б1) до правки — A189 [api] в трёх тестах (бой api без ключей параметров); пара «одновременных» — 378 красных набора (выкат и оракул стека) до итоговой пары. Задуманное красное (тесты до кода, архив до правки) не в счёте |
| verify_fails_before_green | 3 — возвраты вершины (б2) по чтению ведущей: A918 и A927 без ссылки → коммит исполнителя «справочник»; подпись плана была записана не в той форме → правка STATUS и tasks; по чтению утверждений без примера второй проверяющей: A516 разошёлся с примером, приём длины A344 брался из постоянной кода → правка тестов. CI закрытого репозитория (б) не судит (спека, «Порядок», шаг 2) |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Убрано исполнителем (CONSTITUTION, п. 10)

- Временная ветка сухого прогона сдачи снята в 2026-12-11T12:15:28Z, папка архива сухого прогона —
  тоже; вершина (б2) и копия — чистые.
- Свои контейнеры тестовых Postgres и Redis — с `--rm`, `--pull never` и tmpfs; тома до и после
  каждого прогона — те же.
- Стенд проб A516 и A344: свои контейнеры сняты, томов столько же, сколько до стенда; порчи
  возвращены — файлы кода побайтно равны вершине, `git status` копии чистый.
- Черновики правок в публикацию не идут; их снос — после переносов веток, когда сверка сборкой
  больше не нужна.
- Ветки исполнителей (б) и сводящей в закрытом репозитории — после публикации и первого запроса,
  с теми, кто их завёл.

## Assertion digest (ревью ожиданий, не кода)

База: срез main до (б) · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **238**, из них без ссылки на пример спеки:
**135**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert found == times, f"вхождений {found}, ждали {times}"
-	assert (current, head, "users" in made) == (dbtools.HEAD, f"{USERS}_users.py", True)
A900	assert run.returncode != 0, out[-1500:]
A900	assert [name for name in gone if f"  {name} — " not in out] == [], out[-1500:]
A900	assert [name for name in given if name in out] == [], out[-1500:]
A900	assert "Traceback" not in out, out[-1500:]
-	assert 1 <= N < len(order), "условие набора: хотя бы один аудит взят и хотя бы одному места нет"
-	assert claims == {name: ("running", job(k), "a") for k, name in enumerate(took, 1)}
-	assert [found[name][4] is not None for name in took] == [True] * N
-	assert {name: found[name][1:] for name in left} == dict.fromkeys(left, queued)
-	assert said == taken(found["e0"][0], 1, N)
-	assert said == taken(number, 1, N)
-	assert said == [taken(found["c3"][0], 1, N), taken(number, 2, N)]
-	assert (before["e1"][1:], after) == (("queued", None, None, None), taken(found["e1"][0], 1, N))
-	assert str(refused.value) == f"Аудитов одновременно: в базе 50 — вне {low}–{high}"
-	assert said == Claimed(None, 1, N, f"задача {job(5)} уже держит аудит № {found['a'][0]}")
-	assert (still, other) == (False, taken(found["e1"][0], 1, N))
-	assert (code, still, other) == ("22012", False, taken(found["e1"][0], 1, N))
-	assert said == Claimed(None, 0, N, words)
-	assert busy == Claimed(None, 0, N, BUSY)
-	assert said == taken(found["b"][0], 1, N)
-	assert (said, stale.status) == (taken(number, 1, N), AuditStatus.RUNNING)
A902	assert (said, await count()) == (("не задан `AUDIT_PAGE_LIMITS`", False, 0), 0)
-	assert valid(params(priority_pages=pages)).priority_pages == [
-	assert valid(params(priority_pages=bare)).priority_pages == ["/"]
A908	assert len(valid(params(priority_pages=most), sample).priority_pages) == len(most)
A908	assert page_refusal(over, sample) == many_pages(sample)
A908	assert valid(params(priority_pages=[f"https://{P}{path}"]), sample).priority_pages == [path]
A908	assert TWO.priority_pages_max > ONE.priority_pages_max
A908	assert len(valid(params(priority_pages=over), TWO).priority_pages) == len(over)
-	assert valid(params(priority_pages=pages)).priority_pages == paths
-	assert valid(params(queries=five)).queries == ["q1", "q2", "q3", "q4", "q5"]
-	assert valid(params(queries=[WINDOWS, WINDOWS + " "])).queries == [WINDOWS]
-	assert valid(params(queries=[longest])).queries == [longest]
-	assert valid(params(queries=hundred)).queries == hundred
-	assert valid(without("queries")).queries == []
-	assert valid(params(queries=queries)).queries == queries
-	assert valid(params(competitors=rivals)).competitors == expected
-	assert valid(params(competitors=["a" * 200])).competitors == ["a" * 200]
-	assert valid(params(competitors=[sharp])).competitors == [sharp]
-	assert valid(without("competitors")).competitors == []
-	assert locale_refusal(valid(params(language="pl")), PAIRS) == (
-	assert locale_refusal(valid(params(country="DE")), PAIRS) == (
-	assert locale_refusal(valid(params()), []) == (
A906	assert given == [low, middle, high]
A906	assert valid(params(page_limit=high, mode="urgent"), sample)[6:8] == ("urgent", high)
A906	assert valid(params(), sample).page_limit == sample.page_limit_default
A906	assert refusal(params(page_limit=middle + 1), sample) == limit_text(sample)
A907	assert [refusal(raw, TWO) for raw in raws] == [limit_text(TWO), limit_text(TWO)]
A907	assert valid(params(), TWO).page_limit == TWO.page_limit_default
A908	assert valid(params(competitors=rivals), sample).competitors == rivals
A908	assert refusal(params(competitors=[*rivals, "extra"]), sample) == many_rivals(sample)
A908	assert TWO.competitors_max > ONE.competitors_max
A908	assert valid(params(competitors=rivals), TWO).competitors == rivals
-	assert marks(valid(params())) == (False, None, None, None)
-	assert marks(valid(unset)) == (False, None, True, None)
-	assert keys
-	assert {key: block.get(key) for key in keys} == dict.fromkeys(keys, PLACEHOLDER)
-	assert owner_block(text) == {"PROBE_B": PLACEHOLDER}
-	assert owner_block(text.replace(OWNER_MARK, "## другая пометка")) == {}
A930	assert keys
A930	assert key_gaps(keys, _example(), NEEDS, compose_environment()) == []
A930	assert key_gaps([PROBE], *PLACES) == []
A930	assert key_gaps([PROBE], *places) == [gap]
-	assert sorted(AUDIT_KEYS) == sorted(fields()) and len(fields()) == 6
-	assert config.AuditSettings in config.DOMAINS
-	assert set(fields()) <= set(config.env_names())
-	assert [key for key in params_sample.KEYS if one[key] == two[key]] == []
-	assert got == {name: getattr(sample, name) for name in names}
-	assert (before, config.need(config.audit, "parallel_max")) == (
-	assert unset.value.args == (f"не задан `{key}`",)
A903	assert refusal(bad.value) == [f"  {key} — {NOT_NUMBER}"]
A903	assert raw not in invalid_settings("api", bad.value)
-	assert refusal(bad.value) == [f"  AUDIT_PAGE_LIMITS — {NOT_VARIANTS}"]
-	assert refusal(bad.value) == ["  AUDIT_PAGE_LIMITS — варианты повторяются"]
A905	assert NOT_A_VARIANT not in params_sample.ONE.page_limits
A905	assert refusal(bad.value) == [
A904	assert refusal(bad.value) == ["  AUDIT_PARALLEL_DEFAULT — больше предела `AUDIT_PARALLEL_MAX`"]
A904	assert config.need(config.AuditSettings(), "parallel_default") == params_sample.ONE.parallel_max
A934	assert config.need(config.audit, fields()[dependent]) == value
A934	assert unset.value.args == (f"не задан `{other}`",)
-	assert config.need(settings, "page_limits") == tuple(values)
-	assert refusal(bad.value) == [f"  AUDIT_PARALLEL_MAX — {NOT_NUMBER}"]
-	assert 4 * PAUSE < CEILING < 32 * PAUSE, "условие набора: две ступени ниже потолка, пять — выше"
A909	assert params_sample.ONE.economy_pause_seconds != params_sample.TWO.economy_pause_seconds
A909	assert (pause_for(ECONOMY), pause_for(URGENT)) == (params.economy_pause_seconds, 0.25)
-	assert PAUSE < 2, "условие набора"
-	assert pause_for(ECONOMY, slowdown=3) == 8 * PAUSE
-	assert PAUSE < 2, "условие набора"
-	assert "CRAWL_ECONOMY_PAUSE_SECONDS" in str(refused.value)
-	assert pause_for(URGENT) == 0.25
-	assert (settings.economy_pause_seconds, settings.max_delay_seconds) == (None, 1)
-	assert (len(record.pages), record.end) == (1100, "не дочитан: адресов больше 1100")
-	assert max(variants) <= EDGE, "условие набора: варианты не выше порога роста"
-	assert [files_for_limit(limit) for limit in variants] == [FLOOR] * len(variants)
-	assert (files_for_limit(GROWING), files_for_limit(OVER)) == (GROWING_FILES, top)
-	assert gaps == (True,) * 3
-	assert all(size is not None for size in sizes.values())
-	assert [name for name, item in main["services"].items() if "deploy" in item] == []
A935	assert lines["снимок соседа"] == [
-	assert left_gb(available) < 10
-	assert (code, lines["ресурсы"]) == (1, refused(short(left_gb(available))))
-	assert check(ctx)[1]["ресурсы"] == refused(short(left_gb(available)))
-	assert left_gb(available, up=running) >= 10
A920	assert code == 1
A920	assert lines["файл окружения"] == refused("AUDIT_PRIORITY_PAGES_MAX: нет в файле — put-secret")
A920	assert all(
A932	assert code == 1
A932	assert sorted(line.removeprefix("отказ — ").split("; ")) == [
A932	assert all(
-	assert code == 1
-	assert lines["файл окружения"] == refused("AUDIT_PARALLEL_DEFAULT: нет в файле — put-secret")
-	assert lines["ресурсы"] == refused(
-	assert check(ctx)[1]["ресурсы"] == (want if left >= 10 else refused(short(left)))
-	assert (left_gb(EDGE_KB, params_sample.ONE.parallel_default) >= 10) and (
-	assert (code, line.startswith("ок — памяти после наших пределов")) == (0, True)
-	assert copies_tool().limit_bytes(raw) == size
A933	assert {name: keys for name, keys in found.items() if keys} == {
-	assert "deploy" not in compose_file("docker-compose.yml")["services"]["worker"]
-	assert {
A921	assert up(made, *GOOD)[0] == 0
A921	assert written == {"services": {"worker": {"deploy": {"replicas": sample.parallel_default}}}}
A921	assert stat.S_IMODE(made.paths.copies.stat().st_mode) == 0o600
A921	assert calls and all(argv[: len(overlay_head(made))] == overlay_head(made) for argv, _ in calls)
A923	assert code != 0
A923	assert raw in (None, "", "CHANGE_ME") or raw not in refusal.split(KEY, 1)[1]
A923	assert compose_calls(made) == []
A923	assert not made.paths.copies.exists()
-	assert up(made, *GOOD)[0] == 0
-	assert argv[-3:] == ("--prod", "--growth", str(sample.parallel_max))
-	assert code != 0 and compose_calls(made) == []
-	assert raw in (None, "CHANGE_ME") or raw not in refusal.split(GROWTH, 1)[1]
A924	assert up(made, *GOOD)[0] == 0
A924	expect = tool.wait_timeout(worker, copies)
A924	assert (float(argv[-1]), limit) == (expect, expect + 30)
A924	assert limits[0] < limits[1]
A921	assert (code, health.endswith("; worker — копий как задано")) == (0, True)
A921	assert str(sample.parallel_default) not in health.split(";", 1)[1]
A922	assert code != 0
A922	assert f"worker — живых копий {word} заданного" in health
A922	assert not any(ch.isdigit() for ch in health.split("worker", 1)[1])
-	assert code != 0 and "worker — наложения копий нет — сначала up" in health
-	assert per_copy is not None
-	assert tool.our_stack(made)[2]["worker"] == per_copy
-	assert limits["worker"] == sample.parallel_default * per_copy
-	assert sorted(p.name for p in target.parent.iterdir()) == [".env", ".env.example"]
-	assert f"общих {len(rec.server_machine())}, перезапусков 1" in seen and "шире 600" in seen
-	assert len(seen) == len(rec.server_machine()) and all(
A924	assert calls_of(ctx, *UP_STACK) == [((*head(ctx), *UP_STACK), IMAGES, float(UP_STACK[-1]) + 30)]
-	assert "здоровье: ок — здоровы 4 из 4; worker — копий как задано" in rows(log)
-	assert limits == [worst_raise(worker, COPIES) + 30]
-	assert GREEN[0].endswith("; worker — копий как задано")
-	assert f"режим: отказ — у worker-{LAST} нет LOG_FORMAT=json" in found
-	assert "здоровье: отказ — worker — живых копий больше заданного" in found
-	assert "здоровье: отказ — api — живых копий больше заданного" in found
-	assert f"{dbtools.HEAD} -> {dbtools.PROBE}" in run.stderr
-	assert "сбой посередине ревизии" in run.stderr
-	assert dbtools.alembic("upgrade", "head").returncode == 0
-	assert dbtools.alembic("upgrade", BEFORE_LIMITS).returncode == 0
A911	assert (found.get("ck_audits_page_limit"), found.get("ck_audits_priority_pages")) == (
A911	assert ("ck_audits_competitors" in found, dict(defaults)["page_limit"]) == (False, None)
A911	assert check.returncode == 0, check.stdout + check.stderr
A912	assert up.returncode == 0, up.stdout + up.stderr
A912	assert (found, after) == (expected, before)
A913	assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
A913	assert (down, again) == (expected, expected)
-	assert check(many(201)) == (1, "", "строк больше 200" + NL)
-	assert [check(SAMPLE_BYTES, format=3), check(SAMPLE_BYTES, sha256="0" * 64)] == [
A916	assert len(spoilt) == len(SAMPLE_BYTES)
A916	assert sum(a != b for a, b in zip(spoilt, SAMPLE_BYTES, strict=True)) == 1
A916	assert check(spoilt, sha256=sha) == (1, "", other + NL)
-	assert image_check(tmp_path, monkeypatch, manifest_of(SAMPLE_BYTES)) == 0
A917	assert manifest.Manifest(**(GOOD_MANIFEST | {"sha256": ""})).sha256 == ""
-	assert found.format == 2
A915	"""A311, A915: пустая база; Ф на стандартном вводе — `load - --expect Т(0) --reason проба`
-	assert cli("load", F, *signed(F, 0, reason)) == (0, WROTE.format(1, 6, 1), "")
-	assert cli("load", spoilt, *signed(F, 0)) == (1, "", "файл не в UTF-8" + NL)
-	assert cli("load", F, *signed(F, 0), format=3) == (1, "", formats + NL)
A927	assert found.versions[0][4:6] == (
-	assert sum(metric.in_geo_score for metric in catalogs.METRICS) == sum(
A927	assert (len(own), found) == (len(METRICS) + len(ANSWERS) + len(SAMPLE2), expected)
-	assert [(spec.name, spec.word, spec.default()) for spec in registry.SETTINGS] == REGISTRY
-	assert DEFAULT not in (HIGH, lower), "условие набора: умолчание ниже двух записей"
-	assert await values.current(session, "audits_parallel") == Versioned(DEFAULT, 0)
-	assert got == [
-	assert await values.current(session, "audits_parallel") == Versioned(lower, 2)
-	assert await rows(session) == [("audits_parallel", 1, HIGH), ("audits_parallel", 2, lower)]
-	assert await values.put_setting(session, "audits_parallel", DEFAULT) == Versioned(DEFAULT, 0)
-	assert await values.put_setting(session, "audits_parallel", HIGH) == Versioned(HIGH, 2)
A931	assert await rows(session) == []
A931	assert await values.put_setting(session, "audits_parallel", HIGH) == Versioned(HIGH, 1)
A910	assert await values.current(session, "audits_parallel") == Versioned(DEFAULT, 0)
A910	assert await values.put_setting(session, "audits_parallel", HIGH) == Versioned(HIGH, 1)
A910	assert refused.value.args == (PARALLEL,)
A910	assert above <= TWO.parallel_max, "условие наборов: второй предел выше первого"
A910	assert TWO.parallel_default != DEFAULT, "условие наборов: умолчания разные"
A910	assert await values.current(session, "audits_parallel") == Versioned(TWO.parallel_default, 0)
A910	assert await values.put_setting(session, "audits_parallel", above) == Versioned(above, 1)
-	assert ["AUDIT_PARALLEL_DEFAULT" in str(e.value) for e in (read, written)] == [True, True]
-	assert await values.current(session, "audits_parallel") == Versioned(HIGH, 1)
-	assert "AUDIT_PARALLEL_MAX" in str(refused.value)
-	assert await rows(session) == []
A926	assert registry.PARALLEL_MIN < HIGH - 2, "условие набора: три записи выше нижнего края"
A926	assert await rows(committed) == [first, ("audits_parallel", 2, winner)]
-	assert "deploy" not in worker
-	assert step.OWNER["AUDIT_PARALLEL_DEFAULT"] == str(COPIES) and COPIES >= 2
-	assert (found, found.room) == ((sum(PARTS.values()), 50, PARTS), 44)
-	assert tally(config) == (67 + COPIES * 3, 50, PARTS | {"api": 65})
-	assert tally(config).used == 44 + extra
A925	assert found.parts == FIXED | {"worker": sample.parallel_max * PER_COPY}
A925	assert (found.used <= found.room, found.room) == (True, ROOM)
A925	assert sr.check(prod(), prod=True, growth=sample.parallel_max) == []
A925	assert sr.check(prod(), prod=True, growth=OVER - 1) == []
A925	assert found == [sr.Violation("db-connections", None, None, WHY)]
A925	assert (code, out.splitlines()[:-1]) == (1, [f"db-connections: стек — {WHY}"])
A925	assert (code, out.splitlines()[:-1]) == (0, [])
-	assert tally(growth, replicas).parts == FIXED | {"worker": copies * PER_COPY}
-	assert (code, out) == (2, REFUSED)
-	assert startup_checks.required("api") == frozenset(api | set(BOT_PAIR) | set(API_KEYS))
-	assert config["services"]["worker"]["deploy"] == {"replicas": copies}
-	assert {service: len(names) for service, names in READERS.items()} == {"api": 4, "worker": 2}
-	assert {name: given[name] for name in names} == keys(*names)
-	assert sr.check(config) == []
-	assert sr.check(config) == [violation]
A901	assert [line.strip() for line in str(refusal.value).splitlines()[1:]] == [PAUSE_UNSET]
A901	assert prod(monkeypatch, "api", **env) == []
A900	assert found == [
A900	assert re.search(r"[0-9]", str(refusal.value)) is None, refusal.value
A900	assert found == [sc.Problem("AUDIT_PARALLEL_MAX", sc.UNSET)]
A900	assert names(prod(monkeypatch, "api", **env)) == API_KEYS
A900	assert names(prod(monkeypatch, "worker", **env)) == WORKER_KEYS
A900	assert prod(monkeypatch, "reference", **env) == []
A900	assert prod(monkeypatch, "migrate", **env | {"DATABASE_URL": DSN_MIGRATE}) == []
-	assert prod(monkeypatch, "worker", **env) == []
-	assert (given, sc.UNSET) == ([sc.Problem(pause, sc.UNSET)], "не задан")
-	assert prod(monkeypatch, "api", **env) == []
A902	assert sc.problems(process, app=config.AppSettings()) == []
A919	assert stored.timeout == JOB_TIMEOUT_SECONDS != Queue.DEFAULT_TIMEOUT
```

Примеры спеки (`delivery/active/spec.md`): A900 A901 A902 A903 A904 A905 A906 A907 A908 A909 A910 A911 A912 A913 A914 A915 A916 A917 A918 A919 A920 A921 A922 A923 A924 A925 A926 A927 A928 A929 A930 A931 A932 A933 A934 A935 A936 A937 A938 A939 A940.

Привязаны к примерам: **A900 A901 A902 A903 A904 A905 A906 A907 A908 A909 A910 A911 A912 A913 A915 A916 A917 A919 A920 A921 A922 A923 A924 A925 A926 A927 A930 A931 A932 A933 A934 A935**. Остальные 135 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 135
