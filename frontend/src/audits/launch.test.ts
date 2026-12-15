// Ч3.11б: разбор ответа на запрос создания — места причин (`place`) и исход (`outcomeOf`).
import { describe, expect, it } from 'vitest';

import { ApiError } from '../api/client';

import { outcomeOf, place } from './launch';

const NOW = Date.parse('2026-12-14T12:00:00Z');

describe('place: причины по местам', () => {
  it('две причины одного поля — обе у него; без поля и незнакомое — над кнопками; первое место — первой причины', () => {
    expect(
      place([
        { field: 'queries', text: 'запросов больше 50' },
        { field: null, text: 'общая причина' },
        { field: 'queries', text: 'пустой запрос' },
        { field: 'colour', text: 'незнакомое поле' },
        { field: 'page_limit', text: 'предел вне 1–5000' },
      ]),
    ).toEqual({
      at: { queries: ['запросов больше 50', 'пустой запрос'], crawl: ['предел вне 1–5000'] },
      rest: ['общая причина', 'незнакомое поле'],
      first: 'queries',
    });
  });

  it('причин нет — мест нет', () => {
    expect(place([])).toEqual({ at: {}, rest: [], first: null });
  });
});

describe('outcomeOf: исход по ответу', () => {
  const server = (status: number, serverKind: string, details = {}): ApiError =>
    new ApiError('server', `текст ${serverKind}`, { status, serverKind, ...details });

  it('400 `audit-refused` без причин нужного вида — только текст', () => {
    expect(outcomeOf(server(400, 'audit-refused'), NOW)).toEqual({
      kind: 'refused',
      text: 'текст audit-refused',
      reasons: { at: {}, rest: [], first: null },
    });
  });

  it('409 `same-audit` — номер аудита из ответа', () => {
    expect(outcomeOf(server(409, 'same-audit', { auditId: 7 }), NOW)).toEqual({
      kind: 'same',
      text: 'текст same-audit',
      id: 7,
    });
  });

  it('422 — текст сервера', () => {
    expect(outcomeOf(server(422, 'invalid'), NOW)).toEqual({ kind: 'said', text: 'текст invalid' });
  });

  it('503 `busy` без `Retry-After` — не известен, срока нет', () => {
    expect(outcomeOf(server(503, 'busy'), NOW)).toEqual({
      kind: 'unsure',
      text: 'текст busy',
      unknown: true,
      until: 0,
    });
  });

  it('429 `too-many-launches` с `Retry-After: 125` — не создан, повтор не раньше 125 с', () => {
    const many = server(429, 'too-many-launches', { retryAfter: 125 });
    expect(outcomeOf(many, NOW)).toEqual({
      kind: 'unsure',
      text: 'текст too-many-launches',
      unknown: false,
      until: NOW + 125_000,
    });
  });
});
