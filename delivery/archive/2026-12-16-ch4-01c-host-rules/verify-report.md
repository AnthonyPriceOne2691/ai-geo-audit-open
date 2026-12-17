# Verify report — Ч4.1в «Правила хоста для сети worker»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-16T09:57:28Z)

## Прогоны

- С базой, основа e6067414, at=2026-12-16T10:28:20Z, вершина b0db5b3c: файлов 100 из 320, набор по
  тронутым путям; тестов 3785, все прошли, пропусков нет. Набор `chromium` не входил.
- С базой, прежняя основа, at=2026-12-15T18:34:52Z, вершина 4ed83a9e: файлов 64 из 256, тестов 2617 —
  прошло 2612, упали 5, все — Ctrl-C в `test_stack_oracle_observe.py`. Причина — запуск: pytest стоял
  в фоне скрипта, и SIGINT достался ему заглушённым. Те же тесты с передним запуском зелёные; код не
  менялся.
- После чтения риска, прежняя основа 5045e7c0, at=2026-12-16T08:57:08Z: стена выката 45, набор правил
  25, проверка выката 149, проба worker 20, стенд оракула 14 — все прошли. Десять новых случаев были
  красными на прежнем коде: правила для прежней сети, откат после отказа `systemctl enable` и после
  загрузки машины, `NFQUEUE` раньше стены.
- Сеть `data`, контейнеры на машине, докер 29.9.3, 2026-12-15: без `inhibit_ipv4` у моста есть адрес
  машины, и он отвечает; с опцией — нет, первый адрес сети у контейнера, соседи видны по имени.
- Полный набор судит CI запроса.

## Исполнение рисковых путей

- `deploy/`, шаг `wall`: настоящего iptables на машине нет. Набор, повтор, сбой посреди набора,
  перезапуск докера и снятие прогнаны против модели таблицы `filter` (`iptables_model.py`,
  `test_deploy_wall_rules.py`) at=2026-12-16T10:28:20Z. Настоящий iptables первым увидит джоба
  `stack` CI: стена стоит, а проба из worker без правил красная. На сервере — живой шаг A539.
- `docker-compose.yml`: сеть `out` со своей подсетью и без IPv6, `data` без адреса у моста — правила
  стека на настоящем файле (`test_stack_rules.py`, `test_stack_rules_egress.py`)
  at=2026-12-16T10:28:20Z; подъём стека — джоба `stack`.
- `backend/src/ai_geo_audit/worker/`: проба стены на старте — `test_worker_wall.py`
  at=2026-12-16T10:28:20Z, соединения подставные; в контейнере её зовёт джоба `stack`.

## Чтение риска

Третья проверяющая, 2026-12-16: «да» на `65866488`, прежняя основа. Вершины `718e8f3c` и `e4b88b77`
вернула: [М] 3, все закрыты тестом и правкой. Разницу общих
файлов после слияния с Ч4.7а2 и 6б-2 прочла на `b0db5b3c` — «да», находок нет: порядок уборки у стенда
и у шага один, таймер между подъёмом и уборкой тревоги не шлёт.

## Найдено и закрыто в поставке

- Сверка говорила «стоит» о правилах для сети, которой нет: `wall` ставит их для подсети файла
  сервера, а сеть меняет только `up`. Таймер сверяет и подсеть настоящей сети `out` (`moved`).
- Откат не снимал правил, если шаг сорвался на `systemctl enable`: `disable` незнакомого юнита
  отказывал раньше. Правила и запись снимаются при любом ответе, отказ — в конце.
- После загрузки машины снятие оставляло юнит загрузки `active`: `RemainAfterExit` держит его и после
  работы. Снятие останавливает оба юнита.
- `NFQUEUE` раньше стены считался безвредным: незнакомая цель теперь — разрешение.
- Проба на старте worker принимала первый адрес сети `data` за машину, а докер отдаёт его соседнему
  контейнеру: каждый старт давал бы ложную тревогу. Спрашиваются шлюз `out` и адрес метаданных.

## Известно

- Настоящих iptables и systemd поставка на машине не видела: таблица — модель `iptables_model.py`.
  Первой их увидит джоба `stack`, на сервере — живой шаг A539.
- Пакет с адреса worker в `data`, посланный через `out`, правила не видят; ответа он не получит (проба
  2026-12-15). Соединения так не открыть.
- Смена сетей у поднятого стека: compose пересоздаст их вместе с контейнерами, базу тоже. Вывод, не
  проба; стек на сервере ещё не поднят, в листе живого шага это первый абзац.

## Утверждения без номера примера

Без номера — 87 из 165. Дайджест привязывает к номеру утверждения из строк примеров; эти 87 стоят в
тех же тестах A537 и A538 вторым и следующими шагами или в тестах критериев спеки. Откуда ожидание,
по группам:

- **Набор правил — 18** (`test_deploy_wall_rules.py`: установка, повтор, сбой посреди набора,
  перезапуск докера, перезагрузка, юниты). К3, К4 и К6: список диапазонов и цепочек — из спеки,
  «целиком или ничего», «повтор без дублей», «переживают перезагрузку». Чужие правила ufw, fail2ban
  и докера в модели целы: К3, «набор ставится целиком или не меняется ничего». Переход — первым: иначе
  чужое разрешение раньше стены её отменяет.
- **Отказ до набора — 5** (там же). К7: исключение — одному внутреннему адресу, порт 53; К2:
  пересечение подсети — отказ. Значение в тексте отказа не печатается.
- **Снятие — 15** (там же). К9 «как снять» и три замечания чтения риска: сорвалось на юнитах, после
  загрузки машины, юнит не снялся — назван по имени. Чужие правила после снятия — те же, что до шага.
- **Примечание чужого правила — 1** (там же). Имя нашей цепочки в комментарии — не переход: снять
  чужое нельзя (К3).
- **Отказ `up` и разбор чужих правил — 5** (`test_deploy_wall.py`). К6 «нет — отказ „правил хоста
  нет“»; что считать дырой: разрешение с моста докера, неизвестная цель вроде `NFQUEUE` — чтение
  риска; что не считать — запрет и разрешение чужого интерфейса. Обе подсети негодны — названы обе (К2).
- **Таймер и тревога — 16** (там же). К6 «таймером хоста раз в 15 минут; нет стены — тревога»: одна
  на пропажу и одна на возврат, не дошла — повтор, правил не видно — тревога, докер молчит — строка, а
  не тревога; правила для другой сети — чтение риска; запись не разобрана — стены нет.
- **Юниты systemd — 6** (там же). К6: до докера, раз в 15 минут; `RequiredBy` нет — сбой стены не
  должен валить докер чужих стеков.
- **Проба из worker — 9** (`test_worker_wall.py`). К5 — адрес IPv6 — дыра; К6 — обычный
  `socket.connect`; маршрутов не видно — не «ок»; вне боя не спрашивают. Коды ответов — от настоящего
  ядра на петле, не подставные.
- **Стенд джобы `stack` — 10** (`test_stack_oracle_wall.py`). Проба без правил обязана быть красной,
  слова стенда равны словам пробы (сравниваются с модулем, а не с копией строки), не снятая стена
  названа при уборке.
- **Правила стека — 1** (`test_stack_rules_egress.py`): без worker судить нечего.
- **Браузер в выкате — 1** (`test_deploy_browser.py`): прежнее ожидание A1440; из вызовов systemctl
  отсеяны юниты стены, список браузера тот же.

Снятых и переименованных тестов нет.

## Ревью рисковых мест

- безопасность (`secret` — `put-secret`): стена не читает и не печатает секретов. Что может
  сломаться — ложное «стоит»: `faults` и `opens` судят текст `iptables-save`, и правило вида, которого
  нет в тестах, могло бы пройти. Незнакомая цель поэтому — отказ `up`, а не «безвредна».
- чужие правила на общем сервере: `batch` пишет одним `iptables-restore --noflush` свои цепочки
  `AIGEO-WORKER-IN` и `AIGEO-WORKER-FWD`; `DOCKER-USER` строкой `:имя` называется, только если её нет,
  иначе чужое было бы очищено. Пробы чтения риска — около шести тысяч случайных таблиц, чужое цело.
- транзакция БД (`commit`): базы поставка не касается; слово — строка `COMMIT` в наборе для
  `iptables-restore`. Она и держит «целиком или ничего»: набор без неё модель отвергает, сбой посреди
  набора таблицу не меняет (`test_a538_failure_inside_the_set_changes_nothing`).
- производительность (`json.loads`, `json.dumps`, `re.search`): риска нет, потому что `known` читает
  один свой файл `wall.json` раз на шаг и раз в 15 минут у таймера; прочее — в тестах.
- цепочка гейтов (`scripts/lint/`): тронут один снимок `file_length_baseline.txt`, строка
  `[exemption]` `deploy/deploy.py` 2946 → 2944 — вниз.
- отказ выката: `require` стоит в `checked_images` до образов. Без шага `wall` первый `up` откажет
  всегда — так задумано (К6), команда названа в отказе и в памятке.
- новый модуль: `worker_wall` (выкат), `wall` (проба worker), `stack_oracle_wall` (стенд) — разобраны
  выше; `iptables_model` и `wall_fakes` — тесты.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T10:41:05Z на `5a95211`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: третья на `b0db5b3`, после него — только бумаги сдачи.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

Вердикт кладёт ведущая: числа прогона с базой, чтение риска и условие — зелёная джоба `stack`.

## Assertion digest (ревью ожиданий, не кода)

База: `e6067414` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **165**, из них без ссылки на пример спеки:
**87**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert [argv for argv in asked if "ai-geo-audit-wall" not in argv[-1]] == SYSTEMCTL
A537	assert (code, lines["подсеть"]) == (0, ["ок"])
A537	assert (code, lines["подсеть"]) == (1, refused(f"{KEY} пересекается с {source}"))
A537	assert "203.0.113" not in server.out.getvalue()
A537	assert (code, lines["подсеть"]) == (1, refused(f"{KEY} пересекается с FRONT_SUBNET"))
A537	assert (code, lines["подсеть"]) == ((0, ["ок"]) if fits else (1, small))
A537	assert (code, lines["подсеть"]) == (1, refused(f"{KEY}: не подсеть IPv4 вида a.b.c.d/N"))
-	assert (code, lines["подсеть"]) == (1, refused(*both))
A538	assert code == 0
A538	assert "правила хоста: стоят" in log
A538	assert refusal(ready, *GOOD, machine=True) == NO_WALL.format(why)
-	assert up(ready, *GOOD)[0] == 0
-	assert refusal(ready, *GOOD, machine=True) == NO_WALL.format(why)
-	assert refusal(ready, *GOOD, machine=True) == NO_WALL.format(why)
-	assert refusal(ready, *GOOD, machine=True) == NO_WALL.format(why)
A538	assert watch(ready) == (0, "правила хоста: стоят\n", [])
A538	assert not ready.paths.deploy_dir.exists()
A538	assert (code, out, len(sent)) == (1, why, 1)
A538	assert sent[0].startswith("[ai-geo-audit] СБОЙ: правил хоста для worker нет")
A538	assert "deploy.py wall" in sent[0]
A538	assert watch(ready) == (1, why, [])
A538	assert (code, out, len(sent)) == (0, "правила хоста: стоят\n", 1)
A538	assert sent[0].startswith("[ai-geo-audit] ВОССТАНОВЛЕНО: правила хоста для worker")
A538	assert watch(ready) == (0, "правила хоста: стоят\n", [])
-	assert (code, len(sent)) == (1, 1)
-	assert out.endswith("тревога не доставлена — нет ответа за 10 с\n")
-	assert len(watch(ready)[2]) == 1
-	assert watch(ready)[2] == []
-	assert (code, len(sent)) == (1, 1)
-	assert out == "правил хоста нет: правила хоста не прочитаны: iptables-save, код 4\n"
-	assert watch(ready) == (0, "правила хоста: стоят\n", [])
A538	assert watch(ready) == (0, "правила хоста: стоят\n", [])
A538	assert tool.main(["wall"], ready) == 0
A538	assert (code, out, len(sent)) == (1, MOVED, 1)
A538	assert sent[0].startswith("[ai-geo-audit] СБОЙ: правила хоста стоят не для той сети")
A538	assert "deploy.py up" in sent[0]
A538	assert watch(ready) == (1, MOVED, [])
A538	assert (code, out, len(sent)) == (0, "правила хоста: стоят\n", 1)
A538	assert sent[0].startswith("[ai-geo-audit] ВОССТАНОВЛЕНО")
-	assert watch(ready) == silent
-	assert watch(ready)[:2] == (1, MOVED)
-	assert watch(ready) == silent
-	assert watch(ready) == (1, MOVED, [])
-	assert watch(ready)[0] == 1
-	assert tool.main(["wall", "--off"], ready) == 0
-	assert tool.main(["wall"], ready) == 0
-	assert watch(ready) == (0, "правила хоста: стоят\n", [])
-	assert watch(ready)[:2] == (1, "правил хоста нет: запись стены wall.json не разобрана\n")
-	assert set(units) == {model.BOOT, "ai-geo-audit-wall-check.service", model.TIMER}
-	assert f"{run}wall --boot\n" in units[model.BOOT]
-	assert "\nBefore=docker.service\n" in units[model.BOOT]
-	assert "\nRequiredBy=" not in units[model.BOOT]  # сбой стены не валит докер чужих стеков
-	assert f"{run}wall-check\n" in units["ai-geo-audit-wall-check.service"]
-	assert "\nOnCalendar=*:0/15\n" in units[model.TIMER]
-	assert chains[IN] == [*extra, *model.MACHINE]
-	assert chains[FWD] == [*extra, *model.RANGES]
-	assert chains["INPUT"] == [model.TO_MACHINE, *model.FOREIGN["INPUT"]]
-	assert chains["DOCKER-USER"] == [model.TO_RANGES, *model.FOREIGN["DOCKER-USER"]]
-	assert {name: chains[name] for name in rest} == rest
A538	assert wall(ctx) == (0, "итог: ок")
A538	assert len(ctx.runner.host.batches) == 1
A538	assert not re.search(r"^-A AIGEO\S+ .*-p ", ctx.runner.host.batches[0], re.MULTILINE)
A538	assert wall(ctx)[0] == 0
A538	assert wall(ctx) == (0, "итог: ок")
A538	assert json.dumps(ctx.runner.host.chains) == once
-	assert wall(ctx)[0] == 0
-	assert wall(ctx) == (0, "итог: ок")
-	assert host.chains["INPUT"][0] == model.TO_MACHINE
-	assert host.chains["DOCKER-USER"] == [model.TO_RANGES, *model.FOREIGN["DOCKER-USER"]]
A538	assert wall(ctx) == (1, why)
A538	assert json.dumps(ctx.runner.host.chains) == before
A538	assert not (ctx.paths.etc / "wall.json").exists()
A538	assert ctx.runner.host.enabled == set()
A538	assert wall(ctx)[0] == 0
A538	assert wall(ctx)[0] == 0
A538	assert wall(ctx, "--boot") == (0, "итог: ок")
A538	assert host.chains["INPUT"] == [model.TO_MACHINE, "-j ufw-before-input"]
A538	assert host.chains["DOCKER-USER"] == [model.TO_RANGES]
A538	assert host.chains["FORWARD"][0] == "-j DOCKER-USER"
A538	assert host.chains["DOCKER-USER"] == [model.TO_RANGES]
-	assert wall(ctx, "--boot") == (1, why)
-	assert ctx.runner.host.batches == []
A538	assert wall(ctx)[0] == 0
A538	assert host.enabled == {model.BOOT, model.CHECK, model.TIMER}
A538	assert host.active == {model.TIMER}
A538	assert all(arg.startswith(folder) for argv in units for arg in argv if "/" in arg)
A538	assert wall(ctx, "--boot")[0] == 0
A538	assert [argv for argv, _env in ctx.runner.calls if argv[0] == "systemctl"] == []
A538	assert wall(ctx, "--resolvers", RESOLVER) == (0, "итог: ок")
A538	assert wall(ctx)[0] == 0
A538	assert wall(ctx, "--resolvers", "")[0] == 0
-	assert wall(ctx, "--resolvers", given) == (1, f"итог: отказ — {why}")
-	assert ctx.runner.host.batches == []
-	assert given not in ctx.out.getvalue()
-	assert wall(ctx) == (1, why)
-	assert ctx.runner.host.batches == []
-	assert wall(ctx)[0] == 0
-	assert wall(ctx, "--off") == (0, "итог: ок")
-	assert ctx.runner.host.chains == model.FOREIGN
-	assert (ctx.runner.host.enabled, ctx.runner.host.active) == (set(), set())
-	assert not (ctx.paths.etc / "wall.json").exists()
-	assert wall(ctx, "--off") == (0, "итог: ок")
-	assert wall(ctx)[0] == 0
-	assert wall(ctx, "--boot")[0] == 0
-	assert ctx.runner.host.active == {model.BOOT, model.TIMER}
-	assert wall(ctx, "--off") == (0, "итог: ок")
-	assert (ctx.runner.host.enabled, ctx.runner.host.active) == (set(), set())
-	assert wall(ctx) == (1, why)
-	assert wall(ctx, "--off") == (0, "итог: ок")
-	assert ctx.runner.host.chains == model.FOREIGN
-	assert (ctx.runner.host.enabled, ctx.runner.host.active) == (set(), set())
-	assert not (ctx.paths.etc / "wall.json").exists()
-	assert wall(ctx)[0] == 0
-	assert wall(ctx, "--off") == (1, f"итог: отказ — {why}")
-	assert ctx.runner.host.chains == model.FOREIGN
-	assert ctx.runner.host.enabled == {unit}
-	assert not (ctx.paths.etc / "wall.json").exists()
-	assert wall(ctx)[0] == 0
-	assert ctx.runner.host.chains["INPUT"][-1] == note
-	assert argv[:2] == ("docker", "exec") and argv[3:] == PROBE and limit <= 60
A538	assert host.calls == [("wall",), ("wall",)]
-	assert host.calls == [("wall",)]
A538	assert wall.wall_holds(BARE) == wall_fakes.HELD
A538	assert host.calls == [("probe", BARE), ("probe", "ai-geo-audit-worker-1"), ("wall-check",)]
-	assert wall.wall_holds() == "стена хоста стоит"
-	assert host.calls == [("probe", "ai-geo-audit-worker-1"), ("wall-check",)]
A538	assert host.calls == [("probe", BARE)]
-	assert str(caught.value) == f"стена хоста: код {seen[0]} — {seen[1].strip()}"
-	assert wall.wall_dropped() == []
-	assert wall.wall_dropped() == ["стена хоста"]
-	assert host.calls == [("wall", "--off")] * 2
-	assert (wall.STANDS, wall.HOLE) == (worker_wall.STANDS, worker_wall.HOLE)
-	assert wall.PROBE == PROBE == ("python", "-m", worker_wall.__name__)
A538	assert spots["put-secret"] < at["wall_raised"] < ups[0] < at["wall_holds"] < ups[1]
A538	assert "wall_dropped" not in at
A538	assert [call for call in machine.calls if call[:2] == ("wall", "wall_holds")] == [
A538	assert down < dropped < clean
A537	assert sr.check(config) == [sr.Violation("internal", "worker", None, why)]
-	assert sr.check(config) == []
A538	assert wall.machine_addresses(ROUTES + again) == [OUT]
-	assert wall.machine_addresses(table) == []
A538	assert found({OUT: WALL, META: WALL}, inet6=LOOPBACK6) == []
A538	assert found({OUT: answer, META: WALL}) == [f"адрес машины — {said}"]
A538	assert found({OUT: WALL, META: answer}) == [f"адрес метаданных — {said}"]
-	assert found({META: WALL}, routes="") == ["адрес машины не узнан: маршруты не прочитаны"]
-	assert found(answers, inet6=LOOPBACK6 + LOCAL6) == ["у worker есть адрес IPv6"]
-	assert wall.dial("127.0.0.1", port) == 0
-	assert wall.dial("127.0.0.1", port) == errno.ECONNREFUSED
-	assert wall.dial("127.0.0.1", port) is None
-	assert seen == [wall.DIAL_SECONDS]
A538	assert sorted(probe.asked) == sorted([OUT, META])
A538	assert probe.told == []
A538	assert [record.message for record in caplog.records] == ["воркер: стена хоста стоит"]
A538	assert (level, title) == ("СБОЙ", "правил хоста для worker нет")
A538	assert lines == [f"адрес машины — {said}", f"адрес метаданных — {said}"]
A538	assert "deploy.py wall" in str(todo)
A538	assert [record.levelname for record in caplog.records] == ["ERROR"]
A538	assert not any(host in caplog.text for host in (OUT, META))
-	assert lines == ["адрес машины не узнан: маршруты не прочитаны"]
-	assert (probe.asked, probe.told) == ([], [])
A538	assert seen == ["очередь", "стена", "воркер"]
A539	assert wall.main() == 0
A539	assert capsys.readouterr().out == "стена хоста стоит: адресов 2\n"
A539	assert wall.main() == 1
A539	assert capsys.readouterr().out.splitlines() == [
```

Примеры спеки (`delivery/active/spec.md`): A537 A538 A539.

Привязаны к примерам: **A537 A538 A539**. Остальные 87 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 87

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base e6067414 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 37 code (+8 outside breakers §3.4) / +2263/-128 (net +2135) |
| commits | 21 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 (handoff not declared yet) |
| harness_hardened | yes — backend/tests/iptables_model.py (новый оракул), backend/tests/test_deploy_wall.py (новый оракул), backend/tests/test_deploy_wall_rules.py (новый оракул), backend/tests/test_stack_oracle_wall.py (новый оракул) |
| implement_retries | n/a — журнал сессии implement не сохранён; по коммитам правки `fix`: адрес машины для пробы, сверка с настоящей сетью и снятие, юнит загрузки |
| verify_fails_before_green | 3 — чтение риска на `718e8f3c` ([М] 2) и на `e4b88b77` ([М] 1); прогон с базой 2026-12-15T18:34:52Z — пять красных Ctrl-C от фонового запуска; CI ветки до сдачи не шёл |
| est_token_or_cost | n/a — расход сессии поставка не считает |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Убрано исполнителем

- снято: контейнеры и сети проб, черновики переносов, сценарии коротких прогонов;
- после слияния: рабочая копия с веткой, временные ссылки, бандлы прежних вершин.
