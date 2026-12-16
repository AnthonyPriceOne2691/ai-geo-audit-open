// Ч3.11г: путь прогноза и вид ответа — ровно два ключа договора Ч3.7 (К16).
import { describe, expect, it } from 'vitest';

import { answer, json, requests } from '../test/server';

import { fetchForecast, forecastPath } from './forecast';

const PATH = '/api/forecast?mode=urgent&page_limit=500';
const GOOD = { ready_at: '2026-12-11T18:30:00Z', forecast: 1 };
const read = () => fetchForecast('urgent', 500, new AbortController().signal);

describe('прогноз до запуска', () => {
  it('путь — режим и предел страниц', () => {
    expect([forecastPath('urgent', 500), forecastPath('economy', 10_000)]).toEqual([
      PATH,
      '/api/forecast?mode=economy&page_limit=10000',
    ]);
  });

  it.each([
    ['дата и длительность', GOOD],
    ['даты нет', { ...GOOD, ready_at: null }],
  ])('%s — ответ как есть, запрос один', async (_, body) => {
    answer('GET', PATH, json(200, body));
    await expect(read()).resolves.toEqual(body);
    expect(requests().map((seen) => [seen.method, seen.path])).toEqual([['GET', PATH]]);
  });

  it.each([
    ['лишний ключ', { ...GOOD, cost: 1 }],
    ['нет даты', { forecast: 1 }],
    ['доли секунды в дате', { ...GOOD, ready_at: '2026-12-11T18:30:00.5Z' }],
    ['длительность ноль', { ...GOOD, forecast: 0 }],
    ['длительность дробная', { ...GOOD, forecast: 1.5 }],
  ])('%s — ответ не сервиса', async (_, body) => {
    answer('GET', PATH, json(200, body));
    await expect(read()).rejects.toMatchObject({ kind: 'not-service' });
  });

  it('отмена снимает запрос', async () => {
    answer('GET', PATH, () => new Promise<Response>(() => undefined));
    const stop = new AbortController();
    const reading = fetchForecast('urgent', 500, stop.signal);
    stop.abort(new Error('форма закрыта'));
    await expect(reading).rejects.toThrow('форма закрыта');
  });
});
