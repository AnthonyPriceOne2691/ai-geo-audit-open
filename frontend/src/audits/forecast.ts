// Срок готовности до запуска (Ч3.11г; A1425–A1427): строка «Готов примерно к …» по прогнозу сервера
// для режима и предела страниц формы. Дата верна на миг чтения, поэтому, пока форма открыта, прогноз
// перечитывается, а при возврате во вкладку — сразу: в скрытой такт не идёт. Режима нет, ответа ещё
// нет, сбой, дата не посчитана — строки нет: о сбое форма не говорит и «Запустить» не держит.
import { skipToken, useQuery } from '@tanstack/react-query';

import { fetchForecast } from '../api/forecast';
import { words } from '../words';

import type { Mode } from './form';
import { formatMoment } from './format';
import { forecastInterval } from './poll';

/** Строка срока или `null`; год в дате — по времени ответа. Ответ оставленного выбора не хранится:
 *  вернулись к нему — сначала новый ответ. После отказа возврат во вкладку ждёт срока отказа. */
export function useReadyLine(mode: Mode | null, pageLimit: number): string | null {
  const { data, isSuccess, dataUpdatedAt } = useQuery({
    queryKey: ['forecast', mode, pageLimit],
    queryFn: mode === null ? skipToken : ({ signal }) => fetchForecast(mode, pageLimit, signal),
    refetchInterval: ({ state }) => forecastInterval(state.error),
    refetchOnWindowFocus: ({ state }) => state.error === null,
    gcTime: 0,
  });
  if (!isSuccess || data.ready_at === null) return null;
  return words.create.ready(formatMoment(data.ready_at, new Date(dataUpdatedAt)));
}
