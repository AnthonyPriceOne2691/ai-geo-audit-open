# Verify report — Ч3.11г «Срок готовности до запуска»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа CI — строкой в описании запроса.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-16T09:58:54Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T11:21:09Z на `5a6439f`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: r4, 2026-12-16.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

Вердикт ведущей — её коммитом поверх сдачи: @@ВЕРДИКТ@@

Чтение экрана — четвёртая проверяющая, 2026-12-16: «да» на `5951f623` (та же правка, что `01df2c64` этой ветки): срок
перечитывается при возврате во вкладку, прежней даты у оставленного режима нет. Находка о словах —
«кроме ещё не вышедшего срока отказа» шире кода — закрыта коммитом сдачи в `decisions.md` и
`UI_RULES.md`. Подсказки режимов, разница
`01df2c64..6906009e`, — тоже «да»; по чтению поправлена фраза «Обходит сайт бережно» (`a964560a`).

## Прогоны

Всё — 2026-12-16, на основе `e606741`, один процесс.

- Красное до кода: строка срока — на коммите тестов прежней основы; срок после возврата во вкладку и к
  прежнему режиму — 3 красных из 20, 2026-12-16T09:45Z; подсказки режимов — 11 красных из 21 на `0448aa85`, 2026-12-16T11:16Z.
- Зелёное на `a964560a`: vitest по `src/audits` и `src/api` — 788 тестов зелёные, файлов 28 из 28.
- `tsc --noEmit` — чисто; ESLint и Prettier — хуками на каждом коммите.
- Весь vitest на этой вершине не гонялся: его судит джоба `frontend`.

## План → тест

Таблица «пример → критерий → тест» — в `tasks.md`; примеры A1425–A1427 и A2059, все с тестами.

| Обещано спекой | Где держится |
|---|---|
| Строка под режимом по режиму и пределу формы (К1) | `CreatePage.forecast.test.tsx`, `forecast.test.ts` |
| Срок не устаревает: такт, возврат во вкладку и к прежнему режиму (К2) | `CreatePage.forecast.test.tsx`, `poll.test.ts` |
| Сбой прогноза запуск не держит (К3) | `CreatePage.forecast.test.tsx`, «A1426» |
| Вид даты — как в таблице, в поясе браузера (К4) | `CreatePage.forecast.test.tsx`, «A1427» |
| Форма не сдвигается, строка — в описании группы (К5) | `CreatePage.forecast.test.tsx`; высота поля — проба в браузере |
| Когда какой режим брать (К6) | `CreatePage.forecast.test.tsx`, «A2059» |

## Ревью рисковых мест

- **Интеграция** (`fetch`). Запрос один — `GET /api/forecast` тем же клиентом `getJson`, что у
  остальных экранов: пропуск в заголовке, предел ожидания, отмена сигналом кэша. Ответ сверяется по
  двум ключам договора Ч3.7; лишний ключ, дата не по договору, длительность меньше секунды — ошибка
  клиента, строки нет. Отказ, обрыв и ответ в пути «Запустить» не держат (A1426).
- **Производительность**. Запрос — на смену режима или предела, раз в 60 с и на возврат во вкладку;
  после отказа со сроком — не раньше срока. Ответ оставленного выбора не хранится. Запрашивает одно
  поле, остальная форма от ответа не перерисовывается.
- **Безопасность**. В адресе — режим и предел страниц: домена, страниц и набора там нет, в журнал
  сервера данные клиента не попадают. Текст сервера на экран не идёт: строка собрана из даты.

## Исполнение рисковых путей

`runtime_paths` в STATUS — нет: сервер, база, выкат и договор отказов не меняются.

## Проба в браузере

Chrome без окна, Vite на 127.0.0.1, ответы сервиса подставлены; форма в раме с меню, 390 и 1440,
светлая и тёмная: 93 проверки из 93, 2026-12-16T11:12Z, вершина `a964560a`, 20 снимков. Подсказки видны до выбора
режима; поле под режимом — на одной высоте без срока, при запросе, со сроком и при сбое; страница не шире окна, текст не срезан; контраст от 5,38; после возврата во вкладку — один новый запрос.

## Не прогнано

- Порчи: новый код судит доля Stryker в CI, на машине их не было.
- Живой сервер: ответы прогноза в пробе подставлены; маршрут на поднятом сервисе проверила Ч3.7.

## Известные красные

Нет.

## Откуда взято

Строки дайджеста без примера — 10. «Спека» — ожидание из `spec.md`; «устройство» — выбрано под
реализацию, спека его не задаёт.

| Тест | Строк | Ожидание | Откуда взято |
|---|---|---|---|
| `forecast.test.ts`, путь | 2 | `mode` и `page_limit` в адресе, метод GET | спека, К1; маршрут — Ч3.7 |
| `forecast.test.ts`, ответ | 2 | ровно два ключа договора, иначе «ответ не сервиса» | договор Ч3.7, К16 |
| `forecast.test.ts`, отмена | 1 | отмена снимает запрос | устройство: сигнал кэша запросов |
| `CreatePage.forecast.test.tsx`, место строки | 3 | до ответа — знак пробела, в описании группы только подсказки; после — строка | спека, К5 и К6; знак вместо высоты — устройство, `decisions.md` |
| `CreatePage.forecast.test.tsx`, срок и причина | 1 | в описании группы подсказки, срок, причина — в этом порядке | спека, К5 и К6 |
| `poll.test.ts`, такт прогноза | 1 | 60 с; после отказа — не раньше срока | спека, К2 |

## Assertion digest (ревью ожиданий, не кода)

База: `e606741` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **43**, из них без ссылки на пример спеки:
**10**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	expect([forecastPath('urgent', 500), forecastPath('economy', 10_000)]).toEqual([
-	await expect(read()).resolves.toEqual(body);
-	expect(requests().map((seen) => [seen.method, seen.path])).toEqual([['GET', PATH]]);
-	await expect(read()).rejects.toMatchObject({ kind: 'not-service' });
-	await expect(reading).rejects.toThrow('форма закрыта');
A1425	expect([screen.queryByText(READY), asked()]).toEqual([null, []]);
A1425	expect(screen.getByText(LINE)).toBeInTheDocument();
A1425	expect(said(group('Режим'))).toBe(about(LINE));
A1425	expect(asked()).toEqual(['/api/forecast?mode=economy&page_limit=389']);
A1425	expect(screen.getByText(LINE)).toBeInTheDocument();
A1425	expect(screen.getByText('Готов примерно к 02.01.2027, 03:04')).toBeInTheDocument();
A1425	expect(screen.queryByText(LINE)).toBeNull();
A1425	expect(asked()).toEqual([
A1425	expect(asked()).toEqual(['/api/forecast?mode=urgent&page_limit=389']);
A1425	expect([asked().length, screen.queryByText(LINE) === null]).toEqual([1, false]);
A1425	expect(asked()).toHaveLength(2);
A1425	expect(screen.getByText('Готов примерно к 11.12, 19:00')).toBeInTheDocument();
A1425	expect(asked()).toHaveLength(1);
A1425	expect(asked()).toHaveLength(2);
A1425	expect(screen.getByText('Готов примерно к 11.12, 19:00')).toBeInTheDocument();
A1425	expect([asked().length, screen.queryByText(READY)]).toEqual([3, null]);
A1425	expect(screen.getByText(LINE)).toBeInTheDocument();
A1426	expect(asked()).toHaveLength(1);
A1426	expect(screen.queryByText(READY)).toBeNull();
A1426	expect(said(group('Режим'))).toBe(about());
A1426	expect(screen.getAllByRole('status').map((one) => one.textContent)).toEqual(before);
A1426	expect(onCreated).toHaveBeenCalledWith(C31);
A1426	expect([screen.queryByText(READY), button(LAUNCH).hasAttribute('disabled')]).toEqual([
A1426	expect(launches()).toHaveLength(1);
A1426	expect(screen.queryByText(READY)).toBeNull();
A1426	expect(asked()).toHaveLength(2);
A1426	expect([asked().length, screen.queryByText(LINE) === null]).toEqual([3, false]);
A1426	expect(asked()).toHaveLength(1);
A1426	expect(asked()).toHaveLength(2);
A1426	expect([asked().length, screen.queryByText(READY)]).toEqual([1, null]);
-	expect(places()).toEqual(['\u00a0']);
-	expect(said(group('Режим'))).toBe(about());
-	expect(places()).toEqual([LINE]);
-	expect(said(group('Режим'))).toBe(about(LINE, 'режим занят'));
A2059	expect([hints(), said(group('Режим'))]).toEqual([HINTS, HINTS.join(' | ')]);
A2059	expect([hints(), said(group('Режим'))]).toEqual([HINTS, [...HINTS, LINE].join(' | ')]);
A1427	expect(screen.getByText('Готов примерно к 11.12, 19:30')).toBeInTheDocument();
-	expect(forecastInterval(error)).toBe(ms);
```

Примеры спеки (`delivery/active/spec.md`): A1425 A1426 A1427 A2059.

Привязаны к примерам: **A1425 A1426 A1427 A2059**. Остальные 10 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 10

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base e606741 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 13 code (+6 outside breakers §3.4) / +479/-23 (net +456) |
| commits | 9 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 — после чтения экрана код не менялся |
| harness_hardened | yes — frontend/src/api/forecast.test.ts (новый оракул), frontend/src/audits/CreatePage.forecast.test.tsx (новый оракул) |
| implement_retries | 1 — чтение экрана: срок после возврата во вкладку, красные тесты, затем правка. Задуманные красные не в счёте |
| verify_fails_before_green | 1 — чтение экрана: срок получасовой давности после возврата во вкладку |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Сдача

Сдача 2026-12-16 — исполнитель. Основа — `e606741`; вердикт, READY и файлы подписи необратимого ставит
ведущая своим коммитом поверх.

- Перенос `delivery/active/` → `delivery/archive/2026-12-16-ch3-11g-forecast/` одним коммитом, `.gitkeep` остался; урок —
  L567 в `archive/INDEX.md` (номер — от ведущей).
- После зелёного прогона код не менялся: в коммите сдачи — документы поставки и одна фраза
  `UI_RULES.md`.
- Слова подсказок режимов — по слову владельца 2026-12-16T11:01:13Z: «слова экранов — по советам
  ведущей»; живут двумя строками `words.ts`, держит их A2059.
- Гейт на коммите исполнителя: 2 ошибки до подписей: READY и подпись необратимого, обе ставит ведущая; 2 предупреждения — активной поставки больше нет и пример A2059 пришёл одним коммитом с тестом.
- Порядок: после Ч3.11 и Ч3.7. Сервер, база и договор отказов не меняются.
- Наблюдение §13.1 — до 2026-12-24, сигнал — `observe_signal` в STATUS.
- Убрано: сценарии пробы и прогонов, снимки и черновики в репозиторий не входят; Vite, Chrome и их
  профиль сняты. Ветки и копии поставки снимаю после слияния.
