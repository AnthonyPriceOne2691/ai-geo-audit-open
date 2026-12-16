# Verify report — Ч3.11 «Форма создания аудита»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T16:55:02Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T17:47:19Z на `8e94413`: меньше спеки нет — примеры A1400–A1403,
A1405–A1419 и A1429 с тестами; чтение риска — «да» на `8e94413`. Запуск аудита до Ч3.9в1 отвечает 405,
поэтому первый выкат — только вместе с ней. Условие — зелёный CI запроса.

Поставка собрана из двух прежних веток — сервер формы (`c36bd16`) и экран (`4990f90`) — и перенесена на
вершину вечерней очереди `5a02734` без конфликтов: 19 коммитов из 21 равны побайтно, у тестов маршрута и
самого маршрута изменилось соседство с прогнозом Ч3.7 и счёт A52. Вершины в разделах ниже, кроме
названных «на `5a02734`», — до переноса; код экрана на них тот же.

## Что изменилось при переносе экрана

Экран прочитан r4 на `560f33b` («да», замечаний нет). С тех пор, кроме тестов `4990f90`, изменились
только стыки с общими частями основы — это и есть разница для чтения:

- `api/client.ts` — причины отказа готовые (`Reason`, Ч2.4), своего типа и разбора нет; прибавлены
  ключ запроса, код удачи и номер аудита из отказа;
- `api/auditForm.ts` — вид ответа судит `exactly` из `api/shape.ts`: лишнее поле — не тот вид, номер
  набора и версия — от единицы, пределы — от нуля; край 2^53 больше не судится;
- `audits/launch.ts`, `audits/CreatePage.tsx` — срок повтора считает общий `useLeft`, своего счётчика
  нет; сбой чтения формы — `useReading(query, 'audit-form')` основы;
- `audits/QueuePage.tsx` — те же кнопка, форма и строка «создан» на новой таблице;
- маршрут `GET /api/audit-form`, вид `too-many-sets` и тесты маршрута — новые.

Эту разницу r4 прочла на `23e1129c` 2026-12-15: «да», обязательных правок нет. По её замечанию
прибавлено: шаг раздела наборов и «Обновить» раздела перечитывают открытую форму (`sets/steps.tsx`),
причина у набора — тоже (`CreatePage.tsx`); это r4 прочла на `aa3ae2c6` — «да». По второму её
замечанию снятый набор не показан выбранным, и «Запустить» просит выбрать набор (`CreateFields.tsx`,
`CreatePage.tsx`) — прочла на `19cedc6d`, «да», замечаний нет.

Снят один тест — «карточка № 31 из кэша, пока её перечитывание в пути»: карточка после 201 свежая
5 с (`CARD_FRESH_MS`), и запроса нет вовсе; это держит A1409 — запросов карточки ноль, карточка в кэше.

## Ревью рисковых мест

- **безопасность** — что может сломаться: данные клиента остаются после выхода, ответ прежней учётки
  виден новой, негодная настройка уходит наружу. Где держится:
  - черновик и запомненный запрос — только в памяти модуля `audits/draft.ts`; `claimDraft` стирает их
    при другом пропуске, `useDraftReset` — по сигналам сеанса и при закрытой форме (A1418);
  - ответ на запрос с другим пропуском экран не трогает: сверка `readPass` до и после `createAudit`,
    при снятии формы запрос отменяется (A1409);
  - право на параметры обхода судит сервер — `rules.can_crawl`; `crawl` в ответе `form` — только вид
    полей (A1404, A1417);
  - маршрут `audit_form` объявлен под вошедшим: без пропуска — 403 `signed-out` (A1405); значение
    негодной настройки не уходит ни в ответ, ни в журнал (A1402);
  - тексты сервера и имена наборов выводятся текстом (A1406, A1410).
- **производительность** — что может сломаться: форма читает наборы без края. `read_form` берёт не
  больше `FORM_SETS` + 1 строки, сверх — 409 `too-many-sets`; `json.loads` в диффе — разбор тел в
  тестах, в коде сервиса его нет.
- **транзакция БД** — `read_form` читает в одной транзакции REPEATABLE READ READ ONLY и отказывает,
  если сессия уже в транзакции; записей у маршрута нет (A1403, A1405, обход A658).
- **интеграция** — риска нет, потому что наружу поставка не ходит: класс подняла `httpx` в
  `test_api_audits_live.py` — клиент теста к своему серверу на 127.0.0.1; форма шлёт запросы только в `/api/`.
- **новый модуль** — `form`, `rules`, `audit_form`, `auditForm`, `draft`, `launch`, `CreateFields`,
  `CreatePage`. Главный риск — второй аудит после обрыва: ключ новый только у нового «Запустить»,
  `retry` шлёт запомненный запрос тем же ключом и телом, двойное нажатие держит `flight` (A1409,
  A1412–A1414, A1416).

## Исполнение рисковых путей

`runtime_paths` в STATUS — `frontend/src/audits/`: раскладку полей на ширине телефона и контраст jsdom
не видит.

- `frontend/src/audits/`: прогнал пробу A1411 на коде вершины (`94c9200e` на `5a02734`) at=2026-12-15T17:14:39Z —
  Chrome без окна со своим профилем, Vite только на 127.0.0.1, ответы `/api/` — от сценария (вне git, sha256
  `8ef1caedc7d3`): форма — образцом `F`, справочник и наборы — образцами тестов, неизвестный путь `/api/` —
  провал; наружу сети нет. 375 и 1440, светлая и тёмная схемы; форма, отказ 400 с причинами у полей и общей,
  «больше предела», строки договора. Увидел 51 проверку из 51 — «да»: страница не шире окна, на 375 — 11 полей в
  один столбец, текст не срезан и в карточке, «Запустить» при строках договора недоступна, контраст текста — от
  5,38 в светлой и от 6,3 в тёмной. Снимки просмотрены: 375 светлая с отказом и 1440 тёмная с формой.
- Границы пробы: рамки полей она не меряет — в тёмной схеме у списков выбора рамка тусклее, чем у полей ввода;
  надпись недоступной «Запустить» (3,79) не судится.

Прежняя вершина экрана `a0d74d4`, 2026-12-14T13:39Z — проба A1411: Chrome без окна на Vite копии
(127.0.0.1), ответы `/api/` подставляет сценарий (вне git, sha256 `4271a5a89d94`), наружу сети нет. 375
и 1440, светлая и тёмная схемы; форма `F`, отказ 400 с причинами у полей и общей, «приоритетных
страниц» 7 из 6, строки договора. Проверок 50 из 50: страница не шире окна, на 375 — поля в один
столбец, текст не срезан и в карточке, контраст — от 5,38 в светлой и от 6,3 в тёмной. На
`23e40f7` проверка на срез дала 8 «НЕТ» — «не отмечено» у «ИИ-ботов» за краем карточки; исправлено в
`a0d74d4`. Граница пробы: фон берётся по предкам текста, а бегунок переключателя — сосед подписи.

## Прогоны на `5a02734`

- Весь vitest, `94c9200e`, 2026-12-15T17:13:51Z: файлов 53 из 53, зелёных 52; тестов 1369 зелёных, 1 ожидаемо
  падающий, 1 красный — F4 `toolchain.test.ts`: в рабочей копии `node_modules` — ссылка, в CI папка настоящая.
  A1409 «без запроса», красный на прежней основе, зелёный.
- `tsc --noEmit`, `eslint .`, `prettier --check src` — код 0, то же окно.
- pytest на этой основе не гонялся: сервер с базой судит CI запроса. Счёт A52 сверен по маршрутам собранного
  приложения: 27 и 60 в `dev`, 24 и 48 в `prod`.

## Короткие прогоны 2026-12-15

Форма рядом с разделом наборов и снятый набор; одним процессом, наружу сети нет.

- Красное до первой правки, `aef02405`: 2 файла из 2, красных 4 из 21 — все четыре новых, форма прочитана
  1 раз вместо 2; 15:21:32Z–15:21:40Z.
- Красное до второй правки, `7f0351aa`: 1 файл из 1, красных 2 из 5 — оба новых: поле со снятым набором не
  пустое, «Запустить» отправляет запрос; 15:24:15Z–15:24:19Z.
- Зелёное, `22fba576`: 10 файлов из 10 — `CreatePage*`, `QueuePage.create` и `sets/` — 194 теста, красных нет;
  `tsc --noEmit` — код 0; 15:24:19Z–15:24:56Z.

## Прогоны прежних вершин

- Сервер, `bfde08e`: порчи mutmut ядра — `audits/form.py` 124 из 124; `audits/rules.py` 11 из 14, три
  живые равнозначны (`typing.cast` типа не читает; приняла ведущая 2026-12-14);
  at=2026-12-14T12:05:51Z.
- Экран, красное до кода, `dcfeab6`: 7 файлов, 9 красных — 8 новых и A1409 «без запроса»;
  2026-12-14T13:37:50Z–13:39:19Z.
- Экран, зелёное, `a0d74d4`, то же окно: те же 7 файлов — 249 из 250; весь vitest — 888 прошли, красных
  два (ниже); `tsc --noEmit` и `eslint .` — код 0.
- Экран, `2e0ac5c`: весь vitest — 920 прошли, те же два красных; 2026-12-14T14:37:42Z–14:38:30Z.
- Красные того времени: F4 `toolchain.test.ts` — в копии `node_modules` ссылкой, в CI папка настоящая;
  A1409 «без запроса» — у карточки не было `staleTime`. Он пришёл с Ч3.12б, она теперь в основе;
  зелёный A1409 подтвердит прогон.

## Порчи экрана — прежние вершины

Stryker, на месте, `--concurrency 2`, модули после прогонов целы; с известным красным A1409 прогон не
начинается, и он шёл без этого теста.

| Файл | Вершина | Судила | Убито | Живо и прочее |
|---|---|---|---|---|
| `audits/form.ts` | `d084313` | 73 | 73 | — |
| `audits/draft.ts` | `a0d74d4` | 21 | 21 | — |
| `api/auditForm.ts` | `a0d74d4` | 91 | 90 | 1 равнозначная |
| `audits/launch.ts` | `a0d74d4` | 173 | 115, из них 5 по таймауту | 55 живых, 1 без покрытия, 2 ошибки раннера |
| `audits/CreateFields.tsx` | `4cbd3b0` | 182 | 153 | 29 живых |
| `audits/CreatePage.tsx` | `4cbd3b0` | 193 | 152 | 41 живая |

Разбор 129 непойманных: 87 — пробелы тестов, закрыты тестами `2e0ac5c`, `560f33b`, `4990f90`;
39 — равнозначные; 1 — защита гонки; 2 — ошибки раннера. Разбор — по чтению кода, прогоном он не
подтверждён: поимённый прогон — 2026-12-16, отдельно от слияния. На нынешней вершине 114 из 129 стоят на
тех же строках; 11 ушли вместе с прежним счётчиком срока и прежним видом `useReading`, 4 — на строках
`CreatePage.tsx`, которые поменяли правки о наборах: их судит прогон нового кода. Прежние 91 у
`api/auditForm.ts` не действуют: проверка вида там теперь общая. Не судил Stryker ещё ни разу:
изменённые строки `api/client.ts`, `audits/QueuePage.tsx` и `sets/steps.tsx` и новый вид
`api/auditForm.ts`; mutmut —
маршрут `api/audit_form.py`.

## Откуда взято

Строки дайджеста без примера — 133. «Спека» — ожидание из `spec.md`; «устройство» — выбрано под
реализацию, спека его не задаёт.

| Тест | Строк | Ожидание | Откуда взято |
|---|---|---|---|
| `test_api_routes.py`, A52 | 2 | 27 и 60, 24 и 48 | счёт `create_app()`: у основы 26 и 58, 23 и 46 и новый маршрут — по два запроса на маршрут |
| `test_audits_form.py`, варианты предела | 1 | `[241, 331, 977]` | спека, `limits`: `page_limits` по возрастанию; числа — образец настроек теста |
| `test_audits_form.py`, ключа пределов нет | 1 | транзакции нет | устройство: пределы собираются до снимка (`decisions.md`) |
| `test_audits_form.py`, сессия уже в транзакции | 1 | чужая транзакция открыта | устройство: отказ вместо чтения в чужом снимке (`decisions.md`) |
| `test_audits_form.py`, уровень транзакции | 1 | `repeatable read`, `on` | спека, «Договор API»: одна транзакция REPEATABLE READ READ ONLY |
| `test_audits_form.py`, учётки нет | 1 | `crawl` — `false` | устройство: права нет, когда судить некого; маршрут пускает только вошедших |
| `test_audits_form.py`, правило обхода | 1 | Руководитель и Админ — да, Юзер — нет | спека, К6 |
| `auditForm.test.ts`, вид ответа | 5 | чужой тип, нет поля, лишнее поле, ноль в номере — не тот вид | спека, `form` в «Договоре API»; лишнее поле и функция с полями образца — устройство (`api/shape.ts`) |
| `auditForm.test.ts`, чтение формы | 4 | ответ как есть, один `GET`; чужой вид — `not-service` | спека, маршрут и «ответ не по договору»; имя вида — договор клиента |
| `client.test.ts`, номера нет | 1 | `auditId` — `null` | спека: `audit` только у `same-audit`; `null` — устройство |
| `client.test.ts`, без кода удачи | 1 | 200 принят | договор клиента Ч1.10а: любой 2xx; `expect` его не меняет |
| `CreatePage.draft.test.tsx`, пустая форма | 2 | поля пусты, режим не выбран | спека, К9 и К4; помощник тестов A1418 |
| `CreatePage.fields.test.tsx`, отметки в теле | 2 | `served`, `null` | спека, тело создания: «не отмечено» — `null`; `served` — договор Ч3.9 |
| `CreatePage.fields.test.tsx`, группы без причин | 1 | `aria-describedby` нет | спека: причины связаны `aria-describedby`; нет причин — нет связи |
| `CreatePage.fields.test.tsx`, пара | 3 | вторая пара одной страны, первая пара | спека, К2 и тело создания: коды выбранной пары |
| `CreatePage.fields.test.tsx`, предел страниц | 2 | 911 остаётся | спека: выбор из `page_limits`; повторное нажатие не снимает — устройство |
| `CreatePage.fields.test.tsx`, набор | 6 | «Выберите набор проверок» и её снятие, запроса нет | спека, A1407 и «Договор экрана»; когда строка уходит — устройство |
| `CreatePage.fields.test.tsx`, область формы | 1 | имя «Новый аудит» | устройство: надписи в спеке нет (ниже) |
| `CreatePage.fields.test.tsx`, первый запрос в пути | 1 | «Повторить запрос» нет | спека, К8: повтор — после неизвестного исхода |
| `CreatePage.fields.test.tsx`, цвет причин | 1 | `crit` у трёх мест | спека, «Договор экрана»: цвета — токенами, причина — всегда и словом |
| `CreatePage.fields.test.tsx`, причина обхода | 3 | строка на месте; `form` прочитан 2 раза, без неё — 1 | спека, «400 с причиной у параметров обхода» |
| `CreatePage.fields.test.tsx`, причина у набора | 3 | `form` прочитан 2 раза, снятого набора в списке нет, причина на месте | спека, «400 с причиной у параметров обхода или у набора» |
| `CreatePage.fields.test.tsx`, сбой перечитывания | 2 | текст сервера, форма на месте | устройство: правило «Не обновилось» экрана Ч3.12 |
| `CreatePage.fields.test.tsx`, заготовка | 3 | 11 полос, скрыты от чтения, «Запустить» недоступна | спека: заготовка полей; 11 — по числу мест формы, устройство |
| `CreatePage.fields.test.tsx`, форма снята | 1 | чтение отменено | устройство: сигнал библиотеки кэша |
| `CreatePage.launch.test.tsx`, пустая форма | 2 | строк исхода и повтора нет | спека, К8: повторять нечего |
| `CreatePage.launch.test.tsx`, новое «Запустить» и «Очистить форму» | 2 | причины и `detail` сняты | спека: новое нажатие — новый запрос, «Очистить форму» стирает; снять при нажатии — устройство |
| `CreatePage.launch.test.tsx`, два повтора подряд | 1 | запросов всего два | спека, К8 и устав: двойное действие — одно |
| `CreatePage.sets.test.tsx`, набор опубликован рядом | 7 | `form` прочитан 2 раза: набор в списке, «Запустить» доступна, домен цел | спека, «шаг в разделе наборов на той же странице» |
| `CreatePage.sets.test.tsx`, набор уже изменён | 3 | отказ — `form` прочитан 1 раз, после «Обновить» — 2 | устройство: отказ ничего не записал, «Обновить» раздела перечитывает и форму |
| `CreatePage.sets.test.tsx`, чтение формы в пути | 3 | строка исхода раздела на месте, форма — с прежним | устройство: шаг раздела ответа формы не ждёт |
| `CreatePage.sets.test.tsx`, выбранного набора в форме нет | 5 | поле пустое, «Выберите набор проверок», запроса нет; вернулся — выбран | спека, A1407: выбор набора форма проверяет сама; номер в черновике остаётся — устройство (чтение r4) |
| `CreatePage.sets.test.tsx`, возврат на форму | 4 | то же после ухода и возврата | спека, К9 и A1407; чтение r4 |
| `CreatePage.test.tsx`, 503 чтения формы | 3 | недоступен 7 с, затем доступен | спека: повтор чтения не раньше `Retry-After` |
| `CreatePage.test.tsx`, чужой вид ответа | 2 | слова клиента, повтор доступен | спека, строка «сбой чтения `form`» |
| `QueuePage.create.test.tsx`, «Создать аудит» | 4 | кнопка над таблицей, форма на месте списка, опроса нет | спека, кнопка; форма — состоянием экрана, пока таблицы адресов нет; опроса нет — устройство |
| `QueuePage.create.test.tsx`, «К аудитам» с карточки | 4 | список, строки «создан» нет, карточка из списка — без неё | чтение r4 14.12: строка — только сразу после создания |
| `QueuePage.create.test.tsx`, уход с запросом в пути | 6 | экран не тронут; при возврате — «Неизвестно, создан ли аудит», тот же ключ | спека, К8; отмена запроса при уходе — устройство (`decisions.md`) |
| `QueuePage.create.test.tsx`, 429, уход и возврат | 3 | тот же `detail`, тот же срок, ключ и тело | спека, К8 и A1416; при возврате — чтение r4 |
| `QueuePage.create.test.tsx`, после 201 | 2 | форма пуста, исхода нет | спека, К9: 201 стирает черновик |
| `QueuePage.create.test.tsx`, 400, уход и возврат | 3 | черновик цел, исхода и повтора нет | спека, К9 и «исход известен» |
| `QueuePage.create.test.tsx`, 503, повтор в пути, уход | 2 | сначала слова и текст, затем только слова | спека, К8; слова прежнего ответа сняты — устройство |
| `QueuePage.create.test.tsx`, выход между событием и ответом | 2 | вход, черновика нет | спека, К9: выход стирает |
| `QueuePage.create.test.tsx`, поздний 403 прежней учётки | 3 | «кто я» перечитан, черновик новой цел | спека, К9: ответ прежней учётки экран не трогает |
| `QueuePage.create.test.tsx`, пропуск снят другой вкладкой | 3 | запрос уходит; причины прежней учётки не показаны | спека, К9; порядок событий — устройство |
| `draft.test.ts`, прежний запрос | 1 | запомнен новый | спека, ключ запроса: запомненное — до своего исхода |
| `draft.test.ts`, неизвестный исход | 6 | пишет и стирает только свой запрос | чтение r4 14.12 (исход переживает уход); способ — устройство |
| `form.test.ts`, строки поля | 3 | `\r\n` и `\r` делят, пустые убраны | спека: строка на значение, пустые убраны; `\r` — устройство: так приходит вставка |
| `form.test.ts`, имена пар | 2 | коды | спека: без `Intl.DisplayNames` — коды; у одного кода без имени — устройство |
| `launch.test.ts`, места причин | 2 | причины по местам, первое — для фокуса | спека, «Причины `audit-refused`» |
| `launch.test.ts`, исход | 5 | вид исхода, слова, номер, срок | спека, таблица ответов «Договора экрана»; имена видов — устройство |

## Надписи без строки спеки

Заголовок формы «Новый аудит»; подписи полей «Домен», «Страна и язык», «Набор проверок»; счётчики
«запросов k из N» и «конкурентов k из N» — по образцу «страниц k из N» из спеки. «Предел — N страниц»
склоняется по числу — по спеке (A1406). Прочие надписи — дословно из спеки или с карточки. Надписи без
строки спеки приняла ведущая 2026-12-15.

## Assertion digest (ревью ожиданий, не кода)

База: `5a02734` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **366**, из них без ссылки на пример спеки:
**133**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A1400	assert authtools.refused(flagged, "change-password") == []
A1400	assert {who: (r.status_code, r.json()) for who, r in found.items()} == {
A1400	assert [r.headers["cache-control"] for r in found.values()] == ["no-store"] * 3
A1401	assert authtools.refused(found, "too-many-sets") == []
A1401	assert said == form.TOO_MANY_SETS.format(LIST_MOST)
A1402	assert (empty.status_code, empty.json()["locales"]) == (200, [])
A1402	assert (unfit.status_code, unfit.json()["locales"]) == (200, None)
A1402	assert "НЕ-ДЛЯ-ОТВЕТА" not in unfit.text
A1405	assert authtools.refused(out, "signed-out") == []
A1405	assert authtools.refused(posted, "method-not-allowed") == []
A1429	assert authtools.refused(found, "internal") == []
A1429	assert "AUDIT_PAGE_LIMITS" not in found.text
A1429	assert said == ["пределы формы: не задан `AUDIT_PAGE_LIMITS`"]
A1400	assert found.status_code == 200, found.text
A1400	assert (body["limits"], body["locales"], body["crawl"]) == (expected_limits(sample), [], True)
A1400	assert headers_wrong(headers_of(found)) == []
-	assert (dev.findings, dev.routes, dev.requests) == ([], 27, 60)
-	assert (prod.findings, prod.routes, prod.requests) == ([], 24, 48)
A1400	assert found == {
A1400	assert not busy
A1400	assert form.form_limits() == expected_limits(sample)
-	assert form.form_limits()["page_limits"] == [241, 331, 977]
A1429	assert (record.levelno, getattr(record, "event", None)) == (logging.ERROR, "form-limits")
A1429	assert record.getMessage() == "пределы формы: не задан `AUDIT_PAGE_LIMITS`"
-	assert not session.in_transaction()
-	assert session.in_transaction()
A1401	assert [one["name"] for one in found["sets"]] == names  # type: ignore[attr-defined]
A1401	assert len(limited) == 1
A1401	assert LIST_MOST + 1 in limited[0]  # type: ignore[operator]
A1401	assert str(refused.value) == form.TOO_MANY_SETS.format(LIST_MOST)
A1401	assert "больше 200 —" in str(refused.value)
A1401	assert (getattr(record, "event", None), getattr(record, "sets", None)) == (
A1401	assert record.getMessage() == "действующих наборов 201 — больше 200"
A1402	assert (found["locales"], found["crawl"]) == (None, True)
A1402	assert all("НЕ-ДЛЯ-ЖУРНАЛА" not in record.getMessage() for record in caplog.records)
A1402	assert found["locales"] == []
A1403	assert [one["version"] for one in found["sets"]] == [1, 2, 1]  # type: ignore[attr-defined]
A1403	assert (found["locales"], found["crawl"]) == (as_locales(PAIRS), False)
A1403	assert [one["version"] for one in found["sets"]] == [1, 3, 1]  # type: ignore[attr-defined]
A1403	assert (found["locales"], found["crawl"]) == (as_locales([["DE", "de"]]), True)
-	assert seen == ["repeatable read", "on"]
-	assert found["crawl"] is False
-	assert rules.can_crawl(role) is crawl
A1411	expect(isAuditForm(FORM)).toBe(true);
A1411	expect(isAuditForm(changed(['sets'], []))).toBe(true);
A1411	expect(isAuditForm(changed(['locales'], []))).toBe(true);
A1411	expect(isAuditForm(changed(['locales'], null))).toBe(true);
-	expect(isAuditForm(changed(path, value))).toBe(false);
-	expect(isAuditForm(null)).toBe(false);
-	expect(isAuditForm([FORM])).toBe(false);
-	expect(isAuditForm('form')).toBe(false);
-	expect(isAuditForm(Object.assign(() => undefined, FORM))).toBe(false);
-	await expect(getAuditForm()).resolves.toEqual(FORM);
-	expect(requests().map((r) => [r.method, r.path])).toEqual([['GET', '/api/audit-form']]);
-	expect(error).toBeInstanceOf(ApiError);
-	expect((error as ApiError).kind).toBe('not-service');
A1408	await expect(createAudit(BODY, 'k1')).resolves.toEqual(C31);
A1408	expect([sent?.method, sent?.path, sent?.init.body]).toEqual(['POST', '/api/audits', BODY]);
A1408	expect(sent?.headers.get('idempotency-key')).toBe('k1');
A1417	expect([twoHundred, shape].map((e) => (e as ApiError).kind)).toEqual([
A1408	expect(requests().map((r) => r.headers.get('idempotency-key'))).toEqual(['k1', null]);
A1410	expect((await failure(postJson(PATH, {}, anyBody))).reasons).toEqual(reasons);
A1410	expect((await failure(postJson(PATH, {}, anyBody))).reasons).toEqual([]);
-	expect([error.auditId, proxy.auditId]).toEqual([null, null]);
A1415	expect((await failure(postJson(PATH, {}, anyBody))).auditId).toBe(expected);
A1415	expect([without.auditId, scalar.auditId]).toEqual([null, null]);
A1417	expect(await postJson(PATH, {}, anyBody, { expect: 201 })).toEqual({ id: 1 });
A1417	expect([error.kind, error.status, error.message]).toEqual([
-	expect(await postJson(PATH, {}, anyBody)).toEqual({ id: 1 });
-	expect([value('Домен'), value('Запросы'), value('Набор проверок')]).toEqual(['', '', '']);
-	expect(checked('Режим')).toBeUndefined();
A1418	expect([
A1418	expect(checked('Видео в индексе Search Console')).toBe('нет');
A1418	expect([value('Страна и язык'), value('Предел страниц'), value('Набор проверок')]).toEqual([
A1418	expect(checked('Режим')).toBe('Экономный');
A1418	expect(screen.getByRole('switch', { name: 'без robots.txt' })).toBeChecked();
A1418	expect(checked('Карта сайта отправлена в Search Console')).toBe('да');
A1418	expect(checked('ИИ-боты по логам')).toBe('получают отказ');
A1418	expect([fresh.readDraft(), fresh.remembered()]).toEqual([EMPTY_DRAFT, null]);
A1418	expect(write.mock.calls.filter(([key]) => key !== KEY)).toEqual([]);
A1418	expect(open).not.toHaveBeenCalled();
A1418	expect(value('Домен')).toBe('site.example.test');
A1418	expect(signInPage()).not.toBeNull();
A1418	expect(readDraft()).toEqual(EMPTY_DRAFT);
A1418	expect(button(RETRY)).toBeEnabled();
A1418	expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
A1418	expect(
A1418	expect(signInPage()).toBeNull();
-	expect([sent().logs_ai_bots, sent().sc_sitemap_submitted]).toEqual(['served', null]);
-	expect(sent().logs_ai_bots).toBeNull();
-	expect(names.filter((name) => group(name).hasAttribute('aria-describedby'))).toEqual([]);
-	expect((field('Страна и язык') as HTMLInputElement).value).toBe(nameOf(BE[1] as Locale));
-	expect([sent().country, sent().language]).toEqual(['BE', 'fr']);
-	expect((field('Страна и язык') as HTMLInputElement).value).toBe(nameOf(first));
-	expect((field('Предел страниц') as HTMLInputElement).value).toBe('911');
-	expect(sent().page_limit).toBe(911);
-	expect(field('Набор проверок')).not.toHaveAttribute('aria-invalid', 'true');
-	expect(said(field('Набор проверок'))).toBe('');
-	expect(said(field('Набор проверок'))).toBe(NO_SET);
-	expect(launches()).toHaveLength(0);
-	expect(said(field('Набор проверок'))).toBe(NO_SET);
-	expect(said(field('Набор проверок'))).toBe('');
-	expect(screen.getByRole('region', { name: 'Новый аудит' })).toBeTruthy();
-	expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
-	expect([
-	expect(screen.getByText('без права обхода')).toBeTruthy();
-	expect(requests(FORM_PATH)).toHaveLength(2);
-	expect(requests(FORM_PATH)).toHaveLength(2);
-	expect(said(field('Набор проверок'))).toContain('набор снят в архив');
-	expect((await optionsOf('Набор проверок')).map((item) => item.textContent)).toEqual([
-	expect(requests(FORM_PATH)).toHaveLength(1);
-	expect(stale?.textContent).toContain('Сервис занят');
-	expect(field('Домен')).toBeTruthy();
-	expect(blanks).toHaveAttribute('aria-hidden', 'true');
-	expect(blanks?.children).toHaveLength(11);
-	expect(button(LAUNCH)).toBeDisabled();
-	expect(requests(FORM_PATH)[0]?.init.signal?.aborted).toBe(true);
A1408	expect(Object.keys(sentBody)).toEqual([
A1408	expect(sentBody).toEqual(FILLED);
A1408	expect(keyOf(sent)).toMatch(UUID);
A1408	expect(calls.onCreated).toHaveBeenCalledWith(C31);
A1408	expect(JSON.parse(String(bodyOf(launches()[0])))).toEqual(rest);
A1408	expect([first, second]).toEqual([expect.stringMatching(UUID), expect.stringMatching(UUID)]);
A1408	expect(second).not.toBe(first);
A1408	expect(calls.onCreated).toHaveBeenCalledTimes(2);
A1408	expect([parsed.priority_pages.length, parsed.queries.length]).toEqual([6, 100]);
A1408	expect(new TextEncoder().encode(sentBody).length).toBeLessThan(BODY_LIMIT_BYTES);
A1410	expect(said(field('Домен'))).toContain('домен — <b>без схемы</b>');
A1410	expect(said(field('Приоритетные страницы'))).toContain('страница 2: адрес не с этого домена');
A1410	expect(said(field('Страна и язык'))).toContain('язык — не из настройки');
A1410	expect(said(group('Режим'))).toContain('режим не выбран');
A1410	expect(said(field('Набор проверок'))).toContain('набор без активной версии');
A1410	expect(field('Домен').getAttribute('aria-invalid')).toBe('true');
A1410	expect([before(field('Набор проверок'), line), before(line, button(LAUNCH))]).toEqual([
A1410	expect(described.filter((words) => words.includes(text))).toEqual([]);
A1410	expect(status()).toContain('Аудит не создан — <i>поправьте поля</i>');
A1410	expect(rest()).toEqual(['незнакомое поле', 'общая причина']);
A1410	expect(document.body.querySelector('b, i')).toBeNull();
A1410	expect(document.activeElement).toBe(field('Домен'));
A1410	expect((field('Приоритетные страницы') as HTMLTextAreaElement).value).toBe('/a\n/b');
A1410	expect(document.activeElement).toBe(place());
A1410	expect(second).not.toBe(first);
A1410	expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
A1412	expect(status()).toContain(UNKNOWN);
A1412	expect(status()).toContain(NO_RESPONSE);
A1412	expect((field('Домен') as HTMLInputElement).value).toBe('site.example.test');
A1412	expect([keyOf(again), bodyOf(again)]).toEqual([keyOf(first), bodyOf(first)]);
A1412	expect(calls.onCreated).toHaveBeenCalledWith(C31);
A1413	expect(status()).toContain(UNKNOWN);
A1413	expect(status()).toContain('Сервис занят');
A1413	expect(button(RETRY)).toBeDisabled();
A1413	expect(button(RETRY)).toBeDisabled();
A1413	expect(new Set(launches().map(keyOf)).size).toBe(1);
A1413	expect(status()).toContain(UNKNOWN);
A1413	expect(status()).toContain(text);
A1413	expect(button(RETRY)).toBeEnabled();
A1413	expect(new Set(launches().map(keyOf)).size).toBe(1);
A1414	expect(button(RETRY)).toBeEnabled();
A1414	expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
A1414	expect(keyOf(second)).not.toBe(keyOf(first));
A1414	expect((JSON.parse(String(bodyOf(second))) as { queries: string[] }).queries).toEqual([
A1415	expect(status()).toContain('Такой аудит уже идёт');
A1415	expect(status()).not.toContain(UNKNOWN);
A1415	expect(calls.onOpen).toHaveBeenCalledWith(17);
A1415	expect((field('Домен') as HTMLInputElement).value).toBe('site.example.test');
A1415	expect(status()).toContain('Такой аудит уже идёт');
A1415	expect(screen.queryByRole('button', { name: /Открыть аудит/ })).toBeNull();
A1416	expect(status()).toContain('Запусков слишком много — подождите');
A1416	expect(status()).not.toContain(UNKNOWN);
A1416	expect(button(RETRY)).toBeDisabled();
A1416	expect([keyOf(again), bodyOf(again)]).toEqual([keyOf(first), bodyOf(first)]);
A1417	expect(requests(FORM_PATH)).toHaveLength(2);
A1417	expect(screen.getByText('Предел — 389 страниц, robots.txt соблюдается')).toBeTruthy();
A1417	expect(screen.queryByRole('switch', { name: 'без robots.txt' })).toBeNull();
A1417	expect(screen.getByText('robots.txt — не ваша роль')).toBeTruthy();
A1417	expect(status()).toContain(text);
A1417	expect(status()).not.toContain(UNKNOWN);
A1417	expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
A1417	expect(second).not.toBe(first);
A1410	expect(said(target)).toContain(`причина поля ${name}`);
A1410	expect(document.activeElement).toBe(input);
A1410	expect(rest()).toEqual([]);
-	expect(screen.getByRole('status').children).toHaveLength(0);
-	expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
-	expect([said(field('Домен')), status()]).toEqual(['', '']);
-	expect([status(), rest()]).toEqual(['', []]);
A1409	expect(launches()).toHaveLength(1);
A1409	expect(button(LAUNCH)).toHaveAttribute('data-loading');
-	expect(launches()).toHaveLength(2);
-	expect(screen.getByText(NO_SETS)).toBeInTheDocument();
-	expect(button(LAUNCH)).toBeDisabled();
-	expect(requests(FORM_PATH)).toHaveLength(2);
-	expect(screen.queryByText(NO_SETS)).toBeNull();
-	expect(button(LAUNCH)).toBeEnabled();
-	expect(field('Домен')).toHaveValue('site.example.test');
-	expect((await optionsOf('Набор проверок')).map((item) => item.textContent)).toEqual([
-	expect(requests(FORM_PATH)).toHaveLength(1);
-	expect(requests(FORM_PATH)).toHaveLength(2);
-	expect(screen.queryByText(NO_SETS)).toBeNull();
-	expect(requests(FORM_PATH)).toHaveLength(2);
-	expect(screen.getByText('Опубликован: версия 2')).toBeInTheDocument();
-	expect(screen.getByText(NO_SETS)).toBeInTheDocument();
-	expect(field(SET)).toHaveValue('');
-	expect(said(field(SET))).toBe(NO_SET);
-	expect(launches()).toHaveLength(0);
-	expect(field(SET)).toHaveValue('альфа, версия 2');
-	expect(said(field(SET))).toBe('');
-	expect(field(SET)).toHaveValue('');
-	expect(said(field(SET))).toBe(NO_SET);
-	expect(launches()).toHaveLength(0);
-	expect(field(SET)).toHaveValue('Набор А, версия 3');
A1406	expect(before(order[index] as Element, element)).toBe(true);
A1406	expect(await options('Страна и язык')).toEqual([pairLabel(0), pairLabel(1), pairLabel(2)]);
A1406	expect(await options('Страна и язык')).toEqual(['DE — de', 'UA — uk', 'GB — en']);
A1406	expect(await options('Набор проверок')).toEqual(['Набор А, версия 3', 'Набор Б, версия 1']);
A1406	expect(said(field('Набор проверок'))).toContain('Сайт целиком');
A1406	expect(screen.queryByText('Сайт целиком')).toBeNull();
A1406	expect(labels(group('Режим'))).toEqual(['Срочный', 'Экономный']);
A1406	expect(within(group('Режим')).queryByRole('radio', { checked: true })).toBeNull();
A1406	expect(labels(group(name))).toEqual(values);
A1406	expect((checked as HTMLInputElement).labels?.[0]?.textContent).toBe('не отмечено');
A1406	expect(said(field('Запросы'))).toContain('не заданы — возьмутся из шаблонов настроек');
A1406	expect(said(field('Конкуренты'))).toContain('не заданы — возьмутся из ответов платформ');
A1406	expect(screen.queryByText('не заданы — возьмутся из шаблонов настроек')).toBeNull();
A1406	expect(screen.queryByText('не заданы — возьмутся из ответов платформ')).toBeNull();
A1406	expect(said(field('Запросы'))).toContain('не заданы — возьмутся из шаблонов настроек');
A1406	expect((field('Предел страниц') as HTMLInputElement).value).toBe('389');
A1406	expect(await options('Предел страниц')).toEqual(['263', '389', '911']);
A1406	expect(screen.getByRole('switch', { name: 'без robots.txt' })).not.toBeChecked();
A1406	expect(screen.queryByText('Предел — 389 страниц, robots.txt соблюдается')).toBeNull();
A1406	expect(screen.getByText('Предел — 389 страниц, robots.txt соблюдается')).toBeTruthy();
A1406	expect(screen.queryByRole('textbox', { name: 'Предел страниц' })).toBeNull();
A1406	expect(screen.queryByRole('switch', { name: 'без robots.txt' })).toBeNull();
A1406	expect(screen.getByText(line)).toBeTruthy();
A1406	expect((field('Набор проверок') as HTMLInputElement).value).toBe(`${name}, версия 1`);
A1406	expect(screen.getByText(description)).toBeTruthy();
A1406	expect(document.body.querySelector('b, img')).toBeNull();
A1411	expect(screen.getByText(line)).toBeTruthy();
A1411	expect(button(LAUNCH)).toBeDisabled();
A1411	expect(button(LAUNCH)).toBeDisabled();
A1411	expect(screen.queryByRole('textbox', { name: 'Домен' })).toBeNull();
A1411	expect(screen.getByRole('status').textContent).toBe(words.api.noResponse);
A1411	expect(screen.queryByRole('textbox', { name: 'Домен' })).toBeNull();
A1411	expect(requests(FORM_PATH)).toHaveLength(2);
A1411	expect(field('Домен')).toBeTruthy();
A1411	expect(screen.getByRole('status').textContent).toBe(detail);
A1411	expect(button(RETRY)).toBeEnabled();
A1411	expect(screen.queryByRole('textbox', { name: 'Домен' })).toBeNull();
-	expect(button(RETRY)).toBeDisabled();
-	expect(button(RETRY)).toBeDisabled();
-	expect(button(RETRY)).toBeEnabled();
-	expect(screen.getByRole('status').textContent).toBe(words.api.notService);
-	expect(button(RETRY)).toBeEnabled();
A1419	expect([crit(pages), crit(competitors), crit(queries)]).toEqual([true, false, true]);
A1419	expect(said(field('Приоритетные страницы'))).toContain('страниц 7 из 6 — больше предела');
A1419	expect(crit(screen.getByText('страниц 6 из 6'))).toBe(false);
A1419	expect(requests(CREATE_PATH)).toHaveLength(1);
A1407	expect(said(field('Набор проверок'))).toBe('Выберите набор проверок');
A1407	expect(requests(CREATE_PATH)).toHaveLength(0);
A1407	expect(screen.queryByText('Выберите набор проверок')).toBeNull();
A1407	expect((JSON.parse(String(sent?.init.body)) as { queries: string[] }).queries).toEqual([
A1407	expect((field('Запросы') as HTMLTextAreaElement).value).toBe('один\nдва');
-	expect(create.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
-	expect(screen.queryByRole('table', { name: 'Аудиты' })).toBeNull();
-	expect(requests(CURRENT_PATH)).toHaveLength(listed);
-	expect(field('Домен')).toBeTruthy();
A1409	expect(launches()).toHaveLength(1);
A1409	expect(screen.getByRole('heading', { name: 'Аудит № 31 · site.example.test' })).toBeTruthy();
A1409	expect(statuses()).toContain(CREATED);
A1409	expect(client()?.getQueryData(['audit', 31])).toEqual(C31);
A1409	expect(requests(CARD_PATH)).toHaveLength(0);
-	expect(screen.getByRole('table', { name: 'Аудиты' })).toBeTruthy();
-	expect(statuses()).not.toContain(CREATED);
-	expect(screen.getByRole('heading', { name: 'Аудит № 31 · site.example.test' })).toBeTruthy();
-	expect(statuses()).not.toContain(CREATED);
-	expect(screen.getByRole('table', { name: 'Аудиты' })).toBeTruthy();
-	expect(client()?.getQueryData(['audit', 31])).toBeUndefined();
-	expect(statuses()).not.toContain(CREATED);
-	expect(statusLines()).toEqual([UNKNOWN]);
-	expect(new Set(launches().map(keyOf)).size).toBe(1);
-	expect(statuses()).toContain(CREATED);
-	expect(statusLines()).toEqual(['Запусков слишком много — подождите']);
-	expect(button(RETRY)).toBeDisabled();
-	expect([keyOf(again), bodyOf(again)]).toEqual([keyOf(first), bodyOf(first)]);
-	expect((field('Домен') as HTMLInputElement).value).toBe('');
-	expect(statusLines()).toEqual([]);
-	expect((field('Домен') as HTMLInputElement).value).toBe('site.example.test');
-	expect(statusLines()).toEqual([]);
-	expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
-	expect(statusLines()).toEqual([UNKNOWN, 'Сервис занят — повторите']);
-	expect(statusLines()).toEqual([UNKNOWN]);
A1409	expect(client()?.getQueryData(['audit', 31])).toBeUndefined();
A1409	expect(screen.getByRole('table', { name: 'Аудиты' })).toBeTruthy();
A1409	expect(statuses()).not.toContain(CREATED);
-	expect(screen.getByRole('heading', { name: 'Вход' })).toBeTruthy();
-	expect([readDraft(), remembered()]).toEqual([EMPTY_DRAFT, null]);
A1409	expect((field('Домен') as HTMLInputElement).value).toBe('second.example.test');
A1409	expect(screen.queryByRole('heading', { name: 'Вход' })).toBeNull();
A1409	expect(requests(ME_PATH)).toHaveLength(asked);
A1409	expect(late.client()?.getQueryData(['audit', 31])).toBeUndefined();
A1409	expect(statuses()).not.toContain(CREATED);
A1409	expect(said(field('Домен'))).not.toContain('домен — без схемы');
A1409	expect(screen.queryByText('домен — без схемы')).toBeNull();
A1418	expect(remembered()).not.toBeNull();
A1418	expect([readDraft(), remembered()]).toEqual([EMPTY_DRAFT, null]);
A1418	expect([readDraft(), remembered()]).toEqual([EMPTY_DRAFT, null]);
-	expect(sent).not.toBeNull();
-	expect(requests(ME_PATH).length).toBeGreaterThan(asked);
-	expect([readDraft().domain, remembered()]).toEqual(['second.example.test', sent]);
-	expect(launches()).toHaveLength(1);
-	expect(button(LAUNCH)).toBeTruthy();
-	expect(said(field('Домен'))).not.toContain('домен — без схемы');
A1418	expect(readDraft()).toBe(EMPTY_DRAFT);
A1418	expect(readDraft()).toBe(next);
A1418	expect(readDraft()).toBe(EMPTY_DRAFT);
A1418	expect(remembered()).toBeNull();
A1418	expect([readDraft(), remembered()]).toEqual([typed, sent]);
A1418	expect([readDraft(), remembered()]).toEqual([EMPTY_DRAFT, null]);
A1418	expect(readDraft()).toBe(EMPTY_DRAFT);
A1418	expect(readDraft()).toBe(EMPTY_DRAFT);
A1418	expect(write).not.toHaveBeenCalled();
A1418	expect(open).not.toHaveBeenCalled();
A1418	expect(localStorage).toHaveLength(0);
A1418	expect(sessionStorage).toHaveLength(0);
A1408	expect(first.key).toMatch(UUID);
A1408	expect(second.key).toMatch(UUID);
A1408	expect(second.key).not.toBe(first.key);
A1408	expect(remembered()).toEqual({ key: second.key, body: '{"a":1}' });
A1408	expect(launch('{}').key).toBe('00000000-0000-4000-8000-000000000001');
A1414	expect(remembered()).toBeNull();
A1410	expect(remembered()).toBeNull();
-	expect(remembered()).toBe(current);
A1409	expect(remembered()).toBe(current);
-	expect(lastUnsure()).toBeNull();
-	expect(lastUnsure()).toBe(SAID);
-	expect(lastUnsure()).toBeNull();
-	expect(lastUnsure()).toBeNull();
-	expect(lastUnsure()).toBeNull();
-	expect(lastUnsure()).toBe(SAID);
A1407	expect(lines('один\n\n  \t\nдва')).toEqual(['один', 'два']);
-	expect(lines(' один \r\nдва\rтри')).toEqual([' один ', 'два', 'три']);
-	expect(lines(' \nодин')).toEqual(['один']);
-	expect(lines('')).toEqual([]);
A1407	expect(rewrite('один\n\n  \t\nдва\n')).toBe('один\nдва');
A1408	expect(Object.keys(body(FILLED, CRAWL))).toEqual([...KEYS, 'set_id']);
A1408	expect(body(FILLED, CRAWL)).toEqual({
A1408	expect(Object.keys(sent)).toEqual([
A1408	expect(sent).not.toHaveProperty('page_limit');
A1408	expect(sent).not.toHaveProperty('ignore_robots');
A1408	expect(body(EMPTY_DRAFT, CRAWL)).toEqual({
A1419	expect(count('a\nb\n\n', 2)).toEqual({ count: 2, most: 2, over: false });
A1419	expect(count('a\nb\nc', 2)).toEqual({ count: 3, most: 2, over: true });
A1419	expect(count('', 0)).toEqual({ count: 0, most: 0, over: false });
A1406	expect(pairName({ country: 'DE', language: 'de' })).toBe(`${region} — ${language}`);
A1406	expect(pairName({ country: 'UA', language: 'uk' })).toBe('UA — uk');
-	expect(pairName({ country: 'UA', language: 'uk' }, null)).toBe('UA — uk');
-	expect(pairName({ country: 'GB', language: 'en' }, Silent)).toBe('GB — en');
A1412	expect(settled(error)).toBe(false);
A1410	expect(settled(error)).toBe(true);
-	expect(
-	expect(place([])).toEqual({ at: {}, rest: [], first: null });
-	expect(outcomeOf(server(400, 'audit-refused'), NOW)).toEqual({
-	expect(outcomeOf(server(409, 'same-audit', { auditId: 7 }), NOW)).toEqual({
-	expect(outcomeOf(server(422, 'invalid'), NOW)).toEqual({ kind: 'said', text: 'текст invalid' });
-	expect(outcomeOf(server(503, 'busy'), NOW)).toEqual({
-	expect(outcomeOf(many, NOW)).toEqual({
```

Примеры спеки (`delivery/active/spec.md`): A1400 A1401 A1402 A1403 A1404 A1405 A1406 A1407 A1408 A1409 A1410 A1411 A1412 A1413 A1414 A1415 A1416 A1417 A1418 A1419 A1428 A1429.

Привязаны к примерам: **A1400 A1401 A1402 A1403 A1405 A1406 A1407 A1408 A1409 A1410 A1411 A1412 A1413 A1414 A1415 A1416 A1417 A1418 A1419 A1429**. Остальные 133 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 133

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 5a02734 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 38 code (+7 outside breakers §3.4) / +4671/-33 (net +4638) |
| commits | 21 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 — после вершины проверки код не менялся |
| harness_hardened | yes — backend/tests/test_api_audit_form.py (новый оракул), backend/tests/test_audits_form.py (новый оракул), frontend/src/api/auditForm.test.ts (новый оракул), frontend/src/audits/CreatePage.draft.test.tsx (новый оракул) |
| implement_retries | 4, все — красным тестом вперёд, по чтению экрана: исход 429 и 503 после ухода с формы; строка «создан» после возврата с карточки; форма не узнавала о шаге раздела наборов рядом; снятый набор оставался выбранным (L526) |
| verify_fails_before_green | 0 — CI запроса ещё не шёл: запрос открывает ведущая |
| est_token_or_cost | n/a |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Сдача

Сдача 2026-12-15 — исполнитель. Основа — вершина вечерней очереди `5a02734`; вердикт, READY и файлы
подписи необратимого ставит ведущая своим коммитом поверх.

- Перенос `delivery/active/` → `delivery/archive/2026-12-15-ch3-11-create-form/` одним коммитом, `.gitkeep`
  остался; уроки — L526 и L527 в `archive/INDEX.md` (номера — от ведущей).
- Чтение r4 — экран и сервер: «да» на `19cedc6d`, обе необязательные находки закрыты красным тестом и
  правкой; после неё код формы не менялся.
- Гейт на коммите исполнителя: 2 ошибки — READY и подпись необратимого, обе ставит ведущая; предупреждение
  — A1428: таблицы адресов рамы ещё нет.
- Подпись необратимого — владелец, 2026-12-15, строка объявления та же.
- Порядок: раньше Ч3.9в; до неё «Запустить» отвечает 405, первый выкат — когда в main обе.
- Наблюдение §13.1 — до 2026-12-23, сигнал — `observe_signal` в STATUS.
- После слияния, 2026-12-16, отдельно: поимённый прогон порч экрана и порчи маршрута `api/audit_form.py`;
  находка — тестом следующей поставки.
- Убрано: сценарии проб и порч, журналы прогонов и черновики в репозиторий не входят. Ветки и копии
  поставки снимаю после слияния.
