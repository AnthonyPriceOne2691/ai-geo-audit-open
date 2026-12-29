// Т4–Т6, Т14–Т19, Т21, Т22, Т24 (A1682, A1683, A1687–A1691, A1693): карточка набора на подменном
// `fetch` — версии, даты, вариант моделей, состав по блокам, счёт и слово блока AI-видимости, коды
// вне справочника; шаги с подтверждением номерами, копия и описание; отказы записи по таблице видов
// договора Ч2.3 и двойное нажатие; цвета экрана — только из темы. Тексты — литералами спеки и слов
// экрана: порчу слова тест видит. Наборы и каталог выдуманы (`test/sets.ts`).
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import type { Outcome, SetCard, SetPage, SetVersion } from '../api/sets';
import { reply, sample } from '../test/contract';
import { CONFLICT, PERMISSION, TOO_MANY_CHANGES } from '../test/reference';
import { renderWithProviders } from '../test/render';
import { answer, json, requests, type Reply } from '../test/server';
import {
  ALL_CHECKS,
  ALPHA,
  answerSets,
  BETA,
  GAMMA,
  ITEMS_N,
  listPath,
  setPath,
} from '../test/sets';

import { SetsPage } from './SetsPage';

const TITLE = 'Наборы проверок';
const PUBLISH = '/api/sets/2/publish';
const DISCARD = '/api/sets/2/discard';
const ARCHIVE = '/api/sets/2/archive';
const DESCRIPTION = '/api/sets/2/description';
const DRAFT = '/api/sets/2/draft';
const COPIES = '/api/sets/copies';
const YES = 'Да';
const NO_GEO =
  'GEO Score в аудите по этому набору не будет — для него нужны все метрики блока AI-видимости';
const PAGE_N: SetPage = { items: ITEMS_N, total: 4 };

const [ACTIVE_1, DRAFT_2] = ALPHA.versions as [SetVersion, SetVersion];
/** `альфа` без черновика — только активная 1. */
const ALPHA_ACTIVE: SetCard = { ...ALPHA, versions: [ACTIVE_1] };
/** `альфа` после чужого сохранения черновика — знак `[12, 4]`. */
const ALPHA_SAVED: SetCard = { ...ALPHA, versions: [ACTIVE_1, { ...DRAFT_2, saves: 4 }] };
/** `альфа` после публикации черновика 2. */
const ALPHA_PUBLISHED: SetCard = {
  ...ALPHA,
  versions: [
    { ...ACTIVE_1, status: 'archived', archived_at: '2026-12-06T08:00:00Z' },
    { ...DRAFT_2, status: 'active', published_at: '2026-12-06T08:00:00Z' },
  ],
};
/** Копия — новый набор черновиком 1. */
const COPY: SetCard = {
  id: 5,
  name: 'Копия',
  description: ALPHA.description,
  kind: 'custom',
  versions: [
    { ...ACTIVE_1, version_id: 51, number: 1, status: 'draft', saves: 0, published_at: null },
  ],
};

const outcome = (setId: number | null, words: string, written = true): Outcome => ({
  set_id: setId,
  version_id: 12,
  number: 2,
  saves: 4,
  words,
  written,
});
/** Исход без версии: описание — не версия; набора нет — удалён целиком. */
const versionless = (setId: number | null, words: string, written = true): Outcome => ({
  ...outcome(setId, words, written),
  version_id: null,
  number: null,
  saves: null,
});

const button = (name: string): HTMLElement => screen.getByRole('button', { name });
const queryButton = (name: string): HTMLElement | null => screen.queryByRole('button', { name });
const section = (): Promise<HTMLElement> => screen.findByRole('region', { name: TITLE });
const cardOf = (name: string): Promise<HTMLElement> => screen.findByRole('region', { name });
const bodyOf = (path: string, at = 0): unknown =>
  JSON.parse(String(requests(path)[at]?.init.body ?? 'null'));

/** Рамка версии по её заголовку. */
function versionBox(title: string): HTMLElement {
  const box = screen.getByRole('heading', { level: 4, name: title }).parentElement;
  if (box === null) throw new Error(`Нет рамки версии «${title}»`);
  return box;
}

const items = (box: HTMLElement): string[] =>
  within(box)
    .queryAllByRole('listitem')
    .map((item) => item.textContent ?? '');

/** Строка исхода над местом — областью `status` раздела (A1687, A1688, A1689, A1690, A1691). */
async function outcomeLine(text: string): Promise<void> {
  const said = await within(await section()).findByText(text);
  expect(said).toHaveAttribute('role', 'status');
}

/** Раздел со списком `PAGE_N` и открытой карточкой `card`. */
async function openCard(
  card: SetCard,
  { canEdit = true, user = userEvent.setup(), signedIn = false } = {},
): Promise<UserEvent> {
  answerSets(PAGE_N);
  answer('GET', setPath(card.id), json(200, card));
  renderWithProviders(<SetsPage canEdit={canEdit} />, { signedIn });
  await user.click(await screen.findByRole('button', { name: card.name }));
  await cardOf(card.name);
  return user;
}

/** Шаг с подтверждением: кнопка шага, текст подтверждения — до запроса (A1687, A1688, A1690). */
async function confirmStep(user: UserEvent, step: string, text: string): Promise<void> {
  await user.click(button(step));
  expect(screen.getByText(text)).toBeInTheDocument();
}

describe('A1682: состав набора на карточке', () => {
  it('A1682 К3: «альфа» — версии 1 и 2, дата, вариант моделей, состав по блокам, счёт и слово блока', async () => {
    await openCard(ALPHA, { canEdit: false });
    const card = await cardOf('альфа');
    expect(within(card).getByRole('heading', { level: 3 }).textContent).toBe('альфа');
    expect(within(card).getByText('Короткий набор для первого знакомства')).toBeInTheDocument();
    const one = versionBox('Версия 1 · активная');
    expect(within(one).getByText('опубликована 02.12.2026')).toBeInTheDocument();
    expect(within(one).getByText('Вариант моделей: с экономией')).toBeInTheDocument();
    expect(within(one).getByText('Проверок 2 из 4')).toBeInTheDocument();
    expect(within(one).getByText('Блок AI-видимости: частично')).toBeInTheDocument();
    expect(within(one).getByText(NO_GEO)).toBeInTheDocument();
    expect(within(one).getByText('Блок А')).toBeInTheDocument();
    expect(items(one)).toEqual(['91 · Образец первый', '92 · Образец второй', 'Метрика один']);
    expect(within(one).queryByText('Аудиту не виден, пока не опубликован')).toBeNull();
    const two = versionBox('Версия 2 · черновик');
    expect(within(two).getByText('Вариант моделей: базовый')).toBeInTheDocument();
    expect(within(two).getByText('Аудиту не виден, пока не опубликован')).toBeInTheDocument();
    expect(within(two).queryByText(/^опубликована/)).toBeNull();
    expect(within(two).getByText('Блок AI-видимости: целиком')).toBeInTheDocument();
    expect(within(two).queryByText(NO_GEO)).toBeNull();
    expect(items(two)).toEqual([
      '91 · Образец первый',
      '93 · Образец третий',
      'Метрика один',
      'Метрика два',
      'Метрика три',
      'zz_old — нет в справочнике',
    ]);
  });

  it('A1682 К3: код вне каталога — кодом с «нет в справочнике» под своим заголовком', async () => {
    await openCard(ALPHA, { canEdit: false });
    const two = versionBox('Версия 2 · черновик');
    expect(within(two).getByText('Коды вне справочника')).toBeInTheDocument();
    expect(within(two).getByText('zz_old — нет в справочнике')).toBeInTheDocument();
    expect(
      within(versionBox('Версия 1 · активная')).queryByText('Коды вне справочника'),
    ).toBeNull();
  });

  it('A1682 К3: «Гамма» в архиве — последняя архивная с датой архива', async () => {
    await openCard(GAMMA, { canEdit: false });
    const card = await cardOf('Гамма');
    expect(
      within(card)
        .getAllByRole('heading', { level: 4 })
        .map((h) => h.textContent),
    ).toEqual(['Версия 2 · в архиве']);
    const box = versionBox('Версия 2 · в архиве');
    expect(within(box).getByText('в архиве с 05.12.2026')).toBeInTheDocument();
    expect(within(box).getByText('Проверок 1 из 4')).toBeInTheDocument();
    expect(within(box).getByText('Блок AI-видимости: нет в наборе')).toBeInTheDocument();
    expect(items(box)).toEqual(['92 · Образец второй', 'Выдача два']);
  });

  it('A1682 К3: «Все проверки» — весь каталог, «целиком»', async () => {
    await openCard(ALL_CHECKS, { canEdit: false });
    const box = versionBox('Версия 1 · активная');
    expect(within(box).getByText('Проверок 4 из 4')).toBeInTheDocument();
    expect(within(box).getByText('Блок AI-видимости: целиком')).toBeInTheDocument();
    expect(items(box)).toEqual([
      '91 · Образец первый',
      '92 · Образец второй',
      '93 · Образец третий',
      '94 · Образец четвёртый',
      'Метрика один',
      'Метрика два',
      'Метрика три',
      'Выдача один',
      'Выдача два',
    ]);
  });

  it('A1683 К4: без права — карточка та же, кнопок шагов нет', async () => {
    await openCard(ALPHA, { canEdit: false });
    expect(within(await cardOf('альфа')).queryAllByRole('button')).toEqual([]);
    expect(screen.getByRole('heading', { level: 4, name: 'Версия 2 · черновик' })).toBeVisible();
  });
});

describe('A1687: публикация черновика', () => {
  it('A1687 К8: «Опубликовать» — номера в подтверждении; «Да» — один publish со знаком черновика, карточка перечитана', async () => {
    const user = await openCard(ALPHA);
    await confirmStep(
      user,
      'Опубликовать',
      'Черновик 2 станет активной версией, активная 1 уйдёт в архив',
    );
    expect(requests(PUBLISH)).toEqual([]);
    answer('POST', PUBLISH, json(200, outcome(2, 'опубликован: версия 2')));
    answer('GET', setPath(2), json(200, ALPHA_PUBLISHED));
    await user.click(button(YES));
    await outcomeLine('Опубликован: версия 2');
    expect(await screen.findByRole('heading', { name: 'Версия 2 · активная' })).toBeVisible();
    expect(requests(PUBLISH)).toHaveLength(1);
    expect(bodyOf(PUBLISH)).toEqual({ expected: [12, 3] });
    expect(requests(setPath(2))).toHaveLength(2);
  });

  it('A1687 К8: «Отменить» в подтверждении — без запроса; у набора без активной — без второй половины', async () => {
    const user = await openCard(BETA);
    await confirmStep(user, 'Опубликовать', 'Черновик 1 станет активной версией');
    await user.click(button('Отменить'));
    expect(screen.queryByText('Черновик 1 станет активной версией')).toBeNull();
    expect(requests(PUBLISH)).toEqual([]);
    expect(requests('/api/sets/3/publish')).toEqual([]);
  });
});

describe('A1688: архив и удаление черновика', () => {
  it('A1688 К9: «В архив» — подтверждение и archive по номеру активной', async () => {
    const user = await openCard(ALPHA_ACTIVE);
    await confirmStep(
      user,
      'В архив',
      'Активная версия 1 уйдёт в архив: набор пропадёт из выбора для аудитов, история аудитов останется',
    );
    answer('POST', ARCHIVE, json(200, outcome(2, 'в архиве')));
    answer('GET', setPath(2), json(200, { ...ALPHA_ACTIVE, versions: [GAMMA.versions[0]] }));
    await user.click(button(YES));
    await outcomeLine('В архиве');
    expect(bodyOf(ARCHIVE)).toEqual({ expected_active: 1 });
    expect(requests(ARCHIVE)).toHaveLength(1);
  });

  it('A1688 К9: при черновике «В архив» выключена с подписью; у «Все проверки» — только «Копировать»', async () => {
    const user = await openCard(ALPHA);
    expect(button('В архив')).toBeDisabled();
    expect(screen.getByText('Сначала опубликуйте или удалите черновик')).toBeInTheDocument();
    await user.click(button('К списку наборов'));
    answer('GET', setPath(1), json(200, ALL_CHECKS));
    await user.click(await screen.findByRole('button', { name: 'Все проверки' }));
    const card = await cardOf('Все проверки');
    expect(
      within(card)
        .getAllByRole('button')
        .map((b) => b.textContent),
    ).toEqual(['Копировать']);
  });

  it('A1688 К9: «Удалить черновик» у «альфа» — карточка без черновика', async () => {
    const user = await openCard(ALPHA);
    await confirmStep(
      user,
      'Удалить черновик',
      'Черновик 2 удалится, опубликованные версии останутся',
    );
    answer('POST', DISCARD, json(200, outcome(2, 'черновик 2 удалён')));
    answer('GET', setPath(2), json(200, ALPHA_ACTIVE));
    await user.click(button(YES));
    await outcomeLine('Черновик 2 удалён');
    await waitFor(() =>
      expect(screen.queryByRole('heading', { name: 'Версия 2 · черновик' })).toBeNull(),
    );
    expect(bodyOf(DISCARD)).toEqual({ expected: [12, 3] });
  });

  it('A1688 К9: у «Бета» — «удалится целиком»; исход без набора — список перечитан и строка исхода', async () => {
    const user = await openCard(BETA);
    await confirmStep(
      user,
      'Удалить черновик',
      'Черновик 1 удалится, а с ним и набор целиком: публикаций у него нет',
    );
    answer('POST', '/api/sets/3/discard', json(200, versionless(null, 'набор удалён целиком')));
    answer('GET', listPath(), json(200, { items: ITEMS_N.filter((i) => i.id !== 3), total: 3 }));
    await user.click(button(YES));
    await outcomeLine('Набор удалён целиком');
    expect(await screen.findByText('Всего наборов: 3')).toBeInTheDocument();
    expect(queryButton('Бета')).toBeNull();
    expect(bodyOf('/api/sets/3/discard')).toEqual({ expected: [21, 0] });
    expect(requests(listPath())).toHaveLength(2);
  });
});

describe('A1689: копия и описание', () => {
  for (const [card, versionId] of [
    [ALPHA, 11],
    [GAMMA, 31],
    [ALL_CHECKS, 1],
  ] as const) {
    it(`A1689 К10: «Копировать» у «${card.name}» — имя по правилам, copies с версией ${versionId}, карточка копии`, async () => {
      const user = await openCard(card);
      await user.click(button('Копировать'));
      const make = button('Создать копию');
      expect(make).toBeDisabled();
      await user.type(screen.getByRole('textbox', { name: 'Имя копии' }), '   ');
      expect(screen.getByText('Имя — от 1 до 200 знаков')).toBeInTheDocument();
      expect(make).toBeDisabled();
      await user.type(screen.getByRole('textbox', { name: 'Имя копии' }), 'Копия  ');
      expect(make).toBeEnabled();
      answer('POST', COPIES, json(200, outcome(5, 'скопирован: черновик 1')));
      answer('GET', setPath(5), json(200, COPY));
      await user.click(make);
      await outcomeLine('Скопирован: черновик 1');
      expect(await cardOf('Копия')).toBeInTheDocument();
      expect(bodyOf(COPIES)).toEqual({ version_id: versionId, name: 'Копия' });
      expect(requests(COPIES)).toHaveLength(1);
    });
  }

  it('A1689 К10: у набора с одним черновиком «Копировать» нет', async () => {
    await openCard(BETA);
    expect(queryButton('Копировать')).toBeNull();
    expect(button('Изменить описание')).toBeEnabled();
  });

  it('A1689 К10: «Изменить описание» — description, версия та же', async () => {
    const user = await openCard(ALPHA);
    await user.click(button('Изменить описание'));
    const field = screen.getByRole('textbox', { name: 'Описание' });
    expect(field).toHaveValue(ALPHA.description);
    await user.clear(field);
    await user.type(field, 'Новое описание{Enter}вторая строка');
    answer('POST', DESCRIPTION, json(200, versionless(2, 'описание сохранено')));
    answer('GET', setPath(2), json(200, { ...ALPHA, description: 'Новое описание' }));
    await user.click(button('Сохранить описание'));
    await outcomeLine('Описание сохранено');
    expect(await screen.findByText('Новое описание')).toBeInTheDocument();
    expect(bodyOf(DESCRIPTION)).toEqual({ description: 'Новое описание\nвторая строка' });
    expect(requests(DRAFT)).toEqual([]);
    expect(screen.getByRole('heading', { name: 'Версия 2 · черновик' })).toBeVisible();
  });

  it('A1689 К10: то же описание — исход без записи «Без изменений»; длиннее 1000 — подпись, кнопка выключена', async () => {
    const user = await openCard(ALPHA);
    await user.click(button('Изменить описание'));
    const field = screen.getByRole('textbox', { name: 'Описание' });
    await user.click(field);
    await user.paste('я'.repeat(1001 - ALPHA.description.length));
    expect(screen.getByText('Описание — не длиннее 1000 знаков')).toBeInTheDocument();
    expect(button('Сохранить описание')).toBeDisabled();
    await user.type(field, '{Backspace}');
    expect(button('Сохранить описание')).toBeEnabled();
    await user.clear(field);
    await user.type(field, ALPHA.description);
    answer('POST', DESCRIPTION, json(200, versionless(2, 'ничего не меняется', false)));
    await user.click(button('Сохранить описание'));
    await outcomeLine('Без изменений');
    expect(screen.queryByText(/ничего не меняется/i)).toBeNull();
  });
});

describe('A1690: уже изменено', () => {
  it('A1690 К11: 409 на публикации — текст, «Правки не сохранены»; «Обновить» — новое чтение', async () => {
    const user = await openCard(ALPHA);
    await confirmStep(
      user,
      'Опубликовать',
      'Черновик 2 станет активной версией, активная 1 уйдёт в архив',
    );
    answer('POST', PUBLISH, json(409, CONFLICT));
    await user.click(button(YES));
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText(CONFLICT.detail)).toBeInTheDocument();
    expect(within(alert).getByText('Правки не сохранены')).toBeInTheDocument();
    const before = requests(setPath(2)).length;
    answer('GET', setPath(2), json(200, ALPHA_SAVED));
    await user.click(within(alert).getByRole('button', { name: 'Обновить' }));
    await waitFor(() => expect(requests(setPath(2))).toHaveLength(before + 1));
    expect(screen.queryByRole('alert')).toBeNull();
    answer('POST', PUBLISH, json(200, outcome(2, 'опубликован: версия 2')));
    await confirmStep(
      user,
      'Опубликовать',
      'Черновик 2 станет активной версией, активная 1 уйдёт в архив',
    );
    await user.click(button(YES));
    await outcomeLine('Опубликован: версия 2');
    expect(bodyOf(PUBLISH, 1)).toEqual({ expected: [12, 4] });
  });

  it('A1690 К11: 409 на сохранении состава — «Обновить» перечитывает набор, отметки сброшены', async () => {
    const user = await openCard(ALPHA);
    await user.click(button('Изменить состав'));
    const box = (): HTMLElement => screen.getByRole('checkbox', { name: '92 · Образец второй' });
    await waitFor(() => expect(box()).not.toBeChecked());
    await user.click(box());
    expect(box()).toBeChecked();
    answer('POST', DRAFT, json(409, CONFLICT));
    await user.click(button('Сохранить черновик'));
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText('Правки не сохранены')).toBeInTheDocument();
    expect(bodyOf(DRAFT)).toMatchObject({ expected: [12, 3] });
    const before = requests(setPath(2)).length;
    answer('GET', setPath(2), json(200, ALPHA_SAVED));
    await user.click(within(alert).getByRole('button', { name: 'Обновить' }));
    await waitFor(() => expect(requests(setPath(2))).toHaveLength(before + 1));
    await waitFor(() => expect(box()).not.toBeChecked());
    expect(screen.queryByRole('alert')).toBeNull();
    answer('POST', DRAFT, json(200, outcome(2, 'сохранён: черновик 2, сохранений 4')));
    await user.click(button('Сохранить черновик'));
    await outcomeLine('Сохранён: черновик 2, сохранений 4');
    expect(bodyOf(DRAFT, 1)).toMatchObject({ expected: [12, 4] });
  });
});

describe('A1690: предел правок и занято', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('A1690 К11: 429 с Retry-After 120 — срок в минутах вне отказа, шаги до срока выключены, после — нажимаются', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = await openCard(ALPHA, {
      user: userEvent.setup({ advanceTimers: vi.advanceTimersByTime }),
    });
    await confirmStep(
      user,
      'Опубликовать',
      'Черновик 2 станет активной версией, активная 1 уйдёт в архив',
    );
    answer('POST', PUBLISH, json(429, TOO_MANY_CHANGES, { 'retry-after': '120' }));
    await user.click(button(YES));
    expect(await screen.findByRole('alert')).toHaveTextContent(TOO_MANY_CHANGES.detail);
    expect(screen.getByRole('timer').textContent).toBe('Можно снова через 2 мин');
    expect(within(screen.getByRole('alert')).queryByRole('timer')).toBeNull();
    const held = ['Опубликовать', 'Удалить черновик', 'Копировать', 'Изменить описание', YES];
    for (const name of held) expect(button(name)).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(119_000));
    expect(button(YES)).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(1_000));
    for (const name of held) expect(button(name)).toBeEnabled();
    expect(screen.queryByRole('timer')).toBeNull();
    answer('POST', PUBLISH, json(200, outcome(2, 'опубликован: версия 2')));
    await user.click(button(YES));
    await outcomeLine('Опубликован: версия 2');
    expect(requests(PUBLISH)).toHaveLength(2);
  });

  it('A1690 К11: 503 busy — «Повторить» не раньше срока; повтор — тот же шаг с тем же телом', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = await openCard(ALPHA_ACTIVE, {
      user: userEvent.setup({ advanceTimers: vi.advanceTimersByTime }),
    });
    await user.click(button('В архив'));
    answer('POST', ARCHIVE, reply(sample('busy')));
    await user.click(button(YES));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Сервис занят — повторите через минуту');
    expect(screen.getByRole('timer').textContent).toBe('Можно снова через 1 мин');
    const again = within(alert).getByRole('button', { name: 'Повторить' });
    expect(again).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(60_000));
    expect(again).toBeEnabled();
    answer('POST', ARCHIVE, json(200, outcome(2, 'в архиве')));
    await user.click(again);
    await outcomeLine('В архиве');
    expect(requests(ARCHIVE)).toHaveLength(2);
    expect(bodyOf(ARCHIVE, 1)).toEqual({ expected_active: 1 });
  });
});

describe('A1690: сбой фиксации, нет права и конец сеанса', () => {
  it('A1690 К11: 503 unavailable — «Запись могла пройти — обновите страницу» и «Обновить»', async () => {
    const user = await openCard(ALPHA);
    await user.click(button('Удалить черновик'));
    answer('POST', DISCARD, reply(sample('unavailable')));
    await user.click(button(YES));
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText('Запись могла пройти — обновите страницу')).toBeInTheDocument();
    const before = requests(setPath(2)).length;
    answer('GET', setPath(2), json(200, ALPHA_ACTIVE));
    await user.click(within(alert).getByRole('button', { name: 'Обновить' }));
    await waitFor(() => expect(requests(setPath(2))).toHaveLength(before + 1));
    await waitFor(() =>
      expect(screen.queryByRole('heading', { name: 'Версия 2 · черновик' })).toBeNull(),
    );
  });

  it('A1690 К11: 403 permission — текст сервера, без повтора и обновления', async () => {
    const user = await openCard(ALPHA);
    await user.click(button('Изменить описание'));
    answer('POST', DESCRIPTION, json(403, PERMISSION, { 'x-access-refusal': 'permission' }));
    await user.click(button('Сохранить описание'));
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText(PERMISSION.detail)).toBeInTheDocument();
    expect(within(alert).queryByRole('button')).toBeNull();
  });

  it('A1690 К11: 403 signed-out — вход с причиной «вход закончился», наборов на экране нет', async () => {
    const user = await openCard(ALPHA, { signedIn: true });
    await user.click(button('Опубликовать'));
    answer('POST', PUBLISH, reply(sample('signed-out')));
    await user.click(button(YES));
    expect(await screen.findByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(/закончился — войдите снова/);
    expect(screen.queryByRole('region', { name: TITLE })).toBeNull();
  });
});

/** Ответ, что ждёт знака теста: запрос в пути, пока тест не отпустит. */
function held(then: Reply): { reply: Reply; release: () => void } {
  let release = (): void => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  return { reply: (seen) => gate.then(() => then(seen)), release };
}

describe('№2886: отметки после конфликта состава', () => {
  const offline: Reply = () => Promise.reject(new TypeError('Сеть недоступна'));
  const failures: [string, Reply][] = [
    ['500', json(500, { detail: 'Сбой чтения' })],
    ['обрыв сети', offline],
  ];
  const fresh: SetCard = {
    ...ALPHA,
    versions: [ACTIVE_1, { ...DRAFT_2, saves: 4, codes: ['94'] }],
  };

  for (const [kind, failure] of failures) {
    it(`409 и ${kind} сохраняют выбор до успешного повтора`, async () => {
      const user = await openCard(ALPHA);
      await user.click(button('Изменить состав'));
      const tick = (name: RegExp): HTMLElement => screen.getByRole('checkbox', { name });
      const save = (): HTMLElement => button('Сохранить черновик');
      expect(tick(/^92/)).not.toBeChecked();
      expect(tick(/^91/)).toBeChecked();
      await user.click(tick(/^92/));
      await user.click(tick(/^91/));
      answer('POST', DRAFT, json(409, CONFLICT));
      await user.click(save());
      expect(await screen.findByRole('alert')).toHaveTextContent(CONFLICT.detail);
      expect(bodyOf(DRAFT)).toMatchObject({ expected: [12, 3] });
      const retained = (): void => {
        expect(tick(/^92/)).toBeChecked();
        expect(tick(/^91/)).not.toBeChecked();
        expect(tick(/^94/)).not.toBeChecked();
        expect(save()).toBeDisabled();
        expect(requests(DRAFT)).toHaveLength(1);
      };
      retained();
      const path = setPath(ALPHA.id);
      const before = requests(path).length;
      const first = held(failure);
      answer('GET', path, first.reply);
      await user.click(button('Обновить'));
      await waitFor(() => expect(requests(path)).toHaveLength(before + 1));
      const asking = 'Спрашиваем наборы…';
      const status = await screen.findByText(asking);
      expect(status).toHaveAttribute('role', 'status');
      expect(status).toBeVisible();
      retained();
      first.release();
      expect(await screen.findByText(/^Не обновилось/)).toBeVisible();
      expect(screen.queryByText(asking)).toBeNull();
      retained();
      expect(button('Повторить запрос')).toBeEnabled();
      const second = held(json(200, fresh));
      answer('GET', path, second.reply);
      await user.click(button('Повторить запрос'));
      await waitFor(() => expect(requests(path)).toHaveLength(before + 2));
      retained();
      second.release();
      await waitFor(() => expect(tick(/^94/)).toBeChecked());
      expect(tick(/^92/)).not.toBeChecked();
      expect(tick(/^91/)).not.toBeChecked();
      expect(screen.queryByText(asking)).toBeNull();
      expect(screen.queryByText(/^Не обновилось/)).toBeNull();
      expect(screen.queryByRole('alert')).toBeNull();
      expect(save()).toBeEnabled();
      expect(requests(path)).toHaveLength(before + 2);
      expect(requests(DRAFT)).toHaveLength(1);
      answer('POST', DRAFT, json(200, outcome(2, 'сохранён черновик')));
      await user.click(save());
      await outcomeLine('Сохранён черновик');
      expect(requests(DRAFT)).toHaveLength(2);
      expect(bodyOf(DRAFT, 1)).toMatchObject({ expected: [12, 4], codes: ['94'] });
    });
  }
});

describe('№2886: поздний ответ по другому набору', () => {
  for (const [status, response, message] of [
    [200, versionless(2, 'описание сохранено'), 'Набор «альфа» — Описание сохранено'],
    [
      404,
      { detail: 'Такого набора нет', kind: 'not-found', retry: false },
      'Набор «альфа» — Набора уже нет',
    ],
  ] as const) {
    it(`Ответ ${status} по «альфа» сохраняет экран и ввод «Бета»`, async () => {
      const user = await openCard(ALPHA);
      const gate = held(json(status, response));
      answer('POST', DESCRIPTION, gate.reply);
      answer('GET', setPath(BETA.id), json(200, BETA));
      await user.click(button('Изменить описание'));
      const first = screen.getByRole('textbox', { name: 'Описание' });
      await user.clear(first);
      await user.type(first, 'Правка А');
      await user.click(button('Сохранить описание'));
      await waitFor(() => expect(requests(DESCRIPTION)).toHaveLength(1));
      expect(bodyOf(DESCRIPTION)).toEqual({ description: 'Правка А' });

      await user.click(button('К списку наборов'));
      await user.click(await screen.findByRole('button', { name: BETA.name }));
      const beta = await cardOf(BETA.name);
      await user.click(button('Изменить описание'));
      const field = within(beta).getByRole('textbox', { name: 'Описание' });
      await user.type(field, 'Правка Б');
      expect(field).toHaveValue('Правка Б');

      gate.release();
      await outcomeLine(message);
      expect(screen.getByRole('region', { name: BETA.name })).toBe(beta);
      expect(within(beta).getByRole('textbox', { name: 'Описание' })).toBe(field);
      expect(field).toHaveValue('Правка Б');
      expect(field).toBeEnabled();
      expect(screen.queryByRole('region', { name: ALPHA.name })).toBeNull();
      expect(requests(DESCRIPTION)).toHaveLength(1);
      expect(requests().filter((request) => request.method === 'POST')).toHaveLength(1);
    });
  }
});

describe('A1691: двойное нажатие шага — один запрос', () => {

  const CASES: [string, SetCard, string, string, string][] = [
    ['Опубликовать', ALPHA, PUBLISH, YES, ''],
    ['Удалить черновик', ALPHA, DISCARD, YES, ''],
    ['В архив', ALPHA_ACTIVE, ARCHIVE, YES, ''],
    ['Копировать', ALPHA, COPIES, 'Создать копию', 'Копия'],
    ['Изменить описание', ALPHA, DESCRIPTION, 'Сохранить описание', ''],
  ];

  for (const [step, card, path, act_, name] of CASES) {
    it(`A1691 К12: «${step}» — два нажатия «${act_}» в одном такте, запрос один`, async () => {
      const user = await openCard(card);
      await user.click(button(step));
      if (name !== '') await user.type(screen.getByRole('textbox', { name: 'Имя копии' }), name);
      const gate = held(json(200, outcome(2, 'Готово')));
      answer('POST', path, gate.reply);
      act(() => {
        button(act_).click();
        button(act_).click();
      });
      await waitFor(() => expect(button(act_)).toHaveAttribute('data-loading'));
      expect(requests(path)).toHaveLength(1);
      gate.release();
      await outcomeLine('Готово');
      expect(requests(path)).toHaveLength(1);
    });
  }
});

describe('A1693: вид экрана — токенами темы', () => {
  it('A1693 К14: модули экрана — без цветов, палитр, теней и стекла мимо темы; таблица — классом темы', () => {
    const here = dirname(fileURLToPath(import.meta.url));
    const files = readdirSync(here).filter((file) => /^[A-Za-z]+\.tsx?$/.test(file));
    expect(files.length).toBeGreaterThan(5);
    for (const file of files) {
      const code = readFileSync(join(here, file), 'utf8');
      expect([file, code]).not.toEqual([
        file,
        expect.stringMatching(/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(|oklch\(|box-?[Ss]hadow|blur\(/i),
      ]);
      expect([file, [...code.matchAll(/\bcolor="[^"]*"/g)]]).toEqual([file, []]);
      const shades = [...code.matchAll(/\bc="([^"]*)"/g)].map(([, value]) => value);
      expect([file, shades.filter((value) => value !== 'dimmed')]).toEqual([file, []]);
    }
    const list = readFileSync(join(here, 'SetList.tsx'), 'utf8');
    expect(list).toContain("from '../theme/table.module.css'");
  });
});
