// Справочник проверок по договору маршрутов Ч2.3 (A1650, A1651): активная редакция с таблицей
// проверок и словами, карточка проверки с текстами, отчёт предпросмотра и записи правки. Вид
// ответа — ровно по договору: другой вид клиент отдаёт ошибкой «ответил не сервис».
import { getJson, postJson, type GetOptions } from './client';
import {
  exactly,
  isCount,
  isNumber,
  isText,
  isWordMap,
  listOf,
  oneOf,
  orNull,
  type Guard,
} from './shape';

const REFERENCE_PATH = '/api/reference';

export interface Revision {
  number: number;
  source: 'file' | 'edit';
  created_at: string;
  source_date: string | null;
}

export interface Param {
  name: string;
  value: string;
  unit: string;
  min: string;
  max: string;
}

export interface CheckRow {
  code: string;
  position: number;
  block: string;
  name: string;
  method: string;
  coverage: string;
  importance: string;
  scope: string;
  share_percent: string | null;
  params: Param[];
}

export interface CheckCard extends CheckRow {
  norm: string;
  error: string;
  recommendation: string;
}

interface ReferenceWords {
  importance: Record<string, string>;
  coverage: Record<string, string>;
  scope: Record<string, string>;
  unit: Record<string, string>;
}

export interface Reference {
  revision: Revision | null;
  checks: CheckRow[];
  words: ReferenceWords;
}

export interface Report {
  lines: string[];
  number: number;
}

/** Тело предпросмотра и записи: номер редакции, которую видел человек, и правки по порядку. */
export interface ChangeBody {
  readonly expected: number;
  readonly changes: readonly { code: string; field: string; value: string }[];
}

const isRevision = exactly<Revision>({
  number: isNumber,
  source: oneOf('file', 'edit'),
  created_at: isText,
  source_date: orNull(isText),
});

const isParam = exactly<Param>({
  name: isText,
  value: isText,
  unit: isText,
  min: isText,
  max: isText,
});

const ROW = {
  code: isText,
  position: isCount,
  block: isText,
  name: isText,
  method: isText,
  coverage: isText,
  importance: isText,
  scope: isText,
  share_percent: orNull(isText),
  params: listOf(isParam),
};

const isCheckRow = exactly<CheckRow>(ROW);

export const isCheckCard = exactly<CheckCard>({
  ...ROW,
  norm: isText,
  error: isText,
  recommendation: isText,
});

const isWords = exactly<ReferenceWords>({
  importance: isWordMap,
  coverage: isWordMap,
  scope: isWordMap,
  unit: isWordMap,
});

const isReferenceBody = exactly<Reference>({
  revision: orNull(isRevision),
  checks: listOf(isCheckRow),
  words: isWords,
});

/** Справочник: без редакции таблица пуста — так говорит договор. */
export const isReference: Guard<Reference> = (value): value is Reference =>
  isReferenceBody(value) && (value.revision !== null || value.checks.length === 0);

export const isReport = exactly<Report>({ lines: listOf(isText), number: isNumber });

/** Ключ кэша справочника: запись правки перечитывает его. */
export const REFERENCE_KEY = ['reference'] as const;

/** Активная редакция с таблицей и словами — чтение для всех вошедших. */
export const getReference = (options: GetOptions = {}): Promise<Reference> =>
  getJson(REFERENCE_PATH, isReference, options);

/** Карточка проверки с текстами нормы, ошибки и рекомендации. */
export const getCheck = (code: string, options: GetOptions = {}): Promise<CheckCard> =>
  getJson(`${REFERENCE_PATH}/checks/${encodeURIComponent(code)}`, isCheckCard, options);

/** Предпросмотр правки: отчёт «было — станет», ничего не записано (A1655). */
export const previewChanges = (body: ChangeBody): Promise<Report> =>
  postJson(`${REFERENCE_PATH}/preview`, body, isReport);

/** Запись правки новой редакцией (A1655). */
export const saveChanges = (body: ChangeBody): Promise<Report> =>
  postJson(`${REFERENCE_PATH}/changes`, body, isReport);
