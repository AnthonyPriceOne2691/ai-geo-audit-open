// A818–A820, A852–A854 (Ч3.12б2): карточка аудита по образцам `C(s)` — ход, время, длительность,
// параметры и «Запустил»; опрос по статусу; заготовка, сбой до данных и после; 404 и «К аудитам»
// (A819). Часы — поддельные (`test/clock.ts`), «сейчас» — `NOW`. Тексты экрана — литералами спеки
// (L36, L317); слова клиента и текст сервера — из `words.api` и образцов договора. Перенос по
// любому знаку — правило `card.module.css` с диска (L265); вид — проба A829.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { act, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { AuditCard } from '../api/audits';
import { CARDS, NOW } from '../test/audits';
import { press, startClock, tick } from '../test/clock';
import { reply, sample } from '../test/contract';
import { renderWithProviders } from '../test/render';
import { answer, json, requests } from '../test/server';
import { ME_A } from '../test/session';
import { parseBlocks } from '../theme/tokens';
import { words } from '../words';

import { AuditPage } from './AuditPage';
import classes from './card.module.css';

const PATH = '/api/audits/21';
const RETRY = 'Повторить запрос';
const TITLE = 'Аудит № 21 · n21.example.test';
const XLS_PATH = `${PATH}/xls`;
const DOWNLOAD = 'Скачать книгу';
const XLS_NAME = 'n21.example.test_2026-12-11_v2.xlsx';
const XLS_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
const NOT_MARKED = 'не отмечено — проверка даст «нет данных»';
const BUSY = sample('busy').body;
const MAIL = 'manager@example.test';

const dropped = (): never => {
  throw new TypeError('Failed to fetch');
};

/** Запросы карточки № 21. */
const asked = (): number => requests(PATH).length;

/** Ответ, которого ещё нет: обрыв — по команде теста. */
function later() {
  let drop: () => void = () => undefined;
  const pending = new Promise<Response>((_, reject) => {
    drop = () => {
      reject(new TypeError('Failed to fetch'));
    };
  });
  return { reply: () => pending, drop: () => drop() };
}

/** Карточка № `id` под воротами сеанса; `onBack` — шпион «К аудитам»; `me` — свой «кто я». */
function open(id = 21, me?: Record<string, unknown>) {
  const onBack = vi.fn();
  const view = renderWithProviders(<AuditPage id={id} onBack={onBack} />, {
    signedIn: true,
    me: me && json(200, me),
  });
  return { onBack, ...view };
}

/** Карточка с ответом `card`: запрос один, ответ на экране. */
async function shown(card: AuditCard): Promise<HTMLElement> {
  answer('GET', PATH, json(200, card));
  open();
  await tick();
  expect(asked()).toBe(1);
  return screen.getByRole('region', { name: TITLE });
}

/** Текст карточки по строкам: листья разметки по порядку, пустые — мимо. */
const lines = (card: HTMLElement): string[] =>
  [...card.querySelectorAll<HTMLElement>('*')]
    .filter((element) => element.children.length === 0)
    .map((element) => element.textContent ?? '')
    .filter((text) => text !== '');

beforeEach(() => {
  startClock(NOW);
});

afterEach(() => {
  vi.useRealTimers();
});

describe('A818: `C(failed)`', () => {
  it('A818: ход, причина; страница и запрос буквами; отметки, набор, предел, время', async () => {
    const card = await shown(CARDS.failed);
    expect(lines(card)).toEqual(
      expect.arrayContaining([
        'Остановлен сбоем',
        'Обход сайта',
        '35 %',
        'Этап «Обход сайта»: сбой — подробности в журнале сервиса',
        'n21.example.test/<b>x</b>',
        '<img src=x onerror=alert(1)>',
        'Без robots.txt: нет',
        `Карта сайта отправлена в Search Console: ${NOT_MARKED}`,
        `Видео в индексе Search Console: ${NOT_MARKED}`,
        `ИИ-боты по логам: ${NOT_MARKED}`,
        'Набор: Базовый, версия 2',
        'Предел страниц: 340',
        'Прошло в работе: 30 мин; прогноз: 2 ч',
      ]),
    );
    expect(within(card).getByRole('progressbar')).toHaveAttribute('aria-valuenow', '35');
    expect(card.querySelectorAll('a, b, img')).toHaveLength(0);
    expect(card.textContent).not.toMatch(/%\)/);
  });

  it('путь страницы, который не раскодировался, — как пришёл', async () => {
    const card = await shown({ ...CARDS.running, priority_pages: ['/%E0%A4%A'] });
    expect(lines(card)).toContain('n21.example.test/%E0%A4%A');
  });
});

describe('A819: 404', () => {
  it('A819: карточка № 8 → 404 — текст сервера и «К аудитам»; повтора и опроса нет', async () => {
    answer('GET', '/api/audits/8', reply(sample('not-found')));
    const { onBack } = open(8);
    await tick();
    expect(screen.getByText(sample('not-found').body.detail ?? '')).toBeVisible();
    expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
    await tick(60_000);
    expect(requests('/api/audits/8')).toHaveLength(1);
    await press(screen.getByRole('button', { name: 'К аудитам' }));
    expect(onBack).toHaveBeenCalledTimes(1);
  });
});

describe('A820: время, длительность и опрос по статусу', () => {
  it('A820: «в работе» — запрос на 5-й; «готов» — отклонение, 30 с без запросов', async () => {
    const card = await shown(CARDS.running);
    expect(lines(card)).toEqual(
      expect.arrayContaining([
        'Готов к: 10.12, 18:00',
        'Прошло в работе: 1 ч 15 мин; прогноз: 2 ч',
      ]),
    );
    answer('GET', PATH, json(200, CARDS.done));
    await tick(4_999);
    expect(asked()).toBe(1);
    await tick(1);
    expect(asked()).toBe(2);
    expect(lines(screen.getByRole('region', { name: TITLE }))).toEqual(
      expect.arrayContaining([
        'Длительность: 2 ч 5 мин; прогноз: 2 ч (+4 %)',
        'Закончен: 10.12, 14:15',
      ]),
    );
    await tick(30_000);
    expect(asked()).toBe(2);
  });

  it('A820: «в очереди» — запрос на 5-й секунде', async () => {
    await shown(CARDS.queued);
    await tick(5_000);
    expect(asked()).toBe(2);
  });

  it.each(['paused', 'failed', 'review'] as const)(
    'A820: `C(%s)` — на 5-й запроса нет, на 60-й — один',
    async (status) => {
      await shown(CARDS[status]);
      await tick(5_000);
      expect(asked()).toBe(1);
      await tick(55_000);
      expect(asked()).toBe(2);
    },
  );

  it('A820: «отменён» — длительность без отклонения, за 60 с запросов нет', async () => {
    const card = await shown(CARDS.cancelled);
    expect(lines(card)).toContain('Длительность: 50 мин; прогноз: 2 ч');
    await tick(60_000);
    expect(asked()).toBe(1);
  });

  it('A820: прошедший прогноз — «— задерживается»; без прогноза — «прогноз: —»', async () => {
    const late: AuditCard = {
      ...CARDS.running,
      ready_at: '2026-12-10T16:00:00Z',
      duration: { fact: 4500, forecast: null },
    };
    const card = await shown(late);
    expect(lines(card)).toEqual(
      expect.arrayContaining([
        'Готов к: 10.12, 16:00 — задерживается',
        'Прошло в работе: 1 ч 15 мин; прогноз: —',
      ]),
    );
  });
});

describe('A852: «Запустил»', () => {
  it('A852: роль словом, почты нет — «Запустил: Руководитель»', async () => {
    expect(lines(await shown(CARDS.running))).toContain('Запустил: Руководитель');
  });

  it('A852: с почтой — почта из ответа как есть', async () => {
    const card = await shown({ ...CARDS.running, launched_by: { role: 'manager', email: MAIL } });
    expect(lines(card)).toContain(`Запустил: Руководитель, ${MAIL}`);
  });

  it('A852: `launched_by` `null` — прочерк', async () => {
    expect(lines(await shown(CARDS.cancelled))).toContain('Запустил: —');
  });

  it('A852: у «кто я» каждой роли одни и те же ответы дают одно и то же', async () => {
    const card = { ...CARDS.running, launched_by: { role: 'manager', email: MAIL } } as const;
    const texts: (string | null)[] = [];
    for (const role of ['user', 'manager', 'admin']) {
      answer('GET', PATH, json(200, card));
      const { unmount } = open(21, { ...ME_A, role });
      await tick();
      texts.push(screen.getByRole('region', { name: TITLE }).textContent);
      unmount();
    }
    expect(new Set(texts).size).toBe(1);
    expect(texts[0]).toContain(`Запустил: Руководитель, ${MAIL}`);
  });
});

describe('A853: заготовка, сбой до данных и после', () => {
  it('A853: заготовка; обрыв — слова клиента и повтор, опроса нет; повтор', async () => {
    const first = later();
    answer('GET', PATH, first.reply);
    const { container } = open();
    await tick();
    expect(container.querySelectorAll('[aria-hidden="true"] span').length).toBeGreaterThan(0);
    expect(screen.queryByRole('status')).toBeNull();
    act(() => first.drop());
    await tick();
    expect(screen.getByRole('status')).toHaveTextContent(words.api.noResponse);
    await tick(30_000);
    expect(asked()).toBe(1);
    answer('GET', PATH, json(200, CARDS.running));
    await press(screen.getByRole('button', { name: RETRY }));
    expect([asked(), screen.queryByRole('status')]).toEqual([2, null]);
    expect(screen.getByRole('region', { name: TITLE })).toBeVisible();
  });

  it('A853: обрыв опроса и `busy` — данные на месте, строка сбоя; удача снимает', async () => {
    const card = await shown(CARDS.running);
    answer('GET', PATH, dropped);
    await tick(5_000);
    const status = screen.getByRole('status');
    expect(status).toHaveTextContent(
      `Не обновилось: ${words.api.noResponse} — последнее обновление в 16:20`,
    );
    expect(within(status).getByRole('button', { name: RETRY })).toBeEnabled();
    expect(lines(card)).toContain('Готов к: 10.12, 18:00');
    answer('GET', PATH, json(503, BUSY, { 'retry-after': '20' }));
    await tick(5_000);
    expect(screen.getByRole('status')).toHaveTextContent(
      `Не обновилось: ${BUSY.detail ?? ''} — последнее обновление в 16:20`,
    );
    answer('GET', PATH, json(200, CARDS.running));
    await tick(20_000);
    expect([asked(), screen.queryByRole('status')]).toEqual([4, null]);
  });
});

describe('A854: параметры и время', () => {
  it('A854: `C(running)` — режим, язык, время, страницы, запросы, отметки', async () => {
    const card = await shown(CARDS.running);
    expect(lines(card)).toEqual(
      expect.arrayContaining([
        'Режим: Срочный',
        'Язык и страна: ru, RU',
        'Создан: 10.12, 15:02',
        'Взят в работу: 10.12, 15:05',
        'Закончен: —',
        'n21.example.test/',
        'n21.example.test/price?from=main',
        'аудит сайта',
        'проверка сайта',
        'b.example.test',
        'c.example.test',
        'Без robots.txt: да',
        'Карта сайта отправлена в Search Console: да',
        'Видео в индексе Search Console: нет',
        'ИИ-боты по логам: получают страницы',
      ]),
    );
    expect(within(card).getAllByRole('list')).toHaveLength(3);
  });

  it('A854: `C(queued)` — место, без взятия, пустые списки, боты — отказ', async () => {
    const card = await shown(CARDS.queued);
    expect(lines(card)).toEqual(
      expect.arrayContaining([
        '1-й в очереди',
        'Взят в работу: —',
        'Запросы: не заданы — возьмутся из шаблонов настроек',
        'Конкуренты: не заданы — возьмутся из ответов платформ',
        'ИИ-боты по логам: получают отказ',
      ]),
    );
    expect(lines(card)).not.toContain('Вернулся после зависания');
  });

  it('A854: `C(queued)` с `after_hang` — «Вернулся после зависания»', async () => {
    expect(lines(await shown({ ...CARDS.queued, after_hang: true }))).toContain(
      'Вернулся после зависания',
    );
  });

  it('A854: `C(done)` — создан, взят в работу и закончен', async () => {
    expect(lines(await shown(CARDS.done))).toEqual(
      expect.arrayContaining([
        'Создан: 10.12, 12:00',
        'Взят в работу: 10.12, 12:10',
        'Закончен: 10.12, 14:15',
      ]),
    );
  });
});

// Запрос карточки: отмена при уходе, своя карточка у каждого номера, срок `Retry-After` до данных —
// тем же правилом, что у таблицы (A808 у списка). Тесты без номера: строки спеки их не называют.
describe('запрос карточки', () => {
  it('уход с карточки до ответа отменяет её запрос', async () => {
    answer('GET', PATH, later().reply);
    const { unmount } = open();
    await tick();
    unmount();
    await tick();
    expect(requests(PATH)[0]?.init.signal?.aborted).toBe(true);
  });

  it('другая карточка до своего ответа не показывает данных прежней', async () => {
    answer('GET', PATH, json(200, CARDS.running));
    const { rerender } = open(21);
    await tick();
    answer('GET', '/api/audits/60', later().reply);
    rerender(<AuditPage id={60} onBack={vi.fn()} />);
    await tick();
    expect(screen.getByRole('heading', { level: 2 })).toHaveTextContent(/^Аудит № 60$/);
    expect(screen.queryByText('Запустил: Руководитель')).toBeNull();
  });

  it('первый ответ `busy` со сроком — «Повторить запрос» не раньше срока', async () => {
    answer('GET', PATH, json(503, BUSY, { 'retry-after': '20' }));
    open();
    await tick();
    expect(screen.getByRole('status')).toHaveTextContent(BUSY.detail ?? '');
    await tick(19_000);
    expect(screen.getByRole('button', { name: RETRY })).toBeDisabled();
    await tick(1_000);
    expect(screen.getByRole('button', { name: RETRY })).toBeEnabled();
    expect(asked()).toBe(1);
  });

  // «Договор экрана», строка `Retry-After`: «Повторить запрос» — не раньше срока, и при данных.
  it('опрос → `busy` со сроком: до него кнопка не нажимается, после — да', async () => {
    await shown(CARDS.running);
    answer('GET', PATH, json(503, BUSY, { 'retry-after': '20' }));
    await tick(5_000);
    await tick(19_000);
    expect(screen.getByRole('button', { name: RETRY })).toBeDisabled();
    expect(asked()).toBe(2);
    answer('GET', PATH, dropped);
    await tick(1_000);
    expect(screen.getByRole('button', { name: RETRY })).toBeEnabled();
    expect(asked()).toBe(3);
  });
});

describe('Сводка и книга аудита', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it.each([
    ['none', 'Книги нет'],
    ['withheld', 'Книга недоступна для скачивания'],
  ] as const)('состояние %s сохраняет сводку без кнопки', async (state, text) => {
    const card = await shown({ ...CARDS.done, file_state: state });
    expect(within(card).getByText('Оценка: 73')).toBeVisible();
    expect(within(card).getByText('Проверено 3 из 5')).toBeVisible();
    expect(within(card).getByText(text)).toBeVisible();
    expect(within(card).queryByRole('button', { name: DOWNLOAD })).toBeNull();
    expect(requests(XLS_PATH)).toHaveLength(0);
  });

  it('сборка сменяется готовой книгой при штатном опросе', async () => {
    const card = await shown({
      ...CARDS.running,
      stage: { name: 'file', title: null },
      file_state: 'building',
    });
    expect(within(card).getByText('Книга собирается')).toBeVisible();
    expect(within(card).getByText('Оценки нет')).toBeVisible();
    expect(within(card).queryByText(/^Проверено /)).toBeNull();
    expect(within(card).queryByRole('button', { name: DOWNLOAD })).toBeNull();
    answer('GET', PATH, json(200, CARDS.done));
    await tick(5_000);
    expect(screen.getByRole('button', { name: DOWNLOAD })).toBeEnabled();
    expect(screen.queryByText('Книга собирается')).toBeNull();
    expect(screen.getByText('Оценка: 73')).toBeVisible();
    expect(requests(XLS_PATH)).toHaveLength(0);
  });

  it.each([
    { score: 0, text: 'Оценка: 0' },
    { score: null, text: 'Оценки нет' },
  ])('серверная оценка $score и счётчики без пересчёта', async ({ score, text }) => {
    const results = CARDS.done.results;
    if (results === undefined) throw new Error('В образце нет сводки');
    const card = await shown({
      ...CARDS.done,
      results: { ...results, score, checked: 0, total: 17 },
    });
    expect(within(card).getByText(text)).toBeVisible();
    expect(within(card).getByText('Проверено 0 из 17')).toBeVisible();
    expect(within(card).getByRole('button', { name: DOWNLOAD })).toBeEnabled();
  });

  it('двойное нажатие сохраняет один файл с именем сервера и освобождает URL', async () => {
    const card = await shown(CARDS.done);
    const button = within(card).getByRole('button', { name: DOWNLOAD });
    const url = 'blob:sample-audit-21';
    const createObjectURL = vi.fn(() => url);
    const revokeObjectURL = vi.fn();
    vi.stubGlobal('URL', Object.assign(class extends URL {}, { createObjectURL, revokeObjectURL }));
    const saved: string[][] = [];
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      saved.push([this.href, this.download]);
    });
    let finish!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => {
      finish = resolve;
    });
    answer('GET', XLS_PATH, () => pending);
    act(() => {
      button.click();
      button.click();
    });
    await tick();
    expect(button).toBeDisabled();
    expect(requests(XLS_PATH)).toHaveLength(1);
    expect(saved).toHaveLength(0);
    const response = new Response(new Uint8Array([80, 75, 3, 4]), {
      headers: {
        'Content-Type': XLS_MIME,
        'Content-Disposition': `attachment; filename="${XLS_NAME}"`,
      },
    });
    await act(async () => {
      finish(response);
      await vi.advanceTimersByTimeAsync(1);
    });
    await tick(1);
    expect(createObjectURL).toHaveBeenCalledOnce();
    expect(createObjectURL).toHaveBeenCalledWith(expect.objectContaining({ size: 4 }));
    expect(saved).toEqual([[url, XLS_NAME]]);
    expect(revokeObjectURL).toHaveBeenCalledOnce();
    expect(revokeObjectURL).toHaveBeenCalledWith(url);
    expect(document.querySelector('a[download]')).toBeNull();
    expect(button).toBeEnabled();
    expect(requests(XLS_PATH)).toHaveLength(1);
  });

  it('409 виден у кнопки, повтор снимает прежнюю ошибку', async () => {
    const card = await shown(CARDS.done);
    const button = within(card).getByRole('button', { name: DOWNLOAD });
    answer('GET', XLS_PATH, json(409, { detail: 'hidden-marker' }));
    await press(button);
    const alert = within(card).getByRole('alert');
    expect(alert).toHaveTextContent('Состояние книги изменилось — обновите карточку аудита');
    expect(alert).not.toHaveTextContent('hidden-marker');
    expect(button).toHaveAttribute('aria-describedby', alert.id);
    expect(button).toBeEnabled();
    expect(within(card).getByText('Оценка: 73')).toBeVisible();
    answer('GET', XLS_PATH, later().reply);
    await press(button);
    expect(within(card).queryByRole('alert')).toBeNull();
    expect(button).toBeDisabled();
    expect(requests(XLS_PATH)).toHaveLength(2);
  });

  it('смена номера отменяет скачивание прежней карточки', async () => {
    answer('GET', PATH, json(200, CARDS.done));
    const { rerender } = open();
    await tick();
    answer('GET', XLS_PATH, later().reply);
    await press(screen.getByRole('button', { name: DOWNLOAD }));
    const signal = requests(XLS_PATH)[0]?.init.signal;
    expect(signal?.aborted).toBe(false);
    answer('GET', '/api/audits/60', json(200, { ...CARDS.done, id: 60 }));
    rerender(<AuditPage id={60} onBack={vi.fn()} />);
    await tick();
    expect(signal?.aborted).toBe(true);
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByRole('button', { name: DOWNLOAD })).toBeEnabled();
    expect(requests(XLS_PATH)).toHaveLength(1);
  });
});

describe('перенос в карточке', () => {
  it('домен, страницы, запросы и конкуренты переносятся по любому знаку', async () => {
    const css = readFileSync(join(dirname(fileURLToPath(import.meta.url)), 'card.module.css'));
    expect(parseBlocks(css.toString('utf8')).get('.wrap')).toEqual({ 'overflow-wrap': 'anywhere' });
    expect(await shown(CARDS.running)).toHaveClass(classes.wrap ?? 'нет wrap');
  });
});
