// Экран «Справочник проверок» на подменном `fetch` (A1650–A1659): справочник Ф, карточка, правка с
// «было — станет», отказы записи и двойное нажатие. Тексты — литералами спеки и слов экрана: порчу
// слова тест видит (L36, L317). Отказы записи — телами по таблице видов договора Ч2.3.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest';

import type { Reference } from '../api/reference';
import { App } from '../App';
import { reply, sample } from '../test/contract';
import { answerSections } from '../test/frame';
import {
  answerReference,
  CARD_92,
  CONFLICT,
  NOT_LOADED_F,
  PERMISSION,
  REFERENCE_2,
  REFERENCE_F,
  REFERENCE_PATH,
  REJECTED,
  REPORT_F,
  TOO_MANY_CHANGES,
} from '../test/reference';
import { renderWithProviders } from '../test/render';
import { answer, json, requests, type Reply } from '../test/server';
import { ME_A, S, signIn } from '../test/session';
import { openAt } from '../test/shell';
import classes from '../theme/table.module.css';

import { ReferencePage } from './ReferencePage';

const TITLE = 'Справочник проверок';
const PREVIEW = '/api/reference/preview';
const CHANGES = '/api/reference/changes';
const CARD = '/api/reference/checks/92';
const EDIT = 'Изменить';
const CHECK = 'Проверить изменения';
const SAVE = 'Сохранить';
const COLUMNS = [
  'Код',
  'Блок',
  'Проверка',
  'Способ',
  'Охват',
  'Важность',
  'Область',
  'Доля',
  'Пороги',
];
const ROWS_F = [
  ['91', 'Блок А', 'Образец первый', 'Правила', 'проверяет', 'Критично', 'сайт', '—', '—'],
  [
    '92',
    'Блок Б',
    'Образец второй',
    'Внешние данные',
    'частично',
    'Важно',
    'все страницы',
    '7 %',
    'max_seconds: 4 с (0,5–90)',
  ],
  [
    '93',
    'Блок Б',
    'Образец третий',
    'Правила и ИИ',
    'проверяет',
    'Низкий приоритет',
    'выборка',
    '11,5 %',
    'max_megabytes: 2,75 МБ (0,25–40)',
  ],
  [
    '94',
    'Блок В',
    'Образец четвёртый',
    'Ответы ИИ-платформ',
    'Нет данных',
    'Важно',
    'приоритетные страницы',
    '6 %',
    '—',
  ],
];

const region = (): Promise<HTMLElement> => screen.findByRole('region', { name: TITLE });
const button = (name: string): HTMLElement => screen.getByRole('button', { name });
const field = (name: string): HTMLElement => screen.getByRole('textbox', { name });
const importance = (code: string): HTMLElement =>
  screen.getByRole('combobox', { name: `${code} · Важность` });
const bodyOf = (path: string, at = 0): unknown =>
  JSON.parse(String(requests(path)[at]?.init.body ?? 'null'));

/** Строки тела таблицы — текстами ячеек, когда пришли данные. */
async function rows(): Promise<string[][]> {
  const table = await within(await region()).findByRole('table');
  return within(table)
    .getAllByRole('row')
    .slice(1)
    .map((row) =>
      within(row)
        .getAllByRole('cell')
        .map((cell) => cell.textContent ?? ''),
    );
}

/** Экран с правом правки или без, справочник — ответом `body`. */
async function mount(canEdit = true, body = REFERENCE_F): Promise<UserEvent> {
  const user = userEvent.setup();
  answerReference(body);
  renderWithProviders(<ReferencePage canEdit={canEdit} />);
  await rows();
  return user;
}

/** Поле — заново значением `value`, как пишет человек. */
async function retype(user: UserEvent, name: string, value: string): Promise<void> {
  await user.clear(field(name));
  await user.type(field(name), value);
}

/** Правка Т11: у 92 важность «Критично» и доля «8,25» — с экрана, через запятую. */
async function editTwo(user: UserEvent): Promise<void> {
  await user.click(button(EDIT));
  await user.selectOptions(importance('92'), 'critical');
  await retype(user, '92 · Доля', '8,25');
}

/** Правка Т11 и предпросмотр с ответом `REPORT_F`. */
async function previewed(user: UserEvent): Promise<void> {
  await editTwo(user);
  answer('POST', PREVIEW, json(200, REPORT_F));
  await user.click(button(CHECK));
  await screen.findByText(REPORT_F.lines[0] ?? '');
}

/** Ответ, что ждёт знака теста: запрос в пути, пока тест не отпустит. */
function held(then: Reply): { reply: Reply; release: () => void } {
  let release = (): void => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  return { reply: (seen) => gate.then(() => then(seen)), release };
}

const RETRY = 'Повторить';
const CARD_93_PATH = '/api/reference/checks/93';
const CARD_93 = { ...CARD_92, code: '93', name: 'Образец третий', norm: 'Норма образца 93' };

const TWO = {
  expected: 1,
  changes: [
    { code: '92', field: 'importance', value: 'critical' },
    { code: '92', field: 'share_percent', value: '8.25' },
  ],
};

describe('A1650, A1651: таблица и карточка', () => {
  it('A1650 К1: редакция из файла, колонки, строки по месту, прочерк доли у 91, порог «4 с (0,5–90)»', async () => {
    await mount(false);
    const section = await region();
    expect(within(section).getByText('Редакция 1 · из файла от 30.11.2026')).toBeInTheDocument();
    const head = within(section).getAllByRole('columnheader');
    expect(head.map((cell) => cell.textContent)).toEqual(COLUMNS);
    expect(await rows()).toEqual(ROWS_F);
  });

  it('A1650 К1: на телефоне строка — ярусами: у ячейки подпись её колонки', async () => {
    await mount(false);
    const section = await region();
    expect(classes.table).toMatch(/\S/);
    expect(within(section).getByRole('table')).toHaveClass(String(classes.table));
    const cells = within(section)
      .getAllByRole('row')
      .slice(1)
      .map((row) => within(row).getAllByRole('cell'));
    for (const row of cells) {
      expect(row.map((cell) => cell.getAttribute('data-label'))).toEqual(COLUMNS);
    }
  });

  it('A1651 К2: карточка 92 — норма, ошибка, рекомендация текстом, разметка не исполнена; «Закрыть» — таблица на месте', async () => {
    answer('GET', CARD, json(200, CARD_92));
    const user = await mount(false);
    await user.click(button('92'));
    const card = await screen.findByRole('region', { name: 'Карточка проверки 92' });
    expect(await within(card).findByText(CARD_92.norm)).toBeInTheDocument();
    expect(within(card).getByText(CARD_92.error)).toBeInTheDocument();
    expect(within(card).getByText(CARD_92.recommendation)).toBeInTheDocument();
    expect(within(card).getByRole('heading', { level: 2 }).textContent).toBe('92 · Образец второй');
    expect(card.querySelector('b')).toBeNull();
    await user.click(within(card).getByRole('button', { name: 'Закрыть' }));
    expect(screen.queryByRole('region', { name: 'Карточка проверки 92' })).toBeNull();
    expect(await rows()).toEqual(ROWS_F);
    expect(requests(CARD)).toHaveLength(1);
  });

  it('A1651 К2: две карточки подряд — у каждой свои тексты, чужих нет и до ответа', async () => {
    answer('GET', CARD, json(200, CARD_92));
    const second = held(json(200, CARD_93));
    answer('GET', CARD_93_PATH, second.reply);
    const user = await mount(false);
    await user.click(button('92'));
    const first = await screen.findByRole('region', { name: 'Карточка проверки 92' });
    expect(await within(first).findByText(CARD_92.norm)).toBeInTheDocument();
    await user.click(within(first).getByRole('button', { name: 'Закрыть' }));
    await user.click(button('93'));
    const card = await screen.findByRole('region', { name: 'Карточка проверки 93' });
    expect(within(card).queryByText(CARD_92.norm)).toBeNull();
    second.release();
    expect(await within(card).findByText(CARD_93.norm)).toBeInTheDocument();
    expect(within(card).getByRole('heading', { level: 2 }).textContent).toBe('93 · Образец третий');
    expect(requests(CARD_93_PATH)).toHaveLength(1);
  });
});

describe('A1650: откуда редакция и пределы порога', () => {
  it('A1650 К1: редакция правкой — «правка от» с датой и временем', async () => {
    await mount(false, REFERENCE_2);
    const line = within(await region()).getByText(/^Редакция 2 · /);
    expect(line.textContent).toMatch(/^Редакция 2 · правка от 14\.12\.2026, \d{2}:\d{2}$/);
  });

  it('A1650 К1: редакция из файла без даты файла — «из файла» с датой и временем загрузки', async () => {
    const body: Reference = {
      ...REFERENCE_F,
      revision: {
        number: 3,
        source: 'file',
        created_at: '2026-12-14T12:00:00Z',
        source_date: null,
      },
    };
    await mount(false, body);
    const line = within(await region()).getByText(/^Редакция 3 · /);
    expect(line.textContent).toMatch(/^Редакция 3 · из файла от 14\.12\.2026, \d{2}:\d{2}$/);
  });

  it('A1650 К1: правка с датой файла в ответе — всё равно «правка от»', async () => {
    const body: Reference = {
      ...REFERENCE_2,
      revision: {
        number: 2,
        source: 'edit',
        created_at: '2026-12-14T12:00:00Z',
        source_date: '2026-11-30',
      },
    };
    await mount(false, body);
    const line = within(await region()).getByText(/^Редакция 2 · /);
    expect(line.textContent).toMatch(/^Редакция 2 · правка от 14\.12\.2026, \d{2}:\d{2}$/);
  });

  it('A1650 К1: пределы порога без слова единицы — без хвостового пробела', async () => {
    const body: Reference = {
      ...REFERENCE_F,
      words: { ...REFERENCE_F.words, unit: { ...REFERENCE_F.words.unit, s: '' } },
    };
    const user = await mount(true, body);
    await user.click(button(EDIT));
    const hint = field('92 · max_seconds').getAttribute('aria-describedby') ?? '';
    const said = hint.split(' ').map((id) => document.getElementById(id)?.textContent);
    expect(said).toContain('0,5–90');
  });
});

describe('сверх спеки: до ответа и сбой чтения — UI_RULES «Отказы на экране»', () => {
  it('сверх спеки: справочник до ответа — «Спрашиваем справочник…» без «Повторить»; сбой — текст ответа и «Повторить»; повтор — один запрос', async () => {
    const user = userEvent.setup();
    answer('GET', REFERENCE_PATH, reply(sample('proxy-bad-gateway')));
    renderWithProviders(<ReferencePage canEdit={false} />);
    expect(screen.getByRole('status')).toHaveTextContent('Спрашиваем справочник…');
    expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
    const section = await region();
    const said = await within(section).findByText('Сервис временно недоступен — повторите позже');
    expect(said).toHaveAttribute('role', 'status');
    expect(within(section).queryByText(/^Не обновилось/)).toBeNull();
    const again = held(json(200, REFERENCE_F));
    answer('GET', REFERENCE_PATH, again.reply);
    await user.click(within(section).getByRole('button', { name: RETRY }));
    const retry = within(section).getByRole('button', { name: RETRY });
    await waitFor(() => expect(retry).toHaveAttribute('data-loading', 'true'));
    expect(said).toHaveTextContent('Сервис временно недоступен — повторите позже');
    again.release();
    expect(await rows()).toEqual(ROWS_F);
    expect(requests(REFERENCE_PATH)).toHaveLength(2);
    expect(within(section).queryByRole('button', { name: RETRY })).toBeNull();
  });
});

describe('сверх спеки: карточка до ответа и её сбой — UI_RULES «Отказы на экране»', () => {
  it('сверх спеки: карточка до ответа — «Спрашиваем справочник…» без «Повторить»', async () => {
    const card = held(json(200, CARD_92));
    answer('GET', CARD, card.reply);
    const user = await mount(false);
    await user.click(button('92'));
    const view = await screen.findByRole('region', { name: 'Карточка проверки 92' });
    expect(within(view).getByRole('status')).toHaveTextContent('Спрашиваем справочник…');
    expect(within(view).queryByRole('button', { name: RETRY })).toBeNull();
    card.release();
    expect(await within(view).findByText(CARD_92.norm)).toBeInTheDocument();
    expect(within(view).queryByRole('button', { name: RETRY })).toBeNull();
  });

  it('сверх спеки: 404 карточки — текст ответа и «Повторить»; повтор — один запрос; после удачи «Повторить» нет', async () => {
    answer('GET', CARD, reply(sample('not-found')));
    const user = await mount(false);
    await user.click(button('92'));
    const card = await screen.findByRole('region', { name: 'Карточка проверки 92' });
    expect(await within(card).findByText('Такого адреса нет')).toBeInTheDocument();
    const again = held(json(200, CARD_92));
    answer('GET', CARD, again.reply);
    await user.click(within(card).getByRole('button', { name: RETRY }));
    const retry = within(card).getByRole('button', { name: RETRY });
    await waitFor(() => expect(retry).toHaveAttribute('data-loading', 'true'));
    expect(within(card).getByText('Такого адреса нет')).toBeInTheDocument();
    again.release();
    expect(await within(card).findByText(CARD_92.norm)).toBeInTheDocument();
    expect(requests(CARD)).toHaveLength(2);
    expect(within(card).queryByRole('button', { name: RETRY })).toBeNull();
  });

  it('сверх спеки: карточка со сбоем «занято» закрыта и открыта снова — новый запрос сразу, «Спрашиваем справочник…» без «Повторить»', async () => {
    answer('GET', CARD, reply(sample('busy')));
    const user = await mount(false);
    await user.click(button('92'));
    expect(await screen.findByRole('button', { name: RETRY })).toBeInTheDocument();
    await user.click(button('Закрыть'));
    const card = held(json(200, CARD_92));
    answer('GET', CARD, card.reply);
    await user.click(button('92'));
    expect(screen.getByText('Спрашиваем справочник…')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
    card.release();
    expect(await screen.findByText(CARD_92.norm)).toBeInTheDocument();
    expect(requests(CARD)).toHaveLength(2);
  });

  it('сверх спеки: у 92 сбой, без «Закрыть» нажата 93 — до её ответа «Спрашиваем справочник…», сбоя 92 и «Повторить» нет', async () => {
    answer('GET', CARD, reply(sample('not-found')));
    const second = held(json(200, CARD_93));
    answer('GET', CARD_93_PATH, second.reply);
    const user = await mount(false);
    await user.click(button('92'));
    const first = await screen.findByRole('region', { name: 'Карточка проверки 92' });
    expect(await within(first).findByText('Такого адреса нет')).toBeInTheDocument();
    await user.click(button('93'));
    const card = await screen.findByRole('region', { name: 'Карточка проверки 93' });
    expect(within(card).getByRole('status')).toHaveTextContent('Спрашиваем справочник…');
    expect(within(card).queryByText('Такого адреса нет')).toBeNull();
    expect(within(card).queryByRole('button', { name: RETRY })).toBeNull();
    second.release();
    expect(await within(card).findByText(CARD_93.norm)).toBeInTheDocument();
  });
});

describe('сверх спеки: сбой перечитывания при показанных данных — UI_RULES «Отказы на экране»', () => {
  const UNAVAILABLE = 'Сервис временно недоступен — повторите позже';
  const STALE = `Не обновилось: ${UNAVAILABLE} — последнее обновление в 16:20`;
  const AGAIN = 'Повторить запрос';
  /** Часы экрана — местным временем: на строке время прежнего ответа, а не сбоя. */
  const clock = (minutes: number): void => {
    vi.setSystemTime(new Date(2026, 11, 14, 16, minutes, 5));
  };

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    clock(20);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('сверх спеки: запись прошла, перечитывание — сбой: «Не обновилось…» со временем прежнего ответа, прежняя таблица на месте; повтор — один запрос, удача строку снимает', async () => {
    const user = await mount();
    expect(screen.queryByRole('button', { name: AGAIN })).toBeNull();
    await previewed(user);
    answer('POST', CHANGES, json(200, REPORT_F));
    answer('GET', REFERENCE_PATH, reply(sample('proxy-bad-gateway')));
    clock(25);
    await user.click(button(SAVE));
    const said = await screen.findByText(STALE);
    expect(said.closest('[role="status"]')).not.toBeNull();
    expect(screen.getByText('Сохранено: редакция 2')).toBeInTheDocument();
    expect(await rows()).toEqual(ROWS_F);
    expect(requests(REFERENCE_PATH)).toHaveLength(2);

    const again = held(json(200, REFERENCE_2));
    answer('GET', REFERENCE_PATH, again.reply);
    const retry = button(AGAIN);
    act(() => {
      retry.click();
      retry.click();
    });
    await waitFor(() => expect(retry).toBeDisabled());
    expect(screen.getByText(STALE)).toBeInTheDocument();
    expect(requests(REFERENCE_PATH)).toHaveLength(3);
    again.release();
    await waitFor(() => expect(screen.queryByText(/^Не обновилось/)).toBeNull());
    expect(screen.queryByRole('button', { name: AGAIN })).toBeNull();
    expect((await rows())[1]?.slice(5, 8)).toEqual(['Критично', 'все страницы', '8,25 %']);
  });

  it('сверх спеки: «Обновить» после «Запись могла пройти», перечитывание — сбой: отказ снят, «Не обновилось…» на его месте', async () => {
    const user = await mount();
    await previewed(user);
    answer('POST', CHANGES, reply(sample('unavailable')));
    await user.click(button(SAVE));
    const alert = await screen.findByRole('alert');
    answer('GET', REFERENCE_PATH, reply(sample('proxy-bad-gateway')));
    await user.click(within(alert).getByRole('button', { name: 'Обновить' }));
    expect(await screen.findByText(STALE)).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(await rows()).toEqual(ROWS_F);
  });

  it('сверх спеки: открытая карточка, перечитывание — сбой: тексты на месте, «Не обновилось…» в карточке', async () => {
    answer('GET', CARD, json(200, CARD_92));
    const user = await mount();
    await user.click(button('92'));
    const card = await screen.findByRole('region', { name: 'Карточка проверки 92' });
    expect(await within(card).findByText(CARD_92.norm)).toBeInTheDocument();
    expect(within(card).queryByRole('button', { name: AGAIN })).toBeNull();
    await previewed(user);
    answer('POST', CHANGES, json(200, REPORT_F));
    answerReference(REFERENCE_2);
    answer('GET', CARD, reply(sample('proxy-bad-gateway')));
    await user.click(button(SAVE));
    expect(await within(card).findByText(STALE)).toBeInTheDocument();
    expect(within(card).getByText(CARD_92.norm)).toBeInTheDocument();
    expect(screen.getAllByText(/^Не обновилось/)).toHaveLength(1);
  });
});

describe('A1652, A1653: пустой справочник и право правки', () => {
  it('A1652 К3: справочник не загружен — строка «не загружен», нет таблицы и «Изменить»', async () => {
    answerReference(NOT_LOADED_F);
    renderWithProviders(<ReferencePage canEdit />);
    const section = await region();
    const line = await within(section).findByText('Справочник не загружен — его загружает инженер');
    expect(line).toHaveAttribute('role', 'status');
    expect(within(section).queryByRole('table')).toBeNull();
    expect(within(section).queryByRole('button', { name: EDIT })).toBeNull();
  });

  const ME_M = {
    ...ME_A,
    id: 2,
    email: 'm@example.test',
    role: 'manager',
    rights: ['costs', 'settings'],
  };
  const ME_U = { ...ME_A, id: 3, email: 'u@example.test', role: 'user', rights: [] };
  const ME_US = { ...ME_U, id: 4, email: 'us@example.test', rights: ['settings'] };

  it.each([
    ['Админ', ME_A, true],
    ['Руководитель', ME_M, true],
    ['Юзер с личным правом', ME_US, true],
    ['Юзер', ME_U, false],
  ] as const)('A1653 К4: %s — «Изменить» есть: %s; таблица та же', async (_, me, can) => {
    onTestFinished(() => openAt('/'));
    answerSections(REFERENCE_F);
    signIn(json(200, me));
    openAt('/reference');
    render(<App />);
    expect(await rows()).toEqual(ROWS_F);
    const edit = within(await region()).queryByRole('button', { name: EDIT });
    expect(edit !== null).toBe(can);
  });

  it('A1653 К4: важность — выбором из трёх слов ответа, доля и порог — полем', async () => {
    const user = await mount();
    expect(screen.queryByRole('combobox')).toBeNull();
    await user.click(button(EDIT));
    const options = within(importance('92')).getAllByRole('option');
    expect(options.map((option) => option.textContent)).toEqual([
      'Критично',
      'Важно',
      'Низкий приоритет',
    ]);
    expect(importance('92')).toHaveValue('important');
    expect(field('92 · Доля')).toHaveValue('7');
    expect(field('92 · max_seconds')).toHaveValue('4');
    expect(field('92 · max_seconds')).toHaveAccessibleDescription('0,5–90 с');
    expect(screen.queryByRole('textbox', { name: '91 · Доля' })).toBeNull();
  });
});

describe('A1654: проверка до отправки', () => {
  it('A1654 К5: доля 0 и порог за пределом — подпись под полем, «Проверить» выключена, запросов нет', async () => {
    const user = await mount();
    await user.click(button(EDIT));
    await retype(user, '92 · Доля', '0');
    expect(field('92 · Доля')).toHaveAccessibleDescription('Доля — больше 0 и не больше 100');
    await retype(user, '92 · max_seconds', '90,5');
    expect(screen.getByText('Вне пределов: от 0,5 до 90 с')).toBeInTheDocument();
    await retype(user, '93 · Доля', '1.2.3');
    expect(
      screen.getByText('Нужно число: цифры и точка или запятая, без знака и пробелов'),
    ).toBeInTheDocument();
    expect(button(CHECK)).toBeDisabled();
    await user.click(button(CHECK));
    expect(requests(PREVIEW)).toHaveLength(0);
  });

  it('A1654 К5: «0,5», переписанное с экрана, — годно, в теле 0.5; доля назад к 7 — не правка', async () => {
    const user = await mount();
    await user.click(button(EDIT));
    expect(button(CHECK)).toBeDisabled();
    await retype(user, '92 · Доля', '8');
    await retype(user, '92 · Доля', '7');
    expect(button(CHECK)).toBeDisabled();
    await retype(user, '92 · max_seconds', '0,5');
    expect(button(CHECK)).toBeEnabled();
    answer('POST', PREVIEW, json(200, REPORT_F));
    await user.click(button(CHECK));
    await waitFor(() => expect(requests(PREVIEW)).toHaveLength(1));
    expect(bodyOf(PREVIEW)).toEqual({
      expected: 1,
      changes: [{ code: '92', field: 'param:max_seconds', value: '0.5' }],
    });
  });
});

describe('A1655: предпросмотр, запись и отмена', () => {
  it('A1655 К6: «Проверить» — тело с правками по порядку, строки «было — станет», записи нет', async () => {
    const user = await mount();
    await previewed(user);
    const items = screen.getAllByRole('listitem').map((item) => item.textContent);
    expect(items).toEqual(REPORT_F.lines);
    expect(bodyOf(PREVIEW)).toEqual(TWO);
    expect(requests(CHANGES)).toHaveLength(0);
    expect(field('92 · Доля')).toBeDisabled();
    await user.click(button('Вернуться к правке'));
    expect(screen.queryAllByRole('listitem')).toHaveLength(0);
    expect(field('92 · Доля')).toBeEnabled();
    expect(field('92 · Доля')).toHaveValue('8,25');
  });

  it('A1655 A1658 К6 К9: «Сохранить» — один запрос записи, «Сохранено: редакция 2», таблица перечитана; до записи и после новой правки строки нет', async () => {
    const user = await mount();
    expect(screen.queryByRole('status')).toBeNull();
    await previewed(user);
    answer('POST', CHANGES, json(200, REPORT_F));
    answerReference(REFERENCE_2);
    await user.click(button(SAVE));
    expect(await screen.findByRole('status')).toHaveTextContent('Сохранено: редакция 2');
    await within(await region()).findByText(/^Редакция 2 · правка от/);
    expect(requests(CHANGES)).toHaveLength(1);
    expect(bodyOf(CHANGES)).toEqual(TWO);
    expect(requests(REFERENCE_PATH)).toHaveLength(2);
    expect((await rows())[1]?.slice(5, 8)).toEqual(['Критично', 'все страницы', '8,25 %']);
    expect(screen.queryByRole('textbox')).toBeNull();
    await user.click(button(EDIT));
    expect(screen.queryByRole('status')).toBeNull();
    await user.click(button('Отменить'));
    expect(screen.queryByRole('status')).toBeNull();
  });

  it('A1655 К6: «Отменить» — правки сброшены без запросов', async () => {
    const user = await mount();
    await editTwo(user);
    const before = requests().length;
    await user.click(button('Отменить'));
    expect(requests()).toHaveLength(before);
    expect(screen.queryByRole('textbox')).toBeNull();
    await user.click(button(EDIT));
    expect(field('92 · Доля')).toHaveValue('7');
    expect(importance('92')).toHaveValue('important');
    expect(button(CHECK)).toBeDisabled();
  });

  it('A1655 К6: «Отменить» после отказа — отказ снят, запросов нет', async () => {
    const user = await mount();
    await editTwo(user);
    answer('POST', PREVIEW, json(400, REJECTED));
    await user.click(button(CHECK));
    await screen.findByRole('alert');
    const before = requests().length;
    await user.click(button('Отменить'));
    expect(screen.queryByRole('alert')).toBeNull();
    expect(requests()).toHaveLength(before);
  });
});

describe('A1656, A1657: отказы записи', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('A1656 К7: 409 conflict — текст, «Правки не сохранены»; «Обновить» — новое чтение, правок нет', async () => {
    const user = await mount();
    await previewed(user);
    answer('POST', CHANGES, json(409, CONFLICT));
    await user.click(button(SAVE));
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText(CONFLICT.detail)).toBeInTheDocument();
    expect(within(alert).getByText('Правки не сохранены')).toBeInTheDocument();
    answerReference(REFERENCE_2);
    await user.click(within(alert).getByRole('button', { name: 'Обновить' }));
    await within(await region()).findByText(/^Редакция 2 · правка от/);
    expect(requests(REFERENCE_PATH)).toHaveLength(2);
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.queryByRole('textbox')).toBeNull();
    expect(button(EDIT)).toBeEnabled();
  });

  it('A1657 К8: 400 rejected — все причины списком, поля на месте', async () => {
    const user = await mount();
    await editTwo(user);
    answer('POST', PREVIEW, json(400, REJECTED));
    await user.click(button(CHECK));
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText(REJECTED.detail)).toBeInTheDocument();
    const reasons = within(alert)
      .getAllByRole('listitem')
      .map((item) => item.textContent);
    expect(reasons).toEqual(['Причина образца первая', 'Причина образца вторая']);
    expect(field('92 · Доля')).toHaveValue('8,25');
    expect(field('92 · Доля')).toBeEnabled();
    expect(importance('92')).toHaveValue('critical');
  });

  it('A1657 К8: 429 too-many-changes, Retry-After 120 — срок в минутах, «Сохранить» до срока выключена, после — нажимается', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    answerReference(REFERENCE_F);
    renderWithProviders(<ReferencePage canEdit />);
    await rows();
    await previewed(user);
    answer('POST', CHANGES, json(429, TOO_MANY_CHANGES, { 'retry-after': '120' }));
    await user.click(button(SAVE));
    expect(await screen.findByRole('alert')).toHaveTextContent(TOO_MANY_CHANGES.detail);
    expect(screen.getByRole('timer').textContent).toBe('Можно снова через 2 мин');
    expect(within(screen.getByRole('alert')).queryByRole('timer')).toBeNull();
    expect(button(SAVE)).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(61_000));
    expect(screen.getByRole('timer').textContent).toBe('Можно снова через 1 мин');
    await act(() => vi.advanceTimersByTimeAsync(58_000));
    expect(button(SAVE)).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(1_000));
    expect(button(SAVE)).toBeEnabled();
    expect(screen.queryByRole('timer')).toBeNull();
    answer('POST', CHANGES, json(200, REPORT_F));
    await user.click(button(SAVE));
    await waitFor(() => expect(requests(CHANGES)).toHaveLength(2));
  });
});

describe('A1657: занято, сбой фиксации, нет права и конец сеанса', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('A1657 К8: 503 busy, Retry-After 60 — «Повторить» не раньше срока; повтор — тот же предпросмотр', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    answerReference(REFERENCE_F);
    renderWithProviders(<ReferencePage canEdit />);
    await rows();
    await editTwo(user);
    answer('POST', PREVIEW, reply(sample('busy')));
    await user.click(button(CHECK));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Сервис занят — повторите через минуту');
    expect(screen.getByRole('timer').textContent).toBe('Можно снова через 1 мин');
    const again = within(alert).getByRole('button', { name: 'Повторить' });
    expect(again).toBeDisabled();
    expect(button(CHECK)).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(59_000));
    expect(again).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(1_000));
    expect(again).toBeEnabled();
    answer('POST', PREVIEW, json(200, REPORT_F));
    await user.click(again);
    await screen.findByText(REPORT_F.lines[0] ?? '');
    expect(requests(PREVIEW)).toHaveLength(2);
    expect(bodyOf(PREVIEW, 1)).toEqual(TWO);
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('A1657 К8: 503 unavailable на записи — «Запись могла пройти — обновите страницу» и «Обновить»', async () => {
    const user = await mount();
    await previewed(user);
    answer('POST', CHANGES, reply(sample('unavailable')));
    await user.click(button(SAVE));
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText('Запись могла пройти — обновите страницу')).toBeInTheDocument();
    answerReference(REFERENCE_2);
    await user.click(within(alert).getByRole('button', { name: 'Обновить' }));
    await within(await region()).findByText(/^Редакция 2 · правка от/);
  });

  it('A1657 К8: 403 permission — текст сервера, без повтора и обновления', async () => {
    const user = await mount();
    await previewed(user);
    answer('POST', CHANGES, json(403, PERMISSION, { 'x-access-refusal': 'permission' }));
    await user.click(button(SAVE));
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText(PERMISSION.detail)).toBeInTheDocument();
    expect(within(alert).queryByRole('button')).toBeNull();
    expect(within(alert).queryByRole('list')).toBeNull();
  });

  it('A1657 К8: 403 signed-out на записи — вход с причиной «вход закончился», данных справочника нет', async () => {
    const user = userEvent.setup();
    answerReference(REFERENCE_F);
    renderWithProviders(<ReferencePage canEdit />, { signedIn: true });
    await rows();
    await previewed(user);
    answer('POST', CHANGES, reply(sample('signed-out')));
    await user.click(button(SAVE));
    expect(await screen.findByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(/закончился — войдите снова/);
    expect(screen.queryByRole('region', { name: TITLE })).toBeNull();
  });
});

describe('A1657: чтение занято — повтор не раньше срока ответа', () => {
  const BUSY = 'Сервис занят — повторите через минуту';

  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  /** Кнопка повтора чтения `path`: до срока не нажимается, в срок — один запрос сверх `asked`. */
  async function waits(user: UserEvent, again: HTMLElement, path: string): Promise<void> {
    const asked = requests(path).length;
    await waitFor(() => expect(again).not.toHaveAttribute('data-loading'));
    expect(again).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(58_000));
    expect(again).toBeDisabled();
    expect(requests(path)).toHaveLength(asked);
    await act(() => vi.advanceTimersByTimeAsync(2_000));
    expect(again).toBeEnabled();
    await user.click(again);
    await waitFor(() => expect(requests(path)).toHaveLength(asked + 1));
  }

  it('A1657 К8: справочник до данных — 503 busy, Retry-After 60: «Повторить» не раньше срока, повтор — один запрос', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    answer('GET', REFERENCE_PATH, reply(sample('busy')));
    renderWithProviders(<ReferencePage canEdit={false} />);
    const again = await screen.findByRole('button', { name: RETRY });
    expect(screen.getByText(BUSY)).toBeInTheDocument();
    answerReference(REFERENCE_F);
    await waits(user, again, REFERENCE_PATH);
    expect(await rows()).toEqual(ROWS_F);
  });

  it('A1657 К8: карточка до данных — 503 busy, Retry-After 60: «Повторить» не раньше срока, повтор — один запрос', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    answerReference(REFERENCE_F);
    answer('GET', CARD, reply(sample('busy')));
    renderWithProviders(<ReferencePage canEdit={false} />);
    await user.click(await screen.findByRole('button', { name: '92' }));
    const again = await screen.findByRole('button', { name: RETRY });
    expect(screen.getByText(BUSY)).toBeInTheDocument();
    answer('GET', CARD, json(200, CARD_92));
    await waits(user, again, CARD);
    expect(await screen.findByText(CARD_92.norm)).toBeInTheDocument();
  });

  it('A1657 К8: перечитывание при данных — 503 busy, Retry-After 60: «Повторить запрос» не раньше срока, повтор — один запрос', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    answerReference(REFERENCE_F);
    renderWithProviders(<ReferencePage canEdit />);
    await rows();
    await previewed(user);
    answer('POST', CHANGES, json(200, REPORT_F));
    answer('GET', REFERENCE_PATH, reply(sample('busy')));
    await user.click(button(SAVE));
    expect(await screen.findByText(new RegExp(`^Не обновилось: ${BUSY} — `))).toBeInTheDocument();
    answerReference(REFERENCE_2);
    await waits(user, button('Повторить запрос'), REFERENCE_PATH);
    await waitFor(() => expect(screen.queryByText(/^Не обновилось/)).toBeNull());
  });
});

describe('A1658, A1659: двойное нажатие и что не уходит наружу', () => {
  it('A1658 К9: два нажатия «Проверить» и «Сохранить» в одном такте — по одному запросу', async () => {
    const user = await mount();
    await editTwo(user);
    const check = held(json(200, REPORT_F));
    answer('POST', PREVIEW, check.reply);
    act(() => {
      button(CHECK).click();
      button(CHECK).click();
    });
    await waitFor(() => expect(button(CHECK)).toHaveAttribute('data-loading'));
    expect(requests(PREVIEW)).toHaveLength(1);
    check.release();
    await screen.findByText(REPORT_F.lines[0] ?? '');
    const save = held(json(200, REPORT_F));
    answer('POST', CHANGES, save.reply);
    answerReference(REFERENCE_2);
    act(() => {
      button(SAVE).click();
      button(SAVE).click();
    });
    await waitFor(() => expect(button(SAVE)).toHaveAttribute('data-loading'));
    expect(requests(CHANGES)).toHaveLength(1);
    save.release();
    expect(await screen.findByRole('status')).toHaveTextContent('Сохранено: редакция 2');
    expect(requests(CHANGES)).toHaveLength(1);
  });

  it('A1659 К10: тексты карточки — не в адресе, не в console и не в хранилище; пропуск — не в адресе и не в console', async () => {
    const spies = (['log', 'info', 'warn', 'error', 'debug'] as const).map((name) =>
      vi.spyOn(console, name),
    );
    const user = userEvent.setup();
    answer('GET', CARD, json(200, CARD_92));
    answerReference(REFERENCE_F);
    renderWithProviders(<ReferencePage canEdit />, { signedIn: true });
    await rows();
    await user.click(button('92'));
    await screen.findByText(CARD_92.norm);
    await previewed(user);
    const texts = [CARD_92.norm, CARD_92.error, CARD_92.recommendation];
    const paths = requests().map((seen) => decodeURIComponent(seen.path));
    const printed = JSON.stringify(spies.flatMap((spy) => spy.mock.calls));
    const stored = Object.entries(localStorage).concat(Object.entries(sessionStorage)).join('\n');
    for (const text of [...texts, S.token]) {
      expect(paths.filter((path) => path.includes(text))).toEqual([]);
      expect(printed.includes(text)).toBe(false);
    }
    for (const text of texts) expect(stored.includes(text)).toBe(false);
    spies.forEach((spy) => spy.mockRestore());
  });

  it('A1660 К11: стили таблицы — без цветов и теней мимо токенов; ячейки не переносятся, на телефоне — ярусы с подписями', () => {
    const here = dirname(fileURLToPath(import.meta.url));
    const css = readFileSync(join(here, '..', 'theme', 'table.module.css'), 'utf8');
    expect(css).not.toMatch(/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(|oklch\(|box-shadow/i);
    const colors = [...css.matchAll(/(?:^|[\s;{])(?:color|border[a-z-]*)\s*:\s*([^;]+);/g)];
    expect(colors.length).toBeGreaterThan(0);
    for (const [, value] of colors)
      expect(value).toMatch(/^(0|1px solid )?(var\(--audit-[a-z]+\))?$/);
    expect(css).toContain('white-space: nowrap');
    expect(css).toMatch(/@media \(max-width: 48em\)/);
    expect(css).toContain('content: attr(data-label)');
  });
});
