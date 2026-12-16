# Verify report — Ч4.7а3 «Публикация образа browser»

**Date:** 2026-12-15

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части. Чтение риска — третья проверяющая.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T17:54:02Z)

Дайджест ниже: 65 утверждений, 18 без номера примера.

18 утверждений без номера:
- пять — правки службы из Ч4.7а2: предел числом, одна запись предела у worker и у службы,
  предупреждение о чужом пире и строка отладки пробы здоровья;
- четыре — прежние тесты A180 с новым хвостом красного «до сбоя отправлено: …; дайджесты не
  объявлены» (A1916);
- три — обвязка примеров: метка `stand` объявлена (A1918), предел тестов Chromium известен (A1913),
  образ browser — в уборке репетиции и в её входе (A1917);
- шесть — контракт CI: файлы с меткой, снятой набором, — ровно файлы команды её шага
  (`test_ci_marks.py`).

## Красное до кода

Коммит тестов, 2026-12-15 14:53Z: шесть файлов — публикация, образ browser, файл публикации,
репетиция, метки, джоба `tests`. 148 тестов, 65 красных: 38 падений и 27 ошибок сборки фикстур —
модуля образа browser ещё не было. Те же шесть файлов на коде — зелёные.

## Тесты

- 20 файлов поставки и соседних с ней, без базы и контейнеров, 2026-12-15 15:04:19–15:04:49Z —
  739 из 739.
- 20 файлов на вечерней цепочке `478d9e7`, 2026-12-15 16:13:39–16:14:01Z — 824 из 825. Красный —
  A104: строка `new_dependency` без подписи человека в STATUS; строка убрана, файл — 73 из 73.
- Отдельным коммитом, по слову ведущей 2026-12-15, — правка прежнего теста A183
  (`test_deploy_marks.py`): цифры метки времени в имени журнала совпадали с портом из меток. С
  подменой часов до правки красные 3 случая из 3, после — зелёные.
- Отдельным коммитом, по слову ведущей 2026-12-15, — контракт шагов chromium: тела шагов целиком
  и файлы с меткой против файлов команды. До правки шесть порч `quality.yml` зелёные, после —
  красные; пробный файл с меткой в дереве красит `test_ci_marks.py`. Два файла,
  2026-12-15 17:01:29–17:01:34Z — 111 из 111.
- 23 файла на основе `ac6a4ed` после этой правки, 2026-12-15 17:06:15–17:06:51Z, без базы и
  контейнеров — 924 из 924.
- Настоящий Docker, реестр и Chromium на машине не запускались. Образ browser и тесты Chromium на
  нём гоняет джоба `tests` запроса, отправку — джоба `publish` на main.

Вершину сдачи на машине не гоняли. Судья — CI запроса, номер прогона — в его описании; слияние —
после зелёного.

## Ручные порчи

Копия дерева, шесть файлов тестов без `-x`, контроль до серии чистый. 22 порчи, убиты все, каждая
своей причиной — код 1 и упавший тест:

- список до отправки: снята сверка образов выката, путей, наличия на машине и сам отказ — 4;
- отправка: без повтора, без паузы, лишние отправки при успехе, Id после отправки не сверен, сбой
  без красного — 5;
- образ browser: нет в списке, без сборки и тестов, красные тесты не красят, сеть у контейнера
  тестов, профиля нет — молча, чужой предел времени, образ тестов вне уборки — 7;
- репетиция: образ не скачан, образ вне уборки, дайджест не передан — 3;
- шага профиля в файле публикации нет, ядро не читает роли, метка не объявлена — 3.

Серия шла по шести файлам без слова ведущей, а правило — не больше двух; сказано ведущей
2026-12-15T14:55Z.

## Ревью рисковых мест

Прочла третья проверяющая, 2026-12-15: «да» по коду, блокирующего нет; её проба — 11 случаев на
подставном docker. Вершину с правками A183 и контракта шагов chromium прочла в тот же день — «да».

- **интеграция** (реестр): `push_all` отправляет три образа по очереди, это не одна операция. До
  первой отправки `checked_list` сверяет список целиком, `send` повторяет до `ATTEMPTS` раз. Реестр
  отказал трижды — предыдущие образы остаются под меткой SHA, но `report` не пишет ни одного
  дайджеста, и `up` такую половину не возьмёт.
- **безопасность**: вход в реестр — у джобы, после сборки профиля seccomp. Образ browser и тесты
  Chromium идут в контейнерах: токена и `~/.docker` в них нет, у тестов `--network none`,
  `--cap-drop ALL`, `--read-only`. Причина последнего сбоя — под маской `docker.masked`.
- **новый модуль** `scripts/stack_oracle_browser.py`, 69 строк: `browser_image` и `checked_browser`.
  Ограничения и команда повторяют шаг `quality.yml`, расхождение красит
  `test_a1913_flags_and_command_are_those_of_the_quality_step`.
- **производительность**: `json.loads` в `push_one` читает ответ `docker image inspect` об одном
  образе — риска нет, потому что вход — две-три строки своего docker. Растёт время джобы `publish`:
  две сборки, тесты Chromium до 300 с, отправка и скачивание; предел джобы — 60 минут.
- **цена порядка**: красный browser держит публикацию и backend с web. Выход — в памятке.
- `image_paths` в `deploy/deploy.py`: без `roles` — те же два пути в том же порядке, `up` не
  меняется.

## Исполнение рисковых путей

- `scripts/**`: прогнала `test_stack_oracle_publish.py`, `test_stack_oracle_browser.py` и
  `test_registry_rehearsal.py` на подставном docker, увидела: три отправки после сверки списка,
  красное без дайджестов на каждом сбое, browser скачан до первого `up` at=2026-12-15T15:04:49Z
- `deploy/**`: прогнала `test_deploy_up.py`, `test_deploy_rehearsal.py` и `test_deploy_memo.py`,
  увидела: `up` берёт прежние два пути, памятка разбирается at=2026-12-15T15:04:49Z
- `.github/workflows/**`: прогнала `test_ci_publish.py`, `test_ci_marks.py` и `test_tests_job.py`,
  увидела: профиль — до оракула, право записи — только у джобы публикации, метки сняты одним
  выражением at=2026-12-15T15:04:49Z
- Живьём `publish` идёт только на main: первый прогон после слияния — наблюдение (STATUS).

## Чего проверки не видят

- Видимость нового пакета: репетиция идёт со входом. После первой публикации ведущая проверяет
  скачивание без входа.
- Сломанный пакет chromium в Debian: образ на main собирается заново, и его версия может отличаться
  от той, что проверил запрос.

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T08:42:30Z на `fec523d`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: третья; третий открытый образ — слово владельца 2026-12-16T08:17Z.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

## Assertion digest (ревью ожиданий, не кода)

База: `2fc6e6a` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **65**, из них без ссылки на пример спеки:
**18**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert {mark: bool(marks.get(mark)) for mark in known} == dict.fromkeys(known, True)
A1918	assert [path.name for path in tests if worn.search(path.read_text(encoding="utf-8"))] == []
-	assert worn != set()
-	assert mark_files_problems(load(QUALITY), mark, worn) == []
-	assert worn_files(mark, tmp_path) == {"tests/deep/test_probe.py"}
-	assert "tests/deep/test_probe.py" in problem
-	assert mark_files_problems(sound, "chromium", {"tests/test_a.py"}) == []
-	assert problem.startswith("метки: файлы с меткой chromium — ['tests/test_a.py'], команда берёт")
A1912	assert {run for run in runs if "seccomp.sh" in run} == {PROFILE}
A1912	assert (text.count(PROFILE_STEP), text.count(after)) == (1, 1)
A1912	assert "профиль seccomp: после оракула, а не до него" in publish_check(moved)
-	assert config.RenderSettings(RENDER_MESSAGES_MAX=1).messages_max == 1
-	assert run.docker.images == [*REFS.values(), BROWSER, *labels]
A1917	assert [call for call in seen if call[0][0] == "pull"] == [(("pull", BROWSER), 0, "push")]
A1917	assert line.startswith("образ browser — скачан по дайджесту; ")
A1917	assert machine.ups == 0 and run.docker.cleaned and server.killed
-	assert reh.published(tool, given) == (SHA, DIGESTS)
-	assert (taken is not None, taken) == (service_takes, int(raw) if service_takes else None)
-	assert named != [] and {r.levelno for r in named} == {logging.WARNING}
-	assert [m for m in said if service.FOREIGN_PEER in m[1]] == []
-	assert probes == [logging.DEBUG] * 2
A1913	assert browser.checked_browser(run) == IMAGE
A1913	assert run.docker.calls == [
A1913	assert run.docker.limits == ["build", "build", "chromium"]
A1913	assert (run.copy / PROFILE).read_text(encoding="utf-8") == BUILT
A1913	assert (run.docker.images, run.docker.containers) == ([IMAGE, TESTS], [CONTAINER])
-	assert limits["chromium"] == 300
A1913	assert said.startswith("образ browser: тесты Chromium — код 1: ")
A1913	assert said.endswith("FAILED tests/test_render_service.py::test_x | 1 failed")
A1913	assert said.count("шум") == 4
A1913	assert len(run.docker.calls) == 1
A1912	assert str(red.value) == (
A1912	assert (run.docker.calls, run.docker.images) == ([], [])
A1913	assert words[:3] == ["docker", "run", "--rm"]
A1913	assert pairs(words[3:at]) == pairs(given)
A1913	assert words[at + 1 :] == list(browser.COMMAND)
A1915	assert job.docker.calls == ids + sent
A1915	assert (job.docker.images, job.pauses) == (list(LABELS), [])
A1915	assert job.output.read_text(encoding="utf-8") == "".join(
-	assert job.said == [f"публикация — КРАСНОЕ: {why}{SENT.format('ничего')}"]
-	assert pushes(job) == [LABELS[0]]
-	assert job.said == [f"публикация — КРАСНОЕ: {why}{SENT.format('ничего')}"]
A1916	assert job.said == [again.format(1), again.format(2), red]
A1916	assert (pushes(job), job.pauses) == ([LABELS[0]] * 3, [10.0, 10.0])
A1916	assert not job.summary.exists() and not job.output.exists()
A1916	assert publish.publish(job.run, 0) == 0
A1916	assert (pushes(job), job.pauses) == ([LABELS[0], LABELS[1], LABELS[1], LABELS[2]], [10.0])
A1916	assert len(job.output.read_text(encoding="utf-8").splitlines()) == len(ROLES)
A1916	assert publish.publish(job.run, 0) == 1
A1916	assert job.said[-1] == f"публикация — КРАСНОЕ: {why}{SENT.format('backend, web')}"
A1916	assert not job.summary.exists() and not job.output.exists()
A1914	assert publish.publish(job.run, 0) == 1
A1914	assert job.said == [f"публикация — КРАСНОЕ: список образов: {why}; ничего не отправлено"]
A1914	assert changes(job) == []
A1914	assert publish.publish(job.run, 0) == 1
A1914	assert job.said == [f"публикация — КРАСНОЕ: список образов: {why}; ничего не отправлено"]
A1914	assert changes(job) == []
A1914	assert publish.publish(job.run, 0) == 1
A1914	assert job.said == [f"публикация — КРАСНОЕ: список образов: {why}; ничего не отправлено"]
A1914	assert changes(job) == []
A1913	assert publish.publish(job.run, 0) == 1
A1913	assert job.said == ["публикация — КРАСНОЕ: образ browser: тесты Chromium красные"]
A1913	assert job.docker.calls == []
A1919	assert [role for role in needed if role not in publish.ROLES] == []
A1919	assert tool.image_paths(ORIGIN, publish.ROLES) == PATHS
```

Примеры спеки (`delivery/active/spec.md`): A1912 A1913 A1914 A1915 A1916 A1917 A1918 A1919.

Привязаны к примерам: **A1912 A1913 A1914 A1915 A1916 A1917 A1918 A1919**. Остальные 18 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 18

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 2fc6e6a -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 22 code (+10 outside breakers §3.4) / +899/-153 (net +746) |
| commits | 23 |
| time_to_accepted_spec | -0.0h |
| rework_after_done | 0 (handoff not declared yet) |
| harness_hardened | yes — .github/workflows/publish.yml, .github/workflows/quality.yml, backend/tests/test_stack_oracle_browser.py (новый оракул), delivery/evals/smoke/README.md |
| implement_retries | n/a — журнал сессии implement не сохранён; по коммитам после кода: `c3ecf31e` — строка STATUS, `d93e9218` — прежний тест A183, `c2f62deb` — контракт шагов chromium |
| verify_fails_before_green | 1 — 20 файлов на вечерней цепочке 2026-12-15T16:13:39Z: 824 из 825, красный A104 (строка `new_dependency` без подписи); CI ветки до сдачи не шёл |
| est_token_or_cost | n/a — расход сессии поставка не считает |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Убрано исполнителем

- снято: отдельные деревья и индексы переносов на промежуточные основы, копия красного, журналы
  прогонов;
- после слияния: рабочая копия с веткой, копия порч, временные ссылки и бандлы прежних вершин.
