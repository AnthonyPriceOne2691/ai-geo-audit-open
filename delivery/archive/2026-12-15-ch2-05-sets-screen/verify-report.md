# Verify report — Ч2.5 «Экран наборов проверок»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T14:07:28Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-15T14:17:47Z: yes — чтение риска, «да» r4 на `57708e6`;
код вершины сдачи тот же (patch-id `02e5787150ed`); `vitest`, `tsc` и проба в Chrome зелёные, числа — ниже.
Подпись необратимого — владельца, на тот же текст объявления; перенесена побайтно по его слову
2026-12-15T14:17:26Z.

## Ревью рисковых мест

Чтение r4: 2026-12-14 на `e8f4bc4`, 2026-12-15 на `8001458` (дифф — от вершины Ч2.4 `b78633b`) и на
`57708e6` — разница перекладки на вершину Ч2.4 с экраном «Аудиты»; «да», открытых замечаний нет. После
чтения ветка легла на сдачу Ч2.4: код тот же.

- **безопасность** — что может сломаться: шаг набора без права и путь запроса из чужих данных.
  Где держится:
  - `SetsPage` получает `canEdit` от того же `useRight('settings')` в `App.tsx`. Без права нет
    сборки (`view.at === 'build' && canEdit`), шагов `CardSteps` в `SetCard` и кнопки сборки в
    `SetList`. Это только вид, решает сервер: 403 `permission` — текст сервера без повтора и
    обновления (A1690 К11, `SetCard.test.tsx`);
  - пути `api/sets.ts` — литералы и числа: `getSet`, `saveDraft`, `publishDraft`, `archiveSet`
    берут `id` из ответа, проверенного `isNumber` (целое не меньше единицы) и `exactly`; ввод
    человека — имя `copySet`, описание `describeSet` — идёт телом, не путём;
  - тела шагов несут знак версии — `expected` (`[version_id, saves]`) и `expected_active`: шаг
    поверх чужой правки сервер отклонит, экран предложит перечитать.
- **производительность** — риска нет, потому что кода экрана класс не касается: в общем диффе запроса его
  поднял `re.compile` в `speed/psi_parse.py` поставки Ч4.8а, разбор — в её отчёте.
- **интеграция** — риска нет, потому что новых внешних вызовов у экрана нет: класс поднял клиент `httpx`
  в `speed/psi.py` поставки Ч4.8а. Экран ходит только в свой API — `getJson` и `postJson`.
- **новый модуль** — `sets/`, `api/sets.ts`. Что может сломаться: прежний ответ выдан за новый,
  повтор раньше срока, двойная запись. Где держится:
  - чтения каталога, списка, карточки и сборки — общим `useReading`; данные на экране, а новый
    ответ не пришёл — `Stale` над ними со временем прежнего ответа (`reading.test.tsx`);
  - «Показать ещё» не нажимается, пока список перечитывается или не перечитался: страница к
    непрочитанному списку сняла бы строку о сбое;
  - повтор чтения — один запрос и не раньше `Retry-After` (A1690 К11, три случая);
  - набор ушёл в архив, пока его собирали, — вместо сборки его карточка;
  - исход без версии — описание сохранено, набор удалён целиком — охранник `isOutcome` принимает:
    номера и счёт у него пустые, как в `OutcomeOut` маршрутов Ч2.3 (A1687–A1689);
  - запись — общим `useWrite`, второй шаг в пути не уходит; сборка состава — `compose.ts`,
    чистые функции без React;
  - слой `src/sets/` ограничен правилом `sets-screen`. Шапка таблиц `theme/table.tsx` — из Ч2.4, в
    ней изменён комментарий; `table.module.css` переехал из `reference/` в `theme/`, в нём изменён только
    комментарий.
- **цепочка гейтов** — класс гейт не поднимает; правка есть: добавлено правило `sets-screen`, ни
  одно не снято; `scripts/lint/adapted.json` описывает то же правило.

## Исполнение рисковых путей

`runtime_paths` в STATUS — `frontend/src/`: раскладку списка наборов, карточки и сборки на ширине
телефона и в двух схемах jsdom не видит.

- `frontend/src/` — проба в Chrome без окна, сценарий вне git: копия вершины `57708e6`
  (`git archive`; код тот же, что на сдаче), заглушка API на фикстурах тестов (`test/audits.ts`,
  `test/reference.ts`, `test/sets.ts`),
  Vite копии и Chrome со своим профилем — только на 127.0.0.1; судит вид, нажатий не судит (L264 не
  применим): «Сохранить» заглушка отвечает готовым отчётом, чтобы экран перечитал справочник.
  Команда — `node probes.mjs 9294 http://127.0.0.1:5194/ <итоги> 205 8194`; окно центра, нагрузка на
  старте 22,0, давление памяти 2, свободно не ниже 36 %, код 0, своих процессов после — 0;
  at=2026-12-15T14:14:28Z–2026-12-15T14:15:01Z. Тридцать три проверки, все сошлись:
  - 1440 × 900 и 390 × 844, светлая и тёмная схема: страница не шире окна;
  - на 390 таблицы справочника и наборов — ярусами: шапки нет, подпись колонки у 36 из 36 и 12 из
    12 ячеек, ни одна не выходит за окно; на 1440 — шапки есть, подписей нет;
  - справочник в правке — то же;
  - карточка «альфа»: «Блок AI-видимости: частично» и подпись «GEO Score в аудите по этому набору
    не будет — для него нужны все метрики блока AI-видимости» видны и в окне;
  - сборка: подсказка варианта моделей видна, стоит под выбором, в окне и связана с выбором как
    описание (`aria-describedby`);
  - сбой перечитывания — «Не обновилось…» и «Повторить запрос» над списком, карточкой набора и
    сборкой, текст сбоя у «Показать ещё»: видны, в окне и друг на друга не заходят; «занято» со
    сроком — кнопка не нажимается, «временно недоступен» — нажимается;
  - ошибок и предупреждений в консоли, исключений страницы нет.
  Снимков 32; на 390 в обеих схемах просмотрены глазами четыре места сбоя — список, карточка,
  сборка и «Показать ещё».
- Вершина `57708e6` целиком: `vitest run` — 40 файлов, 978 passed и 1 expected fail из 979,
  at=2026-12-15T14:14:22Z; `tsc --noEmit` — код 0, at=2026-12-15T14:14:26Z.
- Красное до правки, слова исхода шага: коммит тестов `2af5ef2`, `src/api/sets.test.ts` и `src/sets`
  — 16 failed, 152 passed из 168: строка исхода начиналась со строчной буквы,
  at=2026-12-15T14:05:02Z. Хеши — до перекладки на сдачу Ч2.4.
- Оракул сборки — на копии `025feb2`: `vite build`, затем `node scripts/check-dist.mjs` — проверено 6
  файлов, код 0; at=2026-12-14T11:29:09Z. На вершине сдачи его гоняет джоба `frontend`.

## Assertion digest (ревью ожиданий, не кода)

База: `19e622e` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **401**, из них без ссылки на пример спеки:
**48**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A1694	expect(requests(CATALOG_PATH)).toEqual([]);
A1694	expect(requests(listPath())).toEqual([]);
A1694	expect(titles.slice(0, 3)).toEqual([TITLE, REFERENCE, SETS]);
A1694	expect(reference.compareDocumentPosition(sets)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
A1694	expect(sets.compareDocumentPosition(stub)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
A1694	expect(stub.contains(sets)).toBe(false);
A1694	expect(requests(CATALOG_PATH)).toHaveLength(1);
A1694	expect(requests(listPath())).toHaveLength(1);
A1680	expect(isSetPage({ items: clone(ITEMS_N), total: 4 })).toBe(true);
A1680	expect(isSetPage({ items: [], total: 4 })).toBe(true);
A1680	expect(isSetPage(body)).toBe(false);
A1680	await expect(getSets()).resolves.toEqual({ items: ITEMS_N, total: 4 });
A1680	expect(PAGE).toBe(50);
A1680	expect(requests().map((seen) => seen.path)).toEqual([
A1680	expect(isCatalog(clone(CATALOG_K))).toBe(true);
A1680	expect(isCatalog(clone(CATALOG_EMPTY))).toBe(true);
A1680	expect(isCatalog(body)).toBe(false);
A1680	await expect(getCatalog()).resolves.toEqual(CATALOG_K);
A1682	expect(isSetCard(clone(ALPHA))).toBe(true);
A1682	expect(isSetCard(clone(GAMMA))).toBe(true);
A1682	expect(isSetCard(body)).toBe(false);
A1682	await expect(getSet(2)).resolves.toEqual(ALPHA);
A1682	expect(requests().map((seen) => seen.path)).toEqual(['/api/sets/2']);
A1687	expect(isOutcome(outcome)).toBe(true);
A1687	expect(isOutcome({ ...outcome, written: false })).toBe(true);
A1687	expect(isOutcome(versionless)).toBe(true);
A1687	expect(isOutcome({ ...versionless, set_id: null })).toBe(true);
A1687	expect(isOutcome(JSON.parse(JSON.stringify(body)))).toBe(false);
A1687	await expect(call()).resolves.toEqual(DONE);
A1687	expect(sent()).toEqual([[path, 'POST', body]]);
A1687	expect(error).toBeInstanceOf(ApiError);
A1687	expect([(error as ApiError).kind, (error as ApiError).message]).toEqual([
A1684	expect(box('Блок А')).not.toBeChecked();
A1684	expect(box('91 · Образец первый')).toBeChecked();
A1684	expect(box('92 · Образец второй')).toBeChecked();
A1684	expect(box('Блок А')).toBeChecked();
A1684	expect(box('93 · Образец третий')).not.toBeChecked();
A1684	expect(box('91 · Образец первый')).not.toBeChecked();
A1684	expect(box('92 · Образец второй')).not.toBeChecked();
A1684	expect(box('Блок А')).toBePartiallyChecked();
A1684	expect(box('Блок А')).toBeChecked();
A1684	expect(box('91 · Образец первый')).toBeChecked();
A1684	expect(box('Метрика один')).toHaveAccessibleDescription('входит в GEO Score');
A1684	expect(box('Метрика два')).toHaveAccessibleDescription('входит в GEO Score');
A1684	expect(box('Метрика три')).not.toHaveAccessibleDescription();
A1684	expect(box('Выдача один')).not.toBeChecked();
A1684	expect(box('Выдача два')).not.toBeChecked();
A1684	expect(screen.getByRole('radio', { name: 'базовый' })).toBeChecked();
A1684	expect(screen.getByRole('radio', { name: 'с экономией' })).not.toBeChecked();
A1684	expect(screen.getByRole('radiogroup', { name: 'Вариант моделей' })).toHaveAccessibleDescription(
A1684	expect(below & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
A1684	expect(tally()).toBe('Отмечено: проверок 0, метрик 0, проверок выдачи 0');
A1684	expect(tally()).toBe('Отмечено: проверок 2, метрик 1, проверок выдачи 1');
A1684	expect(checked).toEqual([
A1684	expect(screen.getByRole('radio', { name: 'базовый' })).toBeChecked();
A1684	expect(tally()).toBe('Отмечено: проверок 2, метрик 3, проверок выдачи 0');
A1685	expect(within(region).getByText('Блок AI-видимости: нет в наборе')).toBeInTheDocument();
A1685	expect(within(region).getByText(NO_GEO)).toBeInTheDocument();
A1685	expect(within(region).getByText('Блок AI-видимости: частично')).toBeInTheDocument();
A1685	expect(within(region).getByText(NO_GEO)).toBeInTheDocument();
A1685	expect(within(region).getByText('Блок AI-видимости: целиком')).toBeInTheDocument();
A1685	expect(within(region).queryByText(NO_GEO)).toBeNull();
A1685	expect(within(region).getByText('Блок AI-видимости: частично')).toBeInTheDocument();
A1685	expect(within(region).getByText('Блок AI-видимости: частично')).toBeInTheDocument();
A1685	expect(within(region).getByText(NO_GEO)).toBeInTheDocument();
A1685	expect(screen.getByText('Блок AI-видимости: целиком')).toBeInTheDocument();
A1685	expect(screen.getByText('Блок AI-видимости: нет в наборе')).toBeInTheDocument();
A1685	expect(box('zz_old — нет в справочнике')).toBeChecked();
A1685	expect(tally()).toBe('Отмечено: проверок 2, метрик 0, проверок выдачи 0');
A1686	expect(button(SAVE)).toBeDisabled();
A1686	expect(screen.queryByText('Имя — от 1 до 200 знаков')).toBeNull();
A1686	expect(screen.getByText('Отметьте хотя бы одну проверку или метрику')).toBeInTheDocument();
A1686	expect(screen.getByText('Имя — от 1 до 200 знаков')).toBeInTheDocument();
A1686	expect(field(NAME)).toHaveAttribute('aria-invalid', 'true');
A1686	expect(screen.queryByText('Отметьте хотя бы одну проверку или метрику')).toBeNull();
A1686	expect(button(SAVE)).toBeDisabled();
A1686	expect(posts()).toEqual([]);
A1686	expect(button(SAVE)).toBeEnabled();
A1686	expect(
A1686	expect(button(SAVE)).toBeDisabled();
A1686	expect(screen.getByText('Описание — не длиннее 1000 знаков')).toBeInTheDocument();
A1686	expect(button(SAVE)).toBeDisabled();
A1686	expect(button(SAVE)).toBeEnabled();
A1686	expect(posts()).toEqual([]);
A1686	expect(screen.getByText('Имя — от 1 до 200 знаков')).toBeInTheDocument();
A1686	expect(button(SAVE)).toBeDisabled();
A1686	expect(screen.queryByText('Имя — от 1 до 200 знаков')).toBeNull();
A1686	expect(button(SAVE)).toBeEnabled();
A1687	expect(await screen.findByRole('region', { name: 'Новый набор' })).toBeInTheDocument();
A1687	expect(within(await section()).getByText('Создан: черновик 1')).toHaveAttribute(
A1687	expect(bodyOf(CREATE)).toEqual({
A1687	expect(posts()).toEqual([CREATE]);
A1687	expect(
A1687	expect(await screen.findByRole('region', { name: 'альфа' })).toBeInTheDocument();
A1687	expect(bodyOf(DRAFT)).toEqual({
A1687	expect(screen.getByRole('radio', { name: 'с экономией' })).toBeChecked();
A1687	expect(await within(await section()).findByText('Без изменений')).toHaveAttribute(
A1687	expect(bodyOf(DRAFT)).toEqual({
A1687	expect(await screen.findByRole('region', { name: 'альфа' })).toBeInTheDocument();
A1687	expect(posts()).toEqual([]);
A1687	expect(await screen.findByRole('table')).toBeInTheDocument();
A1687	expect(posts()).toEqual([]);
A1690	expect(within(alert).getByText(REJECTED.detail)).toBeInTheDocument();
A1690	expect(
A1690	expect(within(alert).queryByRole('button')).toBeNull();
A1690	expect(field(NAME)).toHaveValue('Новый набор');
A1690	expect(field(DESCRIPTION)).toHaveValue('Для проверки');
A1690	expect(box('Блок Б')).toBeChecked();
A1690	expect(screen.getByRole('radio', { name: 'с экономией' })).toBeChecked();
A1690	expect(button(SAVE)).toBeEnabled();
A1690	expect(
A1690	expect(await screen.findByText('Всего наборов: 3')).toBeInTheDocument();
A1690	expect(requests(listPath())).toHaveLength(before + 1);
A1690	expect(screen.queryByRole('button', { name: 'альфа' })).toBeNull();
A1690	expect(screen.queryByRole('alert')).toBeNull();
A1691	await waitFor(() => expect(button(SAVE)).toHaveAttribute('data-loading'));
A1691	expect(requests(DRAFT)).toHaveLength(1);
A1691	expect(
A1691	expect(requests(DRAFT)).toHaveLength(1);
A1692	expect(paths.filter((path) => path.includes(text))).toEqual([]);
A1692	expect(printed.includes(text)).toBe(false);
A1692	for (const text of ['Новый набор', 'Для проверки']) expect(stored.includes(text)).toBe(false);
A1692	expect(sets.length).toBeGreaterThan(0);
A1692	expect(path).toMatch(/^\/api\/sets(\/catalog|\/\d+|\?limit=50&offset=\d+)?$/);
A1687	expect(said).toHaveAttribute('role', 'status');
A1687	expect(screen.getByText(text)).toBeInTheDocument();
A1682	expect(within(card).getByRole('heading', { level: 3 }).textContent).toBe('альфа');
A1682	expect(within(card).getByText('Короткий набор для первого знакомства')).toBeInTheDocument();
A1682	expect(within(one).getByText('опубликована 02.12.2026')).toBeInTheDocument();
A1682	expect(within(one).getByText('Вариант моделей: с экономией')).toBeInTheDocument();
A1682	expect(within(one).getByText('Проверок 2 из 4')).toBeInTheDocument();
A1682	expect(within(one).getByText('Блок AI-видимости: частично')).toBeInTheDocument();
A1682	expect(within(one).getByText(NO_GEO)).toBeInTheDocument();
A1682	expect(within(one).getByText('Блок А')).toBeInTheDocument();
A1682	expect(items(one)).toEqual(['91 · Образец первый', '92 · Образец второй', 'Метрика один']);
A1682	expect(within(one).queryByText('Аудиту не виден, пока не опубликован')).toBeNull();
A1682	expect(within(two).getByText('Вариант моделей: базовый')).toBeInTheDocument();
A1682	expect(within(two).getByText('Аудиту не виден, пока не опубликован')).toBeInTheDocument();
A1682	expect(within(two).queryByText(/^опубликована/)).toBeNull();
A1682	expect(within(two).getByText('Блок AI-видимости: целиком')).toBeInTheDocument();
A1682	expect(within(two).queryByText(NO_GEO)).toBeNull();
A1682	expect(items(two)).toEqual([
A1682	expect(within(two).getByText('Коды вне справочника')).toBeInTheDocument();
A1682	expect(within(two).getByText('zz_old — нет в справочнике')).toBeInTheDocument();
A1682	expect(
A1682	expect(
A1682	expect(within(box).getByText('в архиве с 05.12.2026')).toBeInTheDocument();
A1682	expect(within(box).getByText('Проверок 1 из 4')).toBeInTheDocument();
A1682	expect(within(box).getByText('Блок AI-видимости: нет в наборе')).toBeInTheDocument();
A1682	expect(items(box)).toEqual(['92 · Образец второй', 'Выдача два']);
A1682	expect(within(box).getByText('Проверок 4 из 4')).toBeInTheDocument();
A1682	expect(within(box).getByText('Блок AI-видимости: целиком')).toBeInTheDocument();
A1682	expect(items(box)).toEqual([
A1683	expect(within(await cardOf('альфа')).queryAllByRole('button')).toEqual([]);
A1683	expect(screen.getByRole('heading', { level: 4, name: 'Версия 2 · черновик' })).toBeVisible();
A1687	expect(requests(PUBLISH)).toEqual([]);
A1687	expect(await screen.findByRole('heading', { name: 'Версия 2 · активная' })).toBeVisible();
A1687	expect(requests(PUBLISH)).toHaveLength(1);
A1687	expect(bodyOf(PUBLISH)).toEqual({ expected: [12, 3] });
A1687	expect(requests(setPath(2))).toHaveLength(2);
A1687	expect(screen.queryByText('Черновик 1 станет активной версией')).toBeNull();
A1687	expect(requests(PUBLISH)).toEqual([]);
A1687	expect(requests('/api/sets/3/publish')).toEqual([]);
A1688	expect(bodyOf(ARCHIVE)).toEqual({ expected_active: 1 });
A1688	expect(requests(ARCHIVE)).toHaveLength(1);
A1688	expect(button('В архив')).toBeDisabled();
A1688	expect(screen.getByText('Сначала опубликуйте или удалите черновик')).toBeInTheDocument();
A1688	expect(
A1688	expect(screen.queryByRole('heading', { name: 'Версия 2 · черновик' })).toBeNull(),
A1688	expect(bodyOf(DISCARD)).toEqual({ expected: [12, 3] });
A1688	expect(await screen.findByText('Всего наборов: 3')).toBeInTheDocument();
A1688	expect(queryButton('Бета')).toBeNull();
A1688	expect(bodyOf('/api/sets/3/discard')).toEqual({ expected: [21, 0] });
A1688	expect(requests(listPath())).toHaveLength(2);
A1689	expect(make).toBeDisabled();
A1689	expect(screen.getByText('Имя — от 1 до 200 знаков')).toBeInTheDocument();
A1689	expect(make).toBeDisabled();
A1689	expect(make).toBeEnabled();
A1689	expect(await cardOf('Копия')).toBeInTheDocument();
A1689	expect(bodyOf(COPIES)).toEqual({ version_id: versionId, name: 'Копия' });
A1689	expect(requests(COPIES)).toHaveLength(1);
A1689	expect(queryButton('Копировать')).toBeNull();
A1689	expect(button('Изменить описание')).toBeEnabled();
A1689	expect(field).toHaveValue(ALPHA.description);
A1689	expect(await screen.findByText('Новое описание')).toBeInTheDocument();
A1689	expect(bodyOf(DESCRIPTION)).toEqual({ description: 'Новое описание\nвторая строка' });
A1689	expect(requests(DRAFT)).toEqual([]);
A1689	expect(screen.getByRole('heading', { name: 'Версия 2 · черновик' })).toBeVisible();
A1689	expect(screen.getByText('Описание — не длиннее 1000 знаков')).toBeInTheDocument();
A1689	expect(button('Сохранить описание')).toBeDisabled();
A1689	expect(button('Сохранить описание')).toBeEnabled();
A1689	expect(screen.queryByText(/ничего не меняется/i)).toBeNull();
A1690	expect(within(alert).getByText(CONFLICT.detail)).toBeInTheDocument();
A1690	expect(within(alert).getByText('Правки не сохранены')).toBeInTheDocument();
A1690	await waitFor(() => expect(requests(setPath(2))).toHaveLength(before + 1));
A1690	expect(screen.queryByRole('alert')).toBeNull();
A1690	expect(bodyOf(PUBLISH, 1)).toEqual({ expected: [12, 4] });
A1690	await waitFor(() => expect(box()).not.toBeChecked());
A1690	expect(box()).toBeChecked();
A1690	expect(within(alert).getByText('Правки не сохранены')).toBeInTheDocument();
A1690	expect(bodyOf(DRAFT)).toMatchObject({ expected: [12, 3] });
A1690	await waitFor(() => expect(requests(setPath(2))).toHaveLength(before + 1));
A1690	await waitFor(() => expect(box()).not.toBeChecked());
A1690	expect(screen.queryByRole('alert')).toBeNull();
A1690	expect(bodyOf(DRAFT, 1)).toMatchObject({ expected: [12, 4] });
A1690	expect(await screen.findByRole('alert')).toHaveTextContent(TOO_MANY_CHANGES.detail);
A1690	expect(screen.getByRole('timer').textContent).toBe('Можно снова через 2 мин');
A1690	expect(within(screen.getByRole('alert')).queryByRole('timer')).toBeNull();
A1690	for (const name of held) expect(button(name)).toBeDisabled();
A1690	expect(button(YES)).toBeDisabled();
A1690	for (const name of held) expect(button(name)).toBeEnabled();
A1690	expect(screen.queryByRole('timer')).toBeNull();
A1690	expect(requests(PUBLISH)).toHaveLength(2);
A1690	expect(alert).toHaveTextContent('Сервис занят — повторите через минуту');
A1690	expect(screen.getByRole('timer').textContent).toBe('Можно снова через 1 мин');
A1690	expect(again).toBeDisabled();
A1690	expect(again).toBeEnabled();
A1690	expect(requests(ARCHIVE)).toHaveLength(2);
A1690	expect(bodyOf(ARCHIVE, 1)).toEqual({ expected_active: 1 });
A1690	expect(within(alert).getByText('Запись могла пройти — обновите страницу')).toBeInTheDocument();
A1690	await waitFor(() => expect(requests(setPath(2))).toHaveLength(before + 1));
A1690	expect(screen.queryByRole('heading', { name: 'Версия 2 · черновик' })).toBeNull(),
A1690	expect(within(alert).getByText(PERMISSION.detail)).toBeInTheDocument();
A1690	expect(within(alert).queryByRole('button')).toBeNull();
A1690	expect(await screen.findByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
A1690	expect(screen.getByRole('status')).toHaveTextContent(/закончился — войдите снова/);
A1690	expect(screen.queryByRole('region', { name: TITLE })).toBeNull();
A1691	await waitFor(() => expect(button(act_)).toHaveAttribute('data-loading'));
A1691	expect(requests(path)).toHaveLength(1);
A1691	expect(requests(path)).toHaveLength(1);
A1693	expect(files.length).toBeGreaterThan(5);
A1693	expect([file, code]).not.toEqual([
A1693	expect([file, [...code.matchAll(/\bcolor="[^"]*"/g)]]).toEqual([file, []]);
A1693	expect([file, shades.filter((value) => value !== 'dimmed')]).toEqual([file, []]);
A1693	expect(list).toContain("from '../theme/table.module.css'");
A1680	expect(
A1680	expect(await rows()).toEqual(ROWS_N);
A1680	expect(within(section).getByText('Всего наборов: 4')).toBeInTheDocument();
A1680	expect(queryButton(MORE)).toBeNull();
A1680	expect(requests(listPath())).toHaveLength(1);
A1680	expect(requests(CATALOG_PATH)).toHaveLength(1);
A1680	expect(row.map((cell) => cell.getAttribute('data-label'))).toEqual(COLUMNS);
A1680	expect(await rows()).toEqual(ROWS_N.slice(0, 2));
A1680	expect(screen.getByText('Всего наборов: 4')).toBeInTheDocument();
A1680	await waitFor(async () => expect(await rows()).toEqual(ROWS_N));
A1680	expect(requests(listPath(2))).toHaveLength(1);
A1680	expect(requests(listPath())).toHaveLength(1);
A1680	expect(queryButton(MORE)).toBeNull();
A1680	expect(screen.getByText('Всего наборов: 120')).toBeInTheDocument();
A1680	expect(await screen.findByText('Всего наборов: 121')).toBeInTheDocument();
A1680	expect(screen.getByRole('button', { name: MORE })).toBeEnabled();
A1680	expect(await screen.findByRole('region', { name: 'Все проверки' })).toBeInTheDocument();
A1680	expect(screen.queryByRole('table')).toBeNull();
A1680	expect(await rows()).toEqual(ROWS_N);
A1680	expect(said).toHaveAttribute('role', 'status');
A1680	expect(await rows()).toEqual(ROWS_N);
A1680	expect(requests(listPath())).toHaveLength(2);
A1681	expect(
A1681	expect(within(section).getByRole('button', { name: BUILD })).toBeEnabled();
A1681	expect(
A1681	expect(within(section).queryByText(/соберите первый/)).toBeNull();
A1681	expect(queryButton(BUILD)).toBeNull();
A1681	expect(screen.queryByText(/^Своих наборов нет/)).toBeNull();
A1681	expect(screen.getByRole('button', { name: BUILD })).toBeEnabled();
A1681	expect(within(section).getByRole('status')).toHaveTextContent(
A1681	expect(within(section).getByText('Наборы соберутся после загрузки')).toBeInTheDocument();
A1681	expect(queryButton(BUILD)).toBeNull();
A1681	expect(queryButton('Копировать')).toBeNull();
A1683	expect(screen.getByRole('button', { name: BUILD })).toBeEnabled();
A1683	expect(await alphaSteps(user)).toEqual(STEPS);
A1683	expect(await rows()).toEqual(ROWS_N);
A1683	expect(queryButton(BUILD)).toBeNull();
A1683	expect(await alphaSteps(user)).toEqual([]);
A1683	expect(screen.getByText('Короткий набор для первого знакомства')).toBeInTheDocument();
A1684	expect(
A1684	expect(blocksOf([])).toEqual([]);
A1684	expect(tickOf(['91', '92'], set('91', '92', '93'))).toBe('all');
A1684	expect(tickOf(['91', '92'], set('92'))).toBe('some');
A1684	expect(tickOf(['91', '92'], set('93'))).toBe('none');
A1684	expect(tickOf([], set('91'))).toBe('none');
A1684	expect([...withBlock(['91', '92'], set('92', '93'))].sort()).toEqual(['91', '92', '93']);
A1684	expect([...withBlock(['91', '92'], set('91', '92', '93'))]).toEqual(['93']);
A1684	expect([...withBlock(['91', '92'], set())].sort()).toEqual(['91', '92']);
A1684	expect([...withCode('92', before)].sort()).toEqual(['91', '92']);
A1684	expect([...withCode('91', before)]).toEqual([]);
A1684	expect([...before]).toEqual(['91']);
A1684	expect(markedOf(CATALOG_K.checks, set('91', '93', 'zz_old', 'm_one'))).toBe(2);
A1684	expect(markedOf(CATALOG_K.answers, set('a_two'))).toBe(1);
A1685	expect(aiBlockOf(chosen, CATALOG_K.metrics)).toBe(expected);
A1685	expect(aiBlockOf(new Set(ALL_CHECKS.versions[0]?.codes), CATALOG_K.metrics)).toBe('whole');
A1685	expect(aiBlockOf(set('m_one'), [])).toBe('absent');
A1685	expect(words.sets.aiBlock).toEqual({
A1682	expect(parts.blocks.map((block) => [block.block, block.checks.map((c) => c.code)])).toEqual([
A1682	expect(parts.metrics.map((metric) => metric.code)).toEqual(['m_one', 'm_two', 'm_three']);
A1682	expect(parts.answers).toEqual([]);
A1682	expect(parts.strangers).toEqual(['zz_old']);
A1682	expect(parts.answers.map((answer) => answer.code)).toEqual(['a_two']);
A1682	expect(parts.strangers).toEqual([]);
A1686	expect(nameProblem(name)).toBe(expected);
A1686	expect(descriptionProblem(description)).toBe(expected);
A1686	expect(codesProblem(set())).toBe(words.sets.noCodes);
A1686	expect(codesProblem(set('91'))).toBeNull();
A1686	expect(codesProblem(many(300))).toBeNull();
A1686	expect(codesProblem(many(301))).toBe(words.sets.tooManyCodes);
A1686	expect(words.sets).toMatchObject({
A1687	expect(saveSign(ALPHA)).toEqual([12, 3]);
A1687	expect(saveSign(ALL_CHECKS)).toEqual([1, 0]);
A1687	expect(saveSign(BETA)).toEqual([21, 0]);
A1687	expect(saveSign(GAMMA)).toBeNull();
A1687	expect(draftSign(ALPHA)).toEqual([12, 3]);
A1687	expect(draftSign(ALL_CHECKS)).toBeNull();
A1687	expect([activeNumber(ALPHA), activeNumber(BETA), activeNumber(GAMMA)]).toEqual([1, null, null]);
A1687	expect([...startOf(ALPHA).chosen]).toEqual(ALPHA.versions[1]?.codes);
A1687	expect(startOf(ALPHA).models).toBe('base');
A1687	expect([[...startOf(activeOnly).chosen], startOf(activeOnly).models]).toEqual([
A1687	expect([[...startOf(GAMMA).chosen], startOf(GAMMA).models]).toEqual([['92', 'a_two'], 'lite']);
A1687	expect(startOf({ ...GAMMA, versions: [] })).toEqual({ chosen: new Set(), models: 'base' });
A1687	expect(createBody('  Новый  ', 'Для проверки', set('m_one', '92', '91'), 'lite')).toEqual({
A1687	expect(draftBody([12, 3], set('93', '91'), 'base')).toEqual({
A1680	expect(rowsOf([page([ALL, A, B], 5), page([moved, G], 5)])).toEqual([ALL, A, B, G]);
A1680	expect(rowsOf([])).toEqual([]);
A1680	expect(nextOffset([page([ALL, A], 4)])).toBe(2);
A1680	expect(nextOffset([page([ALL, A], 4), page([B], 4)])).toBe(3);
A1680	expect(nextOffset([page([ALL, A], 4), page([B, G], 4)])).toBeUndefined();
A1680	expect(nextOffset([page([ALL, A], 4), page([], 4)])).toBeUndefined();
A1680	expect(nextOffset([])).toBeUndefined();
A1680	expect(ITEMS_N.map(statusWord)).toEqual([
A1681	expect(onlyAllChecks([ALL], 1)).toBe(true);
A1681	expect(onlyAllChecks([], 0)).toBe(true);
A1681	expect(onlyAllChecks([ALL], 2)).toBe(false);
A1681	expect(onlyAllChecks([A], 1)).toBe(false);
A1682	expect(numbers(shownVersions(ALPHA))).toEqual([1, 2]);
A1682	expect(numbers(shownVersions(BETA))).toEqual([1]);
A1682	expect(numbers(shownVersions(twoArchived))).toEqual([2]);
A1682	expect(shownVersions(withOld).map((v) => v.status)).toEqual(['active', 'draft']);
A1682	expect(shownVersions({ ...GAMMA, versions: [] })).toEqual([]);
A1689	expect(copySource(ALPHA)?.version_id).toBe(11);
A1689	expect(copySource(ALL_CHECKS)?.version_id).toBe(1);
A1689	expect(copySource(twoArchived)?.version_id).toBe(32);
A1689	expect(copySource(BETA)).toBeNull();
A1688	expect([wholeOnDiscard(ALPHA), wholeOnDiscard(BETA), wholeOnDiscard(GAMMA)]).toEqual([
A1688	expect([draftOf(ALPHA)?.number, draftOf(BETA)?.number, draftOf(GAMMA)]).toEqual([
-	expect(screen.queryByText(/^Не обновилось/)).toBeNull();
-	expect(queryButton(AGAIN)).toBeNull();
-	expect(screen.getByRole('status')).toHaveTextContent(ASKING);
-	expect(queryButton(RETRY)).toBeNull();
-	expect(await screen.findByText(UNAVAILABLE)).toHaveAttribute('role', 'status');
-	expect(requests(listPath())).toHaveLength(0);
-	expect(requests(CATALOG_PATH)).toHaveLength(2);
-	expect(queryButton(RETRY)).toBeNull();
-	expect(screen.getByRole('status')).toHaveTextContent(ASKING);
-	expect(queryButton(RETRY)).toBeNull();
-	expect(await screen.findByText('Такого адреса нет')).toHaveAttribute('role', 'status');
-	expect(requests(setPath(2))).toHaveLength(2);
-	expect(queryButton(RETRY)).toBeNull();
-	expect(screen.getByRole('status')).toHaveTextContent(ASKING);
-	expect(screen.queryByRole('region', { name: ALPHA.name })).toBeNull();
-	expect(await screen.findByRole('region', { name: BETA.name })).toBeInTheDocument();
-	expect(await screen.findByText(/в архиве с/)).toBeInTheDocument();
-	expect(screen.getByRole('region', { name: ALPHA.name })).toBeInTheDocument();
-	expect(queryButton('Сохранить черновик')).toBeNull();
-	expect(screen.queryByRole('checkbox')).toBeNull();
-	expect(await screen.findByRole('table')).toBeInTheDocument();
-	expect((await screen.findByText(STALE)).closest('[role="status"]')).not.toBeNull();
-	expect(screen.getByText('Опубликован: версия 2')).toBeInTheDocument();
-	expect(screen.getByText('Аудиту не виден, пока не опубликован')).toBeInTheDocument();
-	expect(screen.queryByText('Аудиту не виден, пока не опубликован')).toBeNull();
-	expect(requests(setPath(2))).toHaveLength(3);
-	expect(await screen.findByText(STALE)).toBeInTheDocument();
-	expect(names()).toEqual(['Все проверки', 'альфа', 'Бета', 'Гамма']);
-	expect(names()).toEqual(['Все проверки', 'альфа', 'Бета']);
-	expect(await screen.findByText(/^Не обновилось: Сервис временно недоступен/)).toBeVisible();
-	expect(screen.getByRole('checkbox', { name: /^92/ })).not.toBeChecked();
-	expect(screen.getByRole('checkbox', { name: /^92/ })).toBeChecked();
-	expect(await screen.findByText(STALE)).toBeInTheDocument();
-	expect(names()).toHaveLength(4);
-	expect(said).toHaveAttribute('role', 'status');
-	expect(said.parentElement).toContainElement(button(MORE));
-	expect(names()).toEqual(['Все проверки', 'альфа']);
-	await waitFor(() => expect(button(MORE)).toHaveAttribute('data-loading', 'true'));
-	expect(screen.getByText(UNAVAILABLE)).toBeInTheDocument();
-	await waitFor(() => expect(names()).toEqual(['Все проверки', 'альфа', 'Бета', 'Гамма']));
-	expect(screen.queryByText(UNAVAILABLE)).toBeNull();
-	expect(requests(listPath(2))).toHaveLength(2);
-	expect(button(MORE)).toHaveAttribute('data-loading', 'true');
-	expect(await screen.findByText(/^Не обновилось/)).toBeInTheDocument();
-	expect(button(MORE)).not.toHaveAttribute('data-loading');
-	expect(button(MORE)).toBeDisabled();
-	await waitFor(() => expect(button(MORE)).toBeEnabled());
-	await waitFor(() => expect(names()).toHaveLength(4));
A1690	await waitFor(() => expect(button(name)).not.toHaveAttribute('data-loading'));
A1690	expect(button(name)).toBeDisabled();
A1690	expect(button(name)).toBeDisabled();
A1690	expect(requests(path)).toHaveLength(asked);
A1690	expect(button(name)).toBeEnabled();
A1690	await waitFor(() => expect(requests(path)).toHaveLength(asked + 1));
A1690	expect(await screen.findByText(BUSY)).toBeInTheDocument();
A1690	expect(await screen.findByRole('table')).toBeInTheDocument();
A1690	expect(await screen.findByText(new RegExp(`^Не обновилось: ${BUSY} — `))).toBeInTheDocument();
A1690	expect(await screen.findByText(BUSY)).toBeInTheDocument();
A1690	await waitFor(() => expect(names()).toHaveLength(4));
```

Примеры спеки (`delivery/active/spec.md`): A1680 A1681 A1682 A1683 A1684 A1685 A1686 A1687 A1688 A1689 A1690 A1691 A1692 A1693 A1694.

Привязаны к примерам: **A1680 A1681 A1682 A1683 A1684 A1685 A1686 A1687 A1688 A1689 A1690 A1691 A1692 A1693 A1694**. Остальные 48 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 48

## Harness metrics (this shipment)

<!-- scripts/delivery_metrics.py на вершине до сдачи; ручные поля — исполнитель -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 37 code (+9 outside breakers §3.4, с `INDEX.md` коммита сдачи — +10) / +3943/-68 (net +3875), база — вершина Ч2.4 |
| commits | 27 до сдачи и коммит сдачи |
| time_to_accepted_spec | 1.8h по скрипту: подпись владельца 2026-12-14T11:04:46Z |
| rework_after_done | 0 — сдача одна |
| harness_hardened | yes — frontend/src/api/sets.test.ts, frontend/src/sets/SetBuilder.test.tsx, frontend/src/sets/SetCard.test.tsx, frontend/src/sets/SetsPage.test.tsx (новые оракулы) |
| implement_retries | 2 — выжившие порчи: «Показать ещё» при перечитывании списка; сверка с кодом Ч2.3: исход без версии; задуманное красное тестов не в счёте |
| verify_fails_before_green | 1 — чтение r4: набор ушёл в архив по дороге к сборке — пустой экран. CI вершины сдачи ещё не было |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Убрано исполнителем 2026-12-15: свои Vite, заглушка и Chrome пробы — после окна живых процессов нет;
профиль Chrome, устаревшие бандлы. Рабочая копия, ветка и бандл вершины сдачи — до слова ведущей
«опубликовано».
