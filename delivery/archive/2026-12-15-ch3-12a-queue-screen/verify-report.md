# Verify report — Ч3.12а «Экран „Аудиты“: текущая очередь»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T09:54:06Z) — что прочла, у поля в `STATUS.md`

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T13:26:15Z на `f0ce3ee`: меньше спеки нет — примеры поставки с
тестами; чтение риска — „да“ четвёртой на `3c6585a`, код вершины тот же (patch-id совпал); дайджест
64/8 — подпись ведущей; CI 49542211752 — зелёный, кроме `delivery`: она ждала подписи владельца и
сдачи. Запрос общий с Ч3.9а: список отдаёт её api, экран его читает.

## Прогоны на вершине переноса

- Ветка стоит на main `f87a5cb` (в нём Ч1.10а): открытие — перед тестами, коммиты тестов и кода —
  те же правки, что в ветке до переноса (20 файлов, +1288/−6, дельта совпала пофайлово), перекладка
  на main — без конфликтов.
- Хуки обеих стадий и гейт поставки от `f87a5cb` — зелёные.
- Весь `vitest run` на коде вершины (`fdded1f`, 2026-12-15T12:35:51Z): 28 файлов, 569 тестов
  зелёные и 1 ожидаемо падающий; `tsc --noEmit -p .` и `eslint src` — код 0.
- Дайджест ниже прочтён до перекладки; на main утверждения те же построчно, другая только база.
- Две порчи, выжившие у Stryker и до переноса записанные «равнозначными», — заново до перекладки
  на main, на том же коде экрана, тем же набором (весь vitest, tsc, eslint файла):
  - зависимости прежнего эффекта `App.tsx` (`[]` → `["Stryker was here"]`) — красные два теста
    A387 в `gates.test.ts`, ратчет предупреждений eslint (L263);
  - `item.ready_at !== null` → `true` в `readyText` — TS2345 (`QueuePage.tsx:87`),
    `no-constant-binary-expression` и те же A387.
  Обе — «ловит гейт формы»; файл возвращён, дерево чистое.

## Assertion digest (ревью ожиданий, не кода)

База: `f87a5cbd5e668f0c3955ef063111234b453bcf05` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **64**, из них без ссылки на пример спеки:
**8**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A855	expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
A855	expect(listRequests()).toEqual([]);
A855	expect(screen.getAllByRole('heading')[0]?.textContent).toBe(TITLE);
A855	expect((await queue()).compareDocumentPosition(stub)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
A855	expect(within(stub).getByRole('heading', { level: 1 }).textContent).toBe(SERVICE_NAME);
A855	expect(within(stub).getByRole('radiogroup', { name: words.scheme.label })).toBeInTheDocument();
A855	expect(within(stub).getByRole('status')).toBeInTheDocument();
A855	expect(await within(await queue()).findByText(EMPTY)).toBeInTheDocument();
A855	expect(listRequests()).toEqual([LIST]);
A855	expect(menus).toEqual([]);
A855	expect(window.location.href).toBe(address);
A855	expect(shown.map(([id]) => id)).toEqual(ORDER);
A855	expect(await queueRows()).toEqual(shown);
A855	expect(new Set(mounted.mock.contexts).size).toBe(1);
A855	expect(listRequests()).toEqual([LIST]);
A800	expect([isAuditList(L_cur), isAuditList(L_fin)]).toEqual([true, true]);
A800	await expect(read(L_cur)).resolves.toEqual(L_cur);
A800	expect(isAuditList(list)).toBe(true);
A800	await expect(read(list)).resolves.toEqual(list);
A800	expect(isAuditList(list)).toBe(false);
A800	await expect(read(list)).rejects.toMatchObject(NOT_SERVICE);
-	expect(isAuditList(changed(path, value))).toBe(true);
-	expect(isAuditList(changed(path, value))).toBe(false);
-	await expect(fetchAuditList(query, new AbortController().signal)).resolves.toEqual(L_fin);
-	expect(requests().map((seen) => `${seen.method} ${seen.path}`)).toEqual([`GET ${path}`]);
-	await expect(list).resolves.toEqual(EMPTY_CURRENT);
-	expect(error).toBe(controller.signal.reason);
-	expect(requests()).toHaveLength(0);
A801	expect(listRequests()).toEqual(['GET /api/audits?view=current&page=1&limit=100']);
A802	expect(screen.getAllByRole('columnheader').map((th) => th.textContent)).toEqual(COLUMNS);
A802	expect(cells.map(([first]) => first?.textContent)).toEqual(ORDER);
A802	for (const line of cells) expect(line.map((cell) => cell.dataset.label)).toEqual(COLUMNS);
A802	expect(row(21)).toEqual({
A802	expect(bounds.map((name) => bar.getAttribute(name))).toEqual(['0', '100', '62']);
A802	expect((bar.firstElementChild as HTMLElement | null)?.style.width).toBe('62%');
A802	expect(row(id)).toMatchObject({ Статус: status, 'Готов к': [ready] });
A802	expect(names).toEqual([21, 23, 17, 9, 15, 16].map((id) => `Ход аудита № ${id}`));
A802	expect(row(12)).toMatchObject({ Режим: ['Экономный'], Сайт: ['n12.example.test', 'en', 'GB'] });
A805	expect(bodyRows()).toHaveLength(1);
A805	expect(cell.getAttribute('colspan')).toBe(`${screen.getAllByRole('columnheader').length}`);
-	expect((await screen.findByRole('cell', { name: EMPTY })).style.textAlign).toBe('left');
A806	await waitFor(() => expect(requests(CURRENT_PATH)).toHaveLength(1));
A806	expect(placeholders(container)).toHaveLength(3);
A806	expect(container.querySelector('.mantine-Skeleton-root, [data-animate]')).toBeNull();
A806	expect([placeholders(container).length, retry().hasAttribute('disabled')]).toEqual([0, false]);
A806	expect(requests(CURRENT_PATH)).toHaveLength(1);
A806	expect(retry()).toBeEnabled();
A806	await waitFor(() => expect(retry()).toBeDisabled());
A806	expect(retry()).toHaveAttribute('data-loading');
A806	expect(screen.getByRole('status')).toHaveTextContent(BUSY.detail ?? '');
A806	expect([requests(CURRENT_PATH).length, placeholders(container).length]).toEqual([5, 0]);
A806	expect([requests(CURRENT_PATH).length, screen.queryByRole('status')]).toEqual([5, null]);
A811	expect(inScheme(scheme, status).scheme).toBe(scheme);
A811	expect([label.style.color, label.style.backgroundColor]).toEqual([cssVar(text), cssVar(back)]);
A811	expect(contrast(...pair)).toBeGreaterThanOrEqual(4.5);
A811	expect(paint.join(';')).not.toMatch(/white|black/);
A811	expect(container.querySelector('.mantine-Badge-root, .mantine-Progress-root')).toBeNull();
A811	expect(inScheme(scheme, status).scheme).toBe(scheme);
A811	expect(paint).toEqual([cssVar('sunken'), cssVar(fill)]);
A811	expect(readFileSync(RULES, 'utf8')).toContain('«в работе — лазурь, как в образце»');
A809	expect(formatMoment('2026-12-10T16:20:05Z', now)).toBe('10.12, 16:20');
A809	expect(formatMoment('2025-11-03T08:07:00Z', now)).toBe('03.11.2025, 08:07');
A809	expect(formatMoment(null, now)).toBe('—');
A809	expect(formatMoment('2026-12-31T16:30:00Z', newYear)).toBe('01.01, 01:30');
```

Примеры спеки (`delivery/active/spec.md`): A23 A800 A801 A802 A803 A804 A805 A806 A807 A808 A809 A810 A811 A812 A813 A814 A815 A816 A817 A818 A819 A820 A821 A822 A823 A824 A825 A826 A827 A828 A829 A850 A851 A852 A853 A854 A855 A856 A857.

Привязаны к примерам: **A800 A801 A802 A805 A806 A809 A811 A855**. Остальные 8 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 8

## Без примера — откуда ожидание

Восемь утверждений без номера — шесть тестов из списка «Тесты без номера» в `tasks.md`:
- `isAuditList(changed(path, value))` → `true` и `false` — «край — данные: %s» и «не по договору:
  %s»: края проверки формы, которых строки A800 не держат (`id` 2^53 − 1, виды значений, время с
  долями секунды, лишними знаками и датой не из календаря). Годность — из договора списка в
  спеке; строк примеров у краёв нет.
- `fetchAuditList(…)` → `L_fin` и один `GET` — «вид, страница и размер — из разобранных значений;
  запрос один»: путь строит `listPath` через `URLSearchParams` — правило запроса A801 на других
  виде, странице и размере.
- `list` → `EMPTY_CURRENT` — «пустой вид `current` образцов — данные»: образец пустого списка
  (A805) сам годен по договору.
- `error` → `controller.signal.reason`, запросов 0 — «сигнал отменён до запроса»: отмену несёт
  сигнал кэша запросов (`getJson` с `signal`); спека её не называет.
- `style.textAlign` → `left` — «строка во всю ширину — с левого края»: правило таблиц
  `frontend/UI_RULES.md` («Таблицы»), спека его не повторяет.

## Ревью рисковых мест

Классы — гейт на диффе от `f87a5cb` (20 путей вне `delivery/`: 18 в `frontend/`, `README.md` и
`stryker.config.json`): новый модуль — `api/audits.ts`, `audits/QueuePage.tsx`,
`audits/StatusCell.tsx`, `audits/format.ts` и их тесты, `App.test.tsx`. Денег, пропуска, базы и
путей исполнения поставка не трогает. Строки — по коду вершины; держат — тесты `tasks.md` (CI,
джоба `frontend`). «Остаётся» — вывод по коду, пробой не проверено.

- `api/audits.ts`: ответ списка принимается только через `isAuditList` — каждое поле своей
  строкой (A800 и края). Сломается — экран покажет чужой ответ как данные или откажет годному.
  Путь — `listPath` из разобранных значений, запрос — `getJson` клиента Ч1.10а: пропуск уходит
  только к `/api/`.
- `audits/QueuePage.tsx`: свой повтор запроса выключен у клиента кэша; повтор — кнопкой, она в
  загрузке, пока идёт запрос, `refetch({ cancelRefetch: false })` — второе нажатие запроса не
  шлёт (A806). Текст сбоя до данных помнит `useFailureText`: библиотека стирает ошибку на новой
  попытке. Остаётся: до Ч3.12б список не обновляется сам, ключ `['audits', 'current', 1]` — без
  вида и страницы (их даёт б).
- `audits/StatusCell.tsx`: цвета — токены темы по таблице «Статус → цвет», `faint` на `sunken` у
  «в очереди» и «отменён»; контраст — A811. Домен, язык и страна выводятся текстом
  (`{item.domain}`), разметки из ответа нет — правило eslint A391.
- `audits/format.ts`: `formatMoment` — из чисел `Date` в поясе браузера, без `Intl`; год — только
  не текущий. Сломается — день у полуночи пояса и на стыке года (A809: Asia/Tokyo, новый год).
- `App.tsx`: экран стоит под воротами сеанса, над заглушкой; без пропуска запросов
  `/api/audits` нет (A855).
- **безопасность** — риска нет, потому что прав, секретов и паролей экран не трогает: класс поднимает код Ч3.9а из того же запроса;
  разобран в отчёте `2026-12-15-ch3-09a-list`.
- **транзакция БД** — риска нет, потому что к базе экран не ходит: класс поднимает код Ч3.9а из того же запроса;
  разобран в отчёте `2026-12-15-ch3-09a-list`.
- **производительность** — риска нет, потому что запрос один, на странице не больше ста строк: класс поднимает код Ч3.9а из того же запроса;
  разобран в отчёте `2026-12-15-ch3-09a-list`.
- **интеграция** — риска нет, потому что внешних вызовов экран не делает, только `/api/` своего сервера: класс поднимает код Ч3.9а из того же запроса;
  разобран в отчёте `2026-12-15-ch3-09a-list`.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base f87a5cbd5e668f0c3955ef063111234b453bcf05 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 20 code (+7 outside breakers §3.4) / +1288/-6 (net +1282) |
| commits | 11 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 — после verify работа не возвращалась; после него — только документы: подпись утверждений ведущей и прогоны на main |
| harness_hardened | yes — frontend/src/App.test.tsx (новый оракул), frontend/src/api/audits.test.ts (новый оракул), frontend/src/audits/QueuePage.test.tsx (новый оракул), frontend/src/audits/StatusCell.test.tsx (новый оракул) |
| implement_retries | 1 — после кода среза 3 пул раннера Stryker сменён на `forks` (`stryker.config.json`, коммит «Stryker гонит тесты в пуле forks»): в пуле `threads` сухой прогон краснел на тестах пояса (L482) |
| verify_fails_before_green | 1 — гейт порч TS на маке в пуле `threads`: сухой прогон красный, порчи не судились; после смены пула — 232 из 258. CI запроса — прогон 49542211752 на `f0ce3ee` (числа от ведущей): `tests`, `frontend`, `stack`, `gates`, `image-scan` зелёные; порчи TS — 233 из 258, самопроверка 10 из 10 на каждой доле; `delivery` красная по фазе — до сдачи |
| est_token_or_cost | n/a |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Сдача

Сдача 2026-12-15 — исполнитель, поверх подписи утверждений ведущей. Ветка стоит на main `f87a5cb`;
READY ставит ведущая на вершине сдачи.

- Перенос `delivery/active/` → `delivery/archive/2026-12-15-ch3-12a-queue-screen/` одним коммитом, `.gitkeep` остался; урок — L482 в
  `archive/INDEX.md` (номер — от ведущей).
- Наблюдение §13.1 — до 2026-12-22, сигнал — `observe_signal` в STATUS.
- CI запроса — прогон 49542211752 на `f0ce3ee` (числа от ведущей): `tests`, `frontend`, `stack`, `gates`, `image-scan` зелёные; порчи TS — 233 из 258, самопроверка 10 из 10 на каждой доле; `delivery` красная по фазе — до сдачи.
- Гейт на handoff, сухой прогон: 2 ошибки — подпись необратимого (окно владельца) и READY (ставит ведущая); 1 предупреждение — примеры Ч3.12б и следующих частей.
- Подпись необратимого — окном владельца на вершине сдачи (её кладёт ведущая).
- Убрано: сценарии проб и порч, журналы прогонов и черновики поставки в репозиторий не входят,
  путей на них в подписанных спеке и плане нет. Ветки и копию поставки снимаю после слияния.
