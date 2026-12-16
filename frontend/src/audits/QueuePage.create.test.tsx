// A1409 (Ч3.11б, К1, К9): «Создать аудит» над таблицей «Аудиты» — форма на месте списка, список не
// опрашивается; 201 — карточка из кэша, «Аудит № N создан» в `role="status"`, второе нажатие —
// тот же запрос. Ответ на запрос прежней учётки экран не трогает: ни кэша, ни перехода, ни строк,
// ни пути входа — черновик новой учётки цел. Выход и вход на пробной основе — событием хранилища
// другой вкладки: кнопки выхода в основе нет (Ч1.10б или рама Ч1.11).
import { type QueryClient, useQueryClient } from '@tanstack/react-query';
import { act, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { AuditItem, AuditList } from '../api/audits';
import { getJson } from '../api/client';
import { answerForm, C31, CREATE_PATH, NOW_FORM, refusal, refusedWith } from '../test/auditForm';
import { answerQueue, CURRENT_PATH, EMPTY_CURRENT, L_cur } from '../test/audits';
import { press, startClock, tick } from '../test/clock';
import { reply, sample } from '../test/contract';
import {
  bodyOf,
  button,
  choose,
  field,
  held,
  keyOf,
  LAUNCH,
  launches,
  otherTab,
  RETRY,
  said,
  type,
  UNKNOWN,
} from '../test/createPage';
import { renderWithProviders } from '../test/render';
import { answer, json, type Reply, requests } from '../test/server';
import { KEY, ME_PATH, S2, S3 } from '../test/session';
import { answerSetList } from '../test/sets';

import { clearDraft, readDraft, remembered } from './draft';
import { EMPTY_DRAFT } from './form';
import { QueuePage } from './QueuePage';

const CARD_PATH = '/api/audits/31';
const isAny = (body: unknown): body is unknown => body !== undefined;
const CREATED = 'Аудит № 31 создан';

/** Экран «Аудиты» под воротами сеанса и проба клиента кэша — его не отдаёт ни один экран. */
async function queue(): Promise<() => QueryClient | undefined> {
  let client: QueryClient | undefined;
  function Probe() {
    client = useQueryClient();
    return null;
  }
  answerQueue();
  answerForm();
  renderWithProviders(
    <>
      <QueuePage />
      <Probe />
    </>,
    { signedIn: true },
  );
  await tick();
  return () => client;
}

/** «Создать аудит», домен и набор. */
async function typed(domain: string): Promise<void> {
  await press(button('Создать аудит'));
  type('Домен', domain);
  await choose('Набор проверок', 'Набор А, версия 3');
}

const statuses = (): string[] => screen.queryAllByRole('status').map((s) => s.textContent ?? '');

/** Строки исхода формы по одной — пустая строка видна как `''`. */
const statusLines = (): (string | null)[] =>
  [...screen.getByRole('status').children].map((line) => line.textContent);

/** Список с № 31 — тем, что создан: открыть его из списка. */
const WITH_31: AuditList = {
  ...EMPTY_CURRENT,
  total: 1,
  items: [{ ...(L_cur.items[0] as AuditItem), id: 31, domain: 'site.example.test' }],
};

beforeEach(() => {
  startClock(NOW_FORM);
  clearDraft();
  // Список наборов для отбора экран читает при открытии (Ч3.12г1).
  answerSetList();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('A1409: «Создать аудит» и 201', () => {
  it('«Создать аудит» над таблицей; форма — на месте списка, список не опрашивается', async () => {
    await queue();
    const table = screen.getByRole('table', { name: 'Аудиты' });
    const create = button('Создать аудит');
    expect(create.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    await press(create);
    expect(screen.queryByRole('table', { name: 'Аудиты' })).toBeNull();
    const listed = requests(CURRENT_PATH).length;
    await tick(60_000);
    expect(requests(CURRENT_PATH)).toHaveLength(listed);
    expect(field('Домен')).toBeTruthy();
  });

  it('A1409: 201 № 31, второе нажатие в пути — один запрос; карточка № 31 из кэша без запроса, «Аудит № 31 создан»', async () => {
    const client = await queue();
    const late = held(json(201, C31));
    answer('POST', CREATE_PATH, late.reply);
    answer('GET', CARD_PATH, json(200, C31));
    await typed('site.example.test');
    await press(button(LAUNCH));
    await press(button(LAUNCH));
    late.release();
    await tick();
    expect(launches()).toHaveLength(1);
    expect(screen.getByRole('heading', { name: 'Аудит № 31 · site.example.test' })).toBeTruthy();
    expect(statuses()).toContain(CREATED);
    expect(client()?.getQueryData(['audit', 31])).toEqual(C31);
    // Строка A1409 — о карточке: считается путь `/api/audits/31` равенством; прочие запросы экрана
    // карточки (`/api/audits/31/results` Ч5.8) в счёт не идут.
    expect(requests(CARD_PATH)).toHaveLength(0);
  });

  it('A1409: вход продлён, пока запрос в пути, — ответ тому же человеку: карточка № 31 из кэша, «Аудит № 31 создан»', async () => {
    const client = await queue();
    const gate = held(json(201, C31));
    answer('POST', CREATE_PATH, gate.reply);
    answer('GET', CARD_PATH, json(200, C31));
    await typed('site.example.test');
    await press(button(LAUNCH));
    otherTab(JSON.stringify(S3));
    await tick();
    gate.release();
    await tick();
    expect(client()?.getQueryData(['audit', 31])).toEqual(C31);
    expect(requests(CARD_PATH)).toHaveLength(0);
    expect(statuses()).toContain(CREATED);
    expect(launches()).toHaveLength(1);
  });

  it('A1409: вход продлён, пока запрос в пути, затем обрыв — «Неизвестно…» и «Повторить запрос» прежним ключом', async () => {
    await queue();
    const gate = held(() => {
      throw new TypeError('Failed to fetch');
    });
    answer('POST', CREATE_PATH, gate.reply);
    await typed('site.example.test');
    await press(button(LAUNCH));
    otherTab(JSON.stringify(S3));
    await tick();
    gate.release();
    await tick();
    expect(statusLines()[0]).toBe(UNKNOWN);
    answer('POST', CREATE_PATH, json(201, C31));
    answer('GET', CARD_PATH, json(200, C31));
    await press(button(RETRY));
    expect(launches()).toHaveLength(2);
    expect(new Set(launches().map(keyOf)).size).toBe(1);
    expect(statuses()).toContain(CREATED);
  });

  it('«К аудитам» с карточки — список, строки «создан» нет; № 31 из списка — карточка без неё', async () => {
    await queue();
    answer('POST', CREATE_PATH, json(201, C31));
    answer('GET', CARD_PATH, json(200, C31));
    await typed('site.example.test');
    await press(button(LAUNCH));
    answerQueue(WITH_31);
    await press(button('К аудитам'));
    expect(screen.getByRole('table', { name: 'Аудиты' })).toBeTruthy();
    expect(statuses()).not.toContain(CREATED);
    await press(button('Открыть'));
    expect(screen.getByRole('heading', { name: 'Аудит № 31 · site.example.test' })).toBeTruthy();
    expect(statuses()).not.toContain(CREATED);
  });
});

describe('уход с формы и возврат: исход запроса тот же', () => {
  it('уход с формы, пока запрос в пути: ответ экран не трогает; при возврате — «Повторить запрос» тем же ключом', async () => {
    const client = await queue();
    const gate = held(json(201, C31));
    answer('POST', CREATE_PATH, gate.reply);
    await typed('site.example.test');
    await press(button(LAUNCH));
    await press(button('К аудитам'));
    gate.release();
    await tick();
    expect(screen.getByRole('table', { name: 'Аудиты' })).toBeTruthy();
    expect(client()?.getQueryData(['audit', 31])).toBeUndefined();
    expect(statuses()).not.toContain(CREATED);
    await press(button('Создать аудит'));
    expect(statusLines()).toEqual([UNKNOWN]);
    answer('POST', CREATE_PATH, json(201, C31));
    answer('GET', CARD_PATH, json(200, C31));
    await press(button('Повторить запрос'));
    expect(new Set(launches().map(keyOf)).size).toBe(1);
    expect(statuses()).toContain(CREATED);
  });

  it('A1418: вход продлён, «К аудитам» и снова «Создать аудит» — поля на месте, «Повторить запрос» тем же ключом', async () => {
    await queue();
    answer('POST', CREATE_PATH, () => {
      throw new TypeError('Failed to fetch');
    });
    await typed('site.example.test');
    await press(button(LAUNCH));
    otherTab(JSON.stringify(S3));
    await tick();
    await press(button('К аудитам'));
    await press(button('Создать аудит'));
    expect((field('Домен') as HTMLInputElement).value).toBe('site.example.test');
    answer('POST', CREATE_PATH, json(201, C31));
    answer('GET', CARD_PATH, json(200, C31));
    await press(button(RETRY));
    expect(launches()).toHaveLength(2);
    expect(new Set(launches().map(keyOf)).size).toBe(1);
    expect(statuses()).toContain(CREATED);
  });

  it('429 с `Retry-After: 125`, «К аудитам» и снова «Создать аудит»: `detail` на месте, «Неизвестно…» нет; повтор — не раньше 125 с, тем же ключом и телом', async () => {
    await queue();
    const many = refusal(
      429,
      'too-many-launches',
      { retry: true, detail: 'Запусков слишком много — подождите' },
      { 'retry-after': '125' },
    );
    answer('POST', CREATE_PATH, many);
    await typed('site.example.test');
    await press(button(LAUNCH));
    await press(button('К аудитам'));
    await press(button('Создать аудит'));
    expect(statusLines()).toEqual(['Запусков слишком много — подождите']);
    await tick(124_999);
    expect(button(RETRY)).toBeDisabled();
    await tick(1);
    answer('POST', CREATE_PATH, json(201, C31));
    answer('GET', CARD_PATH, json(200, C31));
    await press(button(RETRY));
    const [first, again] = launches();
    expect([keyOf(again), bodyOf(again)]).toEqual([keyOf(first), bodyOf(first)]);
  });
});

describe('после ответа: кэш карточки и черновик', () => {
  it('201, «К аудитам» и снова «Создать аудит» — форма пустая, строк исхода нет', async () => {
    await queue();
    answer('POST', CREATE_PATH, json(201, C31));
    answer('GET', CARD_PATH, json(200, C31));
    await typed('site.example.test');
    await press(button(LAUNCH));
    answerQueue(WITH_31);
    await press(button('К аудитам'));
    await press(button('Создать аудит'));
    expect((field('Домен') as HTMLInputElement).value).toBe('');
    expect(statusLines()).toEqual([]);
  });

  it('400 `audit-refused`, «К аудитам» и снова «Создать аудит» — черновик цел, исхода и «Повторить запрос» нет', async () => {
    await queue();
    answer('POST', CREATE_PATH, refusedWith([{ field: 'domain', text: 'домен — без схемы' }]));
    await typed('site.example.test');
    await press(button(LAUNCH));
    await press(button('К аудитам'));
    await press(button('Создать аудит'));
    expect((field('Домен') as HTMLInputElement).value).toBe('site.example.test');
    expect(statusLines()).toEqual([]);
    expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
  });

  it('503 `busy`, повтор в пути, уход и возврат — только «Неизвестно…», слов прежнего ответа нет', async () => {
    await queue();
    const busy = refusal(503, 'busy', { retry: true, detail: 'Сервис занят — повторите' });
    answer('POST', CREATE_PATH, busy);
    await typed('site.example.test');
    await press(button(LAUNCH));
    expect(statusLines()).toEqual([UNKNOWN, 'Сервис занят — повторите']);
    const gate = held(json(201, C31));
    answer('POST', CREATE_PATH, gate.reply);
    await press(button(RETRY));
    await press(button('К аудитам'));
    gate.release();
    await tick();
    await press(button('Создать аудит'));
    expect(statusLines()).toEqual([UNKNOWN]);
  });
});

/** Гонка: событие хранилища уже очистило кэш ворот, форма ещё не снята — ответ приходит между ними.
 *  Внешний `act` держит отрисовку до своего конца: форма снимается только после ответа. */
describe('ответ между событием хранилища и снятием формы', () => {
  async function raced(next: string | null, late: Reply): Promise<() => QueryClient | undefined> {
    const client = await queue();
    const gate = held(late);
    answer('POST', CREATE_PATH, gate.reply);
    await typed('site.example.test');
    await press(button(LAUNCH));
    await act(async () => {
      otherTab(next);
      gate.release();
      for (let round = 0; round < 3; round += 1) {
        await vi.advanceTimersByTimeAsync(0);
      }
    });
    await tick();
    return client;
  }

  it('A1409: вход другой учёткой, 201 прежней — карточки в кэше нет, «Аудит № 31 создан» нет', async () => {
    const client = await raced(JSON.stringify(S2), json(201, C31));
    expect(client()?.getQueryData(['audit', 31])).toBeUndefined();
    expect(screen.getByRole('table', { name: 'Аудиты' })).toBeTruthy();
    expect(statuses()).not.toContain(CREATED);
  });

  it('выход, 400 прежней учётки — вход, черновика и запомненного нет', async () => {
    await raced(null, refusedWith([{ field: 'domain', text: 'домен — без схемы' }]));
    expect(screen.getByRole('heading', { name: 'Вход' })).toBeTruthy();
    expect([readDraft(), remembered()]).toEqual([EMPTY_DRAFT, null]);
  });
});

describe('A1409: ответ на запрос прежней учётки экран не трогает', () => {
  /** Запуск с `t1` в пути; выход, вход другой учёткой (`t2`), форма и ввод; затем ответ `late`. */
  async function switched(late: Reply) {
    const client = await queue();
    const gate = held(late);
    answer('POST', CREATE_PATH, gate.reply);
    await typed('first.example.test');
    await press(button(LAUNCH));
    otherTab(null);
    await tick();
    otherTab(JSON.stringify(S2));
    await tick();
    await typed('second.example.test');
    const asked = requests(ME_PATH).length;
    gate.release();
    await tick();
    return { client, asked };
  }

  /** Черновик второй учётки цел: форма открыта, домен — её; входа нет, и «кто я» после позднего
   *  ответа не переспрошен — ворота кэш не чистили (тестовый сервер отдаёт `ME_A` на любой пропуск,
   *  так что равенство кэша `ME_A` очистку не ловит, а число запросов — ловит). */
  function secondDraftKept({ asked }: { asked: number }): void {
    expect((field('Домен') as HTMLInputElement).value).toBe('second.example.test');
    expect(screen.queryByRole('heading', { name: 'Вход' })).toBeNull();
    expect(requests(ME_PATH)).toHaveLength(asked);
  }

  it('A1409: 201 — карточки в кэше нет, перехода и «Аудит № 31 создан» нет', async () => {
    const late = await switched(json(201, C31));
    expect(late.client()?.getQueryData(['audit', 31])).toBeUndefined();
    expect(statuses()).not.toContain(CREATED);
    secondDraftKept(late);
  });

  it('A1409: 403 `signed-out` — пути входа нет, черновик второй учётки цел', async () => {
    secondDraftKept(await switched(reply(sample('signed-out'))));
  });

  it('A1409: 400 `audit-refused` с причиной у `domain` — причин у полей нет', async () => {
    secondDraftKept(await switched(refusedWith([{ field: 'domain', text: 'домен — без схемы' }])));
    expect(said(field('Домен'))).not.toContain('домен — без схемы');
    expect(screen.queryByText('домен — без схемы')).toBeNull();
  });
});

describe('A1418: черновик стирают сигналы сеанса, пока экран «Аудиты» на месте', () => {
  /** Обрыв на «Запустить» и «К аудитам»: форма закрыта, черновик и запомненное — в памяти. */
  async function leftUnknown(): Promise<void> {
    await queue();
    answer('POST', CREATE_PATH, () => {
      throw new TypeError('Failed to fetch');
    });
    await typed('site.example.test');
    await press(button(LAUNCH));
    await press(button('К аудитам'));
    expect(remembered()).not.toBeNull();
  }

  it('A1418: выход при закрытой форме — черновик и запомненное стёрты сразу', async () => {
    await leftUnknown();
    otherTab(null);
    expect([readDraft(), remembered()]).toEqual([EMPTY_DRAFT, null]);
  });

  it('A1418: 403 `change-password` — черновик и запомненное стёрты', async () => {
    await leftUnknown();
    answer(
      'GET',
      '/api/audits/1',
      json(
        403,
        { detail: 'Сначала смените временный пароль', kind: 'change-password', retry: false },
        { 'x-access-refusal': 'change-password' },
      ),
    );
    await act(() => getJson('/api/audits/1', isAny).catch(() => undefined));
    await tick();
    expect([readDraft(), remembered()]).toEqual([EMPTY_DRAFT, null]);
  });
});

/** Запрос без сигнала уход с экрана не отменяет: отказ на пропуск прежней учётки доходит до ворот,
 *  когда внутри уже новая. Ворота чистят кэш, а пропуск новой лежит на месте. */
describe('поздний отказ входа прежней учётки', () => {
  it('403 `signed-out` — «кто я» перечитан, черновик и запомненное новой учётки целы', async () => {
    await queue();
    const gate = held(reply(sample('signed-out')));
    answer('GET', '/api/audits/1', gate.reply);
    const late = getJson('/api/audits/1', isAny).catch(() => undefined);
    otherTab(JSON.stringify(S2));
    await tick();
    answer('POST', CREATE_PATH, () => {
      throw new TypeError('Failed to fetch');
    });
    await typed('second.example.test');
    await press(button(LAUNCH));
    const sent = remembered();
    expect(sent).not.toBeNull();
    const asked = requests(ME_PATH).length;
    gate.release();
    await act(() => late);
    await tick();
    expect(requests(ME_PATH).length).toBeGreaterThan(asked);
    expect([readDraft().domain, remembered()]).toEqual(['second.example.test', sent]);
  });
});

/** Другая вкладка вышла: хранилище уже пусто, а событие о нём до этой вкладки ещё не дошло — ворота
 *  стоят, пропуска нет. */
describe('пропуск снят другой вкладкой, событие в пути', () => {
  it('форма открывается, «Запустить» отправляет запрос', async () => {
    await queue();
    localStorage.removeItem(KEY);
    answer('POST', CREATE_PATH, held(json(201, C31)).reply);
    await typed('site.example.test');
    await press(button(LAUNCH));
    expect(launches()).toHaveLength(1);
  });

  it('отказ на запрос прежней учётки — причин у полей нет', async () => {
    await queue();
    const gate = held(refusedWith([{ field: 'domain', text: 'домен — без схемы' }]));
    answer('POST', CREATE_PATH, gate.reply);
    await typed('site.example.test');
    await press(button(LAUNCH));
    localStorage.removeItem(KEY);
    gate.release();
    await tick();
    expect(button(LAUNCH)).toBeTruthy();
    expect(said(field('Домен'))).not.toContain('домен — без схемы');
  });
});
