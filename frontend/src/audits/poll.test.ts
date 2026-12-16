// Правило опроса экрана «Аудиты» (Ч3.12б) без отрисовки: вид, данные и ошибка запроса дают такт в
// миллисекундах или «опроса нет» (A806–A808, A814). Карточка (Ч3.12б2, A820) — по своему статусу,
// сбой — тем же правилом. Ошибки собраны конструктором клиента: тест судит правило, а разбор ответа
// держат тесты клиента.
import { describe, expect, it } from 'vitest';

import type { AuditList } from '../api/audits';
import { ApiError } from '../api/client';
import { CARDS, L_cur, L_fin } from '../test/audits';

import { cardPollInterval, forecastInterval, pollInterval } from './poll';

const withCounts = (running: number, queued: number): AuditList => ({
  ...L_cur,
  queue: { ...L_cur.queue, counts: { ...L_cur.queue.counts, running, queued } },
});

const NONE = withCounts(0, 0);

const busy = (retryAfter: number | null): ApiError =>
  new ApiError('server', 'Сервис занят — повторите через минуту', {
    status: 503,
    serverKind: 'busy',
    retry: true,
    retryAfter,
  });

describe('A807: такт «Текущих» — по идущим и ждущим', () => {
  it.each([
    ['идущие и ждущие (`L_cur`)', L_cur, 5_000],
    ['одни ждущие — `running` 0, `queued` 2', withCounts(0, 2), 5_000],
    ['одни идущие — `running` 1, `queued` 0', withCounts(1, 0), 5_000],
    ['ни идущих, ни ждущих', NONE, 60_000],
  ] as const)('A807: %s — %s мс', (_, data, ms) => {
    expect(pollInterval({ view: 'current', data, error: null })).toBe(ms);
  });
});

describe('A806, A814: опроса нет', () => {
  it('A806: данных ещё нет — опроса нет, и при сбое до данных тоже', () => {
    expect(pollInterval({ view: 'current', data: undefined, error: null })).toBe(false);
    expect(pollInterval({ view: 'current', data: undefined, error: busy(20) })).toBe(false);
  });

  it('A814: «Завершённые» не опрашиваются', () => {
    expect(pollInterval({ view: 'finished', data: L_fin, error: null })).toBe(false);
  });
});

describe('A808: следующий опрос после сбоя при данных', () => {
  it.each([
    [20, 20_000],
    [1, 1_000],
    [3600, 3_600_000],
  ] as const)('A808: `busy` с Retry-After %s — через %s мс', (seconds, ms) => {
    expect(pollInterval({ view: 'current', data: L_cur, error: busy(seconds) })).toBe(ms);
  });

  it('A808: `busy` без годного срока — через 60 с, и без идущих и ждущих тоже', () => {
    expect(pollInterval({ view: 'current', data: L_cur, error: busy(null) })).toBe(60_000);
    expect(pollInterval({ view: 'current', data: NONE, error: busy(null) })).toBe(60_000);
  });

  it('A808: 429 прокси без заголовка — через 60 с', () => {
    const proxy = new ApiError('server', 'Слишком много запросов', { status: 429 });
    expect(pollInterval({ view: 'current', data: L_cur, error: proxy })).toBe(60_000);
  });
});

// Прочий сбой после данных идёт по часам последнего ответа («Договор экрана»); строка примера
// A808 этого не называет — тест без номера.
describe('Прочий сбой после данных — по часам', () => {
  it.each([
    ['обрыв', new ApiError('no-response', 'Сервер не ответил')],
    ['ответ не по договору', new ApiError('not-service', 'Ответ не по договору')],
    ['отказ с `retry` «нет»', new ApiError('server', 'Отказ', { status: 409, retry: false })],
  ] as const)('%s: при идущих — 5 с, без идущих и ждущих — 60 с', (_, error) => {
    expect(pollInterval({ view: 'current', data: L_cur, error })).toBe(5_000);
    expect(pollInterval({ view: 'current', data: NONE, error })).toBe(60_000);
  });
});

describe('A820: такт карточки — по её статусу', () => {
  it.each([
    ['running', 5_000],
    ['queued', 5_000],
    ['paused', 60_000],
    ['review', 60_000],
    ['failed', 60_000],
    ['done', false],
    ['cancelled', false],
  ] as const)('A820: `C(%s)` — %s', (status, interval) => {
    expect(cardPollInterval({ data: CARDS[status], error: null })).toBe(interval);
  });
});

// Сбой карточки — то же правило, что у списка («Договор экрана»); строка A820 его не называет.
describe('Карточка: до данных и после сбоя', () => {
  it('данных ещё нет — опроса нет, и при сбое до данных тоже', () => {
    expect(cardPollInterval({ data: undefined, error: null })).toBe(false);
    expect(cardPollInterval({ data: undefined, error: busy(20) })).toBe(false);
  });

  it('`busy` со сроком — срок; без срока — 60 с; у «в работе» и «на паузе» одинаково', () => {
    for (const data of [CARDS.running, CARDS.paused]) {
      expect(cardPollInterval({ data, error: busy(20) })).toBe(20_000);
      expect(cardPollInterval({ data, error: busy(null) })).toBe(60_000);
    }
  });

  it('прочий сбой — по статусу: «в работе» — 5 с, «на паузе» — 60 с', () => {
    const error = new ApiError('no-response', 'Сервер не ответил');
    expect(cardPollInterval({ data: CARDS.running, error })).toBe(5_000);
    expect(cardPollInterval({ data: CARDS.paused, error })).toBe(60_000);
  });

  it('у «готов» опроса нет и при сбое со сроком', () => {
    expect(cardPollInterval({ data: CARDS.done, error: busy(20) })).toBe(false);
  });
});

describe('A1425, A1426: такт прогноза в форме (Ч3.11г)', () => {
  it.each([
    ['ответ есть', null, 60_000],
    ['занят, срок 90 с', busy(90), 90_000],
    ['занят без срока', busy(null), 60_000],
    ['обрыв', new TypeError('Failed to fetch'), 60_000],
  ] as const)('%s — %s: %s мс', (_, error, ms) => {
    expect(forecastInterval(error)).toBe(ms);
  });
});
