# Verify report — Ч3.12б «Опрос, завершённые и карточка»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T14:57:53Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T15:50:49Z на `b066783`: меньше спеки нет — примеры поставки с
тестами; чтение риска — «да» четвёртой на этой же вершине; дайджест 253/68 — подпись ведущей; vitest
43 файла из 43 на коде вершины. Полный набор на слиянии с main судит CI запроса.

## Прогоны на вершине

- Основа — сдача Ч2.5 `7d28ee5`, внутри — Ч3.12а, Ч2.3 и Ч2.4; что изменил перенос — в
  `decisions.md`. Тесты запрета переноса в ячейке, переноса сообщения во всю ширину и подписи
  яруса одной строкой — красными до правок.
- Хуки обеих стадий от основы — код 0 (`b092a66`, 2026-12-15T14:50:39Z).
- Весь `vitest run` на коде вершины (`b092a66`, 2026-12-15T15:00:13Z): 43 файла из 43, 1146
  зелёных и 1 ожидаемо падающий; `tsc --noEmit -p .` и `eslint src` — код 0.
- Порчи — 9, выживших у Stryker, и 4 ручные («пусто» по пустым `items`, а не по `total` 0; текст
  строки сбоя — две; кнопка без срока), каждая отдельно, файл возвращён побайтно. Выжившие — весь
  vitest, tsc и eslint файла: семь на `6d138f2`, снятие таймера и высота полосы — на `b092a66`;
  между ними — одна строка CSS и её тест. Ручные — тремя файлами тестов аудитов на `b092a66`:
  - 4 убиты тестами: «пусто» по пустым `items` — тест пустой страницы 1; текст строки сбоя только
    из памяти — A806, A808 и тесты «Дальше»; только из ошибки запроса — повтор после «Дальше»;
    кнопка без срока — тесты `Retry-After` при показанных данных;
  - 5 тестами экрана не ловятся, их держат гейты формы — `tsc`, у четырёх и `eslint`: константа в
    условии `bots`, `reason` и «задерживается», снятие таймера без `clearTimeout`, пустое начальное
    состояние текста сбоя (только `tsc`);
  - 3 равнозначны: строка ключа карточки (ключ уникален и без неё), пустой класс ячейки, край нуля
    отклонения (ноль вышел раньше, «0 %»);
  - 1 — вид: высота полосы заготовки, проверкой не держится. Весь набор с ней дал одно красное —
    A391 (`src/z14.test.ts`) по пределу 5 с при нагрузке машины 27; отдельным прогоном с той же
    порчей он и тесты экранов зелёные.

## Исполнение рисковых путей

`runtime_paths` в STATUS — `frontend/src/audits/`: раскладку таблицы на телефоне, обрезку домена и
перенос в карточке jsdom не видит — правила модулей CSS тесты читают с диска, вид — проба.

- `frontend/src/audits/`: прогнал `node b2-probe.mjs http://127.0.0.1:5291/ <образцы> <профиль>
  <снимки>` — Chrome без окна со своим профилем, `vite preview` сборки вершины `b092a66` только на
  127.0.0.1, ответы `/api/` — от пробы: аудиты — образцами `src/test/audits.ts`, справочник и
  наборы — выдуманными строками с длинным названием; сеть наружу закрыта резолвером Chrome
  (`--host-resolver-rules`);
  1440 × 900, 1280 × 800, 800 × 1000 и 390 × 844, светлая и тёмная схемы; увидел
  93 проверки из 93 — «да»:
  - список не шире окна, домен в 253 знака обрезан «…» по токену ширины;
  - на телефоне шапки нет, строка — гибкая с переносом, номер и сайт одной строкой сверху, пары с
    подписью 11 px прописными в одну строку, «Открыть» во всю ширину;
  - карточка не шире окна, домен, путь в 2048 знаков, запросы и конкуренты переносятся по любому
    знаку (`overflow-wrap: anywhere`);
  - пустые «Текущие» и «Завершённые» — строка во всю ширину, с левого края;
  - таблицы справочника и наборов рядом: на телефоне в ячейке перенос разрешён, длинное название —
    в несколько строк, таблица не выходит за окно; на столе строка не переносится;
  - сбой до данных — обрыв и «занят»: текст и «Повторить запрос» внутри карточки, по границам, а
    не по ширине документа; с прежним запретом переноса та же проверка видит обрезку.
  Сценарий пробы в репозиторий не входит. Сборка 2 с и пик 457 МБ, код 0, своих процессов
  после — 0, профиль снят; at=2026-12-15T14:59:56Z–2026-12-15T15:00:13Z.

## Assertion digest (ревью ожиданий, не кода)

База: `7d28ee5` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **253**, из них без ссылки на пример спеки:
**68**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A817	expect(isAuditCard(CARDS[status])).toBe(true);
A817	await expect(readCard(CARDS[status])).resolves.toEqual(CARDS[status]);
A817	expect(isAuditCard(card)).toBe(true);
A817	await expect(readCard(card)).resolves.toEqual(card);
A817	expect(isAuditCard(card)).toBe(false);
A817	await expect(readCard(card)).rejects.toMatchObject(NOT_SERVICE);
A817	expect(cardPath(21)).toBe(CARD_PATH);
A817	expect(requests().map((seen) => `${seen.method} ${seen.path}`)).toEqual([`GET ${CARD_PATH}`]);
A808	expect((await failure(getHealth())).retryAfter).toBe(seconds);
-	expect((await failure(getHealth())).retryAfter).toBe(5);
-	expect((await failure(getHealth())).retryAfter).toBeNull();
-	expect([error.retry, error.retryAfter]).toEqual([false, null]);
-	expect(asked()).toBe(1);
A818	expect(lines(card)).toEqual(
A818	expect(within(card).getByRole('progressbar')).toHaveAttribute('aria-valuenow', '35');
A818	expect(card.querySelectorAll('a, b, img')).toHaveLength(0);
A818	expect(card.textContent).not.toMatch(/%\)/);
-	expect(lines(card)).toContain('n21.example.test/%E0%A4%A');
A819	expect(screen.getByText(sample('not-found').body.detail ?? '')).toBeVisible();
A819	expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
A819	expect(requests('/api/audits/8')).toHaveLength(1);
A819	expect(onBack).toHaveBeenCalledTimes(1);
A820	expect(lines(card)).toEqual(
A820	expect(asked()).toBe(1);
A820	expect(asked()).toBe(2);
A820	expect(lines(screen.getByRole('region', { name: TITLE }))).toEqual(
A820	expect(asked()).toBe(2);
A820	expect(asked()).toBe(2);
A820	expect(asked()).toBe(1);
A820	expect(asked()).toBe(2);
A820	expect(lines(card)).toContain('Длительность: 50 мин; прогноз: 2 ч');
A820	expect(asked()).toBe(1);
A820	expect(lines(card)).toEqual(
A852	expect(lines(await shown(CARDS.running))).toContain('Запустил: Руководитель');
A852	expect(lines(card)).toContain(`Запустил: Руководитель, ${MAIL}`);
A852	expect(lines(await shown(CARDS.cancelled))).toContain('Запустил: —');
A852	expect(new Set(texts).size).toBe(1);
A852	expect(texts[0]).toContain(`Запустил: Руководитель, ${MAIL}`);
A853	expect(container.querySelectorAll('[aria-hidden="true"] span').length).toBeGreaterThan(0);
A853	expect(screen.queryByRole('status')).toBeNull();
A853	expect(screen.getByRole('status')).toHaveTextContent(words.api.noResponse);
A853	expect(asked()).toBe(1);
A853	expect([asked(), screen.queryByRole('status')]).toEqual([2, null]);
A853	expect(screen.getByRole('region', { name: TITLE })).toBeVisible();
A853	expect(status).toHaveTextContent(
A853	expect(within(status).getByRole('button', { name: RETRY })).toBeEnabled();
A853	expect(lines(card)).toContain('Готов к: 10.12, 18:00');
A853	expect(screen.getByRole('status')).toHaveTextContent(
A853	expect([asked(), screen.queryByRole('status')]).toEqual([4, null]);
A854	expect(lines(card)).toEqual(
A854	expect(within(card).getAllByRole('list')).toHaveLength(3);
A854	expect(lines(card)).toEqual(
A854	expect(lines(card)).not.toContain('Вернулся после зависания');
A854	expect(lines(await shown({ ...CARDS.queued, after_hang: true }))).toContain(
A854	expect(lines(await shown(CARDS.done))).toEqual(
-	expect(requests(PATH)[0]?.init.signal?.aborted).toBe(true);
-	expect(screen.getByRole('heading', { level: 2 })).toHaveTextContent(/^Аудит № 60$/);
-	expect(screen.queryByText('Запустил: Руководитель')).toBeNull();
-	expect(screen.getByRole('status')).toHaveTextContent(BUSY.detail ?? '');
-	expect(screen.getByRole('button', { name: RETRY })).toBeDisabled();
-	expect(screen.getByRole('button', { name: RETRY })).toBeEnabled();
-	expect(asked()).toBe(1);
-	expect(screen.getByRole('button', { name: RETRY })).toBeDisabled();
-	expect(asked()).toBe(2);
-	expect(screen.getByRole('button', { name: RETRY })).toBeEnabled();
-	expect(asked()).toBe(3);
-	expect(parseBlocks(css.toString('utf8')).get('.wrap')).toEqual({ 'overflow-wrap': 'anywhere' });
-	expect(await shown(CARDS.running)).toHaveClass(classes.wrap ?? 'нет wrap');
-	expect(audits()).toBe(1);
A807	expect(audits()).toBe(1);
A807	expect(audits()).toBe(2);
A807	expect(audits()).toBe(3);
A807	expect(audits()).toBe(1);
A807	expect(audits()).toBe(1);
A807	expect(audits()).toBe(1);
A807	expect(audits()).toBe(2);
A807	expect(audits()).toBe(1);
A807	expect(audits()).toBe(2);
A807	expect(audits()).toBe(2);
A807	expect(audits()).toBe(3);
A807	expect(audits()).toBe(4);
A807	expect(audits()).toBe(4);
A807	expect(audits()).toBe(4);
A807	expect(audits()).toBe(5);
A807	expect(screen.getByRole('button', { name: 'Войти' })).toBeInTheDocument();
A807	expect(screen.queryByText('n21.example.test')).toBeNull();
A807	expect(audits()).toBe(2);
A807	expect(requests().filter((seen) => seen.path === '/api/auth/renew')).toEqual([]);
A807	expect(section).toContain(
A808	expect(screen.getByRole('status')).toHaveTextContent(BUSY.detail ?? '');
A808	expect(retry()).toBeDisabled();
A808	expect([retry().hasAttribute('disabled'), audits()]).toEqual([false, 1]);
A808	expect([audits(), screen.getAllByText('n21.example.test').length]).toEqual([2, 1]);
A808	expect(within(screen.getByRole('status')).getByText(stale(BUSY.detail ?? ''))).toBeVisible();
A808	expect(audits()).toBe(2);
A808	expect(audits()).toBe(3);
A808	expect(audits()).toBe(2);
A808	expect(audits()).toBe(3);
A808	expect(audits()).toBe(2);
A808	expect(audits()).toBe(3);
A808	expect(audits()).toBe(2);
A808	expect(audits()).toBe(3);
A808	expect(audits()).toBe(11);
A808	expect(within(status).getByText(stale(words.api.noResponse))).toBeInTheDocument();
A808	expect(within(status).getByRole('button', { name: RETRY })).toBeEnabled();
A808	expect(status.contains(screen.getByRole('table'))).toBe(false);
A808	expect(screen.getByText('n21.example.test')).toBeInTheDocument();
A808	expect([audits(), screen.queryByRole('status')]).toEqual([13, null]);
A808	expect(within(screen.getByRole('status')).getByText(stale(words.api.notService))).toBeVisible();
A808	expect(screen.getByText('n21.example.test')).toBeInTheDocument();
A808	expect(seen.at(-1)?.headers.get('X-Access-Token')).toBe(token);
A808	expect(seen.filter((request) => request.path.includes(token))).toEqual([]);
A808	expect(document.documentElement.outerHTML).not.toContain(token);
A808	expect(spies.map((spy) => spy.mock.calls)).toEqual(methods.map(() => []));
-	expect(audits()).toBe(13);
-	expect(screen.getByRole('status')).toHaveTextContent(
-	expect([retry().hasAttribute('disabled'), audits()]).toEqual([true, 2]);
-	expect([retry().hasAttribute('disabled'), audits()]).toEqual([false, 3]);
A803	expect(before(line, screen.getByRole('table'))).toBe(true);
A803	expect(screen.getByText(`В работе 0 из 4 · ${ZEROS}`)).toBeInTheDocument();
A803	expect(screen.getByText(`В работе 0 · ${ZEROS}`)).toBeInTheDocument();
A804	expect([bodyRows().length, before(screen.getByRole('table'), shown)]).toEqual([100, true]);
A804	expect(screen.queryByText(/^Показаны /)).toBeNull();
A804	expect(screen.queryByRole('button', { name })).toBeNull();
A814	expect(listRequests()).toEqual(asked(CUR(1), FIN(1), FIN(2)));
A814	expect(listRequests()).toEqual(asked(CUR(1), FIN(1), CUR(1), CUR(1)));
A814	expect(listRequests()).toEqual(asked(CUR(1), CUR(2), CUR(2)));
A814	expect(screen.getByText('Показаны 101–130 из 130')).toBeInTheDocument();
A814	expect(requests(FIN(2))[0]?.init.signal?.aborted).toBe(true);
A814	expect(screen.queryByText('n60.example.test')).toBeNull();
A814	expect(screen.getByText('n21.example.test')).toBeInTheDocument();
A814	expect(segment('Текущие')).toBeChecked();
A814	expect(listRequests()).toEqual(asked(CUR(1), CUR(2), CUR(2), CUR(1)));
A814	expect([screen.queryByText(EMPTY), bodyRows().length]).toEqual([null, 100]);
-	expect(listRequests()).toEqual(asked(CUR(1)));
-	expect([screen.queryByText(EMPTY), bodyRows().length]).toEqual([null, 0]);
A814	expect(screen.getByText('Показаны 1–20 из 57')).toBeInTheDocument();
A814	expect(within(status).getByText(said)).toBeInTheDocument();
A814	expect(within(status).getByRole('button', { name: RETRY })).toBeEnabled();
A814	expect(window.location.href).toBe(address);
-	expect(within(screen.getByRole('status')).getByText(said)).toBeInTheDocument();
-	expect(button(RETRY)).toHaveAttribute('data-loading', 'true');
-	expect([screen.queryByRole('status'), screen.queryByText(said)]).toEqual([null, null]);
-	expect(screen.getByText('n60.example.test')).toBeInTheDocument();
-	expect([disabled(RETRY), requests(FIN(2)).length]).toEqual([[true], 1]);
-	expect([disabled(RETRY), requests(FIN(2)).length]).toEqual([[false], 1]);
-	expect([screen.queryByRole('status'), requests(FIN(2)).length]).toEqual([null, 2]);
-	expect(screen.getByRole('status')).toHaveTextContent(words.api.noResponse);
-	expect([placeholders(container).length, screen.queryByRole('status')]).toEqual([3, null]);
-	expect(widths()).toEqual([7, 7, 7]);
-	expect(new Set(paint)).toEqual(new Set([`${cssVar('sunken')} ${cssVar('radiusControl')}`]));
-	expect(widths()).toEqual([8, 8, 8]);
A815	expect(screen.getAllByRole('columnheader').map((th) => th.textContent)).toEqual(FIN_COLUMNS);
A815	expect(firstLines(60)).toEqual({
A815	expect(screen.getByText('Показаны 21–40 из 57')).toBeInTheDocument();
A815	expect(disabled('Назад', 'Дальше')).toEqual([false, false]);
A815	expect(screen.queryByText(/^В работе \d/)).toBeNull();
A815	expect(firstLines(59)).toMatchObject({ Режим: 'Экономный', Статус: 'Отменён' });
A815	expect(durations).toEqual(['45 мин', 'меньше минуты', '1 ч', '1 ч 30 мин']);
A815	expect(firstLines(41)).toMatchObject({ Длительность: '—', Закончен: '—' });
A815	expect(bodyRows().at(-1)?.querySelector('td')?.textContent).toBe('41');
A815	expect(screen.getByText('Показаны 41–57 из 57')).toBeInTheDocument();
A815	expect(disabled('Назад', 'Дальше')).toEqual([false, true]);
A815	expect(disabled('Назад', 'Дальше')).toEqual([true, false]);
A815	expect(disabled('Назад', 'Дальше')).toEqual([false, true]);
A815	expect([bodyRows().length, cell.getAttribute('colspan')]).toEqual([1, '8']);
-	expect(row(21)['Готов к']).toEqual(['10.12, 16:20']);
A819	expect(screen.getByRole('heading', { name: 'Аудит № 21 · n21.example.test' })).toBeVisible();
A819	expect([screen.queryByRole('table'), requests('/api/audits/21').length]).toEqual([null, 1]);
A819	expect(listOnly()).toHaveLength(listed);
A819	expect(screen.getByRole('heading', { name: 'Аудит № 60 · n60.example.test' })).toBeVisible();
A819	expect(segment('Завершённые')).toBeChecked();
A819	expect(screen.getByText('Показаны 21–40 из 57')).toBeVisible();
A819	expect(window.location.href).toBe(address);
-	expect(screen.getByRole('heading', { name: 'Аудит № 21 · n21.example.test' })).toBeVisible();
-	expect(requests('/api/audits/21')).toHaveLength(1);
-	expect(requests('/api/audits/21')).toHaveLength(2);
A810	expect(QUEUE.get(`${PHONE} .table thead`)).toEqual({ display: 'none' });
A810	expect(QUEUE.get(`${PHONE} .table tbody`)).toEqual({ display: 'block' });
A810	expect(QUEUE.get(`${PHONE} .table tr`)).toEqual({ display: 'flex', 'flex-wrap': 'wrap' });
A810	expect(QUEUE.get(`${PHONE} .table td`)).toEqual({
A810	expect(QUEUE.get(`${PHONE} ${LABELLED}`)).toMatchObject({
A810	expect(QUEUE.get(`${PHONE} ${LABELLED}::before`)).toMatchObject({
A810	expect(QUEUE.get(`${PHONE} .table td.lead`)).toEqual({ display: 'block', flex: '0 0 auto' });
A810	expect(QUEUE.get(`${PHONE} .table td.lead + td.lead`)).toEqual({
A810	expect(QUEUE.get(`${PHONE} .table td.lead::before, .table td.action::before`)).toEqual({
A810	expect(QUEUE.get(`${PHONE} .table td.action > *, .table td.action button`)).toEqual({
A810	expect(QUEUE.get('.domain')).toMatchObject({
A810	expect(ROOT?.['--audit-site-width']).toBe('260px');
A810	expect(UI_RULES).toContain(
A810	expect(screen.getByRole('table')).toHaveClass(classes.table ?? 'нет table');
A810	expect(cellOf(21, '№')).toHaveClass(classes.lead ?? 'нет lead');
A810	expect(cellOf(21, 'Сайт')).toHaveClass(classes.lead ?? 'нет lead');
A810	expect(cellOf(21, 'Действия')).toHaveClass(classes.action ?? 'нет action');
A810	expect(within(cellOf(21, 'Сайт')).getByText('n21.example.test')).toHaveClass(
-	expect(QUEUE.get('.table td[colspan]')).toEqual({ 'white-space': 'normal' });
-	expect(QUEUE.get(`${PHONE} .table td`)).toMatchObject({ 'white-space': 'normal' });
-	expect(cell).toHaveAttribute('colspan', String(COLUMNS.length));
-	expect(cell).toContainElement(retry());
A850	expect(QUEUE.get(`${PHONE} ${LABELLED}::before`)).toEqual({
A850	expect(ROOT?.['--audit-tier-label-size']).toBe('11px');
A815	expect(formatDuration(seconds)).toBe(shown);
-	expect(formatDuration(seconds)).toBe(shown);
A808	expect(formatClock(now.getTime())).toBe('16:20');
-	expect(formatClock(now.getTime())).toBe('01:20');
A820	expect(formatReady('2026-12-10T18:00:00Z', now)).toBe('10.12, 18:00');
A820	expect(formatReady('2026-12-10T16:00:00Z', now)).toBe('10.12, 16:00 — задерживается');
-	expect(formatReady(null, now)).toBe('—');
-	expect(formatReady(NOW, now)).toBe('10.12, 16:20');
-	expect(formatDeviation(fact, forecast)).toBe(shown);
-	expect(none).toEqual([null, null, null]);
-	expect(formatPage(DOMAIN, '/%D1%86%D0%B5%D0%BD%D0%B0?from=main')).toBe(
-	expect(formatPage(DOMAIN, path)).toBe(`${DOMAIN}${shown}`);
-	expect(formatPage(DOMAIN, '/%E0%A4%A\u202Eb')).toBe(`${DOMAIN}/%E0%A4%A%E2%80%AEb`);
A807	expect(pollInterval({ view: 'current', data, error: null })).toBe(ms);
A806	expect(pollInterval({ view: 'current', data: undefined, error: null })).toBe(false);
A806	expect(pollInterval({ view: 'current', data: undefined, error: busy(20) })).toBe(false);
A814	expect(pollInterval({ view: 'finished', data: L_fin, error: null })).toBe(false);
A808	expect(pollInterval({ view: 'current', data: L_cur, error: busy(seconds) })).toBe(ms);
A808	expect(pollInterval({ view: 'current', data: L_cur, error: busy(null) })).toBe(60_000);
A808	expect(pollInterval({ view: 'current', data: NONE, error: busy(null) })).toBe(60_000);
A808	expect(pollInterval({ view: 'current', data: L_cur, error: proxy })).toBe(60_000);
-	expect(pollInterval({ view: 'current', data: L_cur, error })).toBe(5_000);
-	expect(pollInterval({ view: 'current', data: NONE, error })).toBe(60_000);
A820	expect(cardPollInterval({ data: CARDS[status], error: null })).toBe(interval);
-	expect(cardPollInterval({ data: undefined, error: null })).toBe(false);
-	expect(cardPollInterval({ data: undefined, error: busy(20) })).toBe(false);
-	expect(cardPollInterval({ data, error: busy(20) })).toBe(20_000);
-	expect(cardPollInterval({ data, error: busy(null) })).toBe(60_000);
-	expect(cardPollInterval({ data: CARDS.running, error })).toBe(5_000);
-	expect(cardPollInterval({ data: CARDS.paused, error })).toBe(60_000);
-	expect(cardPollInterval({ data: CARDS.done, error: busy(20) })).toBe(false);
A813	expect(code, out).toBe(0);
A813	expect(audits.length).toBeGreaterThan(0);
A813	expect(code, out).not.toBe(0);
A813	expect(named(out), out).toEqual(['audits-layer']);
-	expect(screen.getByRole('columnheader').style.whiteSpace).toBe('nowrap');
-	expect(cell.style.whiteSpace).toBe('');
-	expect(cell).toHaveClass(tables.cell ?? 'нет cell');
-	expect(css.get('.cell')).toEqual({ 'white-space': 'nowrap' });
-	expect(css.get('@media (max-width: 48em) .table td')).toMatchObject({
A850	expect(tokens).toEqual(['12px', '0.04em']);
A850	expect([element(container, 'thead').style.backgroundColor, head.color]).toEqual([
A850	expect([head.fontWeight, head.textTransform, head.fontSize, head.letterSpacing]).toEqual([
A816	expect(Object.fromEntries(shadows)).toEqual(Object.fromEntries(want));
A816	expect(byValue(root[`--audit-shadow-${name}`] ?? ''), name).toBe(byValue(layers.join(', ')));
A816	expect(SURFACE.get(`@media (hover: hover) ${LIVE_LABEL}:hover`)).toEqual({
A816	expect(SURFACE.get(`@media (hover: none) ${LIVE_LABEL}:active`)).toEqual({
A816	expect(text.match(colors)).toBeNull();
A816	expect(element(container, '.mantine-Card-root')).toHaveClass(surface.card ?? 'нет card');
A816	expect(indicator).toHaveClass(surface.indicator ?? 'нет indicator');
A816	expect(labels).toHaveLength(2);
A816	for (const label of labels) expect(label).toHaveClass(surface.label ?? 'нет label');
```

Примеры спеки (`delivery/active/spec.md`): A23 A800 A801 A802 A803 A804 A805 A806 A807 A808 A809 A810 A811 A812 A813 A814 A815 A816 A817 A818 A819 A820 A821 A822 A823 A824 A825 A826 A827 A828 A829 A850 A851 A852 A853 A854 A855 A856 A857.

Привязаны к примерам: **A803 A804 A806 A807 A808 A810 A813 A814 A815 A816 A817 A818 A819 A820 A850 A852 A853 A854**. Остальные 68 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 68

## Без примера — откуда ожидание

Шестьдесят восемь утверждений без номера — 33 теста из списка «Тесты без номера» в `tasks.md` и два
помощника `shown` (карточка и экран под опросом: «запрос один» перед проверкой, правило A801 и
A817 — один `GET`). Строки примеров б эти края не называют; ожидание — из правил спеки.

- Клиент, `client.test.ts` (3): срок `Retry-After` — у любого отказа с `retry` «да», 409
  `in-progress` тоже; заголовка нет — срока нет; отказ с `retry` «нет» срока не несёт, даже с
  заголовком. Правило клиента в «Договоре экрана».
- Опрос, `poll.test.ts` (9): раз в 5 с, пока идёт или ждёт хоть один, иначе 60 с; срок
  `Retry-After` — один запрос в срок; без данных — опроса нет, только «Повторить запрос»; карточка
  — по статусу: «в работе» и «в очереди» 5 с, «на паузе» и прочие незаконченные 60 с, у «готов» и
  «отменён» опроса нет. Прочий сбой после данных — по часам последнего ответа. Правила опроса в
  «Договоре экрана» и «Договоре карточки».
- Время, `format.test.ts` (6):
  - «Готов к» ровно «сейчас» — без «задерживается»: «задерживается» — только у прошедшего прогноза;
    прогноза нет — прочерк;
  - края длительности — 0, 59, 60, 3599, 3600, 3659, 3660 с: правило «Завершённых» — факт вниз до
    минуты («2 ч 15 мин», «45 мин», «1 ч», «меньше минуты»);
  - края отклонения: (факт ÷ прогноз − 1) × 100 к ближайшему целому, со знаком; прогноз 0 или
    `null`, факт `null` — отклонения нет («нет значения — прочерк, без отклонения»);
  - пояс Asia/Tokyo у часов «последнего обновления» — правило A809 (пояс браузера) на `formatClock`.
- Путь страницы, `format.test.ts` и `AuditPage.test.tsx` (4): домен и раскодированный путь
  текстом, не раскодировался — как пришёл («Договор карточки», `priority_pages`). Знаки управления
  и направления текста остаются кодом процента — правило ревью безопасности (`UNSAFE`: классы
  Unicode `Cc` и `Bidi_Control`), спека его не называет.
- Карточка, `AuditPage.test.tsx` (13 и помощник): уход до ответа отменяет запрос — сигнал кэша
  запросов, как смена вида и страницы у списка; другая карточка до своего ответа — заголовок
  своего номера, данных прежней нет; первый `busy` со сроком — текст сервера, «Повторить запрос»
  не раньше срока (правило A808 у списка, одно у списка и карточки); `busy` со сроком при данных —
  то же: таблица «Договора экрана», строка `Retry-After`, — «следующий запрос — не раньше срока»,
  и у опроса, и у кнопки; перенос по любому знаку —
  правило `.wrap` с диска, `overflow-wrap: anywhere` («Договор карточки»; сам перенос — проба A829).
- Экран, `QueuePage.test.tsx` и `QueuePage.poll.test.tsx` (26 и помощник):
  - «последнее обновление» — время последнего удачного ответа, и когда данные опроса те же;
  - сбой до данных — только у своего вида и страницы: «Завершённые» до ответа — заготовка;
  - заготовка — по ячейке на колонку своего вида (7 и 8), полосы `sunken` со скруглением метки —
    правило вида заготовки, A806;
  - пустая страница 1 при `total` 3 — она же последняя: один запрос, слов пустоты нет — правило
    пустой страницы при `total` больше нуля («Договор экрана») на странице 1;
  - повтор после обрыва на «Дальше»: до ответа строка на месте, кнопка в загрузке, после ответа
    строки нет — таблица «Договора экрана», «удача снимает строку», и «Отказы на экране» в
    `UI_RULES.md`;
  - срок `Retry-After` при показанных данных — опрос и «Дальше»: та же строка таблицы, что у
    карточки;
  - снова «Открыть» через 4,999 с — без запроса, через 5 с — запрос: `staleTime` 5 с
    («Перечитывание по месту нажатия»);
  - сбой до данных — текст переносится, кнопка повтора в той же ячейке: правила таблиц
    `UI_RULES.md` («Строка во всю ширину», «На телефоне»); без переноса карточка обрезала бы оба.
- Тема, `theme.test.tsx` (5): строка в ячейке не переносится, а на телефоне таблица экрана перенос
  разрешает — правило таблиц `frontend/UI_RULES.md` («Таблицы»), спека его не повторяет. Подпись
  колонки — стилем элемента, ячейка тела — классом `.cell`: стиль элемента правило для телефона не
  сняло бы.

## Ревью рисковых мест

Классы — гейт на диффе от основы (31 путь вне `delivery/`: 28 в `frontend/`, `README.md`,
`.dependency-cruiser.cjs` и `scripts/lint/adapted.json`). Строки — по коду вершины; держат —
тесты `tasks.md` (CI, джоба `frontend`).

- деньги: риска нет, потому что денег в диффе нет — `price` и `цена` поднял путь приоритетной
  страницы образца `/price?from=main` в `CARDS` (`src/test/audits.ts`) и его раскодированный вид в
  тестах `formatPage`; стоимости, цены и счёта экран не показывает и не считает.
- безопасность: `auth` поднял тест A807 в `QueuePage.poll.test.tsx` — опрос после 403
  `signed-out` уводит на вход и не зовёт `/api/auth/renew`. Что может сломаться: путь
  приоритетной страницы приходит с сервера и показывается текстом — `formatPage` раскодирует его,
  но знаки управления и смены направления (`UNSAFE` в `format.ts`) оставляет кодом процента, иначе
  чужой путь переставил бы текст строки; разметки из ответа нет — `dangerouslySetInnerHTML` в
  `src/audits/` и `src/api/` нет. Почта в «Запустил» — только из ответа сервера (`launcher` в
  `AuditPage.tsx`), роль — словом.
- цепочка гейтов: `.dependency-cruiser.cjs` — новое правило `audits-layer` (уровень `error`),
  запись адаптации — `scripts/lint/adapted.json`; правило сужает, а не снимает: слой
  `src/audits/` берёт только себя, `api/`, `theme/` и `words.ts`. Опечатка в пути сделала бы
  правило немым — держат копии с нарушением в `layers.test.ts` (A813), код не 0 и имя правила
  одно. Тела скриптов `scripts/lint/` и `payload.lock.json` не тронуты.
- новый модуль: `AuditPage.tsx` — карточка; `states.tsx` — общие состояния чтения таблицы и
  карточки (`useReading`, `Failure`, `Stale`, `Blank`), его правка задевает оба экрана — их
  наборы `QueuePage.test.tsx` и `AuditPage.test.tsx`; срок `Retry-After` держит кнопку повтора и до
  данных, и при них; `poll.ts` — чистые правила опроса без отрисовки; `src/test/clock.ts` — часы
  тестов.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 7d28ee5 -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 29 code (+9 outside breakers §3.4) / +2829/-155 (net +2674) |
| commits | 47 |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 — после вершины проверки код не менялся |
| harness_hardened | yes — frontend/src/audits/AuditPage.test.tsx (новый оракул), frontend/src/audits/QueuePage.poll.test.tsx (новый оракул), frontend/src/audits/poll.test.ts (новый оракул), frontend/src/test/clock.ts (новый оракул) |
| implement_retries | 5, все — красным тестом вперёд. Две после чтения экранов: строка «Не обновилось» на повторе после «Дальше» (L510) и срок `Retry-After` у «Повторить запрос» при показанных данных; третья при переносе на Ч2.5 — запрет переноса в ячейке классом; четвёртая и пятая — перенос сообщения во всю ширину после чтения разницы и подпись яруса одной строкой |
| verify_fails_before_green | 1 — хук перед выкладкой на черновой основе: два чужих просроченных наблюдения; на основах сдач Ч3.12а и Ч2.5 — 0. CI запроса — ещё не шёл: запрос открывает ведущая после вливания main |
| est_token_or_cost | n/a |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Сдача

Сдача 2026-12-15 — исполнитель. Ветка стоит на сдаче Ч2.5 `7d28ee5`; main вливает ведущая.
Утверждения прочла она же, READY на вершине сдачи — тоже её.

- Перенос `delivery/active/` → `delivery/archive/2026-12-15-ch3-12b-queue-card/`
  одним коммитом, `.gitkeep` остался; урок — L510 в `archive/INDEX.md` (номер — от ведущей).
- Чтение экранов: одна находка — строка «Не обновилось» пропадала на повторе после «Дальше»;
  закрыта красным тестом и правкой. Чтение разницы после переноса на Ч2.5 нашло вторую: на
  телефоне текст сбоя в таблице обрезан, а «Повторить запрос» — за краем карточки; закрыта так же.
  Чтение этой правки и подписи яруса одной строкой, на `b092a66`, — «да».
- Граница, без правки: «Назад» и снова «Дальше», как и «Открыть» и «К аудитам», шлют запрос раньше
  срока `Retry-After` — это действие человека, а спека держит сроком опрос и кнопку повтора.
- Наблюдение §13.1 — до 2026-12-23, сигнал — `observe_signal` в STATUS.
- CI запроса — ещё не шёл: запрос открывает ведущая после вливания main.
- Гейт на handoff, сухой прогон: 1 ошибка — READY, её ставит ведущая; 1 предупреждение — примеры
  следующих поставок спеки Ч3.12.
- Подпись необратимого — владелец, 2026-12-15; `irreversible.sig` и `irreversible.signed.txt`
  перенесены побайтно по слову владельца 2026-12-15T14:17:26Z, строка объявления та же;
  `scripts/check_irreversible_signature.sh` до переноса в архив — код 0.
- Долг: чтение с «Не обновилось» живёт в двух местах — `api/failure.ts` с `theme/refusal.tsx` и
  `audits/states.tsx`. Сводит их отдельная поставка после Ч5.8 (решение ведущей 2026-12-15).
- Убрано: сценарии проб и порч, журналы прогонов и черновики поставки в репозиторий не входят.
  Ветки и копию поставки снимаю после слияния.
