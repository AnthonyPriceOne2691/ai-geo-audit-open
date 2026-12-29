// @vitest-environment node
// A800: договор списка `GET /api/audits` — образцы и годные случаи — данные; каждая порча — ошибка
// вида `not-service` со словами клиента; лишнее поле не мешает. Без номера — края сверх спеки
// (L225, L269), путь запроса из разобранных значений, пустой `current` образцов и отмена сигналом.
// A817 (Ч3.12б2): договор карточки `GET /api/audits/{id}` — образцы `C(s)` и годные — данные,
// порчи — `not-service`.
import { describe, expect, it } from 'vitest';

import { answerQueue, CARDS, CURRENT_PATH, EMPTY_CURRENT, L_cur, L_fin } from '../test/audits';
import { answer, json, requests } from '../test/server';
import { words } from '../words';

import {
  type AuditCard,
  type AuditList,
  cardPath,
  fetchAuditCard,
  fetchAuditList,
  isAuditCard,
  isAuditList,
} from './audits';

type Json = Record<string, unknown>;
type Case = [what: string, path: string, value: unknown];

const CURRENT = { view: 'current', page: 1, limit: 100 } as const;
const NOT_SERVICE = {
  name: 'ApiError',
  kind: 'not-service',
  message: words.api.notService,
  status: 200,
};

/** Шаг пути в образце: имя поля или `#N` — строка № N. */
function step(object: Json, name: string): Json {
  const next = name.startsWith('#')
    ? (object.items as Json[]).find((item) => `#${String(item.id)}` === name)
    : object[name];
  if (typeof next !== 'object' || next === null) throw new Error(`в образце нет «${name}»`);
  return next as Json;
}

/** Образец с одним полем по пути (`queue.limit`, `#21.status`); `undefined` — поля нет. */
function changed(path: string, value: unknown, base: object = L_cur): Json {
  const copy = structuredClone(base) as Json;
  const names = path.split('.');
  const last = names.pop() ?? '';
  names.reduce(step, copy)[last] = value;
  return copy;
}

/** Ответ сервиса на запрос экрана — и чтение списка клиентом. */
function read(body: unknown): Promise<AuditList> {
  answer('GET', CURRENT_PATH, json(200, body));
  return fetchAuditList(CURRENT, new AbortController().signal);
}

const VALID: readonly Case[] = [
  ['«в работе» со `stage` `null`', '#21.stage', null],
  ['`stage` с `title` `null`', '#21.stage', { name: 'render', title: null }],
  ['`progress` 0', '#21.progress', 0],
  ['`progress` 99', '#21.progress', 99],
  ['`progress` `null`', '#21.progress', null],
  ['`pause_reason` `limit`', '#9.pause_reason', 'limit'],
  ['`duration` с обоими полями `null`', '#21.duration', { fact: null, forecast: null }],
  ['`queue.limit` `null`', 'queue.limit', null],
  ['лишнее поле `extra`', '#21.extra', 'x'],
];

const BROKEN: readonly Case[] = [
  ['`status` "stopped"', '#21.status', 'stopped'],
  ['`mode` "fast"', '#21.mode', 'fast'],
  ['`progress` 101', '#21.progress', 101],
  ['`progress` −1', '#21.progress', -1],
  ['`progress` 2.5', '#21.progress', 2.5],
  ['`place` 0', '#17.place', 0],
  ['`id` 2^53', '#21.id', 2 ** 53],
  ['действие "delete"', '#21.actions', ['pause', 'delete']],
  ['`queue.limit` 0', 'queue.limit', 0],
  ['`queue.actions` ["delete-queue"]', 'queue.actions', ['delete-queue']],
  ['`queue.counts` без `review`', 'queue.counts.review', undefined],
  ['`queue.waiting_max_id` 0', 'queue.waiting_max_id', 0],
  ['`queue.user_pause` "yes"', 'queue.user_pause', 'yes'],
  ['`stage` без `title`', '#21.stage', { name: 'crawl' }],
  ['`duration` `null`', '#21.duration', null],
  ['`created_at` без `Z`', '#21.created_at', '2026-12-10T15:02:00'],
  ['`ready_at` без `Z`', '#21.ready_at', '2026-12-10T18:00:00'],
  ['`language` "RU"', '#21.language', 'RU'],
  ['`country` "ru"', '#21.country', 'ru'],
  ['`after_hang` "no"', '#17.after_hang', 'no'],
  ['`pause_reason` "auto"', '#9.pause_reason', 'auto'],
  ['`items` не список', 'items', {}],
];

// Сверх спеки (L225, L269): край, который строки A800 не держат, и виды значений, которые
// проверка формы ловит своей строкой.
const EDGE_VALID: readonly Case[] = [['`id` 2^53 − 1', '#21.id', 2 ** 53 - 1]];

const EDGE_BROKEN: readonly Case[] = [
  ['`domain` числом', '#21.domain', 21],
  ['`language` из трёх букв', '#21.language', 'rus'],
  ['`country` из трёх букв', '#21.country', 'RUS'],
  ['`language` списком', '#21.language', ['ru']],
  ['время с долями секунды', '#21.created_at', '2026-12-10T15:02:00.000Z'],
  ['время с лишним спереди', '#21.created_at', 'x2026-12-10T15:02:00Z'],
  ['время с лишним сзади', '#21.created_at', '2026-12-10T15:02:00Zx'],
  ['месяц 13', '#21.created_at', '2026-13-10T15:02:00Z'],
  ['30 февраля', '#21.created_at', '2026-02-30T15:02:00Z'],
];

describe('A800: образцы и годные случаи — данные', () => {
  it('A800: `L_cur` и `L_fin` — данные, в `L_fin` «готов» со 100 и без `finished_at`', async () => {
    expect([isAuditList(L_cur), isAuditList(L_fin)]).toEqual([true, true]);
    await expect(read(L_cur)).resolves.toEqual(L_cur);
  });

  it.each(VALID)('A800: годный случай — %s', async (_what, path, value) => {
    const list = changed(path, value);
    expect(isAuditList(list)).toBe(true);
    await expect(read(list)).resolves.toEqual(list);
  });
});

describe('A800: каждая порча — ответ не по договору', () => {
  it.each(BROKEN)('A800: порча — %s', async (_what, path, value) => {
    const list = changed(path, value);
    expect(isAuditList(list)).toBe(false);
    await expect(read(list)).rejects.toMatchObject(NOT_SERVICE);
  });
});

describe('Сверх спеки: края проверки формы', () => {
  it.each(EDGE_VALID)('край — данные: %s', (_what, path, value) => {
    expect(isAuditList(changed(path, value))).toBe(true);
  });

  it.each(EDGE_BROKEN)('не по договору: %s', (_what, path, value) => {
    expect(isAuditList(changed(path, value))).toBe(false);
  });
});

describe('Запрос списка', () => {
  it('вид, страница и размер — из разобранных значений; запрос один', async () => {
    const path = '/api/audits?view=finished&page=2&limit=20';
    answer('GET', path, json(200, L_fin));
    const query = { view: 'finished', page: 2, limit: 20 } as const;
    await expect(fetchAuditList(query, new AbortController().signal)).resolves.toEqual(L_fin);
    expect(requests().map((seen) => `${seen.method} ${seen.path}`)).toEqual([`GET ${path}`]);
  });

  it('пустой вид `current` образцов — данные, ответ на запрос экрана «Аудиты»', async () => {
    answerQueue();
    const list = fetchAuditList(CURRENT, new AbortController().signal);
    await expect(list).resolves.toEqual(EMPTY_CURRENT);
  });

  it('сигнал отменён до запроса — запроса нет, отмена как есть', async () => {
    const controller = new AbortController();
    controller.abort();
    const error: unknown = await fetchAuditList(CURRENT, controller.signal).then(
      () => undefined,
      (e: unknown) => e,
    );
    expect(error).toBe(controller.signal.reason);
    expect(requests()).toHaveLength(0);
  });
});

const CARD_PATH = '/api/audits/21';
const STATUSES = Object.keys(CARDS) as (keyof typeof CARDS)[];

/** Ответ сервиса на карточку № 21 — и чтение карточки клиентом. */
function readCard(body: unknown): Promise<AuditCard> {
  answer('GET', CARD_PATH, json(200, body));
  return fetchAuditCard(21, new AbortController().signal);
}

const CARD_VALID: readonly Case[] = [
  ['`launched_by` `null`', 'launched_by', null],
  ['`launched_by` с почтой', 'launched_by', { role: 'admin', email: 'boss@example.test' }],
  ['`email` `null`', 'launched_by', { role: 'user', email: null }],
  ['путь страницы в процентной форме', 'priority_pages', ['/%D1%86%D0%B5%D0%BD%D1%8B?from=main']],
];

const CARD_BROKEN: readonly Case[] = [
  ['нет состояния книги', 'file_state', undefined],
  ['неизвестное состояние книги', 'file_state', 'published'],
  ['состояние книги null', 'file_state', null],
  ['готовая книга до завершения', 'file_state', 'ready'],
  ['удержанная книга до завершения', 'file_state', 'withheld'],
  ['сборка на этапе обхода', 'file_state', 'building'],
  ['сводка до завершения', 'results', CARDS.done.results],
  ['пустая сводка до завершения', 'results', null],
  ['`set` без `version`', 'set.version', undefined],
  ['`logs_ai_bots` "maybe"', 'logs_ai_bots', 'maybe'],
  ['`sc_video_indexed` "yes"', 'sc_video_indexed', 'yes'],
  ['`launched_by` без `role`', 'launched_by.role', undefined],
  ['`launched_by.role` "owner"', 'launched_by.role', 'owner'],
  ['`duration.fact` −1', 'duration.fact', -1],
  ['`finished_at` без `Z`', 'finished_at', '2026-12-10T14:15:00'],
  ['`priority_pages` не список', 'priority_pages', '/'],
];

const RESULTS_BROKEN: readonly Case[] = [
  ['сборка после завершения', 'file_state', 'building'],
  ['нет сводки', 'results', undefined],
  ['сводка null', 'results', null],
  ['сводка списком', 'results', []],
  ['редакция 0', 'results.edition', 0],
  ['редакция дробью', 'results.edition', 1.5],
  ['нет оценки', 'results.score', undefined],
  ['оценка строкой', 'results.score', '73'],
  ['оценка меньше нуля', 'results.score', -1],
  ['оценка больше ста', 'results.score', 101],
  ['оценка дробью', 'results.score', 3.5],
  ['отрицательное число проверенных', 'results.checked', -1],
  ['проверенных больше общего числа', 'results.checked', 6],
  ['небезопасное целое', 'results.total', 2 ** 53],
  ['нет общего числа', 'results.total', undefined],
  ['счётчики списком', 'results.counts', []],
  ['нет счётчика', 'results.counts.no_data', undefined],
  ['лишний статус в счётчиках', 'results.counts.pending', 1],
  ['отрицательный счётчик', 'results.counts.error', -1],
  ['дробный счётчик', 'results.counts.attention', 0.5],
  ['статусы списком', 'results.statuses', []],
  ['статусы null', 'results.statuses', null],
  ['чужой статус', 'results.statuses', { '1': 'pending' }],
  ['чужой код', 'results.statuses', { constructor: 'ok' }],
  ['нет числа строк', 'results.page_rows', undefined],
  ['число строк меньше нуля', 'results.page_rows', -1],
];

describe('Сводка и состояние книги в карточке', () => {
  it.each(['none', 'ready', 'withheld'])('готовый аудит, книга %s', async (state) => {
    const card = { ...CARDS.done, file_state: state };
    const received = await readCard(card);
    expect(received).toEqual(card);
    expect(received.results?.score).toBe(73);
    expect(received.results?.checked).toBe(3);
    expect(received.results?.total).toBe(5);
  });

  it('удержание следующей версии сохраняет всю сводку', async () => {
    const ready = await readCard(CARDS.done);
    const withheld = await readCard({ ...CARDS.done, file_state: 'withheld' });
    expect(withheld).toEqual({ ...ready, file_state: 'withheld' });
    expect(withheld.results).toEqual(CARDS.done.results);
  });

  it('сборка на этапе file без сводки', async () => {
    const card = {
      ...CARDS.running,
      stage: { name: 'file', title: null },
      file_state: 'building',
    };
    await expect(readCard(card)).resolves.toEqual(card);
    await expect(readCard({ ...card, file_state: 'none' })).rejects.toMatchObject(NOT_SERVICE);
  });

  it('нет записанных итогов — оценка null сохраняется', async () => {
    const results = {
      edition: 1,
      score: null,
      checked: 0,
      total: 5,
      counts: { ok: 0, attention: 0, error: 0, no_data: 0 },
      statuses: {},
      page_rows: 0,
    };
    const card = { ...CARDS.done, results, file_state: 'none' };
    await expect(readCard(card)).resolves.toEqual(card);
  });

  it.each([0, 100])('граница оценки %i передаётся без пересчёта', async (score) => {
    const card = changed('results.score', score, CARDS.done);
    await expect(readCard(card)).resolves.toEqual(card);
  });

  it.each(RESULTS_BROKEN)('неверный ответ — %s', async (_what, path, value) => {
    const card = changed(path, value, CARDS.done);
    expect(isAuditCard(card)).toBe(false);
    await expect(readCard(card)).rejects.toMatchObject(NOT_SERVICE);
  });
});

describe('A817: договор карточки', () => {
  it.each(STATUSES)('A817: образец `C(%s)` — данные', async (status) => {
    expect(isAuditCard(CARDS[status])).toBe(true);
    await expect(readCard(CARDS[status])).resolves.toEqual(CARDS[status]);
  });

  it.each(CARD_VALID)('A817: годный случай — %s', async (_what, path, value) => {
    const card = changed(path, value, CARDS.running);
    expect(isAuditCard(card)).toBe(true);
    await expect(readCard(card)).resolves.toEqual(card);
  });

  it.each(CARD_BROKEN)('A817: порча — %s', async (_what, path, value) => {
    const card = changed(path, value, CARDS.running);
    expect(isAuditCard(card)).toBe(false);
    await expect(readCard(card)).rejects.toMatchObject(NOT_SERVICE);
  });

  it('A817: карточка № 21 — `GET /api/audits/21`, путь от `/api/`, запрос один', async () => {
    expect(cardPath(21)).toBe(CARD_PATH);
    await readCard(CARDS.running);
    expect(requests().map((seen) => `${seen.method} ${seen.path}`)).toEqual([`GET ${CARD_PATH}`]);
  });
});
