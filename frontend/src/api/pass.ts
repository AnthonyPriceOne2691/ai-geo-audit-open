// Пропуск (Ч1.10а): `pass` ответа входа целиком — в хранилище, один на все вкладки, читается на
// каждый запрос; хранилище бросает — в памяти вкладки (A690). Ключ пишет и стирает только модуль.
export const PASS_KEY = 'ai-geo-audit-pass';

/** Пропуск договора Ч1.9: токен и сроки — строками. */
export interface Pass {
  token: string;
  expires_at: string;
  session_ends_at: string;
}

export const isPass = (value: unknown): value is Pass =>
  typeof value === 'object' &&
  value !== null &&
  typeof (value as Pass).token === 'string' &&
  typeof (value as Pass).expires_at === 'string' &&
  typeof (value as Pass).session_ends_at === 'string';

/** Пропуск вкладки, когда хранилище не пишет: запрет сайта, строгая приватность. */
let memory: Pass | null = null;

/** Пропуск в хранилище; не JSON или не того вида — ключ снят. Хранилище бросает — наружу. */
function stored(storage: Storage): Pass | null {
  const raw = storage.getItem(PASS_KEY);
  if (raw === null) return null;
  try {
    const value: unknown = JSON.parse(raw);
    if (isPass(value)) return value;
  } catch {
    // не JSON — как не тот вид
  }
  storage.removeItem(PASS_KEY);
  return null;
}

/** Пропуск — из хранилища на каждый вызов; бросает хранилище или само обращение к нему — память. */
export function readPass(): Pass | null {
  try {
    return stored(globalThis.localStorage) ?? memory;
  } catch {
    return memory;
  }
}

/** Вход, которому принадлежит пропуск, — его конец: продление меняет токен, а вход тот же (A1607);
 *  новый вход кончается в своё время. Пропуска нет — `null`. */
export const loginOf = (pass: Pass | null): string | null => pass?.session_ends_at ?? null;

/** Положить пропуск: в хранилище, а если оно бросает — в память вкладки. */
export function savePass(pass: Pass): void {
  try {
    globalThis.localStorage.setItem(PASS_KEY, JSON.stringify(pass));
    memory = null;
  } catch {
    memory = pass;
  }
}

/** Снять пропуск, только если там лежит ушедший токен: новый пропуск другой вкладки цел (A693). */
export function dropPass(token: string): void {
  if (memory?.token === token) memory = null;
  try {
    const storage = globalThis.localStorage;
    if (stored(storage)?.token === token) storage.removeItem(PASS_KEY);
  } catch {
    // хранилище бросает — пропуск жил только в памяти вкладки
  }
}
