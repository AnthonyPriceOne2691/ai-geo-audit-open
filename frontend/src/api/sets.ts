// Наборы проверок по договору маршрутов Ч2.3 (A1680, A1682, A1687): список с пределом, каталог
// сборки, карточка набора с версиями и исход шага записи. Вид ответа — ровно по договору: другой
// вид клиент отдаёт ошибкой «ответил не сервис».
import { getJson, postJson, type GetOptions } from './client';
import {
  exactly,
  isCount,
  isFlag,
  isNumber,
  isText,
  listOf,
  oneOf,
  orNull,
  type Guard,
} from './shape';

const SETS_PATH = '/api/sets';

/** Ключ кэша наборов: список, каталог и карточки — под ним; запись перечитывает всё разом. */
export const SETS_KEY = ['sets'];

/** Строк списка на страницу — умолчание договора. */
export const PAGE = 50;

export type Models = 'base' | 'lite';

export interface SetItem {
  id: number;
  name: string;
  kind: 'custom' | 'all_checks';
  status: 'draft' | 'active' | 'archived';
  active: { version_id: number; number: number } | null;
  draft: { version_id: number; number: number; saves: number } | null;
}

export interface SetPage {
  items: SetItem[];
  total: number;
}

export interface Catalog {
  revision: number | null;
  checks: { code: string; block: string; name: string }[];
  metrics: { code: string; name: string; in_geo_score: boolean }[];
  answers: { code: string; name: string }[];
}

export interface SetVersion {
  version_id: number;
  number: number;
  status: 'draft' | 'active' | 'archived';
  saves: number;
  platform_models: Models;
  codes: string[];
  published_at: string | null;
  archived_at: string | null;
}

export interface SetCard {
  id: number;
  name: string;
  description: string;
  kind: 'custom' | 'all_checks';
  versions: SetVersion[];
}

/** Исход шага: набора нет — удалён целиком; версии нет — ещё и у описания: оно не версия. */
export interface Outcome {
  set_id: number | null;
  version_id: number | null;
  number: number | null;
  saves: number | null;
  words: string;
  written: boolean;
}

const isKind = oneOf('custom', 'all_checks');
const isStatus = oneOf('draft', 'active', 'archived');

const isItem = exactly<SetItem>({
  id: isNumber,
  name: isText,
  kind: isKind,
  status: isStatus,
  active: orNull(exactly({ version_id: isNumber, number: isNumber })),
  draft: orNull(exactly({ version_id: isNumber, number: isNumber, saves: isCount })),
});

export const isSetPage = exactly<SetPage>({ items: listOf(isItem), total: isCount });

const isCatalogBody = exactly<Catalog>({
  revision: orNull(isNumber),
  checks: listOf(exactly({ code: isText, block: isText, name: isText })),
  metrics: listOf(exactly({ code: isText, name: isText, in_geo_score: isFlag })),
  answers: listOf(exactly({ code: isText, name: isText })),
});

/** Каталог: без редакции справочника проверок в нём нет — так говорит договор. */
export const isCatalog: Guard<Catalog> = (value): value is Catalog =>
  isCatalogBody(value) && (value.revision !== null || value.checks.length === 0);

const isVersion = exactly<SetVersion>({
  version_id: isNumber,
  number: isNumber,
  status: isStatus,
  saves: isCount,
  platform_models: oneOf('base', 'lite'),
  codes: listOf(isText),
  published_at: orNull(isText),
  archived_at: orNull(isText),
});

export const isSetCard = exactly<SetCard>({
  id: isNumber,
  name: isText,
  description: isText,
  kind: isKind,
  versions: listOf(isVersion),
});

export const isOutcome = exactly<Outcome>({
  set_id: orNull(isNumber),
  version_id: orNull(isNumber),
  number: orNull(isNumber),
  saves: orNull(isCount),
  words: isText,
  written: isFlag,
});

/** Страница списка: «Все проверки» первой, дальше по имени — порядок сервиса. */
export const getSets = (offset = 0, options: GetOptions = {}): Promise<SetPage> =>
  getJson(`${SETS_PATH}?limit=${PAGE}&offset=${offset}`, isSetPage, options);

/** Строки списка по страницам — без повторов: набор, что съехал на следующую страницу, — один раз. */
export function rowsOf(pages: readonly SetPage[]): SetItem[] {
  const seen = new Map<number, SetItem>();
  for (const item of pages.flatMap((page) => page.items)) {
    if (!seen.has(item.id)) seen.set(item.id, item);
  }
  return [...seen.values()];
}

/** Сдвиг следующей страницы — сколько строк уже пришло; всё пришло или страница пуста — конец. */
export function nextOffset(pages: readonly SetPage[]): number | undefined {
  const last = pages.at(-1);
  const loaded = pages.reduce((sum, page) => sum + page.items.length, 0);
  return last !== undefined && last.items.length > 0 && loaded < last.total ? loaded : undefined;
}

/** Все наборы списка, страницами до `total`: сбой любой страницы — ошибка, части списка нет. */
export async function getAllSets(options: GetOptions = {}): Promise<SetItem[]> {
  const pages: SetPage[] = [];
  let next: number | undefined = 0;
  while (next !== undefined) {
    pages.push(await getSets(next, options));
    next = nextOffset(pages);
  }
  return rowsOf(pages);
}

export const getCatalog = (options: GetOptions = {}): Promise<Catalog> =>
  getJson(`${SETS_PATH}/catalog`, isCatalog, options);

/** Карточка набора — в адресе только номер. */
export const getSet = (id: number, options: GetOptions = {}): Promise<SetCard> =>
  getJson(`${SETS_PATH}/${id}`, isSetCard, options);

/** Знак правки набора — `[version_id, saves]` версии, которую видел человек. */
type Expected = readonly [number, number];

export interface CreateBody {
  name: string;
  description: string;
  codes: string[];
  platform_models: Models;
}

export interface DraftBody {
  expected: number[];
  codes: string[];
  platform_models: Models;
}

const step = (path: string, body: unknown): Promise<Outcome> =>
  postJson(`${SETS_PATH}${path}`, body, isOutcome);

/** Новый набор — черновиком 1. */
export const createSet = (body: CreateBody): Promise<Outcome> => step('', body);

export const saveDraft = (id: number, body: DraftBody): Promise<Outcome> =>
  step(`/${id}/draft`, body);

export const discardDraft = (id: number, expected: Expected): Promise<Outcome> =>
  step(`/${id}/discard`, { expected: [...expected] });

export const publishDraft = (id: number, expected: Expected): Promise<Outcome> =>
  step(`/${id}/publish`, { expected: [...expected] });

/** В архив — по номеру активной версии. */
export const archiveSet = (id: number, active: number): Promise<Outcome> =>
  step(`/${id}/archive`, { expected_active: active });

/** Копия опубликованной версии — новым набором с именем `name`. */
export const copySet = (versionId: number, name: string): Promise<Outcome> =>
  step('/copies', { version_id: versionId, name });

export const describeSet = (id: number, description: string): Promise<Outcome> =>
  step(`/${id}/description`, { description });
