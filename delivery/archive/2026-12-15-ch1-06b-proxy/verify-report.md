# Verify report — 6б «Прокси хоста»

**Date:** 2026-12-15
**Verifier:** agent:reviewer3-session — приёмка по слову владельца 2026-12-14 (новый режим):
тесты, CI и одно чтение рискованной части (выкат, сеть, права); числа прогонов, итог чтения и
решения — строкой в описании PR.
**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T14:58:24Z)
**CI run:** судья — CI запроса, номер прогона — в его описании.
**Commit:** открытие `b9dcfc5` (2026-12-14, база `fc35984`); файл прокси и модули шага 2 —
`7e035cc`…`1459d98`; вливание main `70e150e` — `bf5deac`; команды и `verify --proxy` —
`f40672a`…`7d28d75`; IPv4 и сервер по умолчанию — `f8b3a04`, `a7f58f8`; откат после `cert` —
`2b96972`, `284db40`; срок сертификата и временные файлы web — `3d73ea7`, `f44aa80`; отказ
«сначала env-init» — `a0db2d5`, `84ae8f6`; памятка — `d71dfa0`, `d324baf`, `7f1fff2`; предел
соединения web 5 с — `89be279`, `e0314dd`; вливание main `022614a` — `ff7ac6f`; правки памятки
worker — `c77670c`, `f7ef824`; правка по чтению риска — `0344be9`, `56a511a`; вливание main
`5a02734` — `a43a8cb`.

## Тесты

- Набор путей прокси, выката и web — 28 файлов, архив `0045e24`, без базы и контейнеров:
  1282 passed, 4 failed (кончен 2026-12-15T12:22Z). Красные — не код: один — теста памятки ещё не
  было, три — архив без git. В рабочей копии те же файлы зелёные: `test_deploy_memo.py` и
  `test_deploy_canary.py` — 106 passed (12:25Z), `test_deploy_marks.py` — passed.
- Вершина `81e70cd` после слияния main `022614a`: файлы выката, прокси, оракула, web и раскладки —
  1960 passed, без базы и контейнеров (13:51–13:53Z). Ещё два теста `test_stack_oracle_worker.py`
  без базы и Redis не идут: файл здесь не тронут, их гоняет CI.
- Вершина `45d7226` после правки по чтению риска: шесть файлов, что она задела
  (`test_proxy_install.py`, `_cert`, `_probes`, `_verify`, `_commands`, `test_deploy_memo.py`), —
  173 passed (14:23–14:24Z).
- Вершина `a43a8cb` после слияния main `5a02734`: тесты выката, прокси, стека и оракула, web и вида
  отказов, файлов 58 из 259, без базы и контейнеров — 2365 passed (16:58:28–17:00:25Z).
  `test_stack_oracle_worker.py` не шёл: его фикстура — в общем `conftest.py`, без которого идёт этот
  набор; файл здесь не тронут, его гоняет CI. Фронт: `contract.test.ts` — 23 passed, `client`,
  `failure` и `poll` — 199.
- На правках до `8e40650` (12:35Z): `test_proxy_commands.py`, `test_proxy_install.py` и
  `test_proxy_cert.py` — 80 passed; `test_proxy_password.py` — 24, `test_proxy_verify.py` — 14.

## Красное до кода

На рабочей копии с тестами и прежним кодом:

- `f40672a` (команды прокси в скрипте выката) — 28 failed, 32 errors: команд ещё нет;
- `a9ae684` (`verify --proxy`) — 12 failed: модуля ещё нет;
- `2b96972` (откат после `cert`) — 2 failed, 23 passed;
- `3d73ea7` (срок сертификата, временные файлы web) — 4 failed, 26 passed;
- `a0db2d5` (нет `/etc/ai-geo-audit`) — 2 failed, 48 passed;
- `89be279` (соединение web с api 5 с) — красный `test_a210_timeouts_and_read_timeout_above_web`;
- `c77670c` (выходы копий worker) — 1 failed, 11 passed;
- `0344be9` (правка по чтению риска: откат, обрыв сверки, пустой журнал) — 14 failed в
  `test_proxy_install.py`, по одному и два в `test_proxy_cert.py` и `test_proxy_probes.py`.

## Порчи

Точечные, по одной, в своём архиве; контроль без порчи — зелёный.

- `0045e24`, 12:16:34–12:21:15Z: 69 порч кода, файла прокси, `docker-compose.yml` и файла web — 64
  убиты, 5 выжили: адрес `listen` без порта и прежнее слово `default` (I14, I15), отпечаток
  сертификата на чужое имя (H3), пауза перед журналом (V13), порт web мимо прокси (V14).
- Случаи на все пять — `a0db2d5`; повтор 12:28Z — убиты 5 из 5.
- Отказ «сначала env-init» — 4 порчи (N1–N4): три убиты, N3 «проверка после папки ответа» выжила;
  случай — `d324baf`, повтор 12:29Z — убита.
- По урокам L398 и L375 — 2 порчи (N5 «certbot без своего предела», N6 «сверяется только первый
  чужой сайт»): случаи — `8e40650`, обе убиты (12:35Z).
- Правка по чтению риска, вершина `45d7226`, 14:26:00–14:28:38Z — 40 порч установки, отката и
  журнала проб: 28 новых и 12 прежних из тех же мест. Убиты все 40, шесть контролей зелёные.
- Итог: 103 порчи — 75 до чтения риска и 28 после него, убиты все, равнозначных не названо.

## Исполнение рисковых путей

`runtime_paths` в STATUS — `deploy/**`, `scripts/**`. Живого прогона у этой поставки нет: настоящие
nginx, certbot и systemd — стенд поставки 6б-2 и сервер. Здесь — подставные команды и подставной
прокси на петле с настоящим TLS. До 6б-2 прокси на сервер не ставится — памятка и описание запроса.

- `deploy/deploy.py`, `deploy/deploy_files.py`: прогнал `pytest tests/test_deploy_*.py`, увидел
  зелёные — вынесенные функции файлов выкат зовёт по-прежнему at=2026-12-15T13:53:40Z
- `deploy/proxy/ai-geo-audit.conf`, `deploy/proxy/ai-geo-audit-headers.conf`: прогнал
  `pytest tests/test_proxy_conf.py`, увидел зелёные разбор файла и порчи с именем испорченного
  at=2026-12-15T13:53:40Z
- `deploy/proxy_install.py`: прогнал `pytest tests/test_proxy_install.py`, увидел зелёные порядок
  шагов, возврат прежнего файла при сбое, обрыве и сдвиге чужих сайтов at=2026-12-15T14:24:25Z
- `deploy/proxy_cert.py`: прогнал `pytest tests/test_proxy_cert.py`, увидел зелёные порядок выпуска
  и отказы до certbot at=2026-12-15T14:24:25Z
- `deploy/proxy_site.py`: прогнал `pytest tests/test_proxy_password.py`, увидел зелёные права файлов
  паролей, замену и отказ «сначала env-init» at=2026-12-15T13:53:40Z
- `deploy/proxy_commands.py`: прогнал `pytest tests/test_proxy_commands.py`, увидел зелёные сборку
  из клона и файла сервера, группу nginx, вывод без значений at=2026-12-15T14:24:25Z
- `deploy/proxy_http.py`, `deploy/proxy_probes.py`: прогнал `pytest tests/test_proxy_probes.py`,
  увидел зелёные пробы против подставного прокси с настоящим TLS at=2026-12-15T14:24:25Z
- `deploy/proxy_verify.py`: прогнал `pytest tests/test_proxy_verify.py`, увидел зелёные суд журналов
  web, api и прокси at=2026-12-15T14:24:25Z
- `deploy/web/nginx.conf`: прогнал `pytest tests/test_web_conf.py tests/test_proxy_conf.py`, увидел
  зелёные пределы временных файлов и соединения at=2026-12-15T13:53:40Z
- `deploy/README.md`: прогнал `pytest tests/test_deploy_memo.py`, увидел зелёные порядок шагов
  прокси и отбор выходов копий worker at=2026-12-15T14:24:25Z

## Чего защита не ловит

- Раздел 4 «Безопасности» спеки: вход с самой машины, один пароль на всех, предел соединений с
  адреса, общий `cli.ini` при продлении таймером.
- Чужой сайт, который наш блок сломал насовсем, после обрыва до сверки виден повтору как «был
  таким»: замер снятого процесса нигде не хранится.
- Разбор `nginx -T` знает формы `listen`, что названы в тестах; незнакомая даёт отказ «нет сервера
  по умолчанию», а не тишину.

## Shape oracles

- Перенос на main `5a02734`: спор git — один, памятка выката; осталась наша строка о кодах копий, за
  ней — новый блок о пике памяти. Добавленные и убранные строки поставки — те же, что на `ba29d5a`
  (`range-diff` одним коммитом: сдвинулся только контекст), дайджест — тоже.
- Гейт на `5a02734` — 0 ошибок; breakers — файлов 26, `net_loc` 5419 (+5651/−232).
- Гейт `scripts/delivery_check.py --diff-base 022614a` на коде `45d7226` — 0 ошибок, 2
  предупреждения: подпись необратимого и чтение дайджеста; breakers — файлов 26, `net_loc` 5419
  (+5651/−232).
- Снимок длины `deploy/deploy.py` — вниз, 3070 → 2917: свои файлы скрипта — модулем
  `deploy_files.py` (`ce91b0a`).

## Сверка с ТЗ (п. 12)

- **Исполняет 6б:** путь к сервису из браузера — файл прокси, пароль сайта, сертификат, установка с
  откатом, сверка, памятка.
- **Сверх ТЗ:** пароль на весь сайт, пределы частоты и ожидания, TLS с явными версиями, замена
  пароля, предел временных файлов web.
- **Меньше ТЗ нет:** требований к прокси хоста в ТЗ нет (спека, «Сверка с ТЗ»).

## Ревью рисковых мест

Чтение риска третьей — на `81e70cd`, 2026-12-15T13:56Z: «нет», [П] 1, [М] 1, мелочей четыре. Оба —
в `deploy/proxy_install.py`, закрыты `0344be9` → `56a511a`:

- [П]1 — автоматический откат мерил чужие сайты заново, уже с нашим блоком: помогший откат выглядел
  сбоем, а не помогший — «коды те же». Теперь замер один, до записи; с ним сверяется и откат, вместе
  с ответом на чужое имя; не вернулось — сказано вслух.
- [М]1 — процесс, снятый до сверки, оставлял непроверенный файл, а повтор говорил «без изменений».
  Теперь метка хода живёт до удачной сверки, повтор возвращает прежнее и загружает его до замера.
- Мелочи: пустой журнал прокси — красное; молчащие сайты — числом; что остаётся после сорванного
  выпуска — в памятке. Чужой `listen … http2` рядом с нашим — случаем стенда 6б-2.

Чтение разницы `81e70cd`…`45d7226`, 2026-12-15T14:11Z — «да». Своей пробой она снимала процесс на
каждом шаге и повторяла команду, 822 обрыва: «без изменений» без сверки — ни разу, копия для отката
верна всегда. Три мелочи слияния не держат и идут в 6б-2, до первого захода на сервер:

- процесс снят, пока `nginx -t` судил негодный файл: повтор его не убирает, а отказывает на
  `nginx -T`. Работающему nginx это не мешает, перезапуску — да;
- возврат прежнего снимает файл раньше ссылки: обрыв между ними оставляет ссылку в никуда;
- откат споткнулся на `nginx -t` или перезагрузке — отказ не говорит о сдвиге чужих сайтов.

- **безопасность** — опасен вход мимо пароля: `auth_basic` стоит у сервера целиком, а `location`
  своего не имеет (A199); запросы проб без пароля ищутся в журналах web и api — до них не дошло.
  Пароль сайта — в двух файлах: хеш читает группа nginx, открытый текст — только root до переноса
  владельцу; в вывод и журнал хода значений команды не пишут.
- **деньги** — риска нет, потому что платных сервисов прокси не зовёт.
- **транзакция БД** — риска нет, потому что базы поставка не касается: ревизий и запросов нет.
- **производительность** — опасна сверка хеша на каждом запросе в процессе nginx, общем с чужими
  сайтами: bcrypt дороже 7 — отказ. Память web держат `/tmp` 64 МиБ и 12 МиБ на временный файл
  одного ответа; медленный клиент закрывается по пределам ожидания (A210).
- **интеграция** — опасен общий nginx машины: чужие сайты сверяются до и после, сдвиг —
  откат, и он сверяется с тем же замером; `nginx -t` не прошёл — перезагрузки нет; обрыв до конца
  сверки виден по метке `proxy-pending`. Настоящие nginx и certbot тесты не видят — стенд 6б-2 и
  первый ход на сервере.
- **новый модуль** — `deploy/proxy_site.py`, `proxy_install.py`, `proxy_cert.py`, `proxy_http.py`,
  `proxy_probes.py`, `proxy_verify.py`, `proxy_commands.py` и `deploy_files.py`: зовёт их только
  `deploy/deploy.py`; тесты — своим файлом у каждого, у `deploy_files.py` — тесты выката.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T17:47:19Z на `5d091f7`: меньше спеки нет — примеры A199–A210 с
тестами; чтение риска — «да» на `ba29d5a`, перенос на `5a02734` кода не менял, дальше — бумаги
сдачи. Настоящие nginx и certbot судят стенд 6б-2 и первый ход на сервере. Условие — зелёный CI
запроса.

## Assertion digest (ревью ожиданий, не кода)

База: `5a02734ed261` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **305**, из них без ссылки на пример спеки:
**94**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert worker_labels(part) == listed
-	assert {"com.docker.compose.service=worker", "com.docker.compose.oneoff=False"} < listed
-	assert "cat ~/worker-exits.txt" in part and "grep '^worker '" not in part
-	assert "до `up` во втором сеансе" in steps and f"раздел «{title}»" in steps
-	assert run == [*steps, "proxy rollback"]
-	assert [body.count("deploy.py") for body in blocks] == [1]
-	assert {row.split()[1] for row in run if row.startswith("proxy ")} == set(commands.ACTIONS)
-	assert "только после стенда прокси в оракуле (6б-2) и словом владельца" in head
-	assert flag in part
A209	assert setup.machine.calls == [("openssl", "x509", "-enddate", "-noout", "-in", str(path))]
A209	assert setup.said == ["сертификат есть, действует до 2027-03-01T12:00:00Z"]
A209	assert not setup.places.site.exists()
-	assert not setup.machine.certbot()
A209	assert [shape(argv) for argv in setup.machine.calls] == ISSUE
A209	assert places.site.read_text(encoding="utf-8") == PLAIN
A209	assert os.readlink(places.enabled) == str(places.site)
A209	assert stat.S_IMODE(places.certbot.stat().st_mode) == 0o644
A209	assert places.certbot.read_text(encoding="utf-8") == certs().settings(places)
A209	assert places.acme.is_dir() and stat.S_IMODE(places.acme.stat().st_mode) == 0o755
A209	assert setup.said[-1] == "сертификат выпущен; дальше — `proxy install`"
A209	assert setup.machine.limits == [600.0] * 3
A209	assert dry == (*own, "certonly", *issue, "--dry-run", "--no-directory-hooks")
A209	assert real == (*own, "certonly", *issue, "--no-directory-hooks", "--deploy-hook", HOOK)
A209	assert renew == (
A209	assert "--nginx" not in words
A209	assert words.count("-d") == 2
A209	assert setup.machine.calls == []
A209	assert not setup.places.site.exists() and not setup.places.certbot.exists()
A209	assert all("--no-directory-hooks" in argv for argv in setup.machine.certbot())
A209	assert setup.said[-1] == "сертификат выпущен; дальше — `proxy install`"
A209	assert setup.machine.calls == []
-	assert found == home / ".config" / "letsencrypt" / "cli.ini"
-	assert setup.said[-1] == "сертификат выпущен; дальше — `proxy install`"
A209	assert setup.machine.calls == []
A209	assert real[real.index("--account") :][:2] == ("--account", "b2")
-	assert setup.machine.calls == []
A209	assert len(setup.machine.certbot()) == left
-	assert setup.machine.calls == [] and not setup.places.site.exists()
-	assert not setup.places.acme.exists()
A209	assert not setup.machine.certbot()
-	assert not setup.machine.certbot()
-	assert "listen 443" not in plain and "ssl_" not in plain and "auth_basic" not in plain
-	assert "listen 80;" in plain and "acme-challenge" in plain and "return 301" in plain
-	assert "zone=ai_geo_audit_site" in plain and "log_format ai_geo_audit_safe" in plain
A208	assert setup.places.site.read_text(encoding="utf-8") == CONF
A208	assert empty(setup.places)
A208	assert setup.machine.calls == [("nginx", "-T"), ("nginx", "-t"), base.RELOAD]
A208	assert setup.said[-1] == "прокси откатан; чужих сайтов: 2, коды те же"
-	assert empty(issued.places)
-	assert issued.places.site.read_text(encoding="utf-8") == PLAIN
-	assert issued.places.enabled.is_symlink()
-	assert base.RELOAD not in issued.machine.calls
-	assert issued.places.site.read_text(encoding="utf-8") == PLAIN
-	assert issued.places.enabled.is_symlink()
-	assert issued.places.site.read_text(encoding="utf-8") == CONF
-	assert issued.places.enabled.is_symlink()
A199	assert stand.run("proxy", "password") == 0
A199	assert stand.places.plain.read_text(encoding="utf-8") == f"{first}\n"
A199	assert stand.places.passwords.stat().st_gid == os.getgid()
A199	assert "пароль сайта создан — перенести владельцу" in stand.said
A199	assert stand.run("proxy", "password") == 1
A199	assert "пароль сайта уже есть — ничего не перезаписано" in stand.said
A199	assert stand.run("proxy", "password", "--replace") == 0
A199	assert second != first
A199	assert stand.run("proxy", "forget-password") == 0
A199	assert not stand.places.plain.exists() and stand.places.passwords.exists()
A199	assert first not in spoken and second not in spoken
A208	assert stand.run("proxy", "password") == 0
A208	assert stand.run("proxy", "install") == 0, stand.said
A208	assert f"server_name {SITE};" in text and "127.0.0.1:18100" in text
A208	assert "@SITE@" not in text and "@WEB@" not in text
A208	assert snippet == (ROOT / HEADERS).read_text(encoding="utf-8")
A208	assert (stand.ctx.paths.deploy_dir / "proxy-first").is_file()
A208	assert "прокси установлен; чужих сайтов: 2, коды те же" in stand.said
A208	assert not [word for word in (SITE, "18100", *base.NAMES) if word in stand.said]
A208	assert stand.run("proxy", "rollback") == 0, stand.said
A208	assert not stand.places.site.exists() and not stand.places.enabled.is_symlink()
A199	assert stand.run("proxy", "install") == 1
A199	assert why in stand.said
A199	assert stand.machine.calls == []
A199	assert not stand.places.site.exists()
-	assert stand.run(*argv) == 1
-	assert why in capsys.readouterr().err
-	assert stand.machine.calls == [] and stand.logs() == []
-	assert stand.run(*argv) == 1
-	assert stand.machine.calls == []
A209	assert stand.run("cert") == 0, stand.said
A209	assert stand.run("cert", *flags) == 0, stand.said
A209	assert [args[4] for args in seen] == [allowed(), allowed("a1", True, True)]
A209	assert (site, job.gid, job.backup) == (SITE, os.getgid(), stand.ctx.paths.deploy_dir)
A209	assert f"server_name {SITE};" in conf
A209	assert snippet == (ROOT / HEADERS).read_text(encoding="utf-8")
A209	assert stand.run("cert") == 0, stand.said
A209	assert "сертификат есть, действует до 2027-03-01T12:00:00Z" in stand.said
A209	assert stand.machine.certbot() == []
A199	assert commands().nginx_gid(stand.machine, stand.ctx.proxy.nginx) == 4242
A199	assert asked == [group]
-	assert f"include {places.snippet};" in text
-	assert f"auth_basic_user_file {places.passwords};" in text
-	assert f"root {places.acme};" in text
-	assert f"ssl_certificate {places.letsencrypt}/live/@SITE@/fullchain.pem;" in text
A199	assert shape_problems(texts()[FILES[0]], parts()) == []
A199	assert password_problems(parts()) == []
A199	assert build_file(template, SITE, WEB) == build(template), case
A200	assert forwarded_problems(parts()) == []
A201	assert log_problems(parts()) == []
A202	assert tls_problems(parts()) == []
A202	assert len(CIPHERS.split()) == 6
A203	assert header_problems(parts(), webconf.directives(texts()[FILES[1]])) == []
A204	assert plain_problems(parts()) == []
A205	assert name_problems(parts()) == []
A206	assert rate_problems(parts()) == []
A207	assert refusal_problems(parts()) == []
A207	assert {key: sample[key] for key in RATE_LIMITED} == RATE_LIMITED
A207	assert limits.BODY_LIMIT_BYTES == 1_048_576
A210	assert timeout_problems(parts()) == []
A210	assert text.count(limit) == 1
A210	assert len(found) == 1 and found[0].startswith("proxy_connect_timeout web — "), found
A199	assert problems(found) == []
A199	assert found[name].count(old) == 1, spoil
A199	assert any(why in problem for problem in problems(found)), problems(found)
A208	assert setup.machine.calls == INSTALL
A208	assert setup.sites.asked == ["чужое имя", *NAMES, PAUSE, "чужое имя", *NAMES]
A208	assert places.site.read_text(encoding="utf-8") == CONF
A208	assert places.snippet.read_text(encoding="utf-8") == SNIPPET
A208	assert os.readlink(places.enabled) == str(places.site)
A208	assert [stat.S_IMODE(p.stat().st_mode) for p in (places.site, places.snippet)] == [0o644] * 2
A208	assert (setup.backup / "proxy-first").is_file()
A208	assert not (setup.backup / "proxy-pending").exists()
A208	assert setup.said[-1] == "прокси установлен; чужих сайтов: 2, коды те же"
A208	assert not [line for line in setup.said for name in NAMES if name in line]
A208	assert setup.machine.calls == [("nginx", "-T"), ("htpasswd", "-vb")]
A208	assert setup.said[-1] == "файл прокси без изменений — перезагрузки нет"
A208	assert setup.places.site.stat().st_mtime_ns == before
A208	assert (setup.backup / "proxy-site.conf").read_text(encoding="utf-8") == CONF
A208	assert (setup.backup / "proxy-snippet.conf").read_text(encoding="utf-8") == SNIPPET
A208	assert not (setup.backup / "proxy-first").exists()
A208	assert setup.machine.calls == [("nginx", "-T")], case
A208	assert not setup.places.site.exists() and not setup.places.enabled.is_symlink()
A205	assert not setup.places.site.exists()
A205	assert setup.places.site.exists()
A205	assert DEFAULT.count(f"listen {listen};") == 1
A205	assert setup.places.site.exists()
A205	assert not setup.places.site.exists() and not setup.places.enabled.is_symlink()
A205	assert setup.machine.calls[-1] == ("systemctl", "reload", "nginx")
-	assert setup.said[-1] == f"прокси установлен; чужих сайтов: 2, {silent}"
-	assert setup.said[-1] == f"прокси откатан; чужих сайтов: 2, {silent}"
A208	assert not setup.places.site.exists()
A208	assert ("nginx", "-t") not in setup.machine.calls
A208	assert not setup.places.site.exists()
A208	assert setup.said[-1] == "прокси установлен; чужих сайтов: 2, коды те же"
A208	assert not setup.places.site.exists()
A208	assert ("systemctl", "reload", "nginx") not in setup.machine.calls
A208	assert setup.machine.calls[-3:] == [("nginx", "-t")] * 3, case
A208	assert ("systemctl", "reload", "nginx") not in setup.machine.calls
A208	assert not setup.places.site.exists() and not setup.places.enabled.is_symlink()
A208	assert not setup.places.snippet.exists()
A208	assert setup.places.site.read_text(encoding="utf-8") == CONF
A208	assert not (setup.backup / "proxy-pending").exists(), "отказ до перезагрузки — ход закончен"
A208	assert setup.machine.calls[-2:] == [("systemctl", "reload", "nginx"), ("nginx", "-t")]
A208	assert setup.places.site.read_text(encoding="utf-8") == CONF
A208	assert (setup.backup / "proxy-pending").exists(), "что подняла машина, неизвестно"
A208	assert not [name for name in NAMES if name in str(red.value) or name in " ".join(setup.said)]
A208	assert not setup.places.enabled.is_symlink() and not setup.places.site.exists()
A208	assert setup.machine.calls.count(("systemctl", "reload", "nginx")) == 2
A208	assert setup.said[-1] == "прокси откатан; чужих сайтов: 2, коды те же"
A208	assert not [line for line in setup.said if "коды те же" in line]
A208	assert not setup.places.enabled.is_symlink() and not setup.places.site.exists()
A208	assert not setup.places.enabled.is_symlink() and not setup.places.site.exists()
A208	assert setup.sites.asked == ["чужое имя", *NAMES, PAUSE, "чужое имя", *NAMES]
A208	assert setup.machine.calls == [
A208	assert not setup.places.enabled.is_symlink() and not setup.places.site.exists()
A208	assert setup.places.site.read_text(encoding="utf-8") == CONF
A208	assert setup.said[-1] == "прокси откатан; чужих сайтов: 2, коды те же"
A208	assert setup.machine.calls == []
A208	assert setup.places.enabled.read_text(encoding="utf-8") == "чужое\n"
A208	assert not setup.places.site.exists() and not setup.places.enabled.is_symlink()
A208	assert setup.places.site.read_text(encoding="utf-8") == CONF
-	assert setup.places.site.read_text(encoding="utf-8") == new
-	assert setup.machine.calls[:2] == [("nginx", "-t"), RELOAD]
-	assert setup.machine.calls.count(RELOAD) == 2
-	assert "прошлая установка оборвана — прежнее состояние возвращено" in setup.said
-	assert setup.said[-1] == "прокси установлен; чужих сайтов: 2, коды те же"
-	assert not setup.places.site.exists() and not setup.places.enabled.is_symlink()
-	assert setup.places.site.read_text(encoding="utf-8") == CONF
-	assert (setup.backup / "proxy-pending").exists()
-	assert not setup.places.site.exists() and setup.machine.loaded is None
-	assert setup.said[-1] == "прокси установлен; чужих сайтов: 2, коды те же"
-	assert setup.machine.loaded == CONF
-	assert setup.machine.calls[:2] == [("nginx", "-t"), RELOAD]
-	assert not (setup.backup / "proxy-pending").exists()
-	assert (setup.backup / "proxy-pending").exists()
-	assert setup.places.site.read_text(encoding="utf-8") == CONF
-	assert setup.machine.calls.count(RELOAD) == 1
-	assert setup.machine.calls.count(RELOAD) == 1
-	assert setup.said[-1] == "файл прокси без изменений — перезагрузки нет"
-	assert setup.machine.calls.count(RELOAD) == 1
A199	assert site().password_problems(places, runner, **owners()) == []
A199	assert runner.calls == [
A199	assert any(why in problem for problem in found), found
A199	assert not [value for value in secrets if any(value in problem for problem in found)], case
A199	assert site().password_problems(places, Runner(), **owners()) == [
A199	assert found == ["запись 1: пустой пароль подходит"]
A199	assert site().password_problems(places, Runner(), **owners()) == [
A199	assert line == "пароль сайта создан — перенести владельцу"
A199	assert len(plain) >= 24 and plain not in line
A199	assert runner.calls == [("htpasswd", "-niB", "-C", "5", NAME)]
A199	assert runner.stdins == [plain.encode()]
A199	assert all(plain not in part for call in runner.calls for part in call)
A199	assert hashed == f"{NAME}:{BCRYPT}\n"
A199	assert modes == [0o640, 0o600]
A199	assert site().password_problems(places, runner, **owners()) == []
A199	assert places.plain.read_text(encoding="utf-8").strip() == plain
-	assert runner.calls == [] and not places.passwords.exists()
A199	assert not places.passwords.exists()
-	assert line == "пароль сайта создан — перенести владельцу" and after not in line
-	assert after != before and runner.stdins == [after.encode()]
-	assert places.passwords.read_text(encoding="utf-8") == f"{NAME}:{APR1}\n"
-	assert BCRYPT not in places.passwords.read_text(encoding="utf-8")
-	assert modes == [0o640, 0o600]
-	assert site().forget_password(places) == "открытый текст пароля сайта снят"
-	assert not places.plain.exists() and places.passwords.exists()
A199	assert not places.plain.exists() and not places.passwords.exists(), case
A199	assert site().forget_password(places) == "открытый текст пароля сайта снят"
A199	assert not places.plain.exists() and places.passwords.exists()
A199	assert site().forget_password(places) == "открытого текста пароля сайта нет"
-	assert built == "server_name ai-geo-audit.example.test;\nproxy_pass http://127.0.0.1:18080;\n"
A199	assert states(rows) == ["ок"] * len(rows), rows
A199	assert len(rows) == 10
A199	assert len(rows) == 1 and rows[0].state == "красное" and why in rows[0].text
A199	assert rows[0].state == "красное" and why in rows[0].text
A199	assert rows[0].state == "красное"
A199	assert rows[0].text == "журнал прокси не видит проб без пароля — «до web не дошло» судить нечем"
A199	assert probes().site_password(places) is None
A199	assert probes().site_password(places) is None
A199	assert probes().site_password(places) == PASSWORD
A199	assert (rows[-1].state, rows[-1].text) == (
A199	assert GOOD not in made.fake.auths
A199	assert found.state == "красное" and "файл паролей: " in found.text
A199	assert "{PLAIN}x" not in found.text
A200	assert found.state == "ок"
A200	assert (found.state, found.text) == ("красное", why)
A202	assert [(item.state, item.text) for item in rows] == expected
A202	assert found.state == "красное" and why in found.text
A202	assert probes().tls(probe)[1] == probes().Row("ок", "TLS 1.2 — ок")
-	assert openssl, "openssl нужен тесту рукопожатия"
A202	assert found.done is True and found.cipher and SITE in found.names, version
A202	assert found.until is not None and found.until > datetime.now(UTC) + timedelta(days=80)
A202	assert http().ask(target, "GET", "/").status == 204
A202	assert set(seen) == {SITE}
A202	assert (found.done, found.why) == (None, BAD_CERT)
A208	assert http().site_code(OTHER, port=port) == 204
A208	assert set(seen) == {OTHER}
A208	assert http().site_code(OTHER, port=closed) == 0
A205	assert found == http().stranger(**ports)
A205	assert found == (own, 204, 301)
A205	assert set(seen) == {"unknown.invalid"}
A205	assert http().stranger(tls_port=closed, plain_port=closed) == ("", 0, 0)
A202	assert {(item.done, item.why) for item in (accepted, refused, lower, foreign)} == {
A202	assert accepted.done is True
A202	assert (refused.done, refused.why, refused.below) == (
A202	assert (lower.done, lower.why, lower.below) == (False, BELOW, True)
A202	assert (foreign.done, foreign.why) == (None, BAD_CERT)
A202	assert (found.done, found.why, found.below) == expected
A202	assert (found.done, found.why) == (None, "клиент не умеет")
A202	assert broken.done is None, broken
A202	assert broken.why.startswith(("связь: ", "ошибка TLS ")), broken
A202	assert (plain.done, plain.why) == (None, "ошибка TLS WRONG_VERSION_NUMBER")
A202	assert (closed.done, closed.why) == (None, "связь: ConnectionRefusedError")
A202	assert (bare.done, bare.why) == (None, "без TLS")
A203	assert [item.state for item in rows if why in item.text] == ["красное"], rows
A204	assert (found.state, found.text) == ("красное", why)
A206	assert good.state == "ок" and refused is not None and refused.status == 429
A206	assert found.state == "красное" and why in found.text
A210	assert found.state == "красное" and why in found.text
A210	assert probes().slow(stand().probe).state == "ок"
A210	assert found.state == "красное" and "закрыто через" in found.text
A210	assert time.monotonic() - began < 15
-	assert argv[0] == "journalctl", argv
-	assert [row.text for row in rows if row.state != "ок"] == []
-	assert rows[0].text == "файл паролей годен"
-	assert page in machine.calls
-	assert {call[call.index("-t") + 1] for call in reads} == {
-	assert len(since) == 1 and since.pop().startswith("@")
-	assert machine.lags >= len(reads)
-	assert machine.red() == []
-	assert machine.red() == []
-	assert (journal.web(), journal.api(), journal.proxy()) == (["строка"], ["строка"], [])
-	assert order == ["пауза", "ai-geo-audit-web", "пауза", "ai-geo-audit-api", "пауза"]
-	assert verify().past_proxy(fake_proxy.SITE, port)("/x").status == 301
-	assert any("журнал web не видит запросов прокси" in text for text in host("no-web-log").red())
-	assert machine.red() == ["не установлен — сначала `proxy install`"]
-	assert machine.calls == []
-	assert texts == ["пробы оборвались: ConnectionRefusedError"]
-	assert rows[0].state == "красное" and "файл паролей" in rows[0].text
-	assert len(rows) > 5 and [row for row in rows[1:] if row.state == "красное"] == []
-	assert deploy_verify.verify(ctx)[0] == 0 and asked == []
-	assert got == code
-	assert [line for line in said if line.startswith("прокси: ")] == [
-	assert said[-1] == end
-	assert asked == [(fake_proxy.SITE, values["WEB_PORT"], ctx.eyes)]
-	assert {s["id"] for s in proxy} == set(REFUSALS) | {"proxy-rate-limited"}
-	assert {
-	assert temp_problems(read("nginx.conf"), tmpfs, memory) == []
-	assert len(found) == 1 and why in found[0], found
```

Примеры спеки (`delivery/active/spec.md`): A199 A200 A201 A202 A203 A204 A205 A206 A207 A208 A209 A210 A23.

Привязаны к примерам: **A199 A200 A201 A202 A203 A204 A205 A206 A207 A208 A209 A210**. Остальные 94 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 94

## Сдача — исполнитель

- Коммит сдачи — поверх `b34e66e`: архив `delivery/archive/2026-12-15-ch1-06b-proxy/`, урок L517 в
  `archive/INDEX.md`, STATUS — фаза handoff и `observe_until`, T6. Код и тесты те же, что на
  `b34e66e`.
- READY, строку вердикта и файлы подписи необратимого вносит ведущая; до этого гейт красный.
- Наблюдение §13.1 — до 2026-12-30, сигнал — `observe_signal` в STATUS.

## Остаётся

Получатель — 6б-2, срок — до первого захода на сервер:

- три мелочи чтения риска («Ревью рисковых мест»);
- чужой `listen … http2` рядом с нашим: проба и случай стенда;
- строка памятки: срок сертификата до тревог никто не сторожит, сверять раз в неделю;
- стенд на настоящем nginx — вторые строки A199–A207, A210 и `proxy rollback`.

## Убрано исполнителем на сдаче (CONSTITUTION, п. 10)

- Архивы вершин для порч и пробные клоны сдачи — сняты.
- Остаются до слияния: рабочая копия поставки и бандлы ветки; после слияния — снять.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 5a02734 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 26 code (+8 outside breakers §3.4) / +5651/−232 (net +5419) |
| commits | 71 — с коммитом сдачи |
| time_to_accepted_spec | 27,5 ч — от открытия до подписи владельца 2026-12-15T12:58:48Z |
| rework_after_done | 0 |
| harness_hardened | yes — новые оракулы: `test_proxy_conf.py`, `test_proxy_password.py`, `test_proxy_install.py`, `test_proxy_cert.py`, `test_proxy_probes.py`, `test_proxy_verify.py`, `test_proxy_commands.py` |
| implement_retries | 4 — сервер по умолчанию по паре «адрес и порт» (`f8b3a04`); откат после `cert` (`2b96972`); отказ «сначала env-init» (`a0db2d5`); выжившие порчи (`a0db2d5`, `d324baf`) |
| verify_fails_before_green | 1 — первое чтение риска: [П]1 и [М]1, закрыты `56a511a` |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |
