// Прогноз срока для формы создания (Ч3.11г): `GET /api/forecast` — дата готовности и длительность
// аудита, которого ещё нет, по режиму и пределу страниц (Ч3.7, К16). Ответ не того вида — ошибка
// клиента словами.
import { type AuditMode, isMoment } from './audits';
import { getJson } from './client';
import { exactly, isNumber, orNull } from './shape';

/** Дата верна на миг чтения; `null` — настройка «Аудитов одновременно» негодна. */
export interface Forecast {
  readonly ready_at: string | null;
  readonly forecast: number;
}

/** Вид ответа: ровно два ключа договора, длительность — не меньше секунды. */
const isForecast = exactly<Forecast>({ ready_at: orNull(isMoment), forecast: isNumber });

/** Путь запроса: строку собирает `URLSearchParams`. */
export function forecastPath(mode: AuditMode, pageLimit: number): string {
  const query = new URLSearchParams({ mode, page_limit: String(pageLimit) });
  return `/api/forecast?${query.toString()}`;
}

/** Прогноз аудита с этим режимом и пределом страниц; сигнал — от кэша запросов. */
export const fetchForecast = (
  mode: AuditMode,
  pageLimit: number,
  signal: AbortSignal,
): Promise<Forecast> => getJson(forecastPath(mode, pageLimit), isForecast, { signal });
