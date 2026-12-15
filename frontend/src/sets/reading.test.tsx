// Сверх спеки: сбои чтения на экране наборов — `UI_RULES.md`, «Отказы на экране». До ответа —
// «Спрашиваем наборы…», сбой — текст ответа и «Повторить»; данные на экране, а перечитать не вышло —
// они на месте, над ними «Не обновилось…» со временем прежнего ответа; страница не дочиталась —
// текст сбоя у «Показать ещё». Сервер занят — повтор чтения не раньше срока (A1690). Наборы и каталог выдуманы (`test/sets.ts`).
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Outcome, SetCard, SetItem } from '../api/sets';
import { reply, sample } from '../test/contract';
import { CONFLICT } from '../test/reference';
import { renderWithProviders } from '../test/render';
import { answer, json, requests, type Reply } from '../test/server';
import {
  ALPHA,
  answerSets,
  BETA,
  CATALOG_K,
  CATALOG_PATH,
  ITEMS_N,
  listPath,
  setPath,
} from '../test/sets';

import { SetsPage } from './SetsPage';

const ASKING = 'Спрашиваем наборы…';
const RETRY = 'Повторить';
const AGAIN = 'Повторить запрос';
const MORE = 'Показать ещё';
const BACK = 'К списку наборов';
const PUBLISH = '/api/sets/2/publish';
const DRAFT = '/api/sets/2/draft';
const UNAVAILABLE = 'Сервис временно недоступен — повторите позже';
const STALE = `Не обновилось: ${UNAVAILABLE} — последнее обновление в 16:20`;
const PAGE_N = { items: ITEMS_N, total: 4 };
const [ALL, A, B, G] = ITEMS_N as [SetItem, SetItem, SetItem, SetItem];
const down = (): Reply => reply(sample('proxy-bad-gateway'));
const outcome = (setId: number | null, words: string): Outcome => ({
  set_id: setId,
  version_id: 12,
  number: 2,
  saves: 4,
  words,
  written: true,
});
/** `альфа` после публикации черновика 2 — одна активная версия. */
const PUBLISHED: SetCard = {
  ...ALPHA,
  versions: ALPHA.versions
    .slice(1)
    .map((version) => ({ ...version, status: 'active', published_at: '2026-12-06T08:00:00Z' })),
};
/** `альфа` целиком в архиве: собирать не с чего. */
const ARCHIVED: SetCard = {
  ...ALPHA,
  versions: ALPHA.versions
    .slice(0, 1)
    .map((version) => ({ ...version, status: 'archived', archived_at: '2026-12-06T08:00:00Z' })),
};
/** `альфа` после чужого сохранения черновика: знак `[12, 4]`, отмечена и 92. */
const RESAVED: SetCard = {
  ...ALPHA,
  versions: ALPHA.versions.map((version) =>
    version.status === 'draft'
      ? { ...version, saves: 4, codes: ['92', ...version.codes] }
      : version,
  ),
};

const button = (name: string): HTMLElement => screen.getByRole('button', { name });
const queryButton = (name: string): HTMLElement | null => screen.queryByRole('button', { name });
const names = (): string[] =>
  screen
    .getAllByRole('row')
    .slice(1)
    .map((row) => within(row).getAllByRole('cell')[0]?.textContent ?? '');
const noStale = (): void => {
  expect(screen.queryByText(/^Не обновилось/)).toBeNull();
  expect(queryButton(AGAIN)).toBeNull();
};

/** Ответ, что ждёт знака теста. */
function held(then: Reply): { reply: Reply; release: () => void } {
  let release = (): void => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  return { reply: (seen) => gate.then(() => then(seen)), release };
}

/** Раздел, который тест закрывает и открывает заново — как при переходе меню. */
function Twice() {
  const [visit, setVisit] = useState(0);
  return (
    <>
      <button type="button" onClick={() => setVisit(visit + 1)}>
        открыть заново
      </button>
      <SetsPage key={visit} canEdit={false} />
    </>
  );
}

/** Раздел со списком Н и открытой карточкой `card`. */
async function openCard(card: SetCard): Promise<UserEvent> {
  const user = userEvent.setup();
  answerSets(PAGE_N);
  answer('GET', setPath(card.id), json(200, card));
  renderWithProviders(<SetsPage canEdit />);
  await user.click(await screen.findByRole('button', { name: card.name }));
  await screen.findByRole('region', { name: card.name });
  return user;
}

describe('сверх спеки: до ответа и сбой чтения', () => {
  it('сверх спеки: каталог до ответа — «Спрашиваем наборы…» без «Повторить»; сбой — текст ответа и «Повторить»; повтор — один запрос', async () => {
    const user = userEvent.setup();
    answer('GET', listPath(), json(200, PAGE_N));
    const first = held(down());
    answer('GET', CATALOG_PATH, first.reply);
    renderWithProviders(<SetsPage canEdit={false} />);
    expect(screen.getByRole('status')).toHaveTextContent(ASKING);
    expect(queryButton(RETRY)).toBeNull();
    first.release();
    expect(await screen.findByText(UNAVAILABLE)).toHaveAttribute('role', 'status');
    expect(requests(listPath())).toHaveLength(0);
    noStale();
    answer('GET', CATALOG_PATH, json(200, CATALOG_K));
    await user.click(button(RETRY));
    await screen.findByRole('table');
    expect(requests(CATALOG_PATH)).toHaveLength(2);
    expect(queryButton(RETRY)).toBeNull();
  });

  it('сверх спеки: карточка до ответа — «Спрашиваем наборы…» без «Повторить»; сбой — текст ответа и «Повторить»; повтор — один запрос', async () => {
    const user = userEvent.setup();
    answerSets(PAGE_N);
    const first = held(reply(sample('not-found')));
    answer('GET', setPath(2), first.reply);
    renderWithProviders(<SetsPage canEdit />);
    await user.click(await screen.findByRole('button', { name: ALPHA.name }));
    expect(screen.getByRole('status')).toHaveTextContent(ASKING);
    expect(queryButton(RETRY)).toBeNull();
    first.release();
    expect(await screen.findByText('Такого адреса нет')).toHaveAttribute('role', 'status');
    noStale();
    answer('GET', setPath(2), json(200, ALPHA));
    await user.click(button(RETRY));
    await screen.findByRole('region', { name: ALPHA.name });
    expect(requests(setPath(2))).toHaveLength(2);
    expect(queryButton(RETRY)).toBeNull();
    noStale();
  });
});

describe('сверх спеки: у каждого набора своя карточка', () => {
  it('сверх спеки: после «альфа» открыта «Бета» — до её ответа «Спрашиваем наборы…», карточки «альфа» нет', async () => {
    const user = await openCard(ALPHA);
    const beta = held(json(200, BETA));
    answer('GET', setPath(3), beta.reply);
    await user.click(button(BACK));
    await user.click(await screen.findByRole('button', { name: BETA.name }));
    expect(screen.getByRole('status')).toHaveTextContent(ASKING);
    expect(screen.queryByRole('region', { name: ALPHA.name })).toBeNull();
    beta.release();
    expect(await screen.findByRole('region', { name: BETA.name })).toBeInTheDocument();
  });
});

describe('сверх спеки: набор ушёл в архив, пока человек шёл к сборке', () => {
  it('сверх спеки: «Изменить состав» — вместо формы карточка: версия в архиве и «К списку наборов»', async () => {
    const user = await openCard(ALPHA);
    answer('GET', setPath(2), json(200, ARCHIVED));
    await user.click(button('Изменить состав'));
    expect(await screen.findByText(/в архиве с/)).toBeInTheDocument();
    expect(screen.getByRole('region', { name: ALPHA.name })).toBeInTheDocument();
    expect(queryButton('Сохранить черновик')).toBeNull();
    expect(screen.queryByRole('checkbox')).toBeNull();
    await user.click(button(BACK));
    expect(await screen.findByRole('table')).toBeInTheDocument();
  });
});

describe('сверх спеки: сбой перечитывания при показанных данных', () => {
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

  it('сверх спеки: публикация прошла, карточка не перечиталась — «Не обновилось…» над прежней карточкой, строка исхода на месте; повтор — новая версия, строки нет', async () => {
    const user = await openCard(ALPHA);
    noStale();
    answer('POST', PUBLISH, json(200, outcome(2, 'опубликован: версия 2')));
    answer('GET', setPath(2), down());
    clock(25);
    await user.click(button('Опубликовать'));
    await user.click(button('Да'));
    expect((await screen.findByText(STALE)).closest('[role="status"]')).not.toBeNull();
    expect(screen.getByText('Опубликован: версия 2')).toBeInTheDocument();
    expect(screen.getByText('Аудиту не виден, пока не опубликован')).toBeInTheDocument();
    answer('GET', setPath(2), json(200, PUBLISHED));
    await user.click(button(AGAIN));
    await waitFor(noStale);
    expect(screen.queryByText('Аудиту не виден, пока не опубликован')).toBeNull();
    expect(requests(setPath(2))).toHaveLength(3);
  });

  it('сверх спеки: назад к списку, список не перечитался — «Не обновилось…» над прежними строками; повтор — новые строки', async () => {
    const user = await openCard(ALPHA);
    answer('GET', listPath(), down());
    clock(25);
    await user.click(button(BACK));
    expect(await screen.findByText(STALE)).toBeInTheDocument();
    expect(names()).toEqual(['Все проверки', 'альфа', 'Бета', 'Гамма']);
    answer('GET', listPath(), json(200, { items: [ALL, A, B], total: 3 }));
    await user.click(button(AGAIN));
    await waitFor(noStale);
    expect(names()).toEqual(['Все проверки', 'альфа', 'Бета']);
  });

  it('сверх спеки: сборка — «уже изменено», «Обновить» не прошло: «Не обновилось…» над прежним составом; повтор — новый состав', async () => {
    const user = await openCard(ALPHA);
    await user.click(button('Изменить состав'));
    answer('POST', DRAFT, json(409, CONFLICT));
    await user.click(await screen.findByRole('button', { name: 'Сохранить черновик' }));
    const alert = await screen.findByRole('alert');
    answer('GET', setPath(2), down());
    await user.click(within(alert).getByRole('button', { name: 'Обновить' }));
    expect(await screen.findByText(/^Не обновилось: Сервис временно недоступен/)).toBeVisible();
    expect(screen.getByRole('checkbox', { name: /^92/ })).not.toBeChecked();
    answer('GET', setPath(2), json(200, RESAVED));
    await user.click(button(AGAIN));
    await waitFor(noStale);
    expect(screen.getByRole('checkbox', { name: /^92/ })).toBeChecked();
  });

  it('сверх спеки: раздел открыт заново, каталог не перечитался — «Не обновилось…», список на месте', async () => {
    const user = userEvent.setup();
    answerSets(PAGE_N);
    renderWithProviders(<Twice />);
    await screen.findByRole('table');
    noStale();
    answer('GET', CATALOG_PATH, down());
    clock(25);
    await user.click(button('открыть заново'));
    expect(await screen.findByText(STALE)).toBeInTheDocument();
    expect(names()).toHaveLength(4);
    answer('GET', CATALOG_PATH, json(200, CATALOG_K));
    await user.click(button(AGAIN));
    await waitFor(noStale);
  });
});

describe('сверх спеки: «Показать ещё» — сбой', () => {
  it('сверх спеки: текст сбоя у кнопки, строки на месте, «Не обновилось…» нет; пока едет новый запрос, текст на месте; двойное нажатие — один запрос; страница пришла — текста нет', async () => {
    const user = userEvent.setup();
    answerSets({ items: [ALL, A], total: 4 });
    renderWithProviders(<SetsPage canEdit={false} />);
    answer('GET', listPath(2), down());
    await user.click(await screen.findByRole('button', { name: MORE }));
    const said = await screen.findByText(UNAVAILABLE);
    expect(said).toHaveAttribute('role', 'status');
    expect(said.parentElement).toContainElement(button(MORE));
    expect(names()).toEqual(['Все проверки', 'альфа']);
    noStale();
    const next = held(json(200, { items: [B, G], total: 4 }));
    answer('GET', listPath(2), next.reply);
    const more = button(MORE);
    act(() => {
      more.click();
      more.click();
    });
    await waitFor(() => expect(button(MORE)).toHaveAttribute('data-loading', 'true'));
    expect(screen.getByText(UNAVAILABLE)).toBeInTheDocument();
    next.release();
    await waitFor(() => expect(names()).toEqual(['Все проверки', 'альфа', 'Бета', 'Гамма']));
    expect(screen.queryByText(UNAVAILABLE)).toBeNull();
    expect(requests(listPath(2))).toHaveLength(2);
  });
});

describe('сверх спеки: «Показать ещё», пока список перечитывается', () => {
  it('сверх спеки: в загрузке, пока список в пути; не перечитался — не нажимается, пока повтор не прошёл; дальше — следующая страница', async () => {
    const user = userEvent.setup();
    answerSets({ items: [ALL, A], total: 4 });
    answer('GET', setPath(2), json(200, ALPHA));
    renderWithProviders(<SetsPage canEdit={false} />);
    await user.click(await screen.findByRole('button', { name: ALPHA.name }));
    const again = held(down());
    answer('GET', listPath(), again.reply);
    await user.click(button(BACK));
    expect(button(MORE)).toHaveAttribute('data-loading', 'true');
    again.release();
    expect(await screen.findByText(/^Не обновилось/)).toBeInTheDocument();
    expect(button(MORE)).not.toHaveAttribute('data-loading');
    expect(button(MORE)).toBeDisabled();
    answerSets({ items: [ALL, A], total: 4 });
    await user.click(button(AGAIN));
    await waitFor(() => expect(button(MORE)).toBeEnabled());
    noStale();
    answer('GET', listPath(2), json(200, { items: [B, G], total: 4 }));
    await user.click(button(MORE));
    await waitFor(() => expect(names()).toHaveLength(4));
  });
});

describe('A1690: чтение занято — повтор не раньше срока ответа', () => {
  const BUSY = 'Сервис занят — повторите через минуту';

  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  /** Кнопка `name` под сбоем «занято» на `path`: до срока не нажимается, в срок — один запрос. */
  async function waits(user: UserEvent, name: string, path: string): Promise<void> {
    const asked = requests(path).length;
    await waitFor(() => expect(button(name)).not.toHaveAttribute('data-loading'));
    expect(button(name)).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(58_000));
    expect(button(name)).toBeDisabled();
    expect(requests(path)).toHaveLength(asked);
    await act(() => vi.advanceTimersByTimeAsync(2_000));
    expect(button(name)).toBeEnabled();
    await user.click(button(name));
    await waitFor(() => expect(requests(path)).toHaveLength(asked + 1));
  }

  it('A1690 К11: каталог до данных — 503 busy, Retry-After 60: «Повторить» не раньше срока', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    answerSets(PAGE_N);
    answer('GET', CATALOG_PATH, reply(sample('busy')));
    renderWithProviders(<SetsPage canEdit />);
    expect(await screen.findByText(BUSY)).toBeInTheDocument();
    answer('GET', CATALOG_PATH, json(200, CATALOG_K));
    await waits(user, RETRY, CATALOG_PATH);
    expect(await screen.findByRole('table')).toBeInTheDocument();
  });

  it('A1690 К11: перечитывание списка — 503 busy, Retry-After 60: «Повторить запрос» не раньше срока', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    answerSets(PAGE_N);
    answer('GET', setPath(2), json(200, ALPHA));
    renderWithProviders(<SetsPage canEdit />);
    await user.click(await screen.findByRole('button', { name: ALPHA.name }));
    await screen.findByRole('region', { name: ALPHA.name });
    answer('GET', listPath(), reply(sample('busy')));
    await user.click(button(BACK));
    expect(await screen.findByText(new RegExp(`^Не обновилось: ${BUSY} — `))).toBeInTheDocument();
    answer('GET', listPath(), json(200, PAGE_N));
    await waits(user, AGAIN, listPath());
    await waitFor(noStale);
  });

  it('A1690 К11: «Показать ещё» — 503 busy, Retry-After 60: снова не раньше срока', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    answerSets({ items: [ALL, A], total: 4 });
    renderWithProviders(<SetsPage canEdit={false} />);
    answer('GET', listPath(2), reply(sample('busy')));
    await user.click(await screen.findByRole('button', { name: MORE }));
    expect(await screen.findByText(BUSY)).toBeInTheDocument();
    answer('GET', listPath(2), json(200, { items: [B, G], total: 4 }));
    await waits(user, MORE, listPath(2));
    await waitFor(() => expect(names()).toHaveLength(4));
  });
});
