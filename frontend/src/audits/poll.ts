// Правило опроса экрана «Аудиты» и карточки (Ч3.12б): вид или статус, последние данные и ошибка
// последней попытки дают такт в миллисекундах или «опроса нет»; у прогноза формы (Ч3.11г) — только
// ошибка. Функции чистые — их судят лёгкие тесты без отрисовки, а экран лишь отдаёт их библиотеке
// запросов (L239).
import type { AuditCard, AuditList, AuditStatus, AuditView } from '../api/audits';
import { ApiError } from '../api/client';

/** Такт, пока аудиты идут или ждут, и такт, пока ничего не движется (A807). */
const FAST_MS = 5_000;
const SLOW_MS = 60_000;

/** Свежесть карточки в кэше — такт опроса (договор экрана): моложе — без запроса. */
export const CARD_FRESH_MS = FAST_MS;

/** Что правило карточки знает о запросе: последние данные и ошибка последней попытки. */
export interface CardPollState {
  data: AuditCard | undefined;
  error: unknown;
}

/** Что правило знает о запросе: вид экрана, последние данные и ошибка последней попытки. */
export interface PollState {
  view: AuditView;
  data: AuditList | undefined;
  error: unknown;
}

/** Следующий опрос через столько миллисекунд — или `false`: опроса нет.
 *  - «Завершённые» и экран без данных не опрашиваются (A806, A814);
 *  - срок сбоя из `Retry-After` — как есть; отказ с `retry` «да» и 429 без срока — 60 с (A808);
 *  - иначе, и при прочем сбое после данных, — по часам: 5 с при идущих или ждущих, иначе 60 с. */
export function pollInterval({ view, data, error }: PollState): number | false {
  if (view !== 'current' || data === undefined) return false;
  const { running, queued } = data.queue.counts;
  return afterFailure(error) ?? (running > 0 || queued > 0 ? FAST_MS : SLOW_MS);
}

/** Сбой со сроком — срок; отказ с `retry` «да» и 429 без срока — 60 с; прочее — `null`: по часам
 *  (A808). Одно правило у списка и карточки. */
function afterFailure(error: unknown): number | null {
  if (!(error instanceof ApiError)) return null;
  if (error.retryAfter !== null) return error.retryAfter * 1000;
  return error.retry === true || error.status === 429 ? SLOW_MS : null;
}

/** Прогноз срока в форме (Ч3.11г): очередь меняется, пока форму заполняют, — раз в 60 с; сбой — тем
 *  же правилом, что у списка. */
export const forecastInterval = (error: unknown): number => afterFailure(error) ?? SLOW_MS;

/** Статусы карточки: идёт или ждёт очереди — частый такт; закончен — опроса нет; прочие — 60 с.
 *  Законченные — и у строк карточки: длительность вместо «Прошло в работе», без «Готов к». */
const MOVING: readonly AuditStatus[] = ['running', 'queued'];
export const FINAL: readonly AuditStatus[] = ['done', 'cancelled'];

/** Следующий опрос карточки через столько миллисекунд — или `false`: опроса нет (A820).
 *  - без данных и у «готов» и «отменён» — опроса нет;
 *  - сбой — тем же правилом, что у списка; иначе «в работе» и «в очереди» — 5 с, прочие — 60 с. */
export function cardPollInterval({ data, error }: CardPollState): number | false {
  if (data === undefined || FINAL.includes(data.status)) return false;
  return afterFailure(error) ?? (MOVING.includes(data.status) ? FAST_MS : SLOW_MS);
}
