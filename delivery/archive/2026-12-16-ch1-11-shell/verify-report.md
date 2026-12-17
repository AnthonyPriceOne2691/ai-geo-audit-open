# Verify report — Ч1.11 «Оболочка и меню по правам»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**Чтецы:** r4 — правки тестов `3329cf1` и F9 из `000a580`, страницы в раме и снимки на `1a12c29`
(«да»); третья проверяющая — A1636 из `000a580`, правка `05a440b`, права и правка справочника («да»).
Номера коммитов — до переносов.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T18:53:53Z) — что прочла, у поля в `STATUS.md`

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T08:42:30Z на `13337ef`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: r4.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

Дайджест — `BASE=3cc65b7 LINT_SPEC=delivery/active/spec.md bash scripts/lint/assert_digest.sh` (база —
вершина Ч1.10б) на `8099d8d`, 2026-12-15T18:48:25Z; вывод ниже — дословно. Против дайджеста, что прочла ведущая
(`352333a` от `ce9df99`, 120 утверждений): две строки A1641 другие, новых без
примера — 42.

## Assertion digest (ревью ожиданий, не кода)

База: `3cc65b7` (Ч1.10б) · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **162**, из них без ссылки на пример спеки:
**47**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	expect(pageTitle()).toBe(TITLE);
-	expect(screen.getAllByRole('heading', { name: TITLE })).toHaveLength(1);
-	expect(scrolls(within(await queue()).getByRole('table'))).toBe(true);
-	expect(screen.getByRole('main')).toContainElement(await queue());
-	expect(requests(REFERENCE_PATH)).toEqual([]);
-	expect(requests(CATALOG_PATH)).toEqual([]);
-	expect(requests(listPath())).toEqual([]);
-	expect(address()).toBe('/');
-	expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
-	expect(address()).toBe(path);
-	expect(menu()).toEqual([TITLE, REFERENCE, SETS]);
-	expect(scrolls(await within(section).findByRole('table'))).toBe(true);
-	expect(screen.getByRole('main')).toContainElement(section);
-	expect(screen.queryByRole('region', { name: TITLE })).toBeNull();
-	expect(pageTitle()).toBe(title);
-	expect(screen.getAllByRole('heading', { name: title })).toHaveLength(1);
-	expect(address()).toBe(path);
-	expect(within(card).getByRole('heading', { level: 2 }).textContent).toBe('92 · Образец второй');
-	expect(within(card).getByRole('heading', { level: 2 }).textContent).toBe('93 · Образец третий');
-	expect(within(await screen.findByRole('alert')).getByText('Правки не сохранены')).toBeVisible();
-	expect(expected(CHANGES)).toEqual([1]);
-	expect(screen.queryByText(/^Сохранено/)).toBeNull();
-	expect(within(await screen.findByRole('alert')).getByText(CONFLICT.detail)).toBeVisible();
-	expect(expected(PREVIEW)).toEqual([1]);
-	expect(screen.queryByText(PREVIEWED)).toBeNull();
-	await waitFor(() => expect(screen.getByRole('textbox', { name: '92 · Доля' })).toBeEnabled());
-	expect(expected(PREVIEW)).toEqual([1, 2]);
-	expect(screen.queryByRole('alert')).toBeNull();
A1640	expect(`${window.location.pathname}${window.location.search}`).toBe('/?tab=2');
-	expect(screen.queryByText(SERVICE_NAME)).toBeNull();
-	expect(screen.queryByText(SERVICE_NAME)).toBeNull();
-	expect(requests(CURRENT_PATH)).toHaveLength(0);
-	expect(screen.queryByText(SERVICE_NAME)).toBeNull();
-	await waitFor(() => expect(status()).toBe('Сервис занят — повторите через минуту'));
-	await waitFor(() => expect(retry()).not.toHaveAttribute('data-loading'));
-	expect(retry()).toBeDisabled();
-	expect(retry()).toBeDisabled();
-	expect(requests(ME_PATH)).toHaveLength(1);
-	expect(retry()).toBeEnabled();
-	expect(requests(ME_PATH)).toHaveLength(2);
-	expect(screen.queryByText(SERVICE_NAME)).toBeNull();
-	await waitFor(() => expect(screen.queryByText(/настройки: да/)).toBeNull());
-	expect(await screen.findByText('настройки: нет, чужое: нет')).toBeInTheDocument();
-	expect(within(card).getByRole('heading', { level: 2 }).textContent).toBe('альфа');
-	expect(screen.getByRole('heading', { level: 3, name: 'Версия 2 · черновик' })).toBeVisible();
A1630	expect(banner).toHaveTextContent(SERVICE_NAME);
A1630	expect(within(banner).getByRole('button', { name: 'Выйти' })).toBeInTheDocument();
A1630	expect(banner).toHaveTextContent(ME_U.email);
A1630	expect(menu()).toEqual(['Аудиты', 'Справочник']);
A1630	expect(pageTitle()).toBe('Аудиты');
A1630	expect(screen.getByRole('main')).toHaveTextContent('начальная');
-	expect(scheme).toHaveAccessibleName('Схема');
-	expect(within(scheme).getByRole('radio', { name })).toBeEnabled();
A1631	expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
A1631	expect(screen.queryByRole('navigation')).toBeNull();
A1631	expect(screen.queryByRole('banner')).toBeNull();
A1631	expect(requests()).toHaveLength(0);
A1631	expect(screen.getByRole('button', { name: 'Выйти' })).toBeInTheDocument();
A1631	expect(document.body).toHaveTextContent(ME_N.email);
A1631	expect(screen.queryByRole('navigation')).toBeNull();
A1631	expect(requests(SETTINGS_API)).toHaveLength(0);
A1643	expect(nav).toHaveAccessibleName('Меню');
A1643	expect(current.map((link) => link.textContent)).toEqual(['Аудиты']);
A1643	expect(document.activeElement).toBe(target);
A1643	await waitFor(() => expect(pageTitle()).toBe('Основные настройки'));
A1643	expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1 }));
A1643	expect(target).toHaveAttribute('aria-current', 'page');
A1643	expect(within(nav).getByRole('link', { name: 'Аудиты' })).not.toHaveAttribute('aria-current');
A1635	expect(await screen.findByText(NO_SETTINGS)).toBeInTheDocument();
A1635	expect(screen.getByRole('navigation')).toBeInTheDocument();
A1635	expect(menu()).not.toContain('Основные настройки');
A1635	expect(pageTitle()).toBe('Основные настройки');
A1635	expect(document.title).toBe('Основные настройки — AI GEO Audit');
A1635	expect(requests(SETTINGS_API)).toHaveLength(0);
A1636	await waitFor(() => expect(requests(SETTINGS_API)).toHaveLength(1));
A1636	expect(await screen.findByText(MARKED)).toBeInTheDocument();
A1636	expect(document.querySelector('img')).toBeNull();
A1636	expect(document.querySelector('[onerror]')).toBeNull();
A1636	await waitFor(() => expect(late).toEqual([false, true]));
A1636	await waitFor(() => expect(menu()).not.toContain('Основные настройки'));
A1637	expect(menu()).not.toContain('Основные настройки');
A1637	await waitFor(() => expect(menu()).toContain('Основные настройки'));
A1637	expect(requests(ME_PATH)).toHaveLength(2);
A1637	await waitFor(() => expect(requests(RENEW)).toHaveLength(1));
A1637	await waitFor(() => expect(menu()).toContain('Основные настройки'));
A1637	expect(requests(ME_PATH)).toHaveLength(1);
A1638	await waitFor(() => expect(pageTitle()).toBe('Основные настройки'));
A1638	await waitFor(() => expect(client()?.getQueryData(['settings'])).toEqual(SETTINGS_DATA));
A1638	expect(await screen.findByText(NO_SETTINGS)).toBeInTheDocument();
A1638	expect(client()?.getQueryData(['settings'])).toBeUndefined();
A1638	expect(withData(client())).not.toContainEqual(['settings']);
A1644	expect(wanted.filter((n) => !found.has(n)).map((n) => `A${n}`)).toEqual([]);
A1644	expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
A1644	expect(address()).toBe('/settings');
A1644	expect(kept()).not.toContain('/settings');
A1644	await waitFor(() => expect(pageTitle()).toBe('Основные настройки'));
A1644	expect(writes.mock.calls.filter((call) => call.join(' ').includes('/settings'))).toEqual([]);
A1644	expect(kept()).not.toContain('/settings');
A1644	await waitFor(() => expect(address()).toBe('/reference'));
A1644	expect(address()).toBe('/');
A1644	expect(kept()).not.toContain('/reference');
A1632	expect(titles(menuFor(TEST_PAGES, rights))).toEqual(wanted);
A1633	expect(titles(menuFor(TEST_PAGES, [...ME_U.rights, 'settings']))).toContain(SETTINGS.title);
A1633	expect(titles(menuFor(TEST_PAGES, mWithout))).not.toContain(SETTINGS.title);
A1634	expect(ME_M.rights).toContain('costs');
A1634	expect(titles(menuFor(TEST_PAGES, ME_M.rights))).not.toContain('Стоимость аудитов');
A1634	expect(menuFor(PAGES, ME_A.rights).every((page) => PAGES.includes(page))).toBe(true);
-	expect(titles(menuFor(reversed, ME_A.rights))).toEqual(titles(reversed));
A1646	expect(PAGES.length).toBeGreaterThan(0);
A1646	for (const page of PAGES) expect(page).toHaveProperty('right');
A1646	expect(PAGES.filter((page) => page.right === undefined)).toEqual([]);
A1646	expect(forgotten(PAGES)).toEqual([]);
A1646	expect(OPEN_TO_ALL).toContain(HOME.path);
A1646	expect(forgotten([...PAGES, spoiled])).toEqual([KEYS.path]);
A1639	expect(await screen.findByRole('heading', { level: 1, name: NO_PAGE })).toBeInTheDocument();
A1639	expect(within(main).getByRole('link', { name: 'На начальную' })).toHaveAttribute('href', '/');
A1639	expect(document.title).toBe('Такой страницы нет — AI GEO Audit');
A1639	expect(current).toEqual([]);
A1640	await waitFor(() => expect(pageTitle()).toBe('Основные настройки'));
A1640	expect(address()).toBe('/settings');
A1640	await waitFor(() => expect(pageTitle()).toBe('Аудиты'));
A1640	expect(address()).toBe('/');
A1640	expect(window.location.origin).toBe(origin());
A1640	expect(push.mock.calls.map((call) => String(call[2]))).toContain('/');
A1640	expect(returnTo(raw, TEST_PAGES)).toBe('/');
A1640	expect(returnTo(path, TEST_PAGES)).toBe(path);
A1640	await waitFor(() => expect(address()).toBe('/reference'));
A1640	await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(IDLE));
A1640	await waitFor(() => expect(address()).toBe(wanted));
A1640	expect(screen.getByRole('navigation')).toBeInTheDocument();
A1640	await waitFor(() => expect(address()).toBe('/reference'));
A1640	await waitFor(() => expect(pageTitle()).toBe('Аудиты'));
A1640	expect(address()).toBe('/');
A1640	expect(screen.getByRole('navigation')).toBeInTheDocument();
A1640	await waitFor(() => expect(address()).toBe('/reference'));
A1640	await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(IDLE));
A1640	await waitFor(() => expect(pageTitle()).toBe('Аудиты'));
A1640	expect(address()).toBe('/');
A1640	await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(IDLE));
A1640	await waitFor(() => expect(pageTitle()).toBe('Аудиты'));
A1640	expect(address()).toBe('/');
A1641	await waitFor(() => expect(pageTitle()).toBe('Основные настройки'));
A1641	expect(address()).toBe('/settings');
A1641	await waitFor(() => expect(client()?.getQueryData(['settings'])).toEqual(SETTINGS_DATA));
A1641	await waitFor(() => expect(pageTitle()).toBe('Аудиты'));
A1641	expect(address()).toBe('/');
A1641	await waitFor(() => expect(pageTitle()).toBe('Основные настройки'));
A1641	expect(client()?.getQueryData(['me'])).toEqual(ME_A);
A1641	expect(screen.getByRole('main')).toHaveTextContent('простой 60');
A1641	expect(requests(ME_PATH)).toHaveLength(1);
A1641	await waitFor(() => expect(requests(SETTINGS_API)).toHaveLength(2));
A1641	expect(navigations).toEqual([]);
A1642	await waitFor(() => expect(document.title).toBe(`Аудиты — ${SERVICE_NAME}`));
A1642	await waitFor(() => expect(document.title).toBe(`Основные настройки — ${SERVICE_NAME}`));
A1642	expect(window.location.search).toBe('');
A1642	expect(window.location.hash).toBe('');
A1642	expect(window.location.href).not.toContain('t1');
A1642	expect(menu()).toEqual(['Аудиты', 'Справочник', 'Основные настройки', 'Ключи API']);
A1645	expect(FRAME_PHRASES.filter((phrase) => !all.has(phrase))).toEqual([]);
A1645	expect(PAGES.map((page) => page.title).filter((title) => !all.has(title))).toEqual([]);
A1645	expect(Object.keys(server)).toHaveLength(5);
A1645	expect(words.rights).toEqual(server);
```

Примеры спеки (`delivery/active/spec.md`): A1630 A1631 A1632 A1633 A1634 A1635 A1636 A1637 A1638 A1639 A1640 A1641 A1642 A1643 A1644 A1645 A1646.

Привязаны к примерам: **A1630 A1631 A1632 A1633 A1634 A1635 A1636 A1637 A1638 A1639 A1640 A1641 A1642 A1643 A1644 A1645 A1646**. Остальные 47 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 47

Изменились две строки A1641: данные страницы при возврате судятся по экрану (`простой 60` до ответа
сервиса), запросов страницы — 2 вместо 1: страница перечитывает своё (`decisions.md`).

Без примера — 47:
- пять прежних, прочтённых на `352333a`: четыре `queryByText(SERVICE_NAME)` — «приложения нет» Ч1.10а —
  и порядок пунктов в `menu.test.ts`;
- 15 — `App.test.tsx`, прежние примеры A855, A1661 и A1694 других поставок: их экраны стояли во
  временной рамке друг под другом, теперь — страницы рамы. Ожидание то же — экран с данными у
  вошедшего, вход и ни одного запроса без пропуска; новое — пункт меню, заголовок, адрес страницы и то, что таблица стоит в
  блоке с прокруткой (правка `8099d8d`);
- 1 — A710 (`LoginPage.test.tsx`): «данных приложения нет» судит список аудитов, а не проверка связи
  заглушки;
- 7 — «503 busy, Retry-After 60» у «кто я» (`SessionProvider.test.tsx`): «Повторить» не раньше срока
  (слово ведущей 2026-12-15), числа — из заголовка ответа образца;
- 2 — выбор темы в шапке рамы (`Shell.test.tsx`): те же три положения, что у переключателя F20;
- 2 — право экрана у сменившейся учётки (`rights.test.tsx`, A1653 — пример спеки Ч2.4): просьба третьей
  при чтении права Ч1.10б, 2026-12-15;
- 9 — новая редакция справочника посреди правки (`useEditing.test.tsx`; A1656 — пример спеки Ч2.4):
  запись называет редакцию, по которой начата, — просьба третьей, чтение риска 2026-12-15;
- 6 — заголовки (`App.test.tsx`, `ReferencePage.test.tsx`, `SetCard.test.tsx`): название страницы на
  экране одно, заголовки экранов под `h1` рамы начинаются с `h2` (чтение r4 2026-12-15) — тексты
  прежние, другой только уровень.

## Ревью рисковых мест

Классы — гейт на диффе от `3cc65b7` (43 файла вне документов поставки): безопасность (права и
пропуск в раме, адрес возврата после входа) и новый модуль (`shell/Shell.tsx`, `router.ts`,
`watch.ts`, `menu.ts`, `pages.ts`, обвязка `test/shell.tsx`). Строки — по коду после переноса; держат —
тесты `tasks.md` (CI, джоба `frontend`) и пробы Chrome ниже. «Остаётся» — вывод по коду, пробой не
проверено.

**Безопасность: права.**
- Меню — показ, а не защита: судья прав — сервис (403 `permission`). Пункт — страница без права
  или с правом из `me.rights` (`menu.ts:7–12`); по прямому адресу страница без права не рисуется
  — фраза отказа словами права (`Shell.tsx:92`), её запросы не уходят.
- Отказ сервиса 403 `permission` — его текст узлом текста, разметка не становится элементом
  (`Shell.tsx:97`, A1636), и «кто я» заново после показа (`watch.ts:50–52`).
- Права догоняют: продление вкладкой — «кто я» заново (`watch.ts:57–63`, A1637); снятое право —
  данные страниц не на экране убраны из кэша (`watch.ts:70–77`, A1638). Остаётся: до продления
  (шаг — двенадцатая часть простоя) меню показывает пункт снятого права; нажатие кончится отказом
  сервиса и перечиткой «кто я».
- Остаётся: `useRefusal` слушает весь кэш (`watch.ts:42–48`) и отдаёт отказ текущему пути. Отказ
  запроса прежней страницы, пришедший после перехода, ляжет на новую, если тот запрос не отменён
  при уходе. Запросы трёх страниц сборки берут `signal` и при уходе сняты; новым страницам — то же.

**Безопасность: адрес возврата и выход.**
- Возврат после входа — только путь страницы из списка как есть (`router.ts:46–47`): чужой
  источник, `//`, коды и `javascript:` в историю не попадают (A1640); другая учётка — начальная
  (`watch.ts:21`). Учётку и путь запоминает `away` до `clear()` (`SessionProvider.tsx:159–166`).
- На экране входа после ухода изнутри в адресе — корень (`SessionProvider.tsx:162`), путь — только
  в памяти вкладки (A1644); «кто я» не пришёл — путь не запоминается, возврата нет никому (`:161`).
  Правка [М]1 чтения третьей 2026-12-15: адрес оставался путём прежней страницы, и после
  перезагрузки экрана входа первый вход брал его «ничьим» — `m` попадал на страницу `u`. Ссылка,
  открытая без входа, работает как прежде: `lose` на экране входа оставляет прежний `back`.
- Очистка кэша при выходе переехала из `useLeave` в `away`: `finish` зовёт её до смены входа
  (`SessionProvider.tsx:143`, `:163`) — A713 держит пустой кэш после выхода.
- Остаётся: другая учётка уходит на начальную записью истории, и «Назад» ведёт на адреса прежней
  учётки — историю браузера страница не стирает; страница рисуется по правам вошедшего, судья —
  сервис (мелочь 2 третьей, `decisions.md`).
- Остаётся: отказ 403 `permission` изменяющего запроса рама не слышит — «кто я» перечитывает сама
  страница (`session.reread()`), так велит строка договора страниц (`pages.ts:4–6`; мелочь 1
  третьей). Справочник и наборы этого пока не делают: кнопки правки у снятого права стоят до
  ближайшего «кто я», сервис каждое нажатие отклоняет словами (`decisions.md`).
- Чужая запись цела: возврат на страницу перечитывает справочник, и новая редакция приезжает посреди
  правки. Запись называла редакцию с экрана и затирала чужое без «уже изменён» — [М] чтения третьей
  2026-12-15; теперь называет ту, по которой правка начата (`useEditing.ts:81`), сервис отвечает
  409. Прежний код — 2 из 2 случаев красные, новый — зелёные (2026-12-15T18:05:59Z). Наборы пишут по
  номеру версии, там такого нет (проверила третья).
- Правку справочника и наборов открывает `useRight('settings')` в `views.tsx`: право — из `me.rights`,
  как было во временной рамке; без права экран тот же, кнопок нет (A1653, A1683).
- Заголовок вкладки — только слова страницы и имя сервиса (`Shell.tsx:27`); страж утечки над
  тестами рамы — A1644 (`shell/leak.test.tsx`).

**Новые модули — что может сломаться.**
- `router.ts`: свой маршрутизатор без пакета (план, «Rejected alternatives»): на тот же путь записи
  истории нет (`:31`), ссылка с клавишей или не левой кнопкой — как решит браузер (`:38–43`).
- `cache.ts` — без своего `refetchOnMount`: вернувшись, страница показывает кэш и перечитывает его
  одним запросом (A1641). Остаётся: недописанная правка справочника или набора при уходе по меню
  теряется без вопроса — закроет Ч3.12б3, до показа (`decisions.md`).
- Заголовки: у формы нового набора своего `h2` нет, после `h1` рамы сразу `h3` (`SetBuilder.tsx:86`).
  Остаётся: пропуск был и до рамы, а заголовок формы — новое слово на экране (мелочь r4).
- `Shell.tsx`, `Shell.module.css`: вид получает всю ширину места и несёт свои поля; широкая таблица
  раму не раздвигает (`min-width: 0`), а прокручивается в своём блоке — проба Chrome при шести ширинах.
  Остаётся: при 1280 px и длинном домене «Открыть» в «Текущих» видна не целиком, остальное —
  прокруткой; правка вида — Ч3.12б3.
- Вид рамы, остаётся до Ч3.12б3 (чтение r4 2026-12-15, слияние не держит): меню на телефоне — списком над
  страницей, а не полосой внизу; у шапки сверху лишний отступ, подпись «на всех устройствах» при 390 px
  падает на свою строку; «Создать аудит» — не главной кнопкой, как в образце; текущий пункт меню без
  скругления и жирности образца; заголовок страницы — 34 px вместо 29.
- `pages.ts`: право `null` — только у путей `OPEN_TO_ALL` (`:26`), иначе тест обхода красный
  (A1646).

## Исполнение рисковых путей

- `frontend/src/`: прогнал `bash .front-tools/c110/transfer/slot.sh 11` (сценарии вне git) — Chrome без
  окна на Vite копии `1a12c29` с заглушкой API на 127.0.0.1, к страницам сборки добавлены три подставные
  с правами; увидел: все проверки сошлись at=2026-12-15T18:42:30Z:
  - меню по правам: Юзер — «Аудиты», «Справочник проверок», «Наборы проверок»; Руководитель — и «Журнал
    действий»; Админ — все шесть пунктов, при ширине 390 px — те же;
  - «нет права» по ссылке: Юзер на `/settings` — фраза отказа в раме, заголовок страницы и вкладки —
    «Основные настройки»;
  - «Назад» браузера: с «Основных настроек» на «Аудиты» без перезагрузки — метка окна уцелела;
  - три страницы сборки из меню, у «Аудитов» обе вкладки и домен длиннее 260 px: заголовок один, таблица
    с данными, при 1440, 1280, 1200, 1100, 1024 и 390 px окно вбок не ездит и таблица не срезана. В
    прокрутку внутри карточки уходит у «Текущих» 77 px при 1280 и 333 при 1024, у «Завершённых» — 0 и 257;
  - выбор темы в шапке меняет схему; ошибок консоли и исключений страницы 0; пик памяти дерева пробы
    958 МБ.
- Первая проба того же дня на `b9d25a2` (18:33Z) нашла, что при 1024 px таблица «Аудитов» срезана краем
  карточки на 191 px вместе с «Открыть»: место отняло меню рамы. Правка — `8099d8d`.
- Vitest на машине: весь набор, `tsc`, eslint и prettier на `b9d25a2` — 1512 тестов и одно ожидаемое
  падение, файлов 65 из 65 (18:33:46Z); после правки таблицы — «Аудиты» и рама, 52 из 52 (18:36:02Z),
  прежний код на новом ожидании красный; на вершине кода `8099d8d` — сеанс, «кто я», смена пароля и
  форма создания, 87 из 87 в 4 файлах (18:48:59Z). Весь набор на вершине — за CI.
- От `1a12c29` вершина кода отличается двумя комментариями и именем группы тестов: они пришли с Ч1.10б.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 3cc65b7; MANUAL — исполнитель на сдаче -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 43 code (+7 outside breakers §3.4) / +1599/-257 (net +1342) |
| commits | 29 — 28 до сдачи и коммит сдачи |
| time_to_accepted_spec | 0.0h — спека v0.2.2 подписана до открытия поставки |
| rework_after_done | 0 |
| harness_hardened | yes — Shell.test.tsx, access.test.tsx, router.test.tsx, menu.test.ts (обход списка страниц), leak.test.tsx, useEditing.test.tsx |
| implement_retries | 6 — по чтению: A1636 и адрес возврата, редакция правки справочника (третья), срок `Retry-After` у «кто я» и уровни заголовков (r4); по пробе Chrome: прокрутка таблицы «Аудитов» |
| verify_fails_before_green | 1 — проба Chrome на `b9d25a2`: таблица «Аудитов» срезана при 1024 px. CI запроса ещё не шёл |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Сдача

Сдача 2026-12-16 — исполнитель; READY, вердикт и файлы подписи необратимого кладёт ведущая.

- Перенос `delivery/active/` → `delivery/archive/2026-12-16-ch1-11-shell/` одним коммитом, `.gitkeep` остался; уроки — L541 и
  L542 в `archive/INDEX.md`.
- Чтение: третья проверяющая — права, адрес возврата и правка справочника, «да»; r4 — экраны в раме, снимки и
  документы, «да».
- Выбор темы остался в шапке рамы — слово владельца 2026-12-16; две строки спеки — пара, у `human_ok_spec`.
- Дальше — Ч3.12б3: вопрос об уходе без сохранения, меню на телефоне полосой внизу, «Открыть» без прокрутки
  таблицы и остатки вида из «Ревью рисковых мест».
- Наблюдение §13.1 — до 2026-12-23, сигнал — `observe_signal` в STATUS.
- Судья — CI запроса, номер прогона — в его описании.

## Убрано

Убрано исполнителем: сценарии проб, снимки Chrome, журналы прогонов, черновики и запасная ветка без выбора темы — вне git
этой поставки. Ветки, копии, рабочие деревья и бандлы снимаю после слияния. Заглушку первой страницы
(`StubPage.tsx`, `ConnectionBlock.tsx`) и её тесты удаляет отдельный шаг после слияния.
