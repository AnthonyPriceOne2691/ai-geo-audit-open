// @vitest-environment node
// F21–F23, F25–F29, F48, A691–A695, A808: клиент API на подменном `fetch` тестового сервера —
// путь, заголовки и режимы запроса, пропуск и тело; отказы по коду и по признаку, срок 429 и
// отказа с повтором; обрыв, молчание и отмена; ответ не сервиса; ряд 3xx. Пропуск — в подменном
// хранилище (`memoryStorage`).
import { afterEach, describe, expect, it, onTestFinished, vi } from 'vitest';

import { reply, sample } from '../test/contract';
import { answer, json, requests } from '../test/server';
import { KEY, ME_A, memoryStorage, S, S2 } from '../test/session';
import { words } from '../words';

import { ApiError, getJson, onSession, postJson, TIMEOUT_MS } from './client';
import { getHealth } from './health';

const anyBody = (body: unknown): body is unknown => body !== undefined;

/** Ошибка клиента из промиса — для сверки видом, кодом и текстом. */
async function failure(promise: Promise<unknown>): Promise<ApiError> {
  const error: unknown = await promise.then(
    () => undefined,
    (e: unknown) => e,
  );
  if (!(error instanceof ApiError)) throw new Error(`ждали ApiError, пришло: ${String(error)}`);
  return error;
}

const stream = (start: (c: ReadableStreamDefaultController<Uint8Array>) => void) => () =>
  new Response(new ReadableStream<Uint8Array>({ start }), {
    status: 200,
    headers: { 'content-type': 'application/json' },
  });

const silence = (): Promise<Response> => new Promise<Response>(() => undefined);

// Знаки, которые разбор URL меняет молча: табуляцию и переводы строк выкидывает, NUL и пробел по
// краям срезает, DEL кодирует. В исходнике — кодами: сырой знак в строке теста не виден глазу.
const TAB = String.fromCharCode(9);
const LF = String.fromCharCode(10);
const CR = String.fromCharCode(13);
const NUL = String.fromCharCode(0);
const DEL = String.fromCharCode(127);

/** Пароль входа — именем, а не строкой за словом `password`: такую строку ловит сканер секретов. */
const P = 'сосна-река-гора-ветер';
const LOGIN = { email: 'a@example.test', password: P };

/** Пропуск `S` в подменном хранилище: в среде node `localStorage` нет или он бросает (T0 6). */
function stubbed(): Storage {
  const storage = memoryStorage(S);
  vi.stubGlobal('localStorage', storage);
  return storage;
}

// Подмену хранилища ставят только тесты с пропуском, снимает — уборка самого файла.
afterEach(() => {
  vi.unstubAllGlobals();
});

describe('F21: путь и запрос', () => {
  it('F21, A691: GET без Authorization и пропуска, no-store, same-origin, manual, путь от корня', async () => {
    answer('GET', '/api/health', json(200, { status: 'ok' }));
    await getHealth();
    const seen = requests();
    expect(seen.map((r) => [r.method, r.path])).toEqual([['GET', '/api/health']]);
    expect(seen[0]?.headers.has('authorization')).toBe(false);
    expect(seen[0]?.headers.has('x-access-token')).toBe(false);
    expect(seen[0]?.headers.get('accept')).toBe('application/json');
    expect([seen[0]?.init.cache, seen[0]?.init.credentials, seen[0]?.init.redirect]).toEqual([
      'no-store',
      'same-origin',
      'manual',
    ]);
  });

  it.each([
    '//узел/x',
    'https://other.example/api/x',
    'api/health',
    '/health',
    '/api/../x',
    '/api/./x',
    '/api/%2e%2e/x',
    '/api/.%2e/x',
    '/api/%2E%2e/health',
    '/api/a\\b',
    '/api/..\\x',
  ])('F21: путь %s — отказ до запроса', async (path) => {
    answer('GET', path, json(200, { status: 'ok' }));
    const error = await failure(getJson(path, anyBody));
    expect([error.name, error.kind, error.message]).toEqual(['ApiError', 'path', words.api.path]);
    expect(requests()).toHaveLength(0);
  });

  it.each([
    ['табуляция между точками', `/api/.${TAB}./x`],
    ['перевод строки между точками', `/api/.${LF}./health`],
    ['возврат каретки вокруг точек', `/api/${CR}..${CR}/x`],
    ['табуляция между %2e', `/api/%2e${TAB}%2e/x`],
    ['пробел за «..» в конце', '/api/.. '],
    ['NUL за «..» в конце', `/api/..${NUL}`],
    ['DEL в пути', `/api/x${DEL}`],
    ['табуляция в строке запроса', `/api/x?q=a${TAB}b`],
    ['NUL в строке запроса', `/api/x?q=a${NUL}b`],
    ['DEL в строке запроса', `/api/x?q=a${DEL}b`],
    ['пробел внутри пути — разбор его кодирует', '/api/a b'],
  ])('F21: %s — разбор меняет путь, отказ до запроса', async (_, path) => {
    answer('GET', path, json(200, { status: 'ok' }));
    const error = await failure(getJson(path, anyBody));
    expect([error.kind, error.message]).toEqual(['path', words.api.path]);
    expect(requests()).toHaveLength(0);
  });

  it.each(['/api/..c', '/api/d..', '/api/x?next=../y', '/api/x#../y', '/api/a%20b'])(
    'F21: путь %s — шагов «.» и «..» в нём нет, запрос уходит',
    async (path) => {
      answer('GET', path, json(200, { status: 'ok' }));
      await getJson(path, anyBody);
      expect(requests().map((r) => r.path)).toEqual([path]);
    },
  );
});

describe('A691–A693: пропуск — заголовком и из хранилища на каждый запрос', () => {
  it('A691, A692: S лежит — X-Access-Token: t1; другая вкладка положила S2 — следующий запрос с t2', async () => {
    const storage = stubbed();
    answer('GET', '/api/health', json(200, { status: 'ok' }));
    await getHealth();
    storage.setItem(KEY, JSON.stringify(S2));
    await getHealth();
    expect(requests().map((r) => r.headers.get('x-access-token'))).toEqual(['t1', 't2']);
  });

  it.each(['/apix', 'https://x/api/health'])('A691: при S путь %s — отказ path', async (path) => {
    stubbed();
    answer('GET', path, json(200, { status: 'ok' }));
    expect((await failure(getJson(path, anyBody))).kind).toBe('path');
    expect(requests()).toHaveLength(0);
  });

  it.each([
    ['в хранилище t1 — ключ снят', undefined, null],
    ['в хранилище уже S2 другой вкладки — S2 цел', S2, JSON.stringify(S2)],
  ])('A693: 403 signed-out на t1, %s; событие одно', async (_, other, left) => {
    const storage = stubbed();
    const events: string[] = [];
    onTestFinished(onSession((event) => events.push(event)));
    answer('GET', '/api/health', () => {
      if (other) storage.setItem(KEY, JSON.stringify(other));
      return reply(sample('signed-out'))();
    });
    expect((await failure(getHealth())).kind).toBe('signed-out');
    const sent = requests()[0]?.headers.get('x-access-token');
    expect([sent, storage.getItem(KEY), events]).toEqual(['t1', left, ['ended']]);
  });

  // Сверх спеки: снятие подписки `onSession` строкой спеки не судится — тест закрывает выжившую
  // порчу Stryker среза 1 («снятие ничего не делает»).
  it('сверх спеки: снятая подписка события не получает, оставленная — получает', async () => {
    stubbed();
    const removed: string[] = [];
    const kept: string[] = [];
    onSession((event) => removed.push(event))();
    onTestFinished(onSession((event) => kept.push(event)));
    answer('GET', '/api/health', reply(sample('signed-out')));
    expect((await failure(getHealth())).kind).toBe('signed-out');
    expect([removed, kept]).toEqual([[], ['ended']]);
  });
});

describe('A694: запрос с телом — пределы и проверки те же, что у getJson', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('A694: POST, Content-Type: application/json, тело — JSON', async () => {
    answer('POST', '/api/auth/login', json(200, { pass: S, me: ME_A }));
    await expect(postJson('/api/auth/login', LOGIN, anyBody)).resolves.toEqual({
      pass: S,
      me: ME_A,
    });
    const [seen] = requests();
    expect([seen?.method, seen?.headers.get('content-type')]).toEqual(['POST', 'application/json']);
    expect(seen?.init.body).toBe(JSON.stringify(LOGIN));
  });

  it.each([
    ['ответ 302 — redirect', '/api/auth/login', 'redirect'],
    ['путь мимо /api/ — отказ path до запроса', '/apix', 'path'],
  ])('A694: %s', async (_, path, kind) => {
    answer('POST', path, () => new Response(null, { status: 302 }));
    expect((await failure(postJson(path, LOGIN, anyBody))).kind).toBe(kind);
  });

  it('A694: ответ ждёт 15 с — timeout; на 14 999 мс запрос жив', { timeout: 1000 }, async () => {
    vi.useFakeTimers();
    answer('POST', '/api/auth/login', silence);
    const pending = failure(postJson('/api/auth/login', LOGIN, anyBody));
    await vi.advanceTimersByTimeAsync(14_999);
    expect(requests()[0]?.init.signal?.aborted).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    // Снят ли запрос — утверждением: без предела ожидание ниже висело бы до срока теста.
    expect(requests()[0]?.init.signal?.aborted).toBe(true);
    expect((await pending).kind).toBe('timeout');
  });
});

describe('F22, F23: пароль прокси, «входа нет» и отказ', () => {
  it.each([
    ['с вызовом Basic', { 'www-authenticate': 'Basic realm="audit"' }],
    ['без вызова', {}],
  ])('F22: 401 %s — пароль сервера', async (_, headers: Record<string, string>) => {
    answer('GET', '/api/health', () => new Response('', { status: 401, headers }));
    const error = await failure(getHealth());
    expect([error.kind, error.message, error.status]).toEqual([
      'proxy-password',
      words.api.proxyPassword,
      401,
    ]);
  });

  it.each([
    ['signed-out с другим текстом', 'signed-out', 'Сессия закончилась', 'signed-out'],
    ['без признака', null, 'Нет доступа', 'refused'],
    ['незнакомый признак', 'quota', 'Предел исчерпан', 'refused'],
    [
      'другой признак с текстом «входа нет»',
      'permission',
      'Нужен вход — войдите заново',
      'refused',
    ],
  ])('F23: 403, %s — разбор по признаку, текст сервера', async (_, marker, detail, kind) => {
    const headers: Record<string, string> = marker ? { 'x-access-refusal': marker } : {};
    answer('GET', '/api/health', json(403, { detail, kind: 'forbidden', retry: false }, headers));
    const error = await failure(getHealth());
    expect([error.kind, error.message, error.refusal, error.status]).toEqual([
      kind,
      detail,
      marker,
      403,
    ]);
  });
});

describe('F23 [договор]: отказы доступа из файла образцов', () => {
  it.each(['permission', 'change-password'])(
    'F23, A659: образец %s — «отказ» с текстом сервера и признаком в поле ошибки',
    async (id) => {
      const refusal = sample(id);
      answer('GET', '/api/health', reply(refusal));
      const error = await failure(getHealth());
      expect([error.kind, error.message, error.refusal, error.status]).toEqual([
        'refused',
        refusal.body.detail,
        id,
        403,
      ]);
    },
  );
});

describe('A1200, A1218 [договор]: причины отказа и пауза до повтора', () => {
  it('A1200: образец rejected — причины по порядку в поле ошибки', async () => {
    const rejected = sample('rejected');
    answer('GET', '/api/health', reply(rejected));
    const error = await failure(getHealth());
    expect([error.kind, error.message, error.serverKind, error.reasons, error.retryAfter]).toEqual([
      'server',
      rejected.body.detail,
      'rejected',
      rejected.body.reasons,
      null,
    ]);
  });

  it('A1200: причины чужой формы — пустой список, текст отказа — сервера', async () => {
    const body = { detail: 'Не принято', kind: 'rejected', retry: false, reasons: 'одна' };
    answer('GET', '/api/health', json(400, body));
    const error = await failure(getHealth());
    expect([error.message, error.reasons]).toEqual(['Не принято', []]);
  });

  it('A1218: образец too-many-changes — секунды из Retry-After', async () => {
    answer('GET', '/api/health', reply(sample('too-many-changes')));
    const error = await failure(getHealth());
    expect([error.kind, error.status, error.retry, error.retryAfter, error.reasons]).toEqual([
      'server',
      429,
      true,
      1800,
      [],
    ]);
  });

  it.each([
    ['не число', 'скоро'],
    ['ноль', '0'],
    ['дробь', '1.5'],
    ['нет заголовка', null],
  ])('A1218: Retry-After — %s: паузы нет', async (_, value) => {
    const headers: Record<string, string> = value === null ? {} : { 'retry-after': value };
    const body = { detail: 'Слишком много', kind: 'too-many-changes', retry: true };
    answer('GET', '/api/health', json(429, body, headers));
    const error = await failure(getHealth());
    expect(error.retryAfter).toBeNull();
  });

  it('сверх спеки: отказ без повтора с Retry-After — срока нет', async () => {
    const body = { detail: 'Уже изменено', kind: 'conflict', retry: false };
    answer('GET', '/api/health', json(409, body, { 'retry-after': '60' }));
    expect((await failure(getHealth())).retryAfter).toBeNull();
  });
});

const PAGE = '<html><body><h1>Bad Gateway</h1><hr>nginx/1.24.0 на host-7</body></html>';
const FORMLESS: [string, () => Response][] = [
  ['страница прокси', () => new Response(PAGE, { headers: { 'content-type': 'text/html' } })],
  ['пустое тело', () => new Response('')],
  ['JSON не по форме', json(200, { error: 'Bad Gateway', host: 'host-7' })],
];
const CODES: [number, (code: number) => string][] = [
  [413, words.api.tooLarge],
  [429, words.api.tooMany],
  [502, words.api.down],
  [503, words.api.down],
  [504, words.api.down],
  [500, words.api.failed],
  [501, words.api.failed],
  [505, words.api.failed],
  [418, words.api.unexpected],
];
const FORMLESS_ROWS = CODES.flatMap(([code, text]) =>
  FORMLESS.map(([name, make]) => [code, name, make, text(code)] as const),
);

describe('F25: отказ без формы — слова по коду', () => {
  it.each(FORMLESS_ROWS)('F25: %i, %s — слова по коду', async (code, _, make, text) => {
    answer('GET', '/api/health', async () => {
      const base = make();
      return new Response(await base.text(), { status: code, headers: base.headers });
    });
    const error = await failure(getHealth());
    expect([error.kind, error.status, error.message]).toEqual(['server', code, text]);
    expect(error.message).not.toMatch(/nginx|host-7|Bad Gateway/);
  });

  const ALMOST: [string, unknown][] = [
    ['null', null],
    ['без detail', { kind: 'internal', retry: false }],
    ['без kind', { detail: 'Сбой', retry: false }],
    ['без retry', { detail: 'Сбой', kind: 'internal' }],
    ['retry строкой', { detail: 'Сбой', kind: 'internal', retry: 'false' }],
  ];

  it.each(ALMOST)('F25: 500, тело почти по форме — %s — слова по коду', async (_, body) => {
    answer('GET', '/api/health', json(500, body));
    const error = await failure(getHealth());
    expect([error.kind, error.status, error.message]).toEqual([
      'server',
      500,
      words.api.failed(500),
    ]);
  });
});

// Форма отказа входа — по договору Ч1.9, как у образца `too-many-attempts`; слова здесь короче.
const TOO_MANY = { detail: 'Слишком много попыток', kind: 'too-many-attempts', retry: true };

describe('A695: срок 429 — из Retry-After', () => {
  it.each([
    ['37', 37],
    ['1', 1],
    ['3600', 3600],
    [null, null],
    ['soon', null],
    ['37.5', null],
    ['0', null],
    ['3601', null],
    ['99999', null],
  ] as const)('A695: 429 с формой, Retry-After %s — срок %s', async (header, seconds) => {
    const headers = header === null ? {} : { 'retry-after': header };
    answer('GET', '/api/health', json(429, TOO_MANY, headers));
    expect((await failure(getHealth())).retryAfter).toBe(seconds);
  });

  it('A695: 429 прокси — страница с Retry-After: 37 — слова по коду, срока и serverKind нет', async () => {
    const headers = { 'content-type': 'text/html', 'retry-after': '37' };
    answer('GET', '/api/health', () => new Response(PAGE, { status: 429, headers }));
    const error = await failure(getHealth());
    expect(error.message).toBe('Слишком много запросов (ответ 429) — подождите минуту и повторите');
    expect([error.kind, error.serverKind, error.retryAfter]).toEqual(['server', null, null]);
  });
});

// Причины `rejected` — по форме договора Ч2.3: по порядку, поле и текст как есть; хоть одна не по
// форме — причин нет, отказ тот же (A1657).
const REJECTED = sample('rejected').body;
const reasons = (list: unknown) => json(400, { ...REJECTED, reasons: list });

describe('A1657: причины отказа списком', () => {
  it('A1657: 400 rejected — причины по порядку сервиса, поле и текст как есть', async () => {
    const list = [
      { field: null, text: 'Причина первая' },
      { field: 'name', text: 'Причина <b>вторая</b>' },
    ];
    answer('GET', '/api/health', reasons(list));
    const error = await failure(getHealth());
    expect(error.reasons).toEqual(list);
    expect([error.serverKind, error.message]).toEqual(['rejected', REJECTED.detail]);
  });

  it.each([
    ['элемент без текста', [{ field: null }]],
    ['текст не строка', [{ field: null, text: 1 }]],
    ['поле не названо', [{ text: 'Причина' }]],
    ['поле числом', [{ field: 1, text: 'Причина' }]],
    ['элемент — null', [null]],
    ['одна годная, одна нет', [{ field: null, text: 'Причина' }, { field: null }]],
  ])('A1657: %s — причин нет, отказ тот же', async (_, list) => {
    answer('GET', '/api/health', reasons(list));
    const error = await failure(getHealth());
    expect(error.reasons).toEqual([]);
    expect([error.serverKind, error.message]).toEqual(['rejected', REJECTED.detail]);
  });

  it('A1657: сбой без ответа — причин нет', () => {
    expect(new ApiError('no-response', 'нет').reasons).toEqual([]);
  });
});

const BUSY = sample('busy').body;
const HTTP_DATE = 'Thu, 10 Dec 2026 16:21:00 GMT';

describe('A808: срок у отказа с повтором — из Retry-After', () => {
  it.each([
    ['20', 20],
    ['1', 1],
    ['3600', 3600],
    ['0', null],
    ['3601', null],
    ['soon', null],
    [HTTP_DATE, null],
  ] as const)('A808: 503 busy, Retry-After %s — срок %s', async (header, seconds) => {
    answer('GET', '/api/health', json(503, BUSY, { 'retry-after': header }));
    expect((await failure(getHealth())).retryAfter).toBe(seconds);
  });

  it('409 in-progress с повтором, Retry-After: 5 — срок 5', async () => {
    const body = { detail: 'Аудит уже в работе', kind: 'in-progress', retry: true };
    answer('GET', '/api/health', json(409, body, { 'retry-after': '5' }));
    expect((await failure(getHealth())).retryAfter).toBe(5);
  });

  it('503 busy без заголовка — срока нет', async () => {
    answer('GET', '/api/health', json(503, BUSY));
    expect((await failure(getHealth())).retryAfter).toBeNull();
  });

  it('отказ без повтора с Retry-After: 30 — срока нет', async () => {
    const body = sample('invalid').body;
    answer('GET', '/api/health', json(422, body, { 'retry-after': '30' }));
    const error = await failure(getHealth());
    expect([error.retry, error.retryAfter]).toEqual([false, null]);
  });
});

describe('F26–F28: обрыв, молчание, отмена', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('F26: сеть отклоняет запрос — ответа нет, кода нет', async () => {
    answer('GET', '/api/health', () => {
      throw new TypeError('Failed to fetch');
    });
    const error = await failure(getHealth());
    expect([error.kind, error.message, error.status]).toEqual([
      'no-response',
      words.api.noResponse,
      null,
    ]);
  });

  it('F26: связь рвётся посреди тела — ответа нет', async () => {
    answer(
      'GET',
      '/api/health',
      stream((c) => {
        c.enqueue(new TextEncoder().encode('{"sta'));
        c.error(new TypeError('terminated'));
      }),
    );
    const error = await failure(getHealth());
    expect([error.kind, error.message]).toEqual(['no-response', words.api.noResponse]);
  });

  it('F27: предел по умолчанию — 15 с, одной константой', () => {
    expect(TIMEOUT_MS).toBe(15_000);
  });

  it('F27: сервер молчит — «не ответил за 15 с», запрос оборван', { timeout: 1000 }, async () => {
    vi.useFakeTimers();
    answer('GET', '/api/health', silence);
    const pending = failure(getHealth());
    await vi.advanceTimersByTimeAsync(TIMEOUT_MS);
    const error = await pending;
    expect([error.kind, error.message]).toEqual(['timeout', words.api.timeout(15)]);
    expect(requests()[0]?.init.signal?.aborted).toBe(true);
  });

  it('F27: заголовки пришли, тело замолчало — «не ответил»', { timeout: 1000 }, async () => {
    vi.useFakeTimers();
    answer(
      'GET',
      '/api/health',
      stream((c) => c.enqueue(new TextEncoder().encode('{"sta'))),
    );
    const pending = failure(getHealth());
    await vi.advanceTimersByTimeAsync(TIMEOUT_MS);
    expect((await pending).kind).toBe('timeout');
  });

  it(
    'F27: свой сигнал вызова предела не снимает; число — из предела',
    { timeout: 1000 },
    async () => {
      vi.useFakeTimers();
      answer('GET', '/api/health', silence);
      const own = new AbortController();
      const pending = failure(
        getJson('/api/health', anyBody, { signal: own.signal, timeoutMs: 5000 }),
      );
      await vi.advanceTimersByTimeAsync(5000);
      const error = await pending;
      expect([error.kind, error.message]).toEqual(['timeout', words.api.timeout(5)]);
    },
  );

  it('F28: отмена вызывающего — AbortError как есть, не обрыв и не предел', async () => {
    answer('GET', '/api/health', silence);
    const own = new AbortController();
    const pending = getHealth({ signal: own.signal }).then(
      () => undefined,
      (e: unknown) => e,
    );
    own.abort();
    const error = await pending;
    expect(error).not.toBeInstanceOf(ApiError);
    expect((error as Error).name).toBe('AbortError');
  });
});

describe('F27, F28: отмена до вызова и уборка после ответа', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('F28: отменён до вызова — запроса нет, отмена как есть', async () => {
    answer('GET', '/api/health', json(200, { status: 'ok' }));
    const own = new AbortController();
    own.abort();
    const error: unknown = await getHealth({ signal: own.signal }).then(
      () => undefined,
      (e: unknown) => e,
    );
    expect(error).toBe(own.signal.reason);
    expect(requests()).toHaveLength(0);
  });

  it('F27: ответ пришёл — предел снят, таймеров не осталось', async () => {
    vi.useFakeTimers();
    answer('GET', '/api/health', json(200, { status: 'ok' }));
    await getHealth();
    expect(vi.getTimerCount()).toBe(0);
  });

  it('F28: ответ пришёл — поздняя отмена вызывающего запрос не трогает', async () => {
    answer('GET', '/api/health', json(200, { status: 'ok' }));
    const own = new AbortController();
    await getHealth({ signal: own.signal });
    own.abort();
    expect(requests()[0]?.init.signal?.aborted).toBe(false);
  });
});

describe('F29: ответил не сервис', () => {
  it.each([
    [
      'HTML с кодом 200',
      () =>
        new Response('<!doctype html><title>Vite</title>', {
          headers: { 'content-type': 'text/html' },
        }),
    ],
    [
      'JSON с типом text/plain',
      () => new Response('{"status":"ok"}', { headers: { 'content-type': 'text/plain' } }),
    ],
    [
      'application/json, который не разбирается',
      () => new Response('{"status":', { headers: { 'content-type': 'application/json' } }),
    ],
    ['application/json другого вида', json(200, { ok: true })],
    ['application/json null', json(200, null)],
  ])('F29: %s — «ответил не сервис»', async (_, reply: () => Response) => {
    answer('GET', '/api/health', reply);
    const error = await failure(getHealth());
    expect([error.kind, error.message, error.status]).toEqual([
      'not-service',
      words.api.notService,
      200,
    ]);
  });

  it.each([
    [
      'HTML с кодом 200',
      () => new Response('<!doctype html>', { headers: { 'content-type': 'text/html' } }),
    ],
    [
      'application/json, который не разбирается',
      () => new Response('{"status":', { headers: { 'content-type': 'application/json' } }),
    ],
  ])('F29: %s, вид берёт всё — «ответил не сервис»', async (_, reply: () => Response) => {
    answer('GET', '/api/x', reply);
    const error = await failure(getJson('/api/x', (_body: unknown): _body is unknown => true));
    expect(error.kind).toBe('not-service');
  });

  it('F29: проверка вида бросила на чужом теле — «ответил не сервис», не обрыв связи', async () => {
    answer('GET', '/api/x', json(200, { status: 'ok' }));
    const hasItems = (body: unknown): body is { items: unknown[] } =>
      (body as { items: unknown[] }).items.length > 0;
    const error = await failure(getJson('/api/x', hasItems));
    expect([error.kind, error.message, error.status]).toEqual([
      'not-service',
      words.api.notService,
      200,
    ]);
  });

  it.each(['application/json; charset=utf-8', 'Application/JSON ; charset=UTF-8'])(
    'F29: тип %s, разбор и вид сошлись — здоровье отвечает',
    async (type) => {
      answer('GET', '/api/health', json(200, { status: 'ok' }, { 'content-type': type }));
      await expect(getHealth()).resolves.toEqual({ status: 'ok' });
    },
  );
});

describe('F48: перенаправление — весь ряд 3xx и только он', () => {
  it.each([
    [300, 'redirect', words.api.redirect],
    [399, 'redirect', words.api.redirect],
    [400, 'server', words.api.unexpected(400)],
  ])('F48: ответ %i — вид %s', async (code, kind, text) => {
    answer('GET', '/api/health', () => new Response(null, { status: code }));
    const error = await failure(getHealth());
    expect([error.kind, error.status, error.message]).toEqual([kind, code, text]);
  });
});

describe('A1408, A1410, A1415: ключ запроса и поля отказа создания', () => {
  const PATH = '/api/audits';
  const refused = (status: number, kind: string, extra: Record<string, unknown>) =>
    json(status, { detail: 'Аудит не создан', kind, retry: false, ...extra });

  it('A1408: ключ в опциях — заголовок Idempotency-Key; без ключа заголовка нет', async () => {
    answer('POST', PATH, json(201, { id: 1 }));
    await postJson(PATH, {}, anyBody, { key: 'k1' });
    await postJson(PATH, {}, anyBody);
    expect(requests().map((r) => r.headers.get('idempotency-key'))).toEqual(['k1', null]);
  });

  it('A1410: причины audit-refused — как пришли, по порядку; field — имя поля или null', async () => {
    const reasons = [
      { field: 'domain', text: 'домен — без схемы' },
      { field: null, text: '<b>общее</b>' },
    ];
    answer('POST', PATH, refused(400, 'audit-refused', { reasons }));
    expect((await failure(postJson(PATH, {}, anyBody))).reasons).toEqual(reasons);
  });

  it.each<[string, unknown]>([
    ['причина без текста', [{ field: 'domain' }]],
    ['field — не строка и не null', [{ field: 3, text: 'т' }]],
    ['причина — не объект', ['т']],
  ])('A1410: reasons — %s: причин нет', async (_, reasons) => {
    answer('POST', PATH, refused(400, 'audit-refused', { reasons }));
    expect((await failure(postJson(PATH, {}, anyBody))).reasons).toEqual([]);
  });

  it('отказ без audit и отказ без формы — номера нет', async () => {
    answer('POST', PATH, refused(422, 'invalid', {}));
    const error = await failure(postJson(PATH, {}, anyBody));
    answer('POST', PATH, () => new Response('<h1>502</h1>', { status: 502 }));
    const proxy = await failure(postJson(PATH, {}, anyBody));
    expect([error.auditId, proxy.auditId]).toEqual([null, null]);
  });

  it.each<[unknown, number | null]>([
    [17, 17],
    [1, 1],
    [2 ** 53, null],
    [0, null],
    [1.5, null],
    ['17', null],
  ])('A1415: same-audit, audit.id %s — номер %s', async (id, expected) => {
    answer('POST', PATH, refused(409, 'same-audit', { audit: { id, domain: 'example.test' } }));
    expect((await failure(postJson(PATH, {}, anyBody))).auditId).toBe(expected);
  });

  it('A1415: audit без id, audit не объект — номера нет', async () => {
    answer('POST', PATH, refused(409, 'same-audit', { audit: { domain: 'example.test' } }));
    const without = await failure(postJson(PATH, {}, anyBody));
    answer('POST', PATH, refused(409, 'same-audit', { audit: 17 }));
    const scalar = await failure(postJson(PATH, {}, anyBody));
    expect([without.auditId, scalar.auditId]).toEqual([null, null]);
  });

  it('A1417: код удачи в опциях — 201 как есть; 200 того же тела — «ответил не сервис» с кодом', async () => {
    answer('POST', PATH, json(201, { id: 1 }));
    expect(await postJson(PATH, {}, anyBody, { expect: 201 })).toEqual({ id: 1 });
    answer('POST', PATH, json(200, { id: 1 }));
    const error = await failure(postJson(PATH, {}, anyBody, { expect: 201 }));
    expect([error.kind, error.status, error.message]).toEqual([
      'not-service',
      200,
      words.api.notService,
    ]);
  });

  it('без кода удачи в опциях — любой 2xx того вида', async () => {
    answer('POST', PATH, json(200, { id: 1 }));
    expect(await postJson(PATH, {}, anyBody)).toEqual({ id: 1 });
  });
});
