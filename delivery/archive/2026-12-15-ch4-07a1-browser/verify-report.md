# Verify report — Ч4.7а1 «Служба браузера»

**Date:** 2026-12-15

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T12:30:53Z)

Чтение риска r4 на `f033d54` — [П] 2, [М] 3. [П]1, [П]2 и [М]1 поправлены коммитами поверх
`f033d54`: тесты красным — `e49eaad`, правка — `27e6b9c`; r4 приняла правку на `836aeba`
2026-12-14. [М]2 (строка пробы здоровья) и [М]3 (пределы протокола у worker и у службы одним
правилом) — в Ч4.7а2: там появляются проба и общий файл окружения. Числа первого прогона CI,
строка chromium из журнала сборки, исполнение рисковых путей и метрики — ниже.

Порчи `render` (доли 1 и 2 прогона CI 49509364466 — 206 живых): точечный mutmut 2026-12-15 с 12 UTC
на новых тестах судил все 598 порч пяти модулей — живых 19, все равнозначные, доводы — в
`decisions.md`. У `chromium.py` порч нет: его строки держат `test_render_chromium.py` и тесты
`chromium` в образе.

## Ревью рисковых мест

- безопасность (`secret`): вход — `secrets.token_bytes` вызова, `prove` (HMAC-SHA256 на ключе
  поколения), у клиента `hmac.compare_digest`; ключ уходит из окружения `env.pop(KEY_ENV, None)`
  до Playwright; UID пира — `peer_uid` (`SO_PEERCRED`), путь — `_judge_path` (`lstat`), режим
  сокета — `_SOCKET_UMASK`; песочница — `chromium_sandbox=True` литералом. `CALLS` (`chroot`,
  `clone`, `unshare`) — безусловные разрешения seccomp на весь контейнер: пространства имён
  пользователя открыты и процессу службы, и драйверу, а не только zygote; `mount`, `setns`,
  `pivot_root` без прав закрыты по-прежнему; поверхность ядра — «Ядро общее» в «Чего защита не
  ловит». Ключ остаётся в начальном окружении процесса — его видит только процесс того же UID,
  то есть уже захваченная служба; спека это приняла. `_swept` с `extra={"name": …}` ронял
  старт — поправлено ключом `folder` и тестом тома. `_swept` без каталога читал текущий
  (`os.scandir(None)`) и снимал его файлы — нашла порча 2026-12-15; теперь `Path.iterdir`:
  без каталога — падение. Чтение третьей: `is_dir` по ссылке с нечитаемой целью ронял старт —
  `is_symlink` стоит первым.
- производительность (`json.loads`, `json.dumps`, `re.compile`, `re.search`): `json.loads` в
  `_object` идёт после `_judge` — длина судится по заголовку до тела; буфер `Decoder` — не больше
  кадра и куска `READ_BYTES`; вложенность — `RecursionError`, обрыв. `json.dumps` в `encode` —
  малые заголовки, DOM и снимок идут байтами своими кадрами. `re.compile` — константы модулей
  (`_KEY`, `_DIGITS`, `_HEX`), `re.search` — сборка профиля и разбор флагов в тестах. Риска нет,
  потому что каждый вход ограничен до разбора. `page.content()` строит DOM целиком до `fitted` —
  память под DOM-бомбу держат пределы Ч4.7б и `mem_limit` а2.
- цепочка гейтов (`scripts/lint/`): образ тестов копирует `scripts/lint/run_sentinels.py` и
  `sentinels_taps.py` только для чтения — замок payload не задет. Меняется то, что судят гейты:
  `-m "not chromium"` в джобе `tests` и `pytest_add_cli_args` у mutmut снимают тесты chromium,
  строки `chromium.py` — вне покрытия и порч. Шаг chromium держит A106: `-p run_summary`.
- интеграция: `seccomp.sh` (curl `SOURCE_URL` с предельным временем, сверка `SOURCE_SHA256`) — в
  джобах `tests` и образов; сборка двух образов и `docker run --network none --cap-drop ALL`
  с `seccomp=deploy/browser/seccomp.json` и `--read-only`. Цена: обязательная джоба зависит от
  выдачи файла GitHub и от зеркала Debian; новый chromium может сменить поведение между
  прогонами. `image_scan.py` берёт третий образ `browser`; красное — HIGH и CRITICAL с
  исправлением, chromium ставится свежим. Публикации образов в CI нет — выкат в а2.
- новый модуль: пакет `render` (`protocol`, `messages`, `service`, `client`, `drawing`) —
  разобран строками выше.
- образ browser после чтения r4 (`a850bb0`, `deploy/browser/Dockerfile`): закрепы исправлений базы —
  те же версии, что у образа backend в main; равенство держит тест `e47eb13`, прочее в файле не
  менялось. Чтение r4 не нужно — по слову ведущей 2026-12-15; дифф ведущая читает на бандле сдачи.
- `_swept` службы (`d274f24`, `b3f12ec`, `render/service.py`): `Path.iterdir` вместо `os.scandir`,
  `is_symlink` раньше `is_dir`. Третья проверяющая прочла правку: на `3d0b49d` — [М] 1 (ссылка с
  нечитаемой целью роняла старт), на `2ac74f5` — закрыт, 15 видов записей тома ведут себя как на
  `1591795`.

## Первый прогон CI

- Прогон 49501563278 на `Merge 632137f into 70e150e` (создан 08:51:35Z). Зелёные: delivery 17 с,
  frontend 39 с, gates 1:50, stack 6:49, доли TS 1–4, доли Python 3 и 4 (17:01 и 15:55).
- `tests` (20:06) — красная на `check_diff_coverage.sh`: `render/chromium.py` — 13 строк, 6
  непокрыто, 53,8 % при цели 70; набор `-m "not chromium"` — 5856 passed, 3 deselected, 1173,52 с;
  смоук S1 и S3 зелёные. Шаги профиля seccomp, образов browser и browser-test и «Тесты chromium»
  после него не шли. Правка поверх: тест `7081c26` — подставной `playwright.async_api`, покрытие
  файла 100 %, порог не тронут.
- `image-scan` (1:12) — красная по образу `browser`: профиль seccomp sha256
  `459153ad7a734e2ef1ceda8456c443c8698a3a08cad950cfda79731419f6e26d`, сверх профиля Docker v29.8.1 —
  chroot, clone, unshare; backend — пакетов 124, с исправлением 0; web — 31 и 0; browser — 260, с
  исправлением 9: openssl (CVE-2026-107494, CVE-2026-124709), libzstd1 (CVE-2026-124851), glibc
  (CVE-2026-136270). Правка поверх: тест `e47eb13` (16 красных на архиве), файл образа `a850bb0`.
- Доли Python 1 и 2 (25:00 и 31:15) — «самопроверка не уложилась в 240s»: общий предел, тот же отказ
  у других запросов дня, его снимает запрос пределов. Счёт долей: 1 — 148 из 194 (76 %), 2 — 321 из
  481 (66 %) при цели 60; джоба `mutation` красная только из-за нехватки счёта долей 1 и 2.
- Прогон 49509364466 на `Merge 1591795 into 70e150e` (вершина до новых тестов и правки `_swept`):
  `tests` зелёная (17:51) — набор `-m "not chromium"` 5866 passed, 3 deselected, 998,12 с; покрытие
  `render/chromium.py` — 13 строк, 0 непокрыто, 100,0 %; шаг «Тесты chromium» — «собрано 3, прошло
  3, пропущено 0», 3 passed, 15 deselected за 4,12 с, стражи — записей 5, утечек 0. `stack` (6:41) и
  `image-scan` (1:25) зелёные.
- Строка chromium: 156.0.8078.149-1~deb13u1 из trixie-security (`.dsc` в архиве — 2026-12-10 08:41),
  текущая при сборке по постоянному слову владельца 2026-12-14T11:04:46Z на текущий Chromium; с ней
  ставится libapparmor1 4.1.0-1 из trixie. Строк про пространства пользователей, AppArmor и
  песочницу шаг не печатает: их даст стенд а2.
- Доли Python 1 и 2 прогона 49509364466 — снова «самопроверка не уложилась в 240s» (доля 1 — 148 из
  194, 76 %): общий предел, его меняет отдельная поставка в main. Живые порчи этих долей судил
  точечный mutmut на машине 2026-12-15: `render` — 598, живых 19; настройки — 79, живых 4; все
  равнозначные, доводы — в `decisions.md`.
- Вершину сдачи — после слияния main и чтения `_swept` — CI судит отдельным прогоном; слияние —
  только после зелёного.

## Исполнение рисковых путей

- `deploy/**`: прогнала сборку профиля seccomp (`deploy/browser/seccomp.sh`) и образа `browser` в
  джобе `image-scan` прогона 49501563278; увидела: профиль собран, sha256 `459153ad…f6e26d`, сверх
  профиля Docker v29.8.1 — chroot, clone, unshare; образ собрался, пакетов 260, скан красный на 9
  находках базы (правка `a850bb0`) at=2026-12-15T08:52:48Z
- `.github/workflows/`: прогнала прогон 49501563278; увидела: основной pytest `-m "not chromium"`
  снял 3 теста chromium (5856 passed, 3 deselected), шаг профиля seccomp в `image-scan` прошёл; шаг
  «Тесты chromium» не шёл — `tests` упала раньше на покрытии, его исполнение — строкой ниже
  at=2026-12-15T09:11:43Z
- `.github/workflows/`, шаг «Тесты chromium»: прогнала прогон 49509364466; увидела: в образе службы
  «собрано 3, прошло 3, пропущено 0», отрисовка настоящим Chromium под собранным профилем seccomp и
  без сети at=2026-12-15

## Verdict

- [x] READY FOR HANDOFF

## Assertion digest (ревью ожиданий, не кода)

База: `ded11f4` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **318**, из них без ссылки на пример спеки:
**241**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert deselect_problems(load(QUALITY)) == []
-	assert run_marks_problems(load(QUALITY)) == []
-	assert [place for place, args in commands if "--noconftest" in args]  # правило не пусто
-	assert summary_problems(commands) == []
-	assert any(module in words[:-1] and words[-1] == f"./{SUMMARY}.py" for words in copies)
-	assert "WORKDIR /src/backend" in text.splitlines()
-	assert f"!{module}" in allowed
-	assert "--strict-markers" in ini["addopts"].split()
-	assert {mark: bool(marks.get(mark)) for mark in RUN_MARKS} == dict.fromkeys(RUN_MARKS, True)
-	assert [(*deselect_problems(w), *run_marks_problems(w)) for w in checked] == [(), ()]
-	assert found == (
-	assert named in found, case
-	assert mark_expressions(list(mutmut.get("pytest_add_cli_args", []))) == [TESTS_MARKEXPR]
-	assert config.RenderSettings(RENDER_MESSAGES_MAX="1").messages_max == 1
-	assert place, f"в {source.name} нет места порчи {pattern!r}"
A1431	assert problems, spoil
A1431	assert all(problem.startswith(f"Dockerfile:{start}:") for problem in problems)
A1431	assert any(why in problem for problem in problems)
A1431	assert browser_problems() == []
A1431	assert any(word == "RUN" and "uv sync" in args for _, word, args in found)
A1431	assert any(word == "RUN" and "dpkg-query -W chromium" in args for _, word, args in found)
A1431	assert backend_problems() == []
A1431	assert ("deploy/browser/Dockerfile", "browser", "debian", True) in images
A1431	assert scan.guard_problems(dbtools.ROOT) == []
-	assert uid_problems(BROWSER_IMAGE, worker=spoiled_backend) == [expected]
A1431	assert problems, spoil
A1431	assert all(problem.startswith(f"Dockerfile:{start}:") for problem in problems)
A1431	assert any(why in problem for problem in problems)
-	assert fixes
-	assert fixes.items() <= stage_pins(BROWSER_IMAGE).items()
-	assert base_fix_problems(BROWSER_IMAGE, service=backend) == [expected]
-	assert len(problems) == len(stage_pins(BACKEND_IMAGE))
-	assert all(problem.startswith("Dockerfile:3: нет ") for problem in problems)
-	assert scan.guard_problems(dbtools.ROOT) == expected
-	assert backend_problems(path) == [f"Dockerfile:{start}: {why}"], spoil
-	assert "playwright" in main_closure(lock)
-	assert "playwright" not in main_closure()
-	assert backend_problems(lock=lock) == [expected]
-	assert len(probes) == sum(image.python for image in scan.IMAGES)
-	assert {probe[probe.index("--network") + 1] for probe in probes} == {"none"}
-	assert any("ai-geo-audit-scan:backend" in probe for probe in probes)
-	assert played.closes == []
-	assert played.driver.launches == [expected]
-	assert played.closes == ["close"]
-	assert played.driver.exits == 1
-	assert result.outcome == outcome
-	assert played.closes == ["close"]
-	assert played.closes == ["close"]
-	assert played.driver.exits == 1
-	assert isinstance(value, bytes | bytearray | memoryview)
-	assert refused.value.reason == client.NOT_SOCKET
-	assert len(stub.links) == 1
-	assert refused.value.reason == client.NOT_SOCKET
-	assert isinstance(sound.messages()[0], protocol.Hello)
-	assert refused.value.reason == client.FOREIGN_SERVICE
-	assert cut.received == b""
-	assert (refused.value.reason, refused.value.retry) == (WRONG_GENERATION, True)
-	assert isinstance(hello, protocol.Hello)
-	assert [pair for pair in compared if forms & set(pair)] != []
-	assert isinstance(hello, protocol.Hello)
-	assert (hello.version, len(hello.challenge)) == (protocol.VERSION, protocol.CHALLENGE_BYTES)
-	assert (session, end) == (protocol.Session(audit_id=AUDIT), protocol.End())
-	assert isinstance(again, protocol.Hello)
-	assert again.challenge != hello.challenge
-	assert (refused.value.reason, refused.value.retry) == (client.UNREACHABLE, True)
-	assert refused.value.retry is True
-	assert refused.value.reason.startswith(protocol.NO_PROOF)
-	assert refused.value.reason == named
-	assert (peer.peer_uid(left), peer.peer_uid(right)) == (UID, UID)
-	assert str(refused.value) == refused.value.reason
-	assert await refused_by(path) == ("на месте сокета службы браузера не сокет", False)
-	assert await refused_by(path) == (
-	assert await refused_by(rundir / "file" / "render.sock") == (f"{unreachable}: {words}", True)
-	assert await refused_by(path) == (f"{unreachable}: UID пира не читается", True)
-	assert client.ENTRY_SECONDS == 10
-	assert await refused_by(path) == ("служба браузера не ответила на вход", True)
-	assert isinstance((await stub.next()).messages()[0], protocol.Hello)
-	assert await refused_by(path, key) == (WRONG_GENERATION, True)
-	assert session.received == 0
-	assert await session.render(url=URL, markup=markup, view=VIEW) == DRAWN
-	assert session.received == 2
-	assert said[2:4] == pages
-	assert (refused.value.reason, refused.value.retry) == (reason, True)
-	assert (refused.value.reason, refused.value.retry) == (reason, True)
-	assert session.received == received
-	assert await link._chunk(Reset()) == b""  # type: ignore[arg-type]
-	assert drawing.context_options(VIEW) == {
-	assert result == protocol.Result(
-	assert type(result.screen) is bytes
-	assert browser.options == [drawing.context_options(VIEW)]
-	assert [pattern for pattern, _ in context.routes] == ["**/*"]
-	assert page.calls == [
-	assert drawing.PAGE_MS == 30_000
-	assert context.closed == 1
-	assert result.dom == b"a?b"
-	assert result == protocol.Result(
-	assert caplog.records == []
-	assert context.closed == 1
-	assert result == protocol.Result(
-	assert [(r.levelno, r.getMessage(), getattr(r, "error", None)) for r in caplog.records] == [
-	assert "адрес" not in caplog.text
-	assert context.closed == 1
-	assert context.closed == 1
-	assert result.outcome is protocol.Outcome.RENDERED
-	assert [route.answers for route in routes] == [
-	assert route.answers == [("abort", "blockedbyclient")]
-	assert settings == config.ServiceSettings(
-	assert config.KEY_ENV not in environ
-	assert environ == {name: value for name, value in env(OTHER="x").items() if "KEY" not in name}
-	assert KEY not in repr(settings)
-	assert "key=" not in repr(settings)
-	assert config.read().worker_uid == 10001
-	assert config.KEY_ENV not in os.environ
-	assert str(refusal.value) == (
-	assert str(refusal.value) == f"служба браузера не стартует: {name} — {why}"
-	assert value not in str(refusal.value).removeprefix("служба браузера не стартует: ")
-	assert (settings.key, settings.worker_uid) == (bytes.fromhex(KEY), 0)
-	assert str(refusal.value).startswith("служба браузера не стартует: ")
-	assert "70000" in str(refusal.value)
-	assert refusal.value.__cause__ is None
-	assert refusal.value.__suppress_context__
-	assert "не целое больше нуля" not in str(refusal.value)
-	assert "сообщений на отрисовку" in str(refusal.value)
-	assert config.chromium_path() == "/usr/bin/chromium"
-	assert config.chromium_path() is None
-	assert config.chromium_path() is None
-	assert json.loads(line) == {
-	assert "м а" in line
-	assert fields["exc"].startswith("Traceback")
-	assert "RuntimeError: сбой" in fields["exc"]
-	assert "exc" not in json.loads(journal.Lines().format(record()))
-	assert isinstance(handler, logging.StreamHandler)
-	assert handler.stream is sys.stderr
-	assert isinstance(handler.formatter, journal.Lines)
-	assert root_logger.level == logging.INFO
-	assert stop.value.code == "служба браузера не стартует: X — не задан"
-	assert stop.value.__cause__ is None
-	assert stop.value.__suppress_context__
-	assert calls == ["journal", "read"]
-	assert seen == [
-	assert uid == 10002
-	assert asked == [(socket.SOL_SOCKET, getattr(socket, "SO_PEERCRED", 17), 12)]
-	assert (uid, asked) == (501, [(0, 1, 76)])
-	assert dict(peer._READERS) == {"linux": peer._linux, "darwin": peer._darwin}
-	assert json.loads(journal.Lines().format(found))["ts"] == "2026-12-14T10:20:30.000+0000"
-	assert set(json.loads(journal.Lines().format(found))) == {
-	assert isinstance(value, dict)
-	assert size is None or len(body) <= size
-	assert decoder.take() == opening
-	assert str(ended.value).startswith(protocol.OFF_SCHEMA)
-	assert "не JSON в UTF-8" in str(ended.value)
A1432	assert str(ended.value).startswith(broken.reason)
A1432	assert re.search("[а-яё]{3}", str(ended.value))
A1432	assert got == ([opening] if broken.opened else [])
A1432	assert str(again.value) == str(ended.value)
A1432	assert str(cut.value).startswith(protocol.FIRST_TOO_LONG)
A1432	assert [form for form in key_forms(key) if form in data] == []
A1432	assert isinstance(answer, protocol.Proof)
A1432	assert hmac.compare_digest(answer.mac, expected)
A1432	assert str(at_service.value) == versions(other, protocol.VERSION)
A1432	assert str(at_worker.value) == versions(protocol.VERSION, other)
-	assert decoded(SERVICE, whole) == [first, long]
-	assert str(cut.value).startswith(protocol.FRAME_TOO_LONG)
-	assert all(re.search("[а-яё]{3}", reason) for reason in reasons)
-	assert clashes == []
-	assert decoded(SERVICE, b"".join(map(protocol.encode, from_worker))) == from_worker
-	assert decoded(WORKER, b"".join(map(protocol.encode, from_service))) == from_service
-	assert got == sent[:1]
-	assert taken(decoder) == sent[1:]
-	assert str(off.value).startswith(protocol.OFF_SCHEMA)
-	assert set(LIMIT_KEYS) <= set(config.env_names())
-	assert protocol.limits() == protocol.Limits(first=384, frame=70_001, messages=13)
-	assert (floor.first, floor.frame, floor.messages) == (128, 128, 2)
-	assert broken_after(side, begin, spoiled) == ([opening], f"кадр не по схеме: {why}")
-	assert broken_after(SERVICE, session) == ([], "кадр не по схеме: первым кадром ждали «вход»")
-	assert broken_after(WORKER, RESULT) == ([], f"{no_proof}: первым пришёл не ответ на вызов")
-	assert broken_after(WORKER, b"") == ([], f"{no_proof}: служба закрыла соединение")
-	assert decoded(SERVICE, b"") == []
-	assert broken_after(SERVICE, first) == (
-	assert broken_after(SERVICE, AT_SERVICE, next_one) == (
-	assert taken(decoder) == [PROOF]
-	assert str(ended.value) == "поток кончился посреди кадра: кадр не дочитан"
-	assert (bytes(decoder._buffer), decoder._blobs) == (b"", [])
-	assert broken_after(SERVICE, AT_SERVICE, said * 3, limits=limits) == (
-	assert broken_after(SERVICE, again, limits=limits) == (
-	assert taken(decoder) == [PROOF, *[result()] * 5]
-	assert protocol.encode(render("<p>я</p>")) == struct.pack(">I", len(body)) + body
-	assert head == b'{"type":"result","outcome":"rendered","reason":null,"marks":[]}'
-	assert (dom, screen) == (whole.dom, whole.screen)
-	assert data[:8] == b"\x89PNG\r\n\x1a\n"
-	assert data[12:16] == b"IHDR"
-	assert chunk, "служба закрыла соединение без ответа на «вход»"
-	assert process.stderr is not None
A1433	assert (refused.value.reason, refused.value.retry) == (WRONG_GENERATION, True)
A1433	assert (drawn.outcome, drawn.dom) == (protocol.Outcome.RENDERED, MARKUP.encode())
A1433	assert [request.markup for request in browser.drawn] == [MARKUP]
A1433	assert (browser.launches, browser.closes) == (1, 1)
A1433	assert reason == SPENT
A1433	assert [message for message in got if isinstance(message, protocol.Result)] == []
A1433	assert refused.value.reason == SPENT
A1433	assert drawn_before == 1
A1433	assert drawn.dom == b"<p>3</p>"
A1433	assert [request.markup for request in browser.drawn] == [MARKUP, "<p>3</p>"]
A1433	assert browser.launches == 1
A1433	assert silence == b""
A1433	assert refused.value.retry is True
A1433	assert named != []
A1433	assert browser.drawn == []
A1433	assert refused.value.reason == client.FOREIGN_SERVICE
A1433	assert len(browser.drawn) == 1
A1433	assert (before, during) == (b"", b"")
A1433	assert drawn.outcome == protocol.Outcome.RENDERED
A1433	assert (browser.launches, len(browser.drawn)) == (1, 1)
A1434	assert await exited(first) == 0
A1434	assert outcomes == [protocol.Outcome.RENDERED] * len(PAGES)
A1434	assert first_browser != {}
A1434	assert await gone(set(first_browser)) == set()
A1434	assert leftovers(temp) == []
A1434	assert await exited(second) == 0
A1434	assert old.value.reason == WRONG_GENERATION
A1434	assert drawn.outcome == protocol.Outcome.RENDERED
A1434	assert second.pid != first.pid
A1434	assert second_browser != {}
A1434	assert set(second_browser) & set(first_browser) == set()
A1434	assert await gone(set(second_browser)) == set()
A1434	assert leftovers(temp) == []
A1435	assert drawn.outcome == protocol.Outcome.RENDERED
A1435	assert "<h2>b</h2>" in drawn.dom.decode("utf-8")
A1435	assert png_size(drawn.screen) == (NORMAL.width, NORMAL.height)
A1435	assert received == 1
-	assert [args for args in raised.values() if "--type=renderer" in args] != []
-	assert [args for args in raised.values() if "--headless" in args] != []
-	assert [args for args in raised.values() if turned_off(args)] == []
-	assert await gone(set(raised)) == set()
-	assert turned_off(zygote) == []
-	assert turned_off("chromium --no-zygote --headless") == ["--no-zygote"]
-	assert turned_off('args = ["--no-sandbox=1"]') == ["--no-sandbox"]
-	assert turned_off(" ".join(SANDBOX_OFF)) == list(SANDBOX_OFF)
-	assert [name for name in config.env_names() if "SANDBOX" in name.upper()] == []
-	assert turned_off(text) == []
-	assert re.findall(r"chromium_sandbox\s*=\s*([^,)\s]+)", text) == ["True"]
-	assert service.KEY_ENV == "RENDER_GENERATION_KEY"
-	assert kind_of(sock) == "сокет"
-	assert sorted(entry.name for entry in volume.iterdir()) == ["kept", sock.name]
-	assert outside.read_bytes() == b"keep"
-	assert [getattr(record, "folder", None) for record in said] == ["kept"]
-	assert isinstance(await first_answer(reader), protocol.Proof)
-	assert browser.closes == browser.launches
-	assert [form for form in key_forms(key) if form in data] == []
-	assert reason is None
-	assert isinstance(proof, protocol.Proof)
-	assert isinstance(drawn, protocol.Result)
-	assert hmac.compare_digest(proof.mac, hmac.new(key, entry.challenge, hashlib.sha256).digest())
-	assert process.returncode != 0
-	assert KEY_NAME in text
-	assert not value or value not in text
-	assert kind_of(sock) == "нет"
-	assert service.fitted(whole, 10) == whole
-	assert cut == protocol.Result(
-	assert once == drawn(dom="абвг".encode(), screen=b"s", marks=(protocol.Mark.DOM_CUT,))
-	assert twice == once
-	assert (mode, kept) == (0o660, 0o022)
-	assert journal_of(caplog) == [OPENED, OVER]
-	assert kind_of(sock) == "нет"
-	assert [type(message) for message in got] == said
-	assert refusal == at_worker
-	assert journal_of(caplog) == [broken, OPENED, OVER]
-	assert isinstance(await first_answer(reader), protocol.Proof)
-	assert head != b""
-	assert isinstance(decoder.take(), protocol.Proof)
-	assert len(browser.drawn) == 1
-	assert (browser.launches, browser.closes) == (1, 1)
-	assert journal_of(caplog) == [OPENED, broken, OVER]
-	assert journal_of(caplog) == [OPENED, broken, OVER]
-	assert journal_of(caplog) == [OPENED, failed, OVER]
-	assert record.exc_info is not None
-	assert str(record.exc_info[1]) == "свой"
-	assert await exchange(sock, hello()) == b""
-	assert journal_of(caplog) == [(logging.WARNING, words, fields)]
-	assert kept == 0o022
-	assert [one.fileno() for one in made] == [-1]
-	assert listener is made[1]
-	assert (made[1].queue, listener.getblocking()) == (service.BACKLOG, False)
-	assert service.BACKLOG == 16
-	assert late.recv(1) == b""
-	assert (kept.is_dir(), stale.exists()) == (True, False)
-	assert [entry.name for entry in sock.parent.iterdir()] == [sock.name]
-	assert (closed / "inside").is_dir()
-	assert (rundir / "mine").read_bytes() == b"keep"
-	assert journal_of(caplog) == [OPENED, OVER]
A1439	assert re.fullmatch(r"v\d+\.\d+\.\d+", seccomp.DOCKER_TAG)
A1439	assert all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in digests)
A1439	assert seccomp.SOURCE_SHA256 != seccomp.BUILT_SHA256
A1439	assert seccomp.CALLS
A1439	assert list(seccomp.CALLS) == sorted(set(seccomp.CALLS))
A1439	assert all(re.fullmatch(r"[a-z0-9_]+", name) for name in seccomp.CALLS)
A1439	assert "keyctl" not in seccomp.CALLS
-	assert "keyctl" in FORBIDDEN
-	assert set(builder().CALLS) & FORBIDDEN == set()
A1502	assert not unconditional(seccomp.CALLS) & rules(SOURCE)  # образец списка ещё не разрешает
A1502	assert own_problems(SOURCE, built, seccomp.CALLS) == []
A1502	assert seccomp.problems(SOURCE, built, seccomp.CALLS) == []
A1502	assert seccomp.build(raw, digest=sha(raw)) == seccomp.build(sample(), digest=sha(raw))
A1502	assert sha(raw) != seccomp.SOURCE_SHA256
A1502	assert seccomp.main([str(source), str(out)]) != 0
A1502	assert list(out.parent.iterdir()) == []
A1502	assert "отпечаток" in capsys.readouterr().err
-	assert (out.is_symlink(), out.read_bytes(), victim.read_bytes()) == (False, b"{}", b"chuzhoe")
-	assert sorted(path.name for path in tmp_path.iterdir()) == ["seccomp.json", "victim.json"]
A1502	assert own_problems(SOURCE, spoiled, seccomp.CALLS)
A1502	assert said
A1502	assert any(word in said for word in ([named] if named else seccomp.CALLS))
-	assert name == "ai-geo-audit-browser"
-	assert "docker-default" not in built
-	assert re.search(rf"^profile {re.escape(name)} flags=", built, re.MULTILINE)
-	assert [d[2:].strip() for d in diff] == [USERNS]
-	assert diff[0].startswith("+ ")
-	assert added < max(i for i, line in enumerate(back) if line.strip() == "}")
```

Примеры спеки (`delivery/active/spec.md`): A1430 A1431 A1432 A1433 A1434 A1435 A1436 A1437 A1438 A1439 A1440 A1441 A1442 A1443 A1444 A1445 A1446 A1447 A1448 A1449 A1450 A1451 A1452 A1453 A1454 A1455 A1456 A1457 A1458 A1459 A1460 A1461 A1462 A1463 A1464 A1465 A1466 A1467 A1468 A1469 A1500 A1501 A1502 A1503 A1504 A1505 A1506 A1507 A1508.

Привязаны к примерам: **A1431 A1432 A1433 A1434 A1435 A1439 A1502**. Остальные 241 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 241

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base ded11f447dae53535ca41abdc4ebcf9d592d7f06 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 40 code (+12 outside breakers §3.4) / +5859/-11 (net +5848) |
| commits | 31 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 (handoff not declared yet) |
| harness_hardened | yes — .github/workflows/quality.yml, backend/tests/browser/Dockerfile (новый оракул), backend/tests/browser/Dockerfile.dockerignore (новый оракул), backend/tests/sandbox_flags.py (новый оракул) |
| implement_retries | n/a — журнал сессии implement не сохранён; по коммитам правки `fix`: `b6e308e`, `9af40d5` до чтения риска, `27e6b9c` после него, `d274f24` — по порче, `b3f12ec` — по чтению третьей |
| verify_fails_before_green | 4 — чтение риска r4 на `f033d54` ([П] 2) и чтение третьей на `3d0b49d` ([М] 1); прогон 49501563278: `tests` (покрытие `chromium.py`) и `image-scan` (образ browser); доли Python 1 и 2 — общий предел времени самопроверки, не в счёте поставки |
| est_token_or_cost | n/a — расход сессии поставка не считает |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Убрано исполнителем

- снято: бандл `ch4-07a1-browser-836aeba`, сухие клоны сдачи, архив красного `e47eb13`, копии
  прогонов порч, подставные каталоги проб; после слова ведущей «опубликовано» — бандлы `632137f`,
  `bb3b771`, `94bc019`, `1591795`, `3d0b49d`, `2ac74f5` и сдачи, прежняя копия `open-ch4-07a` с
  веткой.
