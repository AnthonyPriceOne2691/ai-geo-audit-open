// @vitest-environment node
// Ответ `form` (Ч3.11а, К2, К6): вид тела — ровно поля договора, каждое своего типа; путь и вид ошибки — через общий
// клиент на подменном `fetch` тестового сервера.
import { describe, expect, it } from 'vitest';

import { C31 } from '../test/auditForm';
import { answer, json, requests } from '../test/server';

import { createAudit, getAuditForm, isAuditForm } from './auditForm';
import { ApiError } from './client';

const FORM = {
  sets: [
    { id: 4, name: 'Набор А', description: 'Сайт целиком', version: 3 },
    { id: 9, name: 'Набор Б', description: '', version: 1 },
  ],
  locales: [
    { country: 'DE', language: 'de' },
    { country: 'UA', language: 'uk' },
  ],
  limits: {
    page_limits: [100, 200, 500],
    page_limit: 200,
    priority_pages: 10,
    page_length: 2048,
    queries: { most: 100, longest: 500 },
    competitors: { most: 5, longest: 200 },
  },
  crawl: true,
};

/** Копия образца с заменой одного поля по пути из ключей. */
function changed(path: string[], value: unknown): unknown {
  const copy = structuredClone(FORM) as Record<string, unknown>;
  let node = copy;
  for (const key of path.slice(0, -1)) node = node[key] as Record<string, unknown>;
  node[path.at(-1) ?? ''] = value;
  return copy;
}

describe('вид ответа `form`', () => {
  it('A1411: образец, пустые наборы, пары `[]` и `null` — того вида', () => {
    expect(isAuditForm(FORM)).toBe(true);
    expect(isAuditForm(changed(['sets'], []))).toBe(true);
    expect(isAuditForm(changed(['locales'], []))).toBe(true);
    expect(isAuditForm(changed(['locales'], null))).toBe(true);
  });

  it.each<[string, string[], unknown]>([
    ['наборы — не список', ['sets'], {}],
    ['номер набора — строка', ['sets', '0', 'id'], '4'],
    ['номер набора — дробный', ['sets', '0', 'id'], 4.5],
    ['номер набора — ноль', ['sets', '0', 'id'], 0],
    ['имя набора — не строка', ['sets', '0', 'name'], null],
    ['описания нет', ['sets', '1', 'description'], undefined],
    ['версия — строка', ['sets', '0', 'version'], '3'],
    ['версия — ноль', ['sets', '0', 'version'], 0],
    ['лишнее поле набора', ['sets', '0', 'kind'], 'custom'],
    ['пары — объект', ['locales'], {}],
    ['страна — не строка', ['locales', '0', 'country'], 1],
    ['язык — не строка', ['locales', '1', 'language'], null],
    ['пары — строки вместо объектов', ['locales'], [['DE', 'de']]],
    ['пределы — список', ['limits'], []],
    ['варианты предела — не список', ['limits', 'page_limits'], 200],
    ['вариант предела — строка', ['limits', 'page_limits'], [100, '200']],
    ['умолчание предела — строка', ['limits', 'page_limit'], '200'],
    ['предел страниц — дробный', ['limits', 'priority_pages'], 1.5],
    ['предел страниц — меньше нуля', ['limits', 'priority_pages'], -1],
    ['лишний предел', ['limits', 'deep'], 3],
    ['длина адреса — нет', ['limits', 'page_length'], undefined],
    ['запросы — число', ['limits', 'queries'], 100],
    ['длина запроса — строка', ['limits', 'queries', 'longest'], '500'],
    ['конкурентов — строка', ['limits', 'competitors', 'most'], '5'],
    ['право обхода — строка', ['crawl'], 'true'],
    ['право обхода — нет', ['crawl'], undefined],
    ['лишнее поле ответа', ['role'], 'admin'],
  ])('%s — не тот вид', (_name, path, value) => {
    expect(isAuditForm(changed(path, value))).toBe(false);
  });

  it('не объект, список и функция с полями образца — не тот вид', () => {
    expect(isAuditForm(null)).toBe(false);
    expect(isAuditForm([FORM])).toBe(false);
    expect(isAuditForm('form')).toBe(false);
    expect(isAuditForm(Object.assign(() => undefined, FORM))).toBe(false);
  });
});

describe('чтение формы', () => {
  it('`GET /api/audit-form` — ответ того вида как есть', async () => {
    answer('GET', '/api/audit-form', json(200, FORM));
    await expect(getAuditForm()).resolves.toEqual(FORM);
    expect(requests().map((r) => [r.method, r.path])).toEqual([['GET', '/api/audit-form']]);
  });

  it('ответ не того вида — ошибка клиента «не сервис»', async () => {
    answer('GET', '/api/audit-form', json(200, changed(['crawl'], 'да')));
    const error: unknown = await getAuditForm().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).kind).toBe('not-service');
  });
});

describe('создание аудита', () => {
  const BODY = '{"domain":"site.example.test","queries":["один","два"],"set_id":4}';

  it('A1408, A1412: `POST /api/audits` — тело побайтно, ключ в `Idempotency-Key`; 201 — карточка', async () => {
    answer('POST', '/api/audits', json(201, C31));
    await expect(createAudit(BODY, 'k1')).resolves.toEqual(C31);
    const [sent] = requests();
    expect([sent?.method, sent?.path, sent?.init.body]).toEqual(['POST', '/api/audits', BODY]);
    expect(sent?.headers.get('idempotency-key')).toBe('k1');
  });

  it('A1417: 200 вместо 201 и карточка не того вида — «ответил не сервис»', async () => {
    answer('POST', '/api/audits', json(200, C31));
    const twoHundred: unknown = await createAudit(BODY, 'k1').catch((e: unknown) => e);
    answer('POST', '/api/audits', json(201, { id: 31 }));
    const shape: unknown = await createAudit(BODY, 'k1').catch((e: unknown) => e);
    expect([twoHundred, shape].map((e) => (e as ApiError).kind)).toEqual([
      'not-service',
      'not-service',
    ]);
  });
});
