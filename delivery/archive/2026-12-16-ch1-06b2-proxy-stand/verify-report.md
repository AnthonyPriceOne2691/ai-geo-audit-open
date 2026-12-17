# Verify report — 6б-2 «Стенд прокси»

**Date:** 2026-12-16
**Verifier:** agent:reviewer3-session — приёмка по слову владельца 2026-12-14 (новый режим):
тесты, CI и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в
описании PR.
**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T18:56:43Z)
**CI run:** судья — CI запроса, номер прогона — в его описании.
**Commit:** шаг стенда и помощник — `550302d`, `d0e00a4`; чужое имя — `f61bf28`, `3306c52`;
подключение — `c9fc3c5`, `38e062f`; причина отказа и маски — `c922f0b`, `00c20ef`; случаи на
выжившие порчи — `0fc20d5`, `b546cef`; сверка со спекой — `4600438`, `3b98327`; мелочи чтения
риска 6б — `1ac182b`, `43d9420`; памятка — `6915263`; `http2` у чужих сайтов — `d4404f6`, `9120f2f`,
стенд — `c69265d`, `786ed93`; правка по чтению риска — `b65767c`, `ce2616b`,
`08a4f62`. Это история ветки до переноса; на Ч4.7а2 `10e55c2` поставка — один коммит кода,
`e710fdc`.

## Тесты

- `08a4f62`, 15:47:36–15:49:07Z, без Docker и базы: тесты прокси, оракула и памятки, файлов 27 из
  180 — 954 passed; два теста `test_stack_oracle_worker.py` требуют Postgres и Redis и здесь не
  прошли: этой поставкой файл не тронут, их судит CI.
- `e710fdc`, на Ч4.7а2, 2026-12-16 08:28:06–08:29:55Z, без Docker и базы: тесты прокси, оракула,
  памятки, стенда browser и указателя уроков, файлов 33 из 287 — 1006 passed, 9 skipped (стенд
  browser вне машины CI). `test_stack_oracle_worker.py` здесь не шёл: 42 ошибки запуска, его
  фикстуре нужен общий `conftest.py`; файл этой поставкой не тронут. Полный набор — в CI запроса.

## Красное до кода

- `4600438` (строка запроса, тело ровно 1 МиБ, страница 502, 504 не позже 31 с) — 18 failed;
- `1ac182b` (мелочи чтения риска 6б) — 4 failed в `test_proxy_commands.py`, 3 в
  `test_proxy_install.py`; причины — «конфиг машины не читается», ссылка в никуда, сдвиг не назван;
- `d4404f6` (`http2` у чужих сайтов не останавливает установку) — 3 failed в
  `test_proxy_install.py`; `c69265d` (стенд с ним же) — 7 failed в `test_stack_oracle_proxy.py`;
- `b65767c` (только наш порт, вход по `http2`, пути стенда) — 5 failed в `test_proxy_install.py`, 10
  в `test_stack_oracle_proxy.py`;
- `6915263` (памятка: срок сертификата раз в неделю, стенд до сервера) — тест памятки на прежнем
  тексте красный, на новом зелёный; коммит один.

## Порчи

Точечные, по одной, в своём архиве; контроль без порчи — первым.

- `00c20ef`, 13:57:58–14:01:54Z — 71 порча: 66 убиты, 5 выжили. На P8, P20, H1 и H23 — случаи
  (`0fc20d5`); P17 — порча аргумента, которого в коде больше нет: убран.
- `786ed93`, 14:51:53–14:55:34Z — 58 порч первой половины: 58 убиты; вторая не шла: код сменился.
- `ce2616b`, 15:30:50–15:36:49Z — 134 порчи и три контроля: 132 убиты, 2 выжили (строка о `http2`
  всегда; `quic` не сверяется). На обе — случаи (`08a4f62`), там же 13 порч про `http2`
  повторены: 13 убиты. После `ce2616b` менялся только `test_proxy_install.py`.

## Исполнение рисковых путей

`runtime_paths` в STATUS — `deploy/**`, `scripts/**`. Ниже — прогон на `e710fdc` с подставными
командами; живьём, от root против nginx машины, те же пути впервые исполнит шаг стенда в CI запроса.

- `deploy/proxy_install.py`, `deploy/proxy_commands.py`: прогнал `pytest tests/test_proxy_install.py
  tests/test_proxy_commands.py`, увидел зелёные обрыв, отказ отката и предупреждение о `http2`
  at=2026-12-16T08:29:55Z
- `deploy/README.md`: прогнал `pytest tests/test_deploy_memo.py`, увидел зелёные порядок шагов
  прокси и недельную сверку сертификата at=2026-12-16T08:29:55Z
- `scripts/stack_oracle_proxy.py`, `scripts/deploy_check_proxy.py`: прогнал
  `pytest tests/test_stack_oracle_proxy.py`, увидел зелёные порядок, причины, маски и уборку
  at=2026-12-16T08:29:55Z
- `scripts/stack_oracle_up.py`, `scripts/stack_oracle_logs.py`, `scripts/stack_oracle_deploy.py`:
  прогнал `pytest tests/test_stack_oracle_up*.py tests/test_stack_oracle_deploy.py`, увидел зелёные
  оба стенда в одном шаге и красное поиска значений прежними словами at=2026-12-16T08:29:55Z

## Чего защита не ловит

- Первый выпуск сертификата и таймер продления: на стенде `cert` идёт при живом сертификате.
- Отличия машины джобы от сервера: версии nginx и OpenSSL, число и вид чужих сайтов.
- Сбой помощника, после которого не сработала и уборка: машина джобы одноразовая, шаг — красный.

## Shape oracles

- Перенос на Ч4.7а2 `10e55c2`: оба стенда — в одном живом подъёме. Прокси — после `verify
  --journal` и до четвёртого `up`, стенд browser — после шага, на оставленном стеке. Спор git в
  коде — один, `step_live_up`: переменные шага и строка итога, остались обе стороны.
- Руками, кроме спора: три файла стоят на пределе длины (500, 1000, 1000), предел не поднят. Суд
  ответа «поиск значений» вынесен из `stack_oracle_up.py` в `stack_oracle_logs.py` (`no_values`),
  текст красного прежний. В `test_stack_oracle.py` номера стенда — одной строкой, в
  `test_stack_oracle_up.py` ожидаемая строка шага переложена без правки слов.
- Прочие добавленные и убранные строки кода — те же, что на `08a4f62` (построчная сверка двух
  разниц).
- Гейт на `10e55c2` до сдачи — 0 ошибок; breakers — файлов 18, `net_loc` 1529 (+1611/−82);
  с правкой по чтению — 1535 (+1620/−85).

## Сверка с ТЗ (п. 12)

- **Исполняет 6б-2:** проверку прокси до сервера — те же команды на настоящем nginx.
- **Сверх ТЗ:** весь стенд. **Меньше ТЗ нет:** требований к прокси хоста в ТЗ нет.

## Ревью рисковых мест

Чтение — третья проверяющая: «да» по коду `c5c4d65` (14:56Z), четыре мелочи: три исправлены
(`b65767c` → `ce2616b`), верх времени 504 оставлен — 30–31 с подписаны в A210. Разница до
`08a4f62` — «да», находок нет (15:41Z).

Чтение переноса на Ч4.7а2, код `e710fdc`, 2026-12-16 — «да». Своей пробой без Docker она рвала
каждый из 48 внешних вызовов живого шага тремя способами, 144 случая: зелёного нет, грязный стек
стенду browser не достался ни разу. Две мелочи закрыты поверх сдачи, `01c7cca` → `6940457`:

- после стенда прокси до конца стенда browser лежал файл пароля сайта (права 600, прокси уже снят):
  уборка снимает и его, а был до стенда — стенд не собирается. Красное до кода — 2 failed;
- памятка говорила, что стенд проводит все её команды: выпуск сертификата и `proxy forget-password`
  он не видит, так теперь и сказано.

После правки `test_stack_oracle_proxy.py` и `test_deploy_memo.py` зелёные (08:40Z).

Первый живой прогон стенда, запрос №76, 2026-12-16 10:37–10:41Z, — красный, два места. Правка —
поверх `e606741`:

- `/api/nope` без пропуска — 403, а проба ждала 404: ворота входа (Ч1.9а) закрывают путь раньше
  маршрута. Теперь — 403 и заголовок `x-access-refusal: signed-out`: одного кода мало, 403 отдаёт и
  сам nginx;
- незаконченные заголовки за 16 с не закрыты: срок первых заголовков — у сервера по умолчанию на
  порту, а не у нашего блока (вывод). У пробы своё окно — до 63 с (слово владельца, `decisions.md`);
  дольше, но до web и api не дошло, — «предупреждение», код 0. На стенде у того сервера 20 с: строка
  шага называет секунды, и по ним вывод подтвердится или нет.

Красное до кода и зелёное после — 11:04:26–11:06:25Z, без Docker и базы: `test_proxy_probes.py`,
`test_stack_oracle_proxy.py` красные на `e606741`; на правке зелёные и они, и `test_proxy_conf.py`,
`test_proxy_verify.py`, `test_deploy_memo.py`. Ходов стенда после `verify --proxy` этот прогон не
видел: их судит следующий.

- **безопасность** — опасны пароль сайта в открытом журнале джобы и помощник от root: значения
  прячут две маски, вывод, журналы хода и nginx ищутся на оба пароля; помощник работает только в
  джобе CI, снимает только заведённое.
- **деньги** — риска нет, потому что платных сервисов стенд не зовёт.
- **транзакция БД** — риска нет, потому что базы стенд не касается.
- **производительность** — риска нет, потому что стенд идёт только в CI; время джобы — в «Тестах».
- **интеграция** — опасны остановка web и пауза api внутри живого шага: возврат — и на красном,
  после каждой стек спрошен снова.
- **новый модуль** — `scripts/stack_oracle_proxy.py` и `scripts/deploy_check_proxy.py`: зовёт их шаг
  живого подъёма; тесты — `test_stack_oracle_proxy.py`.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T08:42:30Z на `4f5f419`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: третья на `e710fdc`; пара A208 — слово владельца 2026-12-16T08:17Z.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.


## Assertion digest (ревью ожиданий, не кода)

База: `10e55c2efd70` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **83**, из них без ссылки на пример спеки:
**58**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert "только словом владельца и после зелёного стенда прокси в джобе `stack`" in head
-	assert (
-	assert stand.run("proxy", "password") == 0
-	assert stand.run("proxy", "install") == 0, stand.said
-	assert stand.machine.run(("nginx", "-T")).code == 1, "файл негоден и лежит в nginx"
-	assert stand.run("proxy", then) == 0, stand.said
-	assert "прошлая установка оборвана — прежнее состояние возвращено" in stand.said
-	assert now is not None and now.endswith("# исправлено\n")
-	assert now == old
-	assert stand.machine.loaded == now
A209	assert (site, job.gid(), job.backup) == (SITE, os.getgid(), stand.ctx.paths.deploy_dir)
A208	assert said == [
A208	assert setup.said[-1] == "прокси установлен; чужих сайтов: 2, коды те же"
A208	assert not setup.places.site.exists()
A208	assert not [line for line in setup.said if "protocol options redefined" in line]
-	assert not [line for line in setup.said if "предупредил" in line]
-	assert setup.said[-1] == "прокси установлен; чужих сайтов: 2, коды те же"
A208	assert (setup.backup / "proxy-pending").exists()
A208	assert not setup.places.enabled.is_symlink() and not setup.places.site.exists()
-	assert not setup.places.site.exists() and not setup.places.enabled.is_symlink()
-	assert (setup.backup / "proxy-pending").exists()
-	assert oracle.STEPS[at + 2][0] == f"A401 A188 A194 A190 A213 {proxy}"
A205	assert stand.calls == ORDER
A205	assert stand.envs["verify --proxy --rehearsal"] == {"SSL_CERT_FILE": chain}
A205	assert stand.envs["cert"] == stand.envs["proxy install"] == {}
A205	assert "прокси откатан" in stand.searched and "прокси: ок — строка 10" in stand.searched
A205	assert "cert: поток ошибок" in stand.searched
A205	assert line == (
-	assert "10 из 11 ок, TLS 1.1 клиент машины не умеет" in stand.go()
-	assert (stand.calls[-1] == "clean") == (name != "stand")
-	assert stand.down == set()
-	assert stand.calls[-3:] == ["mask", "mask", "clean"]
-	assert helper.tool.main(["stand"]) == 0
-	assert capsys.readouterr().out == f"{NGINX}\n"
-	assert alone < helper.places.enabled.name
-	assert (conf.count("default_server;"), conf.count(".stand.test;")) == (2, 2)
-	assert conf.count("listen 443 ssl http2") == conf.count("listen 443") == 3
-	assert "{aside}" not in conf and "ai_geo_audit_" not in conf
-	assert f"DNS:{SITE}" in text.stdout
-	assert helper.tool.main(["clean"]) == 0
-	assert names(helper.root / "enabled") == ["default"]
-	assert not [path for path in left if path.exists()] and names(helper.root / "log") == []
-	assert helper.ran == ["is-active", "start", "stop"]
-	assert helper.tool.main(["stand"]) == 2
-	assert why in capsys.readouterr().err
-	assert names(helper.root / "enabled") == ["default"] and not (helper.root / "aside").exists()
-	assert (helper.root / OCCUPIED[case]).read_text(encoding="utf-8") == "чужое\n"
-	assert helper.tool.main(["clean"]) == 2
-	assert "стенд не заведён — ничего не тронуто" in capsys.readouterr().err
-	assert helper.ran == [] and helper.places.site.exists()
-	assert helper.tool.main(["stand"]) == 2
-	assert names(helper.root / "enabled") == ["default"] and not (helper.root / "aside").exists()
A205	assert helper.tool.main(["stand"]) == 0
A205	assert helper.tool.main(["stranger"]) == code, answer
A205	assert (f"коды {answer[1]} и {answer[2]}" in said) == bool(code)
-	assert helper.tool.main(["stand"]) == 0
-	assert helper.tool.main(["http2"]) == (2 if why else 0)
-	assert why in capsys.readouterr().err
-	assert seen == ["one.stand.test"]
A199	assert helper.tool.main(["locked"]) == (2 if why else 0)
A199	assert why in capsys.readouterr().err
A199	assert argv[:3] == ("curl", "-q", "--http2") and argv[-1] == f"https://{SITE}{path}"
A199	assert argv[argv.index("--resolve") + 1] == f"{SITE}:443:127.0.0.1"
A199	assert argv[argv.index("--cacert") + 1] == chain
A199	assert len(asked) == (1 if why.startswith("/:") else 2)
-	assert helper.tool.main(["ask", "POST", "/api/health", "7", whose]) == 0
-	assert found.pop("took") >= 0
-	assert found == {
-	assert value not in out
-	assert asked.pop() == (SITE, chain, "POST", "/api/health", f"{user}:{value}", 7, 45.0)
A201	assert helper.tool.main(["query"]) == (2 if why else 0)
A201	assert why in capsys.readouterr().err
A201	assert asked == [("GET", "/api/health?token", True, b""), ("GET", "/?token", False, b"")]
-	assert helper.tool.main(["mask"]) == 0
-	assert masked("proxy password: код 1") == "proxy password: код 1"
-	assert masked("; ".join(values)) == "; ".join(["<значение>"] * 4)
-	assert helper.tool.main(["keep"]) == 0
-	assert helper.tool.main(["leaks"]) == 0
-	assert out.strip() == {"и": "пароль сайта"}.get(found, found)
-	assert NOW not in out and PRIOR not in out
-	assert order[proxied[1] - 1] == "verify"
-	assert machine.memo.calls == [("plant", first), proxied, restore, ("observe", fourth, prior)]
-	assert memo_fakes.PROXY_OUT in data
```

Примеры спеки (`delivery/active/spec.md`): A199 A200 A201 A202 A203 A204 A205 A206 A207 A208 A209 A210 A23.

Привязаны к примерам: **A199 A201 A205 A208 A209**. Остальные 58 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 58

## Сдача — исполнитель

- Коммит сдачи — поверх `e710fdc`: архив `delivery/archive/2026-12-16-ch1-06b2-proxy-stand/`, урок
  L495 в `archive/INDEX.md`, STATUS — фаза handoff и наблюдение, T7. Поверх сдачи — только правка по
  чтению («Ревью рисковых мест»).
- Дайджест на новой основе — те же 83 утверждения, 58 без примера: сменилась только строка базы.
- READY, строку вердикта и файлы подписи необратимого вносит ведущая; до этого гейт красный.
- Наблюдение §13.1 — до 2026-12-30, сигнал — `observe_signal` в STATUS.

## Остаётся

- Первый живой прогон стенда, и рядом со стендом browser, — джоба `stack` запроса (T8).
- Первый `proxy install` на сервере, выпуск сертификата и пробное продление — словом владельца;
  до него — взгляд на `http2` чужих сайтов и версию nginx машины.

## Убрано исполнителем на сдаче (CONSTITUTION, п. 10)

- Архивы вершин для порч и пробные клоны — сняты.
- Остаются до слияния: рабочая копия поставки и бандлы ветки; после слияния — снять.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 10e55c2; MANUAL — исполнитель на сдаче -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 18 code (+7 outside breakers §3.4) / +1620/-85 (net +1535) |
| commits | 5 — код, сдача, правка по чтению двумя и запись о ней; до переноса в ветке 29 коммитов, из них четыре слияния |
| time_to_accepted_spec | n/a по скрипту — спеку 6б владелец подписал 2026-12-15T12:58:48Z, до открытия; пару A208 — 2026-12-16T08:17:04Z |
| rework_after_done | 1 — две мелочи чтения после сдачи: `01c7cca`, `6940457` |
| harness_hardened | yes — `test_stack_oracle_proxy.py` (новый оракул), стенд прокси в джобе `stack` |
| implement_retries | 4 — причина отказа и две маски (`c922f0b`); сверка со спекой (`4600438`); `http2` у чужих сайтов (`d4404f6`) и сужение исключения до нашего порта (`b65767c`) |
| verify_fails_before_green | 0 — чтение риска «да» с первого раза, четыре мелочи; живой стенд впервые судит CI запроса |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |
