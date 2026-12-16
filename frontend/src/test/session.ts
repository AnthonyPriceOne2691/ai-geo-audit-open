// Образцы и помощники сеанса для тестов без React (Ч1.10а, Ч1.10б): ключ пропуска, пропуска `S`,
// `S2` и `S3`, «кто я» четырёх учёток, пароли и время выдачи `S`; хранилище в памяти — в среде node
// `localStorage` нет или он бросает (проба T0 6 плана); вход до рендера и ответ ворот сервиса по
// пропуску запроса.
import type { Pass } from '../api/pass';

import { reply, sample } from './contract';
import { answer, json, type Reply } from './server';

/** Ключ пропуска — литералом спеки, а не `PASS_KEY` модуля: порчу ключа тест видит (L317). */
export const KEY = 'ai-geo-audit-pass';

/** Путь «кто я» договора Ч1.9 — литералом: порчу пути тест видит промахом. */
export const ME_PATH = '/api/auth/me';

/** Сроки образцов — далеко впереди: тесты без управляемых часов идут по часам стены,
 *  а срок пропуска клиент сверяет перед каждым запросом (Ч1.10б, A1611) — пропуск им годен. */
export const S: Pass = {
  token: 't1',
  expires_at: '2099-12-10T14:00:00Z',
  session_ends_at: '2099-12-11T01:00:00Z',
};
/** Пропуск другого входа: свой конец входа — так экран отличает новый вход от продления (A1607). */
export const S2: Pass = { ...S, token: 't2', session_ends_at: '2099-12-11T02:00:00Z' };
/** Пропуск того же входа после продления: новый токен, конец входа прежний (A1607). */
export const S3: Pass = { ...S, token: 't3', expires_at: '2099-12-10T14:05:01Z' };
/** Время сервиса, когда выдан `S`: пропуск на час простоя (A1602–A1612). */
export const T0 = Date.parse('2099-12-10T13:00:00Z');
/** Пароли образца: текущий или временный `P` и новый `P2`. Отличимые строки: страж утечки ищет их
 *  в тексте экрана, в адресе и в `console` (A716). */
export const P = 'moss-lantern-river-seven';
export const P2 = 'quiet-harbor-copper-violin-forty';
export const ME_A = {
  id: 1,
  email: 'a@example.test',
  role: 'admin',
  rights: ['costs', 'journal', 'keys', 'settings', 'users'],
  must_change_password: false,
};
export const ME_M = {
  id: 2,
  email: 'm@example.test',
  role: 'manager',
  rights: ['costs', 'settings'],
  must_change_password: false,
};
export const ME_U = {
  id: 3,
  email: 'u@example.test',
  role: 'user',
  rights: [],
  must_change_password: false,
};
/** Учётка с разовым паролем после выдачи: признак «сменить пароль» (A1600, A1613). */
export const ME_N = { ...ME_U, id: 4, email: 'n@example.test', must_change_password: true };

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
