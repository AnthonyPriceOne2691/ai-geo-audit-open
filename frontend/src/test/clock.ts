// Поддельные часы без хода в реальном времени (`vi.useFakeTimers()`): края сроков держатся точно,
// и под Stryker тоже. Ожидание экрана Testing Library ходит на тех же часах и без шага стоит, —
// отрисовку двигает шаг ноль под `act`. Оповещения кэша — микрозадачей: на поддельных часах
// `setTimeout(…, 0)`, поставленный во время шага, уходит на 1 мс вперёд, и без шага часов ответ на
// экран не попал бы, а с шагом поехал бы край срока (проба 2026-12-14). Планировщик кэша
// возвращает уборка после теста (`setup.ts`).
import { notifyManager } from '@tanstack/react-query';
import { act, fireEvent } from '@testing-library/react';
import { vi } from 'vitest';

/** Шагов ноль после шага часов: ответ, оповещение кэша, отрисовка. */
const SETTLE_ROUNDS = 2;

/** Часы теста — поддельные, на `at`; оповещения кэша — микрозадачей. */
export function startClock(at: string): void {
  vi.useFakeTimers();
  vi.setSystemTime(new Date(at));
  notifyManager.setScheduler((callback) => {
    queueMicrotask(callback);
  });
}

/** Часы вперёд на `ms`, затем всё, что ждёт без времени. */
export async function tick(ms = 0): Promise<void> {
  await act(() => vi.advanceTimersByTimeAsync(ms));
  for (let round = 0; round < SETTLE_ROUNDS; round += 1) {
    await act(() => vi.advanceTimersByTimeAsync(0));
  }
}

/** Нажатие и всё, что за ним ждёт без времени. */
export async function press(element: HTMLElement): Promise<void> {
  act(() => {
    fireEvent.click(element);
  });
  await tick();
}
