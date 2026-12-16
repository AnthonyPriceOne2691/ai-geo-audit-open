// A1406, A1407, A1411, A1419 (Ч3.11б): форма создания аудита — чтение `form`, поля по `KEYS`, пары,
// набор, режим, отметки и параметры обхода; три строки пустой формы и сбой чтения; счётчики полей
// со строками; проверка набора до отправки. Тексты экрана — литералами спеки; имена пар — вызовом
// `Intl.DisplayNames` (`ru`) в тесте, не строкой. Часы — поддельные, «сейчас» — `NOW_FORM`.
import { fireEvent, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { AuditForm } from '../api/auditForm';
import { CREATE_PATH, F, F_u, FORM_PATH, NOW_FORM, answerForm, refusal } from '../test/auditForm';
import { press, startClock, tick } from '../test/clock';
import {
  button,
  choose,
  field,
  group,
  LAUNCH,
  open,
  optionsOf,
  pairLabel,
  RETRY,
  said,
  shown,
  type,
} from '../test/createPage';
import { answer, json, requests } from '../test/server';
import { words } from '../words';

import { clearDraft } from './draft';

/** Отметки специалиста: подпись группы и подписи положений по порядку. */
const MARKS: readonly (readonly [string, readonly string[]])[] = [
  ['Карта сайта отправлена в Search Console', ['да', 'нет', 'не отмечено']],
  ['Видео в индексе Search Console', ['да', 'нет', 'не отмечено']],
  ['ИИ-боты по логам', ['получают страницы', 'получают отказ', 'не отмечено']],
];

/** Подписи положений группы по порядку. */
const labels = (element: HTMLElement): (string | null | undefined)[] =>
  within(element)
    .getAllByRole('radio')
    .map((radio) => (radio as HTMLInputElement).labels?.[0]?.textContent);

/** Подписи вариантов списка поля по порядку. */
const options = async (name: string): Promise<(string | null)[]> =>
  (await optionsOf(name)).map((option) => option.textContent);

/** `a` стоит в документе раньше `b`. */
const before = (a: Element, b: Element): boolean =>
  (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;

const NEVER = (): Promise<Response> => new Promise<Response>(() => undefined);

beforeEach(() => {
  startClock(NOW_FORM);
  clearDraft();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('A1406: поля формы по ответу `form`', () => {
  it('A1406: при `F` — поля по порядку `KEYS`, затем набор', async () => {
    await shown();
    const order = [
      field('Домен'),
      field('Приоритетные страницы'),
      field('Запросы'),
      field('Конкуренты'),
      field('Страна и язык'),
      group('Режим'),
      field('Предел страниц'),
      screen.getByRole('switch', { name: 'без robots.txt' }),
      ...MARKS.map(([name]) => group(name)),
      field('Набор проверок'),
    ];
    order.slice(1).forEach((element, index) => {
      expect(before(order[index] as Element, element)).toBe(true);
    });
  });

  it('A1406: пары — именами браузера по-русски, по порядку `locales`', async () => {
    await shown();
    expect(await options('Страна и язык')).toEqual([pairLabel(0), pairLabel(1), pairLabel(2)]);
  });

  it('A1406: браузер без `Intl.DisplayNames` — коды пары', async () => {
    const bare = Object.assign(Object.create(Intl) as object, { DisplayNames: undefined });
    vi.stubGlobal('Intl', bare);
    await shown();
    expect(await options('Страна и язык')).toEqual(['DE — de', 'UA — uk', 'GB — en']);
  });

  it('A1406: набор — «Набор А, версия 3», описание под полем; у пустого описания — ничего', async () => {
    await shown();
    expect(await options('Набор проверок')).toEqual(['Набор А, версия 3', 'Набор Б, версия 1']);
    await choose('Набор проверок', 'Набор А, версия 3');
    expect(said(field('Набор проверок'))).toContain('Сайт целиком');
    await choose('Набор проверок', 'Набор Б, версия 1');
    expect(screen.queryByText('Сайт целиком')).toBeNull();
  });

  it('A1406: режим не выбран; отметки — «не отмечено»', async () => {
    await shown();
    expect(labels(group('Режим'))).toEqual(['Срочный', 'Экономный']);
    expect(within(group('Режим')).queryByRole('radio', { checked: true })).toBeNull();
    for (const [name, values] of MARKS) {
      expect(labels(group(name))).toEqual(values);
      const checked = within(group(name)).getByRole('radio', { checked: true });
      expect((checked as HTMLInputElement).labels?.[0]?.textContent).toBe('не отмечено');
    }
  });

  it('A1406: подписи под пустыми запросами и конкурентами; со строкой — подписи нет', async () => {
    await shown();
    expect(said(field('Запросы'))).toContain('не заданы — возьмутся из шаблонов настроек');
    expect(said(field('Конкуренты'))).toContain('не заданы — возьмутся из ответов платформ');
    type('Запросы', 'аудит сайта');
    type('Конкуренты', 'b.example.test');
    expect(screen.queryByText('не заданы — возьмутся из шаблонов настроек')).toBeNull();
    expect(screen.queryByText('не заданы — возьмутся из ответов платформ')).toBeNull();
  });

  it('A1406: строки из одних пробелов — поле пусто, подпись на месте', async () => {
    await shown();
    type('Запросы', ' \n\t');
    expect(said(field('Запросы'))).toContain('не заданы — возьмутся из шаблонов настроек');
  });
});

describe('A1406: параметры обхода и разметка', () => {
  it('A1406: при `F` — выбор предела с `page_limit` и выключенный «без robots.txt»', async () => {
    await shown();
    expect((field('Предел страниц') as HTMLInputElement).value).toBe('389');
    expect(await options('Предел страниц')).toEqual(['263', '389', '911']);
    expect(screen.getByRole('switch', { name: 'без robots.txt' })).not.toBeChecked();
    expect(screen.queryByText('Предел — 389 страниц, robots.txt соблюдается')).toBeNull();
  });

  it('A1406: при `F_u` — строка «Предел — N страниц, robots.txt соблюдается», полей обхода нет', async () => {
    await shown(F_u);
    expect(screen.getByText('Предел — 389 страниц, robots.txt соблюдается')).toBeTruthy();
    expect(screen.queryByRole('textbox', { name: 'Предел страниц' })).toBeNull();
    expect(screen.queryByRole('switch', { name: 'без robots.txt' })).toBeNull();
  });

  it.each<[number, string]>([
    [1, 'Предел — 1 страница, robots.txt соблюдается'],
    [3, 'Предел — 3 страницы, robots.txt соблюдается'],
    [11, 'Предел — 11 страниц, robots.txt соблюдается'],
    [21, 'Предел — 21 страница, robots.txt соблюдается'],
    [112, 'Предел — 112 страниц, robots.txt соблюдается'],
    [389, 'Предел — 389 страниц, robots.txt соблюдается'],
  ])('A1406: `F_u` с `page_limit` %i — «%s»', async (limit, line) => {
    await shown({ ...F_u, limits: { ...F_u.limits, page_limit: limit } });
    expect(screen.getByText(line)).toBeTruthy();
  });

  it('A1406: разметка в имени и описании набора — текстом, элемента в DOM нет', async () => {
    const name = '<b>Набор</b> Б';
    const description = '<img src=x onerror=alert(1)>';
    const marked: AuditForm = {
      ...F,
      sets: [
        { id: 4, name: 'Набор А', description: 'Сайт целиком', version: 3 },
        { id: 9, name, description, version: 1 },
      ],
    };
    await shown(marked);
    await choose('Набор проверок', `${name}, версия 1`);
    expect((field('Набор проверок') as HTMLInputElement).value).toBe(`${name}, версия 1`);
    expect(screen.getByText(description)).toBeTruthy();
    expect(document.body.querySelector('b, img')).toBeNull();
  });
});

describe('A1411: пустая форма', () => {
  it.each<[string, AuditForm, string]>([
    [
      'A1411: наборов нет',
      { ...F, sets: [] },
      'Нет наборов с действующей версией — набор публикует Руководитель или Админ в разделе наборов',
    ],
    [
      'A1411: пар нет',
      { ...F, locales: [] },
      'Список стран и языков пуст — его задаёт Админ в настройках',
    ],
    [
      'A1411: пары не читаются',
      { ...F, locales: null },
      'Список стран и языков в настройках не читается — его поправит Админ',
    ],
  ])('%s — строка договора, «Запустить» недоступна', async (_, form, line) => {
    await shown(form);
    expect(screen.getByText(line)).toBeTruthy();
    expect(button(LAUNCH)).toBeDisabled();
  });

  it('A1411: ответа `form` ещё нет — «Запустить» недоступна, полей нет', async () => {
    answer('GET', FORM_PATH, NEVER);
    open();
    await tick();
    expect(button(LAUNCH)).toBeDisabled();
    expect(screen.queryByRole('textbox', { name: 'Домен' })).toBeNull();
  });
});

describe('A1411: сбой чтения `form`', () => {
  it('A1411: обрыв чтения — слова клиента и «Повторить запрос», полей нет; повтор — один запрос', async () => {
    answer('GET', FORM_PATH, () => {
      throw new TypeError('Failed to fetch');
    });
    open();
    await tick();
    expect(screen.getByRole('status').textContent).toBe(words.api.noResponse);
    expect(screen.queryByRole('textbox', { name: 'Домен' })).toBeNull();
    answerForm();
    fireEvent.click(button(RETRY));
    fireEvent.click(button(RETRY));
    await tick();
    expect(requests(FORM_PATH)).toHaveLength(2);
    expect(field('Домен')).toBeTruthy();
  });

  it('A1411: 409 `too-many-sets` — текст сервера и «Повторить запрос», полей нет', async () => {
    const detail =
      'Действующих наборов больше 200 — форма их не покажет: лишние отправляет в архив Руководитель или Админ в разделе наборов';
    answer('GET', FORM_PATH, refusal(409, 'too-many-sets', { detail }));
    open();
    await tick();
    expect(screen.getByRole('status').textContent).toBe(detail);
    expect(button(RETRY)).toBeEnabled();
    expect(screen.queryByRole('textbox', { name: 'Домен' })).toBeNull();
  });

  it('503 `busy` чтения с `Retry-After: 7` — повтор недоступен 7 с', async () => {
    answer('GET', FORM_PATH, refusal(503, 'busy', { retry: true }, { 'retry-after': '7' }));
    open();
    await tick();
    expect(button(RETRY)).toBeDisabled();
    await tick(6_999);
    expect(button(RETRY)).toBeDisabled();
    await tick(1);
    expect(button(RETRY)).toBeEnabled();
  });

  it('ответ не того вида — слова клиента «ответил не сервис» и «Повторить запрос»', async () => {
    answer('GET', FORM_PATH, json(200, { sets: 'нет' }));
    open();
    await tick();
    expect(screen.getByRole('status').textContent).toBe(words.api.notService);
    expect(button(RETRY)).toBeEnabled();
  });
});

describe('A1419: счётчики полей со строками', () => {
  const crit = (element: HTMLElement): boolean =>
    (element.getAttribute('style') ?? '').includes('var(--audit-crit)');

  it('A1419: на одну больше `priority_pages`, конкурентов три, на один больше `queries.most`', async () => {
    await shown();
    type('Приоритетные страницы', ['/1', '/2', '/3', '/4', '/5', '/6', '/7'].join('\n'));
    type('Конкуренты', 'a.test\nb.test\n\nc.test');
    type('Запросы', Array.from({ length: 101 }, (_, n) => `запрос ${String(n)}`).join('\n'));
    const pages = screen.getByText('страниц 7 из 6 — больше предела');
    const competitors = screen.getByText('конкурентов 3 из 8');
    const queries = screen.getByText('запросов 101 из 100 — больше предела');
    expect([crit(pages), crit(competitors), crit(queries)]).toEqual([true, false, true]);
    expect(said(field('Приоритетные страницы'))).toContain('страниц 7 из 6 — больше предела');
  });

  it('A1419: на пределе — без «больше предела»; сверх предела запуск не закрыт — судит сервер', async () => {
    await shown();
    type('Приоритетные страницы', ['/1', '/2', '/3', '/4', '/5', '/6'].join('\n'));
    expect(crit(screen.getByText('страниц 6 из 6'))).toBe(false);
    type('Приоритетные страницы', ['/1', '/2', '/3', '/4', '/5', '/6', '/7'].join('\n'));
    answer('POST', CREATE_PATH, NEVER);
    await choose('Набор проверок', 'Набор А, версия 3');
    await press(button(LAUNCH));
    expect(requests(CREATE_PATH)).toHaveLength(1);
  });
});

describe('A1407: до отправки форма проверяет только набор', () => {
  it('A1407: «Запустить» без набора — «Выберите набор проверок» у поля набора, запроса нет', async () => {
    await shown();
    await press(button(LAUNCH));
    expect(said(field('Набор проверок'))).toBe('Выберите набор проверок');
    expect(requests(CREATE_PATH)).toHaveLength(0);
    await choose('Набор проверок', 'Набор А, версия 3');
    expect(screen.queryByText('Выберите набор проверок')).toBeNull();
  });

  it('A1407: с набором — в теле `["один", "два"]`, поле переписано двумя строками', async () => {
    await shown();
    answer('POST', CREATE_PATH, NEVER);
    type('Запросы', ['один', '', ' \t', 'два'].join('\n'));
    await choose('Набор проверок', 'Набор А, версия 3');
    await press(button(LAUNCH));
    const [sent] = requests(CREATE_PATH);
    expect((JSON.parse(String(sent?.init.body)) as { queries: string[] }).queries).toEqual([
      'один',
      'два',
    ]);
    expect((field('Запросы') as HTMLTextAreaElement).value).toBe('один\nдва');
  });
});
