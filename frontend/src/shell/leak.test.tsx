// A1644: пропуск не утекает и в раме — текста пропуска нет в адресе, в тексте документа и в вызовах
// `console`: сверяет страж утечки обвязки над каждым тестом в окне (A716 Ч1.10б). Здесь — что
// сценарии A1630–A1643 — тестами под ним, и что адрес возврата живёт в памяти вкладки, а не в адресе
// и не в хранилищах.
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { reply, sample } from '../test/contract';
import { answer, json } from '../test/server';
import { ME_A, ME_U, T0 } from '../test/session';
import {
  address,
  openAt,
  pageTitle,
  renderShell,
  SETTINGS_API,
  SETTINGS_DATA,
} from '../test/shell';
import { advance, clocked, enter, HEALTH, MIN, SECOND } from '../test/signedin';

const HERE = dirname(fileURLToPath(import.meta.url));

/** Ключи и значения обоих хранилищ и куки — одной строкой: запись присваиванием шпион не видит. */
function kept(): string {
  const pairs = [localStorage, sessionStorage].flatMap((store) =>
    Array.from({ length: store.length }, (_, i) => store.key(i) ?? '').map(
      (key) => `${key}=${store.getItem(key) ?? ''}`,
    ),
  );
  return [...pairs, document.cookie].join('\n');
}

beforeEach(() => {
  answer('GET', HEALTH, reply(sample('health-ok')));
  answer('GET', SETTINGS_API, json(200, SETTINGS_DATA));
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  openAt('/');
});

describe('A1644: пропуск и адрес возврата не утекают', () => {
  it('A1644: сценарии A1630–A1643 — тестами под стражем утечки', () => {
    const found = new Set<number>();
    for (const name of readdirSync(HERE).filter((file) => /\.test\.tsx?$/.test(file))) {
      const source = readFileSync(join(HERE, name), 'utf8');
      for (const [, n] of source.matchAll(/['"`]A(\d+)[:,]/g)) found.add(Number(n));
    }
    const wanted = Array.from({ length: 14 }, (_, i) => 1630 + i);
    expect(wanted.filter((n) => !found.has(n)).map((n) => `A${n}`)).toEqual([]);
  });

  it('A1644: не вошёл на странице, вход — адрес возврата не в адресе и не в хранилищах: адрес тот же, записей с ним нет', async () => {
    const user = userEvent.setup();
    const writes = vi.spyOn(Storage.prototype, 'setItem');
    openAt('/settings');
    renderShell();
    expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
    expect(address()).toBe('/settings');
    expect(kept()).not.toContain('/settings');
    await enter(user, { me: ME_A });
    await waitFor(() => expect(pageTitle()).toBe('Основные настройки'));
    expect(writes.mock.calls.filter((call) => call.join(' ').includes('/settings'))).toEqual([]);
    expect(kept()).not.toContain('/settings');
  });

  it('A1644: u выброшен простоем со страницы «Справочник» — на экране входа в адресе начальная: путь прежней страницы в памяти вкладки, не в адресе и не в хранилищах', async () => {
    const user = clocked();
    renderShell();
    await enter(user, { me: ME_U, at: T0 });
    await user.click(await screen.findByRole('link', { name: 'Справочник' }));
    await waitFor(() => expect(address()).toBe('/reference'));
    await advance(60 * MIN + SECOND);
    await screen.findByRole('heading', { level: 1, name: 'Вход' });
    expect(address()).toBe('/');
    expect(kept()).not.toContain('/reference');
  });
});
