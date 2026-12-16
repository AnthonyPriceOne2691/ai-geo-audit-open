// A807, A808: опрос «Текущих» по часам и сбой после данных. Часы — поддельные и без хода в
// реальном времени (`test/clock.ts`): края 4,9 с, 19 с и 3600 с держатся точно, и под Stryker
// тоже. Тексты экрана — литералами спеки (L36, L317); слова клиента и текст сервера — из
// `words.api` и образцов договора.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { act, fireEvent, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CURRENT_PATH, EMPTY_CURRENT, L_cur, NOW } from '../test/audits';
import { press, startClock, tick } from '../test/clock';
import { reply, sample } from '../test/contract';
import { renderWithProviders } from '../test/render';
import { answer, json, requests } from '../test/server';
import { KEY, S } from '../test/session';
import { answerSetList } from '../test/sets';
import { words } from '../words';

import { QueuePage } from './QueuePage';

const RETRY = 'Повторить запрос';
const BUSY = sample('busy').body;
const HTTP_DATE = 'Thu, 10 Dec 2026 16:21:00 GMT';
const RULES = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'UI_RULES.md');

/** Строка сбоя после данных — литералом спеки; «16:20» — последний удачный ответ. */
const stale = (said: string): string => `Не обновилось: ${said} — последнее обновление в 16:20`;

const dropped = (): never => {
  throw new TypeError('Failed to fetch');
};
const proxyTooMany = (): Response =>
  new Response('<html><body>429</body></html>', {
    status: 429,
    headers: { 'content-type': 'text/html' },
  });

/** Запросы списка аудитов — любого вида и страницы. */
const audits = (): number =>
  requests().filter((seen) => seen.path.startsWith('/api/audits')).length;
const retry = (): HTMLElement => screen.getByRole('button', { name: RETRY });

/** Экран под воротами сеанса с ответом `list` на запрос «Текущих»; первый запрос ушёл. */
async function shown(list = L_cur): Promise<void> {
  answer('GET', CURRENT_PATH, json(200, list));
  renderWithProviders(<QueuePage />, { signedIn: true });
  await tick();
  expect(audits()).toBe(1);
}

/** Вкладка скрыта или видна: событие — как у браузера, с документа. */
function visibility(state: DocumentVisibilityState): void {
  Object.defineProperty(document, 'visibilityState', { value: state, configurable: true });
  act(() => {
    document.dispatchEvent(new Event('visibilitychange', { bubbles: true }));
  });
}

/** `L_cur` с числами идущих и ждущих. */
const withCounts = (running: number, queued: number) => ({
  ...L_cur,
  queue: { ...L_cur.queue, counts: { ...EMPTY_CURRENT.queue.counts, running, queued } },
});

beforeEach(() => {
  startClock(NOW);
  answerSetList();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  Reflect.deleteProperty(document, 'visibilityState');
});

describe('A807: опрос по часам', () => {
  it('A807: до 5-й секунды запросов нет; на 5-й и на 10-й — по одному', async () => {
    await shown();
    await tick(4_900);
    expect(audits()).toBe(1);
    await tick(100);
    expect(audits()).toBe(2);
    await tick(5_000);
    expect(audits()).toBe(3);
  });

  it('A807: скрытая вкладка 30 с — ни одного; после возврата — на ближайшем такте', async () => {
    await shown();
    visibility('hidden');
    await tick(30_000);
    expect(audits()).toBe(1);
    visibility('visible');
    await tick();
    expect(audits()).toBe(1);
    await tick(4_999);
    expect(audits()).toBe(1);
    await tick(1);
    expect(audits()).toBe(2);
  });

  it('A807: сеть пропала и появилась — сверх часов ни одного `/api/audits`', async () => {
    await shown();
    await tick(1_000);
    act(() => {
      window.dispatchEvent(new Event('offline'));
      window.dispatchEvent(new Event('online'));
    });
    await tick(3_999);
    expect(audits()).toBe(1);
    await tick(1);
    expect(audits()).toBe(2);
  });

  it('A807: одни ждущие и одни идущие — на 5-й секунде; ни тех ни других — на 60-й', async () => {
    await shown();
    answer('GET', CURRENT_PATH, json(200, withCounts(0, 2)));
    await tick(5_000);
    answer('GET', CURRENT_PATH, json(200, withCounts(1, 0)));
    await tick(4_999);
    expect(audits()).toBe(2);
    await tick(1);
    expect(audits()).toBe(3);
    answer('GET', CURRENT_PATH, json(200, withCounts(0, 0)));
    await tick(5_000);
    expect(audits()).toBe(4);
    await tick(5_000);
    expect(audits()).toBe(4);
    await tick(54_999);
    expect(audits()).toBe(4);
    await tick(1);
    expect(audits()).toBe(5);
  });

  it('A807: опрос → 403 `signed-out` — экран входа, за минуту ни одного запроса', async () => {
    await shown();
    answer('GET', CURRENT_PATH, reply(sample('signed-out')));
    await tick(5_000);
    expect(screen.getByRole('button', { name: 'Войти' })).toBeInTheDocument();
    expect(screen.queryByText('n21.example.test')).toBeNull();
    await tick(60_000);
    expect(audits()).toBe(2);
    expect(requests().filter((seen) => seen.path === '/api/auth/renew')).toEqual([]);
  });

  it('A807: строка правила опроса — в `UI_RULES.md`, «Отказы на экране»', () => {
    const text = readFileSync(RULES, 'utf8');
    // Строка в файле перенесена по ширине: сверка — по словам, переносы — пробелом.
    const section = (text.split('## Отказы на экране')[1]?.split('\n## ')[0] ?? '').replace(
      /\s+/g,
      ' ',
    );
    expect(section).toContain(
      '- Опрос — по часам и только при данных: раз в 5 с, пока что-то идёт или ждёт, иначе раз в ' +
        '60 с; срок `Retry-After` — один запрос в срок. Данные опроса — вне `role="status"`: ' +
        'объявляется только строка сбоя.',
    );
  });
});

describe('A808: срок `Retry-After` — до данных и у опроса', () => {
  it('A808: `busy` до данных — на 19-й секунде «Повторить запрос» не нажимается', async () => {
    answer('GET', CURRENT_PATH, json(503, BUSY, { 'retry-after': '20' }));
    renderWithProviders(<QueuePage />, { signedIn: true });
    await tick();
    expect(screen.getByRole('status')).toHaveTextContent(BUSY.detail ?? '');
    await tick(19_000);
    expect(retry()).toBeDisabled();
    await tick(1_000);
    expect([retry().hasAttribute('disabled'), audits()]).toEqual([false, 1]);
    answer('GET', CURRENT_PATH, json(200, L_cur));
    await press(retry());
    expect([audits(), screen.getAllByText('n21.example.test').length]).toEqual([2, 1]);
  });

  it('A808: опрос → `busy`, Retry-After 20 — на 19-й с запроса нет, на 20-й — один', async () => {
    await shown();
    answer('GET', CURRENT_PATH, json(503, BUSY, { 'retry-after': '20' }));
    await tick(5_000);
    expect(within(screen.getByRole('status')).getByText(stale(BUSY.detail ?? ''))).toBeVisible();
    await tick(19_000);
    expect(audits()).toBe(2);
    await tick(1_000);
    expect(audits()).toBe(3);
  });

  it('A808: опрос → 429 прокси без заголовка — следующий запрос через 60 с', async () => {
    await shown();
    answer('GET', CURRENT_PATH, proxyTooMany);
    await tick(5_000);
    await tick(59_999);
    expect(audits()).toBe(2);
    await tick(1);
    expect(audits()).toBe(3);
  });

  it.each([
    ['1', 1_000],
    ['3600', 3_600_000],
  ])('A808: опрос → `busy`, Retry-After %s — запрос в срок, не раньше', async (header, ms) => {
    await shown();
    answer('GET', CURRENT_PATH, json(503, BUSY, { 'retry-after': header }));
    await tick(5_000);
    await tick(ms - 1);
    expect(audits()).toBe(2);
    await tick(1);
    expect(audits()).toBe(3);
  });

  it.each(['0', '3601', 'soon', HTTP_DATE])(
    'A808: опрос → `busy`, Retry-After %s — срока нет, следующий через 60 с',
    async (header) => {
      await shown();
      answer('GET', CURRENT_PATH, json(503, BUSY, { 'retry-after': header }));
      await tick(5_000);
      await tick(59_999);
      expect(audits()).toBe(2);
      await tick(1);
      expect(audits()).toBe(3);
    },
  );
});

describe('A808: сбой опроса после данных', () => {
  it('A808: обрыв опроса — строки на месте, строка сбоя и повтор в `status`', async () => {
    await shown();
    await tick(50_000);
    expect(audits()).toBe(11);
    answer('GET', CURRENT_PATH, dropped);
    await tick(5_000);
    const status = screen.getByRole('status');
    expect(within(status).getByText(stale(words.api.noResponse))).toBeInTheDocument();
    expect(within(status).getByRole('button', { name: RETRY })).toBeEnabled();
    expect(status.contains(screen.getByRole('table'))).toBe(false);
    expect(screen.getByText('n21.example.test')).toBeInTheDocument();
    answer('GET', CURRENT_PATH, json(200, L_cur));
    act(() => {
      fireEvent.click(retry());
      fireEvent.click(retry());
    });
    await tick();
    expect([audits(), screen.queryByRole('status')]).toEqual([13, null]);
  });

  it('A808: опрос отвечает незнакомым `status` — строки на месте, слова «не сервис»', async () => {
    await shown();
    const [first, ...rest] = L_cur.items;
    const odd = { ...L_cur, items: [{ ...first, status: 'frozen' }, ...rest] };
    answer('GET', CURRENT_PATH, json(200, odd));
    await tick(5_000);
    expect(within(screen.getByRole('status')).getByText(stale(words.api.notService))).toBeVisible();
    expect(screen.getByText('n21.example.test')).toBeInTheDocument();
  });

  it('A808: пропуска нет в адресе, документе и `console`; ответов в `console` нет', async () => {
    const methods = ['log', 'info', 'warn', 'error', 'debug'] as const;
    const spies = methods.map((name) =>
      vi.spyOn(console, name).mockImplementation(() => undefined),
    );
    await shown();
    const token = 'pass-a808-not-shown';
    localStorage.setItem(KEY, JSON.stringify({ ...S, token }));
    answer('GET', CURRENT_PATH, json(503, BUSY, { 'retry-after': '20' }));
    await tick(5_000);
    answer('GET', CURRENT_PATH, dropped);
    await tick(20_000);
    const seen = requests(CURRENT_PATH);
    expect(seen.at(-1)?.headers.get('X-Access-Token')).toBe(token);
    expect(seen.filter((request) => request.path.includes(token))).toEqual([]);
    expect(document.documentElement.outerHTML).not.toContain(token);
    expect(spies.map((spy) => spy.mock.calls)).toEqual(methods.map(() => []));
  });

  // Библиотека отдаёт тот же объект данных, если ответ не изменился: время обновления берётся из
  // времени ответа, а не из смены данных.
  it('те же данные опроса: обрыв в 16:21:10 — «последнее обновление в 16:21»', async () => {
    await shown();
    await tick(60_000);
    expect(audits()).toBe(13);
    answer('GET', CURRENT_PATH, dropped);
    await tick(5_000);
    expect(screen.getByRole('status')).toHaveTextContent(
      `Не обновилось: ${words.api.noResponse} — последнее обновление в 16:21`,
    );
  });
});

// «Договор экрана», строка `Retry-After`: следующий запрос — не раньше срока, и у опроса, и у
// кнопки.
describe('срок `Retry-After` при показанных данных', () => {
  it('опрос → `busy` со сроком: до него кнопка не нажимается, после — да', async () => {
    await shown();
    answer('GET', CURRENT_PATH, json(503, BUSY, { 'retry-after': '20' }));
    await tick(5_000);
    await tick(19_000);
    expect([retry().hasAttribute('disabled'), audits()]).toEqual([true, 2]);
    answer('GET', CURRENT_PATH, dropped);
    await tick(1_000);
    expect([retry().hasAttribute('disabled'), audits()]).toEqual([false, 3]);
  });
});
