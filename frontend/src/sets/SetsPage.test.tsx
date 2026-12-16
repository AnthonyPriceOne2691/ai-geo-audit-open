// Т2, Т3, Т6 (A1680, A1681, A1683): список наборов на подменном `fetch` — порядок сервиса, слова
// состояния, всего из ответа, «Показать ещё» без повторов; своих наборов нет — с правом и без;
// справочник не загружен; кнопки шагов по праву вошедшего — Админ, Руководитель, Юзер с личным
// правом и без. Тексты — литералами спеки: порчу слова тест видит. Наборы и каталог выдуманы.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';

import { App } from '../App';
import type { Catalog, SetItem, SetPage } from '../api/sets';
import { reply, sample } from '../test/contract';
import { answerSections } from '../test/frame';
import { renderWithProviders } from '../test/render';
import { answer, json, requests } from '../test/server';
import { ME_A, signIn } from '../test/session';
import {
  ALL_CHECKS,
  ALPHA,
  answerSets,
  CATALOG_EMPTY,
  CATALOG_K,
  CATALOG_PATH,
  ITEMS_N,
  listPath,
  ONLY_ALL,
  setPath,
} from '../test/sets';
import { openAt } from '../test/shell';

import { SetsPage } from './SetsPage';

const TITLE = 'Наборы проверок';
const BUILD = 'Собрать набор';
const MORE = 'Показать ещё';
const COLUMNS = ['Набор', 'Состояние', 'Активная версия'];
const ROWS_N = [
  ['Все проверки', 'активен', '1'],
  ['альфа', 'активен, есть черновик 2', '1'],
  ['Бета', 'черновик', '—'],
  ['Гамма', 'в архиве', '—'],
];
const STEPS = [
  'Изменить состав',
  'Опубликовать',
  'Удалить черновик',
  'В архив',
  'Копировать',
  'Изменить описание',
];
const [ALL, A, B, G] = ITEMS_N as [SetItem, SetItem, SetItem, SetItem];
const PAGE_N: SetPage = { items: ITEMS_N, total: 4 };

const region = (): Promise<HTMLElement> => screen.findByRole('region', { name: TITLE });
const queryButton = (name: string): HTMLElement | null => screen.queryByRole('button', { name });

/** Строки тела таблицы — текстами ячеек, когда пришёл список. */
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

/** Раздел с правом правки или без; список — страницей `page`, каталог — `catalog`. */
async function mount(
  canEdit = true,
  page = PAGE_N,
  catalog: Catalog = CATALOG_K,
): Promise<UserEvent> {
  const user = userEvent.setup();
  answerSets(page, catalog);
  renderWithProviders(<SetsPage canEdit={canEdit} />);
  await rows();
  return user;
}

describe('A1680: список наборов', () => {
  it('A1680 К1: порядок сервиса, состояние словами, номер активной, всего — из ответа', async () => {
    await mount(false);
    const section = await region();
    expect(
      within(section)
        .getAllByRole('columnheader')
        .map((cell) => cell.textContent),
    ).toEqual(COLUMNS);
    expect(await rows()).toEqual(ROWS_N);
    expect(within(section).getByText('Всего наборов: 4')).toBeInTheDocument();
    expect(queryButton(MORE)).toBeNull();
    expect(requests(listPath())).toHaveLength(1);
    expect(requests(CATALOG_PATH)).toHaveLength(1);
  });

  it('A1680 К1: на телефоне строка — ярусами: у ячейки подпись её колонки', async () => {
    await mount(false);
    const cells = within(await region())
      .getAllByRole('row')
      .slice(1)
      .map((row) => within(row).getAllByRole('cell'));
    for (const row of cells) {
      expect(row.map((cell) => cell.getAttribute('data-label'))).toEqual(COLUMNS);
    }
  });

  it('A1680 К1: «Показать ещё» — запрос со сдвигом; съехавший набор — один раз; последняя страница — кнопки нет', async () => {
    const user = await mount(false, { items: [ALL, A], total: 4 });
    expect(await rows()).toEqual(ROWS_N.slice(0, 2));
    expect(screen.getByText('Всего наборов: 4')).toBeInTheDocument();
    answer('GET', listPath(2), json(200, { items: [A, B, G], total: 4 }));
    await user.click(screen.getByRole('button', { name: MORE }));
    await waitFor(async () => expect(await rows()).toEqual(ROWS_N));
    expect(requests(listPath(2))).toHaveLength(1);
    expect(requests(listPath())).toHaveLength(1);
    expect(queryButton(MORE)).toBeNull();
  });

  it('A1680 К1: всего — числом ответа, а не числом строк', async () => {
    const user = await mount(false, { items: [ALL, A], total: 120 });
    expect(screen.getByText('Всего наборов: 120')).toBeInTheDocument();
    answer('GET', listPath(2), json(200, { items: [B, G], total: 121 }));
    await user.click(screen.getByRole('button', { name: MORE }));
    expect(await screen.findByText('Всего наборов: 121')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: MORE })).toBeEnabled();
  });

  it('A1680 К1: строка открывает карточку, «К списку наборов» — назад к списку', async () => {
    answer('GET', setPath(1), json(200, ALL_CHECKS));
    const user = await mount(false);
    await user.click(screen.getByRole('button', { name: 'Все проверки' }));
    expect(await screen.findByRole('region', { name: 'Все проверки' })).toBeInTheDocument();
    expect(screen.queryByRole('table')).toBeNull();
    await user.click(screen.getByRole('button', { name: 'К списку наборов' }));
    expect(await rows()).toEqual(ROWS_N);
  });

  it('A1680 К1: 503 на списке — текст ответа и «Повторить»; повтор — новый запрос, строки на месте', async () => {
    const user = userEvent.setup();
    answer('GET', CATALOG_PATH, json(200, CATALOG_K));
    answer('GET', listPath(), reply(sample('unavailable')));
    renderWithProviders(<SetsPage canEdit={false} />);
    const section = await region();
    const said = await within(section).findByText('Сервис временно недоступен — повторите позже');
    expect(said).toHaveAttribute('role', 'status');
    answer('GET', listPath(), json(200, PAGE_N));
    await user.click(within(section).getByRole('button', { name: 'Повторить' }));
    expect(await rows()).toEqual(ROWS_N);
    expect(requests(listPath())).toHaveLength(2);
  });
});

describe('A1681: своих наборов нет и справочник не загружен', () => {
  it('A1681 К2: только «Все проверки», с правом — строка с призывом и «Собрать набор»', async () => {
    await mount(true, ONLY_ALL);
    const section = await region();
    expect(
      within(section).getByText(
        'Своих наборов нет — соберите первый или скопируйте «Все проверки»',
      ),
    ).toBeInTheDocument();
    expect(within(section).getByRole('button', { name: BUILD })).toBeEnabled();
  });

  it('A1681 К2: только «Все проверки», без права — строка без призыва и без кнопки', async () => {
    await mount(false, ONLY_ALL);
    const section = await region();
    expect(
      within(section).getByText('Своих наборов нет — их собирают Руководитель или Админ'),
    ).toBeInTheDocument();
    expect(within(section).queryByText(/соберите первый/)).toBeNull();
    expect(queryButton(BUILD)).toBeNull();
  });

  it('A1681 К2: свои наборы есть — строки «нет своих» нет', async () => {
    await mount(true);
    expect(screen.queryByText(/^Своих наборов нет/)).toBeNull();
    expect(screen.getByRole('button', { name: BUILD })).toBeEnabled();
  });

  it('A1681 К2: каталог без редакции — «не загружен» и вторая фраза; сборки и копии нет', async () => {
    answer('GET', setPath(1), json(200, ALL_CHECKS));
    const user = await mount(true, ONLY_ALL, CATALOG_EMPTY);
    const section = await region();
    expect(within(section).getByRole('status')).toHaveTextContent(
      'Справочник не загружен — его загружает инженер',
    );
    expect(within(section).getByText('Наборы соберутся после загрузки')).toBeInTheDocument();
    expect(queryButton(BUILD)).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Все проверки' }));
    await screen.findByRole('region', { name: 'Все проверки' });
    expect(queryButton('Копировать')).toBeNull();
  });
});

describe('A1683: кнопки шагов по праву вошедшего', () => {
  const ME_MANAGER = { ...ME_A, role: 'manager', rights: ['costs', 'settings'] };
  const ME_USER = { ...ME_A, role: 'user', rights: [] };
  const ME_USER_RIGHT = { ...ME_USER, rights: ['settings'] };

  afterEach(() => {
    openAt('/');
  });

  /** Приложение со входом `me` на странице наборов: справочник не загружен, наборы — `PAGE_N`. */
  async function signedIn(me: object): Promise<UserEvent> {
    const user = userEvent.setup();
    answerSections();
    answerSets(PAGE_N);
    answer('GET', setPath(2), json(200, ALPHA));
    signIn(json(200, me));
    openAt('/sets');
    render(<App />);
    await rows();
    return user;
  }

  /** Шаги карточки `альфа` — кнопками по порядку. */
  async function alphaSteps(user: UserEvent): Promise<string[]> {
    await user.click(screen.getByRole('button', { name: 'альфа' }));
    const card = await screen.findByRole('region', { name: 'альфа' });
    return within(card)
      .queryAllByRole('button')
      .map((button) => button.textContent ?? '');
  }

  for (const [who, me] of [
    ['Админ', ME_A],
    ['Руководитель', ME_MANAGER],
    ['Юзер с личным правом', ME_USER_RIGHT],
  ] as const) {
    it(`A1683 К4: ${who} — «Собрать набор» и шаги карточки`, async () => {
      const user = await signedIn(me);
      expect(screen.getByRole('button', { name: BUILD })).toBeEnabled();
      expect(await alphaSteps(user)).toEqual(STEPS);
    });
  }

  it('A1683 К4: Юзер без права — список и карточка те же, кнопок шагов нет', async () => {
    const user = await signedIn(ME_USER);
    expect(await rows()).toEqual(ROWS_N);
    expect(queryButton(BUILD)).toBeNull();
    expect(await alphaSteps(user)).toEqual([]);
    expect(screen.getByText('Короткий набор для первого знакомства')).toBeInTheDocument();
  });
});
