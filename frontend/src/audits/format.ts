// Время на экране аудитов (Ч3.12а1, A809): «ДД.ММ, ЧЧ:ММ» в поясе браузера, год — если не текущий;
// нет значения — прочерк. Строка — из чисел `Date`, без данных локали: вывод `Intl` зависит от
// сборки ICU у Node и браузера.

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
  return `${day}, ${two(moment.getHours())}:${two(moment.getMinutes())}`;
}
