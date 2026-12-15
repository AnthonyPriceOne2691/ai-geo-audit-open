# Verify report — Ч4.8а «Запрос и разбор PSI»

**Date:** 2026-12-15
**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T11:31:31Z)
<!-- Чтение ведущей 2026-12-15, дайджест на `b879611`: 105 утверждений. 42 без примера прочитаны
     в 09:57:48Z и с тех пор не менялись. Опоры — в спеке: 300 знаков (строка «иное»), повтор у
     5xx и перенаправления, `PROTOCOL_TIMEOUT`, 2048 байт, копия gzip; часть значений задаёт сам
     тест (`psi_set`). Сверх спеки и годно: время gzip — ноль, имя класса у пустого текста, `br` —
     «иное» без повтора. Шесть новых держат заявленное: страж корня, стоп по ограничению ключа,
     вычистка длинного списка и словаря. Поле — одной строкой: гейт поставки берёт значение до
     конца строки. -->

**Commit:**
- Вершина verify — этот отчёт поверх `807c9a7`; база — main `70e150e`. Первый отчёт — `6492842`
  поверх `f4e2355` (строки списка мёртвого кода) и `bd2a502`; на его вершине `91079a5` шли CI
  запроса и чтение риска.
- Код и тесты — коммиты 2026-12-11 (`a4975b5` красный, `23b0345` код, `d7d406b`, `cffc0c4`,
  `d16864c`, `c46caf4`, `10c7f8c`) и 2026-12-14 (`b105b8f`; ключ из видимых знаков ASCII —
  `dccea42` красный, `c771319` код, `c3b9e15`). Правки 2026-12-15 по CI и чтению риска: `905d98f` —
  путь к образцу окружения и страж корня, `b85286e` — красный, `807c9a7` — код.
- Мера гейта — файлов 15, net_loc 2041 (+2042/−1); предел 6000 и 60.

Класс M · П. Состав — пакет `speed` (`psi.py` — клиент и запрос, `psi_parse.py` — строгий разбор и
отказ по маркеру), настройки `config/speed.py`, подделка ответа `tests/psi_fakes.py`, четыре файла
тестов, строки `.env.example` и README «Ключи и настройки» — A1050–A1061, A2, A8, A23. Новых
зависимостей нет.

## Проба ответа Google

- Пробы 2–4 — 2026-12-11 местно (tasks): ключ заголовком в журналы httpx и httpcore не попадает,
  разбираемая глубина JSON — 9997, голая банка кук держит политику.
- Проба 1 (1а, 1б без ключа) и проба 5 (негодный ключ) — по слову владельца 2026-12-14: отказы
  той же формы, что у подделок A1056, код не правился (decisions).
- Форма замера с ключом (1в) — первым замером после выката с Ч4.8б: ключ попадает на сервер
  только с Ч4.8б (решение ведущей 2026-12-14, decisions; план, «Risks»). До того verify — на
  подделке по документации Google; иная форма громкая (A1054). Записи проб в репозиторий не
  кладутся.

## Прогоны

- Весь набор backend дважды — 2026-12-15, вершина `bd2a502`, свои Postgres и Redis в свежих
  контейнерах (tmpfs, порты на 127.0.0.1):
  - первый — 09:29:07Z–09:36:34Z: тестов 5828, упало 2, пропусков 0, 446 с;
  - второй — 09:36:36Z–09:45:34Z: тестов 5828, упало 2, пропусков 0, 537 с.
- Упали оба раза одни и те же два теста `test_envguard.py`:
  `test_a31_dotenv_in_the_working_directory_does_not_reach_the_tests` и
  `test_a31_dirty_environment_does_not_reach_the_tests` — подпроцесс теста идёт к Redis тестов по
  умолчанию мимо `TEST_REDIS_URL`; известный долг вне правки, файлы поставки его не трогают.
- Стражи исполнения в обоих прогонах: соединений пула выдано 1406, не возвращено 0, утечек 0,
  сбоев стражей 0. После прогонов контейнеры сняты, новых томов 0.
- Красное и зелёное ключа из видимых знаков ASCII — 2026-12-14 на архивах коммитов `dccea42` и
  `c771319` до перекладки: 7 упали «DID NOT RAISE», затем 110 из 110.
- CI запроса на `91079a5` — тесты, стек, гейты, скан образа и фронт зелёные; четыре доли порч
  Python не судили ничего: `test_a1061_key_is_a_secret_named_in_env_and_example` искал
  `.env.example` по глубине пути, а под mutmut тесты лежат уровнем глубже. Правка — `905d98f`:
  - в раскладке `backend/mutants/tests` без mutmut прежний файл даёт то же падение, что CI, новый —
    зелёный; все файлы тестов поставки в ней — 195 из 195;
  - страж `test_no_test_file_finds_the_root_by_depth` на прежней строке красный, с файлом и строкой.
- Весь набор после правок 2026-12-15 местно не повторялся: его гоняет CI на новой вершине. Местно —
  шесть файлов тестов поставки, 208 из 208.
- Отказ ключа с ограничением — красное и зелёное: на `b85286e` упали пять случаев из пяти, на
  `807c9a7` зелёные.
- Вычистка ответа — старый обход (`b85286e`) против нового (`807c9a7`) на 20 000 случайных тел,
  зерно 7, ключ — в 12 617 из них, в значениях и в именах полей, снимки — меткой: значения и порядок
  полей равны во всех.
- Точечные порчи своей обвязкой — два прогона; сегодня в функциях трёх модулей 868 порч:
  - 2026-12-11, текст `d7d406b` — 855 порч: `psi_parse.py` 660, живы 2; `psi.py` 181, жива 1;
    `config/speed.py` 14, живых 0;
  - 2026-12-15, `807c9a7` — функции, чей текст с `d7d406b` изменился: `_check`, `_verdict`, `_scrub`,
    `_maybe_text`, `_number`, `_typed`, `_value` — 157 порч, убиты все;
  - у прочих функций (711 порч) текст без докстрингов с `d7d406b` прежний — сверено диффом по
    функциям; в `config/speed.py` отличий нет;
  - живых две, обе равнозначны: `x_psi_client__mutmut_8` (`follow_redirects=False` убран) и
    `x_read_answer__mutmut_51` (`ensure_ascii=None`). Перепробованы 2026-12-15: у httpx 0.28.1
    умолчание — `False`; `json.dumps` с `None` и `False` равны на 20 000 случайных тел, зерно 11.
- CI запроса на `f1fe037` (2026-12-15) — тесты, стек, гейты, скан образа и фронт зелёные; `delivery`
  красная до подписи необратимого. Доли порч:
  - `config/__init__.py` и `speed/psi_parse.py` — убиты 664 из 665; `config/speed.py` — 14 из 14;
    `speed/psi.py` — 190 из 191. Это 868 порч выше и две порчи `env_names` в `config/__init__.py`;
  - живы две. Гейт имён не печатает; точечный прогон на `f1fe037`: живы те же
    `x_psi_client__mutmut_8` и `x_read_answer__mutmut_51`, обе порчи `env_names` убиты;
  - доля с `speed/psi_parse.py` красная: порог убитых пройден, но самопроверка гейта порч не
    уложилась в свои 240 с — она гоняет объединение тестов всей выборки. Предел не поднимается:
    чинит это отдельная поставка самопроверки (решение ведущей). Сдача — до неё, слияние — после
    неё и зелёного CI.

## Проверки

Свои прогоны 2026-12-15 в копии поставки:
- Хуки: стадия pre-commit по файлам ветки `70e150e..bd2a502` — Passed (21), прочие пропущены по
  типам файлов; хук коммита `f4e2355` — Passed.
- Стадия pre-push — первый прогон красный: гейт мёртвого кода назвал три поля замера —
  `SpeedRead.analyzed_at`, `Lab.long_tasks`, `Lab.script_weight` (тесты судят замер целиком, по
  имени поля читают Ч4.8б и Ч5.4). Правка — строки с причиной в
  `scripts/lint/dead-code-allowed.json` (`f4e2355`, decisions 2026-12-15), как у поля
  `with_lastmod` Ч4.3б; повтор pre-push по `70e150e..f4e2355` — Passed (6 из 6, страж корня в их
  числе). Код продукта правка не трогает.
- Гейт `delivery_check --require-ci --require-verify --diff-base 70e150e` на дереве verify — 0
  ошибок; предупреждений два: подпись необратимого (окно владельца — у ведущей) и примеры
  A1062–A1074 без тестов (Ч4.8б и Ч4.8в). До подписи дайджеста третьим было `asserts_reviewed_by`
  deferred.
- Доктор контура окружением джобы `gates` — DEAD 0 (AUTO 44, WEAK 15, ABSENT 0, TOOL 3, SKIP 14).
- Скан A23 по диффу и сообщениям коммитов — сверх строк автора 0.
- После правок 2026-12-15, по `70e150e..` вершина этого отчёта: pre-commit — Passed (22), pre-push —
  Passed (6 из 6), доктор — DEAD 0, скан — сверх строк автора 0; гейт — 0 ошибок; после
  подписи дайджеста предупреждений два: подпись необратимого и примеры Ч4.8б и Ч4.8в.
- Дайджест утверждений на `bd2a502` построчно совпал с листом чтения на прежней вершине `bbae771`
  (перекладка на `70e150e` тестов не меняла).

## Ревью рисковых мест

Чтение риска — вторая проверяющая, 2026-12-15, вершина bd2a502 на основе 70e150e.

Что прочитано:
- код и тесты целиком: `config/speed.py`, `speed/psi.py`, `speed/psi_parse.py`, `tests/psi_fakes.py` и
  четыре файла тестов;
- из спеки — «Защиты», «Безопасность» и «Что нужно от владельца».

Классы гейта:
- **безопасность** — `password`, `secret`, «пароль»;
- **интеграция** — `httpx`, `urllib`. `requests.append` — это список запросов подделки в
  `psi_fakes.py`, а не библиотека;
- **производительность** — `json.loads`, `json.dumps`, `re.compile`, `re.search`;
- **новый модуль** — пакет `speed`.

| Место | Что держит | Тест |
|---|---|---|
| Безопасность: ключ в запросе | `PAGESPEED_API_KEY` — `SecretStr`, в `repr` его нет. `measure` шлёт ключ только заголовком `X-Goog-Api-Key`, в адресе и `params` его нет. `API_URL` — постоянная кода, не настройка | `test_a1058_key_never_leaves`, `test_key_with_edge_visible_signs_goes_as_header`, `test_a1061_key_is_a_secret_named_in_env_and_example` |
| Безопасность: ключ к чужому хосту | `psi_client`: `follow_redirects=False`; `trust_env=False` — прокси и сертификаты из окружения не берутся; банка `CookieJar` без доменов | `test_a1057_redirect_is_not_followed`, `test_client_follows_no_redirects_reads_no_env_and_uses_psi_deadline`, `test_a1050_desktop_strategy_and_no_cookies_between_requests` |
| Безопасность: ключ в тексте | `_check` до запроса: ключ непустой, только знаки `!`…`~`, отказ без знаков ключа. Метку ставят `said` в причине и `_scrub` в копии ответа — и в значениях, и в именах полей. `register_secret` отдаёт ключ в вычистку журнала. Тест смотрит сырые записи журнала на DEBUG вместе с `httpx` и `httpcore` | `test_a1058_key_never_leaves`, `test_a1059_non_ascii_key_named_without_its_signs`, `test_a1059_key_with_space_or_control_sign_refused`, `test_key_with_space_inside_refused`, `test_key_in_a_field_name_is_labelled_in_the_copy`, `test_plain_refusal_with_broken_bytes_and_the_key`, `test_key_goes_to_log_redaction_and_seconds_count` |
| Безопасность: адрес с паролем | `_url_problem` до запроса: только `http` или `https` с хостом, без имени и пароля (`parts.password`), не длиннее `MAX_URL_BYTES`, без NUL. При отказе запросов 0 | `test_a1059_bad_input_refused_before_request`, `test_url_edges_refused`, `test_url_edges_accepted` |
| Интеграция: вызов Google | Один GET на `measure` через `GuardedTransport`, соединение только с публичными адресами. Срок — `PSI_SECONDS` (10–300 с), потолок тела — потолок обхода, повтора внутри нет. Исход — по маркеру тела (`_REASONS`, `_QUOTA_LIMIT`, `_LIGHTHOUSE_CODE`), а не по коду ответа. Сбой `httpx` — значение `SpeedRead`, не исключение | `test_a1057_connection_failure`, `test_a1057_answer_longer_than_psi_seconds`, `test_a1057_body_over_the_cap`, `test_a1056_google_errors_by_marker`, `test_bare_status_retries_on_redirect_and_5xx_only` |
| Интеграция: что уходит наружу | В Google уходит адрес страницы аудита параметром `url` — в этом функция замера. Строка об этом есть в спеке, спеку подписал владелец. В `src` `measure` никто не зовёт (`runtime_paths: none`): в бою вызовов нет до этапа Ч4.8в. Этап берёт только страницы домена аудита (A1069) | — |
| Производительность: разбор ответа | `json.loads` — тело не больше потолка. Бомба вложенности даёт `RecursionError`, исход — «не той формы». `_scrub` обходит стеком, без рекурсии. `json.dumps` копии работает на той же глубине, что принял разбор. `re.search` по `_QUOTA_LIMIT` и `_LIGHTHOUSE_CODE` идёт по тексту не длиннее 300 знаков после `said`. Время линейно по размеру ответа, базы нет | `test_a1054_nesting_deeper_than_parsing_is_form`, `test_a1054_wrong_form_is_loud`, `test_reason_is_cut_only_past_300_signs`, `test_copy_of_one_answer_is_the_same_bytes` |
| Деньги | Риска нет: запрос PageSpeed Insights бесплатен, платных вызовов в диффе нет | — |
| Цепочка гейтов: `scripts/lint/dead-code-allowed.json` (строка исполнителя на сдаче) | Три поля замера внесены с причиной: `SpeedRead.analyzed_at`, `Lab.long_tasks`, `Lab.script_weight`. Пороги и скрипты гейтов дифф не трогает; строку `analyzed_at` снимает Ч4.8б | гейт мёртвого кода на pre-push |

Свои прогоны проверяющей:
- четыре файла тестов скорости без сети и базы — зелёные, страж исполнения: утечек 0;
- root guard, baseline-ratchet, new-dependency и grep-правила `config-access`, `di-indirection`,
  `service-no-web`, `blind-error`, `unstructured-log` — OK.

Замечания к Ч4.8б, не блок:
1. **Ограничение ключа.** В строку владельцу о ключе: заводить ключ в проекте Google без оплаты и с
   ограничением API «только PageSpeed Insights API». Утёкший неограниченный ключ проекта с оплатой
   открывает платные API Google. Код этого не держит.
2. **Ключ окружения в вычистке журнала.** `config.psi` нет в `register_config_secrets(...)`
   (`logs/setup.py`, `alerts.py`). Ключ окружения маскируется только с первого `measure()` в
   процессе. Пути утечки до первого замера нет, но надёжнее добавить ключ в вычистку там, где
   Ч4.8б резолвит ключ.
3. **Комментарий `.env.example`.** Слова «пусто или заглушка — ключа нет, замера нет» станут верны
   только с `psi_key` Ч4.8б (A1062). До неё `measure(key="CHANGE_ME")` отправил бы заглушку в
   Google, но сейчас его никто не зовёт.

### Чтение риска до слияния

Третья проверяющая, 2026-12-15, вершина `91079a5`: [П] нет, два [М]; «да» — после правок. Обе
внесены в `807c9a7`, на `b879611` — «да», новых находок в коде нет.

| Место | Было | Стало | Тест |
|---|---|---|---|
| Безопасность и интеграция: отказ ключа | Стоп этапа давал только `API_KEY_INVALID`. Ключ с ограничением по адресу, сервису, сайту или приложению уходил в «иное»: запрос на каждую страницу выборки, каждый обречён; в причине — текст Google с адресом сервера (по выводу проверяющей, живого ответа нет) | Любая причина с приставкой `API_KEY_` — `key`, стоп, «ключ PageSpeed не принят Google». В таблице выше вместо `_REASONS` — `_KEY_REASON` и `_API_OFF` | `test_restricted_key_stops_the_stage` |
| Производительность: память вычистки | `_scrub` копировал пары каждого списка и словаря: пик разбора тела 10 МиБ — 504 МиБ у малых чисел, 287 у коротких строк, 183 у плотных словарей | Обход на месте: 72, 126 и 145 МиБ (замер проверяющей; само тело, 10 МиБ, в пики не входит). Граница ведущей — 176 МиБ: 256 у воркера минус его основа по замеру XLS. У плотных словарей по росту RSS вместе с телом — 174–175 из 176, запаса нет | `test_long_list_and_dict_are_cleaned_in_place` |

Чего защита не ловит: нарочно плотное тело у потолка 10 МиБ — пустые словари и списки, словари в
одно поле — займёт больше памяти, чем есть у копии воркера. Форму ответа задаёт Google, а не сайт;
потолок — как в спеке (решение ведущей, decisions), пересмотр — на живой сверке формы. В спеку
строка идёт парой при открытии Ч4.8б.

## Исполнение рисковых путей

`runtime_paths: none` — `measure` зовут только тесты; первый вызывающий — этап Ч4.8в (STATUS).
Форму замера с ключом сверит первый замер после выката с Ч4.8б (decisions).

## Убрано

Контейнеры прогонов и их тома сняты; копии и архивы для порч удалены; временных файлов в ветке нет.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 70e150e; ручные поля — на handoff -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 15 code (+8 outside breakers §3.4) / +2042/-1 (net +2041) |
| commits | 31 до коммита сдачи |
| time_to_accepted_spec | 2.7d |
| rework_after_done | 0 — после вердикта код не менялся |
| harness_hardened | yes — страж `test_no_test_file_finds_the_root_by_depth` в `backend/tests/test_mutants_layout.py`; новые оракулы `test_config_speed.py`, `test_speed_psi_parse.py`, `test_speed_psi_request.py`, `test_speed_psi_edges.py` и подделка `psi_fakes.py` |
| implement_retries | 1 — `d7d406b`: тесты и разбор по выжившим порчам. Красные примеры спеки и красные `dccea42`, `b85286e` — задуманные, не в счёт |
| verify_fails_before_green | 4 — гейт мёртвого кода на pre-push (→ `f4e2355`); CI на `91079a5`, четыре доли порч не судили ничего (→ `905d98f`); чтение риска, два [М] (→ `807c9a7`); CI на `f1fe037`, доля порч с `psi_parse.py` — предел самопроверки гейта, причина вне поставки |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Verdict

- [x] READY FOR HANDOFF

Сдача — решение ведущей 2026-12-15 при красной доле порч («Прогоны»). Слияние — после поставки
самопроверки порч и зелёного CI на вершине слияния.

## Assertion digest (ревью ожиданий, не кода)

База: `70e150e` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **105**, из них без ссылки на пример спеки:
**48**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A1061	assert (
A1061	assert config.PsiSettings().strategies == ("mobile", "desktop")
A1061	assert invalid_settings("worker", caught.value).split("\n")[1:] == [f"  PSI_STRATEGIES — {why}"]
A1061	assert psi.key.get_secret_value() == K
A1061	assert K not in repr(psi)
A1061	assert "PAGESPEED_API_KEY" in config.env_names()
A1061	assert re.search(r"(?m)^PAGESPEED_API_KEY=CHANGE_ME$", text)
-	assert invalid_settings("worker", caught.value).split("\n")[1].startswith(f"  {name} — ")
-	assert found == [], "корень по глубине — взять envguard.ROOT"
-	assert _by_depth(source, 3) == lines
-	assert bare(await measured()) == failed(
-	assert (await measured()).reason == reason
-	assert bare(await measured()) == failed(Kind.API, f"PageSpeed ответил {status}", retry=retry)
-	assert (await measured()).kind == Kind.KEY
-	assert bare(await measured()) == failed(Kind.API, "[1]", retry=False)
-	assert read == failed(Kind.KEY, "ключ PageSpeed не принят Google", retry=False, stop=True)
-	assert copy is not None
-	assert saved["rows"] == [
-	assert list(saved["named"].items()) == [
-	assert bare(read) == read_l()
-	assert (read.kind, read.retry, read.copy is not None) == (Kind.LIGHTHOUSE, retry, True)
-	assert bare(await measured()) == read_l(lab=lab)
-	assert (read.page, read.origin, read.origin_fallback) == (
-	assert (read.page, read.origin) == (Crux(site, site, site, site), Crux(none, none, none, none))
-	assert copy is not None and copy[4:8] == bytes(4)
-	assert (b"X-Goog-Api-Key", K.encode()) in google.requests[0].headers.raw
-	assert bare(await measured()) == failed(Kind.API, "\ufffd ключ gone", retry=False)
-	assert copy is not None
-	assert (K in text, json.loads(text)[LH]["x-ключ"]) == (False, 1)
-	assert bare(await measured()) == failed(Kind.NETWORK, "ConnectError", retry=True)
-	assert bare(await measured()) == failed(
-	assert google.requests == []
-	assert (await measured(url)).url == url
-	assert len(google.requests) == 1
-	assert redact(f"x {K}") == f"x {MASK}"
-	assert 0.05 <= read.seconds < 5
-	assert config.PsiSettings().strategies == expected
-	assert [kind.value for kind in Kind] == [
A1050	assert bare(read) == read_l()
A1050	assert read.seconds >= 0
A1050	assert (request.method, dict(request.url.params)) == (
A1050	assert request.headers["X-Goog-Api-Key"] == K
A1050	assert K not in str(request.url)
A1050	assert "Cookie" not in request.headers
A1050	assert read.copy is not None
A1050	assert audits(json.loads(copy))["total-byte-weight"]["numericValue"] == 1_843_712
A1050	assert audits(json.loads(copy))["cumulative-layout-shift"]["numericValue"] == 0.05
A1050	assert (SHOT in copy, "data:image/" in copy, copy.count("снимок снят")) == (False, False, 3)
A1050	assert K not in str(client.headers) and K not in repr(client)
A1050	assert bare(read) == read_l(strategy="desktop")
A1050	assert google.requests[1].url.params["strategy"] == "desktop"
A1050	assert "Cookie" not in google.requests[1].headers
A1051	assert bare(await measured()) == read_l(
A1051	assert bare(await measured()) == read_l(page=replace(PAGE_L, cls=gone, inp=gone, ttfb=gone))
A1052	assert bare(await measured()) == read_l(page=none_page)
A1052	assert bare(await measured()) == read_l(page=site_data, origin_fallback=True)
A1052	assert bare(await measured()) == read_l(page=none_page, origin=none_site)
A1053	assert bare(await measured()) == read_l(lab=lab)
A1054	assert bare(read) == failed(Kind.FORM, reason, retry=False)
A1054	assert bare(read) == failed(
-	assert (record.name, record.levelno, record.__dict__["field_path"]) == (
-	assert (K in text, "12.6.0" in text, "[[[[" in text) == (False, False, False)
A1060	assert bare(read) == read_l(
-	assert (client.follow_redirects, client.trust_env) == (False, False)
-	assert isinstance(client._transport, GuardedTransport)
-	assert client._transport.deadline == 45
-	assert client.timeout.read == 45
-	assert first.copy is not None and first.copy == second.copy
-	assert bare(second).origin == SITE_L
A1055	assert bare(read) == expected
A1055	assert len(google.requests) == 1
A1055	assert bare(first) == failed(
A1055	assert bare(second) == failed(
A1056	assert bare(read) == expected
A1056	assert (read.copy, len(google.requests)) == (None, 1)
A1057	assert bare(await measured()) == failed(Kind.NETWORK, "сбой соединения", retry=True)
A1057	assert len(google.requests) == 1
A1057	assert bare(read) == failed(Kind.NETWORK, "ответ дольше 0,2 с — оборван", retry=True)
A1057	assert len(google.requests) == 1
A1057	assert bare(read) == failed(Kind.TOO_BIG, "ответ PageSpeed больше 10 МиБ", retry=False)
A1057	assert len(google.requests) == 1
A1057	assert bare(read) == failed(Kind.API, "PageSpeed ответил 302", retry=True)
A1057	assert [request.url.host for request in google.requests] == ["www.googleapis.com"]
A1058	assert [read.reason for read in reads] == ["bad key ключ here", "сбой соединения: ключ", ""]
A1058	assert K not in repr(read)
A1058	assert copy is not None
A1058	assert (K in text, json.loads(text)["lighthouseResult"]["requestedUrl"]) == (
A1058	assert K not in record.getMessage() + repr(record.__dict__)
A1058	assert all(K not in str(request.url) for request in google.requests)
A1059	assert google.requests == []
A1059	assert str(caught.value) == "ключ PageSpeed со знаком вне ASCII — заголовок его не примет"
A1059	assert "psi-label" not in str(caught.value)
A1059	assert google.requests == []
A1059	assert str(caught.value) == why
A1059	assert "test-label" not in str(caught.value)
A1059	assert google.requests == []
-	assert str(caught.value) == why
-	assert "test-label" not in str(caught.value)
-	assert google.requests == []
-	assert request.headers["X-Goog-Api-Key"] == key
-	assert bare(read) == failed(Kind.API, "сжатие br — распаковать с пределом нечем", retry=False)
-	assert bare(await measured()) == failed(Kind.API, "Not Found", retry=False)
-	assert bare(await measured()) == failed(Kind.API, "Quota exceeded", retry=False)
-	assert (read.origin, read.origin_fallback, read.page is not None) == (SITE_L, True, True)
-	assert replace(read, page=None, origin=None, origin_fallback=False) == failed(
```

Примеры спеки (`delivery/active/spec.md`): A1050 A1051 A1052 A1053 A1054 A1055 A1056 A1057 A1058 A1059 A1060 A1061 A1062 A1063 A1064 A1065 A1066 A1067 A1068 A1069 A1070 A1071 A1072 A1073 A1074.

Привязаны к примерам: **A1050 A1051 A1052 A1053 A1054 A1055 A1056 A1057 A1058 A1059 A1060 A1061**. Остальные 48 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 48
