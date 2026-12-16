// @vitest-environment node
// Логика формы создания аудита (Ч3.11б, К2, К3, К4, К6, К8): тело запроса по порядку полей сервера,
// чистка полей со строками, счётчики, имя пары и суд об исходе запроса.
import { afterEach, describe, expect, it, vi } from 'vitest';

import { ApiError } from '../api/client';

import {
  body,
  count,
  EMPTY_DRAFT,
  KEYS,
  lines,
  pairName,
  rewrite,
  settled,
  type Draft,
} from './form';

const FILLED: Draft = {
  domain: 'приклад.example',
  priority_pages: 'https://приклад.example/a\n\nhttps://приклад.example/b',
  queries: 'один\n  \t\nдва',
  competitors: '',
  locale: { country: 'DE', language: 'de' },
  mode: 'economy',
  page_limit: 500,
  ignore_robots: true,
  sc_sitemap_submitted: true,
  sc_video_indexed: false,
  logs_ai_bots: 'blocked',
  set_id: 4,
};

const CRAWL = { crawl: true, page_limit: 200 };
const NO_CRAWL = { crawl: false, page_limit: 200 };

describe('поля со строками: пустые строки форма убирает', () => {
  it('A1407: строки по порядку, без пустой и без строки из пробелов и табуляции', () => {
    expect(lines('один\n\n  \t\nдва')).toEqual(['один', 'два']);
  });

  it('строки делят и \\r\\n, и \\r; пробелы внутри и по краям непустой строки — как есть', () => {
    expect(lines(' один \r\nдва\rтри')).toEqual([' один ', 'два', 'три']);
  });

  it('строка из неразрывного пробела — тоже пустая; пустое поле — пустой список', () => {
    expect(lines(' \nодин')).toEqual(['один']);
    expect(lines('')).toEqual([]);
  });

  it('A1407: поле переписано строками без пустых: номер в причине сервера — номер строки поля', () => {
    expect(rewrite('один\n\n  \t\nдва\n')).toBe('один\nдва');
  });
});

describe('тело запроса создания', () => {
  it('A1408: при праве на обход — ровно поля ввода по порядку сервера и `set_id`', () => {
    expect(Object.keys(body(FILLED, CRAWL))).toEqual([...KEYS, 'set_id']);
  });

  it('A1408: значения: списки без пустых строк, коды пары, режим, отметки, набор', () => {
    expect(body(FILLED, CRAWL)).toEqual({
      domain: 'приклад.example',
      priority_pages: ['https://приклад.example/a', 'https://приклад.example/b'],
      queries: ['один', 'два'],
      competitors: [],
      language: 'de',
      country: 'DE',
      mode: 'economy',
      page_limit: 500,
      ignore_robots: true,
      sc_sitemap_submitted: true,
      sc_video_indexed: false,
      logs_ai_bots: 'blocked',
      set_id: 4,
    });
  });

  it('A1408: без права на обход — без `page_limit` и `ignore_robots`, их ставит сервер', () => {
    const sent = body(FILLED, NO_CRAWL);
    expect(Object.keys(sent)).toEqual([
      ...KEYS.filter((key) => key !== 'page_limit' && key !== 'ignore_robots'),
      'set_id',
    ]);
    expect(sent).not.toHaveProperty('page_limit');
    expect(sent).not.toHaveProperty('ignore_robots');
  });

  it('A1408: ничего не выбрано: режим, пара, набор и отметки — `null`, предел — умолчание формы', () => {
    expect(body(EMPTY_DRAFT, CRAWL)).toEqual({
      domain: '',
      priority_pages: [],
      queries: [],
      competitors: [],
      language: null,
      country: null,
      mode: null,
      page_limit: 200,
      ignore_robots: false,
      sc_sitemap_submitted: null,
      sc_video_indexed: null,
      logs_ai_bots: null,
      set_id: null,
    });
  });
});

describe('счётчик поля со строками', () => {
  it('A1419: на пределе — не сверх; на одну больше — сверх; пустые строки не в счёт', () => {
    expect(count('a\nb\n\n', 2)).toEqual({ count: 2, most: 2, over: false });
    expect(count('a\nb\nc', 2)).toEqual({ count: 3, most: 2, over: true });
    expect(count('', 0)).toEqual({ count: 0, most: 0, over: false });
  });
});

describe('имя пары страны и языка', () => {
  it('A1406: по-русски — так, как назовёт `Intl.DisplayNames` браузера', () => {
    const region = new Intl.DisplayNames(['ru'], { type: 'region' }).of('DE');
    const language = new Intl.DisplayNames(['ru'], { type: 'language' }).of('de');
    expect(pairName({ country: 'DE', language: 'de' })).toBe(`${region} — ${language}`);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('A1406: браузер без `Intl.DisplayNames` — коды пары', () => {
    vi.stubGlobal('Intl', {});
    expect(pairName({ country: 'UA', language: 'uk' })).toBe('UA — uk');
  });

  it('имён не дали — коды пары', () => {
    expect(pairName({ country: 'UA', language: 'uk' }, null)).toBe('UA — uk');
  });

  it('имени у кода нет — код на его месте', () => {
    class Silent {
      of(): string | undefined {
        return undefined;
      }
    }
    expect(pairName({ country: 'GB', language: 'en' }, Silent)).toBe('GB — en');
  });
});

const server = (status: number, serverKind?: string): ApiError =>
  new ApiError('server', 'текст', serverKind === undefined ? { status } : { status, serverKind });

describe('исход запроса создания', () => {
  it.each<[string, ApiError]>([
    ['обрыв', new ApiError('no-response', 'нет ответа')],
    ['предел ожидания', new ApiError('timeout', 'нет ответа 15 с')],
    ['401 прокси', new ApiError('proxy-password', 'пароль', { status: 401 })],
    ['сбой `internal`', server(500, 'internal')],
    ['503 `busy`', server(503, 'busy')],
    ['429 `too-many-launches`', server(429, 'too-many-launches')],
    ['429 прокси без тела сервиса', server(429)],
    ['502 прокси', server(502, 'unavailable')],
    ['504 прокси', server(504, 'unavailable')],
  ])('A1412, A1413, A1416: %s — не известен: запомненное остаётся', (_name, error) => {
    expect(settled(error)).toBe(false);
  });

  it.each<[string, ApiError]>([
    ['400 `audit-refused`', server(400, 'audit-refused')],
    ['403 `signed-out`', new ApiError('signed-out', 'вход', { status: 403 })],
    ['403 `change-password`', new ApiError('refused', 'пароль', { status: 403 })],
    ['405', server(405, 'method-not-allowed')],
    ['409 `same-audit`', server(409, 'same-audit')],
    ['413', server(413, 'too-large')],
    ['422', server(422, 'invalid')],
    ['500 не по договору', server(500)],
    ['ответ не того вида', new ApiError('not-service', 'не сервис', { status: 200 })],
    ['перенаправление', new ApiError('redirect', 'перенаправление', { status: 302 })],
    ['код не известен', new ApiError('server', 'текст')],
  ])('A1410, A1417: %s — известен: запомненное снимается', (_name, error) => {
    expect(settled(error)).toBe(true);
  });
});
