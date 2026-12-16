// A801, A802, A805, A806: экран «Аудиты» под воротами сеанса, как в приложении, — один запрос вида
// `current`, таблица по `L_cur` в порядке ответа, пустой вид одной строкой и сбой до данных:
// заготовка, слова клиента или текст сервера, «Повторить запрос» — один запрос, кнопка в загрузке.
// A803, A804, A814, A815 (Ч3.12б1): строка чисел, страницы обоих видов и «Завершённые»; опрос и
// сбой после данных — `QueuePage.poll.test.tsx`. A819 (Ч3.12б2): «Открыть» и «К аудитам»; колонка
// «Действия» входит в прежние строки A802, A805, A815 (L139). Тексты экрана — литералами спеки
// (L36, L317); слова клиента и текст сервера — из `words.api` и образцов договора. A810, A850
// (Ч3.12б2): ярусы на телефоне и обрезка домена — правила `queue.module.css` с диска (L265).
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { AuditItem, AuditList } from '../api/audits';
import { answerQueue, CARDS, CURRENT_PATH, L_cur, L_fin, NOW } from '../test/audits';
import { press, startClock, tick } from '../test/clock';
import { reply, sample } from '../test/contract';
import { renderWithProviders } from '../test/render';
import { answer, json, requests } from '../test/server';
import { answerSetList } from '../test/sets';
import { cssVar, parseBlocks } from '../theme/tokens';
import { words } from '../words';

import classes from './queue.module.css';
import { QueuePage } from './QueuePage';

const COLUMNS = ['№', 'Сайт', 'Режим', 'Статус', 'Готов к', 'Создан', 'Действия'];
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

// Список наборов для отбора экран читает при открытии (Ч3.12г): ответ — каждому тесту.
beforeEach(() => answerSetList());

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
      Действия: ['Открыть'],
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

// Ч3.12б1: числа, страницы, «Завершённые». Часы — поддельные без хода в реальном времени
// (`test/clock.ts`): опрос и «за 30 с ни одного» держатся точно.
const FIN = (page: number): string => `/api/audits?view=finished&page=${String(page)}&limit=20`;
const CUR = (page: number): string => `/api/audits?view=current&page=${String(page)}&limit=100`;
const FIN_COLUMNS = [
  '№',
  'Сайт',
  'Режим',
  'Статус',
  'Длительность',
  'Закончен',
  'Создан',
  'Действия',
];
const COUNTS = 'в очереди 3 · на паузе 2 · ждёт подтверждения 1 · остановлен сбоем 1 · готов 50';
const ZEROS =
  'в очереди 0 · на паузе 0 · ждёт подтверждения 0 · остановлен сбоем 0 · готов 0 · отменён 0';

const asked = (...paths: string[]): string[] => paths.map((path) => `GET ${path}`);

/** `count` строк «Текущих» страницы `page` при `total` — помощником здесь, не в образцах. */
const bulk = (count: number, total: number, page = 1): AuditList => ({
  ...L_cur,
  items: Array.from({ length: count }, (_, index) => ({
    ...(L_cur.items[0] as AuditItem),
    id: 1000 + index,
    domain: `h${String(index)}.example.test`,
  })),
  total,
  page,
});

const zeroCounts = (limit: number | null): AuditList => ({
  ...L_cur,
  queue: {
    ...L_cur.queue,
    limit,
    counts: { queued: 0, running: 0, paused: 0, review: 0, failed: 0, done: 0, cancelled: 0 },
  },
});

const segment = (name: string): HTMLElement => screen.getByRole('radio', { name });
const button = (name: string): HTMLElement => screen.getByRole('button', { name });
const disabled = (...names: string[]): boolean[] =>
  names.map((name) => button(name).hasAttribute('disabled'));

/** Первая строка каждой ячейки строки № N — по подписи колонки. */
const firstLines = (id: number): Record<string, string | undefined> =>
  Object.fromEntries(Object.entries(row(id)).map(([label, texts]) => [label, texts[0]]));

/** «Текущие» с ответом `list` под воротами сеанса, часы — на `NOW`. */
async function openOn(list: AuditList): Promise<void> {
  startClock(NOW);
  answer('GET', CUR(1), json(200, list));
  open();
  await tick();
}

/** С «Текущих» — в «Завершённые», страница 1 отвечает `first`. */
async function toFinished(first: AuditList = { ...L_fin, page: 1 }): Promise<void> {
  answer('GET', FIN(1), json(200, first));
  await press(segment('Завершённые'));
}

/** Узел `a` стоит в документе раньше узла `b`. */
const before = (a: Node, b: Node): boolean =>
  (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;

describe('A803: строка чисел над таблицей «Текущих»', () => {
  it('A803: `L_cur` — «В работе 3 из 4» и числа по каждому статусу', async () => {
    await openOn(L_cur);
    const line = screen.getByText(`В работе 3 из 4 · ${COUNTS} · отменён 7`);
    expect(before(line, screen.getByRole('table'))).toBe(true);
  });

  it('A803: все нули — «В работе 0 из 4»; `queue.limit` `null` — «В работе 0»', async () => {
    await openOn(L_cur);
    answer('GET', CUR(1), json(200, zeroCounts(4)));
    await tick(5_000);
    expect(screen.getByText(`В работе 0 из 4 · ${ZEROS}`)).toBeInTheDocument();
    answer('GET', CUR(1), json(200, zeroCounts(null)));
    await tick(60_000);
    expect(screen.getByText(`В работе 0 · ${ZEROS}`)).toBeInTheDocument();
  });
});

describe('A804: подпись страниц «Текущих»', () => {
  it('A804: 100 из 130 — «Показаны 1–100 из 130»; 100 из 100 — ни подписи, ни кнопок', async () => {
    await openOn(bulk(100, 130));
    const shown = screen.getByText('Показаны 1–100 из 130');
    expect([bodyRows().length, before(screen.getByRole('table'), shown)]).toEqual([100, true]);
    answer('GET', CUR(1), json(200, bulk(100, 100)));
    await tick(5_000);
    expect(screen.queryByText(/^Показаны /)).toBeNull();
    for (const name of ['Назад', 'Дальше']) {
      expect(screen.queryByRole('button', { name })).toBeNull();
    }
  });
});

describe('A814: виды и страницы', () => {
  it('A814: «Завершённые» и «Дальше» — по запросу на шаг; за 30 с — ни одного', async () => {
    await openOn(L_cur);
    await toFinished();
    answer('GET', FIN(2), json(200, L_fin));
    await press(button('Дальше'));
    await tick(30_000);
    expect(listRequests()).toEqual(asked(CUR(1), FIN(1), FIN(2)));
  });

  it('A814: «Текущие» — `view=current&page=1` и опрос по часам', async () => {
    await openOn(L_cur);
    await toFinished();
    await press(segment('Текущие'));
    await tick(5_000);
    expect(listRequests()).toEqual(asked(CUR(1), FIN(1), CUR(1), CUR(1)));
  });

  it('A814: из 130 «Дальше» — `view=current&page=2&limit=100`, опрос — её', async () => {
    await openOn(bulk(100, 130));
    answer('GET', CUR(2), json(200, bulk(30, 130, 2)));
    await press(button('Дальше'));
    await tick(5_000);
    expect(listRequests()).toEqual(asked(CUR(1), CUR(2), CUR(2)));
    expect(screen.getByText('Показаны 101–130 из 130')).toBeInTheDocument();
  });

  it('A814: страница 2 в пути, затем «Текущие» — поздний ответ не показан', async () => {
    await openOn(L_cur);
    await toFinished();
    const late = gate();
    answer('GET', FIN(2), late.reply);
    await press(button('Дальше'));
    await press(segment('Текущие'));
    expect(requests(FIN(2))[0]?.init.signal?.aborted).toBe(true);
    late.settle(json(200, L_fin));
    await tick();
    expect(screen.queryByText('n60.example.test')).toBeNull();
    expect(screen.getByText('n21.example.test')).toBeInTheDocument();
    expect(segment('Текущие')).toBeChecked();
  });

  it('A814: пустая страница 2 при `total` 100 — страница 1, один запрос, без пустоты', async () => {
    await openOn(bulk(100, 130));
    answer('GET', CUR(2), json(200, bulk(30, 130, 2)));
    await press(button('Дальше'));
    answer('GET', CUR(2), json(200, bulk(0, 100, 2)));
    answer('GET', CUR(1), json(200, bulk(100, 100)));
    await tick(5_000);
    expect(listRequests()).toEqual(asked(CUR(1), CUR(2), CUR(2), CUR(1)));
    expect([screen.queryByText(EMPTY), bodyRows().length]).toEqual([null, 100]);
  });

  it('пустая страница 1 при `total` 3 — она же последняя: один запрос, без пустоты', async () => {
    await openOn(bulk(0, 3));
    await tick(4_999);
    expect(listRequests()).toEqual(asked(CUR(1)));
    expect([screen.queryByText(EMPTY), bodyRows().length]).toEqual([null, 0]);
  });

  it('A814: обрыв на «Дальше» — прежние страница и подпись, строка сбоя и повтор', async () => {
    await openOn(L_cur);
    await toFinished();
    const address = window.location.href;
    answer('GET', FIN(2), dropped);
    await press(button('Дальше'));
    expect(screen.getByText('Показаны 1–20 из 57')).toBeInTheDocument();
    const status = screen.getByRole('status');
    const said = `Не обновилось: ${words.api.noResponse} — последнее обновление в 16:20`;
    expect(within(status).getByText(said)).toBeInTheDocument();
    expect(within(status).getByRole('button', { name: RETRY })).toBeEnabled();
    expect(window.location.href).toBe(address);
  });
});

// Строку снимает только удача; A814 до повтора не доходит — тест без номера.
describe('повтор после сбоя на «Дальше»', () => {
  it('повтор после обрыва на «Дальше»: до ответа строка на месте, кнопка в загрузке', async () => {
    await openOn(L_cur);
    await toFinished();
    answer('GET', FIN(2), dropped);
    await press(button('Дальше'));
    const said = `Не обновилось: ${words.api.noResponse} — последнее обновление в 16:20`;
    const second = gate();
    answer('GET', FIN(2), second.reply);
    await press(button(RETRY));
    expect(within(screen.getByRole('status')).getByText(said)).toBeInTheDocument();
    expect(button(RETRY)).toHaveAttribute('data-loading', 'true');
    second.settle(json(200, L_fin));
    await tick();
    expect([screen.queryByRole('status'), screen.queryByText(said)]).toEqual([null, null]);
    expect(screen.getByText('n60.example.test')).toBeInTheDocument();
  });

  // «Договор экрана», строка `Retry-After`: «Повторить запрос» — не раньше срока.
  it('`busy` со сроком на «Дальше»: до него кнопка не нажимается, после — запрос', async () => {
    await openOn(L_cur);
    await toFinished();
    answer('GET', FIN(2), json(503, sample('busy').body, { 'retry-after': '20' }));
    await press(button('Дальше'));
    await tick(19_000);
    expect([disabled(RETRY), requests(FIN(2)).length]).toEqual([[true], 1]);
    await tick(1_000);
    expect([disabled(RETRY), requests(FIN(2)).length]).toEqual([[false], 1]);
    answer('GET', FIN(2), json(200, L_fin));
    await press(button(RETRY));
    expect([screen.queryByRole('status'), requests(FIN(2)).length]).toEqual([null, 2]);
  });
});

describe('сбой до данных — только у своего вида и страницы', () => {
  it('обрыв «Текущих», повтор удался; «Завершённые» до ответа — заготовка, без сбоя', async () => {
    startClock(NOW);
    answer('GET', CUR(1), dropped);
    const { container } = open();
    await tick();
    expect(screen.getByRole('status')).toHaveTextContent(words.api.noResponse);
    answer('GET', CUR(1), json(200, L_cur));
    await press(button(RETRY));
    answer('GET', FIN(1), gate().reply);
    await press(segment('Завершённые'));
    expect([placeholders(container).length, screen.queryByRole('status')]).toEqual([3, null]);
  });
});

describe('заготовка до первого ответа', () => {
  it('по ячейке на колонку своего вида; полосы — `sunken` со скруглением метки', async () => {
    startClock(NOW);
    answer('GET', CUR(1), gate().reply);
    const { container } = open();
    await tick();
    const widths = (): number[] => placeholders(container).map((tr) => tr.children.length);
    expect(widths()).toEqual([7, 7, 7]);
    const bars = [...container.querySelectorAll<HTMLElement>('tr[aria-hidden="true"] td > span')];
    const paint = bars.map((bar) => [bar.style.backgroundColor, bar.style.borderRadius].join(' '));
    expect(new Set(paint)).toEqual(new Set([`${cssVar('sunken')} ${cssVar('radiusControl')}`]));
    answer('GET', FIN(1), gate().reply);
    await press(segment('Завершённые'));
    expect(widths()).toEqual([8, 8, 8]);
  });
});

describe('A815: «Завершённые»', () => {
  async function secondPage(): Promise<void> {
    await openOn(L_cur);
    await toFinished();
    answer('GET', FIN(2), json(200, L_fin));
    await press(button('Дальше'));
  }

  it('A815: колонки и № 60 по `L_fin`, страница 2 из 3', async () => {
    await secondPage();
    expect(screen.getAllByRole('columnheader').map((th) => th.textContent)).toEqual(FIN_COLUMNS);
    expect(firstLines(60)).toEqual({
      '№': '60',
      Сайт: 'n60.example.test',
      Режим: 'Срочный',
      Статус: 'Готов',
      Длительность: '2 ч 15 мин',
      Закончен: '10.12, 12:15',
      Создан: '10.12, 09:30',
      Действия: 'Открыть',
    });
    expect(screen.getByText('Показаны 21–40 из 57')).toBeInTheDocument();
    expect(disabled('Назад', 'Дальше')).toEqual([false, false]);
    expect(screen.queryByText(/^В работе \d/)).toBeNull();
  });

  it('A815: № 59, 58, 57, 56 — длительность; № 41 — последней, с прочерками', async () => {
    await secondPage();
    expect(firstLines(59)).toMatchObject({ Режим: 'Экономный', Статус: 'Отменён' });
    const durations = [59, 58, 57, 56].map((id) => firstLines(id)['Длительность']);
    expect(durations).toEqual(['45 мин', 'меньше минуты', '1 ч', '1 ч 30 мин']);
    expect(firstLines(41)).toMatchObject({ Длительность: '—', Закончен: '—' });
    expect(bodyRows().at(-1)?.querySelector('td')?.textContent).toBe('41');
  });

  it('A815: на первой «Назад» выключена; на последней — «Показаны 41–57 из 57»', async () => {
    await secondPage();
    answer('GET', FIN(3), json(200, { ...L_fin, page: 3, items: L_fin.items.slice(0, 17) }));
    await press(button('Дальше'));
    expect(screen.getByText('Показаны 41–57 из 57')).toBeInTheDocument();
    expect(disabled('Назад', 'Дальше')).toEqual([false, true]);
    await press(button('Назад'));
    await press(button('Назад'));
    expect(disabled('Назад', 'Дальше')).toEqual([true, false]);
  });

  it('A815: `total` 40, страница 2 — «Дальше» выключена', async () => {
    await openOn(L_cur);
    await toFinished({ ...L_fin, page: 1, total: 40 });
    answer('GET', FIN(2), json(200, { ...L_fin, total: 40 }));
    await press(button('Дальше'));
    expect(disabled('Назад', 'Дальше')).toEqual([false, true]);
  });

  it('A815: пустые «Завершённые» — одна ячейка на все колонки', async () => {
    await openOn(L_cur);
    await toFinished({ ...L_fin, items: [], total: 0, page: 1 });
    const cell = screen.getByRole('cell', { name: 'Завершённых аудитов пока нет' });
    expect([bodyRows().length, cell.getAttribute('colspan')]).toEqual([1, '8']);
  });
});

describe('«Готов к» на краю', () => {
  it('срок ровно «сейчас» — без «задерживается»', async () => {
    const item = { ...(L_cur.items[0] as AuditItem), ready_at: NOW };
    await openOn({ ...L_cur, items: [item], total: 1 });
    expect(row(21)['Готов к']).toEqual(['10.12, 16:20']);
  });
});

/** Запросы списка — без запросов карточки: карточка опрашивается своим путём. */
const listOnly = (): string[] => listRequests().filter((seen) => seen.includes('/api/audits?'));

/** Строка № N — элемент строки тела. */
function rowOf(id: number): HTMLElement {
  const found = bodyRows().find((tr) => tr.querySelector('td')?.textContent === String(id));
  if (!found) throw new Error(`строки № ${String(id)} нет`);
  return found;
}

describe('A819: «Открыть» и «К аудитам»', () => {
  it('A819: «Открыть» № 21 — карточка на месте списка, список не опрашивается', async () => {
    await openOn(L_cur);
    answer('GET', '/api/audits/21', json(200, CARDS.running));
    const listed = listOnly().length;
    await press(within(rowOf(21)).getByRole('button', { name: 'Открыть' }));
    expect(screen.getByRole('heading', { name: 'Аудит № 21 · n21.example.test' })).toBeVisible();
    expect([screen.queryByRole('table'), requests('/api/audits/21').length]).toEqual([null, 1]);
    await tick(60_000);
    expect(listOnly()).toHaveLength(listed);
  });

  it('A819: «К аудитам» — «Завершённые», страница 2; адрес страницы не меняется', async () => {
    await openOn(L_cur);
    await toFinished();
    answer('GET', FIN(2), json(200, L_fin));
    await press(button('Дальше'));
    const address = window.location.href;
    answer(
      'GET',
      '/api/audits/60',
      json(200, { ...CARDS.done, id: 60, domain: 'n60.example.test' }),
    );
    await press(within(rowOf(60)).getByRole('button', { name: 'Открыть' }));
    expect(screen.getByRole('heading', { name: 'Аудит № 60 · n60.example.test' })).toBeVisible();
    await press(button('К аудитам'));
    expect(segment('Завершённые')).toBeChecked();
    expect(screen.getByText('Показаны 21–40 из 57')).toBeVisible();
    expect(window.location.href).toBe(address);
  });
});

// Свежая карточка: договор экрана держит у карточки `staleTime` 5 с — такт опроса. Карточка в кэше
// моложе 5 с открывается без запроса; в 5 с — уже с запросом. Тест без номера: пример A821 — о
// списке и о сдаче в1.
describe('свежая карточка — без запроса', () => {
  it('снова «Открыть» № 21 через 4,999 с — без запроса; через 5 с — запрос', async () => {
    await openOn(L_cur);
    answer('GET', '/api/audits/21', json(200, CARDS.running));
    const reopen = async (after: number): Promise<void> => {
      await press(button('К аудитам'));
      await tick(after);
      await press(within(rowOf(21)).getByRole('button', { name: 'Открыть' }));
    };
    await press(within(rowOf(21)).getByRole('button', { name: 'Открыть' }));
    await reopen(4_999);
    expect(screen.getByRole('heading', { name: 'Аудит № 21 · n21.example.test' })).toBeVisible();
    expect(requests('/api/audits/21')).toHaveLength(1);
    await reopen(1);
    expect(requests('/api/audits/21')).toHaveLength(2);
  });
});

// A810, A850: вид на телефоне и домен в «Сайте». Каскад и `@media` jsdom не считает: тест читает
// `queue.module.css` с диска тем же разбором, что токены (L265), и судит, что экран ставит его
// классы. Вид в браузере — проба A810.
const HERE = dirname(fileURLToPath(import.meta.url));
const QUEUE = parseBlocks(readFileSync(join(HERE, 'queue.module.css'), 'utf8'));
const ROOT = parseBlocks(readFileSync(join(HERE, '..', 'theme', 'tokens.css'), 'utf8')).get(
  ':root',
);
const UI_RULES = readFileSync(join(HERE, '..', '..', 'UI_RULES.md'), 'utf8');
const PHONE = '@media (max-width: 48em)';
const LABELLED = '.table td[data-label]';

/** Ячейка строки № N по подписи колонки. */
function cellOf(id: number, label: string): HTMLElement {
  const found = within(rowOf(id))
    .getAllByRole('cell')
    .find((cell) => cell.dataset.label === label);
  if (!found) throw new Error(`ячейки «${label}» нет`);
  return found;
}

describe('A810: ярусы на телефоне и домен', () => {
  it('A810: телефон — без шапки; номер и сайт сверху, пары с подписью, действие широко', () => {
    expect(QUEUE.get(`${PHONE} .table thead`)).toEqual({ display: 'none' });
    expect(QUEUE.get(`${PHONE} .table tbody`)).toEqual({ display: 'block' });
    // Строка — гибкая с переносом: ячейка — во всю строку; номер — по себе, сайт — остаток и
    // сжимается, домен обрезается по месту (проба на 390: домен в 260 px не вставал с номером).
    expect(QUEUE.get(`${PHONE} .table tr`)).toEqual({ display: 'flex', 'flex-wrap': 'wrap' });
    expect(QUEUE.get(`${PHONE} .table td`)).toEqual({
      flex: '1 0 100%',
      'white-space': 'normal',
    });
    expect(QUEUE.get(`${PHONE} ${LABELLED}`)).toMatchObject({
      display: 'flex',
      'justify-content': 'space-between',
    });
    expect(QUEUE.get(`${PHONE} ${LABELLED}::before`)).toMatchObject({
      content: 'attr(data-label)',
    });
    expect(QUEUE.get(`${PHONE} .table td.lead`)).toEqual({ display: 'block', flex: '0 0 auto' });
    expect(QUEUE.get(`${PHONE} .table td.lead + td.lead`)).toEqual({
      flex: '1 1 0',
      'min-width': '0',
    });
    expect(QUEUE.get(`${PHONE} .table td.lead::before, .table td.action::before`)).toEqual({
      content: 'none',
    });
    // Во всю ширину — и обёртка значения, и кнопки в ней (проба: кнопка была по тексту).
    expect(QUEUE.get(`${PHONE} .table td.action > *, .table td.action button`)).toEqual({
      width: '100%',
    });
  });

  it('A810: домен — одной строкой не шире токена, лишнее — «…»; исключение — в правилах', () => {
    expect(QUEUE.get('.domain')).toMatchObject({
      'max-width': cssVar('siteWidth'),
      overflow: 'hidden',
      'text-overflow': 'ellipsis',
      'white-space': 'nowrap',
    });
    expect(ROOT?.['--audit-site-width']).toBe('260px');
    expect(UI_RULES).toContain(
      'домен в «Сайте» не шире 260 px, лишнее — «…»; целиком он — в карточке',
    );
  });

  it('A810: таблица, ячейки «№», «Сайт» и «Действия», домен — с классами правил', async () => {
    await openOn(L_cur);
    expect(screen.getByRole('table')).toHaveClass(classes.table ?? 'нет table');
    expect(cellOf(21, '№')).toHaveClass(classes.lead ?? 'нет lead');
    expect(cellOf(21, 'Сайт')).toHaveClass(classes.lead ?? 'нет lead');
    expect(cellOf(21, 'Действия')).toHaveClass(classes.action ?? 'нет action');
    expect(within(cellOf(21, 'Сайт')).getByText('n21.example.test')).toHaveClass(
      classes.domain ?? 'нет domain',
    );
  });
});

// Тема запрещает перенос в ячейке. Без своих правил текст сбоя растянул бы ячейку, и карточка
// обрезала бы его вместе с «Повторить запрос»: вид — проба на 390.
describe('сообщение строкой во всю ширину', () => {
  it('сбой до данных: текст переносится при любой ширине, на телефоне — и значения', async () => {
    expect(QUEUE.get('.table td[colspan]')).toEqual({ 'white-space': 'normal' });
    expect(QUEUE.get(`${PHONE} .table td`)).toMatchObject({ 'white-space': 'normal' });
    answer('GET', CURRENT_PATH, dropped);
    open();
    const cell = (await screen.findByText(words.api.noResponse)).closest('td');
    expect(cell).toHaveAttribute('colspan', String(COLUMNS.length));
    expect(cell).toContainElement(retry());
  });
});

describe('A850: подпись яруса', () => {
  it('A850: подпись значения на телефоне — 11 px токеном, `faint`, 600, прописные', () => {
    expect(QUEUE.get(`${PHONE} ${LABELLED}::before`)).toEqual({
      content: 'attr(data-label)',
      color: cssVar('faint'),
      'font-size': cssVar('tierLabelSize'),
      'font-weight': '600',
      'letter-spacing': cssVar('tableHeadTracking'),
      'text-transform': 'uppercase',
      'white-space': 'nowrap',
    });
    expect(ROOT?.['--audit-tier-label-size']).toBe('11px');
  });
});
