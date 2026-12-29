// Образцы Ч3.12 («Acceptance examples»): `L_cur` — вид `current`, `L_fin` — вид `finished` по
// правилу строки № N, пустой `current` и ответ на запрос экрана «Аудиты». Номера и время создания
// нарочно не по порядку: экран держит порядок ответа и сам не сортирует.
import type {
  AuditCard,
  AuditItem,
  AuditList,
  AuditMode,
  AuditQueue,
  AuditStatus,
} from '../api/audits';

import { answer, json } from './server';

/** «Сейчас» образцов. */
export const NOW = '2026-12-10T16:20:05Z';

/** Запрос экрана «Аудиты»: вид `current` одной страницей до 100 (A801). */
export const CURRENT_PATH = '/api/audits?view=current&page=1&limit=100';

const CRAWL = { name: 'crawl', title: 'Обход сайта' };
const ANALYZE = { name: 'analyze', title: 'Анализ страниц' };
const RENDER = { name: 'render', title: null };

/** Время образца в декабре 2026-го: «день T часы:минуты» — в виде договора. */
const dec = (dayTime: string): string => `2026-12-${dayTime}:00Z`;

/** Общее у строк — домен № N, `ru` и `RU`; прочее — своё у строки. */
function row(id: number, own: Partial<AuditItem>): AuditItem {
  return {
    id,
    domain: `n${String(id)}.example.test`,
    language: 'ru',
    country: 'RU',
    mode: 'economy',
    status: 'queued',
    stage: null,
    place: null,
    progress: null,
    ready_at: null,
    created_at: NOW,
    finished_at: null,
    duration: { fact: null, forecast: null },
    after_hang: false,
    pause_reason: null,
    actions: [],
    ...own,
  };
}

/** Строка `L_cur` столбцами таблицы спеки. */
type Line = readonly [
  id: number,
  status: AuditStatus,
  mode: AuditMode,
  stage: AuditItem['stage'],
  place: number | null,
  progress: number | null,
  ready: string | null,
  created: string,
];

const LINES: readonly Line[] = [
  [21, 'running', 'urgent', CRAWL, null, 62, '10T18:00', '10T15:02'],
  [23, 'running', 'economy', null, null, 0, '10T16:00', '10T14:40'],
  [25, 'running', 'economy', RENDER, null, null, '10T20:00', '10T15:50'],
  [17, 'queued', 'economy', CRAWL, 1, 20, '10T19:30', '09T11:00'],
  [19, 'queued', 'urgent', null, 2, null, '10T21:10', '10T15:30'],
  [12, 'queued', 'economy', null, 3, null, '11T02:40', '10T09:00'],
  [9, 'paused', 'economy', ANALYZE, null, 40, null, '08T10:00'],
  [11, 'paused', 'urgent', null, null, null, null, '10T08:00'],
  [15, 'review', 'urgent', null, null, 99, null, '09T08:00'],
  [16, 'failed', 'economy', CRAWL, null, 35, null, '09T12:00'],
];

// «Прочее» строк `L_cur`. `actions` — ответ Руководителю и Админу: в образце есть каждое значение,
// у прочих строк — `pause` и `cancel`. Экран роль не читает.
const OWN: Readonly<Record<number, Partial<AuditItem>>> = {
  21: { duration: { fact: 4500, forecast: 7200 } },
  17: { after_hang: true },
  12: { language: 'en', country: 'GB' },
  9: { pause_reason: 'person', actions: ['resume', 'cancel'] },
  11: { pause_reason: 'limit', actions: ['cancel'] },
  15: { actions: [] },
  16: { actions: ['retry', 'repeat'] },
};

const fromLine = ([id, status, mode, stage, place, progress, ready, created]: Line): AuditItem =>
  row(id, {
    status,
    mode,
    stage,
    place,
    progress,
    ready_at: ready === null ? null : dec(ready),
    created_at: dec(created),
    actions: ['pause', 'cancel'],
    ...OWN[id],
  });

const QUEUE: AuditQueue = {
  limit: 4,
  counts: { queued: 3, running: 3, paused: 2, review: 1, failed: 1, done: 50, cancelled: 7 },
  waiting_max_id: 19,
  user_pause: true,
  actions: ['cancel-queue', 'user-pause'],
};

export const L_cur: AuditList = {
  items: LINES.map(fromLine),
  total: 10,
  page: 1,
  limit: 100,
  queue: QUEUE,
};

/** `fact` строк `L_fin`, у которых он не 3600. */
const FACT: Readonly<Record<number, number>> = { 60: 8100, 59: 2700, 58: 30, 56: 5430 };

/** Строка `L_fin` по правилу строки № N; `results` сервер шлёт, экран его не читает. */
function finished(id: number): AuditItem {
  const back = (iso: string): string =>
    new Date(Date.parse(iso) - (60 - id) * 3_600_000).toISOString().replace('.000Z', 'Z');
  const fact = FACT[id] ?? 3600;
  return Object.assign(
    row(id, {
      status: id === 59 ? 'cancelled' : 'done',
      mode: id % 2 === 0 ? 'urgent' : 'economy',
      progress: id === 59 ? 40 : 100,
      created_at: back('2026-12-10T09:30:00Z'),
      finished_at: id === 41 ? null : back('2026-12-10T12:15:00Z'),
      duration: id === 41 ? { fact: null, forecast: null } : { fact, forecast: 7200 },
      actions: ['repeat'],
    }),
    { results: null },
  );
}

export const L_fin: AuditList = {
  items: Array.from({ length: 20 }, (_, index) => finished(60 - index)),
  total: 57,
  page: 2,
  limit: 20,
  queue: QUEUE,
};

/** Пустой вид `current`: ничего не идёт и не ждёт. */
export const EMPTY_CURRENT: AuditList = {
  items: [],
  total: 0,
  page: 1,
  limit: 100,
  queue: {
    ...QUEUE,
    counts: { queued: 0, running: 0, paused: 0, review: 0, failed: 0, done: 50, cancelled: 7 },
    waiting_max_id: null,
  },
};

const ITEM_21 = L_cur.items[0] as AuditItem;

/** `C(running)`: строка № 21 из `L_cur` и поля карточки. */
const RUNNING: AuditCard = {
  ...ITEM_21,
  set: { id: 3, name: 'Базовый', version: 2 },
  page_limit: 340,
  priority_pages: ['/', '/price?from=main'],
  queries: ['аудит сайта', 'проверка сайта'],
  competitors: ['b.example.test', 'c.example.test'],
  ignore_robots: true,
  sc_sitemap_submitted: true,
  sc_video_indexed: false,
  logs_ai_bots: 'served',
  launched_by: { role: 'manager', email: null },
  started_at: dec('10T15:05'),
  reason: null,
  file_state: 'none',
};

const FAILED: AuditCard = {
  ...RUNNING,
  status: 'failed',
  progress: 35,
  ready_at: null,
  duration: { fact: 1800, forecast: 7200 },
  priority_pages: ['/%3Cb%3Ex%3C/b%3E'],
  queries: ['<img src=x onerror=alert(1)>'],
  ignore_robots: false,
  sc_sitemap_submitted: null,
  sc_video_indexed: null,
  logs_ai_bots: null,
  reason: 'Этап «Обход сайта»: сбой — подробности в журнале сервиса',
  actions: ['retry', 'repeat'],
};

const DONE: AuditCard = {
  ...RUNNING,
  status: 'done',
  progress: 100,
  ready_at: null,
  created_at: dec('10T12:00'),
  started_at: dec('10T12:10'),
  finished_at: dec('10T14:15'),
  duration: { fact: 7500, forecast: 7200 },
  actions: ['repeat'],
};

/** `C(s)` — `card` № 21 со статусом `s`; `retry` — ответ на «Продолжить» после сбоя. `actions` —
 *  как у строк `L_cur` с тем же статусом. */
export const CARDS: Readonly<Record<AuditStatus | 'retry', AuditCard>> = {
  running: RUNNING,
  failed: FAILED,
  retry: {
    ...FAILED,
    status: 'queued',
    place: 1,
    ready_at: dec('10T19:00'),
    started_at: null,
    reason: null,
    actions: ['pause', 'cancel'],
  },
  queued: {
    ...RUNNING,
    status: 'queued',
    place: 1,
    stage: null,
    progress: null,
    ready_at: dec('10T19:30'),
    duration: { fact: null, forecast: 7200 },
    started_at: null,
    queries: [],
    competitors: [],
    logs_ai_bots: 'blocked',
  },
  paused: {
    ...RUNNING,
    status: 'paused',
    pause_reason: 'person',
    ready_at: null,
    actions: ['resume', 'cancel'],
  },
  review: { ...RUNNING, status: 'review', progress: 99, ready_at: null, actions: [] },
  done: {
    ...DONE,
    file_state: 'ready',
    results: {
      edition: 3,
      score: 73,
      checked: 3,
      total: 5,
      counts: { ok: 1, attention: 1, error: 1, no_data: 1 },
      statuses: { '1': 'ok', '2.1': 'attention', '3': 'error', '4.12': 'no_data' },
      page_rows: 7,
    },
  },
  cancelled: {
    ...DONE,
    status: 'cancelled',
    progress: 40,
    finished_at: dec('10T13:00'),
    duration: { fact: 3000, forecast: 7200 },
    launched_by: null,
  },
};

/** Ответ на запрос экрана «Аудиты» — и тестам, что рисуют `App` со входом (L139). */
export function answerQueue(list: AuditList = EMPTY_CURRENT): void {
  answer('GET', CURRENT_PATH, json(200, list));
}
