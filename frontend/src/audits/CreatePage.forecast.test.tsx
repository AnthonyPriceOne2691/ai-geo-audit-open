// Ч3.11г: «Готов примерно к …» под режимом до запуска (A1425–A1427) — прогноз сервера для режима и
// предела страниц формы, перечитывание раз в 60 с и по сроку отказа, сбой без строки и без слов о
// нём, дата в поясе браузера; над сроком — подсказки, когда какой режим брать (A2059). Пути запросов
// и тексты — литералами.
import { act, fireEvent, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  answerForecast,
  answerForm,
  C31,
  CREATE_PATH,
  F,
  F_u,
  NOW_FORM,
  P1,
  refusal,
  refusedWith,
} from '../test/auditForm';
import { press, startClock, tick } from '../test/clock';
import {
  button,
  choose,
  fill,
  group,
  held,
  LAUNCH,
  launches,
  launchWithSet,
  mark,
  open,
  said,
  shown,
} from '../test/createPage';
import { answer, json, requests } from '../test/server';

import { clearDraft } from './draft';

const READY = /^Готов примерно к/;
const LINE = 'Готов примерно к 11.12, 18:30';
const HINTS = [
  'Срочный — когда отчёт нужен сегодня. В очереди идёт впереди экономных',
  'Экономный — для планового и ежемесячного аудита. Обходит сайт бережно, с большими паузами',
];
/** Описание группы «Режим»: подсказки, затем `rest`. */
const about = (...rest: string[]): string => [...HINTS, ...rest].join(' | ');

/** Запросы прогноза по порядку — пути. */
const asked = (): string[] =>
  requests()
    .map((seen) => seen.path)
    .filter((path) => path.startsWith('/api/forecast'));

/** Вкладка скрыта или снова видна — событием браузера. */
function visibility(state: 'hidden' | 'visible'): void {
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: state });
  act(() => {
    fireEvent(document, new Event('visibilitychange', { bubbles: true }));
  });
}

/** Выбор положения и ответ прогноза. */
async function pick(mode: 'Срочный' | 'Экономный'): Promise<void> {
  mark('Режим', mode);
  await tick();
}

beforeEach(() => {
  startClock(NOW_FORM);
  clearDraft();
});

afterEach(() => {
  vi.useRealTimers();
  // Подмена легла поверх свойства документа: снять её — вернуть настоящее.
  Reflect.deleteProperty(document, 'visibilityState');
});

describe('A1425: срок — по режиму и пределу формы', () => {
  it('A1425: режим не выбран — строки и запроса нет; выбран — дата под ним и в описании группы', async () => {
    await shown();
    expect([screen.queryByText(READY), asked()]).toEqual([null, []]);
    await pick('Экономный');
    expect(screen.getByText(LINE)).toBeInTheDocument();
    expect(said(group('Режим'))).toBe(about(LINE));
    expect(asked()).toEqual(['/api/forecast?mode=economy&page_limit=389']);
  });

  it('A1425: сменили режим, затем предел — прогноз перечитан, дата новая', async () => {
    await shown();
    answerForecast(({ path }) =>
      json(200, { ...P1, ready_at: path.includes('911') ? '2027-01-02T03:04:00Z' : P1.ready_at })(),
    );
    await pick('Экономный');
    await pick('Срочный');
    expect(screen.getByText(LINE)).toBeInTheDocument();
    await choose('Предел страниц', '911');
    expect(screen.getByText('Готов примерно к 02.01.2027, 03:04')).toBeInTheDocument();
    expect(screen.queryByText(LINE)).toBeNull();
    expect(asked()).toEqual([
      '/api/forecast?mode=economy&page_limit=389',
      '/api/forecast?mode=urgent&page_limit=389',
      '/api/forecast?mode=urgent&page_limit=911',
    ]);
  });

  it('A1425: Юзер — предел умолчания, хотя в черновике другой', async () => {
    const first = await shown();
    await choose('Предел страниц', '911');
    first.unmount();
    answerForm(F_u);
    open();
    await tick();
    await pick('Срочный');
    expect(asked()).toEqual(['/api/forecast?mode=urgent&page_limit=389']);
  });

  it('A1425: форма открыта — прогноз перечитан через 60 с, не раньше', async () => {
    await shown();
    await pick('Срочный');
    answerForecast(json(200, { ...P1, ready_at: '2026-12-11T19:00:00Z' }));
    await tick(59_999);
    expect([asked().length, screen.queryByText(LINE) === null]).toEqual([1, false]);
    await tick(1);
    expect(asked()).toHaveLength(2);
    expect(screen.getByText('Готов примерно к 11.12, 19:00')).toBeInTheDocument();
  });
});

describe('A1425: срок не устаревает', () => {
  it('A1425: вкладку скрыли на 10 минут и вернулись — прогноз перечитан сразу, в скрытой — ни разу', async () => {
    await shown();
    await pick('Срочный');
    visibility('hidden');
    await tick(600_000);
    expect(asked()).toHaveLength(1);
    answerForecast(json(200, { ...P1, ready_at: '2026-12-11T19:00:00Z' }));
    visibility('visible');
    await tick();
    expect(asked()).toHaveLength(2);
    expect(screen.getByText('Готов примерно к 11.12, 19:00')).toBeInTheDocument();
  });

  it('A1425: вернулись к прежнему режиму — до нового ответа прежней даты нет', async () => {
    await shown();
    await pick('Экономный');
    await pick('Срочный');
    const { reply, release } = held(json(200, P1));
    answerForecast(reply);
    await pick('Экономный');
    expect([asked().length, screen.queryByText(READY)]).toEqual([3, null]);
    release();
    await tick();
    expect(screen.getByText(LINE)).toBeInTheDocument();
  });
});

describe('A1426: сбой прогноза запуск не держит', () => {
  it.each([
    ['обрыв', () => Promise.reject(new TypeError('Failed to fetch'))],
    ['500', refusal(500, 'internal', { retry: true })],
    [
      '422 — предела уже нет среди вариантов',
      json(422, { detail: 'x', kind: 'invalid', errors: [] }),
    ],
    ['лишний ключ', json(200, { ...P1, cost: 1 })],
    ['нет длительности', json(200, { ready_at: P1.ready_at })],
    ['длительность ноль', json(200, { ...P1, forecast: 0 })],
    ['дата не по договору', json(200, { ...P1, ready_at: '2026-12-11 18:30' })],
  ])('A1426: %s — строки и слов о сбое нет, «Запустить» создаёт аудит', async (_, reply) => {
    const { onCreated } = await shown();
    const before = screen.getAllByRole('status').map((one) => one.textContent);
    answerForecast(reply);
    await pick('Срочный');
    expect(asked()).toHaveLength(1);
    expect(screen.queryByText(READY)).toBeNull();
    expect(said(group('Режим'))).toBe(about());
    expect(screen.getAllByRole('status').map((one) => one.textContent)).toEqual(before);
    answer('POST', CREATE_PATH, json(201, C31));
    await launchWithSet();
    expect(onCreated).toHaveBeenCalledWith(C31);
  });

  it('A1426: прогноз в пути — «Запустить» не ждёт его', async () => {
    await shown();
    const { reply } = held(json(200, P1));
    answerForecast(reply);
    answer('POST', CREATE_PATH, json(201, C31));
    await fill();
    expect([screen.queryByText(READY), button(LAUNCH).hasAttribute('disabled')]).toEqual([
      null,
      false,
    ]);
    await press(button(LAUNCH));
    expect(launches()).toHaveLength(1);
  });

  it('A1426: сбой перечитывания снимает прежнюю дату; повтор — по сроку отказа, и дата снова есть', async () => {
    await shown();
    await pick('Срочный');
    answerForecast(refusal(503, 'busy', { retry: true }, { 'Retry-After': '90' }));
    await tick(60_000);
    expect(screen.queryByText(READY)).toBeNull();
    answerForecast();
    await tick(89_999);
    expect(asked()).toHaveLength(2);
    await tick(1);
    expect([asked().length, screen.queryByText(LINE) === null]).toEqual([3, false]);
  });

  it('A1426: отказ со сроком 90 с — возврат во вкладку раньше срока запроса не шлёт', async () => {
    await shown();
    answerForecast(refusal(503, 'busy', { retry: true }, { 'Retry-After': '90' }));
    await pick('Срочный');
    visibility('hidden');
    await tick(30_000);
    visibility('visible');
    await tick();
    expect(asked()).toHaveLength(1);
    await tick(60_000);
    expect(asked()).toHaveLength(2);
  });

  it('A1426: дата не посчитана (`null`) — строки нет', async () => {
    await shown();
    answerForecast(json(200, { ...P1, ready_at: null }));
    await pick('Срочный');
    expect([asked().length, screen.queryByText(READY)]).toEqual([1, null]);
  });
});

describe('строка и причина у режима', () => {
  it('место под строку есть и до ответа — форма не сдвигается; у отметок его нет', async () => {
    await shown();
    const places = () =>
      [...document.querySelectorAll('[id$="-note"]')].map((one) => one.textContent);
    expect(places()).toEqual(['\u00a0']);
    expect(said(group('Режим'))).toBe(about());
    await pick('Срочный');
    expect(places()).toEqual([LINE]);
  });

  it('причина сервера у режима — вместе со сроком: обе в описании группы, срок первым', async () => {
    await shown();
    await pick('Срочный');
    answer('POST', CREATE_PATH, refusedWith([{ field: 'mode', text: 'режим занят' }]));
    await launchWithSet();
    expect(said(group('Режим'))).toBe(about(LINE, 'режим занят'));
  });

  it('A2059: подсказки обоих режимов видны до выбора и после него, в описании группы — первыми', async () => {
    await shown();
    const hints = () =>
      [...document.querySelectorAll('[id*="-hint-"]')].map((one) => one.textContent);
    expect([hints(), said(group('Режим'))]).toEqual([HINTS, HINTS.join(' | ')]);
    await pick('Экономный');
    expect([hints(), said(group('Режим'))]).toEqual([HINTS, [...HINTS, LINE].join(' | ')]);
  });
});

describe('A1427: пояс браузера', () => {
  const before = process.env.TZ;
  afterEach(() => {
    process.env.TZ = before;
  });

  it('A1427: 18:30 UTC в Берлине — 19:30, вид «Готов к» таблицы', async () => {
    process.env.TZ = 'Europe/Berlin';
    await shown(F);
    await pick('Экономный');
    expect(screen.getByText('Готов примерно к 11.12, 19:30')).toBeInTheDocument();
  });
});
