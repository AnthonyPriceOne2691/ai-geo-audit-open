// A1408, A1410, A1412–A1417 (Ч3.11б): запуск — тело и ключ запроса, отказы у полей, исход
// неизвестен и «Повторить запрос» тем же ключом и телом не раньше `Retry-After`, `same-audit`,
// роль сменилась после чтения `form`, ответы не по договору. Тексты — литералами спеки и слов
// клиента; часы — поддельные.
import { act, fireEvent, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  C31,
  CREATE_PATH,
  F_u,
  FORM_PATH,
  LIMITS,
  NOW_FORM,
  answerForm,
  refusal,
  refusedWith,
} from '../test/auditForm';
import { press, startClock, tick } from '../test/clock';
import {
  bodyOf,
  button,
  choose,
  field,
  FILLED,
  fill,
  group,
  held,
  keyOf,
  LAUNCH,
  launches,
  launchWithSet,
  RETRY,
  said,
  shown,
  type,
  UNKNOWN,
  UUID,
} from '../test/createPage';
import { answer, json, type Reply, requests } from '../test/server';

import { clearDraft } from './draft';

/** `BODY_LIMIT_BYTES` сервера (`api/limits.py`) — литералом: предел тела запроса. */
const BODY_LIMIT_BYTES = 1_048_576;

/** 502 прокси без тела сервиса: страница прокси, не JSON. */
const PROXY_502: Reply = () =>
  new Response('<html><h1>502 Bad Gateway</h1></html>', {
    status: 502,
    headers: { 'content-type': 'text/html' },
  });

const dropped = (): never => {
  throw new TypeError('Failed to fetch');
};
const BAD_GATEWAY =
  'Сервер недоступен (ответ 502): идёт выкатка или он перезапускается — повторите через минуту';
const NOT_SERVICE =
  'Ответил не сервис: вместо данных пришло другое — проверьте, что адрес /api ведёт к сервису';
const NO_RESPONSE = 'Ответа нет: связь оборвалась или запрос не ушёл — проверьте сеть и повторите';

const status = (): string =>
  screen
    .getAllByRole('status')
    .map((s) => s.textContent)
    .join(' | ');

/** Строки исхода между `role="status"` и кнопками: причины без поля. */
function rest(): (string | null)[] {
  const lines: (string | null)[] = [];
  for (
    let line = screen.getByRole('status').nextElementSibling;
    line;
    line = line.nextElementSibling
  ) {
    if (line.contains(button(LAUNCH))) break;
    lines.push(line.textContent);
  }
  return lines;
}

/** `a` стоит в документе раньше `b`. */
const before = (a: Element, b: Element): boolean =>
  (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;

beforeEach(() => {
  startClock(NOW_FORM);
  clearDraft();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('A1408: тело и ключ запроса', () => {
  it('A1408: при `F` — тело ровно `KEYS` и `set_id`, «не отмечено» — null, пара — коды; ключ — UUID', async () => {
    const calls = await shown();
    answer('POST', CREATE_PATH, json(201, C31));
    await fill();
    await press(button(LAUNCH));
    const [sent] = launches();
    const sentBody = JSON.parse(String(bodyOf(sent))) as Record<string, unknown>;
    expect(Object.keys(sentBody)).toEqual([
      'domain',
      'priority_pages',
      'queries',
      'competitors',
      'language',
      'country',
      'mode',
      'page_limit',
      'ignore_robots',
      'sc_sitemap_submitted',
      'sc_video_indexed',
      'logs_ai_bots',
      'set_id',
    ]);
    expect(sentBody).toEqual(FILLED);
    expect(keyOf(sent)).toMatch(UUID);
    expect(calls.onCreated).toHaveBeenCalledWith(C31);
  });

  it('A1408: при `F_u` — без `page_limit` и `ignore_robots`', async () => {
    await shown(F_u);
    answer('POST', CREATE_PATH, json(201, C31));
    await fill(false);
    await press(button(LAUNCH));
    const { page_limit: _limit, ignore_robots: _robots, ...rest } = FILLED;
    expect(JSON.parse(String(bodyOf(launches()[0])))).toEqual(rest);
  });

  it('A1408: два запуска подряд, каждый — после 201: у второго новый ключ', async () => {
    const calls = await shown();
    answer('POST', CREATE_PATH, json(201, C31));
    await launchWithSet();
    await launchWithSet();
    const [first, second] = launches().map(keyOf);
    expect([first, second]).toEqual([expect.stringMatching(UUID), expect.stringMatching(UUID)]);
    expect(second).not.toBe(first);
    expect(calls.onCreated).toHaveBeenCalledTimes(2);
  });

  it('A1408: все списки на пределе, строки — предельной длины из четырёхбайтных знаков: тело меньше `BODY_LIMIT_BYTES`', async () => {
    await shown();
    answer('POST', CREATE_PATH, json(201, C31));
    const lines = (count: number, length: number): string =>
      Array.from({ length: count }, () => '😀'.repeat(length)).join('\n');
    type('Приоритетные страницы', lines(LIMITS.priority_pages, LIMITS.page_length));
    type('Запросы', lines(LIMITS.queries.most, LIMITS.queries.longest));
    type('Конкуренты', lines(LIMITS.competitors.most, LIMITS.competitors.longest));
    await launchWithSet();
    const sentBody = String(bodyOf(launches()[0]));
    const parsed = JSON.parse(sentBody) as { queries: string[]; priority_pages: string[] };
    expect([parsed.priority_pages.length, parsed.queries.length]).toEqual([6, 100]);
    expect(new TextEncoder().encode(sentBody).length).toBeLessThan(BODY_LIMIT_BYTES);
  });
});

describe('A1410: 400 `audit-refused` — причины у полей', () => {
  const REASONS = [
    { field: 'domain', text: 'домен — <b>без схемы</b>' },
    { field: 'priority_pages', text: 'страница 2: адрес не с этого домена' },
    { field: 'language', text: 'язык — не из настройки' },
    { field: 'mode', text: 'режим не выбран' },
    { field: 'set_id', text: 'набор без активной версии' },
    { field: 'brand', text: 'незнакомое поле' },
    { field: null, text: 'общая причина' },
  ];

  async function refused(): Promise<void> {
    await shown();
    answer(
      'POST',
      CREATE_PATH,
      refusal(400, 'audit-refused', {
        detail: 'Аудит не создан — <i>поправьте поля</i>',
        reasons: REASONS,
      }),
    );
    type('Приоритетные страницы', '/a\n\n/b');
    await launchWithSet();
  }

  it('A1410: каждая — под своим полем по `aria-describedby`; `language` — у пары, `mode` — у режима', async () => {
    await refused();
    expect(said(field('Домен'))).toContain('домен — <b>без схемы</b>');
    expect(said(field('Приоритетные страницы'))).toContain('страница 2: адрес не с этого домена');
    expect(said(field('Страна и язык'))).toContain('язык — не из настройки');
    expect(said(group('Режим'))).toContain('режим не выбран');
    expect(said(field('Набор проверок'))).toContain('набор без активной версии');
    expect(field('Домен').getAttribute('aria-invalid')).toBe('true');
  });

  it('A1410: незнакомое и `null` — над кнопками; `detail` — в `role="status"`; разметка — текстом', async () => {
    await refused();
    const described = [...document.querySelectorAll<HTMLElement>('[aria-describedby]')].map(said);
    for (const text of ['незнакомое поле', 'общая причина']) {
      const line = screen.getByText(text);
      expect([before(field('Набор проверок'), line), before(line, button(LAUNCH))]).toEqual([
        true,
        true,
      ]);
      expect(described.filter((words) => words.includes(text))).toEqual([]);
    }
    expect(status()).toContain('Аудит не создан — <i>поправьте поля</i>');
    expect(rest()).toEqual(['незнакомое поле', 'общая причина']);
    expect(document.body.querySelector('b, i')).toBeNull();
  });

  it('A1410: фокус — на поле домена; поле страниц переписано — номер в причине совпадает со строкой', async () => {
    await refused();
    expect(document.activeElement).toBe(field('Домен'));
    expect((field('Приоритетные страницы') as HTMLTextAreaElement).value).toBe('/a\n/b');
  });

  it.each<[string, string, () => HTMLElement | undefined]>([
    ['priority_pages', 'страница 1: адрес не с этого домена', () => field('Приоритетные страницы')],
    ['mode', 'режим не выбран', () => within(group('Режим')).getAllByRole('radio')[0]],
    ['set_id', 'набор без активной версии', () => field('Набор проверок')],
  ])('A1410: причина только у `%s` — фокус на её поле', async (name, text, place) => {
    await shown();
    answer('POST', CREATE_PATH, refusedWith([{ field: name, text }]));
    await launchWithSet();
    expect(document.activeElement).toBe(place());
  });

  it('A1410: следующее нажатие — новый ключ', async () => {
    await refused();
    answer('POST', CREATE_PATH, json(201, C31));
    await press(button(LAUNCH));
    const [first, second] = launches().map(keyOf);
    expect(second).not.toBe(first);
    expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
  });
});

describe('A1412: обрыв на «Запустить» и повтор', () => {
  it('A1412: «Неизвестно, создан ли аудит» и «Повторить запрос»; повтор — тот же ключ и тело побайтно; затем 201 — в карточку', async () => {
    const calls = await shown();
    answer('POST', CREATE_PATH, dropped);
    await fill();
    await press(button(LAUNCH));
    expect(status()).toContain(UNKNOWN);
    expect(status()).toContain(NO_RESPONSE);
    expect((field('Домен') as HTMLInputElement).value).toBe('site.example.test');
    answer('POST', CREATE_PATH, json(201, C31));
    await press(button(RETRY));
    const [first, again] = launches();
    expect([keyOf(again), bodyOf(again)]).toEqual([keyOf(first), bodyOf(first)]);
    expect(calls.onCreated).toHaveBeenCalledWith(C31);
  });
});

describe('A1413: 503 `busy`, сбой `internal`, 502 прокси', () => {
  it('A1413: 503 с `Retry-After: 7` — текст сервера; повтор недоступен 7 с, затем — тем же ключом', async () => {
    await shown();
    const busy = refusal(
      503,
      'busy',
      { retry: true, detail: 'Сервис занят' },
      { 'retry-after': '7' },
    );
    answer('POST', CREATE_PATH, busy);
    await launchWithSet();
    expect(status()).toContain(UNKNOWN);
    expect(status()).toContain('Сервис занят');
    expect(button(RETRY)).toBeDisabled();
    await tick(6_999);
    expect(button(RETRY)).toBeDisabled();
    await tick(1);
    answer('POST', CREATE_PATH, json(201, C31));
    await press(button(RETRY));
    expect(new Set(launches().map(keyOf)).size).toBe(1);
  });

  it.each<[string, Reply, string]>([
    [
      'A1413: сбой `internal` — текст сервера',
      refusal(500, 'internal', { detail: 'Сбой сервиса' }),
      'Сбой сервиса',
    ],
    ['A1413: 502 прокси без тела сервиса — слова клиента', PROXY_502, BAD_GATEWAY],
  ])('%s; повтор — сразу, тем же ключом', async (_, failed, text) => {
    await shown();
    answer('POST', CREATE_PATH, failed);
    await launchWithSet();
    expect(status()).toContain(UNKNOWN);
    expect(status()).toContain(text);
    expect(button(RETRY)).toBeEnabled();
    answer('POST', CREATE_PATH, json(201, C31));
    await press(button(RETRY));
    expect(new Set(launches().map(keyOf)).size).toBe(1);
  });
});

describe('A1414: правка после обрыва', () => {
  it('A1414: правка строки запроса снимает «Повторить запрос»; «Запустить» — новый ключ и тело с правкой', async () => {
    await shown();
    answer('POST', CREATE_PATH, dropped);
    type('Запросы', 'один');
    await launchWithSet();
    expect(button(RETRY)).toBeEnabled();
    type('Запросы', 'один\nдва');
    expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
    answer('POST', CREATE_PATH, json(201, C31));
    await press(button(LAUNCH));
    const [first, second] = launches();
    expect(keyOf(second)).not.toBe(keyOf(first));
    expect((JSON.parse(String(bodyOf(second))) as { queries: string[] }).queries).toEqual([
      'один',
      'два',
    ]);
  });
});

describe('A1415: 409 `same-audit`', () => {
  const same = (audit: unknown) =>
    refusal(409, 'same-audit', { detail: 'Такой аудит уже идёт', audit });

  it('A1415: `audit.id` 17 — `detail` как есть и «Открыть аудит № 17» на карточку; поля на месте', async () => {
    const calls = await shown();
    answer('POST', CREATE_PATH, same({ id: 17, domain: 'site.example.test' }));
    type('Домен', 'site.example.test');
    await launchWithSet();
    expect(status()).toContain('Такой аудит уже идёт');
    expect(status()).not.toContain(UNKNOWN);
    await press(button('Открыть аудит № 17'));
    expect(calls.onOpen).toHaveBeenCalledWith(17);
    expect((field('Домен') as HTMLInputElement).value).toBe('site.example.test');
  });

  it.each<[string, unknown]>([
    ['A1415: `audit` без `id`', { domain: 'site.example.test' }],
    ['A1415: `id` 2^53', { id: 2 ** 53 }],
  ])('%s — без ссылки, текст на месте', async (_, audit) => {
    await shown();
    answer('POST', CREATE_PATH, same(audit));
    await launchWithSet();
    expect(status()).toContain('Такой аудит уже идёт');
    expect(screen.queryByRole('button', { name: /Открыть аудит/ })).toBeNull();
  });
});

describe('A1416: 429 `too-many-launches`', () => {
  it('A1416: `Retry-After: 125` — `detail` как есть; повтор недоступен 125 с, затем — тем же ключом и телом', async () => {
    await shown();
    const many = refusal(
      429,
      'too-many-launches',
      { retry: true, detail: 'Запусков слишком много — подождите' },
      { 'retry-after': '125' },
    );
    answer('POST', CREATE_PATH, many);
    await launchWithSet();
    expect(status()).toContain('Запусков слишком много — подождите');
    expect(status()).not.toContain(UNKNOWN);
    await tick(124_999);
    expect(button(RETRY)).toBeDisabled();
    await tick(1);
    answer('POST', CREATE_PATH, json(201, C31));
    await press(button(RETRY));
    const [first, again] = launches();
    expect([keyOf(again), bodyOf(again)]).toEqual([keyOf(first), bodyOf(first)]);
  });
});

describe('A1417: роль сменилась после чтения, ответы не по договору', () => {
  it('A1417: 400 с причиной у `ignore_robots` — `form` перечитан: вместо полей обхода — строка с причиной', async () => {
    await shown();
    answer(
      'POST',
      CREATE_PATH,
      refusedWith([{ field: 'ignore_robots', text: 'robots.txt — не ваша роль' }]),
    );
    answerForm(F_u);
    fireEvent.click(screen.getByRole('switch', { name: 'без robots.txt' }));
    await launchWithSet();
    await tick();
    expect(requests(FORM_PATH)).toHaveLength(2);
    expect(screen.getByText('Предел — 389 страниц, robots.txt соблюдается')).toBeTruthy();
    expect(screen.queryByRole('switch', { name: 'без robots.txt' })).toBeNull();
    expect(screen.getByText('robots.txt — не ваша роль')).toBeTruthy();
  });

  it.each<[string, Reply, string]>([
    [
      'A1417: 422 повтора ключа с другим телом — текст сервера',
      refusal(422, 'invalid', { detail: 'Ключ уже занят другим телом' }),
      'Ключ уже занят другим телом',
    ],
    ['A1417: 200 вместо 201 — слова клиента', json(200, C31), NOT_SERVICE],
  ])('%s над кнопками; следующее нажатие — новый ключ', async (_, answered, text) => {
    await shown();
    answer('POST', CREATE_PATH, answered);
    await launchWithSet();
    expect(status()).toContain(text);
    expect(status()).not.toContain(UNKNOWN);
    expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
    answer('POST', CREATE_PATH, json(201, C31));
    await press(button(LAUNCH));
    const [first, second] = launches().map(keyOf);
    expect(second).not.toBe(first);
  });
});

// К7: причина — у своего поля; строка A1410 называет пять полей, здесь — все поля тела `KEYS`.
describe('у каждого поля тела — своё место', () => {
  it.each<[string, () => HTMLElement]>([
    ['domain', () => field('Домен')],
    ['priority_pages', () => field('Приоритетные страницы')],
    ['queries', () => field('Запросы')],
    ['competitors', () => field('Конкуренты')],
    ['language', () => field('Страна и язык')],
    ['country', () => field('Страна и язык')],
    ['mode', () => group('Режим')],
    ['page_limit', () => field('Предел страниц')],
    ['ignore_robots', () => field('Предел страниц')],
    ['sc_sitemap_submitted', () => group('Карта сайта отправлена в Search Console')],
    ['sc_video_indexed', () => group('Видео в индексе Search Console')],
    ['logs_ai_bots', () => group('ИИ-боты по логам')],
    ['set_id', () => field('Набор проверок')],
  ])('причина у `%s` — у своего поля и фокус на нём, над кнопками её нет', async (name, place) => {
    await shown();
    answer('POST', CREATE_PATH, refusedWith([{ field: name, text: `причина поля ${name}` }]));
    await launchWithSet();
    const target = place();
    expect(said(target)).toContain(`причина поля ${name}`);
    // Фокус — на поле ввода; у группы положений — на первом положении.
    const input =
      target.getAttribute('role') === 'radiogroup'
        ? within(target).getAllByRole('radio')[0]
        : target;
    expect(document.activeElement).toBe(input);
    expect(rest()).toEqual([]);
  });
});

describe('исход на форме: пустая форма, новое нажатие, «Очистить форму»', () => {
  it('открыта без запомненного — строк исхода и «Повторить запрос» нет', async () => {
    await shown();
    expect(screen.getByRole('status').children).toHaveLength(0);
    expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
  });

  it('новое «Запустить» после отказа — прежние причины и `detail` сняты, пока запрос в пути', async () => {
    await shown();
    answer('POST', CREATE_PATH, refusedWith([{ field: 'domain', text: 'домен — без схемы' }]));
    await launchWithSet();
    const late = held(json(201, C31));
    answer('POST', CREATE_PATH, late.reply);
    await press(button(LAUNCH));
    expect([said(field('Домен')), status()]).toEqual(['', '']);
    late.release();
    await tick();
  });

  it('«Очистить форму» после отказа — строк исхода и причин нет', async () => {
    await shown();
    answer('POST', CREATE_PATH, refusedWith([{ field: null, text: 'общая причина' }]));
    await launchWithSet();
    await press(button('Очистить форму'));
    expect([status(), rest()]).toEqual(['', []]);
  });
});

describe('два нажатия в одном такте — один запрос', () => {
  it('A1409: «Запустить» дважды до отрисовки — один запрос; в пути кнопка ждёт', async () => {
    await shown();
    const late = held(json(201, C31));
    answer('POST', CREATE_PATH, late.reply);
    await choose('Набор проверок', 'Набор А, версия 3');
    act(() => {
      fireEvent.click(button(LAUNCH));
      fireEvent.click(button(LAUNCH));
    });
    await tick();
    expect(launches()).toHaveLength(1);
    expect(button(LAUNCH)).toHaveAttribute('data-loading');
    late.release();
    await tick();
  });

  it('«Повторить запрос» дважды до отрисовки — один запрос', async () => {
    await shown();
    answer('POST', CREATE_PATH, dropped);
    await launchWithSet();
    const late = held(json(201, C31));
    answer('POST', CREATE_PATH, late.reply);
    act(() => {
      fireEvent.click(button(RETRY));
      fireEvent.click(button(RETRY));
    });
    await tick();
    expect(launches()).toHaveLength(2);
    late.release();
    await tick();
  });
});
