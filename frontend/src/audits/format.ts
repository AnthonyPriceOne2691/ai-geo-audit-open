// Время на экране аудитов (Ч3.12а1, A809): «ДД.ММ, ЧЧ:ММ» в поясе браузера, год — если не текущий;
// нет значения — прочерк. Строка — из чисел `Date`, без данных локали: вывод `Intl` зависит от
// сборки ICU у Node и браузера. Длительность завершённых, «ЧЧ:ММ» последнего обновления, «Готов к»
// у таблицы и карточки, отклонение длительности и приоритетная страница карточки — Ч3.12б.
import { words } from '../words';

/** Прочерк на месте значения, которого нет. */
export const DASH = '—';

const two = (part: number): string => String(part).padStart(2, '0');

/** Момент договора (ISO с `Z`) в поясе браузера; год — только если он не тот, что «сейчас». */
export function formatMoment(iso: string | null, now: Date): string {
  if (iso === null) return DASH;
  const moment = new Date(iso);
  const year = moment.getFullYear();
  const shownYear = year === now.getFullYear() ? '' : `.${String(year)}`;
  const day = `${two(moment.getDate())}.${two(moment.getMonth() + 1)}${shownYear}`;
  return `${day}, ${formatClock(moment.getTime())}`;
}

/** «Готов к»: прогноз прошёл — «… — задерживается»; нет — прочерк. Таблица и карточка. */
export function formatReady(readyAt: string | null, now: Date): string {
  const shown = formatMoment(readyAt, now);
  const late = readyAt !== null && Date.parse(readyAt) < now.getTime();
  return late ? words.audits.late(shown) : shown;
}

/** Отклонение факта от прогноза в процентах, (факт − прогноз) × 100 ÷ прогноз, к ближайшему целому,
 *  половина — от нуля: «+4 %», «0 %», «−4 %» (минус — знак U+2212). Факта или прогноза нет, прогноз
 *  ноль — `null` (A820). Счёт — в целых до деления: половина не уходит в ошибку дробей. */
export function formatDeviation(fact: number | null, forecast: number | null): string | null {
  if (fact === null || forecast === null || forecast === 0) return null;
  const exact = ((fact - forecast) * 100) / forecast;
  const size = Math.round(Math.abs(exact));
  if (size === 0) return words.audits.percent(0);
  return `${exact > 0 ? '+' : '\u2212'}${words.audits.percent(size)}`;
}

/** Знаки, что в текст не раскодируются: управляющие и направления текста. */
const UNSAFE = /[\p{Cc}\p{Bidi_Control}]/gu;

/** Приоритетная страница — домен и раскодированный путь; путь не раскодировался — как пришёл.
 *  Управляющие знаки и знаки направления — кодами процента: переворот строки не прячет хвост. */
export function formatPage(domain: string, path: string): string {
  let text = path;
  try {
    text = decodeURIComponent(path);
  } catch {
    // не раскодировался — как пришёл
  }
  return `${domain}${text.replace(UNSAFE, (char) => encodeURIComponent(char))}`;
}

/** «ЧЧ:ММ» момента в поясе браузера — время последнего обновления (A808). */
export function formatClock(ms: number): string {
  const moment = new Date(ms);
  return `${two(moment.getHours())}:${two(moment.getMinutes())}`;
}

/** Длительность — вниз до минуты: «Ч ч ММ мин», «Ч ч», «ММ мин», «меньше минуты»; нет — прочерк
 *  (A815). */
export function formatDuration(seconds: number | null): string {
  if (seconds === null) return DASH;
  const minutes = Math.floor(seconds / 60);
  if (minutes === 0) return words.audits.underMinute;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  const shownMinutes = `${String(rest)} ${words.audits.minutes}`;
  if (hours === 0) return shownMinutes;
  const shownHours = `${String(hours)} ${words.audits.hours}`;
  return rest === 0 ? shownHours : `${shownHours} ${shownMinutes}`;
}
