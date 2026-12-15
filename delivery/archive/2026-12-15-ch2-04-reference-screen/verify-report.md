# Verify report — Ч2.4 «Экран справочника и порогов»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T14:07:28Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T14:17:47Z: yes — чтение риска, «да» r4 на `8f135b6`;
код вершины сдачи тот же (patch-id `c598ff018afd`); `vitest`, `tsc` и проба в Chrome зелёные, числа — ниже.
Подпись необратимого — владельца, на тот же текст объявления; перенесена побайтно по его слову
2026-12-15T14:17:26Z.

## Ревью рисковых мест

Чтение r4: 2026-12-14 на `6f6f63f`, 2026-12-15 на `de1c58c` (дифф `b897a95..de1c58c`) и на `8f135b6` —
разница перекладки на вершину Ч2.3 с экраном «Аудиты»; «да», открытых замечаний нет.

- **деньги** — риска нет, потому что денежного кода в диффе нет: класс поднял код права
  `billing` в отрицательном случае `rights.test.tsx` — `useRight('billing')` у вошедшего без
  этого права даёт «нет». Цен, платежей и сумм экран справочника не читает и не пишет.
- **безопасность** — что может сломаться: правка справочника без права. Где держится:
  - `useRight` (`session/rights.ts`) берёт права только из кэша `['me']` ворот сеанса, своего
    запроса нет; до «кто я» и после `client.clear()` — «нет» (A1653);
  - `Workspace` в `App.tsx` отдаёт `canEdit` в `ReferencePage`, без права нет `EditBar`. Это
    только вид, решает сервер: 403 `permission` экран показывает текстом сервера, без повтора
    и перечитывания (A1657 К8, `ReferencePage.test.tsx`); 403 `signed-out` — конец сеанса по
    правилу Ч1.10а;
  - запросы — общими `getJson` и `postJson`; код проверки в пути — `encodeURIComponent`
    (`getCheck`); ответы — охранниками `exactly`, `isNumber`, `listOf` (`api/shape.ts`):
    лишний ключ или не тот вид — отказ разбора;
  - тексты сервера и причины отказа выводятся узлами React (`RefusalBox` и `Stale` в
    `theme/refusal.tsx`), разметки строкой нет; тексты причин достаёт `failureOf` из списка
    `ApiError.reasons`;
  - причины и срок `Retry-After` у отказа с `retry` читает клиент Ч2.3: правки `api/client.ts` в
    диффе нет.
- **производительность** — риска нет, потому что кода экрана класс не касается: в общем диффе запроса его
  поднял `re.compile` в `reports/cells.py` и `reports/readback.py` поставки Ч5.6а, разбор — в её отчёте.
- **интеграция** — риска нет, потому что новых внешних вызовов нет: класс поднял `urllib.parse.unquote`
  книги Ч5.6а, разбор строки. Экран ходит только в свой API — `getJson` и `postJson`.
- **новый модуль** — `reference/`, `api/reference.ts`, `api/shape.ts`, `api/failure.ts`,
  `session/rights.ts`, `theme/refusal.tsx`, `theme/table.tsx`. Что может сломаться: двойная
  запись, запись поверх чужой правки и старая таблица под видом новой. Где держится:
  - `useWrite` (`api/failure.ts`) ставит флаг `sending` до запроса: второй шаг в пути не уходит;
  - тело записи несёт `expected` (`ChangeBody`) — номер справочника, который видел человек;
    «уже изменено» — `remedyOf` предлагает перечитать, правка молча не пишется;
  - справочник не перечитался после записи или «Обновить» — `Stale` говорит об этом над прежними
    данными; `expected` остаётся прежним, и следующая запись получит «уже изменено», а не
    затрёт чужую;
  - сервер занят — повтор чтения не раньше срока `Retry-After`: `useReading` (`api/failure.ts`)
    считает его от `errorUpdatedAt` запроса; кнопка таблицы, карточки и `Stale` до срока не
    нажимается, в срок уходит один запрос (A1657, три теста). Новое открытие карточки срок не
    ждёт — это новый запрос человека (`decisions.md`);
  - сбой одной карточки не виден на другой: у `CheckCardView` `key` — код проверки;
  - числа сравнивает `compareDecimal` (`reference/edit.ts`) строками цифр, без `Number`; порог и
    долю всё равно судит сервер;
  - готовый экран «Аудиты» тронут одной строкой разметки: шапка таблицы — общей `TableHead`, те же
    подписи в том же порядке; его тесты не правлены, запросов и состояния правка не касается;
  - слой `src/reference/` берёт только себя, `api/`, `theme/` и `words.ts` — правило
    `reference-screen` в `.dependency-cruiser.cjs`.
- **цепочка гейтов** — класс гейт не поднимает (`scripts/lint/` и `.dependency-cruiser.cjs` вне
  радиуса), но правка есть: добавлено правило `reference-screen`, ни одно не снято и не
  ослаблено; `scripts/lint/adapted.json` описывает то же правило.

## Исполнение рисковых путей

`runtime_paths` в STATUS — `frontend/src/`: раскладку таблицы справочника на ширине телефона
(ярусы с подписями колонок) и в двух схемах jsdom не видит.

- `frontend/src/` — проба в Chrome без окна, сценарий вне git: копия вершины `8f135b6`
  (`git archive`), заглушка API на фикстурах тестов (`test/audits.ts`, `test/reference.ts`),
  Vite копии и Chrome со своим профилем — только на 127.0.0.1; судит вид, нажатий не судит (L264 не
  применим): «Сохранить» заглушка отвечает готовым отчётом, чтобы экран перечитал справочник.
  Команда — `node probes.mjs 9294 http://127.0.0.1:5194/ <итоги> 204 8194`; окно центра, нагрузка на
  старте 15,6, давление памяти 2, свободно не ниже 36 %, код 0, своих процессов после — 0;
  at=2026-12-15T14:12:24Z–2026-12-15T14:12:41Z. Семнадцать проверок, все сошлись:
  - 1440 × 900 и 390 × 844, светлая и тёмная схема: страница не шире окна;
  - на 390 таблица справочника — ярусами: шапки нет, подпись колонки (`::before` = `data-label`)
    у 36 ячеек из 36, ни одна не выходит за окно; на 1440 — шапка есть, подписей нет;
  - справочник в правке — то же на обеих ширинах и в обеих схемах;
  - сбой перечитывания после «Сохранить» — «Не обновилось…» и «Повторить запрос» над таблицей и в
    карточке 92 видны, в окне и друг на друга не заходят; «занято» со сроком — кнопка не
    нажимается, «временно недоступен» — нажимается;
  - ошибок и предупреждений в консоли, исключений страницы нет.
  Снимков 16; на 390 в обеих схемах просмотрены глазами главная страница и оба места сбоя.
- Проба видит и экран «Аудиты» над разделом: на 390 его таблица обрезана краем карточки. Так было и
  до этой поставки: вид этого экрана на телефоне — следующая поставка его полосы.
- Вершина `8f135b6` целиком: `vitest run` — 34 файла, 785 passed и 1 expected fail из 786,
  at=2026-12-15T14:12:18Z; `tsc --noEmit` — код 0, at=2026-12-15T14:12:22Z.
- Оракул сборки — на копии `3c621e1`: `vite build`, затем `node scripts/check-dist.mjs` — проверено 6
  файлов, код 0; at=2026-12-14T11:29:08Z. На вершине сдачи его гоняет джоба `frontend`.

## Assertion digest (ревью ожиданий, не кода)

База: `23d67c3` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **300**, из них без ссылки на пример спеки:
**48**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A1661	expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
A1661	expect(requests(REFERENCE_PATH)).toEqual([]);
A1661	expect(within(stub).getByRole('heading', { level: 1 }).textContent).toBe(SERVICE_NAME);
A1661	expect(section.compareDocumentPosition(stub)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
A1661	expect(stub.contains(section)).toBe(false);
A1661	expect(titles.slice(0, 2)).toEqual([TITLE, REFERENCE]);
A1661	expect(requests(REFERENCE_PATH)).toHaveLength(1);
A1661	expect(menus).toEqual([]);
A1661	expect(window.location.href).toBe(address);
A1657	expect(error.reasons).toEqual(list);
A1657	expect([error.serverKind, error.message]).toEqual(['rejected', REJECTED.detail]);
A1657	expect(error.reasons).toEqual([]);
A1657	expect([error.serverKind, error.message]).toEqual(['rejected', REJECTED.detail]);
A1657	expect(new ApiError('no-response', 'нет').reasons).toEqual([]);
A1657	expect(failureOf(server(kind, 60))).toEqual({
A1657	expect(failureOf(new Error('Сбой'))).toEqual({ ...other, text: 'Сбой' });
A1657	expect(failureOf('строка')).toEqual({ ...other, text: 'строка' });
A1657	expect(minutesOf(seconds)).toBe(minutes);
A1657	expect(result.current).toBe(0);
A1657	expect(vi.getTimerCount()).toBe(0);
A1657	expect(result.current).toBe(120);
A1657	expect(result.current).toBe(119);
A1657	expect(result.current).toBe(1);
A1657	expect(result.current).toBe(0);
A1657	expect(vi.getTimerCount()).toBe(0);
A1657	expect(result.current).toBe(60);
A1657	expect(result.current).toBeNull();
A1657	expect(result.current).toBe('Сбой один');
A1657	expect(result.current).toBe('Сбой два');
A1657	expect(linesOf(failure)).toEqual(lines);
A1657	expect(remedyOf(failure)).toBe(remedy);
A1658	expect(step.calls).toHaveLength(1);
A1658	expect(result.current.pending).toBe(true);
A1658	expect(result.current.pending).toBe(false);
A1658	expect(result.current.refused).toBeNull();
A1657	expect(refused?.failure.kind).toBe('busy');
A1657	expect(refused?.until).toBe((refused?.at ?? 0) + 60_000);
A1657	expect(step.calls).toHaveLength(2);
A1657	expect(result.current.refused?.until).toBeNull();
A1657	expect(result.current.refused).toBeNull();
A1657	expect(() => act(() => result.current.retry())).not.toThrow();
A1657	expect(result.current.pending).toBe(false);
A1657	expect(result.current).toEqual({ left: 60, blocked: blocks });
A1657	expect(result.current).toEqual({ left: 0, blocked: false });
A1657	expect(result.current).toEqual({ left: 0, blocked: false });
A1650	expect(isReference(clone(REFERENCE_F))).toBe(true);
A1650	expect(isReference(clone(NOT_LOADED_F))).toBe(true);
A1650	expect(isReference(edited)).toBe(true);
A1650	expect(isReference({ ...clone(NOT_LOADED_F), checks: clone(REFERENCE_F.checks) })).toBe(false);
A1650	expect(isReference(body)).toBe(false);
A1650	expect(error).toBeInstanceOf(ApiError);
A1650	expect([(error as ApiError).kind, (error as ApiError).message]).toEqual([
A1650	await expect(getReference()).resolves.toEqual(REFERENCE_F);
A1650	expect(requests().map((seen) => `${seen.method} ${seen.path}`)).toEqual(['GET /api/reference']);
A1651	expect(isCheckCard(clone(CARD_92))).toBe(true);
A1651	expect(isCheckCard(clone(ROW_92))).toBe(false);
A1651	expect(isCheckCard({ ...clone(CARD_92), error: null })).toBe(false);
A1651	expect(isCheckCard({ ...clone(CARD_92), extra: '' })).toBe(false);
A1651	await expect(getCheck('92')).resolves.toEqual(CARD_92);
A1651	expect(requests().map((seen) => seen.path)).toEqual([
A1655	expect(isReport({ lines: ['92 · доля: 7 → 8', 'редакция 1 → 2'], number: 2 })).toBe(true);
A1655	expect(isReport({ lines: [], number: 1 })).toBe(true);
A1655	expect(isReport({ lines: [1], number: 2 })).toBe(false);
A1655	expect(isReport({ lines: [], number: '2' })).toBe(false);
A1655	expect(isReport({ lines: [], number: 2, written: true })).toBe(false);
A1650	expect([isCount(0), isCount(3), isCount(-1), isCount(1.5), isCount('1')]).toEqual([
A1650	expect([isNumber(1), isNumber(0), isNumber(2.5)]).toEqual([true, false, false]);
A1650	expect([isText(''), isText(1)]).toEqual([true, false]);
A1650	expect([maybe(null), maybe('a'), maybe(undefined), maybe(1)]).toEqual([
A1650	expect([texts([]), texts(['a']), texts(['a', 1]), texts('a')]).toEqual([
A1650	expect([source('file'), source('edit'), source('File'), source(null)]).toEqual([
A1650	expect([isWordMap({}), isWordMap({ a: 'б' }), isWordMap({ a: 1 }), isWordMap(null)]).toEqual([
A1650	expect([isWordMap(['б']), isWordMap('б')]).toEqual([false, false]);
A1650	expect(pair({ a: '1', b: '2' })).toBe(true);
A1650	expect(pair({ b: '2', a: '1' })).toBe(true);
A1650	expect(pair({ b: '2' })).toBe(false);
A1650	expect(pair({ a: '1' })).toBe(false);
A1650	expect(pair({ a: '1', b: '2', c: '3' })).toBe(false);
A1650	expect(pair({ a: '1', c: '2' })).toBe(false);
A1650	expect(pair({ a: '1', b: 2 })).toBe(false);
A1650	expect([pair(null), pair([]), pair('ab')]).toEqual([false, false, false]);
A1650	expect(within(section).getByText('Редакция 1 · из файла от 30.11.2026')).toBeInTheDocument();
A1650	expect(head.map((cell) => cell.textContent)).toEqual(COLUMNS);
A1650	expect(await rows()).toEqual(ROWS_F);
A1650	expect(classes.table).toMatch(/\S/);
A1650	expect(within(section).getByRole('table')).toHaveClass(String(classes.table));
A1650	expect(row.map((cell) => cell.getAttribute('data-label'))).toEqual(COLUMNS);
A1651	expect(await within(card).findByText(CARD_92.norm)).toBeInTheDocument();
A1651	expect(within(card).getByText(CARD_92.error)).toBeInTheDocument();
A1651	expect(within(card).getByText(CARD_92.recommendation)).toBeInTheDocument();
A1651	expect(within(card).getByRole('heading', { level: 3 }).textContent).toBe('92 · Образец второй');
A1651	expect(card.querySelector('b')).toBeNull();
A1651	expect(screen.queryByRole('region', { name: 'Карточка проверки 92' })).toBeNull();
A1651	expect(await rows()).toEqual(ROWS_F);
A1651	expect(requests(CARD)).toHaveLength(1);
A1651	expect(await within(first).findByText(CARD_92.norm)).toBeInTheDocument();
A1651	expect(within(card).queryByText(CARD_92.norm)).toBeNull();
A1651	expect(await within(card).findByText(CARD_93.norm)).toBeInTheDocument();
A1651	expect(within(card).getByRole('heading', { level: 3 }).textContent).toBe('93 · Образец третий');
A1651	expect(requests(CARD_93_PATH)).toHaveLength(1);
A1650	expect(line.textContent).toMatch(/^Редакция 2 · правка от 14\.12\.2026, \d{2}:\d{2}$/);
A1650	expect(line.textContent).toMatch(/^Редакция 3 · из файла от 14\.12\.2026, \d{2}:\d{2}$/);
A1650	expect(line.textContent).toMatch(/^Редакция 2 · правка от 14\.12\.2026, \d{2}:\d{2}$/);
A1650	expect(said).toContain('0,5–90');
-	expect(screen.getByRole('status')).toHaveTextContent('Спрашиваем справочник…');
-	expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
-	expect(said).toHaveAttribute('role', 'status');
-	expect(within(section).queryByText(/^Не обновилось/)).toBeNull();
-	await waitFor(() => expect(retry).toHaveAttribute('data-loading', 'true'));
-	expect(said).toHaveTextContent('Сервис временно недоступен — повторите позже');
-	expect(await rows()).toEqual(ROWS_F);
-	expect(requests(REFERENCE_PATH)).toHaveLength(2);
-	expect(within(section).queryByRole('button', { name: RETRY })).toBeNull();
-	expect(within(view).getByRole('status')).toHaveTextContent('Спрашиваем справочник…');
-	expect(within(view).queryByRole('button', { name: RETRY })).toBeNull();
-	expect(await within(view).findByText(CARD_92.norm)).toBeInTheDocument();
-	expect(within(view).queryByRole('button', { name: RETRY })).toBeNull();
-	expect(await within(card).findByText('Такого адреса нет')).toBeInTheDocument();
-	await waitFor(() => expect(retry).toHaveAttribute('data-loading', 'true'));
-	expect(within(card).getByText('Такого адреса нет')).toBeInTheDocument();
-	expect(await within(card).findByText(CARD_92.norm)).toBeInTheDocument();
-	expect(requests(CARD)).toHaveLength(2);
-	expect(within(card).queryByRole('button', { name: RETRY })).toBeNull();
-	expect(await screen.findByRole('button', { name: RETRY })).toBeInTheDocument();
-	expect(screen.getByText('Спрашиваем справочник…')).toBeInTheDocument();
-	expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
-	expect(await screen.findByText(CARD_92.norm)).toBeInTheDocument();
-	expect(requests(CARD)).toHaveLength(2);
-	expect(await within(first).findByText('Такого адреса нет')).toBeInTheDocument();
-	expect(within(card).getByRole('status')).toHaveTextContent('Спрашиваем справочник…');
-	expect(within(card).queryByText('Такого адреса нет')).toBeNull();
-	expect(within(card).queryByRole('button', { name: RETRY })).toBeNull();
-	expect(await within(card).findByText(CARD_93.norm)).toBeInTheDocument();
-	expect(screen.queryByRole('button', { name: AGAIN })).toBeNull();
-	expect(said.closest('[role="status"]')).not.toBeNull();
-	expect(screen.getByText('Сохранено: редакция 2')).toBeInTheDocument();
-	expect(await rows()).toEqual(ROWS_F);
-	expect(requests(REFERENCE_PATH)).toHaveLength(2);
-	await waitFor(() => expect(retry).toBeDisabled());
-	expect(screen.getByText(STALE)).toBeInTheDocument();
-	expect(requests(REFERENCE_PATH)).toHaveLength(3);
-	await waitFor(() => expect(screen.queryByText(/^Не обновилось/)).toBeNull());
-	expect(screen.queryByRole('button', { name: AGAIN })).toBeNull();
-	expect((await rows())[1]?.slice(5, 8)).toEqual(['Критично', 'все страницы', '8,25 %']);
-	expect(await screen.findByText(STALE)).toBeInTheDocument();
-	expect(screen.queryByRole('alert')).toBeNull();
-	expect(await rows()).toEqual(ROWS_F);
-	expect(await within(card).findByText(CARD_92.norm)).toBeInTheDocument();
-	expect(within(card).queryByRole('button', { name: AGAIN })).toBeNull();
-	expect(await within(card).findByText(STALE)).toBeInTheDocument();
-	expect(within(card).getByText(CARD_92.norm)).toBeInTheDocument();
-	expect(screen.getAllByText(/^Не обновилось/)).toHaveLength(1);
A1652	expect(line).toHaveAttribute('role', 'status');
A1652	expect(within(section).queryByRole('table')).toBeNull();
A1652	expect(within(section).queryByRole('button', { name: EDIT })).toBeNull();
A1653	expect(await rows()).toEqual(ROWS_F);
A1653	expect(edit !== null).toBe(can);
A1653	expect(screen.queryByRole('combobox')).toBeNull();
A1653	expect(options.map((option) => option.textContent)).toEqual([
A1653	expect(importance('92')).toHaveValue('important');
A1653	expect(field('92 · Доля')).toHaveValue('7');
A1653	expect(field('92 · max_seconds')).toHaveValue('4');
A1653	expect(field('92 · max_seconds')).toHaveAccessibleDescription('0,5–90 с');
A1653	expect(screen.queryByRole('textbox', { name: '91 · Доля' })).toBeNull();
A1654	expect(field('92 · Доля')).toHaveAccessibleDescription('Доля — больше 0 и не больше 100');
A1654	expect(screen.getByText('Вне пределов: от 0,5 до 90 с')).toBeInTheDocument();
A1654	expect(
A1654	expect(button(CHECK)).toBeDisabled();
A1654	expect(requests(PREVIEW)).toHaveLength(0);
A1654	expect(button(CHECK)).toBeDisabled();
A1654	expect(button(CHECK)).toBeDisabled();
A1654	expect(button(CHECK)).toBeEnabled();
A1654	await waitFor(() => expect(requests(PREVIEW)).toHaveLength(1));
A1654	expect(bodyOf(PREVIEW)).toEqual({
A1655	expect(items).toEqual(REPORT_F.lines);
A1655	expect(bodyOf(PREVIEW)).toEqual(TWO);
A1655	expect(requests(CHANGES)).toHaveLength(0);
A1655	expect(field('92 · Доля')).toBeDisabled();
A1655	expect(screen.queryAllByRole('listitem')).toHaveLength(0);
A1655	expect(field('92 · Доля')).toBeEnabled();
A1655	expect(field('92 · Доля')).toHaveValue('8,25');
A1655	expect(screen.queryByRole('status')).toBeNull();
A1655	expect(await screen.findByRole('status')).toHaveTextContent('Сохранено: редакция 2');
A1655	expect(requests(CHANGES)).toHaveLength(1);
A1655	expect(bodyOf(CHANGES)).toEqual(TWO);
A1655	expect(requests(REFERENCE_PATH)).toHaveLength(2);
A1655	expect((await rows())[1]?.slice(5, 8)).toEqual(['Критично', 'все страницы', '8,25 %']);
A1655	expect(screen.queryByRole('textbox')).toBeNull();
A1655	expect(screen.queryByRole('status')).toBeNull();
A1655	expect(screen.queryByRole('status')).toBeNull();
A1655	expect(requests()).toHaveLength(before);
A1655	expect(screen.queryByRole('textbox')).toBeNull();
A1655	expect(field('92 · Доля')).toHaveValue('7');
A1655	expect(importance('92')).toHaveValue('important');
A1655	expect(button(CHECK)).toBeDisabled();
A1655	expect(screen.queryByRole('alert')).toBeNull();
A1655	expect(requests()).toHaveLength(before);
A1656	expect(within(alert).getByText(CONFLICT.detail)).toBeInTheDocument();
A1656	expect(within(alert).getByText('Правки не сохранены')).toBeInTheDocument();
A1656	expect(requests(REFERENCE_PATH)).toHaveLength(2);
A1656	expect(screen.queryByRole('alert')).toBeNull();
A1656	expect(screen.queryByRole('textbox')).toBeNull();
A1656	expect(button(EDIT)).toBeEnabled();
A1657	expect(within(alert).getByText(REJECTED.detail)).toBeInTheDocument();
A1657	expect(reasons).toEqual(['Причина образца первая', 'Причина образца вторая']);
A1657	expect(field('92 · Доля')).toHaveValue('8,25');
A1657	expect(field('92 · Доля')).toBeEnabled();
A1657	expect(importance('92')).toHaveValue('critical');
A1657	expect(await screen.findByRole('alert')).toHaveTextContent(TOO_MANY_CHANGES.detail);
A1657	expect(screen.getByRole('timer').textContent).toBe('Можно снова через 2 мин');
A1657	expect(within(screen.getByRole('alert')).queryByRole('timer')).toBeNull();
A1657	expect(button(SAVE)).toBeDisabled();
A1657	expect(screen.getByRole('timer').textContent).toBe('Можно снова через 1 мин');
A1657	expect(button(SAVE)).toBeDisabled();
A1657	expect(button(SAVE)).toBeEnabled();
A1657	expect(screen.queryByRole('timer')).toBeNull();
A1657	await waitFor(() => expect(requests(CHANGES)).toHaveLength(2));
A1657	expect(alert).toHaveTextContent('Сервис занят — повторите через минуту');
A1657	expect(screen.getByRole('timer').textContent).toBe('Можно снова через 1 мин');
A1657	expect(again).toBeDisabled();
A1657	expect(button(CHECK)).toBeDisabled();
A1657	expect(again).toBeDisabled();
A1657	expect(again).toBeEnabled();
A1657	expect(requests(PREVIEW)).toHaveLength(2);
A1657	expect(bodyOf(PREVIEW, 1)).toEqual(TWO);
A1657	expect(screen.queryByRole('alert')).toBeNull();
A1657	expect(within(alert).getByText('Запись могла пройти — обновите страницу')).toBeInTheDocument();
A1657	expect(within(alert).getByText(PERMISSION.detail)).toBeInTheDocument();
A1657	expect(within(alert).queryByRole('button')).toBeNull();
A1657	expect(within(alert).queryByRole('list')).toBeNull();
A1657	expect(await screen.findByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
A1657	expect(screen.getByRole('status')).toHaveTextContent(/закончился — войдите снова/);
A1657	expect(screen.queryByRole('region', { name: TITLE })).toBeNull();
A1657	await waitFor(() => expect(again).not.toHaveAttribute('data-loading'));
A1657	expect(again).toBeDisabled();
A1657	expect(again).toBeDisabled();
A1657	expect(requests(path)).toHaveLength(asked);
A1657	expect(again).toBeEnabled();
A1657	await waitFor(() => expect(requests(path)).toHaveLength(asked + 1));
A1657	expect(screen.getByText(BUSY)).toBeInTheDocument();
A1657	expect(await rows()).toEqual(ROWS_F);
A1657	expect(screen.getByText(BUSY)).toBeInTheDocument();
A1657	expect(await screen.findByText(CARD_92.norm)).toBeInTheDocument();
A1657	expect(await screen.findByText(new RegExp(`^Не обновилось: ${BUSY} — `))).toBeInTheDocument();
A1657	await waitFor(() => expect(screen.queryByText(/^Не обновилось/)).toBeNull());
A1658	await waitFor(() => expect(button(CHECK)).toHaveAttribute('data-loading'));
A1658	expect(requests(PREVIEW)).toHaveLength(1);
A1658	await waitFor(() => expect(button(SAVE)).toHaveAttribute('data-loading'));
A1658	expect(requests(CHANGES)).toHaveLength(1);
A1658	expect(await screen.findByRole('status')).toHaveTextContent('Сохранено: редакция 2');
A1658	expect(requests(CHANGES)).toHaveLength(1);
A1659	expect(paths.filter((path) => path.includes(text))).toEqual([]);
A1659	expect(printed.includes(text)).toBe(false);
A1659	for (const text of texts) expect(stored.includes(text)).toBe(false);
A1660	expect(css).not.toMatch(/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(|oklch\(|box-shadow/i);
A1660	expect(colors.length).toBeGreaterThan(0);
A1660	expect(value).toMatch(/^(0|1px solid )?(var\(--audit-[a-z]+\))?$/);
A1660	expect(css).toContain('white-space: nowrap');
A1660	expect(css).toMatch(/@media \(max-width: 48em\)/);
A1660	expect(css).toContain('content: attr(data-label)');
A1654	expect(compareDecimal(a, b)).toBe(expected);
A1654	expect(formProblem(value)).toBe(words.reference.form);
A1654	expect(formProblem(value)).toBe(words.reference.tooFine);
A1654	expect(formProblem(value)).toBeNull();
A1654	expect(normalized(' 0,5 ')).toBe('0.5');
A1654	expect(formProblem(normalized('1,2,3'))).toBe(words.reference.form);
A1654	expect(shown('0.5')).toBe('0,5');
A1654	expect(problemOf(share(value), ROW_92)).toBe(expected);
A1654	expect(problemOf({ code: '91', field: 'share_percent', value: '5' }, ROW_91)).toBe(
A1654	expect(problemOf(seconds(value), ROW_92, { s: 'с' })).toBe(expected);
A1654	expect(problemOf(change, ROW_92)).toBe(words.reference.noParam);
A1654	expect(problemOf(seconds('100'), ROW_92, { s: '' })).toBe('Вне пределов: от 0,5 до 90');
A1654	expect(problemOf(seconds('100'), ROW_92)).toBe('Вне пределов: от 0,5 до 90 s');
A1654	expect(problemOf({ code: '92', field: 'importance', value: 'low' }, ROW_92)).toBeNull();
A1654	expect([...problemsOf(edits, [ROW_91, ROW_92], { s: 'с' })]).toEqual([
A1654	expect([...edits.values()]).toEqual([seconds('5')]);
A1654	expect(edits.size).toBe(0);
A1654	expect(edits.size).toBe(0);
A1654	expect([...edits.values()]).toEqual([share('0')]);
A1654	expect(withEdit(new Map(), seconds('4.'), ROW_92).size).toBe(1);
A1654	expect(withEdit(new Map(), share('7.0'), ROW_92).size).toBe(0);
A1654	expect(withEdit(new Map(), site, ROW_91).size).toBe(1);
A1654	expect(withEdit(new Map(), missing, ROW_92).size).toBe(1);
A1655	expect(changeBody(1, edits)).toEqual({
A1655	expect(Object.keys(changeBody(2, edits).changes[0] ?? {})).toEqual(['code', 'field', 'value']);
A1654	expect(words.reference).toMatchObject({
A1654	expect(words.reference.outside('0,5', '90', 'с')).toBe('Вне пределов: от 0,5 до 90 с');
A1650	expect(methodWord(code)).toBe(word);
A1650	expect(methodWord('manual')).toBe('manual');
A1650	expect(methodWord('constructor')).toBe('constructor');
A1650	expect(wordOf({ low: 'Низкий приоритет' }, 'toString')).toBe('toString');
A1650	expect(wordOf({ s: 'с', number: '' }, 's')).toBe('с');
A1650	expect(wordOf({ s: 'с', number: '' }, 'number')).toBe('');
A1653	expect(result.current).toBe(false);
A1653	expect(requests()).toHaveLength(0);
A1653	expect(result.current).toBe(true);
A1653	expect(other.result.current).toBe(false);
A1653	expect(result.current).toBe(false);
A1653	expect(result.current).toBe(true);
A1653	expect(result.current).toBe(false);
```

Примеры спеки (`delivery/active/spec.md`): A1650 A1651 A1652 A1653 A1654 A1655 A1656 A1657 A1658 A1659 A1660 A1661.

Привязаны к примерам: **A1650 A1651 A1652 A1653 A1654 A1655 A1656 A1657 A1658 A1659 A1660 A1661**. Остальные 48 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 48

## Harness metrics (this shipment)

<!-- scripts/delivery_metrics.py на вершине до сдачи; ручные поля — исполнитель -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 33 code (+9 outside breakers §3.4, с `INDEX.md` коммита сдачи — +10) / +3203/-23 (net +3180), база — вершина Ч2.3 |
| commits | 27 до сдачи и коммит сдачи |
| time_to_accepted_spec | 2.0h по скрипту: подпись владельца 2026-12-14T11:04:46Z |
| rework_after_done | 0 — сдача одна |
| harness_hardened | yes — frontend/src/App.test.tsx, frontend/src/api/failure.test.ts, frontend/src/api/reference.test.ts, frontend/src/reference/ReferencePage.test.tsx (новые оракулы) |
| implement_retries | 1 — выжившие порчи Stryker: редакция из файла без даты и лишний код; задуманное красное тестов не в счёте |
| verify_fails_before_green | 2 — чтение r4: сбой перечитывания не виден и сбой карточки переходит на другую; повтор чтения не ждёт срока. CI вершины сдачи ещё не было |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Убрано исполнителем 2026-12-15: свои Vite, заглушка и Chrome пробы — после окна живых процессов нет;
профиль Chrome, устаревшие бандлы. Рабочая копия, ветка и бандл вершины сдачи — до слова ведущей
«опубликовано».
