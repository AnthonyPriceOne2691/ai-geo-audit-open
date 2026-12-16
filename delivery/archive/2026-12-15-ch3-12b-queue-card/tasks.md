# Tasks — Ч3.12б «Опрос, завершённые и карточка» (`ch3-12b-queue-card`)

По слову владельца 2026-12-14 (новый режим): критерии и примеры — `spec.md`, у каждого примера —
тест; номер в имени теста — только по строке спеки. Примеры б1 и б2 — A803, A804, A807, A808,
A810, A813–A820, A829, A850 и A852–A854.

- A810 и A829 — ещё и проба в браузере (спека, столбец примера): строка в `verify-report.md`,
  «Исполнение рисковых путей». Правило переноса A829 держит тест без номера — правило с диска,
  `AuditPage.test.tsx` «…переносятся по любому знаку»; сам перенос виден только в браузере.
- A806 — пример а; здесь — правило опроса под ним (`poll.ts`).
- A812 и A857 — б3 «Адреса и меню», своей сдачей после Ч1.11 (спека, «Мера и разрез»).

## Критерий → тесты

| Пример | Тест (`файл::имя`) |
|---|---|
| A803 | src/audits/QueuePage.test.tsx::A803: `L_cur` — «В работе 3 из 4» и числа по каждому статусу |
| A803 | src/audits/QueuePage.test.tsx::A803: все нули — «В работе 0 из 4»; `queue.limit` `null` — «В работе 0» |
| A804 | src/audits/QueuePage.test.tsx::A804: 100 из 130 — «Показаны 1–100 из 130»; 100 из 100 — ни подписи, ни кнопок |
| A806 | src/audits/poll.test.ts::A806: данных ещё нет — опроса нет, и при сбое до данных тоже |
| A807 | src/audits/QueuePage.poll.test.tsx::A807: до 5-й секунды запросов нет; на 5-й и на 10-й — по одному |
| A807 | src/audits/QueuePage.poll.test.tsx::A807: одни ждущие и одни идущие — на 5-й секунде; ни тех ни других — на 60-й |
| A807 | src/audits/QueuePage.poll.test.tsx::A807: опрос → 403 `signed-out` — экран входа, за минуту ни одного запроса |
| A807 | src/audits/QueuePage.poll.test.tsx::A807: сеть пропала и появилась — сверх часов ни одного `/api/audits` |
| A807 | src/audits/QueuePage.poll.test.tsx::A807: скрытая вкладка 30 с — ни одного; после возврата — на ближайшем такте |
| A807 | src/audits/QueuePage.poll.test.tsx::A807: строка правила опроса — в `UI_RULES.md`, «Отказы на экране» |
| A807 | src/audits/poll.test.ts::A807: %s — %s мс |
| A808 | src/api/client.test.ts::A808: 503 busy, Retry-After %s — срок %s |
| A808 | src/audits/QueuePage.poll.test.tsx::A808: `busy` до данных — на 19-й секунде «Повторить запрос» не нажимается |
| A808 | src/audits/QueuePage.poll.test.tsx::A808: обрыв опроса — строки на месте, строка сбоя и повтор в `status` |
| A808 | src/audits/QueuePage.poll.test.tsx::A808: опрос отвечает незнакомым `status` — строки на месте, слова «не сервис» |
| A808 | src/audits/QueuePage.poll.test.tsx::A808: опрос → 429 прокси без заголовка — следующий запрос через 60 с |
| A808 | src/audits/QueuePage.poll.test.tsx::A808: опрос → `busy`, Retry-After %s — запрос в срок, не раньше |
| A808 | src/audits/QueuePage.poll.test.tsx::A808: опрос → `busy`, Retry-After %s — срока нет, следующий через 60 с |
| A808 | src/audits/QueuePage.poll.test.tsx::A808: опрос → `busy`, Retry-After 20 — на 19-й с запроса нет, на 20-й — один |
| A808 | src/audits/QueuePage.poll.test.tsx::A808: пропуска нет в адресе, документе и `console`; ответов в `console` нет |
| A808 | src/audits/format.test.ts::A808: «ЧЧ:ММ» в поясе браузера — 16:20 |
| A808 | src/audits/poll.test.ts::A808: 429 прокси без заголовка — через 60 с |
| A808 | src/audits/poll.test.ts::A808: `busy` без годного срока — через 60 с, и без идущих и ждущих тоже |
| A808 | src/audits/poll.test.ts::A808: `busy` с Retry-After %s — через %s мс |
| A810 | src/audits/QueuePage.test.tsx::A810: домен — одной строкой не шире токена, лишнее — «…»; исключение — в правилах |
| A810 | src/audits/QueuePage.test.tsx::A810: таблица, ячейки «№», «Сайт» и «Действия», домен — с классами правил |
| A810 | src/audits/QueuePage.test.tsx::A810: телефон — без шапки; номер и сайт сверху, пары с подписью, действие широко |
| A813 | src/layers.test.ts::A813: %s — код не 0, правило одно — audits-layer |
| A813 | src/layers.test.ts::A813: исходное дерево — код 0, модули src/audits/ правило видит |
| A814 | src/audits/QueuePage.test.tsx::A814: «Завершённые» и «Дальше» — по запросу на шаг; за 30 с — ни одного |
| A814 | src/audits/QueuePage.test.tsx::A814: «Текущие» — `view=current&page=1` и опрос по часам |
| A814 | src/audits/QueuePage.test.tsx::A814: из 130 «Дальше» — `view=current&page=2&limit=100`, опрос — её |
| A814 | src/audits/QueuePage.test.tsx::A814: обрыв на «Дальше» — прежние страница и подпись, строка сбоя и повтор |
| A814 | src/audits/QueuePage.test.tsx::A814: пустая страница 2 при `total` 100 — страница 1, один запрос, без пустоты |
| A814 | src/audits/QueuePage.test.tsx::A814: страница 2 в пути, затем «Текущие» — поздний ответ не показан |
| A814 | src/audits/poll.test.ts::A814: «Завершённые» не опрашиваются |
| A815 | src/audits/QueuePage.test.tsx::A815: `total` 40, страница 2 — «Дальше» выключена |
| A815 | src/audits/QueuePage.test.tsx::A815: колонки и № 60 по `L_fin`, страница 2 из 3 |
| A815 | src/audits/QueuePage.test.tsx::A815: на первой «Назад» выключена; на последней — «Показаны 41–57 из 57» |
| A815 | src/audits/QueuePage.test.tsx::A815: пустые «Завершённые» — одна ячейка на все колонки |
| A815 | src/audits/QueuePage.test.tsx::A815: № 59, 58, 57, 56 — длительность; № 41 — последней, с прочерками |
| A815 | src/audits/format.test.ts::A815: %s с — «%s» |
| A816 | src/theme/theme.test.tsx::A816: белого и чёрного библиотеки нет — в правилах только переменные токенов |
| A816 | src/theme/theme.test.tsx::A816: подпись под курсором — ink под (hover: hover), при касании — под (hover: none) |
| A816 | src/theme/theme.test.tsx::A816: тема ставит классы карточке, бегунку и подписям переключателя |
| A816 | src/theme/theme.test.tsx::A816: тень карточки и бегунка — токеном своей схемы, значения — по образцу вида |
| A817 | src/api/audits.test.ts::A817: годный случай — %s |
| A817 | src/api/audits.test.ts::A817: карточка № 21 — `GET /api/audits/21`, путь от `/api/`, запрос один |
| A817 | src/api/audits.test.ts::A817: образец `C(%s)` — данные |
| A817 | src/api/audits.test.ts::A817: порча — %s |
| A818 | src/audits/AuditPage.test.tsx::A818: ход, причина; страница и запрос буквами; отметки, набор, предел, время |
| A819 | src/audits/AuditPage.test.tsx::A819: карточка № 8 → 404 — текст сервера и «К аудитам»; повтора и опроса нет |
| A819 | src/audits/QueuePage.test.tsx::A819: «К аудитам» — «Завершённые», страница 2; адрес страницы не меняется |
| A819 | src/audits/QueuePage.test.tsx::A819: «Открыть» № 21 — карточка на месте списка, список не опрашивается |
| A820 | src/audits/AuditPage.test.tsx::A820: `C(%s)` — на 5-й запроса нет, на 60-й — один |
| A820 | src/audits/AuditPage.test.tsx::A820: «в очереди» — запрос на 5-й секунде |
| A820 | src/audits/AuditPage.test.tsx::A820: «в работе» — запрос на 5-й; «готов» — отклонение, 30 с без запросов |
| A820 | src/audits/AuditPage.test.tsx::A820: «отменён» — длительность без отклонения, за 60 с запросов нет |
| A820 | src/audits/AuditPage.test.tsx::A820: прошедший прогноз — «— задерживается»; без прогноза — «прогноз: —» |
| A820 | src/audits/format.test.ts::A820: прогноз впереди — «10.12, 18:00»; прошёл — «10.12, 16:00 — задерживается» |
| A820 | src/audits/poll.test.ts::A820: `C(%s)` — %s |
| A850 | src/audits/QueuePage.test.tsx::A850: подпись значения на телефоне — 11 px токеном, `faint`, 600, прописные |
| A850 | src/theme/theme.test.tsx::A850: шапка — подложка sunken, текст faint, 600, прописные; кегль, разрядка — токены |
| A852 | src/audits/AuditPage.test.tsx::A852: `launched_by` `null` — прочерк |
| A852 | src/audits/AuditPage.test.tsx::A852: роль словом, почты нет — «Запустил: Руководитель» |
| A852 | src/audits/AuditPage.test.tsx::A852: с почтой — почта из ответа как есть |
| A852 | src/audits/AuditPage.test.tsx::A852: у «кто я» каждой роли одни и те же ответы дают одно и то же |
| A853 | src/audits/AuditPage.test.tsx::A853: заготовка; обрыв — слова клиента и повтор, опроса нет; повтор |
| A853 | src/audits/AuditPage.test.tsx::A853: обрыв опроса и `busy` — данные на месте, строка сбоя; удача снимает |
| A854 | src/audits/AuditPage.test.tsx::A854: `C(done)` — создан, взят в работу и закончен |
| A854 | src/audits/AuditPage.test.tsx::A854: `C(queued)` с `after_hang` — «Вернулся после зависания» |
| A854 | src/audits/AuditPage.test.tsx::A854: `C(queued)` — место, без взятия, пустые списки, боты — отказ |
| A854 | src/audits/AuditPage.test.tsx::A854: `C(running)` — режим, язык, время, страницы, запросы, отметки |

## Тесты без номера

Строки спеки их не называют; что держит каждый — в описании PR («Без номера»).

- src/api/client.test.ts::409 in-progress с повтором, Retry-After: 5 — срок 5
- src/api/client.test.ts::503 busy без заголовка — срока нет
- src/api/client.test.ts::отказ без повтора с Retry-After: 30 — срока нет
- src/audits/AuditPage.test.tsx::домен, страницы, запросы и конкуренты переносятся по любому знаку
- src/audits/AuditPage.test.tsx::другая карточка до своего ответа не показывает данных прежней
- src/audits/AuditPage.test.tsx::опрос → `busy` со сроком: до него кнопка не нажимается, после — да
- src/audits/AuditPage.test.tsx::первый ответ `busy` со сроком — «Повторить запрос» не раньше срока
- src/audits/AuditPage.test.tsx::путь страницы, который не раскодировался, — как пришёл
- src/audits/AuditPage.test.tsx::уход с карточки до ответа отменяет её запрос
- src/audits/QueuePage.poll.test.tsx::опрос → `busy` со сроком: до него кнопка не нажимается, после — да
- src/audits/QueuePage.poll.test.tsx::те же данные опроса: обрыв в 16:21:10 — «последнее обновление в 16:21»
- src/audits/QueuePage.test.tsx::`busy` со сроком на «Дальше»: до него кнопка не нажимается, после — запрос
- src/audits/QueuePage.test.tsx::обрыв «Текущих», повтор удался; «Завершённые» до ответа — заготовка, без сбоя
- src/audits/QueuePage.test.tsx::по ячейке на колонку своего вида; полосы — `sunken` со скруглением метки
- src/audits/QueuePage.test.tsx::повтор после обрыва на «Дальше»: до ответа строка на месте, кнопка в загрузке
- src/audits/QueuePage.test.tsx::пустая страница 1 при `total` 3 — она же последняя: один запрос, без пустоты
- src/audits/QueuePage.test.tsx::сбой до данных: текст переносится при любой ширине, на телефоне — и значения
- src/audits/QueuePage.test.tsx::снова «Открыть» № 21 через 4,999 с — без запроса; через 5 с — запрос
- src/audits/QueuePage.test.tsx::срок ровно «сейчас» — без «задерживается»
- src/audits/format.test.ts::%s с — «%s»
- src/audits/format.test.ts::%s — кодом процента
- src/audits/format.test.ts::не раскодировался — как пришёл, но знак направления в нём — кодом процента
- src/audits/format.test.ts::пояс Asia/Tokyo — часы по поясу браузера
- src/audits/format.test.ts::прогноз 0 или `null`, факт `null` — отклонения нет
- src/audits/format.test.ts::прогноза нет — прочерк; прогноз ровно «сейчас» — без «задерживается»
- src/audits/format.test.ts::путь раскодирован в текст
- src/audits/format.test.ts::факт %s с, прогноз %s с — «%s»
- src/audits/poll.test.ts::%s: при идущих — 5 с, без идущих и ждущих — 60 с
- src/audits/poll.test.ts::`busy` со сроком — срок; без срока — 60 с; у «в работе» и «на паузе» одинаково
- src/audits/poll.test.ts::данных ещё нет — опроса нет, и при сбое до данных тоже
- src/audits/poll.test.ts::прочий сбой — по статусу: «в работе» — 5 с, «на паузе» — 60 с
- src/audits/poll.test.ts::у «готов» опроса нет и при сбое со сроком
- src/theme/theme.test.tsx::строка в ячейке не переносится; у ячейки тела — классом: на телефоне таблица экрана его снимает
