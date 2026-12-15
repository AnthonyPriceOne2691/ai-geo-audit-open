// A801, A802, A805, A806: экран «Аудиты» под воротами сеанса, как в приложении, — один запрос вида
// `current`, таблица по `L_cur` в порядке ответа, пустой вид одной строкой и сбой до данных:
// заготовка, слова клиента или текст сервера, «Повторить запрос» — один запрос, кнопка в загрузке.
// Тексты экрана — литералами спеки (L36, L317); слова клиента и текст сервера — из `words.api` и
// образцов договора.
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { answerQueue, CURRENT_PATH, L_cur, NOW } from '../test/audits';
import { reply, sample } from '../test/contract';
import { renderWithProviders } from '../test/render';
import { answer, json, requests } from '../test/server';
import { words } from '../words';

import { QueuePage } from './QueuePage';

const COLUMNS = ['№', 'Сайт', 'Режим', 'Статус', 'Готов к', 'Создан'];
const ORDER = ['21', '23', '25', '17', '19', '12', '9', '11', '15', '16'];
const EMPTY = 'Сейчас ничего не идёт и не ждёт';
const RETRY = 'Повторить запрос';
const BAD_GATEWAY = sample('proxy-bad-gateway').body.detail ?? '';
const BUSY = sample('busy').body;

const retry = (): HTMLElement => screen.getByRole('button', { name: RETRY });
const dropped = (): never => {
  throw new TypeError('Failed to fetch');
};
const listRequests = (): string[] =>
  requests()
    .filter((seen) => seen.path.startsWith('/api/audits'))
    .map((seen) => `${seen.method} ${seen.path}`);

/** Ответ по команде теста: видно, что на экране, пока ответа нет. */
function gate() {
  let settle: (make: () => Response) => void = () => undefined;
  const pending = new Promise<Response>((resolve, reject) => {
    settle = (make) => {
      try {
        resolve(make());
      } catch (error) {
        reject(error as Error);
      }
    };
  });
  return { reply: () => pending, settle };
}

/** Экран под воротами сеанса, как в приложении: «кто я» — до списка. */
const open = () => renderWithProviders(<QueuePage />, { signedIn: true });

/** Строки тела с данными: заготовка скрыта от дерева доступности, шапка — первая строка. */
const bodyRows = (): HTMLElement[] =>
  within(screen.getByRole('table')).getAllByRole('row').slice(1);

/** Строки заготовки — скрытые строки тела. */
const placeholders = (container: HTMLElement): HTMLElement[] => [
  ...container.querySelectorAll<HTMLElement>('tbody tr[aria-hidden="true"]'),
];

/** Текст ячейки по строкам: листья разметки по порядку, пустые — мимо. */
function lines(cell: HTMLElement): string[] {
  return [cell, ...cell.querySelectorAll<HTMLElement>('*')]
    .filter((element) => element.children.length === 0)
    .map((element) => element.textContent ?? '')
    .filter((text) => text !== '');
}

/** Ячейки строки № N — по подписи колонки у ячейки. */
function row(id: number): Record<string, string[]> {
  const found = bodyRows().find(
    (tr) => within(tr).getAllByRole('cell')[0]?.textContent === `${id}`,
  );
  if (!found) throw new Error(`строки № ${id} нет`);
  const cells = within(found).getAllByRole('cell');
  return Object.fromEntries(cells.map((cell) => [cell.dataset.label ?? '', lines(cell)]));
}

afterEach(() => {
  vi.useRealTimers();
});

describe('A801: открыть экран', () => {
  it('A801: `GET /api/audits?view=current&page=1&limit=100` — один запрос', async () => {
    answerQueue(L_cur);
    open();
    await screen.findByText('n21.example.test');
    expect(listRequests()).toEqual(['GET /api/audits?view=current&page=1&limit=100']);
  });
});

// Ячейка «Статус» и «Готов к» строк `L_cur` — литералами спеки; «сейчас» — `NOW` образцов.
const STATUS_CELLS: readonly (readonly [number, readonly string[], string])[] = [
  [21, ['В работе', 'Обход сайта', '62 %'], '10.12, 18:00'],
  [23, ['В работе', '—', '0 %'], '10.12, 16:00 — задерживается'],
  [25, ['В работе', '—', '—'], '10.12, 20:00'],
  [
    17,
    ['В очереди', 'Обход сайта', '20 %', '1-й в очереди', 'Вернулся после зависания'],
    '10.12, 19:30',
  ],
  [19, ['В очереди', '2-й в очереди'], '10.12, 21:10'],
  [12, ['В очереди', '3-й в очереди'], '11.12, 02:40'],
  [9, ['На паузе', 'Анализ страниц', '40 %'], '—'],
  [11, ['На паузе', '—', 'по лимиту расходов'], '—'],
  [15, ['Ждёт подтверждения', '99 %'], '—'],
  [16, ['Остановлен сбоем', 'Обход сайта', '35 %'], '—'],
];

describe('A802: таблица по `L_cur`', () => {
  async function shown(): Promise<void> {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.setSystemTime(new Date(NOW));
    answerQueue(L_cur);
    open();
    await screen.findByText('n21.example.test');
  }

  it('A802: колонки, строки в порядке ответа, подпись ячейки — заголовок колонки', async () => {
    await shown();
    expect(screen.getAllByRole('columnheader').map((th) => th.textContent)).toEqual(COLUMNS);
    const cells = bodyRows().map((tr) => within(tr).getAllByRole('cell'));
    expect(cells.map(([first]) => first?.textContent)).toEqual(ORDER);
    for (const line of cells) expect(line.map((cell) => cell.dataset.label)).toEqual(COLUMNS);
  });

  it('A802: № 21 — сайт, язык и страна, режим, статус с этапом и полосой, время', async () => {
    await shown();
    expect(row(21)).toEqual({
      '№': ['21'],
      Сайт: ['n21.example.test', 'ru', 'RU'],
      Режим: ['Срочный'],
      Статус: ['В работе', 'Обход сайта', '62 %'],
      'Готов к': ['10.12, 18:00'],
      Создан: ['10.12, 15:02'],
    });
    const bar = screen.getByRole('progressbar', { name: 'Ход аудита № 21' });
    const bounds = ['aria-valuemin', 'aria-valuemax', 'aria-valuenow'];
    expect(bounds.map((name) => bar.getAttribute(name))).toEqual(['0', '100', '62']);
    expect((bar.firstElementChild as HTMLElement | null)?.style.width).toBe('62%');
  });

  it.each(STATUS_CELLS)('A802: № %s — ячейки «Статус» и «Готов к»', async (id, status, ready) => {
    await shown();
    expect(row(id)).toMatchObject({ Статус: status, 'Готов к': [ready] });
  });

  it('A802: полосы — у № 21, 23, 17, 9, 15 и 16; у № 25, 19, 12 и 11 полосы нет', async () => {
    await shown();
    const names = screen.getAllByRole('progressbar').map((bar) => bar.getAttribute('aria-label'));
    expect(names).toEqual([21, 23, 17, 9, 15, 16].map((id) => `Ход аудита № ${id}`));
  });

  it('A802: № 12 — «Экономный», под доменом «en» и «GB»', async () => {
    await shown();
    expect(row(12)).toMatchObject({ Режим: ['Экономный'], Сайт: ['n12.example.test', 'en', 'GB'] });
  });
});

describe('A805: пустой вид', () => {
  it('A805: пустой `current` — одна строка, ячейка на все колонки, слова пустоты', async () => {
    answerQueue();
    open();
    const cell = await screen.findByRole('cell', { name: EMPTY });
    expect(bodyRows()).toHaveLength(1);
    expect(cell.getAttribute('colspan')).toBe(`${screen.getAllByRole('columnheader').length}`);
  });

  it('строка во всю ширину — с левого края (правило таблиц)', async () => {
    answerQueue();
    open();
    expect((await screen.findByRole('cell', { name: EMPTY })).style.textAlign).toBe('left');
  });
});

describe('A806: сбой до данных', () => {
  it('A806: заготовка, обрыв, тишина 30 с, 502, 401, `busy` без срока, два нажатия', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const first = gate();
    answer('GET', CURRENT_PATH, first.reply);
    const { container } = open();
    await waitFor(() => expect(requests(CURRENT_PATH)).toHaveLength(1));
    expect(placeholders(container)).toHaveLength(3);
    expect(container.querySelector('.mantine-Skeleton-root, [data-animate]')).toBeNull();

    act(() => first.settle(dropped));
    await screen.findByText(words.api.noResponse);
    expect([placeholders(container).length, retry().hasAttribute('disabled')]).toEqual([0, false]);
    await act(() => vi.advanceTimersByTimeAsync(30_000));
    expect(requests(CURRENT_PATH)).toHaveLength(1);

    answer('GET', CURRENT_PATH, reply(sample('proxy-bad-gateway')));
    await user.click(retry());
    await screen.findByText(BAD_GATEWAY);
    answer('GET', CURRENT_PATH, () => new Response('', { status: 401 }));
    await user.click(retry());
    await screen.findByText(words.api.proxyPassword);
    answer('GET', CURRENT_PATH, json(503, BUSY));
    await user.click(retry());
    await screen.findByText(BUSY.detail ?? '');
    expect(retry()).toBeEnabled();

    const last = gate();
    answer('GET', CURRENT_PATH, last.reply);
    act(() => {
      retry().click();
      retry().click();
    });
    await waitFor(() => expect(retry()).toBeDisabled());
    expect(retry()).toHaveAttribute('data-loading');
    expect(screen.getByRole('status')).toHaveTextContent(BUSY.detail ?? '');
    expect([requests(CURRENT_PATH).length, placeholders(container).length]).toEqual([5, 0]);
    act(() => last.settle(json(200, L_cur)));
    await screen.findByText('n21.example.test');
    expect([requests(CURRENT_PATH).length, screen.queryByRole('status')]).toEqual([5, null]);
  });
});
