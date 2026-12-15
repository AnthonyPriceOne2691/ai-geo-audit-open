// Т7, Т9, Т11, Т13, Т20, Т22, Т23 (A1684–A1687, A1690–A1692): сборка набора на подменном `fetch` —
// галочки блоков и кодов, метрики с пометкой GEO Score, вариант моделей; слово блока AI-видимости
// вместе с галочками; проверка до отправки; новый набор и черновик своего со знаком; отказ правил и
// «набора нет»; двойное нажатие; что не уходит наружу. Тексты — литералами спеки и слов экрана.
// Наборы и каталог выдуманы (`test/sets.ts`).
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import type { Outcome, SetCard, SetPage } from '../api/sets';
import { reply, sample } from '../test/contract';
import { REJECTED } from '../test/reference';
import { renderWithProviders } from '../test/render';
import { answer, json, requests, type Reply } from '../test/server';
import { S } from '../test/session';
import { ALPHA, answerSets, ITEMS_N, listPath, setPath } from '../test/sets';

import { SetsPage } from './SetsPage';

const TITLE = 'Наборы проверок';
const CREATE = '/api/sets';
const DRAFT = '/api/sets/2/draft';
const SAVE = 'Сохранить черновик';
const NAME = 'Имя набора';
const DESCRIPTION = 'Описание';
const NO_GEO =
  'GEO Score в аудите по этому набору не будет — для него нужны все метрики блока AI-видимости';
const HINT =
  'С экономией — младшие модели платформ: дешевле, для быстрой оценки; для отчёта клиенту — базовый';
const PAGE_N: SetPage = { items: ITEMS_N, total: 4 };
/** Новый набор — черновик 1 набора 6. */
const FRESH: SetCard = {
  id: 6,
  name: 'Новый набор',
  description: 'Для проверки',
  kind: 'custom',
  versions: [
    {
      version_id: 61,
      number: 1,
      status: 'draft',
      saves: 0,
      platform_models: 'lite',
      codes: ['91', '92', 'm_one'],
      published_at: null,
      archived_at: null,
    },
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

const button = (name: string): HTMLElement => screen.getByRole('button', { name });
const box = (name: string): HTMLElement => screen.getByRole('checkbox', { name });
const field = (name: string): HTMLElement => screen.getByRole('textbox', { name });
const tally = (): string => screen.getByRole('status').textContent ?? '';
const section = (): Promise<HTMLElement> => screen.findByRole('region', { name: TITLE });
const bodyOf = (path: string, at = 0): unknown =>
  JSON.parse(String(requests(path)[at]?.init.body ?? 'null'));
const posts = (): string[] =>
  requests()
    .filter((seen) => seen.method === 'POST')
    .map((seen) => seen.path);

/** Сборка нового набора — кнопкой «Собрать набор» над списком. */
async function openNew({ user = userEvent.setup(), signedIn = false } = {}): Promise<UserEvent> {
  answerSets(PAGE_N);
  renderWithProviders(<SetsPage canEdit />, { signedIn });
  await user.click(await screen.findByRole('button', { name: 'Собрать набор' }));
  await screen.findByRole('textbox', { name: NAME });
  return user;
}

/** Сборка своего набора `card` — «Изменить состав» на его карточке. */
async function openOwn(card: SetCard = ALPHA): Promise<UserEvent> {
  const user = userEvent.setup();
  answerSets(PAGE_N);
  answer('GET', setPath(card.id), json(200, card));
  renderWithProviders(<SetsPage canEdit />);
  await user.click(await screen.findByRole('button', { name: card.name }));
  await user.click(await screen.findByRole('button', { name: 'Изменить состав' }));
  await screen.findByRole('checkbox', { name: 'Блок А' });
  return user;
}

/** Имя и описание нового набора — как пишет человек. */
async function naming(user: UserEvent, name: string, description = ''): Promise<void> {
  await user.type(field(NAME), name);
  if (description !== '') await user.type(field(DESCRIPTION), description);
}

describe('A1684: галочки, метрики и вариант моделей', () => {
  it('A1684 К5: галочка блока отмечает и снимает блок; у части — среднее положение', async () => {
    const user = await openNew();
    expect(box('Блок А')).not.toBeChecked();
    await user.click(box('Блок А'));
    expect(box('91 · Образец первый')).toBeChecked();
    expect(box('92 · Образец второй')).toBeChecked();
    expect(box('Блок А')).toBeChecked();
    expect(box('93 · Образец третий')).not.toBeChecked();
    await user.click(box('Блок А'));
    expect(box('91 · Образец первый')).not.toBeChecked();
    expect(box('92 · Образец второй')).not.toBeChecked();
    await user.click(box('92 · Образец второй'));
    expect(box('Блок А')).toBePartiallyChecked();
    await user.click(box('Блок А'));
    expect(box('Блок А')).toBeChecked();
    expect(box('91 · Образец первый')).toBeChecked();
  });

  it('A1684 К5: метрики — пометка «входит в GEO Score» у тех, что входят; выдача — галочками', async () => {
    await openNew();
    expect(box('Метрика один')).toHaveAccessibleDescription('входит в GEO Score');
    expect(box('Метрика два')).toHaveAccessibleDescription('входит в GEO Score');
    expect(box('Метрика три')).not.toHaveAccessibleDescription();
    expect(box('Выдача один')).not.toBeChecked();
    expect(box('Выдача два')).not.toBeChecked();
  });

  it('A1684 К5: вариант моделей нового набора — «базовый», подсказка под выбором; счёт отмеченного — сразу', async () => {
    const user = await openNew();
    expect(screen.getByRole('radio', { name: 'базовый' })).toBeChecked();
    expect(screen.getByRole('radio', { name: 'с экономией' })).not.toBeChecked();
    expect(screen.getByRole('radiogroup', { name: 'Вариант моделей' })).toHaveAccessibleDescription(
      HINT,
    );
    const below = screen
      .getByRole('radio', { name: 'с экономией' })
      .compareDocumentPosition(screen.getByText(HINT));
    expect(below & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(tally()).toBe('Отмечено: проверок 0, метрик 0, проверок выдачи 0');
    await user.click(box('Блок Б'));
    await user.click(box('Метрика три'));
    await user.click(box('Выдача два'));
    expect(tally()).toBe('Отмечено: проверок 2, метрик 1, проверок выдачи 1');
  });

  it('A1684 К5: свой набор — отметки и вариант моделей черновика; код вне справочника — своей галочкой', async () => {
    await openOwn();
    const checked = screen
      .getAllByRole('checkbox')
      .filter((input) => (input as HTMLInputElement).checked)
      .map((input) => input.closest('.mantine-Checkbox-root')?.textContent ?? '');
    expect(checked).toEqual([
      '91 · Образец первый',
      '93 · Образец третий',
      'Метрика одинвходит в GEO Score',
      'Метрика двавходит в GEO Score',
      'Метрика три',
      'zz_old — нет в справочнике',
    ]);
    expect(screen.getByRole('radio', { name: 'базовый' })).toBeChecked();
    expect(tally()).toBe('Отмечено: проверок 2, метрик 3, проверок выдачи 0');
  });
});

describe('A1685: слово блока AI-видимости вместе с галочками метрик', () => {
  it('A1685 К6: «нет в наборе», «частично», «целиком»; подпись про GEO Score — пока не целиком', async () => {
    const user = await openNew();
    const region = await section();
    expect(within(region).getByText('Блок AI-видимости: нет в наборе')).toBeInTheDocument();
    expect(within(region).getByText(NO_GEO)).toBeInTheDocument();
    await user.click(box('Метрика один'));
    expect(within(region).getByText('Блок AI-видимости: частично')).toBeInTheDocument();
    expect(within(region).getByText(NO_GEO)).toBeInTheDocument();
    await user.click(box('Метрика два'));
    await user.click(box('Метрика три'));
    expect(within(region).getByText('Блок AI-видимости: целиком')).toBeInTheDocument();
    expect(within(region).queryByText(NO_GEO)).toBeNull();
    await user.click(box('Метрика два'));
    expect(within(region).getByText('Блок AI-видимости: частично')).toBeInTheDocument();
  });

  it('A1685 К6: отмечены все метрики с пометкой «входит в GEO Score» и ни одной без неё — «частично» и подпись с условием', async () => {
    const user = await openNew();
    const region = await section();
    await user.click(box('Метрика один'));
    await user.click(box('Метрика два'));
    expect(within(region).getByText('Блок AI-видимости: частично')).toBeInTheDocument();
    expect(within(region).getByText(NO_GEO)).toBeInTheDocument();
  });

  it('A1685 К6: код вне справочника не считается — у «альфа» без метрик блок «нет в наборе»', async () => {
    const user = await openOwn();
    expect(screen.getByText('Блок AI-видимости: целиком')).toBeInTheDocument();
    for (const name of ['Метрика один', 'Метрика два', 'Метрика три']) await user.click(box(name));
    expect(screen.getByText('Блок AI-видимости: нет в наборе')).toBeInTheDocument();
    expect(box('zz_old — нет в справочнике')).toBeChecked();
    expect(tally()).toBe('Отмечено: проверок 2, метрик 0, проверок выдачи 0');
  });
});

describe('A1686: проверка до отправки', () => {
  it('A1686 К7: пустое имя — подпись после правки поля; без отметок — подпись; кнопка выключена, запросов нет', async () => {
    const user = await openNew();
    expect(button(SAVE)).toBeDisabled();
    expect(screen.queryByText('Имя — от 1 до 200 знаков')).toBeNull();
    expect(screen.getByText('Отметьте хотя бы одну проверку или метрику')).toBeInTheDocument();
    await naming(user, '   ');
    expect(screen.getByText('Имя — от 1 до 200 знаков')).toBeInTheDocument();
    expect(field(NAME)).toHaveAttribute('aria-invalid', 'true');
    await user.click(box('Блок А'));
    expect(screen.queryByText('Отметьте хотя бы одну проверку или метрику')).toBeNull();
    expect(button(SAVE)).toBeDisabled();
    await user.click(button(SAVE));
    expect(posts()).toEqual([]);
  });

  it('A1686 К7: управляющий знак в описании и описание длиннее 1000 — подпись, кнопка выключена', async () => {
    const user = await openNew();
    await naming(user, 'Новый набор');
    await user.click(box('Блок А'));
    expect(button(SAVE)).toBeEnabled();
    await user.click(field(DESCRIPTION));
    await user.paste('строка\u0007');
    expect(
      screen.getByText('В описании не должно быть управляющих знаков, кроме перевода строки'),
    ).toBeInTheDocument();
    expect(button(SAVE)).toBeDisabled();
    await user.clear(field(DESCRIPTION));
    await user.paste('я'.repeat(1001));
    expect(screen.getByText('Описание — не длиннее 1000 знаков')).toBeInTheDocument();
    expect(button(SAVE)).toBeDisabled();
    await user.type(field(DESCRIPTION), '{Backspace}');
    expect(button(SAVE)).toBeEnabled();
    expect(posts()).toEqual([]);
  });

  it('A1686 К7: имя 201 знак — подпись; 200 — годно', async () => {
    const user = await openNew();
    await user.click(box('Метрика один'));
    await user.click(field(NAME));
    await user.paste('и'.repeat(201));
    expect(screen.getByText('Имя — от 1 до 200 знаков')).toBeInTheDocument();
    expect(button(SAVE)).toBeDisabled();
    await user.type(field(NAME), '{Backspace}');
    expect(screen.queryByText('Имя — от 1 до 200 знаков')).toBeNull();
    expect(button(SAVE)).toBeEnabled();
  });
});

describe('A1687: новый набор и черновик своего', () => {
  it('A1687 К8: новый набор — POST /api/sets, исход словами, переход в карточку', async () => {
    const user = await openNew();
    await naming(user, '  Новый набор ', 'Для проверки');
    await user.click(box('Блок А'));
    await user.click(box('Метрика один'));
    await user.click(screen.getByRole('radio', { name: 'с экономией' }));
    answer('POST', CREATE, json(200, outcome(6, 'создан: черновик 1')));
    answer('GET', setPath(6), json(200, FRESH));
    await user.click(button(SAVE));
    expect(await screen.findByRole('region', { name: 'Новый набор' })).toBeInTheDocument();
    expect(within(await section()).getByText('Создан: черновик 1')).toHaveAttribute(
      'role',
      'status',
    );
    expect(bodyOf(CREATE)).toEqual({
      name: 'Новый набор',
      description: 'Для проверки',
      codes: ['91', '92', 'm_one'],
      platform_models: 'lite',
    });
    expect(posts()).toEqual([CREATE]);
  });

  it('A1687 К8: правка «альфа» — draft со знаком черновика 2; код вне справочника снят', async () => {
    const user = await openOwn();
    await user.click(box('zz_old — нет в справочнике'));
    await user.click(box('92 · Образец второй'));
    await user.click(screen.getByRole('radio', { name: 'с экономией' }));
    answer('POST', DRAFT, json(200, outcome(2, 'сохранён: черновик 2, сохранений 4')));
    await user.click(button(SAVE));
    expect(
      await within(await section()).findByText('Сохранён: черновик 2, сохранений 4'),
    ).toBeInTheDocument();
    expect(await screen.findByRole('region', { name: 'альфа' })).toBeInTheDocument();
    expect(bodyOf(DRAFT)).toEqual({
      expected: [12, 3],
      codes: ['91', '92', '93', 'm_one', 'm_three', 'm_two'],
      platform_models: 'lite',
    });
  });

  it('A1687 К8: у набора без черновика — знак активной; исход без записи — «Без изменений»', async () => {
    const card = { ...ALPHA, versions: ALPHA.versions.slice(0, 1) };
    const user = await openOwn(card);
    expect(screen.getByRole('radio', { name: 'с экономией' })).toBeChecked();
    answer('POST', DRAFT, json(200, outcome(2, 'ничего не меняется', false)));
    await user.click(button(SAVE));
    expect(await within(await section()).findByText('Без изменений')).toHaveAttribute(
      'role',
      'status',
    );
    expect(bodyOf(DRAFT)).toEqual({
      expected: [11, 2],
      codes: ['91', '92', 'm_one'],
      platform_models: 'lite',
    });
  });

  it('A1687 К8: «Отменить» — к карточке без запроса; у нового — к списку', async () => {
    const user = await openOwn();
    await user.click(box('92 · Образец второй'));
    await user.click(button('Отменить'));
    expect(await screen.findByRole('region', { name: 'альфа' })).toBeInTheDocument();
    expect(posts()).toEqual([]);
    await user.click(button('К списку наборов'));
    await user.click(await screen.findByRole('button', { name: 'Собрать набор' }));
    await user.click(button('Отменить'));
    expect(await screen.findByRole('table')).toBeInTheDocument();
    expect(posts()).toEqual([]);
  });
});

describe('A1690: отказ правил и набора нет', () => {
  it('A1690 К11: 400 rejected — все причины списком; отметки, имя и вариант на месте', async () => {
    const user = await openNew();
    await naming(user, 'Новый набор', 'Для проверки');
    await user.click(box('Блок Б'));
    await user.click(screen.getByRole('radio', { name: 'с экономией' }));
    answer('POST', CREATE, json(400, REJECTED));
    await user.click(button(SAVE));
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText(REJECTED.detail)).toBeInTheDocument();
    expect(
      within(alert)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['Причина образца первая', 'Причина образца вторая']);
    expect(within(alert).queryByRole('button')).toBeNull();
    expect(field(NAME)).toHaveValue('Новый набор');
    expect(field(DESCRIPTION)).toHaveValue('Для проверки');
    expect(box('Блок Б')).toBeChecked();
    expect(screen.getByRole('radio', { name: 'с экономией' })).toBeChecked();
    expect(button(SAVE)).toBeEnabled();
  });

  it('A1690 К11: 404 not-found — «Набора уже нет — список обновлён» и новое чтение списка', async () => {
    const user = await openOwn();
    const before = requests(listPath()).length;
    answer('POST', DRAFT, reply(sample('not-found')));
    answer('GET', listPath(), json(200, { items: ITEMS_N.filter((i) => i.id !== 2), total: 3 }));
    await user.click(button(SAVE));
    expect(
      await within(await section()).findByText('Набора уже нет — список обновлён'),
    ).toHaveAttribute('role', 'status');
    expect(await screen.findByText('Всего наборов: 3')).toBeInTheDocument();
    expect(requests(listPath())).toHaveLength(before + 1);
    expect(screen.queryByRole('button', { name: 'альфа' })).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
  });
});

describe('A1691, A1692: двойное нажатие и что не уходит наружу', () => {
  /** Ответ, что ждёт знака теста: запрос в пути, пока тест не отпустит. */
  function held(then: Reply): { reply: Reply; release: () => void } {
    let release = (): void => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    return { reply: (seen) => gate.then(() => then(seen)), release };
  }

  it('A1691 К12: два нажатия «Сохранить черновик» в одном такте — запрос один', async () => {
    await openOwn();
    const gate = held(json(200, outcome(2, 'сохранён: черновик 2, сохранений 4')));
    answer('POST', DRAFT, gate.reply);
    act(() => {
      button(SAVE).click();
      button(SAVE).click();
    });
    await waitFor(() => expect(button(SAVE)).toHaveAttribute('data-loading'));
    expect(requests(DRAFT)).toHaveLength(1);
    gate.release();
    expect(
      await within(await section()).findByText('Сохранён: черновик 2, сохранений 4'),
    ).toBeInTheDocument();
    expect(requests(DRAFT)).toHaveLength(1);
  });

  it('A1692 К13: имя и описание — не в адресе, не в console и не в хранилище; в адресе — только номер набора', async () => {
    const spies = (['log', 'info', 'warn', 'error', 'debug'] as const).map((name) =>
      vi.spyOn(console, name),
    );
    const user = await openNew({ signedIn: true });
    await naming(user, 'Новый набор', 'Для проверки');
    await user.click(box('Блок А'));
    answer('POST', CREATE, json(200, outcome(6, 'создан: черновик 1')));
    answer('GET', setPath(6), json(200, FRESH));
    await user.click(button(SAVE));
    await screen.findByRole('region', { name: 'Новый набор' });
    const paths = requests().map((seen) => decodeURIComponent(seen.path));
    const printed = JSON.stringify(spies.flatMap((spy) => spy.mock.calls));
    const stored = Object.entries(localStorage).concat(Object.entries(sessionStorage)).join('\n');
    for (const text of ['Новый набор', 'Для проверки', S.token]) {
      expect(paths.filter((path) => path.includes(text))).toEqual([]);
      expect(printed.includes(text)).toBe(false);
    }
    for (const text of ['Новый набор', 'Для проверки']) expect(stored.includes(text)).toBe(false);
    const sets = paths.filter((path) => path.startsWith('/api/sets'));
    expect(sets.length).toBeGreaterThan(0);
    for (const path of sets) {
      expect(path).toMatch(/^\/api\/sets(\/catalog|\/\d+|\?limit=50&offset=\d+)?$/);
    }
    spies.forEach((spy) => spy.mockRestore());
  });
});
