// Договор списка аудитов (Ч3.12а1) — заглушка красного коммита: типы ответа `GET /api/audits` те
// же, что у зелёного, но проверка формы отвечает «нет» на всё, а путь запроса пустой — клиент
// отказывает путём. Проверку по полю и путь из разобранных значений кладёт зелёный (L170).
import { getJson } from './client';

export type AuditStatus =
  | 'queued'
  | 'running'
  | 'paused'
  | 'review'
  | 'done'
  | 'cancelled'
  | 'failed';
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

/** Ответ `GET /api/audits` по договору — или нет (A800). */
export const isAuditList = (_body: unknown): _body is AuditList => false;

/** Путь запроса из разобранных значений. */
export function listPath(_query: ListQuery): string {
  return '';
}

/** Список аудитов: данные по договору или ошибка клиента словами; сигнал — от кэша запросов. */
export const fetchAuditList = (query: ListQuery, signal: AbortSignal): Promise<AuditList> =>
  getJson(listPath(query), isAuditList, { signal });
