// Т1: вид ответов наборов по договору Ч2.3 — A1680 (список и каталог), A1682 (карточка набора),
// A1687 (исход шага). Лишний или чужой ключ, число вместо строки, каталог без редакции с
// проверками — не тот вид. Шаги записи (A1687–A1689) — путь и тело по договору, в адресе — только
// номер набора; исход не того вида — отказ формы. Наборы и каталог выдуманы (`test/sets.ts`).
import { describe, expect, it } from 'vitest';

import { sample } from '../test/contract';
import { answer, json, requests } from '../test/server';
import { ALPHA, CATALOG_EMPTY, CATALOG_K, GAMMA, ITEMS_N, listPath, setItem } from '../test/sets';
import { words } from '../words';

import { ApiError } from './client';
import {
  archiveSet,
  copySet,
  createSet,
  describeSet,
  discardDraft,
  getAllSets,
  getCatalog,
  getSet,
  getSets,
  isCatalog,
  isOutcome,
  isSetCard,
  isSetPage,
  nextOffset,
  PAGE,
  publishDraft,
  rowsOf,
  saveDraft,
  type Outcome,
  type SetItem,
  type SetPage,
} from './sets';

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T;
type Body = Record<string, unknown>;
const at = (list: unknown, index: number): Body => (list as Body[])[index] as Body;

describe('A1680: вид списка наборов', () => {
  it('A1680: страница и пустая страница за концом — тот вид', () => {
    expect(isSetPage({ items: clone(ITEMS_N), total: 4 })).toBe(true);
    expect(isSetPage({ items: [], total: 4 })).toBe(true);
  });

  it.each<[string, (body: Body) => void]>([
    ['лишний ключ строки', (body) => Object.assign(at(body.items, 0), { description: '' })],
    ['вид набора не из договора', (body) => Object.assign(at(body.items, 1), { kind: 'builtin' })],
    ['состояние не из договора', (body) => Object.assign(at(body.items, 1), { status: 'deleted' })],
    ['номер набора 0', (body) => Object.assign(at(body.items, 1), { id: 0 })],
    ['черновик без счёта сохранений', (body) => delete (at(body.items, 1).draft as Body).saves],
    [
      'активная с лишним ключом',
      (body) => Object.assign(at(body.items, 1).active as Body, { saves: 1 }),
    ],
    ['всего — строкой', (body) => Object.assign(body, { total: '4' })],
    ['всего меньше нуля', (body) => Object.assign(body, { total: -1 })],
  ])('A1680: %s — не тот вид', (_name, spoil) => {
    const body: Body = { items: clone(ITEMS_N), total: 4 };
    spoil(body);
    expect(isSetPage(body)).toBe(false);
  });

  it('A1680: страница — предел договора и смещение в адресе', async () => {
    answer(
      'GET',
      `/api/sets?limit=${PAGE}&offset=0`,
      json(200, { items: clone(ITEMS_N), total: 4 }),
    );
    answer('GET', `/api/sets?limit=${PAGE}&offset=50`, json(200, { items: [], total: 4 }));
    await expect(getSets()).resolves.toEqual({ items: ITEMS_N, total: 4 });
    await getSets(50);
    expect(PAGE).toBe(50);
    expect(requests().map((seen) => seen.path)).toEqual([
      '/api/sets?limit=50&offset=0',
      '/api/sets?limit=50&offset=50',
    ]);
  });
});

const [ALL, A, B, G] = ITEMS_N as [SetItem, SetItem, SetItem, SetItem];
const page = (items: SetItem[], total: number): SetPage => ({ items, total });

describe('A1680: страницы списка подряд', () => {
  it('A1680: страницы — строки по порядку, съехавший набор — один раз, первым приходом', () => {
    const moved = { ...B, name: 'Бета позже' };
    expect(rowsOf([page([ALL, A, B], 5), page([moved, G], 5)])).toEqual([ALL, A, B, G]);
    expect(rowsOf([])).toEqual([]);
  });

  it('A1680: следующая страница — сдвиг по пришедшим строкам; всё пришло или пусто — конца', () => {
    expect(nextOffset([page([ALL, A], 4)])).toBe(2);
    expect(nextOffset([page([ALL, A], 4), page([B], 4)])).toBe(3);
    expect(nextOffset([page([ALL, A], 4), page([B, G], 4)])).toBeUndefined();
    expect(nextOffset([page([ALL, A], 4), page([], 4)])).toBeUndefined();
    expect(nextOffset([])).toBeUndefined();
  });
});

// Отбору «Набор» у «Аудитов» список нужен целиком; экранная сторона — A1904, A1905.
describe('все наборы одним чтением', () => {
  const rows = Array.from({ length: 50 }, (_, at) => setItem(100 + at, `Набор ${at}`, 'active'));
  const last = rows[49] as SetItem;

  it('страницы до `total`; набор на двух страницах — один раз; сигнал — у каждого запроса', async () => {
    const tail = setItem(200, 'Последний', 'archived');
    answer('GET', listPath(), json(200, page(rows, 52)));
    answer('GET', listPath(50), json(200, page([last, tail], 52)));
    const { signal } = new AbortController();
    await expect(getAllSets({ signal })).resolves.toEqual([...rows, tail]);
    expect(requests().map((seen) => seen.path)).toEqual([listPath(), listPath(50)]);
    expect(requests().every((seen) => seen.init.signal instanceof AbortSignal)).toBe(true);
  });

  it('список короче `total` — пустая страница его кончает', async () => {
    answer('GET', listPath(), json(200, page([ALL, A], 3)));
    answer('GET', listPath(2), json(200, page([], 3)));
    await expect(getAllSets()).resolves.toEqual([ALL, A]);
  });

  it('сбой второй страницы — ошибка: части списка нет', async () => {
    answer('GET', listPath(), json(200, page(rows, 51)));
    answer('GET', listPath(50), json(503, sample('busy').body));
    await expect(getAllSets()).rejects.toMatchObject({ message: sample('busy').body.detail });
  });
});

describe('A1680: вид каталога сборки', () => {
  it('A1680: каталог с редакцией и без неё — тот вид', () => {
    expect(isCatalog(clone(CATALOG_K))).toBe(true);
    expect(isCatalog(clone(CATALOG_EMPTY))).toBe(true);
  });

  it.each<[string, (body: Body) => void]>([
    ['без редакции, но с проверками', (body) => Object.assign(body, { revision: null })],
    ['метрика без пометки GEO Score', (body) => delete at(body.metrics, 0).in_geo_score],
    [
      'пометка GEO Score строкой',
      (body) => Object.assign(at(body.metrics, 0), { in_geo_score: 'да' }),
    ],
    ['проверка без блока', (body) => delete at(body.checks, 0).block],
    ['выдача с лишним ключом', (body) => Object.assign(at(body.answers, 0), { block: 'x' })],
    ['номер редакции 0', (body) => Object.assign(body, { revision: 0 })],
  ])('A1680: %s — не тот вид', (_name, spoil) => {
    const body = clone(CATALOG_K) as unknown as Body;
    spoil(body);
    expect(isCatalog(body)).toBe(false);
  });

  it('A1680: каталог — по адресу договора', async () => {
    answer('GET', '/api/sets/catalog', json(200, clone(CATALOG_K)));
    await expect(getCatalog()).resolves.toEqual(CATALOG_K);
  });
});

describe('A1682: вид карточки набора', () => {
  it('A1682: карточки — тот вид', () => {
    expect(isSetCard(clone(ALPHA))).toBe(true);
    expect(isSetCard(clone(GAMMA))).toBe(true);
  });

  it.each<[string, (body: Body) => void]>([
    [
      'вариант моделей не из договора',
      (body) => Object.assign(at(body.versions, 0), { platform_models: 'turbo' }),
    ],
    ['коды не списком строк', (body) => Object.assign(at(body.versions, 0), { codes: [91] })],
    ['дата публикации числом', (body) => Object.assign(at(body.versions, 0), { published_at: 1 })],
    ['сохранений меньше нуля', (body) => Object.assign(at(body.versions, 0), { saves: -1 })],
    ['описание null', (body) => Object.assign(body, { description: null })],
    ['лишний ключ карточки', (body) => Object.assign(body, { status: 'active' })],
  ])('A1682: %s — не тот вид', (_name, spoil) => {
    const body = clone(ALPHA) as unknown as Body;
    spoil(body);
    expect(isSetCard(body)).toBe(false);
  });

  it('A1682: карточка — в адресе только номер набора', async () => {
    answer('GET', '/api/sets/2', json(200, clone(ALPHA)));
    await expect(getSet(2)).resolves.toEqual(ALPHA);
    expect(requests().map((seen) => seen.path)).toEqual(['/api/sets/2']);
  });
});

describe('A1687: вид исхода шага', () => {
  const outcome = {
    set_id: 2,
    version_id: 12,
    number: 2,
    saves: 4,
    words: 'сохранён: черновик 2, сохранений 4',
    written: true,
  };

  it('A1687–A1689: исход с версией, без версии (описание) и без набора (удалён целиком) — тот вид', () => {
    const versionless = { ...outcome, version_id: null, number: null, saves: null };
    expect(isOutcome(outcome)).toBe(true);
    expect(isOutcome({ ...outcome, written: false })).toBe(true);
    expect(isOutcome(versionless)).toBe(true);
    expect(isOutcome({ ...versionless, set_id: null })).toBe(true);
  });

  it.each<[string, Body]>([
    ['записано строкой', { ...outcome, written: 'true' }],
    ['без слов', { ...outcome, words: undefined }],
    ['лишний ключ', { ...outcome, status: 'draft' }],
    ['номер версии 0', { ...outcome, version_id: 0 }],
    ['номер версии 0 у набора', { ...outcome, number: 0 }],
    ['сохранений — строкой', { ...outcome, saves: '4' }],
  ])('A1687: %s — не тот вид', (_name, body) => {
    expect(isOutcome(JSON.parse(JSON.stringify(body)))).toBe(false);
  });
});

describe('A1687–A1689: шаги записи — путь, тело и исход', () => {
  const DONE: Outcome = {
    set_id: 2,
    version_id: 12,
    number: 2,
    saves: 4,
    words: 'сохранён: черновик 2, сохранений 4',
    written: true,
  };
  const sent = (): [string, string | undefined, unknown][] =>
    requests().map((seen) => [
      seen.path,
      seen.method,
      JSON.parse(String(seen.init.body ?? 'null')),
    ]);

  it.each<[string, string, () => Promise<Outcome>, unknown]>([
    [
      'новый набор',
      '/api/sets',
      () => createSet({ name: 'Новый', description: '', codes: ['91'], platform_models: 'base' }),
      { name: 'Новый', description: '', codes: ['91'], platform_models: 'base' },
    ],
    [
      'черновик',
      '/api/sets/2/draft',
      () => saveDraft(2, { expected: [12, 3], codes: ['91'], platform_models: 'lite' }),
      { expected: [12, 3], codes: ['91'], platform_models: 'lite' },
    ],
    [
      'удалить черновик',
      '/api/sets/2/discard',
      () => discardDraft(2, [12, 3]),
      { expected: [12, 3] },
    ],
    ['опубликовать', '/api/sets/2/publish', () => publishDraft(2, [12, 3]), { expected: [12, 3] }],
    ['в архив', '/api/sets/2/archive', () => archiveSet(2, 1), { expected_active: 1 }],
    ['копия', '/api/sets/copies', () => copySet(11, 'Копия'), { version_id: 11, name: 'Копия' }],
    [
      'описание',
      '/api/sets/2/description',
      () => describeSet(2, 'Строка\nвторая'),
      { description: 'Строка\nвторая' },
    ],
  ])(
    'A1687: %s — POST по пути договора, тело — по договору, исход разобран',
    async (_n, path, call, body) => {
      answer('POST', path, json(200, DONE));
      await expect(call()).resolves.toEqual(DONE);
      expect(sent()).toEqual([[path, 'POST', body]]);
    },
  );

  it('A1687: исход не того вида — ошибка клиента «ответил не сервис»', async () => {
    answer('POST', '/api/sets/2/publish', json(200, { ...DONE, written: 'yes' }));
    const error = await publishDraft(2, [12, 3]).catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect([(error as ApiError).kind, (error as ApiError).message]).toEqual([
      'not-service',
      words.api.notService,
    ]);
  });
});
