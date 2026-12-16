# Verify report — Ч4.8б «Ключ, запись, шаг и этап по выборке»

**Date:** 2026-12-15
**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T16:38:50Z)
<!-- Дайджест `3f2ba8895e14` на `73aeebf`: 161 утверждение, из них 20 без примера спеки. На основе `2fc6e6a`
     утверждения те же: в дайджесте сменилась только строка базы. -->

**Commit:**
- Вершина verify — этот отчёт; основа — `2fc6e6a`, ночная цепочка 2026-12-15 (6б, Ч3.11, Ч5.5а, Ч5.5б,
  Ч5.2а1). Переносы с `df0328d` на `5a02734` и на `739574b` — без конфликтов; после первого — две правки
  без нового поведения: README — ключ PageSpeed в перечне секретов worker, который завела основа; тест
  A1062 — своим файлом `test_stack_rules_speed.py`, вместе с основой `test_stack_rules.py` выходил за
  предел длины.
- Перенос на `2fc6e6a` — руками три файла: `docker-compose.yml`, `scripts/deploy_check_live.py`,
  `scripts/deploy_live.py`. Ч5.5б добавила в те же места `AUDIT_PROFILE_HOSTS` — стоят обе строки.
  Ревизия — `0023`, после `0022` Ч5.6б; пробы цепочки и `dbtools.HEAD` сдвинуты на номер.
- `3909ecd` — открытие; `4b1d960` — красный: тесты, ревизия `0021`, модель и заготовки двух модулей;
  `22935ba` — код.
- Договор этапа Ч3.5а: спека v0.2.18 — `c1f1082`, красный — `7ec1b98`, код — `25add46`.
- Номера коммитов здесь — до переноса на `739574b`. В «Прогонах» и чтениях — те, на которых шло дело:
  `1c9a66c` — это `22935ba`, `4314c59` — `7ec1b98`, `73aeebf` — `25add46`.
- Мера гейта — 49 файлов, net_loc 2383 (+2468/−85); предел 6000 и 60.

Класс M · П. Состав — `speed/store.py` (ключ, стратегии, строка, закрытие), `speed/stage.py` (этап по
выборке), таблица `audit_speed` и колонка `audits.speed_strategies`, вид шага `speed`,
необязательный секрет worker в compose и правилах стека, замена негодных знаков в разборе ответа —
A1062–A1074, A23. Новых зависимостей нет.

## Прогоны

- Красное — архив `aef9110`, свои Postgres и Redis, шестнадцать файлов: упал 231 случай из 924, каждый
  на своём ожидании или на заготовке. Это прежняя нарезка того же кода: в ней тесты договора этапа
  лежали в первом красном коммите.
- Красное договора этапа — архив `4314c59`, `test_speed_stage.py`: 8 из 43 — пауза посреди запроса,
  закрытая попытка, открытая попытка старше и моложе срока, её ответ, ожидание остатка и два закрытия
  остатка без нового аргумента. Отмена посреди запроса зелёная и до правки: прежняя сверка её держала.
- Зелёное — вершина `0d8d2de` на основе `5a02734`, свои Postgres и Redis, сорок файлов: дважды подряд
  1580 из 1580, пропусков 0 (280 и 286 с). Сорок первый, `test_stack_rules_speed.py`, базы не берёт и
  зелёный отдельно.
- На основе `2fc6e6a` с базой не гонялось ничего: код `speed/` тот же байт в байт, номер ревизии и
  соседи новые. Судья — CI запроса.
- Стражи исполнения: утечек 0, сбоев стража 0, соединений пула взято 1186, не вернулось 0.
- Весь набор backend местно не гонялся: его гоняет CI запроса (правило новой приёмки).

## Проверки

- Хуки по диапазону `5a02734..0d8d2de`: pre-commit — Passed (26), прочие пропущены по типам
  файлов; pre-push — Passed, мёртвый код — в копии с установленным фронтом; гейт поставки прогнан отдельно, с верной базой.
- Гейт поставки с базой `2fc6e6a` — 0 ошибок; предупреждения: подпись необратимого — окно владельца,
  список уроков по затронутым путям.
- Доктор контура на `0d8d2de` окружением джобы `gates` — DEAD 0 (AUTO 42, WEAK 16, ABSENT 0, TOOL 3, SKIP 15).
- Скан A23 по диффу и сообщениям коммитов — сверх строк автора 0.
- Копипаст-гейт судит бинарём `jscpd` соседней копии с тем же `package-lock.json`: своего
  `node_modules` у рабочей копии нет, фронт поставка не трогает.

## Ревью рисковых мест

Чтение риска — третья проверяющая, 2026-12-15, вершина `06bd1fe` от `20a5f6e`: «нет» с одной правкой,
правка внесена. Договор этапа Ч3.5а появился в основе позже; его разница `1c9a66c..73aeebf`
прочитана отдельно: «да» на `73aeebf`, 2026-12-15, находок нет. Проверяющая перебрала 13 824 случая
настоящих `stage.py` и `close_speed` над подставными базой, часами и Google: «кончен» без строки,
вторая открытая попытка, лишний запрос и закрытие раньше срока не встретились; семь порч правки
перебор поймал.

Два замечания проверяющей слияния не держат, они — для Ч4.5, подключения этапа к `STAGES`:
- `speed/stage.py` берёт `ANSWER_MARGIN_SECONDS` из `worker/stages.py`: список этапов, заполненный
  импортом прямо в `worker/stages.py`, замкнёт круг импортов, и воркер не поднимется. Списку нужен
  свой модуль либо запасу — место в `queue/contract.py`.
- «Ключ отклонён» и «суточная квота», пришедшие после паузы, дают итог «стоп», а не «отпущен»: паузу
  по «стоп» ставить только под `hold`; тревога на одну причину может прийти дважды.

**Найдено и поправлено.** Этап не спрашивал, просили ли воркер остановиться: цикл `_measured` шёл до
конца выборки и после SIGTERM. На выкате процесс убили бы посреди этапа, а аудит остался бы «в
работе» за мёртвой задачей. Теперь у `measure_sample` обязательный аргумент `stopping`: `_go_on` — перед
каждым запросом, `_rest` — всю паузу между проходами частями по `PAUSE_PART`. Тесты —
`test_a1073_worker_stop_during_a_request_keeps_its_answer`,
`test_a1073_worker_stop_does_not_wait_for_the_pause`, `test_worker_stop_after_the_last_page_is_the_end`.

Классы риска:
- **Безопасность, ключ.** `psi_key` — настройки, затем окружение; испорченный ключ настроек
  окружением не подменяется; пусто и `CHANGE_ME` — не ключ. `PsiKey` значения в `repr` не несёт, в строке
  замера — отпечаток и источник. `key_problem` отказывает до захвата попытки и знаков ключа не
  называет.
- **Безопасность, секрет в стеке.** `startup_checks.optional`, `stack_rules._secret_form` и
  `_foreign_secret`: ровно `${PAGESPEED_API_KEY:-}` и только у worker; литерал, умолчание, чужое имя и
  чужой сервис — красные. Обязательные секреты правило не ослабило.
- **Интеграция, вызовы наружу.** Запросов не больше «страницы × стратегии × `PSI_ATTEMPTS`»: попытки
  считает база (`next_attempt`). Отказ ключа и суточная квота — стоп (`STOPS`), две негодные формы
  подряд — закрытие остатка. Платных вызовов нет.
- **Безопасность, чужие адреса.** `_page`: Google получает только адреса домена аудита. Проба
  проверяющей на 16 адресах — чужой хост, поддомен, порт, имя с паролем, суррогат, перевод строки:
  отказ.
- **Безопасность, ответ Google.** `_scrub` и `_fit` проходят все строки и имена до разбора; NUL и
  суррогат — «�», ключ — метка. Пробы проверяющей: пустое тело, `1e400`, `NaN`, число в 5000 знаков,
  вложенность 200 000 — значение с причиной, исключений нет.
- **Транзакция БД.** Запрос — вне транзакции. Захват и строки без запроса `_writing` начинает сверкой
  `hold`; ответ начатого запроса `_close` пишет под `hold_answer` — строка и закрытие шага одной
  фиксацией, закрытая раньше попытка откатывает и строку. В одной транзакции обе сверки не
  встречаются: `FOR SHARE` до `FOR NO KEY UPDATE` не поднимается.
- **Ожидание.** `_close_rest` ждёт только попытку «в работе», взгляд раз в 5 с; её закрывает ответ или
  срок `PSI_SECONDS` и 10 с по часам базы, остановка воркера ожидание кончает.
- **Миграция.** `0023`: таблица, колонка стратегий, вид шага; откат удаляет замеры и шаги `speed`.
  Номер займёт и другая ветка: сдвигает та, что сливается второй.
- **Производительность** (`stage._missing`, `_close_rest`, `psi_parse._scrub`). Замеры идут по одному,
  на замер — две короткие транзакции; `_missing` читает путь и стратегию строк одного аудита, копий
  ответа не берёт. Разбор держит в памяти одно тело за раз; худшее тело у потолка — в «Чего защита не
  ловит» спеки.
- **Тревога.** `_alarm`: номер аудита, вид, причина из постоянных слов, счёт; домена, адреса и ключа
  нет.

К Ч4.5, слияния не держит: предел шага 60 с против срока запроса 120 с; негодный ключ настроек —
исключением, словами скажет Ч4.5; потолок тела ответа PageSpeed — свой, по размеру живого ответа, до
подключения этапа к списку исполнителя: сейчас он общий с обходом, 10 МиБ.

## Исполнение рисковых путей

at=2026-12-15

- `backend/migrations/versions/0023_audit_speed.py` — вверх, вниз и снова вверх на базе теста
  (A1068); сверка модели с базой — A16, A236 и `alembic check` в тестах цепочки.
- `docker-compose.yml` — правила стека над настоящим файлом (A1062); подъём с worker без ключа — джоба
  `stack` запроса.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 2fc6e6a; ручные поля — на handoff -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 49 code (+8 outside breakers §3.4) / +2468/-85 (net +2383) |
| commits | 15 до коммита сдачи |
| time_to_accepted_spec | n/a по скрипту — ветка перенесена; спеку v0.2.14 владелец подписал 2026-12-14, v0.2.18 — ведущая 2026-12-15T16:29:25Z |
| rework_after_done | 0 (handoff not declared yet) |
| harness_hardened | yes — backend/tests/speed_sample.py, test_speed_key.py, test_speed_models.py, test_speed_stage.py, test_speed_store.py, test_stack_rules_speed.py (новые оракулы) |
| implement_retries | n/a — красные оракулы до verify по журналу не считались; правка по чтению — строкой ниже |
| verify_fails_before_green | 1 — «нет» третьей проверяющей 2026-12-15: этап не спрашивал об остановке воркера. Прогоны CI — в описании запроса |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Контейнеры прогонов сняты вместе с томами 2026-12-15; строка `psi_parse.py::analyzed_at` снята из
`scripts/lint/dead-code-allowed.json`: поле читает `write_speed`. После слияния уйдут ветки-запасы и
копия переноса.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T08:42:30Z на `6934508`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: третья на `5cf2177`.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

## Assertion digest (ревью ожиданий, не кода)

База: `2fc6e6a` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **161**, из них без ссылки на пример спеки:
**20**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A1062	assert found == {"worker": f"${{{name}:-}}"}
-	assert written.state.fingerprint is not None
A1062	assert (key.value, key.source, key.fingerprint) == (K1, "settings", fingerprint)
A1062	assert K1 not in repr(key)
A1062	assert redact(f"a {environment} b") == (f"a {MASK} b" if environment else "a  b")
A1062	assert (key.value, key.source) == (K2, "env")
A1062	assert (K2 in repr(key), redact(K2)) == (False, MASK)
A1062	assert key.fingerprint == await saved(session, K2)
A1062	assert missing.value.args == (NO_KEY,)
A1068	assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
A1068	assert (head, "audit_speed" in made, "audit_speed" in made_again) == (dbtools.HEAD, True, True)
A1068	assert (column, old) == ([("ARRAY", "YES")], [(None,)])
A1068	assert key == [("FOREIGN KEY (audit_id) REFERENCES audits(id) ON DELETE RESTRICT",)]
A1068	assert ("audit_speed" in left, gone, kinds) == (False, [], [("page",)])
A1068	assert refused == "ck_audit_steps_kind"
-	assert tuple(SpeedStrategy) == STRATEGIES
A1068	assert await refused_by(*BASE, audit, ("audit_speed", SPEED | changes)) == constraint
A1068	assert await refused_by(*BASE, audit, ("audit_speed", row)) == "ck_audit_speed_outcome"
A1068	assert await refused_by(*BASE, audit, *lines) == constraint
A1068	assert await refused_by(*BASE, ("audits", row)) == constraint
-	assert longest + len(":") + MAX_PATH_BYTES == 2048
-	assert (read.outcome, read.final_url) == ("measured", f"{PAGE}\ufffd")
-	assert read.lab is not None and read.lab.lcp == Metric(None, "Lighthouse: a\ufffdb")
-	assert read.page is not None and read.page.url == f"{PAGE}\ufffd"
-	assert read.copy is not None
-	assert (kept["lighthouseResult"]["x\ufffd"], sign in json.dumps(kept, ensure_ascii=False)) == (
-	assert bare(await measured()) == failed(Kind.API, "a\ufffdb ключ", retry=False)
-	assert bare(await measured()) == failed(Kind.API, "gone\ufffdnow", retry=False)
-	assert STOPS == {
A1069	assert (str(refusal.value).startswith(words), kept, bench.asked()) == (True, 1, [])
A1069	assert (await steps(10), await fetch("SELECT speed_strategies FROM audits")) == ([], [(None,)])
A1069	assert (first, again, bench.asked(), bench.pauses) == (DONE, DONE, order, [])
A1069	assert [f"{row[1]}:{row[0]}" for row in made] == order
A1069	assert ({row[2] for row in made}, await rows(10)) == ({"measured"}, made)
A1069	assert await steps(10) == [(target, 1, "done", "") for target in order]
A1070	assert (await bench.run(), bench.asked()) == (DONE, [])
A1070	assert await rows(10) == unasked("key_missing", NO_KEY, "/a", "/b", "/c")
A1070	assert [step[1:3] for step in await steps(10)] == [(1, "done")] * 3
A1070	assert (stops(caplog), bench.alarms()) == ([], [])
A1070	assert await bench.run(listed("/a", "/b", "/c", "/d")) == DONE
A1070	assert [(row[0], row[2], row[3]) for row in found] == [
A1070	assert found[0][4].startswith(f"не измерена: {FORM_WORDS}: lighthouseResult; пришло: ")
A1070	assert (len(bench.google.requests), bench.alarms()) == (4, [])
A1070	assert (await bench.run(), len(bench.google.requests)) == (DONE, 2)
A1070	assert [row[3] for row in found] == ["form"] * 3
A1070	assert found[2:] == unasked("form", FORM_WORDS, "/c")
A1070	assert stops(caplog) == [("ERROR", 10, "form", FORM_WORDS, 1)]
A1070	assert alarm.startswith("[ai-geo-audit · dev] СБОЙ: замер скорости остановлен\n")
A1070	assert "Что делать: поправить разбор ответа PageSpeed" in alarm
A1071	assert end == StageEnd("stopped", f"стоп: {reason}", kind, reason, 2)
A1071	assert (await rows(10), bench.asked()) == (measured("/a"), ["mobile:/a", "mobile:/b"])
A1071	assert await steps(10) == [("mobile:/a", 1, "done", ""), ("mobile:/b", 1, "failed", reason)]
A1071	assert stops(caplog) == [("ERROR", 10, kind, reason, 2)]
A1071	assert alarm.startswith(f"[ai-geo-audit · dev] {level}: замер скорости остановлен\n")
A1071	assert f"\n{line}\n" in alarm
A1071	assert f"Что делать: {todo}" in alarm
A1071	assert (K in alarm, DOMAIN in alarm) == (False, False)
A1071	assert await bench.run() == DONE
A1071	assert (bench.asked()[2:], await rows(10)) == (
A1071	assert (await bench.close(end.reason), await bench.run()) == (DONE, DONE)
A1071	assert await rows(10) == measured("/a") + unasked("quota_day", DAY_WORDS, "/b", "/c")
A1071	assert [step[:3] for step in await steps(10)] == [
A1071	assert len(bench.google.requests) == 2
A1071	assert await bench.close(DAY_WORDS, OTHER_JOB) == StageEnd(
A1071	assert (await rows(10), await steps(10)) == before
A1071	assert (end.state, end.left, await rows(10)) == ("stopped", 1, [*measured("/a"), failed])
A1071	assert await steps(10) == [(f"mobile:{path}", 1, "done", "") for path in ("/a", "/b")]
A1071	assert (await bench.run(), bench.asked()[2:]) == (DONE, ["mobile:/c"])
A1071	assert await bench.run() == StageEnd("stopped", f"стоп: {KEY_WORDS}", "key", KEY_WORDS, 3)
A1071	assert (bench.asked(), await rows(10)) == (["mobile:/a"], [])
A1071	assert await steps(10) == [("mobile:/a", 1, "failed", KEY_WORDS)]
A1072	assert await bench.run() == DONE
A1072	assert await rows(10) == measured("/a", "/c", "/b")
A1072	assert bench.pauses == [(60, 3), (60, 4)]
A1072	assert bench.asked() == [f"mobile:{path}" for path in ("/a", "/b", "/c", "/b", "/b")]
A1072	assert [step[1:] for step in await steps(10) if step[0] == "mobile:/b"] == [
A1072	assert await bench.run() == DONE
A1072	assert (await rows(10))[-1] == ("/b", "mobile", "failed", "quota", ended, "env")
A1072	assert (len(bench.google.requests), len(bench.pauses)) == (5, 2)
A1073	assert await rows(10) == measured("/a", "/b")
A1073	assert (await bench.run(), bench.asked()[2:]) == (DONE, ["mobile:/c"])
A1073	assert await rows(10) == measured("/a", "/b", "/c")
A1073	assert (await bench.run(), await rows(10)) == (DONE, measured("/a", "/b", "/c"))
A1073	assert [step[1:3] for step in await steps(10)][:2] == [(1, "failed"), (2, "done")]
A1073	assert (await bench.run(), await rows(10)) == (DONE, measured("/a", "/b", "/c"))
A1073	assert (await steps(10))[:2] == [
A1073	assert bench.pauses == []
A1073	assert (await bench.run(), await rows(10)) == (DONE, measured("/b", "/c", "/a"))
A1073	assert (bench.asked(), bench.pauses) == (["mobile:/b", "mobile:/c", "mobile:/a"], [(60, 2)])
A1073	assert (await bench.run(listed("/a")), bench.asked()) == (DONE, [])
A1073	assert (await bench.close(DAY_WORDS), bench.pauses) == (HALTED, [])
A1073	assert await rows(10) == unasked("quota_day", DAY_WORDS, "/b", "/c")
A1073	assert (await bench.close(DAY_WORDS), bench.pauses) == (DONE, [(10, 0)])
A1073	assert await rows(10) == unasked("quota_day", DAY_WORDS, "/b", "/c", "/a")
A1073	assert bench.asked() == []
-	assert await bench.run() == DONE
-	assert await rows(10) == unasked("network", lost, "/a") + measured("/b", "/c")
-	assert bench.asked() == ["mobile:/b", "mobile:/c"]
A1073	assert await bench.run() == StageEnd("released", f"отпущен: {PAUSED}", reason=PAUSED)
A1073	assert (bench.asked(), await rows(10)) == (["mobile:/a"], measured("/a"))
A1073	assert await steps(10) == [("mobile:/a", 1, "done", "")]
A1073	assert await bench.run(job=OTHER_JOB) == StageEnd("released", f"отпущен: {words}", reason=words)
A1073	assert (bench.asked(), await steps(10)) == ([], [])
A1073	assert await fetch("SELECT speed_strategies FROM audits") == [(None,)]
A1073	assert (await bench.run()).words == f"отпущен: {PAUSED}"
A1073	assert (bench.asked(), await rows(10)) == (["mobile:/a", "mobile:/b"], measured("/a", "/b"))
A1073	assert await steps(10) == [("mobile:/a", 1, "done", ""), ("mobile:/b", 1, "done", "")]
A1073	assert (await bench.run(), bench.asked()[2:]) == (DONE, ["mobile:/c"])
A1073	assert (await bench.run()).words == "отпущен: аудит № 10 сейчас «отменён»"
A1073	assert (bench.asked(), await rows(10)) == (["mobile:/a", "mobile:/b"], measured("/a"))
A1073	assert await steps(10) == [("mobile:/a", 1, "done", ""), ("mobile:/b", 1, "running", "")]
A1073	assert (end.state, end.reason[-32:]) == ("released", "уже «не удался» — не перезаписан")
A1073	assert (bench.asked(), await rows(10)) == (["mobile:/a", "mobile:/b"], measured("/a"))
A1073	assert (await bench.run(), bench.asked()) == (HALTED, ["mobile:/a", "mobile:/b"])
A1073	assert (await rows(10), len(await steps(10))) == (measured("/a", "/b"), 2)
A1073	assert (await bench.run(), bench.asked()[2:]) == (DONE, ["mobile:/c"])
A1073	assert (await bench.run(listed("/a")), bench.pauses) == (HALTED, [(5, 1)])
A1073	assert (await rows(10), await steps(10)) == ([], [("mobile:/a", 1, "failed", MINUTE_WORDS)])
-	assert (await bench.run(listed("/a")), await rows(10)) == (DONE, measured("/a"))
A1074	assert await asyncio.wait_for(running, timeout=15) == DONE
A1074	assert during == ([(0,)], [], [("mobile:/a", 1, "running", "")])
A1074	assert (await rows(10), await steps(10)) == (measured("/a"), [("mobile:/a", 1, "done", "")])
A1074	assert (await rows(10), await steps(10)) == ([], [("mobile:/a", 1, "running", "")])
A1074	assert await bench.run(listed(*paths)) == DONE
A1074	assert (len(bench.google.requests), await rows(10)) == (asked, measured(*paths[:asked]) + late)
-	assert (await bench.run(listed("/a")), bench.pauses) == (DONE, [])
-	assert await rows(10) == unasked("deadline", "этап скорости дольше 60 с", "/a")
-	assert (await steps(10), bench.asked()) == ([], [])
-	assert "speed label" not in str(refusal.value) + caplog.text
A1063	assert (first, second) == ((70, "measured", True), (70, "measured", False))
A1063	assert (made, copy, K in raw) == (now, COPY, False)
A1063	assert row["lab"]["lcp"] == {"value": 2400, "note": ""}
A1063	assert {name: row["page"][name] for name in crux} == crux
A1063	assert {
A1063	assert await rows(10) == [("/", "mobile", "measured", None, None, "settings")]
A1063	assert (waiters, stored.written) == (1, not commits)
A1063	assert [row[2] for row in await rows(10)] == ["measured" if commits else "failed"]
A1063	assert (await session.execute(text("SELECT 1"))).scalar_one() == 1
A1064	assert (done.status, done.written) == ("done", True)
A1064	assert (second.state, second.result) == ("done", {"speed": 70, "outcome": "measured"})
A1064	assert len(await rows(10)) == 1
A1065	assert (await rows(10), await steps(10)) == (
A1065	assert [row[2] for row in await rows(10)] == ["measured"]
A1065	assert [step[1:3] for step in await steps(10)] == [(1, "failed"), (2, "done")]
A1065	assert await rows(10) == [("/", "mobile", "failed", read.kind, read.reason, "settings")]
A1065	assert await steps(10) == [("mobile:/", 1, "done", "")]
A1066	assert await rows(10) == [("/", "mobile", "failed", read.kind, read.reason, "settings")]
A1066	assert (await again(committed)).state == "done"
A1066	assert await rows(10) == []
A1066	assert await steps(10) == [("mobile:/", 1, "failed", "ключ PageSpeed не принят Google")]
-	assert await fetch("SELECT key_source, key_fingerprint, copy, lab FROM audit_speed") == [
A1067	assert plan == [["mobile"], ["mobile"], ["mobile", "desktop"]]
A1067	assert await fetch("SELECT id, speed_strategies FROM audits ORDER BY id") == [
A1067	assert (waiters, got) == (1, expected)
A1067	assert await fetch("SELECT speed_strategies FROM audits") == [(expected,)]
A1068	assert found == [
A1068	assert await in_one(committed, lambda s: speed_rows(s, 12, "mobile")) == []
A1062	assert found(config) == expected
A1062	assert prod(monkeypatch, "worker", **full_env(master_key) | given) == []
A1062	assert {process: listed for process, listed in may.items() if listed} == {"worker": {name}}
A1062	assert all(name not in sc.required(process) for process in may)
```

Примеры спеки (`delivery/active/spec.md`): A1050 A1051 A1052 A1053 A1054 A1055 A1056 A1057 A1058 A1059 A1060 A1061 A1062 A1063 A1064 A1065 A1066 A1067 A1068 A1069 A1070 A1071 A1072 A1073 A1074.

Привязаны к примерам: **A1062 A1063 A1064 A1065 A1066 A1067 A1068 A1069 A1070 A1071 A1072 A1073 A1074**. Остальные 20 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 20
