# Verify report — Ч3.12г1 «Статус, режим, набор»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**Чтец:** r4 — экран: «да» на `24775bb4`, затем на разницу до `87dc8da5` (2026-12-16); две фразы
документов исправлены в `52c17a74`.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-16T09:32:04Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T11:02:05Z на `3749227`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: r4, 2026-12-16.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

## Прогоны на машине

| Что | На чём | Итог |
|---|---|---|
| `tsc`, eslint всего фронта | `b330f694`, 2026-12-16T10:20Z | код 0 |
| весь набор Vitest, первый прогон | `b330f694`, 2026-12-16T10:20Z | красный: файлов 66 из 67; в `QueuePage.create.test.tsx` тест с ожиданием 125 с вышел за предел 5 с при нагрузке машины до 29, ещё 13 упали следом за ним |
| весь набор Vitest, повтор на том же коде | `b330f694`, 2026-12-16T10:24Z | код 0: файлов 67 из 67, тестов 1549 и один ожидаемо красный, 77 с |
| сборка и её оракул `check-dist` | `b330f694`, 2026-12-16T10:24Z | код 0 |
| порчи TS на изменённых строках | — | к сдаче не досчитаны; долю на вершине судит CI |
| хуки обеих стадий на диапазоне | `b330f694`, 2026-12-16T10:27Z | код 0 |

## Исполнение рисковых путей

- `frontend/src/audits/`: прогнал `node g1-probe.mjs http://127.0.0.1:5291/` (сценарий вне
  репозитория) — Chrome без окна на `vite preview` сборки `b330f694`; увидел: проверок 154, «нет» — 0
  at=2026-12-16T10:24:34Z:
  - ряд отборов при 1440, 1280, 1200, 1100, 1024, 800 и 390 px с меню рамы, обе схемы, имя набора в
    200 знаков и самый длинный домен: страница не шире окна, таблица внутри карточки;
  - на телефоне отборы — столбцом во всю ширину; контраст подписей и значений — от 4,5 : 1;
  - с клавиатуры: пять статусов, «Режим», «Набор»; пробел отмечает, буква выбирает, после сброса
    фокус — на первом статусе;
  - сбой наборов: закрыт только «Набор», текст и повтор внутри карточки.

## Assertion digest (ревью ожиданий, не кода)

База: `3a897789` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **110**, из них без ссылки на пример спеки:
**47**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	expect(requests(listPath())).toHaveLength(1);
-	expect(requests(listPath())).toHaveLength(2);
-	expect(requests(listPath())).toHaveLength(3);
-	expect(listPath({ ...CURRENT, ...filters })).toBe(`${CURRENT_PATH}${tail}`);
-	expect(rowsOf([page([ALL, A, B], 5), page([moved, G], 5)])).toEqual([ALL, A, B, G]);
-	expect(rowsOf([])).toEqual([]);
-	expect(nextOffset([page([ALL, A], 4)])).toBe(2);
-	expect(nextOffset([page([ALL, A], 4), page([B], 4)])).toBe(3);
-	expect(nextOffset([page([ALL, A], 4), page([B, G], 4)])).toBeUndefined();
-	expect(nextOffset([page([ALL, A], 4), page([], 4)])).toBeUndefined();
-	expect(nextOffset([])).toBeUndefined();
-	await expect(getAllSets({ signal })).resolves.toEqual([...rows, tail]);
-	expect(requests().map((seen) => seen.path)).toEqual([listPath(), listPath(50)]);
-	expect(requests().every((seen) => seen.init.signal instanceof AbortSignal)).toBe(true);
-	await expect(getAllSets()).resolves.toEqual([ALL, A]);
-	await expect(getAllSets()).rejects.toMatchObject({ message: sample('busy').body.detail });
A1897	expect(listed()).toEqual([CUR]);
A1897	expect(labels).toEqual(CURRENT_STATUSES);
A1897	expect(ticks().some((box) => (box as HTMLInputElement).checked)).toBe(false);
A1897	expect(options(NAMES.mode)).toEqual(['Все режимы', 'Срочный', 'Экономный']);
A1897	expect([chosen(NAMES.mode), chosen(NAMES.set)]).toEqual(['Все режимы', 'Все наборы']);
A1897	expect(absent(RESET)).toBe(true);
A1898	expect(listed()).toEqual([CUR, ...path]);
A1898	expect([status('В очереди'), status('На паузе')]).toSatisfy((boxes: HTMLInputElement[]) =>
A1898	expect(button(RESET)).toBeVisible();
A1899	expect(row(22)).toBeVisible();
A1899	expect([row(22), row(21), placeholders(container)]).toEqual([null, null, 3]);
A1899	expect(requests(`${CUR}&mode=urgent`)[0]?.init.signal?.aborted).toBe(true);
A1899	expect(listed()).toEqual([CUR, CUR_2, `${CUR}&mode=urgent`, `${CUR}&mode=economy`]);
A1899	expect([row(22), placeholders(container)]).toEqual([null, 3]);
A1899	expect(row(23)).toBeVisible();
A1899	expect(screen.getByText('Показаны 1–100 из 120')).toBeVisible();
-	expect([row(22), placeholders(container)]).toEqual([null, 0]);
-	expect(row(21)).toBeVisible();
-	expect(listed()).toEqual([CUR, `${CUR}&mode=urgent`, CUR]);
-	expect(screen.getByText(WHOLE)).toBeVisible();
-	expect(screen.getByText(words.api.noResponse)).toBeVisible();
-	expect(screen.queryByText(/в очереди 3/)).toBeNull();
-	expect(row(17)).toBeVisible();
-	expect(screen.getByText(WHOLE)).toBeVisible();
A1900	expect(boxes.map((box) => box.labels?.[0]?.textContent)).toEqual(['Готов', 'Отменён']);
A1900	expect([boxes.some((box) => box.checked), chosen(NAMES.mode)]).toEqual([false, 'Срочный']);
A1900	expect((ticks() as HTMLInputElement[]).some((box) => box.checked)).toBe(false);
A1900	expect(chosen(NAMES.mode)).toBe('Срочный');
A1900	expect(listed()).toEqual([
A1901	expect(screen.getByRole('cell', { name: NOTHING })).toBeVisible();
A1901	expect(screen.queryByText(EMPTY)).toBeNull();
A1901	expect(listed()).toEqual([CUR, `${CUR}&set=4`, CUR]);
A1901	expect(screen.getByRole('cell', { name: EMPTY })).toBeVisible();
A1901	expect([screen.queryByText(NOTHING), absent(RESET)]).toEqual([null, true]);
A1901	expect(chosen(NAMES.set)).toBe('Все наборы');
-	expect(status('В работе')).toHaveFocus();
A1902	expect(requests(urgent)).toHaveLength(1);
A1902	expect(requests(urgent)).toHaveLength(2);
A1902	expect(screen.getByRole('status')).toHaveTextContent(`Не обновилось: ${words.api.noResponse}`);
A1902	expect([screen.queryByRole('status'), screen.queryByText(/^Не обновилось/)]).toEqual([
-	expect(screen.getByText(words.api.noResponse)).toBeVisible();
-	expect([screen.queryByText(words.api.noResponse), placeholders(container)]).toEqual([null, 3]);
A1903	expect(screen.queryByRole('table')).toBeNull();
A1903	expect([chosen(NAMES.set), row(22) !== null]).toEqual(['Набор А', true]);
A1903	expect(view('Текущие')).toBeChecked();
A1903	expect(screen.getByText('Показаны 101–130 из 130')).toBeVisible();
A1903	expect(listed().at(-1)).toBe(`${CUR_2}&set=4`);
A1903	expect(setReads()).toEqual([listPath()]);
-	expect(screen.queryByRole('table')).toBeNull();
-	expect([chosen(NAMES.set), row(22) !== null]).toEqual(['Набор А', true]);
-	expect(listed().at(-1)).toBe(`${CUR_2}&set=4`);
-	expect(setReads()).toEqual([listPath()]);
A1904	expect(setReads()).toEqual([listPath(), listPath(50)]);
A1904	expect(names).toEqual([
A1904	expect(names).toContain(markup);
A1904	expect(container.querySelector('img')).toBeNull();
A1905	expect(row(21)).toBeVisible();
A1905	expect([select(NAMES.set).disabled, options(NAMES.set)]).toEqual([true, ['Все наборы']]);
A1905	expect(screen.getByText(words.api.noResponse)).toBeVisible();
A1905	expect(row(19)).toBeVisible();
A1905	expect(screen.getByText(BUSY.detail ?? '')).toBeVisible();
A1905	expect([select(NAMES.set).disabled, options(NAMES.set)]).toEqual([true, ['Все наборы']]);
A1905	expect(button(RETRY)).toBeDisabled();
A1905	expect(button(RETRY)).toBeEnabled();
A1905	expect([select(NAMES.set).disabled, options(NAMES.set).length]).toEqual([false, 52]);
A1905	expect([absent(RETRY), screen.queryByText(BUSY.detail ?? '')]).toEqual([true, null]);
-	expect([select(NAMES.set).disabled, absent(RETRY)]).toEqual([true, true]);
A1906	expect(screen.queryByText(/по всей очереди/i)).toBeNull();
A1906	expect(screen.getByText(WHOLE.replace('в очереди 3', 'в очереди 4'))).toBeVisible();
A1906	expect(screen.getByText('3-й в очереди')).toBeVisible();
-	expect(options(NAMES.set).at(-1)).toBe('Новый');
-	expect([select(NAMES.set).disabled, options(NAMES.set).at(-1)]).toEqual([false, 'Новый']);
-	expect(screen.getByText(words.api.noResponse)).toBeVisible();
-	expect(button(RETRY)).toBeEnabled();
A1907	expect(RULES.get('.filters')).toMatchObject({ display: 'flex', 'flex-wrap': 'wrap' });
A1907	expect(RULES.get('.choice')).toEqual({
A1907	expect(RULES.get(`${PHONE} .filters`)).toEqual({
A1907	expect(RULES.get(`${PHONE} .choice`)).toEqual({ flex: 'none' });
A1907	expect(RULES.get(`${PHONE} .statuses`)).toEqual({
A1907	expect(filters).toHaveClass(classes.filters ?? 'нет filters');
A1907	expect(filters).toContainElement(select(NAMES.set));
A1907	expect(select(name).closest(`.${classes.choice ?? 'нет choice'}`)).not.toBeNull();
A1907	expect(ticks()[0]?.closest(`.${classes.statuses ?? 'нет statuses'}`)).not.toBeNull();
-	expect(isFiltered(NO_FILTERS)).toBe(false);
-	expect(isFiltered({ ...NO_FILTERS, status: ['queued'] })).toBe(true);
-	expect(isFiltered({ ...NO_FILTERS, mode: 'economy' })).toBe(true);
-	expect(isFiltered({ ...NO_FILTERS, set: 4 })).toBe(true);
-	expect(['urgent', 'economy', '', 'fast'].map(modeOf)).toEqual([
-	expect(STATUSES_OF).toEqual({
-	expect(withStatuses('current', chosen, ['paused', 'queued', 'done'])).toEqual({
-	expect(withStatuses('finished', chosen, ['cancelled', 'done']).status).toEqual([
-	expect(setChoices(ITEMS_CHOICE)).toEqual([
-	expect(setChoices(mixed).map(({ value }) => value)).toEqual(['', '7', '3']);
-	expect(setChoices(undefined)).toEqual([{ value: '', label: 'Все наборы' }]);
```

Примеры спеки (`delivery/active/spec.md`): A1897 A1898 A1899 A1900 A1901 A1902 A1903 A1904 A1905 A1906 A1907 A1908 A1909 A1910.

Привязаны к примерам: **A1897 A1898 A1899 A1900 A1901 A1902 A1903 A1904 A1905 A1906 A1907**. Остальные 47 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 47

## Без примера — откуда ожидание

Всего 110 утверждений, 47 без номера. Основа 3a897789, вершина кода 87dc8da5 (сверху — только документы).

| Утверждения | Откуда ожидаемое |
|---|---|
| числа запросов списка наборов в `App.test.tsx` — 3 строки (A855, A1694 прежних поставок) | решение ведущей 2026-12-15: отбор и раздел наборов читают список каждый сам; возврат на «Аудиты» читает заново |
| путь запроса с отборами (`api/audits.test.ts`) — 1 | «Договор API»: `status` повтором, `mode`, `set`; невыбранный параметра не даёт |
| `rowsOf` — 2, `nextOffset` — 5 | переехали из `sets/compose.test.ts` без правки (Ч2.5) |
| `getAllSets` — 5 | «Договор экрана», «Список наборов»: страницами до `total`, повтор — одной строкой, часть не показывается |
| ответ отбора из кэша — 3 | «Договор экрана», «Смена отбора»: ответ в кэше — сразу и перечитывается |
| числа до ответа и при сбое отбора — 5 | до ответа — решение поставки (`decisions.md`); при сбое — чтение риска, замечание 1 |
| фокус после сброса — 1 | чтение риска, замечание 3 |
| сбой отбора под другим отбором — 2 | К4: строк и сбоев прежнего отбора под новым нет |
| форма создания и возврат — 4 | К7 и «Отборы живут в состоянии экрана»; форма пришла с Ч3.11 |
| «Набор» до ответа — 1 | «Договор экрана»: список встаёт целиком, часть не показывается |
| перечитывание наборов поверх данных — 4 | К8 и правило «Прежний ответ остаётся на экране» (`UI_RULES.md`) |
| `choice.test.ts` — 11 | «Ряд отборов» и «Смена вида»: состав статусов, порядок наборов, архив, черновик |

## Ревью рисковых мест

Класс по диффу — новый модуль экрана (`audits/Filters.tsx`, `audits/choice.ts`) и запрос списка
(`api/audits.ts`, `api/sets.ts`). Безопасность не тронута: маршрутов, прав и записей нет.

- **Запрос.** Отбор уходит только известными кодами: статус, режим и номер набора берутся из списков
  экрана, а не из ввода; невыбранный параметра не даёт (A1897, A1898). Сервер незнакомое отвергает.
- **Показанное под отбором.** Ключ кэша — вид, страница и все отборы; прежний запрос отменён
  сигналом. Строки, сбой и «Не обновилось» — только своей области (A1899, A1902).
- **Числа.** Строка чисел — всей очереди и так подписана; у отбора, что не прочёлся, чисел нет: они
  застыли бы без времени.
- **Список наборов.** Читается страницами до `total`, в отбор встаёт целиком; пустая страница
  чтение останавливает. Сбой закрывает только «Набор» (A1904, A1905).
- **Разметка в имени набора** — только текстом (A1904).
- **Остаётся:** отборы теряются при уходе в другой раздел и при перезагрузке — в адрес их ставит
  отдельная поставка; набор, заведённый при открытых «Аудитах», встаёт в отбор при следующем их
  открытии.
- **Остаётся, по снимкам — правит Ч3.12в:** флажок темы при скруглении 10 px выглядит кружком, как
  выбор одного из, а рамка пустого в тёмной схеме — 1,35 : 1 при правиле «кромки — от 3 : 1». Это
  тема, а не отборы: в сборке набора флажки те же. Выбранный статус виден. На телефоне статусы стоят
  столбцом, хотя встали бы по два; длинное имя набора обрывается без многоточия; «Повторить запрос»
  стоит по центру под текстом слева.
- **Чего проба не доказывает:** сам отбор строк — ответ у неё один на почти все отборы. Его держат
  тесты (A1897–A1902).

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base refs/tmp/day-base -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 23 code (+6 outside breakers §3.4) / +1051/-107 (net +944) |
| commits | 16 до сдачи и коммит сдачи |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 |
| harness_hardened | yes — frontend/src/audits/Filters.test.tsx (новый оракул), frontend/src/audits/choice.test.ts (новый оракул) |
| implement_retries | 4 — все по чтению r4: числа при сбое отбора, подпись в начале строки и фокус после сброса — красным тестом вперёд; фразы README и решений — документами |
| verify_fails_before_green | 0 — CI запроса ещё не шёл |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

MANUAL-поля заполняет агент/человек на handoff. Если `verify_fails_before_green >= 2` при `harness_hardened: no` — по §9.2 добавь oracle/breaker/hook в этой же поставке.

## Сдача

Сдача 2026-12-16 — исполнитель; READY, вердикт и файлы подписи необратимого кладёт ведущая.

- Перенос `delivery/active/` → `delivery/archive/2026-12-16-ch3-12g-queue-filters/` одним коммитом,
  `.gitkeep` остался; урок — L570 в `archive/INDEX.md`.
- Чтение — r4: экран, запрос и документы, «да»; снимки на b330f694 — «да»; замечания к
  флажкам и раскладке отборов — в «Остаётся», правит Ч3.12в.
- Новые слова экрана — за владельцем: «Сбросить отборы», «По этим отборам аудитов нет», «по всей
  очереди» и «— в архиве» — «да» 2026-12-16; «Все режимы», «Все наборы» и место подписи «По всей
  очереди» — в вечернем списке 2026-12-16.
- Дальше — «Кто запустил» (A1908–A1910) отдельной поставкой, после маршрута списка запустивших.
- Наблюдение §13.1 — до 2026-12-23, сигнал — `observe_signal` в STATUS.
- Судья — CI запроса, номер прогона — в его описании.

## Убрано

Сценарии проб, снимки Chrome, журналы прогонов и черновики — вне git этой поставки. Ветки, копии и
бандлы снимаю после слияния.
