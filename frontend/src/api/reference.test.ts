// Т1: вид ответов справочника по договору Ч2.3 — A1650 (таблица редакции) и A1651 (карточка
// проверки). Лишний или чужой ключ, число вместо строки, справочник без редакции с таблицей — не тот
// вид; клиент отдаёт его ошибкой «ответил не сервис». Справочник Ф выдуман (`test/reference.ts`).
import { describe, expect, it } from 'vitest';

import { CARD_92, NOT_LOADED_F, REFERENCE_F, ROW_92 } from '../test/reference';
import { answer, json, requests } from '../test/server';
import { words } from '../words';

import { ApiError } from './client';
import { getCheck, getReference, isCheckCard, isReference, isReport } from './reference';
import { exactly, isCount, isNumber, isText, isWordMap, listOf, oneOf, orNull } from './shape';

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

describe('A1650: вид справочника по договору', () => {
  it('A1650: редакция с таблицей и справочник без редакции — тот вид', () => {
    expect(isReference(clone(REFERENCE_F))).toBe(true);
    expect(isReference(clone(NOT_LOADED_F))).toBe(true);
    const edited = clone(REFERENCE_F);
    edited.revision = {
      number: 2,
      source: 'edit',
      created_at: '2026-12-02T10:00:00Z',
      source_date: null,
    };
    expect(isReference(edited)).toBe(true);
  });

  it('A1650: без редакции таблица должна быть пуста', () => {
    expect(isReference({ ...clone(NOT_LOADED_F), checks: clone(REFERENCE_F.checks) })).toBe(false);
  });

  it.each<[string, (body: Record<string, unknown>) => void]>([
    ['тексты нормы в строке таблицы', (body) => Object.assign(firstRow(body), { norm: 'x' })],
    ['лишний ключ ответа', (body) => Object.assign(body, { extra: 1 })],
    ['нет слов', (body) => delete body.words],
    ['доля числом', (body) => Object.assign(firstRow(body, 1), { share_percent: 7 })],
    ['значение порога числом', (body) => Object.assign(firstParam(body), { value: 4 })],
    ['пределы порога без max', (body) => delete firstParam(body).max],
    ['место дробью', (body) => Object.assign(firstRow(body), { position: 1.5 })],
    ['место меньше нуля', (body) => Object.assign(firstRow(body), { position: -1 })],
    ['номер редакции 0', (body) => Object.assign(revisionOf(body), { number: 0 })],
    ['источник не file и не edit', (body) => Object.assign(revisionOf(body), { source: 'hand' })],
    ['дата файла числом', (body) => Object.assign(revisionOf(body), { source_date: 20261130 })],
    ['слово важности числом', (body) => Object.assign(wordsOf(body), { importance: { low: 1 } })],
    ['слова единиц списком', (body) => Object.assign(wordsOf(body), { unit: ['с'] })],
    ['лишний ключ слов', (body) => Object.assign(wordsOf(body), { method: {} })],
    ['таблица не списком', (body) => Object.assign(body, { checks: {} })],
  ])('A1650: %s — не тот вид', (_name, spoil) => {
    const body = clone(REFERENCE_F) as unknown as Record<string, unknown>;
    spoil(body);
    expect(isReference(body)).toBe(false);
  });

  it('A1650: ответ не того вида — ошибка клиента «ответил не сервис»', async () => {
    answer('GET', '/api/reference', json(200, { ...clone(REFERENCE_F), extra: true }));
    const error = await getReference().catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect([(error as ApiError).kind, (error as ApiError).message]).toEqual([
      'not-service',
      words.api.notService,
    ]);
  });

  it('A1650: чтение справочника — GET по адресу договора', async () => {
    answer('GET', '/api/reference', json(200, clone(REFERENCE_F)));
    await expect(getReference()).resolves.toEqual(REFERENCE_F);
    expect(requests().map((seen) => `${seen.method} ${seen.path}`)).toEqual(['GET /api/reference']);
  });
});

describe('A1651: вид карточки проверки по договору', () => {
  it('A1651: карточка — строка таблицы и три текста', () => {
    expect(isCheckCard(clone(CARD_92))).toBe(true);
    expect(isCheckCard(clone(ROW_92))).toBe(false);
    expect(isCheckCard({ ...clone(CARD_92), error: null })).toBe(false);
    expect(isCheckCard({ ...clone(CARD_92), extra: '' })).toBe(false);
  });

  it('A1651: карточка — по коду в адресе, код закодирован', async () => {
    answer('GET', '/api/reference/checks/92', json(200, clone(CARD_92)));
    answer('GET', '/api/reference/checks/9%202', json(200, clone(CARD_92)));
    await expect(getCheck('92')).resolves.toEqual(CARD_92);
    await getCheck('9 2');
    expect(requests().map((seen) => seen.path)).toEqual([
      '/api/reference/checks/92',
      '/api/reference/checks/9%202',
    ]);
  });
});

describe('A1655: вид отчёта предпросмотра и записи', () => {
  it('A1655: строки отчёта и номер редакции', () => {
    expect(isReport({ lines: ['92 · доля: 7 → 8', 'редакция 1 → 2'], number: 2 })).toBe(true);
    expect(isReport({ lines: [], number: 1 })).toBe(true);
    expect(isReport({ lines: [1], number: 2 })).toBe(false);
    expect(isReport({ lines: [], number: '2' })).toBe(false);
    expect(isReport({ lines: [], number: 2, written: true })).toBe(false);
  });
});

describe('A1650: проверки вида — края', () => {
  it('A1650: числа — целые, номер с 1, место с 0', () => {
    expect([isCount(0), isCount(3), isCount(-1), isCount(1.5), isCount('1')]).toEqual([
      true,
      true,
      false,
      false,
      false,
    ]);
    expect([isNumber(1), isNumber(0), isNumber(2.5)]).toEqual([true, false, false]);
  });

  it('A1650: строка, «или null», список, одно из, словарь слов', () => {
    expect([isText(''), isText(1)]).toEqual([true, false]);
    const maybe = orNull(isText);
    expect([maybe(null), maybe('a'), maybe(undefined), maybe(1)]).toEqual([
      true,
      true,
      false,
      false,
    ]);
    const texts = listOf(isText);
    expect([texts([]), texts(['a']), texts(['a', 1]), texts('a')]).toEqual([
      true,
      true,
      false,
      false,
    ]);
    const source = oneOf('file', 'edit');
    expect([source('file'), source('edit'), source('File'), source(null)]).toEqual([
      true,
      true,
      false,
      false,
    ]);
    expect([isWordMap({}), isWordMap({ a: 'б' }), isWordMap({ a: 1 }), isWordMap(null)]).toEqual([
      true,
      true,
      false,
      false,
    ]);
    expect([isWordMap(['б']), isWordMap('б')]).toEqual([false, false]);
  });

  it('A1650: ровно ключи договора — недостающий, лишний и чужой ключ не проходят', () => {
    const pair = exactly<{ b: string; a: string }>({ b: isText, a: isText });
    expect(pair({ a: '1', b: '2' })).toBe(true);
    expect(pair({ b: '2', a: '1' })).toBe(true);
    expect(pair({ b: '2' })).toBe(false);
    expect(pair({ a: '1' })).toBe(false);
    expect(pair({ a: '1', b: '2', c: '3' })).toBe(false);
    expect(pair({ a: '1', c: '2' })).toBe(false);
    expect(pair({ a: '1', b: 2 })).toBe(false);
    expect([pair(null), pair([]), pair('ab')]).toEqual([false, false, false]);
  });
});

function firstRow(body: Record<string, unknown>, at = 0): Record<string, unknown> {
  return (body.checks as Record<string, unknown>[])[at] as Record<string, unknown>;
}

function firstParam(body: Record<string, unknown>): Record<string, unknown> {
  return (firstRow(body, 1).params as Record<string, unknown>[])[0] as Record<string, unknown>;
}

function revisionOf(body: Record<string, unknown>): Record<string, unknown> {
  return body.revision as Record<string, unknown>;
}

function wordsOf(body: Record<string, unknown>): Record<string, unknown> {
  return body.words as Record<string, unknown>;
}
