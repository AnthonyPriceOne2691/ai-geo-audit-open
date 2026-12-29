// Договор списка аудитов (Ч3.12а1) и карточки (Ч3.12б2): типы ответов `GET /api/audits` и
// `GET /api/audits/{id}`, проверка их формы по полю и путь запроса из разобранных значений.
// Незнакомое значение перечисления, число вне границ, время не того вида — ответ не по договору:
// клиент назовёт его своими словами (вид `not-service`). Лишнее поле не читается: сервер вправе
// прибавить поле раньше экрана (A800).
import { getJson } from './client';

const STATUSES = ['queued', 'running', 'paused', 'review', 'done', 'cancelled', 'failed'] as const;

export type AuditStatus = (typeof STATUSES)[number];
export type AuditMode = 'urgent' | 'economy';
export type AuditAction = 'pause' | 'resume' | 'cancel' | 'retry' | 'repeat';
export type QueueAction = 'cancel-queue' | 'user-pause';
export type PauseReason = 'person' | 'limit';
export type AuditView = 'current' | 'finished';

/** Элемент списка; у вида `finished` сервер шлёт ещё `results` — экран его не читает. */
export interface AuditItem {
  id: number;
  domain: string;
  language: string;
  country: string;
  mode: AuditMode;
  status: AuditStatus;
  stage: { name: string; title: string | null } | null;
  place: number | null;
  progress: number | null;
  ready_at: string | null;
  created_at: string;
  finished_at: string | null;
  duration: { fact: number | null; forecast: number | null };
  after_hang: boolean;
  pause_reason: PauseReason | null;
  actions: AuditAction[];
}

export type LaunchRole = 'user' | 'manager' | 'admin';
export type AiBots = 'served' | 'blocked';

const FILE_STATES = ['none', 'building', 'ready', 'withheld'] as const;
const CHECK_STATUSES = ['ok', 'attention', 'error', 'no_data'] as const;

export type FileState = (typeof FILE_STATES)[number];
export type CheckStatus = (typeof CHECK_STATUSES)[number];

/** Сводка сервера. Сохранённые статусы и число проверок в оценке могут различаться. */
export interface CardResults {
  edition: number;
  score: number | null;
  checked: number;
  total: number;
  counts: Record<CheckStatus, number>;
  statuses: Record<string, CheckStatus>;
  page_rows: number;
}

/** Карточка аудита: поля строки и параметры запуска; отметки специалиста `null` — «не отмечено». */
export interface AuditCard extends AuditItem {
  set: { id: number; name: string; version: number };
  page_limit: number;
  priority_pages: string[];
  queries: string[];
  competitors: string[];
  ignore_robots: boolean;
  sc_sitemap_submitted: boolean | null;
  sc_video_indexed: boolean | null;
  logs_ai_bots: AiBots | null;
  launched_by: { role: LaunchRole; email: string | null } | null;
  started_at: string | null;
  reason: string | null;
  file_state: FileState;
  /** Сервер включает сводку только для завершённого аудита со статусом done. */
  results?: CardResults;
}

/** Очередь целиком: предел одновременных, числа по статусам, граница отмены, выключатель. */
export interface AuditQueue {
  limit: number | null;
  counts: Record<AuditStatus, number>;
  waiting_max_id: number | null;
  user_pause: boolean;
  actions: QueueAction[];
}

export interface AuditList {
  items: AuditItem[];
  total: number;
  page: number;
  limit: number;
  queue: AuditQueue;
}

/** Запрос списка: вид, страница от 1, размер страницы от 1 до 100. */
export interface ListQuery {
  view: AuditView;
  page: number;
  limit: number;
}

type Check = (value: unknown) => boolean;

/** Безопасное целое JS в границах: номера, счётчики, секунды, проценты. */
function whole(min: number, max = Number.MAX_SAFE_INTEGER): Check {
  return (value) => Number.isSafeInteger(value) && Number(value) >= min && Number(value) <= max;
}

const oneOf =
  (values: readonly unknown[]): Check =>
  (value) =>
    values.includes(value);
const orNull =
  (check: Check): Check =>
  (value) =>
    value === null || check(value);
const listOf =
  (check: Check): Check =>
  (value) =>
    Array.isArray(value) && value.every(check);
const matches =
  (re: RegExp): Check =>
  (value) =>
    typeof value === 'string' && re.test(value);
const isString: Check = (value) => typeof value === 'string';
const isBoolean: Check = (value) => typeof value === 'boolean';

// Время договора — ISO 8601 в UTC до секунд, с `Z`: строка равна записи своего же момента. Так
// отпадают и даты, которых нет в календаре (30 февраля), и доли секунды, и лишние знаки.
const isMoment: Check = (value) => {
  const time = Date.parse(String(value));
  return !Number.isNaN(time) && `${new Date(time).toISOString().slice(0, 19)}Z` === value;
};

/** Объект по проверкам полей: каждое поле — своя строка, лишние поля не читаются. */
const shape =
  (checks: Readonly<Record<string, Check>>): Check =>
  (value) =>
    Object.entries(checks).every(([name, check]) =>
      check((value as Readonly<Record<string, unknown>> | null | undefined)?.[name]),
    );

const isItem = shape({
  id: whole(1),
  domain: isString,
  language: matches(/^[a-z]{2}$/),
  country: matches(/^[A-Z]{2}$/),
  mode: oneOf(['urgent', 'economy'] satisfies AuditMode[]),
  status: oneOf(STATUSES),
  stage: orNull(shape({ name: isString, title: orNull(isString) })),
  place: orNull(whole(1)),
  progress: orNull(whole(0, 100)),
  ready_at: orNull(isMoment),
  created_at: isMoment,
  finished_at: orNull(isMoment),
  duration: shape({ fact: orNull(whole(0)), forecast: orNull(whole(0)) }),
  after_hang: isBoolean,
  pause_reason: orNull(oneOf(['person', 'limit'] satisfies PauseReason[])),
  actions: listOf(oneOf(['pause', 'resume', 'cancel', 'retry', 'repeat'] satisfies AuditAction[])),
});

const isQueue = shape({
  limit: orNull(whole(1)),
  counts: shape(Object.fromEntries(STATUSES.map((status) => [status, whole(0)]))),
  waiting_max_id: orNull(whole(1)),
  user_pause: isBoolean,
  actions: listOf(oneOf(['cancel-queue', 'user-pause'] satisfies QueueAction[])),
});

const isList = shape({
  items: listOf(isItem),
  total: whole(0),
  page: whole(1),
  limit: whole(1, 100),
  queue: isQueue,
});

/** Ответ `GET /api/audits` по договору — или нет (A800). */
export const isAuditList = (body: unknown): body is AuditList => isList(body);

/** Путь запроса из разобранных значений: строку собирает `URLSearchParams`. */
export function listPath({ view, page, limit }: ListQuery): string {
  const query = new URLSearchParams({ view, page: String(page), limit: String(limit) });
  return `/api/audits?${query.toString()}`;
}

/** Список аудитов: данные по договору или ошибка клиента словами; сигнал — от кэша запросов. */
export const fetchAuditList = (query: ListQuery, signal: AbortSignal): Promise<AuditList> =>
  getJson(listPath(query), isAuditList, { signal });

// Карточка — поля строки и свои; отметки специалиста — значения как в базе, `null` — «не
// отмечено». Путь страницы — строкой как есть: раскодирует экран.
const isCardOwn = shape({
  set: shape({ id: whole(1), name: isString, version: whole(1) }),
  page_limit: whole(1),
  priority_pages: listOf(isString),
  queries: listOf(isString),
  competitors: listOf(isString),
  ignore_robots: isBoolean,
  sc_sitemap_submitted: orNull(isBoolean),
  sc_video_indexed: orNull(isBoolean),
  logs_ai_bots: orNull(oneOf(['served', 'blocked'] satisfies AiBots[])),
  launched_by: orNull(
    shape({
      role: oneOf(['user', 'manager', 'admin'] satisfies LaunchRole[]),
      email: orNull(isString),
    }),
  ),
  started_at: orNull(isMoment),
  reason: orNull(isString),
  file_state: oneOf(FILE_STATES),
});

function isMap(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

const isCount = whole(0);
const isCheckStatus = oneOf(CHECK_STATUSES);
const isCheckCode = matches(/^[0-9]{1,2}(?:\.[0-9]{1,2})?$/);

const isCounts: Check = (value) =>
  isMap(value) &&
  Object.keys(value).length === CHECK_STATUSES.length &&
  CHECK_STATUSES.every((status) => isCount(value[status]));

const isStatuses: Check = (value) =>
  isMap(value) &&
  Object.entries(value).every(([code, status]) => isCheckCode(code) && isCheckStatus(status));

const isResultsShape = shape({
  edition: whole(1),
  score: orNull(whole(0, 100)),
  checked: isCount,
  total: isCount,
  counts: isCounts,
  statuses: isStatuses,
  page_rows: isCount,
} satisfies Record<keyof CardResults, Check>);

/** Оценка и счётчики приходят готовыми. Проверяем границы без вычисления оценки по статусам. */
function isResults(value: unknown): value is CardResults {
  if (!isMap(value) || !isResultsShape(value)) return false;
  const { checked, total } = value;
  return typeof checked === 'number' && typeof total === 'number' && checked <= total;
}

/** Ответ `GET /api/audits/{id}` с согласованным состоянием книги и сводкой (A817). */
export function isAuditCard(body: unknown): body is AuditCard {
  if (!isMap(body) || !isItem(body) || !isCardOwn(body)) return false;
  const { status, stage, file_state: state, results } = body;
  if (status === 'done') return state !== 'building' && isResults(results);
  if ('results' in body) return false;
  const building = status === 'running' && isMap(stage) && stage.name === 'file';
  return state === (building ? 'building' : 'none');
}

/** Путь карточки аудита № `id`: номер — из проверенных данных, безопасное целое от 1. */
export const cardPath = (id: number): string => `/api/audits/${String(id)}`;

/** Карточка аудита: данные по договору или ошибка клиента словами; сигнал — от кэша запросов. */
export const fetchAuditCard = (id: number, signal: AbortSignal): Promise<AuditCard> =>
  getJson(cardPath(id), isAuditCard, { signal });
