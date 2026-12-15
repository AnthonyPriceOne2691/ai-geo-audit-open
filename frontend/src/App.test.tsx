// A855: временная рамка до рамы — главная страница после входа начинается с экрана «Аудиты», под
// ним заглушка с именем сервиса, выбором схемы и проверкой связи; без пропуска — вход, список не
// спрошен. Порядок экранов — порядком в документе: тест краснеет утверждением о нём, а не ошибкой
// импорта (L170). Тексты — литералами спеки (L36, L317).
// A1661, A1694: разделы «Справочник проверок» и под ним «Наборы проверок» — под «Аудитами», над
// заглушкой; без пропуска не спрошены.
import { QueryClient } from '@tanstack/react-query';
import { cleanup, render, screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest';

import { App } from './App';
import { QueuePage } from './audits/QueuePage';
import { SERVICE_NAME } from './brand';
import { answerQueue, L_cur } from './test/audits';
import { reply, sample } from './test/contract';
import { answerSections } from './test/frame';
import { REFERENCE_F, REFERENCE_PATH } from './test/reference';
import { renderWithProviders } from './test/render';
import { answer, requests } from './test/server';
import { signIn } from './test/session';
import { CATALOG_PATH, listPath } from './test/sets';
import { words } from './words';

const TITLE = 'Аудиты';
const REFERENCE = 'Справочник проверок';
const SETS = 'Наборы проверок';
const EMPTY = 'Сейчас ничего не идёт и не ждёт';
const LIST = 'GET /api/audits?view=current&page=1&limit=100';
const ORDER = ['21', '23', '25', '17', '19', '12', '9', '11', '15', '16'];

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

// На заглушке — проверка связи, над ней — разделы рамки: тест, который рисует `App`, называет их
// ответы (F30).
beforeEach(() => {
  answer('GET', '/api/health', reply(sample('health-ok')));
  answerSections();
});

describe('A855: экран «Аудиты» на главной странице до рамы', () => {
  it('A855: без пропуска — вход, запросов `/api/audits` нет', async () => {
    render(<App />);
    expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
    await tick();
    expect(listRequests()).toEqual([]);
  });

  it('A855: с пропуском и пустым `current` — «Аудиты» первым, над заглушкой', async () => {
    const address = window.location.href;
    answerQueue();
    signIn();
    render(<App />);
    await screen.findByRole('heading', { level: 1, name: SERVICE_NAME });
    expect(screen.getAllByRole('heading')[0]?.textContent).toBe(TITLE);
    // Заглушка — после экрана целиком: не в нём и не вокруг него.
    const stub = screen.getByRole('main');
    expect((await queue()).compareDocumentPosition(stub)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(within(stub).getByRole('heading', { level: 1 }).textContent).toBe(SERVICE_NAME);
    expect(within(stub).getByRole('radiogroup', { name: words.scheme.label })).toBeInTheDocument();
    expect(within(stub).getByRole('status')).toBeInTheDocument();
    expect(await within(await queue()).findByText(EMPTY)).toBeInTheDocument();
    await tick();
    expect(listRequests()).toEqual([LIST]);
    const menus = ['navigation', 'menu', 'menubar'].filter(
      (role) => screen.queryAllByRole(role).length > 0,
    );
    expect(menus).toEqual([]);
    expect(window.location.href).toBe(address);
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

describe('A1661, A1694: разделы справочника и наборов на главной странице до меню', () => {
  it('A1661 К12, A1694 К15: без пропуска — вход, запросов справочника и наборов нет', async () => {
    render(<App />);
    expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
    await tick();
    expect(requests(REFERENCE_PATH)).toEqual([]);
    expect(requests(CATALOG_PATH)).toEqual([]);
    expect(requests(listPath())).toEqual([]);
  });

  it('A1661 К12: с пропуском — раздел справочника над заглушкой; меню и смены адреса нет', async () => {
    const address = window.location.href;
    answerSections(REFERENCE_F);
    signIn();
    render(<App />);
    const section = await screen.findByRole('region', { name: REFERENCE });
    await within(section).findByRole('table');
    const stub = screen.getByRole('main');
    expect(within(stub).getByRole('heading', { level: 1 }).textContent).toBe(SERVICE_NAME);
    expect(section.compareDocumentPosition(stub)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(stub.contains(section)).toBe(false);
    const titles = screen.getAllByRole('heading', { level: 2 }).map((title) => title.textContent);
    expect(titles.slice(0, 2)).toEqual([TITLE, REFERENCE]);
    expect(requests(REFERENCE_PATH)).toHaveLength(1);
    const menus = ['navigation', 'menu', 'menubar'].filter(
      (role) => screen.queryAllByRole(role).length > 0,
    );
    expect(menus).toEqual([]);
    expect(window.location.href).toBe(address);
  });

  it('A1694 К15: с пропуском — «Аудиты», под ними «Справочник проверок», «Наборы проверок», затем заглушка', async () => {
    answerSections(REFERENCE_F);
    signIn();
    render(<App />);
    const reference = await screen.findByRole('region', { name: REFERENCE });
    const sets = await screen.findByRole('region', { name: SETS });
    await within(sets).findByRole('table');
    const stub = screen.getByRole('main');
    const titles = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent);
    expect(titles.slice(0, 3)).toEqual([TITLE, REFERENCE, SETS]);
    expect(reference.compareDocumentPosition(sets)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(sets.compareDocumentPosition(stub)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(stub.contains(sets)).toBe(false);
    expect(requests(CATALOG_PATH)).toHaveLength(1);
    expect(requests(listPath())).toHaveLength(1);
  });
});
