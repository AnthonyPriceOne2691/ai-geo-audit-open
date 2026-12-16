# Verify report — Ч4.1б «Сеть наружу у воркера и память чтения карт»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T15:52:16Z)

## Перекладка на вечернюю цепочку

Основа — `df0328d`: вечерняя цепочка `478d9e7` с Ч3.7 и Ч3.12б и поверх неё Ч5.1б. Сверила `git
range-diff`: прежние 37 коммитов — те же, кроме названных ниже.

Руками:
- `scripts/lint/dead-code-allowed.json` — список основы целиком, в нём одна моя строка: `with_lastmod`
  переехала из `sitemap_read.py` в `sitemap_record.py`.
- `config/crawl.py` — основа вынесла туда проверки обхода из `domains.py`; потолок ответа 16 МиБ и
  предел файлов карты перенесены туда же, `domains.py` — как в основе.
- `test_config_check.py` — процесс `worker` в таблицу ролей добавили обе стороны: запись одна.
- `delivery/active/` — тексты этой поставки целиком; архивы — как в основе.

По смыслу, без конфликта git:
- `test_worker_pause.py` пришёл из Ч3.5а без сторожа зависания — сторож добавлен: иначе краснеет
  «каждый модуль тестов воркера — со сторожем» (A535).
- `deploy/README.md` — пик памяти копий worker командой: сигнал наблюдения без строки в памятке не снял
  бы никто (урок основы).

Слились сами, прочитаны глазами, моя правка в них та же построчно: `.env.example`, `README.md`,
`crawl/robots_read.py`, `test_stack_rules.py`, `deploy/README.md`, `docker-compose.yml`,
`scripts/lint/adapted.json`. Новый код основы против пределов этой поставки: `crawl/page_fetch.py`
читает тело потоком, тел перенаправлений не берёт; `speed/psi.py` берёт потолок из тех же настроек.

Прогоны после перекладки, свои контейнеры:
- По тронутым путям на `478d9e7` (тот же код поставки), 15:59:38–16:04:31Z: файлов 106 из 247, тестов
  4090, зелёных 4089; `test_a965` — зелёный. Красный `test_without_redis_the_run_stops_once` — от
  пробного плагина, что подменял вложенному pytest нарочно мёртвый адрес Redis; плагин поправлен.
- На `df0328d`, 16:06:38–16:10:10Z: задетое Ч5.1б, тесты воркера и `test_redistools.py` — файлов 42
  из 252, тестов 1407, все зелёные.
- Охват вместе — 123 файла из 252; остальное и полный набор судит джоба `tests` CI. Тесты с меткой `chromium`
  идут шагом CI в образе службы браузера.
- Проверено разово: новая команда пика памяти — на своих контейнерах, обе строки напечатаны.
- Гейты на новой основе: ruff, mypy strict (182 файла), слои, мёртвый код (638 файлов) — зелёные; гейт
  поставки — ошибок 0. Дайджест прежний: отличается строка базы.

## Прогоны до перекладки

База — вершина Ч3.7 `0c2dec2`, код — `bfec490`. Хеши этого раздела и «Чтения риска» — прежней ветки;
те же коммиты на новой основе — с теми же заголовками.

- Полный pytest на своих контейнерах, двумя заходами: файлов 209 из 209, тестов 6744, зелёных 6743.
  Первый — 2670c6c, 15:07:38–15:20:32Z, кончен пределом слота: файлов 166, тестов 5233. Второй —
  b51051b (от первого — один файл тестов), 15:26:15–15:30:00Z: остальные 43 файла и четыре файла
  ещё раз, 1636 зелёных.
  - Красный один — `test_a965_…`: откат на шаг снимает ревизию Ч3.7, а не журнал смен. Он не наш и
    уже поправлен в Ч3.7 (`bfdd2f7`), на новой основе зелёный.
  - Найден ложный красный у `test_a1514_index_file_long_after_percent_encoding`: адрес теста — из
    знаков `a`, как и секрет подписи в тестах старта; страж журналов запоминал секрет и узнавал его
    в адресе. С этим секретом до правки — красный, после — зелёный at=2026-12-15T15:25:11Z.
  - Два `test_envguard` идут с плагином, что даёт вложенному pytest адрес своего Redis: общий
    Redis на машине погашен. Без него красные; в CI плагина нет и он не нужен.
- Проба К13 в контейнере с лимитом копии 256 МиБ: худший пик группы — 174,3
  МиБ, запас 81,7; сумма A1521 — 188,3 из 192 at=2026-12-15T14:35:16Z (код `a39b882`: сервис с
  тех пор не менялся).
- Гейты формы: ruff, mypy strict (138 файлов), мёртвый код (495), слои, дубли, AST — зелёные; хуки
  каждого коммита — зелёные; гейт поставки — ошибок 0.
- Ручные порчи (`plan.md`, L391): К12 — 31 из 31, К8 — 11 из 11, К7 — 11 из 11, К13 — 5 из 5;
  после чтения риска — 65 из 67 и 85 из 86. Живы равнозначная и прежняя строка Ч4.1а. Прогонщик:
  24 порчи, первым прогоном живы три. `setpgid` в ребёнке и вид исключения по SIGTERM убиты новыми
  случаями (`slow-parent`, `link-guard`), красное — своим прогоном at=2026-12-15T15:05:03Z. Живой
  оставлен `waitpid` после снятия группы: без него снятый ребёнок — зомби до выхода прогонщика. Снятие
  задержки SIGTERM вокруг `fork` — красное на `test_sigterm_ends_the_run_and_cleans_up[at-fork]`.

## Чтение риска

Проверяющая чтения риска, 2026-12-15. Сеть — «да» на `f2c7c50`. Память карт — три захода: шесть
входов выше четырёх потолков, все закрыты, на каждый тест, красный до правки; «да» на `8e0a29e`.
После перекладки `crawl` и `net` те же побайтно. Прогонщик самопроверки — «да» на `a39b882` и на
`dfc2039`, где по её замечаниям поправлены слабый тест и проглоченный сигнал. Итоговое
«да» на всю поставку — `bfec490`, блокирующих нет; основание срока сторожа 60 с принято, сверено с
отчётом CI: самый долгий файл тестов воркера там идёт 35,7 с целиком.

## Исполнение рисковых путей

- `docker-compose.yml`: прогнал `pytest tests/test_stack_rules_egress.py tests/test_stack_rules.py
  tests/test_deploy_egress.py` — правила сетей по сервису: `out` только у worker, по поломке —
  одна находка (A530, A531) at=2026-12-15T15:30:00Z. Стенд стека (A532, A533) — джоба `stack` CI на
  вершине сдачи.
- `deploy/`: дифф задел только `deploy/README.md` (текст: сети, пик памяти копий, снятие `out` после отката); тем же
  прогоном `tests/test_deploy_up.py` и `tests/test_deploy_egress.py` — разовый старт заводит и
  снимает `out`, `out` у api — отказ правил `--prod` до старта (A536) at=2026-12-15T15:20:32Z.

## Ревью рисковых мест

- `docker-compose.yml`, сеть `out`: ошибка в `networks` открыла бы выход api, db или redis. Судят
  `stack_rules.segments` по каждому сервису (A531, восемь поломок) и стенд: у них `ENETUNREACH` (A532).
- `worker` с выходом наружу: взломанный процесс вынесет мастер-ключ и пароль базы — защита адресов
  режет адреса внутри, а не наружу. Не закрыто, названо в README; правила хоста — Ч4.1в.
- `net/transport.py`, `body_limit`: предел 64 КиБ на тело перенаправления действует для всех, кто
  ходит через защиту. Ответ с кодом перенаправления без `Location` читается целиком (A1523, A1522).
- `crawl/robots_read.py`, `fetch_within`: круг «ответ — поток» разорван, поток ответа пуст. Кто
  возьмёт тело не из `content`, получит пустое; таких мест нет.
- `crawl/sitemap_feed.py`: память expat считается по замерам версии 2.8.1. Другая версия в образе
  может держать больше. Версию образа и пик в нём показывает проба К13 выше.
- `crawl/sitemap_names.py`: пространства имён — свой код. Часть нестрогой разметки читается без
  признака; записи те же на 60 000 случайных карт, расхождения — 60, все в месте или словах признака.
- `sitemap_parse._xml`, поиск после ошибки: бюджет поиска тот же, что у разбора, — память разборщика
  должна быть отпущена до него (`release`). Держит тест, красный до правки (6,4 потолка).
- `scripts/mutation_recheck.py`: ошибка сделала бы живую порчу «убитой», и гейт CI — зелёным зря.
  Новое правило «упал начатый тест» проходит те же страж чистоты и повтор.

По классам, что подняли слова диффа:

- **Безопасность** (`secret`, `permission`): хук `secrets-baseline-test` гоняет тест
  снимка секретов до выкладки — ошибка в его масках пропустила бы снимок без проверки; маски судит
  A535. В README — какие секреты у worker. `PermissionError` в прогонщике глушится только у
  `setpgid` и `killpg`. Новых секретов и прав нет.
- **Транзакция БД** (`commit`): риска нет, потому что кода с базой дифф не меняет: слова —
  из тестов хуков pre-commit, `adapted.json` и фикстуры `committed` в `test_worker_audit_run.py`.
- **Производительность** (`re.compile` в `sitemap_parse.py`, `re.search`, `json.dumps` в прогонщике): счёт на каждом
  куске поля замедляет разбор — 50 000 записей 0,14 → 0,18 с, с амперсандами 0,22 → 0,28 с. Отчёт
  порчи — три короткие строки JSON на тест.
- **Цепочка гейтов** (`pre-commit-config`, `scripts/lint/`): новый хук `secrets-baseline-test` стоит на
  pre-push и только добавляет проверку; прежние хуки не меняются. `adapted.json` — запись о прогонщике
  самопроверки порч, `dead-code-allowed.json` — тот же запас с новым путём.
- **Новый модуль** (`sitemap_bounds`, `sitemap_feed`, `sitemap_inflate`, `sitemap_names`,
  `sitemap_queue`, `sitemap_record`, `sitemap_search`): части чтения карт, их зовут `sitemap_parse` и
  `sitemap_read`; новых входов в сервис нет, слои и мёртвый код — гейтами.
- **Интеграция** (`httpx` в `robots_read.py`, `sitemap_bounds.py`, `sitemap_read.py`): разрыв круга
  подменяет поле `stream` ответа httpx, хук границы адреса стоит в `event_hooks`. Обновление httpx
  может сломать оба; краснеют A1524 и A1518.

## Откуда взято ожидаемое у тестов без номера примера

| Тесты | Ожидаемое | Откуда |
|---|---|---|
| `test_memory_expat_keeps_is_charged_once_and_whole`, `test_field_of_short_pieces_is_judged_inside_a_chunk`, `test_giant_field_…`, `test_giant_token_…`, `test_index_with_families_within_four_ceilings` | пик с телом ≤ четырёх потолков, сверх — «обрезан» | спека, К12; входы — чтение риска и свой перебор |
| `test_attributes_of_a_tag_in_two_chunks_are_charged_together` | 11 000 атрибутов — целиком, 12 000 — «обрезан» | счёт руками: бюджет 8 МиБ (К12) и 512 байт на атрибут (decisions, замер до 425) |
| `test_what_expat_keeps_stays_in_the_count` | буфер ×2 от длинной лексемы, строки тега ×8, DTD ×16 | счёт руками по длинам входа; множители — decisions, замеры expat |
| `test_field_cost_is_not_below_the_memory`, `test_name_cost_is_not_below_the_memory` | счёт между живой памятью и двумя её | замер `tracemalloc` в самом тесте |
| `test_names_are_counted_once_and_scopes_until_the_end` | имя — раз, объявление — пока тег открыт | устройство expat: имён не забывает (замер, decisions); область объявления — Namespaces in XML, §6.1 |
| `test_parser_is_freed_without_the_collector` | разборщика в памяти нет | спека, К15 |
| `test_short_dtd_and_broken_map_…`, `test_records_within_the_budget_…`, `test_long_comment_inside_the_map_…`, `test_families_share_only_at_an_index` | обычная карта — целиком, без «обрезан» | прежнее поведение Ч4.3а; К12 режет только сверх бюджета |
| `test_expat_buffer_is_charged_four_times_the_token` | граница у 2 МиБ несъеденного при бюджете 8 МиБ | счёт руками: 8 МиБ / 4; вчетверо — замер expat (decisions) |
| `test_tag_waiting_for_its_end_over_64_kib`, `test_giant_entity_reference_…`, `test_element_name_over_2048`, `test_long_comment_is_not_a_long_tag` | стоп на теге и ссылке длиннее 128 КиБ (от 64 КиБ по кускам), на имени длиннее 2048; комментарий — не стоп | спека, К12 с парой владельца 2026-12-15 |
| `test_long_first_tag_of_another_kind_…`, `test_long_root_tag_after_a_long_comment_…`, `test_root_after_refused_attributes_…` | вид файла — по первому тегу; адреса — поиском | спека Ч4.3а (корень по имени) и К12 «адреса после стопа — поиском» |
| `test_element_declarations_are_still_read` | без признаков | прежнее поведение Ч4.3а; отказ К12 — только на атрибутах |
| `test_unbound_attribute_prefix_…`, `test_unbound_prefix_of_the_root_…`, `test_name_with_a_stray_colon_…`, `test_namespaces_by_scope` | признаки «unbound prefix» и «not well-formed» с местом тега, записи на месте | разбор expat с пространствами имён на `f2c7c50`, снят до правки |
| `test_text_line_of_2048_…`, `test_text_line_of_astral_signs_…`, `test_text_line_long_by_bytes_…` | 2047 — запись или «не адрес», 2048 — отсев | спека, К9; 12 знаков на знак вне BMP — процент-кодирование UTF-8, счёт руками |
| `test_long_text_line_counts_toward_the_entries_limit`, `test_inflated_over_the_ceiling_…`, `test_absent_file_with_final_url_…` | предел записей, ровно потолок, «нет» | прежнее поведение Ч4.3а и Ч4.3б |
| `test_encoding_sign_of_the_parse_…`, `test_text_of_512_stays_whole` | 512 — целиком, 513 — 511 и «…» | спека, К10 и К11 |
| `test_long_line_after_another_file_is_read` | запрошена по полному адресу | спека, К10 |
| `test_text_map_line_of_the_whole_body_is_not_copied` | сверх тела — меньше половины потолка | спека, К12 «без копий тела» |
| `test_index_of_exactly_the_rest_…`, `test_seen_address_…`, `test_url_limit_end_stays_…`, `all_families` | порядок, причина конца, счёт записей | спека, К8; порядок — прежний Ч4.3б |
| `test_every_worker_test_module_uses_the_hang_dump_guard` | модулей без сторожа нет | спека, A535 |
| `test_process_exit_…` (два), `test_code_1_after_the_last_test_…` | `killed`, «страж чистоты», «повтор порчи», «код 1 без упавшего теста» | решение ведущей 2026-12-15; слова статусов — спека «Самопроверка порч», К3 и К4 |
| `test_processes_of_a_mutant_end_with_it` (и `slow-parent`), `test_sigterm_ends_the_run_…`, `test_child_takes_sigterm_…` | подпроцесса нет, уборка прошла, коды 143 и −15 | решение ведущей 2026-12-15; 143 = 128 + 15 — как у оболочки; проглоченный сигнал — чтение риска |
| `test_two_breaks_of_one_service_…`, `test_ordinary_networks_…` | одна находка, сети по алфавиту | спека, К1 и A531 |

Примеры A1522–A1528 записаны в спеку позже своих тестов: вход и границу каждого дало чтение риска,
тест был красным до правки, а строку примера с парой К12 и К15 владелец подписал 2026-12-15 в
12:58:48Z. Ожидание у них — «не выше четырёх потолков» или стоп с признаком, а не число из кода.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T16:36:03Z на `fa4895d`: меньше спеки нет — примеры A530–A536 и
A1510–A1528 с тестами; чтение риска — «да» на `bfec490`, места слияния с новой основой — «да» на
`fa4895d`; память копии воркера по К13 — 174,3 из 256 МиБ. Условие — зелёный CI запроса.

## Assertion digest (ревью ожиданий, не кода)

База: `df0328d` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **152**, из них без ссылки на пример спеки:
**73**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A535	assert (found.get("stages"), found.get("pass_filenames")) == (["pre-push"], False)
A535	assert ("pytest" in words, "--noconftest" in words) == (True, True)
A535	assert [word for word in words if word.endswith(".py")] == [BASELINE_TEST]
A535	assert caught_by(hook(load(HOOKS), BASELINE_HOOK), path) is runs
A534	assert (done.returncode, done.stderr, done.stdout) == (1, f"{head}\n  {reason}\n", "")
A1522	assert (record.files[0].outcome, len(record.pages)) == (Outcome.READ, 1)
A1522	assert peak < 4 * MIB, round(peak / MIB, 1)
A1523	assert len(PAGE) > 64 * KIB
A1523	assert (file.outcome, file.signs, file.truncated) == (Outcome.READ, (), False)
A1523	assert [page.url for page in record.pages] == [at("/r")]
A1523	assert requested(site)[:2] == [at("/r0.xml"), at("/r1.xml")]
A1524	assert [file.status for file in record.files[:13]] == [200] * 13
A1524	assert peak <= 4 * MIB, round(peak / MIB, 1)
A1524	assert len(record.pages) == 12
A1524	assert peak < 1.5 * MIB, round(peak / MIB, 1)
A1525	assert (result, longest <= len("xmlns:p")) == (SitemapFile(Kind.MAP), True)
A1525	assert peak + len(body) <= 4 * C, round(peak / MIB, 1)
A1525	assert parse(body, limit=C) == SitemapFile(Kind.MAP, (Entry(at("/after")),), (LONG_TOKEN,))
A1526	assert result == SitemapFile(Kind.MAP, (Entry(at("/after")),), (LONG_TOKEN,))
A1526	assert peak + len(body) <= 4 * limit, round(peak / MIB, 1)
A1527	assert len(body) <= C
A1527	assert result == SitemapFile(Kind.MAP, (Entry(at("/after")),), truncated=True)
A1527	assert peak + len(body) <= 4 * C, round(peak / MIB, 1)
A1527	assert len(body) <= C
A1527	assert (result.kind, result.signs, result.truncated) == (Kind.MAP, (), True)
A1527	assert peak + len(body) <= 4 * C, round((peak + len(body)) / C, 2)
-	assert len(attrs) < 128 * KIB
-	assert parse(body, limit=MIB) == expected
-	assert peak + len(data) <= 4 * C, round((peak + len(data)) / C, 2)
-	assert (len(result.entries), result.truncated) == (count, True)
-	assert peak + C <= 4 * C, round((peak + C) / C, 2)
-	assert names.kept == buffer + rest, (names.kept, buffer, rest)
-	assert not [kept for kept in gc.get_objects() if isinstance(kept, expat.XMLParserType)]
-	assert live <= held <= 2 * live, (live, held)
-	assert parse(f"{dtd}{HEAD}{AFTER}{TAIL}".encode(), limit=C) == expected
-	assert (len(result.entries), result.truncated, len(result.signs)) == (1000, False, 1)
A1527	assert result == SitemapFile(Kind.MAP, dropped={Drop.ENTITY: 1})
A1527	assert peak + len(body) <= 4 * C, round((peak + len(body)) / C, 2)
A1528	assert parse(body, limit=C) == expected
-	assert parse(body.encode(), limit=C) == expected
-	assert parse(body.encode(), limit=C) == SitemapFile(Kind.NONE, signs=(LONG_TOKEN,))
-	assert parse(f"{body}</n:urlset>".encode(), limit=C) == expected
-	assert parse(body, limit=C) == SitemapFile(Kind.MAP, (Entry(at("/p")),))
-	assert (len(tag), body.index(tag)) == (length, start)
-	assert parse(body.encode(), limit=C) == expected
-	assert parse(body, limit=C) == SitemapFile(Kind.MAP, (Entry(at("/after")),))
-	assert parse(body.encode(), limit=C).signs == (LONG_TOKEN,)
-	assert parse(body.encode(), limit=C) == expected
-	assert parse(body.encode(), limit=C) == SitemapFile(Kind.MAP, expected, (sign,))
-	assert parse(bound.encode(), limit=C) == SitemapFile(Kind.MAP, expected)
-	assert parse(body.encode(), limit=C) == expected
-	assert parse(body, limit=C) == SitemapFile(Kind.MAP, (Entry(at("/p")),), (sign,))
-	assert parse(body.encode(), limit=C) == expected
-	assert parse(bare, limit=C) == SitemapFile(Kind.MAP)
-	assert parse(plain.encode(), limit=C) == SitemapFile(Kind.MAP, (Entry(at("/after")),))
-	assert names.open("p:a", attrs) == ("urn:p", "a", "p")
-	assert (names.open("b", []), names.held > opened) == (("urn:d", "b", ""), True)
-	assert 0 < seen < opened + 400
-	assert (names.open("p:a", []), names.open("p:a", attrs)) == (UNBOUND, ("urn:p", "a", "p"))
-	assert (names.held, names.charged()) == (seen, 0)
-	assert names.held > seen + 10_000
-	assert names.charged() == 7
-	assert live <= held <= 2 * live, (count, live, held)
A1513	assert (result.entries, dropped(result)) == ((Entry(short),), {LONG: 1})
A1513	assert (result.kind, result.entries, dropped(result)) == (Kind.TEXT, (Entry(short),), {LONG: 1})
A1513	assert ([page.url for page in record.pages], record.dropped) == ([short], {LONG: 1})
A1514	assert ([page.url for page in record.pages], record.dropped) == ([fits], {LONG: 1})
A1514	assert ([file.url for file in record.files], record.dropped) == ([S_XML, fits], {LONG: 1})
A1514	assert (result.entries, dropped(result)) == ((Entry(fits),), {LONG: 1})
-	assert dropped(result) == {LONG: 1, Drop.NOT_URL.value: 1}
-	assert (result.entries, dropped(result)) == ((Entry(fits),), {LONG: 1})
-	assert (len(result.entries), dropped(result), result.signs) == (
-	assert (len(sign), sign.startswith(ENCODING), sign[-1]) == (512, True, "…")
-	assert (bounds_cut("x" * 512), bounds_cut("x" * 513)) == ("x" * 512, cut("x" * 513))
A1515	assert reasons[0] == cut("не прочитан: " + "сбой " + "y" * 600)
A1515	assert (len(sign), sign.startswith(ENCODING), sign[-1]) == (512, True, "…")
A1515	assert record.lines == (failed, S_XML, cut(bad))
A1516	assert requested(site) == [good]
A1516	assert record.lines == (cut(good), cut(bad))
A1516	assert files == [(good, Outcome.READ, ""), (cut(bad), Outcome.NOT_READ, BAD_LINE)]
A1517	assert (file.outcome, file.final_url, file.signs) == (Outcome.READ, "", (FINAL,))
A1517	assert [page.path for page in record.pages] == ["/1"]
-	assert (file.outcome, file.status, file.final_url, file.signs) == (
-	assert [(file.outcome, file.signs) for file in record.files] == [
A1518	assert (record.files[0].reason, requested(site)) == (REDIRECT, [S_XML, *GUESSED])
A1519	assert (peak + len(body) <= 4 * C, result.truncated, bool(result.entries)) == (True, True, True)
A1520	assert (peak + C <= 4 * C, copies < C // 2, result.truncated) == (True, True, False)
-	assert (result.truncated, len(result.entries)) == (False, count)
-	assert (dropped(result), result.entries, peak < C // 2) == (drops, entries, True)
-	assert dropped(parse((ASTRAL * signs).encode(), limit=LIMIT)) == {drop: 1}
-	assert (peak + len(body) <= 4 * C, result.truncated) == (True, True)
-	assert (peak + len(body) <= 4 * C, result.truncated) == (True, True)
-	assert (len(body), parse(body, limit=len(body)).truncated) == (size, truncated)
-	assert (result.truncated, len(result.entries)) == (False, 2 * (C // 2 // len(one)))
-	assert (inflated.data, inflated.cut) == (plain[:100_000], True)
A1511	assert (max(size[0] for size in sizes), max(size[1] for size in sizes)) == (3, 4)
A1511	assert requested(site) == [S_XML, *(str(httpx.URL(at(f"/{name}"))) for name in inner)]
A1511	assert record.end == "не дочитан: файлов больше 4"
A1512	assert requested(site) == [S_XML, *(at(f"/{name}.xml") for name in own_files[:4])]
A1512	assert record.dropped == {FOREIGN_MAP: 2, LONG: 2}
A1512	assert record.end == "не дочитан: файлов больше 5"
-	assert (requested(site), record.end) == ([S_XML, *(at(f"/{name}.xml") for name in names)], "")
-	assert requested(site) == [S_XML, *(at(f"/{name}.xml") for name in ("p-1", "q-1", "p-2"))]
-	assert (len(record.pages), record.end) == (1100, "не дочитан: адресов больше 1100")
A1510	assert sum(page_bytes(url, lastmod) for url, lastmod in pages) == 1024 * 1024
A1510	assert (len(record.pages), record.end, record.complete) == (len(pages), end, not more)
-	assert sum(1 for _ in families.rounds(lambda _at: True)) == MAX_ENTRIES
A1521	assert raw.endswith("m"), raw
A1521	assert families <= FAMILY_BYTES * MAX_ENTRIES, round(families / MAX_ENTRIES)
A1521	assert len(record.files) > 30_000
A1521	assert sum(parts.values()) <= int(raw[:-1]) * MIB * 3 // 4, shown
-	assert record.files[0].truncated
-	assert peak <= 4 * C, round(peak / C, 2)
-	assert (len(whole.entries), whole.truncated, cut.truncated) == (MAX_ENTRIES, False, True)
-	assert found(inner) == ([], {drop: 1})
A536	assert said == f"правила --prod в образе: {OUT_AT_API}"
A536	assert starts(ctx) == []
A536	assert found == (1, rec.RULES_OUT_AT_API)
A536	assert rec.RULES_OUT_AT_API.splitlines()[0] == OUT_AT_API
A535	assert done.returncode == 1, done.stdout + done.stderr
A535	assert "Timeout (0:00:00.500000)!" in done.stderr, done.stderr
A535	assert re.search(r'test_hangs\.py", line \d+ in wait_forever', done.stderr), done.stderr
A535	assert 0.5 < took < LIMIT / 2
-	assert modules, "модулей тестов воркера не нашлось — правило отбора устарело"
-	assert [path.name for path in modules if not guarded(path)] == []
-	assert (code, seen) == (0, [("killed", KILLED)]), out
-	assert (code, [status.startswith(said) for status, _ in seen]) == (0, [True]), (seen, out)
-	assert f"{T}test_x" in seen[0][0], seen
-	assert (code, seen) == (0, [("код 1 без упавшего теста (не назван)", ALIVE)]), out
-	assert (code, seen) == (0, [(status, KILLED)]), out
-	assert gone(int(read(pid)))
-	assert (code, read(Path(f"{pid}.swept"))) == (ended, "убрано")
-	assert int(read(pid)) == 0 or gone(int(read(pid)))
-	assert (code, seen) == (0, [("код -15", KILLED)]), out
A534	assert got.content == raw
A534	assert ("guard_truncated" in got.extensions, peak <= 2.25 * ceiling) == (False, True)
A1522	assert (len(response.content), marks) == (read, read if read < 200_000 else None)
-	assert hard.network_problems(NETS | change, INTERNAL | flags) == problems
-	assert (*hard.SERVICES, "worker") == hard.NETWORKED
A532	assert verdict(hard.step_outward, run) == said
A532	assert run.docker.containers == ["o-a532-db", "o-a532-redis"]
A532	assert probes == ["container:db-id", "container:redis-id"]
A533	assert verdict(hard.step_guard, run) == said
A533	assert verdict(hard.step_guard, run) == "красное: у worker нет шлюза сети o_out"
A533	assert [args for args in run.docker.seen if "exec" in args] == []
A530	assert set(config["services"]["worker"]["networks"]) == {"data", "out"}
A530	assert "internal" not in config["networks"]["out"]
A530	assert sr.check(config) == []
A531	assert sr.check(config) == [sr.Violation(code, service, None, why)]
-	assert sr.check(config) == [sr.Violation("segments", service, None, texts[0])]
-	assert sr.check(config) == [sr.Violation("segments", service, None, texts[1])]
-	assert sr.check(config) == [sr.Violation("segments", "api", None, why)]
```

Примеры спеки (`delivery/active/spec.md`): A1510 A1511 A1512 A1513 A1514 A1515 A1516 A1517 A1518 A1519 A1520 A1521 A1522 A1523 A1524 A1525 A1526 A1527 A1528 A530 A531 A532 A533 A534 A535 A536.

Привязаны к примерам: **A1510 A1511 A1512 A1513 A1514 A1515 A1516 A1517 A1518 A1519 A1520 A1521 A1522 A1523 A1524 A1525 A1526 A1527 A1528 A530 A531 A532 A533 A534 A535 A536**. Остальные 73 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 73

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base df0328d; MANUAL — исполнитель на сдаче -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 51 code (+13 вне предохранителей §3.4, с двумя файлами подписи необратимого) / +3688/-575 (net +3113) |
| commits | 40 — с коммитом сдачи |
| time_to_accepted_spec | 0.0h по скрипту — спека подписана до открытия поставки |
| rework_after_done | 0 |
| harness_hardened | yes — хук снимка секретов на pre-push, сторож зависания у тестов воркера, самопроверка порч видит выход посреди теста; новые оракулы — `test_crawl_sitemap_memory.py`, `test_crawl_sitemap_hostile.py`, `test_deploy_egress.py`, `test_stack_rules_egress.py` |
| implement_retries | 8 — К9–К11 дважды, К12, К8, К13 дважды (все до коммита кода), хук длины файлов на К5, ложный красный A1514 в полном прогоне |
| verify_fails_before_green | 3 — чтение риска трижды вернуло память карт: `f2c7c50`, `34f20df`, `19e797c`; сеть и прогонщик — «да» с первого раза |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Убрано исполнителем: контейнеры прогонов `lane13-*` с томами после каждого слота; образы и слои сборки
пробы памяти; процесс, оставшийся от порчи прогонщика. Рабочая копия `open-ch4-01b`, служебные ссылки
git и временные папки проб — после слова ведущей «опубликовано».
