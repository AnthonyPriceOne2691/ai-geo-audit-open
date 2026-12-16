// A855: после входа начальная страница приложения — экран «Аудиты» в раме Ч1.11; без пропуска — вход,
// список не спрошен. A1661, A1694: «Справочник проверок» и «Наборы проверок» — свои страницы рамы со
// своими пунктами меню; данные страницы спрошены, когда она открыта. Тексты — литералами спек (L36,
// L317).
import { QueryClient } from '@tanstack/react-query';
import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest';

import { App } from './App';
import { QueuePage } from './audits/QueuePage';
import { answerQueue, L_cur } from './test/audits';
import { answerSections } from './test/frame';
import { REFERENCE_F, REFERENCE_PATH } from './test/reference';
import { renderWithProviders } from './test/render';
import { requests } from './test/server';
import { signIn } from './test/session';
import { CATALOG_PATH, listPath } from './test/sets';
import { address, menu, openAt, pageTitle } from './test/shell';

const TITLE = 'Аудиты';
const REFERENCE = 'Справочник проверок';
const SETS = 'Наборы проверок';
const EMPTY = 'Сейчас ничего не идёт и не ждёт';
const LIST = 'GET /api/audits?view=current&page=1&limit=100';
const ORDER = ['21', '23', '25', '17', '19', '12', '9', '11', '15', '16'];

/** Меню рамы забирает место: таблица шире него прокручивается в себе, а не срезана карточкой. */
const scrolls = (table: HTMLElement): boolean =>
  table.closest('.mantine-TableScrollContainer-scrollContainer') !== null;
const tick = (ms = 30): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));
const listRequests = (): string[] =>
  requests()
    .filter((seen) => seen.path.startsWith('/api/audits'))
    .map((seen) => `${seen.method} ${seen.path}`);
const queue = (): Promise<HTMLElement> => screen.findByRole('region', { name: TITLE });

/** Строки тела таблицы очереди — текстами ячеек, когда пришли данные. */
async function queueRows(): Promise<string[][]> {
  const region = await queue();
  await within(region).findByText('n21.example.test');
  return within(region)
    .getAllByRole('row')
    .slice(1)
    .map((row) =>
      within(row)
        .getAllByRole('cell')
        .map((cell) => cell.textContent ?? ''),
    );
}

// Страницы сборки читают «Аудиты», справочник и наборы: тест, который рисует `App`, называет их
// ответы (F30).
beforeEach(() => {
  answerSections(REFERENCE_F);
});

afterEach(() => {
  openAt('/');
});

describe('A855: экран «Аудиты» — начальная страница приложения', () => {
  it('A855: без пропуска — вход, запросов `/api/audits` нет', async () => {
    render(<App />);
    expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
    await tick();
    expect(listRequests()).toEqual([]);
  });

  it('A855: с пропуском и пустым `current` — «Аудиты» в раме, список спрошен один раз, прочие страницы — нет', async () => {
    answerQueue();
    signIn();
    render(<App />);
    expect(await within(await queue()).findByText(EMPTY)).toBeInTheDocument();
    expect(pageTitle()).toBe(TITLE);
    expect(screen.getAllByRole('heading', { name: TITLE })).toHaveLength(1);
    expect(scrolls(within(await queue()).getByRole('table'))).toBe(true);
    expect(screen.getByRole('main')).toContainElement(await queue());
    await tick();
    expect(listRequests()).toEqual([LIST]);
    expect(requests(REFERENCE_PATH)).toEqual([]);
    expect(requests(CATALOG_PATH)).toEqual([]);
    // Наборы читает отбор «Набор» самих «Аудитов» (Ч3.12г1); раздел наборов не открыт — каталога нет.
    expect(requests(listPath())).toHaveLength(1);
    expect(address()).toBe('/');
  });

  it('A855: с пропуском и `L_cur` — те же строки, что у экрана «Аудиты» (A802)', async () => {
    answerQueue(L_cur);
    signIn();
    render(<App />);
    const shown = await queueRows();
    expect(shown.map(([id]) => id)).toEqual(ORDER);
    cleanup();
    renderWithProviders(<QueuePage />, { signedIn: true });
    expect(await queueRows()).toEqual(shown);
  });

  // `App` клиента кэша не отдаёт. Провайдер кэша зовёт `mount` своего клиента, когда встаёт (так он
  // описан), и шпион видит каждый клиент под `App`: клиент в разметке дал бы новый на отрисовку.
  it('A855: новая отрисовка `App` — клиент кэша тот же объект (L231)', async () => {
    const mounted = vi.spyOn(QueryClient.prototype, 'mount');
    onTestFinished(() => mounted.mockRestore());
    answerQueue();
    signIn();
    const { rerender } = render(<App />);
    await within(await queue()).findByText(EMPTY);
    rerender(<App />);
    await tick();
    expect(new Set(mounted.mock.contexts).size).toBe(1);
    expect(listRequests()).toEqual([LIST]);
  });
});

describe('A1661, A1694: справочник и наборы — страницы рамы', () => {
  it('A1661 К12, A1694 К15: без пропуска по адресу страницы — вход, запросов справочника и наборов нет', async () => {
    for (const path of ['/reference', '/sets']) {
      openAt(path);
      render(<App />);
      expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
      await tick();
      expect(address()).toBe(path);
      cleanup();
    }
    expect(requests(REFERENCE_PATH)).toEqual([]);
    expect(requests(CATALOG_PATH)).toEqual([]);
    expect(requests(listPath())).toEqual([]);
  });

  it('A1661 К12, A1694 К15: с пропуском — меню из трёх страниц; пункт открывает свою, данные спрошены по одному разу', async () => {
    const user = userEvent.setup();
    signIn();
    render(<App />);
    await within(await queue()).findByText(EMPTY);
    expect(menu()).toEqual([TITLE, REFERENCE, SETS]);
    for (const [title, path] of [
      [REFERENCE, '/reference'],
      [SETS, '/sets'],
    ] as const) {
      await user.click(screen.getByRole('link', { name: title }));
      const section = await screen.findByRole('region', { name: title });
      expect(scrolls(await within(section).findByRole('table'))).toBe(true);
      expect(screen.getByRole('main')).toContainElement(section);
      expect(screen.queryByRole('region', { name: TITLE })).toBeNull();
      expect(pageTitle()).toBe(title);
      expect(screen.getAllByRole('heading', { name: title })).toHaveLength(1);
      expect(address()).toBe(path);
    }
    expect(requests(REFERENCE_PATH)).toHaveLength(1);
    expect(requests(CATALOG_PATH)).toHaveLength(1);
    // Первую страницу наборов читают двое: отбор «Набор» у «Аудитов» (Ч3.12г1) и раздел наборов.
    expect(requests(listPath())).toHaveLength(2);
    // Возврат на «Аудиты» читает наборы отбора заново: новый набор встаёт в отбор без перезагрузки.
    await user.click(screen.getByRole('link', { name: TITLE }));
    await within(await queue()).findByText(EMPTY);
    expect(requests(listPath())).toHaveLength(3);
  });
});
