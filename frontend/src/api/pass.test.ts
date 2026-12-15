// A690: пропуск в хранилище браузера (jsdom) — запись и чтение, стирание с условием, кривое
// значение и хранилище, которое бросает. Ключ — литералом спеки (`KEY`), а не `PASS_KEY` модуля.
import { afterEach, describe, expect, it, vi } from 'vitest';

import { KEY, S } from '../test/session';

import { dropPass, readPass, savePass } from './pass';

// Хранилище окна подменяется своим свойством там, откуда его берёт `pass.ts`, — у `globalThis`
// (в jsdom Vitest это и `window`), и возвращается после теста, как у `scheme.test.tsx`.
const OWN_STORAGE = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
const deny = (): never => {
  throw new DOMException('хранилище запрещено', 'SecurityError');
};

afterEach(() => {
  vi.restoreAllMocks();
  if (OWN_STORAGE) Object.defineProperty(globalThis, 'localStorage', OWN_STORAGE);
});

describe('A690: пропуск в хранилище', () => {
  it('A690: запись S, чтение — S целиком; стирание с t2 при лежащем t1 — ключ цел, с t1 — снят', () => {
    savePass(S);
    expect(localStorage.getItem(KEY)).toBe(JSON.stringify(S));
    expect(readPass()).toEqual(S);
    dropPass('t2');
    expect(readPass()).toEqual(S);
    dropPass('t1');
    expect(localStorage.getItem(KEY)).toBeNull();
  });

  it.each([
    ['"{"', '{'],
    ['S с "token": 1', JSON.stringify({ ...S, token: 1 })],
    ['S с "expires_at": 1', JSON.stringify({ ...S, expires_at: 1 })],
    ['S с "session_ends_at": 1', JSON.stringify({ ...S, session_ends_at: 1 })],
  ])('A690: в ключе %s — пропуска нет, ключ снят', (_, value) => {
    localStorage.setItem(KEY, value);
    expect(readPass()).toBeNull();
    expect(localStorage.getItem(KEY)).toBeNull();
  });

  it('A690: хранилище бросает на чтении и записи — пропуск в памяти вкладки, исключения наружу нет', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(deny);
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(deny);
    expect(() => localStorage.getItem(KEY)).toThrow('хранилище запрещено');
    expect(() => savePass(S)).not.toThrow();
    expect(readPass).not.toThrow();
    expect(readPass()).toEqual(S);
    dropPass('t2');
    expect(readPass()).toEqual(S);
    // Память убирает сам тест — стиранием с условием: модуль живёт весь файл.
    dropPass('t1');
    expect(readPass()).toBeNull();
  });

  it('A690: бросает само обращение к localStorage — пропуск в памяти вкладки, исключения наружу нет', () => {
    Object.defineProperty(globalThis, 'localStorage', { configurable: true, get: deny });
    expect(() => globalThis.localStorage).toThrow('хранилище запрещено');
    expect(() => savePass(S)).not.toThrow();
    expect(readPass).not.toThrow();
    expect(readPass()).toEqual(S);
    dropPass('t1');
    expect(readPass()).toBeNull();
  });
});
