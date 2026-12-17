# Verify report — Ч4.7а2 «Браузер в стеке»

**Date:** 2026-12-15

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T17:54:02Z)

Чтение риска третьей проверяющей 2026-12-15 на `7fdd844` — [П] 1, [М] 2: том `render-state` от root,
каталог на месте файла тома, отказ docker вместо ухода старого контейнера. Тесты красным и правка —
два коммита поверх; на `4856bf6` — «да». Условие слияния — джоба `stack` зелёная, стенд прошёл, а не
пропущен: владельца тома показывает только он. Хеши — до переноса ветки на Ч4.7а3. После переноса
изменились репетиция по реестру (три дайджеста в `up`), метка `stand` и тексты памятки; эти строки
она прочла в тот же день — «да» по коду.

Прогон без базы и контейнеров, 2026-12-15 18:06:39–18:09:57Z, на репетиции переноса поверх
следующих поставок очереди: 86 файлов — тронутые и те, что читают изменённое; 3106 тестов из 3108.
Двум тестам `test_stack_oracle_worker.py` нужны Postgres и Redis. Первая репетиция, 18:00:56Z, нашла
красный A536: запись правил в `deploy_records.py` хранила счёт стека без службы браузера;
исправлена. Не прогнаны: набор с базой, порчи новых мест. Не проверено до первого прогона CI: стенд
(A1437, A1438, A1439, A1469), живой подъём с тремя образами. Не проверено до первого выката: пауза единицы после неудачи на настоящем systemd.

## Найдено и закрыто в поставке

- Имя ключа поколения сверялось только парой «сброс и правило стека», без настроек службы:
  переименование в службе упало бы лишь на стенде. Тест
  `test_the_key_has_one_name_in_the_service_the_stack_and_the_reset`.
- Памятка сервера звала `up` без `--browser-digest`: команда из неё отказала бы на входе. Тест
  `test_the_server_memo_names_the_digests_the_profile_and_the_reset_unit` и правка памятки.
- Тест раскладки порч клал рядом с `deploy.py` один модуль копий, без `browser_up.py` и
  `seccomp_browser.py`: был красным, пока его не прогнали (2026-12-15).
- Три находки чтения риска — абзац выше.

## Известно

- Сброс идёт без замка выката: единица может сработать, пока выкат сам поднимает `browser`; второй
  сброс пересоздаст службу с новым ключом. Запросы начинает писать Ч4.7б. Вывод по коду.
- Путь `render_state` — каталог тома в data-root Docker по умолчанию; другой каталог на сервере —
  отказ после изменений и правка пути в `Paths`. Вывод по коду.
- Предупреждение ворот «примеры появились позже тестов»: спека переехала в архив сдачей Ч4.7а1 и
  вернулась копией; подписана 2026-12-14T11:18:17Z, до первого теста а2.
- Тест A182 в `test_deploy_live.py` теперь требует: шаг живых прогонов — последний и после оракула;
  между ними стоят установка из замка и стенд. Прежде он требовал шаг сразу за оракулом.
- Мелочи чтения риска не взяты, решение ведущей 2026-12-15: свой замок вокруг сброса, повтор запроса
  worker и `curl --retry` в `seccomp.sh` — в Ч4.7б; каталог данных Docker в `check` — поставке, что
  тронет `check`.

## Утверждения без номера примера

Без номера — 217. Откуда ожидаемое значение, по группам:

- **К8, сброс — 57** (`test_render_reset.py`, `test_render_reset_unit.py`): текст критерия — новый
  ключ и контейнер, «готово» только после ухода старого, ключа нет в выводе и файлах единицы — и три
  находки чтения риска. Слова docker о пропавшем контейнере — своя проба на docker 29.9.3; запись с
  прописных букв — вид прежних версий, без пробы.
- **К9, выкат — 36** (`test_deploy_browser.py`, `test_deploy_verify_browser.py`, `browser_fakes.py`):
  текст критерия и утверждения помощников — служба не поднималась, «готово» нет, контейнер
  профилей снят.
- **К7, живой шаг и стенд — 62** (`test_stack_stand.py`, `test_stack_oracle_up_browser.py`,
  `test_stack_oracle_up.py`, `test_stack_oracle.py`, `test_deploy_live.py`): решение ведущей
  2026-12-15 — один подъём, передача файлом, уборка после стенда; отказы — словами шага; тело шага
  стенда сверяется целиком.
- **К2, правила стека — 18** (`test_stack_browser.py`, `test_stack_prod.py`, `test_stack_rules.py`):
  три новых правила в конце перечня: 27 → 30 и 32 → 35; сервисов 6 → 7.
- **Помощники стенда — 7** (`test_stack_browser_stand.py`): ответ контейнера разобран и не пуст.
- **Прежние тесты с третьим образом — 37** (`test_deploy_logs.py`, `test_deploy_stack.py`,
  `test_deploy_up.py` и ещё восемь файлов): номера у них прежних спек, дайджест их не считает. Число
  выросло на одну службу, один образ или одну строку журнала; смысл ожидания тот же.

## Снятые и переименованные тесты

- Сняты два теста A1917 «образ browser скачан отдельной командой до первого `up`» и «не скачался —
  красное». Теперь образ берёт и сверяет сам `up`: порядок скачивания и отказ — в
  `test_deploy_up.py` (случай `browser-denied`), образ контейнера службы против дайджеста — в
  `test_registry_rehearsal.py`.
- Снят тест A1918 «у метки `stand` тестов ещё нет»: тесты есть, их команду в джобе `stack` держит
  `test_the_chromium_and_stand_marks_run_in_their_steps`.
- Переименованы семь: число или список в имени устарели («оба дайджеста», «шесть сервисов», «метка
  chromium»). Ожидания шире прежних, не уже.

## Ревью рисковых мест

- безопасность (`secret`, `permission`, `парол`): ключ поколения — `secrets.token_bytes(16)`, идёт
  окружением процесса compose и файлом «готово» 0600 владельца worker; в аргументах, выводе, журнале
  и файлах единицы его нет (A1501). Root пишет в том, который пишет worker: каталог —
  `O_DIRECTORY|O_NOFOLLOW`, временный файл — `O_EXCL|O_NOFOLLOW`, дальше по дескриптору; ссылки не
  уводят (A1469), каталог уходит в сторону (`take`). Паролей и секретов стека у `browser` нет —
  правило `browser-isolation`. Риск, который остаётся: сброс идёт без общего замка с выкатом.
- отказ службы сброса: `wait_gone` верит уходу старого контейнера только по словам docker о каждом
  Id; неудача — `ResetError` словами, код 1 и пауза единицы `ExecStopPost`, а не круг без остановки.
- производительность (`json.loads`, `json.dumps`, `re.compile`, `re.search`): риска нет, потому что
  разбор идёт раз на шаг и по своим данным — `handoff()` читает файл живого подъёма, правила стека —
  вывод `docker compose config`, прочее — в тестах; запросов пользователя эти места не видят.
- цепочка гейтов (`scripts/lint/`): тронут один снимок `file_length_baseline.txt` — строка
  `[exemption]` `deploy/deploy.py` 2917 → 2946 по слову владельца, долг `[baseline]` не растёт. Метку
  `stand` основной pytest и порчи снимают явно; шаг стенда держит тест контракта меток.
- изменение сервера вне контейнеров: `install_units` пишет два файла в `/etc/systemd/system` своим
  корнем `Files` и включает path unit; отказ — с командой разбора. Уборки единицы при откате нет:
  команда отката — 6в3.
- новый модуль: `browser_up`, `render_reset`, `stack_browser`, `stack_stand` — разобраны выше;
  `stack_browser` — закрытый перечень годного, проба на каждое условие.

## Исполнение рисковых путей

На машине — только подставные Docker и systemd: настоящие образ, стек и стенд здесь не
запускались. Судья — CI запроса, джоба `stack`; номер прогона — в его описании. Прогон ниже — тот
же, что выше: 86 файлов, 3106 тестов из 3108.

- `deploy/**`: прогнала `test_deploy_browser.py`, `test_render_reset.py`,
  `test_render_reset_unit.py`, `test_deploy_up.py` и `test_deploy_verify_browser.py`, увидела:
  `up` берёт три дайджеста, профиль — из образа без запуска, служба поднята с новым ключом,
  «готово» — только после ухода старого контейнера at=2026-12-15T18:09:57Z
- `docker-compose*.yml`: прогнала `test_stack_browser.py`, `test_stack_rules.py` и
  `test_stack_prod.py`, увидела: у `browser` нет сети и портов, есть пределы и профиль seccomp;
  каждая порча службы — нарушение своим именем at=2026-12-15T18:09:57Z
- `.github/workflows/`: прогнала `test_stack_stand.py`, `test_ci_marks.py` и
  `test_deploy_live.py`, увидела: шаг стенда — между оракулом и живыми прогонами, метка
  `stand` снята у набора и порч и взята своим шагом at=2026-12-15T18:09:57Z

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T08:42:30Z на `a5a5ff2`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: третья.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

## Assertion digest (ревью ожиданий, не кода)

База: `f3653b5` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **329**, из них без ссылки на пример спеки:
**217**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert len(key) == 16
-	assert {mark: bool(marks.get(mark)) for mark in RUN_MARKS} == dict.fromkeys(RUN_MARKS, True)
-	assert "--browser-digest" in GOOD
-	assert last.startswith("итог: отказ — "), last
-	assert browser_starts(ctx) == []
-	assert not os.path.lexists(ctx.paths.render_state / reset_tool().READY)
-	assert ctx.runner.made
-	assert ctx.runner.alive == set()
A1440	assert browser_findings(with_browser()) == set()
A1440	assert browser_findings(config) == {("limits", None)}
-	assert (copies_tool().limit_bytes(over["mem_limit"]) or 0) > 0
-	assert float(over["cpus"]) > 0
-	assert int(over["pids_limit"]) > 0
-	assert over["logging"] == {"driver": "journald", "options": {"tag": "ai-geo-audit-browser"}}
-	assert re.fullmatch(r"\$\{BROWSER_IMAGE:\?[^}]+\}", over["image"])
-	assert (over["pull_policy"], over["build"]) == ("never", RESET)
A1440	assert sizes[SERVICE] > 0
A1440	assert tool.our_stack(made, COPIES)[2][SERVICE] == sizes[SERVICE]
A1440	assert check(made)[1]["ресурсы"][0].startswith(fine)
A1440	assert check(made)[1]["ресурсы"] == refused(short(tool.MEMORY_FLOOR - 1))
A1440	assert code == 1
A1440	assert "seccomp" in reason and WORDS[case] in reason
A1440	assert not tool.browser_up.seccomp_path(made.paths).exists()
A1440	assert touching[:1] == ["create"]
A1440	assert "cp" in touching and touching[-1] == "rm"
A1440	assert set(touching) <= {"create", "cp", "rm"}
A1440	assert made.runner.made
A1440	assert {ref for _name, _id, ref in made.runner.made} <= refs
A1440	assert made.runner.alive == set()
A1440	assert tool.browser_up.seccomp_path(made.paths).read_bytes() == SECCOMP
-	assert tool.browser_up.PROFILES_NAME == tool.ONE_OFF + "profiles"
-	assert Path(paths.service, stack_browser.SECCOMP_PATH) == tool.browser_up.seccomp_path(paths)
A1440	assert code == 1
A1440	assert "AppArmor" in reason and WORDS[case] in reason
A1440	assert not [argv for argv, _env in made.runner.calls if argv[0] == "apparmor_parser"]
-	assert rr.KEY_ENV == stack_browser.KEY_VAR
-	assert rr.KEY_ENV in raw
-	assert value is None or re.fullmatch(rf"\$\{{{rr.KEY_ENV}(:?-)?\}}", str(value))
-	assert render_config.KEY_ENV == stack_browser.KEY_VAR == reset_tool().KEY_ENV
A1440	assert all(key_of(env) is not None for env in starts)
A1440	assert code == 0
A1440	assert starts and ready_key(ready) == key_of(starts[-1])
A1440	assert code == 1
A1440	assert starts == []
A1440	assert not os.path.lexists(ready)
A1440	assert SERVICE in reason and "ключ" in reason
-	assert code == 1
-	assert reason_of(log) == f"{SERVICE} без ключа поколения не поднят — {why}"
-	assert rows(log)[-2].endswith(f"; подъём {SERVICE} с ключом поколения")
-	assert browser_starts(made) == []
A1440	assert prod_rules.SERVER_IMAGES[SERVICE] == "BROWSER_IMAGE"
A1440	assert browser_findings(with_browser()) == set()
A1440	assert browser_findings(config) == {("image-from-server", None)}
-	assert tool.server_block(made.files, made.paths)["BROWSER_IMAGE"][0] == tool.BY_DEPLOY
-	assert tool.IMAGES == ("BACKEND_IMAGE", "WEB_IMAGE", "BROWSER_IMAGE")
-	assert [written[name] for name in tool.IMAGES] == refs
-	assert {k: v for k, v in written.items() if k not in tool.IMAGES} == {
A1440	assert code == 0, log
A1440	assert path.read_text(encoding="utf-8") == text
A1440	assert stat.S_IMODE(path.stat().st_mode) == 0o644
A1440	assert [argv for argv, _env in made.runner.calls if argv[0] == "systemctl"] == SYSTEMCTL
A1440	assert found[at + 1] == UNIT_LINE
A1440	assert (made.runner.enabled, made.runner.active) == ({f"{UNIT}.path"}, {f"{UNIT}.path"})
A1440	assert code == 1
A1440	assert reason_of(log) == f"единица сброса: {why}; разбор — systemctl status {UNIT}.path"
A1440	assert done.endswith(f"; подъём {SERVICE} с ключом поколения; единица сброса {UNIT}")
-	assert re.findall(r"--([a-z]+)-digest <дайджест>", command) == list(tool.ROLES.values())
-	assert f"`{stack_browser.SECCOMP_PATH}`" in memo
-	assert f"`{UNIT}.path`" in memo
-	assert changed == {b"BACKEND_IMAGE", b"WEB_IMAGE", b"BROWSER_IMAGE"}
-	assert (float(argv[-len(STACK_NAMES) - 1]), limit) == (expect, expect + 30)
-	assert [block[name][1] for name in DEPLOY] == [""] * len(DEPLOY)
-	assert [got[name] for name in DEPLOY] == [""] * len(DEPLOY)
-	assert runs[-1] == STEP and runs.index(STEP) > oracle
-	assert list(live.IMAGES) == list(tool.IMAGES)
-	assert re.fullmatch(rf"[a-z0-9./-]+-{role}@sha256:[0-9a-f]{{64}}", live.IMAGES[name])
-	assert list(flags) == [f"--{role}-digest" for role in tool.ROLES.values()]
-	assert all(re.fullmatch(r"sha256:[0-9a-f]{64}", value) for value in live.DIGESTS[1::2])
-	assert (code, CLEAN.format(n=10) in rows(log)) == (0, True), log
-	assert (code, sinces, CLEAN.format(n=11) in rows(log)) == (0, {SINCE}, True), log
-	assert (code, CLEAN.format(n=9) in rows(log)) == (0, True), log
-	assert (code, limits) == (0, [30.0] * 9), log
-	assert (code, found, CLEAN.format(n=13) in rows(log)) == (1, sorted(want), False), log
-	assert (code, CLEAN.format(n=11) in found) == (0, True), log
-	assert (code, CLEAN.format(n=11) in rows(log)) == (0, True), log
-	assert (code, TS_RED.format(k=3) in found, CLEAN.format(n=13) in found) == (1, True, True), log
-	assert (code, NOT_JSON.format(k=1) in found, CLEAN.format(n=11) in found) == (0, True, True)
-	assert (CLEAN.format(n=10) in found) is not red
-	assert rows(log)[-1] == f"итог: отказ — вход: {lacking}"
-	assert {key: row[key] for key in REHEARSED} == {key: PINNED[key] for key in REHEARSED}
-	assert f"образы: отказ — {ALL_NOT_IMAGE}" in found
-	assert f"образы: отказ — {ALL_NOT_IMAGE}" in found
-	assert calls_of(ctx, *UP_STACK) == [((*head(ctx), *UP_STACK), IMAGES, float(UP_STACK[5]) + 30)]
-	assert found[found.index(RAISED) + 1].startswith(BROWSER_RAISED)
-	assert found[found.index(RAISED) + 2].startswith("единица сброса: ")
-	assert found[found.index(RAISED) + 3].startswith("снимок соседа за up: ")
-	assert [args[len(reset) + 1 :] for args in resets] == [(tool.BROWSER,)]
-	assert [args for args in composed if banned & set(args) and args not in resets] == []
-	assert len(ctx.runner.raised) == 2
-	assert removals(verbs(ctx)) == []
-	assert "образы backend, web и browser: скачаны по метке SHA, дайджесты сверены" in rows(log)
-	assert pulled == list(TAGGED.values())[: list(TAGGED).index(role) + 1]
-	assert pulled(ctx) == [*TAGGED.values(), BASE_IMAGES["db"]]
-	assert limits == [tool.PULL_TIMEOUT] * 4  # у скачивания db и redis — тот же свой предел
-	assert pulled(ctx) == list(TAGGED.values())
-	assert "правила --prod в образе: сервисов 7, правил 35, нарушений 0" in rows(log)
-	assert found[-3] == PREVIOUS and found[-2].endswith("; " + "; ".join(tail))
-	assert (row["outcome"], row["done"][-3:], row["why"]) == ("отказ", tail, RED)
-	assert "здоровье: ок — здоровы 5 из 5; worker — копий как задано" in rows(log)
-	assert {reset_tool().KEY_ENV} == tool.browser_up.FROM_COMPOSE_PROCESS
-	assert (code, rows(log)) == (0, GOOD)
-	assert PROCESS_VALUE not in log + ctx.out.getvalue()
-	assert code == 1
-	assert "у browser значение RENDER_SOCKET_PATH не совпадает с конфигом" in log
-	assert "/run/other.sock" not in log
-	assert run.docker.images == [*REFS.values(), *labels]
A1501	assert serve(unit) == 0
A1501	assert head[2:4] == ("--project-name", tool.PROJECT)
A1501	assert str(unit.ctx.paths.copies) in head
A1501	assert composes
A1501	assert all(argv[: len(head)] == head for argv in composes)
A1501	assert composed and all(images == IMAGES_ON_SERVER for images in composed)
A1501	assert ps and all({"-a", "--all"} & set(tail) for tail in ps)
A1501	assert len(ups) == 1 and named(ups[0]) == [SERVICE]
A1501	assert serve(unit) != 0
A1501	assert not os.path.lexists(unit.state / unit.rr.READY)
A1501	assert unit.runner.keys == []
A1501	assert "ps" in said and SERVICE in said
-	assert serve(made) == 0
-	assert ready_key(made.state / made.rr.READY) == bytes.fromhex(made.runner.keys[-1])
A1501	assert serve(made) == 0
A1501	assert up(ctx, *good())[0] == 0
A1501	assert raised and key_of(raised[-1]) == key
A1501	assert form not in seen
A1501	assert form not in args
A1501	assert set(serve_until_quiet(unit)) == {0}
A1501	assert len(unit.runner.keys) == 2
A1501	assert set(serve_until_quiet(unit)) == {0}
A1501	assert len(unit.runner.keys) == 3
A1501	assert len(set(unit.runner.keys)) == 3
A1501	assert ready_key(unit.state / unit.rr.READY) == bytes.fromhex(unit.runner.keys[-1])
-	assert serve(unit) == 0
-	assert stat.S_ISREG(info.st_mode)
-	assert (info.st_uid, info.st_gid) == unit.ctx.worker_owner
-	assert stat.S_IMODE(info.st_mode) & 0o077 == 0
-	assert ready_key(ready) == bytes.fromhex(unit.runner.keys[-1])
-	assert sorted(os.listdir(unit.state)) == [unit.rr.READY]
-	assert serve(made) == 0
-	assert json.loads(stopped)["id"] in made.runner.old
-	assert not set(made.runner.old) & set(made.runner.lines)
-	assert made.runner.ready_while_old == [False, False]
-	assert os.path.lexists(made.state / made.rr.READY)
-	assert serve(unit) != 0
-	assert not os.path.lexists(unit.state / unit.rr.READY)
-	assert SERVICE in unit.ctx.out.getvalue()
-	assert serve(made) == 1
-	assert not os.path.lexists(made.state / made.rr.READY)
-	assert f"уход старого контейнера {SERVICE} не подтверждён за 0.05 с" in said
-	assert f"docker inspect — код {NOT_GONE[case][0]}" in said
-	assert serve(unit) == 0
-	assert ready_key(unit.state / unit.rr.READY) == bytes.fromhex(unit.runner.keys[-1])
-	assert serve(unit) == 0
-	assert ready.is_file() and ready_key(ready) == bytes.fromhex(unit.runner.keys[-1])
-	assert re.fullmatch(r"\.aside-[0-9a-f]{16}", aside)
-	assert (unit.state / aside / "inside").read_bytes() == b"x"
-	assert serve(unit) == 0
-	assert len(unit.runner.keys) == 1
-	assert serve(closed) == 1
-	assert f"отказ — {closed.rr.REQUEST} в томе не снят — Permission denied" in said
-	assert closed.runner.keys == []
-	assert serve(unit) == 1
-	assert "«готово» не" in unit.ctx.out.getvalue()
-	assert not ready.is_file()
-	assert not [name for name in os.listdir(unit.state) if name.startswith(unit.rr.TEMP_PREFIX)]
A1469	assert look(target) == before
A1469	assert sorted(os.listdir(outside)) == listed
A1469	assert code != 0
A1469	assert not os.path.lexists(made.state / rr.READY)
A1469	assert made.ctx.out.getvalue()
A1469	assert code == 0
A1469	assert stat.S_ISREG(ready.lstat().st_mode)
A1469	assert ready_key(ready) == bytes.fromhex(made.runner.keys[-1])
A1469	assert not os.path.lexists(state / rr.REQUEST)
-	assert sep and current is not None, f"строка единицы не «ключ=значение» в секции: {raw!r}"
-	assert tool.browser_up.RESET_UNIT == RESET_UNIT
-	assert sorted(texts) == [PATH_UNIT, SERVICE_UNIT]
-	assert all(isinstance(text, str) and text for text in texts.values())
-	assert watched.is_absolute()
-	assert {key: section[key] for key in WATCHES if key in section} == {
-	assert section.get("Unit") == [SERVICE_UNIT]
-	assert section.get("TriggerLimitIntervalSec") == ["0"]
-	assert all(watcher.get("Install", {}).get("WantedBy", [""])), "у path unit нет WantedBy"
-	assert service.get("Unit", {}).get("StartLimitIntervalSec") == ["0"]
-	assert section.get("Type") == ["oneshot"]
-	assert "Restart" not in section
-	assert len(starts) == 1, f"ExecStart не один: {starts}"
-	assert script in argv, f"ExecStart не запускает {script}: {argv}"
-	assert PYTHON.fullmatch(Path(argv[0]).name), f"ExecStart не python3: {argv}"
-	assert {"I", "B"} <= short_flags(argv[1 : argv.index(script)]), f"нет -I и -B: {argv}"
-	assert len(posts) == 1, f"ExecStopPost не один: {posts}"
-	assert (shell, flag) == ("/bin/sh", "-c")
-	assert "$SERVICE_RESULT" not in body.replace("$$", ""), "$ без пары — подстановка systemd"
-	assert (done.returncode, done.stdout, done.stderr) == (0, slept, "")
-	assert KEY_NAME not in text, name
-	assert "EnvironmentFile" not in keys, name
A1430	assert found(config) == expected
A1430	assert (service["network_mode"], "networks" in service) == ("none", False)
A1430	assert (service["restart"], service["security_opt"]) == ("no", SECURITY)
A1430	assert sr.check(config) == []
-	assert tuple(code for code, _ in sb.CHECKS) == BROWSER_RULES
-	assert sr.RULES[sr.RULES.index("db-connections") :] == ("db-connections", *BROWSER_RULES)
-	assert sr.PROD_RULES[: len(sr.RULES)] == sr.RULES
A1430	assert found(config) == expected
-	assert found(config) == set()
-	assert found(config) == isolation()
-	assert found(config) == isolation()
-	assert found(config, prod_set=True) == set()
-	assert found(config, prod_set=True) == one("journald")
-	assert found(config, prod_set=True) == one("journald") | one("browser-limits")
-	assert found(config) == set()
-	assert found(config) == one("segments", "redis")
-	assert f"{STATE}:/var/lib/render-state" in config["services"]["worker"]["volumes"]
-	assert unowned_volumes(config) == []
-	assert found == [f"{STATE} → /var/lib/render-state"]
-	assert done.returncode == 0, f"docker {args[0]}: код {done.returncode}: {err}"
-	assert len(found) == 1, f"том {volume}: монтирований {len(found)}"
-	assert name in values, f"в окружении контейнера нет {name}"
-	assert len(ids) == 1, f"{service}: запущенных контейнеров {len(ids)}, нужен один"
-	assert own.parent == PurePosixPath(mount_of(browser, SOCKET_VOLUME))
A1437	assert item["HostConfig"]["NetworkMode"] == "none"
A1437	assert set(item["NetworkSettings"]["Networks"]) <= {"none"}
A1437	assert not item["HostConfig"].get("PortBindings")
A1437	assert answer["interfaces"] == ["lo"]
A1437	assert {answer["dial"][t] for t in named} == {"gaierror"}
A1437	assert {answer["dial"][t] for t in targets if t not in named} == {"ENETUNREACH"}
A1438	assert answer == {"refused": WRONG_GENERATION, "retry": True}
A1438	assert run_in(browser, RELINK, own, "ссылка") == {"link": True}
A1438	assert run_in(browser, RELINK, own, "назад") == {"link": False}
A1438	assert refused.get("refused") == client.NOT_SOCKET
A1438	assert mount_entry(inspect(worker), SOCKET_VOLUME)["RW"] is False
A1438	assert tried == {"create": "EROFS", "unlink": "EROFS", "link": "EROFS"}
A1438	assert service_uid(inspect(browser)) != service_uid(inspect(worker))
A1438	assert run_in(browser, CUT, own, str(CUT_LIMIT)) == {"outcome": "closed"}
A1438	assert run_in(worker, ENTER, *with_key) == {"rendered": True, "mark": True, "png": PNG}
-	assert proc.stdout is not None
-	assert wait.select(limit), f"вход worker не ответил за {limit:g} с"
A1439	assert json.loads(first_line(held, RESET_LIMIT)) == {"held": True}
A1439	assert held.stdin is not None
A1439	assert not [args for _pid, args in processes if any(flag in args for flag in SANDBOX_OFF)]
A1439	assert renderers and len(browsers) == 1
A1439	assert own["Seccomp"] == "2"
A1439	assert int(own["Seccomp_filters"]) > int(root["Seccomp_filters"])
A1439	assert len(own["NSpid"].split()) > len(root["NSpid"].split())
A1439	assert len(opts) == 1
A1439	assert hashlib.sha256(raw).hexdigest() == seccomp_tool().BUILT_SHA256
A1439	assert json.loads(opts[0].removeprefix("seccomp=")) == json.loads(raw)
A1439	assert (answer["keyctl"], answer["userns"], answer["seccomp"]) == ("EPERM", "ok", ["2"])
A1439	assert answer["attr"] == f"{stack_browser.APPARMOR_PROFILE} (enforce)"
A1439	assert f"apparmor={stack_browser.APPARMOR_PROFILE}" in item["HostConfig"]["SecurityOpt"]
A1469	assert generation.before
A1469	assert len(generation.new) == 1 and generation.new[0] not in generation.old
A1469	assert generation.after != generation.before
A1469	assert not generation.early
A1469	assert not [key for key in generation.old if found(key)]
A1469	assert again.before == generation.after
A1469	assert len(again.new) == 1 and again.new[0] not in {*generation.old, *generation.new}
A1469	assert again.after not in (generation.before, generation.after)
A1469	assert not again.early
-	assert ups != []
-	assert all(args[-6:] == ("db", "redis", "migrate", "api", "worker", "web") for args in ups)
-	assert all("browser" not in args for args in ups)
-	assert done == "итог: сервисов 7, правил 30, нарушений 0; config --services — 7"
-	assert compose.step_rules_on_prod(run).startswith("итог: сервисов 7, правил 35")
-	assert compose.PROD_RULES == 35
-	assert machine.order() == [*head, *middle, "leaks", "close"]
-	assert renew == (RENEW, LABELS)
-	assert not [argv for argv, _env in machine.rooted if "down" in argv]
-	assert not [call for call in machine.calls if call[1:3] == ("volume", "rm")]
-	assert machine.images == [f"{NAME}-browser:oracle", *TAGGED.values()]
-	assert step is not None, STEP
-	assert step.IMAGES == tool.IMAGES
-	assert step is not None, STEP
-	assert str(red.value) == why
-	assert (machine.modes()[-1], ("stub", "close") in machine.calls) == ("clean", True)
-	assert down == (DOWN, LABELS)
-	assert removed == [("docker", "volume", "rm", LEFT)]
-	assert not Path(os.environ["RUNNER_TEMP"], HANDOFF).exists()
-	assert live(step, monkeypatch, machine) == LINE
-	assert machine.calls.index(build) < kinds.index(("image", "tag"))
-	assert (machine.copy / PROFILE_PATH).read_text(encoding="utf-8") == PROFILE
-	assert machine.images == [sources[-1]]
-	assert json.loads(handoff) == {"images": LABELS, "start": [ORACLE_VOLUME]}
-	assert machine.modes()[-1] == "leaks"
-	assert machine.modes()[-2:] == ["leaks", "clean"]
-	assert step is not None, STEP
-	assert str(red.value) == (
-	assert (machine.calls, machine.images) == ([], [])
-	assert machine.modes()[-2:] == ["leaks", "clean"]
-	assert sr.run(plain) == (0, ["итог: сервисов 7, правил 30, нарушений 0"])
-	assert run_main(monkeypatch, capsys, plain) == (0, "итог: сервисов 7, правил 30, нарушений 0\n")
-	assert out.splitlines()[-1] == "итог: сервисов 7, правил 35, нарушений 22"
-	assert out.strip() == "итог: сервисов 7, правил 30, нарушений 0"
-	assert wrapper is not None, SCRIPT
-	assert stand(wrapper, code) == code
-	assert said == [f"стенд {PROJECT}", CLEANED]
-	assert machine.calls == [
-	assert machine.envs == [IMAGES]
-	assert stand(wrapper, 0) == 1
-	assert err == [f"КРАСНОЕ: уборка стенда: не снято — {left}"]
-	assert stand(wrapper, 0) == 1
-	assert said.out == ""
-	assert said.err.splitlines() == [
-	assert machine.calls == []
-	assert wrapper is not None, SCRIPT
-	assert wrapper.main([sys.executable, "-c", "import time; time.sleep(30)"]) == 1
-	assert said.err.splitlines() == ["КРАСНОЕ: стенд не уложился в 0.5 с"]
-	assert said.out.splitlines() == [CLEANED]
-	assert machine.calls[-1] == ("cleanup", *IMAGES.values())
-	assert stand(wrapper, 1) == 0
-	assert capfd.readouterr().out.splitlines() == [said]
-	assert machine.calls == []
-	assert wrapper is not None, SCRIPT
-	assert wrapper.main([]) == 2
-	assert capfd.readouterr().err.splitlines() == ["вызов: stack_stand.py <команда стенда>"]
-	assert machine.calls == []
-	assert places == sorted(places) and places[0] >= 0 and places[-1] == len(runs) - 1
-	assert soft_exit("stack", job, "scripts/stack_stand.py") == []
-	assert (step.get("working-directory"), step.get("env")) == ("backend", {"PYTHONPATH": "tests"})
-	assert step["run"] == STAND_RUN
```

Примеры спеки (`delivery/active/spec.md`): A1430 A1431 A1432 A1433 A1434 A1435 A1436 A1437 A1438 A1439 A1440 A1441 A1442 A1443 A1444 A1445 A1446 A1447 A1448 A1449 A1450 A1451 A1452 A1453 A1454 A1455 A1456 A1457 A1458 A1459 A1460 A1461 A1462 A1463 A1464 A1465 A1466 A1467 A1468 A1469 A1500 A1501 A1502 A1503 A1504 A1505 A1506 A1507 A1508.

Привязаны к примерам: **A1430 A1437 A1438 A1439 A1440 A1469 A1501**. Остальные 217 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 217

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base f3653b5 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 54 code (+10 outside breakers §3.4) / +4566/-501 (net +4065) |
| commits | 61 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 (handoff not declared yet) |
| harness_hardened | yes — .github/workflows/publish.yml, .github/workflows/quality.yml, backend/tests/browser_fakes.py (новый оракул), backend/tests/browser_sample.py (новый оракул) |
| implement_retries | n/a — журнал сессии implement не сохранён; по коммитам правки `fix`: `8e551458` — мелочи чтения а1, `4856bf64` — чтение риска |
| verify_fails_before_green | 3 — чтение риска на `7fdd844` ([П] 1, [М] 2); тест раскладки порч без новых модулей 2026-12-15; репетиция переноса 2026-12-15T18:00:56Z — красный A536; CI ветки до сдачи не шёл |
| est_token_or_cost | n/a — расход сессии поставка не считает |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Убрано исполнителем

- снято: отдельные деревья и индексы переносов на промежуточные основы, копия красного, журналы
  прогонов;
- после слияния: рабочая копия с веткой, временные ссылки, черновики переноса и бандлы прежних
  вершин.
