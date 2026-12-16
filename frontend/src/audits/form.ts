// Логика формы создания аудита (Ч3.11б) без React и без сети: тело запроса из черновика, чистка
// полей со строками, счётчики у них, имя пары страны и языка и суд об исходе запроса — известен
// он или нет. Проверку полей форма не повторяет: её делает сервер (Ч3.1а, Ч3.9в).
import type { Locale } from '../api/auditForm';
import type { ApiError } from '../api/client';

/** Поля ввода по порядку причин сервера — `KEYS` модуля `audits/params.py`. */
export const KEYS = [
  'domain',
  'priority_pages',
  'queries',
  'competitors',
  'language',
  'country',
  'mode',
  'page_limit',
  'ignore_robots',
  'sc_sitemap_submitted',
  'sc_video_indexed',
  'logs_ai_bots',
] as const;

export type Mode = 'urgent' | 'economy';
export type Bots = 'served' | 'blocked';

/**
 * Введённое в форму. `null` у режима, пары и набора — не выбрано; у отметок — «не отмечено»;
 * у предела страниц — умолчание из ответа `form`. Поля со строками — текст поля как есть.
 */
export interface Draft {
  readonly domain: string;
  readonly priority_pages: string;
  readonly queries: string;
  readonly competitors: string;
  readonly locale: Locale | null;
  readonly mode: Mode | null;
  readonly page_limit: number | null;
  readonly ignore_robots: boolean;
  readonly sc_sitemap_submitted: boolean | null;
  readonly sc_video_indexed: boolean | null;
  readonly logs_ai_bots: Bots | null;
  readonly set_id: number | null;
}

export const EMPTY_DRAFT: Draft = {
  domain: '',
  priority_pages: '',
  queries: '',
  competitors: '',
  locale: null,
  mode: null,
  page_limit: null,
  ignore_robots: false,
  sc_sitemap_submitted: null,
  sc_video_indexed: null,
  logs_ai_bots: null,
  set_id: null,
};

/** Что из ответа `form` нужно телу: право на параметры обхода и умолчание предела страниц. */
export interface Crawl {
  readonly crawl: boolean;
  readonly page_limit: number;
}

/** Строки поля по порядку, без пустых и без строк из одних пробелов; сами строки — как есть. */
export function lines(text: string): string[] {
  return text.split(/\r\n|\r|\n/).filter((line) => line.trim() !== '');
}

/** Текст поля после чистки: номер в причине сервера («страница 2: …») — номер строки поля. */
export const rewrite = (text: string): string => lines(text).join('\n');

/**
 * Тело `POST /api/audits`: все поля ввода по порядку `KEYS`, затем `set_id`. Без права на
 * параметры обхода — без `page_limit` и `ignore_robots`: их ставят умолчания сервера.
 */
export function body(draft: Draft, crawl: Crawl): Record<string, unknown> {
  const all: Record<string, unknown> = {
    domain: draft.domain,
    priority_pages: lines(draft.priority_pages),
    queries: lines(draft.queries),
    competitors: lines(draft.competitors),
    language: draft.locale?.language ?? null,
    country: draft.locale?.country ?? null,
    mode: draft.mode,
    page_limit: draft.page_limit ?? crawl.page_limit,
    ignore_robots: draft.ignore_robots,
    sc_sitemap_submitted: draft.sc_sitemap_submitted,
    sc_video_indexed: draft.sc_video_indexed,
    logs_ai_bots: draft.logs_ai_bots,
    set_id: draft.set_id,
  };
  if (!crawl.crawl) {
    delete all.page_limit;
    delete all.ignore_robots;
  }
  return all;
}

/** Счётчик поля со строками: «k из N»; сверх предела запуск не закрыт — судит сервер. */
export interface Count {
  readonly count: number;
  readonly most: number;
  readonly over: boolean;
}

export function count(text: string, most: number): Count {
  const found = lines(text).length;
  return { count: found, most, over: found > most };
}

type Names = new (
  locales: string[],
  options: { type: 'region' | 'language' },
) => { of(code: string): string | undefined };

/** Имена стран и языков браузера; `null` — браузер их не знает. */
const browserNames = (): Names | null =>
  typeof Intl.DisplayNames === 'function' ? Intl.DisplayNames : null;

/** Имя пары по-русски: «Германия — немецкий»; без `Intl.DisplayNames` — коды пары. */
export function pairName(pair: Locale, names: Names | null = browserNames()): string {
  if (names === null) return `${pair.country} — ${pair.language}`;
  const country = new names(['ru'], { type: 'region' }).of(pair.country) ?? pair.country;
  const language = new names(['ru'], { type: 'language' }).of(pair.language) ?? pair.language;
  return `${country} — ${language}`;
}

/** Коды ответа, после которых неизвестно, создан ли аудит: прокси, предел запусков, занятость. */
const UNSURE_STATUSES: ReadonlySet<number | null> = new Set([401, 429, 502, 503, 504]);

/**
 * Исход запроса создания известен: аудит создан или точно не создан, и запомненный запрос
 * снимается. Не известен — обрыв, предел ожидания, сбой `internal`, 503, отказы прокси и
 * 429: «Повторить запрос» тем же ключом и телом.
 */
export function settled(error: ApiError): boolean {
  if (error.kind === 'no-response' || error.kind === 'timeout') return false;
  return error.serverKind !== 'internal' && !UNSURE_STATUSES.has(error.status);
}
