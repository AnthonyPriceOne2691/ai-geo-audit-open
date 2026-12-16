// Часы сервиса (Ч1.10б): сроки пропуска пишет сервис своими часами, а часы компьютера могут уйти
// вперёд или назад (A1610). Разницу клиент узнаёт по заголовку `Date` ответов и считает остаток
// пропуска по часам сервиса; сон компьютера часы стены двигают вместе с этой оценкой (A1611).
import type { Pass } from './pass';

/** Часы сервиса минус часы компьютера, мс; ответа с `Date` ещё не было — 0. */
let skew = 0;

/** Запомнить часы сервиса по `Date` ответа; заголовка нет или он не дата — оценка прежняя. */
export function learnServerTime(date: string | null, now: number = Date.now()): void {
  const at = date === null ? Number.NaN : Date.parse(date);
  if (Number.isFinite(at)) skew = at - now;
}

/** Сейчас по часам сервиса — по последней известной разнице. */
export const serverNow = (): number => Date.now() + skew;

/** Что кончилось у пропуска: `expired` — предельный срок входа, `idle` — простой; жив — `null`.
 *  Срок входа судится первым: когда он ближе часа простоя, сервис кладёт его же в `expires_at`. */
export type Expiry = 'expired' | 'idle';

export function expiryOf(pass: Pass, now: number = serverNow()): Expiry | null {
  if (Date.parse(pass.session_ends_at) <= now) return 'expired';
  if (Date.parse(pass.expires_at) <= now) return 'idle';
  return null;
}
