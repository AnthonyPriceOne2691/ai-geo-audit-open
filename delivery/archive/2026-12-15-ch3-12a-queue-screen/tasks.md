# Tasks — Ч3.12а «Экран „Аудиты“: текущая очередь» (`ch3-12a-queue-screen`)

По слову владельца 2026-12-14 (новый режим): критерии и примеры — `spec.md`, у каждого примера —
тест; номер в имени теста — только по строке спеки. Примеры среза а — A800, A801, A802, A805,
A806, A809, A811 и A855. Проб в браузере у а нет (спека, L236).

## Критерий → тесты

| Пример | Тест (`файл::имя`) |
|---|---|
| A800 | src/api/audits.test.ts::A800: `L_cur` и `L_fin` — данные, в `L_fin` «готов» со 100 и без `finished_at` |
| A800 | src/api/audits.test.ts::A800: годный случай — %s |
| A800 | src/api/audits.test.ts::A800: порча — %s |
| A801 | src/audits/QueuePage.test.tsx::A801: `GET /api/audits?view=current&page=1&limit=100` — один запрос |
| A802 | src/App.test.tsx::A855: с пропуском и `L_cur` — те же строки, что у экрана «Аудиты» (A802) |
| A802 | src/audits/QueuePage.test.tsx::A802: колонки, строки в порядке ответа, подпись ячейки — заголовок колонки |
| A802 | src/audits/QueuePage.test.tsx::A802: полосы — у № 21, 23, 17, 9, 15 и 16; у № 25, 19, 12 и 11 полосы нет |
| A802 | src/audits/QueuePage.test.tsx::A802: № %s — ячейки «Статус» и «Готов к» |
| A802 | src/audits/QueuePage.test.tsx::A802: № 12 — «Экономный», под доменом «en» и «GB» |
| A802 | src/audits/QueuePage.test.tsx::A802: № 21 — сайт, язык и страна, режим, статус с этапом и полосой, время |
| A805 | src/audits/QueuePage.test.tsx::A805: пустой `current` — одна строка, ячейка на все колонки, слова пустоты |
| A806 | src/audits/QueuePage.test.tsx::A806: заготовка, обрыв, тишина 30 с, 502, 401, `busy` без срока, два нажатия |
| A809 | src/audits/format.test.ts::A809: значения нет — прочерк |
| A809 | src/audits/format.test.ts::A809: пояс Asia/Tokyo — день, время и год по поясу браузера |
| A809 | src/audits/format.test.ts::A809: пояс `UTC` — день, месяц и время, без года |
| A809 | src/audits/format.test.ts::A809: прошлый год — с годом |
| A811 | src/audits/StatusCell.test.tsx::A811: строка исключения — в `frontend/UI_RULES.md` |
| A811 | src/audits/StatusCell.test.tsx::A811: схема %s, %s — белого и чёрного библиотеки нет |
| A811 | src/audits/StatusCell.test.tsx::A811: схема %s, %s — заливка `%s` на `sunken` |
| A811 | src/audits/StatusCell.test.tsx::A811: схема %s, %s — слово, текст, подложка, контраст |
| A855 | src/App.test.tsx::A855: без пропуска — вход, запросов `/api/audits` нет |
| A855 | src/App.test.tsx::A855: новая отрисовка `App` — клиент кэша тот же объект (L231) |
| A855 | src/App.test.tsx::A855: с пропуском и `L_cur` — те же строки, что у экрана «Аудиты» (A802) |
| A855 | src/App.test.tsx::A855: с пропуском и пустым `current` — «Аудиты» первым, над заглушкой |

## Тесты без номера

Строки спеки их не называют; что держит каждый — в описании PR («Без номера»).

- src/api/audits.test.ts::вид, страница и размер — из разобранных значений; запрос один
- src/api/audits.test.ts::край — данные: %s
- src/api/audits.test.ts::не по договору: %s
- src/api/audits.test.ts::пустой вид `current` образцов — данные, ответ на запрос экрана «Аудиты»
- src/api/audits.test.ts::сигнал отменён до запроса — запроса нет, отмена как есть
- src/audits/QueuePage.test.tsx::строка во всю ширину — с левого края (правило таблиц)
