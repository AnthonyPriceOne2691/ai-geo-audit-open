// Клиент API (Ч1.4в): один путь фронта к нашему `/api/`. Отказы, обрывы, молчание и чужие ответы
// он называет словами, и экран показывает их как есть (F21–F30, F48). `Authorization` не трогает:
// в нём браузер несёт пароль сайта. Пропуск (Ч1.10а) лёг сюда: заголовком к каждому запросу, кроме
// входа, и мимо `/api/` он не уходит — путь судится до запроса (A691). Ч1.10б: просроченный по
// часам сервиса пропуск не уходит вовсе (A1611), часы сервиса — по `Date` каждого ответа (A1610).
import { words } from '../words';

import { expiryOf, learnServerTime } from './clock';
import { dropPass, readPass } from './pass';

/** Предел ожидания ответа по умолчанию; у web — 30 с, клиент обрывает раньше (F27). */
export const TIMEOUT_MS = 15_000;

/** Вход идёт без пропуска, даже если он лежит (договор Ч1.9). */
export const LOGIN_PATH = '/api/auth/login';

export type ApiErrorKind =
  | 'path'
  | 'proxy-password'
  | 'signed-out'
  | 'refused'
  | 'server'
  | 'redirect'
  | 'no-response'
  | 'timeout'
  | 'not-service';

/** Причина отказа `rejected` [договор]: поле — `null`, если слой данных его не назвал. */
export interface Reason {
  field: string | null;
  text: string;
}

/** Запись `errors` отказа 422 договора: поле тела (последний шаг `loc`) и вид причины. */
export interface FieldError {
  field: string;
  type: string;
}

interface Details {
  status?: number;
  refusal?: string | null;
  serverKind?: string;
  retry?: boolean;
  reasons?: Reason[];
  retryAfter?: number | null;
  auditId?: number | null;
  fields?: readonly FieldError[];
}

/** Ошибка клиента: вид, текст для человека и то, что из ответа прочтут экраны дальше. */
export class ApiError extends Error {
  override readonly name = 'ApiError';
  readonly kind: ApiErrorKind;
  readonly status: number | null;
  readonly refusal: string | null;
  readonly serverKind: string | null;
  readonly retry: boolean | null;
  /** Причины `rejected` по порядку; у прочих отказов — пусто. */
  readonly reasons: Reason[];
  readonly retryAfter: number | null;
  /** Номер аудита из `audit` отказа `same-audit` — безопасное целое от 1, иначе `null`. */
  readonly auditId: number | null;
  readonly fields: readonly FieldError[];

  constructor(kind: ApiErrorKind, message: string, details: Details = {}) {
    super(message);
    this.kind = kind;
    this.status = details.status ?? null;
    this.refusal = details.refusal ?? null;
    this.serverKind = details.serverKind ?? null;
    this.retry = details.retry ?? null;
    this.reasons = details.reasons ?? [];
    this.retryAfter = details.retryAfter ?? null;
    this.auditId = details.auditId ?? null;
    this.fields = details.fields ?? [];
  }
}

export interface GetOptions {
  signal?: AbortSignal;
  timeoutMs?: number;
  /** Ключ запроса `Idempotency-Key` (Ч3.9): тот же ключ и то же тело — тот же итог. */
  key?: string;
  /** Код удачи по договору (у создания — 201): другой код 2xx — «ответил не сервис». */
  expect?: number;
}

/** Событие сеанса: 403 `signed-out` — «вход закончился»; пропуск просрочен по часам сервиса —
 *  `idle` или `expired` (A1611); `change-password` — «сменить пароль». */
export type SessionEvent = 'ended' | 'idle' | 'expired' | 'change-password';
const listeners = new Set<(event: SessionEvent) => void>();

/** Подписка сеанса на события клиента; ответ — снятие подписки: слой `api` не знает `session`. */
export function onSession(listener: (event: SessionEvent) => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Общая форма отказа сервиса [договор]: `{detail, kind, retry}`. */
interface Refusal {
  detail: string;
  kind: string;
  retry: boolean;
}

const isReason = (item: unknown): item is Reason =>
  typeof item === 'object' &&
  item !== null &&
  typeof (item as Reason).text === 'string' &&
  ((item as Reason).field === null || typeof (item as Reason).field === 'string');

/** Причины отказа: список по форме договора — как есть; чужая форма — пусто, текст — сервера. */
function reasonsOf(body: Refusal): Reason[] {
  const found = (body as { reasons?: unknown }).reasons;
  if (!Array.isArray(found) || !found.every(isReason)) return [];
  return found.map(({ field, text }) => ({ field, text }));
}

const isRefusal = (body: unknown): body is Refusal =>
  typeof body === 'object' &&
  body !== null &&
  typeof (body as Refusal).detail === 'string' &&
  typeof (body as Refusal).kind === 'string' &&
  typeof (body as Refusal).retry === 'boolean';

/** Записи `errors` отказа 422: `loc` — путь к полю, `type` — вид причины;
 *  чужой вид записи — мимо. */
function fieldsOf(body: unknown): FieldError[] {
  const errors: unknown = (body as { errors?: unknown }).errors;
  if (!Array.isArray(errors)) return [];
  return errors.flatMap((entry: unknown) => {
    const { loc, type } = (entry ?? {}) as { loc?: unknown; type?: unknown };
    const field: unknown = Array.isArray(loc) ? loc[loc.length - 1] : undefined;
    return typeof field === 'string' && typeof type === 'string' ? [{ field, type }] : [];
  });
}

/**
 * Адрес для разбора пути — не адрес в сети: путь судится так, как его разберёт браузер перед
 * запросом (F21). Узел `x` оракул сборки `check-dist.mjs` знает поимённо — с этой причиной.
 */
const PARSE_BASE = 'http://x';

/** Управляющий знак: табуляцию и переводы строк разбор URL выкидывает молча, NUL по краям срезает. */
const CONTROL = /\p{Cc}/u;

/**
 * Только наш путь — тот, что уйдёт в сеть: от `/api/`, без управляющих знаков, и разбор URL его не
 * меняет. Шаги `.` и `..` (и в коде процента), обратная черта, пробел по краям — всё, что разбор
 * схлопывает, срезает или кодирует, расходится с исходным, и запроса нет. Путь от `/api/` — от
 * корня страницы, без узла: источник — её собственный (F21).
 */
function checkPath(path: string): void {
  const raw = path.split(/[?#]/)[0] ?? '';
  const ours = raw.startsWith('/api/') && !CONTROL.test(path);
  if (!ours || new URL(path, PARSE_BASE).pathname !== raw) {
    throw new ApiError('path', words.api.path);
  }
}

const seconds = (ms: number): number => Math.round(ms / 1000);

/** Отмена по сигналу: сразу, если он уже отменён, иначе — по событию; возврат снимает слушателя. */
function whenAborted(signal: AbortSignal, run: () => void): () => void {
  if (signal.aborted) {
    run();
    return () => undefined;
  }
  signal.addEventListener('abort', run);
  return () => signal.removeEventListener('abort', run);
}

/**
 * Свой сигнал запроса: отмена вызывающего и свой таймер предела собраны вручную — `AbortSignal.any`
 * нет в jsdom и у браузеров нижней границы, а таймер двигают управляемые часы теста (F27, F28).
 * Причину своя отмена не несёт: что случилось, `failure()` читает по самим сигналам.
 */
function linkSignals(caller: AbortSignal | undefined, timeoutMs: number) {
  const controller = new AbortController();
  const off = caller ? whenAborted(caller, () => controller.abort()) : () => undefined;
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const done = (): void => {
    clearTimeout(timer);
    off();
  };
  return { signal: controller.signal, done };
}

/** Тело ответа под тем же сигналом: обрыв и предел посреди тела — как до ответа (F26, F27). */
function readText(response: Response, signal: AbortSignal): Promise<string> {
  return new Promise((resolve, reject) => {
    const off = whenAborted(signal, () => reject(signal.reason));
    response.text().then(resolve, reject).finally(off);
  });
}

const NOT_JSON = Symbol('not-json');

/** Тело как JSON — только при типе `application/json` и удачном разборе (F29). */
async function jsonBody(response: Response, signal: AbortSignal): Promise<unknown> {
  const type = (response.headers.get('content-type') ?? '').split(';')[0]?.trim().toLowerCase();
  if (type !== 'application/json') return NOT_JSON;
  const text = await readText(response, signal);
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return NOT_JSON;
  }
}

const isRedirect = (response: Response): boolean =>
  response.type === 'opaqueredirect' || (response.status >= 300 && response.status < 400);

/** Слова по коду для отказа без формы — страница прокси, пустое тело, чужой JSON (F25). */
function byCode(status: number): string {
  if (status === 413) return words.api.tooLarge(status);
  if (status === 429) return words.api.tooMany(status);
  if (status >= 502 && status <= 504) return words.api.down(status);
  if (status >= 500) return words.api.failed(status);
  return words.api.unexpected(status);
}

/** Отказ с повтором: секунды `Retry-After` 1…3600 (дольше часа счёт не нужен), иначе `null`
 *  (A695). */
function retryAfterOf(response: Response): number | null {
  const raw = response.headers.get('retry-after') ?? '';
  const seconds = /^\d+$/.test(raw) ? Number(raw) : 0;
  return seconds >= 1 && seconds <= 3600 ? seconds : null;
}

/** Номер из `audit` отказа: форма берёт только его — для ссылки на карточку (Ч3.11). */
function auditIdOf(body: Refusal): number | null {
  const { audit } = body as { audit?: unknown };
  const id = typeof audit === 'object' && audit !== null ? (audit as { id?: unknown }).id : null;
  return typeof id === 'number' && Number.isSafeInteger(id) && id >= 1 ? id : null;
}

/** Отказ: 401 — всегда пароль прокси; 403 — по признаку; общая форма — текст сервера (F22–F25). */
function refusalError(response: Response, body: unknown): ApiError {
  const { status } = response;
  if (status === 401) return new ApiError('proxy-password', words.api.proxyPassword, { status });
  if (!isRefusal(body)) return new ApiError('server', byCode(status), { status });
  const details = {
    status,
    serverKind: body.kind,
    retry: body.retry,
    reasons: reasonsOf(body),
    retryAfter: body.retry ? retryAfterOf(response) : null,
    auditId: auditIdOf(body),
    fields: status === 422 ? fieldsOf(body) : [],
  };
  if (status !== 403) return new ApiError('server', body.detail, details);
  const refusal = response.headers.get('x-access-refusal');
  const kind = refusal === 'signed-out' ? 'signed-out' : 'refused';
  return new ApiError(kind, body.detail, { ...details, refusal });
}

const tell = (event: SessionEvent): void => {
  for (const listener of listeners) listener(event);
};

/** Отказ для сеанса: 403 `signed-out` снимает ушедший пропуск, если лежит он же, и шлёт «вход
 *  закончился» — одно событие на отказ; 403 `change-password` — «сменить пароль» (A693, A710). */
function refused(error: ApiError, token: string | undefined): ApiError {
  const event = error.kind === 'signed-out' ? 'ended' : error.refusal;
  if (event === 'ended' && token !== undefined) dropPass(token);
  if (event === 'ended' || event === 'change-password') tell(event);
  return error;
}

/** Пропуск запроса: у входа — нет; просроченный по часам сервиса — снят, сеансу — событие, запроса
 *  нет: таймер сеанса мог проспать срок вместе с компьютером (A1611). */
function tokenFor(path: string): string | undefined {
  if (path === LOGIN_PATH) return undefined;
  const pass = readPass();
  if (pass === null) return undefined;
  const expiry = expiryOf(pass);
  if (expiry === null) return pass.token;
  dropPass(pass.token);
  tell(expiry);
  throw new ApiError('signed-out', words.session.reasons[expiry]);
}

/** Сбой: отмена вызывающего — как есть, предел, обрыв связи; прочее — как есть (F26–F28). */
function failure(error: unknown, caller: AbortSignal | undefined, own: AbortSignal, ms: number) {
  if (caller?.aborted) return caller.reason as unknown;
  if (own.aborted) return new ApiError('timeout', words.api.timeout(seconds(ms)));
  if (error instanceof TypeError) return new ApiError('no-response', words.api.noResponse);
  return error;
}

/** Ответ сервиса после обмена: код и тело — JSON или знак «не JSON». */
interface Answer {
  status: number;
  body: unknown;
}

/** Запрос: `GET`; `POST` — с телом JSON (A694) или без тела, когда маршрут его не читает (выход и
 *  продление, договор Ч1.9). */
type Send = { method: 'GET' } | { method: 'POST'; json: string | undefined };

/** Метод, заголовки и тело запроса; пропуск — если есть, ключ запроса — если дан. */
function initFor(send: Send, token: string | undefined, key?: string): RequestInit {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (token !== undefined) headers['X-Access-Token'] = token;
  if (key !== undefined) headers['Idempotency-Key'] = key;
  if (send.method === 'GET' || send.json === undefined) return { method: send.method, headers };
  headers['Content-Type'] = 'application/json';
  return { method: 'POST', headers, body: send.json };
}

/** Обмен с сетью: код и тело ответа сервиса; отказ, перенаправление и сбой — ошибкой клиента. */
async function exchange(path: string, options: GetOptions, send: Send): Promise<Answer> {
  // Пропуск — из хранилища на каждый запрос (A692); ушедший токен ждёт ответа здесь (A693).
  const token = tokenFor(path);
  const timeoutMs = options.timeoutMs ?? TIMEOUT_MS;
  const link = linkSignals(options.signal, timeoutMs);
  try {
    const response = await fetch(path, {
      ...initFor(send, token, options.key),
      cache: 'no-store',
      credentials: 'same-origin',
      redirect: 'manual',
      signal: link.signal,
    });
    learnServerTime(response.headers.get('date'));
    if (isRedirect(response)) {
      throw new ApiError('redirect', words.api.redirect, { status: response.status });
    }
    const body = await jsonBody(response, link.signal);
    if (!response.ok) throw refused(refusalError(response, body), token);
    return { status: response.status, body };
  } catch (error) {
    throw failure(error, options.signal, link.signal, timeoutMs);
  } finally {
    link.done();
  }
}

/** Вид тела по проверке вызывающего: она вне обмена с сетью, и её сбой — не обрыв связи (F29). */
function fits<T>(isShape: (body: unknown) => body is T, body: unknown): body is T {
  let ok = false;
  try {
    ok = isShape(body);
  } catch {
    // бросила на чужом теле — вид не тот; `TypeError` здесь — не `TypeError` обрыва у `fetch`
  }
  return ok;
}

/** Тело нужного вида с кодом удачи по договору, если он задан, — или «ответил не сервис» (F29). */
function shaped<T>(
  { status, body }: Answer,
  isShape: (body: unknown) => body is T,
  expected?: number,
): T {
  const fair = expected === undefined || status === expected;
  if (!fair || body === NOT_JSON || !fits(isShape, body)) {
    throw new ApiError('not-service', words.api.notService, { status });
  }
  return body;
}

/** `GET` к нашему API: данные нужного вида — или ошибка клиента словами. */
export async function getJson<T>(
  path: string,
  isShape: (body: unknown) => body is T,
  options: GetOptions = {},
): Promise<T> {
  checkPath(path);
  return shaped(await exchange(path, options, { method: 'GET' }), isShape);
}

/** `POST` к нашему API: те же путь, предел и проверки, что у `getJson` (A694). Тело `undefined` —
 *  запрос без тела (продление, договор Ч1.9). */
export async function postJson<T>(
  path: string,
  body: unknown,
  isShape: (body: unknown) => body is T,
  options: GetOptions = {},
): Promise<T> {
  checkPath(path);
  const json = body === undefined ? undefined : JSON.stringify(body);
  return shaped(await exchange(path, options, { method: 'POST', json }), isShape, options.expect);
}

/** `POST` без тела, ответ без тела: удача — любой код 2xx (выход — 204, договор Ч1.9). */
export async function postEmpty(path: string, options: GetOptions = {}): Promise<void> {
  checkPath(path);
  await exchange(path, options, { method: 'POST', json: undefined });
}
