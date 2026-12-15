// Шаг записи и отказ словами экрана (A1656–A1658): вид по `kind` договора Ч2.3, причины и срок из
// ошибки клиента, «набора нет» — свой вид (A1690); строки и что предложить; минуты срока — вверх; обратный счёт — по часам, с полного
// срока от отметки отказа; шаг в пути — один, повтор — тот же шаг.
import { act, renderHook } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { ApiError } from './client';
import {
  failureOf,
  linesOf,
  minutesOf,
  remedyOf,
  useLastFailure,
  useLeft,
  useWaiting,
  useWrite,
} from './failure';

const server = (kind: string | null, retryAfter: number | null = null): ApiError =>
  new ApiError('server', 'Текст сервера', {
    status: 400,
    ...(kind === null ? {} : { serverKind: kind }),
    retryAfter,
    reasons: [
      { field: null, text: 'П' },
      { field: 'name', text: 'Р' },
    ],
  });

describe('A1656, A1657: вид отказа', () => {
  it.each([
    ['conflict', 'conflict'],
    ['rejected', 'rejected'],
    ['too-many-changes', 'limit'],
    ['busy', 'busy'],
    ['unavailable', 'unavailable'],
    ['not-found', 'gone'],
    ['permission', 'other'],
    ['invalid', 'other'],
    ['constructor', 'other'],
    ['toString', 'other'],
    ['__proto__', 'other'],
    [null, 'other'],
  ] as const)('A1657: kind %s — вид %s; текст, причины и срок — из ошибки', (kind, expected) => {
    expect(failureOf(server(kind, 60))).toEqual({
      kind: expected,
      text: 'Текст сервера',
      reasons: ['П', 'Р'],
      retryAfter: 60,
    });
  });

  it('A1657: не ошибка клиента — вид «прочее», текст ошибки, причин и срока нет', () => {
    const other = { kind: 'other', reasons: [], retryAfter: null };
    expect(failureOf(new Error('Сбой'))).toEqual({ ...other, text: 'Сбой' });
    expect(failureOf('строка')).toEqual({ ...other, text: 'строка' });
  });

  it.each([
    [1, 1],
    [59, 1],
    [60, 1],
    [61, 2],
    [120, 2],
    [3600, 60],
  ])('A1657: %s с — через %s мин', (seconds, minutes) => {
    expect(minutesOf(seconds)).toBe(minutes);
  });
});

describe('A1657: обратный счёт и прежний ответ', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('A1657: срока нет — 0, часов не заводит', () => {
    vi.useFakeTimers();
    const { result } = renderHook(() => useLeft(null, Date.now()));
    expect(result.current).toBe(0);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('A1657: срок 120 с — полный с первой отрисовки, раз в секунду меньше, на конце 0 и часы сняты', async () => {
    vi.useFakeTimers();
    const since = Date.now();
    const { result } = renderHook(() => useLeft(since + 120_000, since));
    expect(result.current).toBe(120);
    await act(() => vi.advanceTimersByTimeAsync(1_000));
    expect(result.current).toBe(119);
    await act(() => vi.advanceTimersByTimeAsync(118_000));
    expect(result.current).toBe(1);
    await act(() => vi.advanceTimersByTimeAsync(1_000));
    expect(result.current).toBe(0);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('A1657: отказ через 100 с после отрисовки — счёт от отметки отказа, а не от старых часов экрана', async () => {
    vi.useFakeTimers();
    const start = Date.now();
    const { result, rerender } = renderHook(
      ({ until, since }: { until: number | null; since: number }) => useLeft(until, since),
      { initialProps: { until: null as number | null, since: start } },
    );
    await act(() => vi.advanceTimersByTimeAsync(100_000));
    const since = Date.now();
    rerender({ until: since + 60_000, since });
    expect(result.current).toBe(60);
  });

  it('A1657: пока едет повтор, на экране прежний сбой; новый сбой — новый текст', () => {
    const { result, rerender } = renderHook(
      ({ text }: { text: string | null }) => useLastFailure(text),
      {
        initialProps: { text: null as string | null },
      },
    );
    expect(result.current).toBeNull();
    rerender({ text: 'Сбой один' });
    rerender({ text: null });
    expect(result.current).toBe('Сбой один');
    rerender({ text: 'Сбой два' });
    expect(result.current).toBe('Сбой два');
  });
});

describe('A1656, A1657: строки отказа и что предложить', () => {
  it.each([
    ['conflict', ['Текст сервера', 'Правки не сохранены'], 'refresh'],
    ['unavailable', ['Запись могла пройти — обновите страницу'], 'refresh'],
    ['busy', ['Текст сервера'], 'retry'],
    ['too-many-changes', ['Текст сервера'], null],
    ['rejected', ['Текст сервера'], null],
    ['not-found', ['Текст сервера'], null],
    ['permission', ['Текст сервера'], null],
  ] as const)('A1657: %s — строки %j, предложить %s', (kind, lines, remedy) => {
    const failure = failureOf(server(kind));
    expect(linesOf(failure)).toEqual(lines);
    expect(remedyOf(failure)).toBe(remedy);
  });
});

describe('A1657, A1658: шаг записи', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  /** Шаг, что ждёт знака теста: в пути, пока тест не отпустит удачей или отказом. */
  function held() {
    let settle = (_error?: unknown): void => undefined;
    const calls: number[] = [];
    const work = (): Promise<void> => {
      calls.push(calls.length);
      return new Promise<void>((resolve, reject) => {
        settle = (error?: unknown) => (error === undefined ? resolve() : reject(error as Error));
      });
    };
    return { work, calls, settle: (error?: unknown) => settle(error) };
  }

  it('A1658: два шага в одном такте — уходит один, пока он в пути — «в пути»; удача — отказа нет', async () => {
    const step = held();
    const { result } = renderHook(() => useWrite());
    act(() => {
      result.current.run(step.work);
      result.current.run(step.work);
    });
    expect(step.calls).toHaveLength(1);
    expect(result.current.pending).toBe(true);
    await act(async () => step.settle());
    expect(result.current.pending).toBe(false);
    expect(result.current.refused).toBeNull();
  });

  it('A1657: отказ — вид и срок от отметки отказа; «Повторить» — тот же шаг; «снять» — отказа нет', async () => {
    vi.useFakeTimers();
    const step = held();
    const { result } = renderHook(() => useWrite());
    act(() => result.current.run(step.work));
    await act(async () => step.settle(server('busy', 60)));
    const refused = result.current.refused;
    expect(refused?.failure.kind).toBe('busy');
    expect(refused?.until).toBe((refused?.at ?? 0) + 60_000);
    act(() => result.current.retry());
    expect(step.calls).toHaveLength(2);
    await act(async () => step.settle(server('rejected')));
    expect(result.current.refused?.until).toBeNull();
    act(() => result.current.dismiss());
    expect(result.current.refused).toBeNull();
  });

  it('A1657: «Повторить» до первого шага — запроса нет', () => {
    const { result } = renderHook(() => useWrite());
    expect(() => act(() => result.current.retry())).not.toThrow();
    expect(result.current.pending).toBe(false);
  });

  it.each([
    ['too-many-changes', true],
    ['busy', true],
    ['conflict', false],
  ] as const)(
    'A1657: %s со сроком — счёт идёт, кнопки шагов держит: %s; срок вышел — не держит',
    async (kind, blocks) => {
      vi.useFakeTimers();
      const at = Date.now();
      const refused = { failure: failureOf(server(kind, 60)), at, until: at + 60_000 };
      const { result } = renderHook(() => useWaiting(refused));
      expect(result.current).toEqual({ left: 60, blocked: blocks });
      await act(() => vi.advanceTimersByTimeAsync(60_000));
      expect(result.current).toEqual({ left: 0, blocked: false });
    },
  );

  it('A1657: отказа нет — ждать нечего', () => {
    const { result } = renderHook(() => useWaiting(null));
    expect(result.current).toEqual({ left: 0, blocked: false });
  });
});
