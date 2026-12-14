// Образцы и помощники сеанса для тестов без React (Ч1.10а): ключ пропуска, пропуска `S` и `S2`,
// «кто я» Админа и хранилище в памяти — в среде node `localStorage` нет или он бросает (проба T0 6
// плана); вход до рендера и ответ ворот сервиса по пропуску запроса.
import type { Pass } from '../api/pass';

import { reply, sample } from './contract';
import { answer, json, type Reply } from './server';

/** Ключ пропуска — литералом спеки, а не `PASS_KEY` модуля: порчу ключа тест видит (L317). */
export const KEY = 'ai-geo-audit-pass';

/** Путь «кто я» договора Ч1.9 — литералом: порчу пути тест видит промахом. */
export const ME_PATH = '/api/auth/me';

export const S: Pass = {
  token: 't1',
  expires_at: '2026-12-10T14:00:00Z',
  session_ends_at: '2026-12-11T01:00:00Z',
};
export const S2: Pass = { ...S, token: 't2' };
export const ME_A = {
  id: 1,
  email: 'a@example.test',
  role: 'admin',
  rights: ['costs', 'journal', 'keys', 'settings', 'users'],
  must_change_password: false,
};

/** Хранилище в памяти для среды node — методы, что зовёт `pass.ts`; пропуск — сразу в ключе. */
export function memoryStorage(pass?: Pass): Storage {
  const items = new Map<string, string>(pass ? [[KEY, JSON.stringify(pass)]] : []);
  const storage: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'> = {
    getItem: (key) => items.get(key) ?? null,
    setItem: (key, value) => items.set(key, value),
    removeItem: (key) => items.delete(key),
  };
  return storage as Storage;
}

/** Вошёл до рендера: `S` в хранилище ключом спеки, ответ «кто я» — `me` (F9, F34, A696–A702). */
export function signIn(me: Reply = json(200, ME_A)): void {
  localStorage.setItem(KEY, JSON.stringify(S));
  answer('GET', ME_PATH, me);
}

/** Ответ ворот по пропуску запроса: 403 `signed-out` образца — только запросу с `token`, прочим —
 *  `ok`; так отвечает сервис, когда пропуск отказан, а новый годен (A700, A701; L344). */
export const refusedFor =
  (token: string, ok: Reply): Reply =>
  (seen) =>
    seen.headers.get('x-access-token') === token ? reply(sample('signed-out'))() : ok(seen);
