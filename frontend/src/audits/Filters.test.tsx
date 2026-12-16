// A1897–A1906: отборы экрана «Аудиты» — статус, режим и набор — под воротами сеанса, как в
// приложении. Часы — поддельные без хода в реальном времени (`test/clock.ts`). Тексты экрана —
// литералами спеки (L36, L317); слова клиента и текст сервера — из `words.api` и образцов договора.
// A1907: раскладка отборов — правилами `queue.module.css` с диска (L265); вид — проба в браузере.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { useQueryClient } from '@tanstack/react-query';
import { act, fireEvent, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { AuditItem, AuditList } from '../api/audits';
import { SETS_KEY, type SetItem } from '../api/sets';
import { answerForm } from '../test/auditForm';
import { CARDS, EMPTY_CURRENT, L_cur, L_fin, NOW } from '../test/audits';
import { press, startClock, tick } from '../test/clock';
import { sample } from '../test/contract';
import { renderWithProviders } from '../test/render';
import { answer, json, requests } from '../test/server';
import { answerSetList, ITEMS_CHOICE, listPath, setItem } from '../test/sets';
import { parseBlocks } from '../theme/tokens';
import { words } from '../words';

import classes from './queue.module.css';
import { QueuePage } from './QueuePage';

const CUR = '/api/audits?view=current&page=1&limit=100';
const CUR_2 = '/api/audits?view=current&page=2&limit=100';
const FIN = '/api/audits?view=finished&page=1&limit=20';
const CURRENT_STATUSES = [
  'В работе',
  'В очереди',
  'На паузе',
  'Ждёт подтверждения',
  'Остановлен сбоем',
];
const NOTHING = 'По этим отборам аудитов нет';
const EMPTY = 'Сейчас ничего не идёт и не ждёт';
const RESET = 'Сбросить отборы';
const RETRY = 'Повторить запрос';
const COUNTS =
  'В работе 3 из 4 · в очереди 3 · на паузе 2 · ждёт подтверждения 1 · остановлен сбоем 1 · ' +
  'готов 50 · отменён 7';
/** Те же числа при отборе: подпись — в начале, чтобы не читалась частью последнего числа. */
const WHOLE = `По всей очереди: ${COUNTS.replace('В работе', 'в работе')}`;
const BUSY = sample('busy').body;
const NAMES = { mode: 'Режим', set: 'Набор' } as const;

const dropped = (): never => {
  throw new TypeError('Failed to fetch');
};
const never = (): Promise<Response> => new Promise(() => undefined);

/** Ответ сервиса со строками № `ids` и числом `total`; страница — `page`. */
const list = (ids: readonly number[], total: number, page = 1): AuditList => ({
  ...L_cur,
  items: ids.map((id) => ({
    ...(L_cur.items[0] as AuditItem),
    id,
    domain: `n${String(id)}.example.test`,
  })),
  total,
  page,
});

const says = (path: string, body: AuditList): void => answer('GET', path, json(200, body));
const listed = (): string[] =>
  requests()
    .map((seen) => seen.path)
    .filter((path) => path.startsWith('/api/audits?'));
const setReads = (): string[] =>
  requests()
    .map((seen) => seen.path)
    .filter((path) => path.startsWith('/api/sets?'));

const button = (name: string): HTMLElement => screen.getByRole('button', { name });
const absent = (name: string): boolean => screen.queryByRole('button', { name }) === null;
const statuses = (): HTMLElement => screen.getByRole('group', { name: 'Статус' });
const ticks = (): HTMLElement[] => within(statuses()).getAllByRole('checkbox');
const status = (name: string): HTMLElement => within(statuses()).getByRole('checkbox', { name });
const select = (name: string): HTMLSelectElement => screen.getByRole('combobox', { name });
const options = (name: string): string[] =>
  [...select(name).options].map((option) => option.textContent ?? '');
const chosen = (name: string): string | undefined =>
  select(name).selectedOptions[0]?.textContent ?? undefined;
const row = (id: number): HTMLElement | null => screen.queryByText(`n${String(id)}.example.test`);
const view = (name: string): HTMLElement => screen.getByRole('radio', { name });

/** Выбор в списке — по слову, как у человека. */
async function pick(name: string, label: string): Promise<void> {
  const value = [...select(name).options].find((option) => option.textContent === label)?.value;
  if (value === undefined) throw new Error(`в списке «${name}» нет «${label}»`);
  act(() => {
    fireEvent.change(select(name), { target: { value } });
  });
  await tick();
}

/** Экран под воротами сеанса с ответом `first` на «Текущие» без отборов. */
async function open(first: AuditList = L_cur): Promise<HTMLElement> {
  says(CUR, first);
  const { container } = renderWithProviders(<QueuePage />, { signedIn: true });
  await tick();
  return container;
}
const placeholders = (container: HTMLElement): number =>
  container.querySelectorAll('tbody tr[aria-hidden="true"]').length;

beforeEach(() => {
  startClock(NOW);
  answerSetList({ items: [...ITEMS_CHOICE], total: 4 });
});

afterEach(() => {
  vi.useRealTimers();
});

describe('A1897: отборов нет', () => {
  it('A1897: запрос списка — как до поставки; ряд — статусы, режим и набор; сброса нет', async () => {
    await open();
    expect(listed()).toEqual([CUR]);
    const labels = ticks().map((tick_) => (tick_ as HTMLInputElement).labels?.[0]?.textContent);
    expect(labels).toEqual(CURRENT_STATUSES);
    expect(ticks().some((box) => (box as HTMLInputElement).checked)).toBe(false);
    expect(options(NAMES.mode)).toEqual(['Все режимы', 'Срочный', 'Экономный']);
    expect([chosen(NAMES.mode), chosen(NAMES.set)]).toEqual(['Все режимы', 'Все наборы']);
    expect(absent(RESET)).toBe(true);
  });
});

describe('A1898: отборы складываются', () => {
  it('A1898: по одному запросу на выбор; последний — все отборы и страница 1', async () => {
    await open();
    const path = [
      '&status=queued',
      '&status=queued&status=paused',
      '&status=queued&status=paused&mode=urgent',
      '&status=queued&status=paused&mode=urgent&set=4',
    ].map((tail) => `${CUR}${tail}`);
    for (const asked of path) says(asked, list([17], 1));
    await press(status('В очереди'));
    await press(status('На паузе'));
    await pick(NAMES.mode, 'Срочный');
    await pick(NAMES.set, 'Набор А');
    expect(listed()).toEqual([CUR, ...path]);
    expect([status('В очереди'), status('На паузе')]).toSatisfy((boxes: HTMLInputElement[]) =>
      boxes.every((box) => box.checked),
    );
    expect(button(RESET)).toBeVisible();
  });
});

describe('A1899: смена отбора', () => {
  it('A1899: страница 1, прежний запрос отменён; до ответа — заготовка, прежних строк нет', async () => {
    const container = await open(list([21], 130));
    says(CUR_2, list([22], 130, 2));
    await press(button('Дальше'));
    expect(row(22)).toBeVisible();
    answer('GET', `${CUR}&mode=urgent`, never);
    await pick(NAMES.mode, 'Срочный');
    expect([row(22), row(21), placeholders(container)]).toEqual([null, null, 3]);

    let reply: (response: Response) => void = () => undefined;
    const answered = new Promise<Response>((resolve) => {
      reply = resolve;
    });
    answer('GET', `${CUR}&mode=economy`, () => answered);
    await pick(NAMES.mode, 'Экономный');
    expect(requests(`${CUR}&mode=urgent`)[0]?.init.signal?.aborted).toBe(true);
    expect(listed()).toEqual([CUR, CUR_2, `${CUR}&mode=urgent`, `${CUR}&mode=economy`]);
    expect([row(22), placeholders(container)]).toEqual([null, 3]);
    reply(json(200, list([23], 120))());
    await tick();
    expect(row(23)).toBeVisible();
    expect(screen.getByText('Показаны 1–100 из 120')).toBeVisible();
  });
});

// «Договор экрана»: ответ этого отбора уже в кэше — показывается сразу и перечитывается.
describe('отбор, что уже спрашивали', () => {
  it('прежний ответ — сразу, без заготовки, и один запрос за новым', async () => {
    const container = await open(list([21], 1));
    says(`${CUR}&mode=urgent`, list([22], 1));
    await pick(NAMES.mode, 'Срочный');
    answer('GET', CUR, never);
    await pick(NAMES.mode, 'Все режимы');
    expect([row(22), placeholders(container)]).toEqual([null, 0]);
    expect(row(21)).toBeVisible();
    expect(listed()).toEqual([CUR, `${CUR}&mode=urgent`, CUR]);
  });

  it('числа всей очереди до ответа нового отбора на месте: ряд отборов не прыгает', async () => {
    await open();
    answer('GET', `${CUR}&mode=urgent`, never);
    await pick(NAMES.mode, 'Срочный');
    expect(screen.getByText(WHOLE)).toBeVisible();
  });

  it('новый отбор не прочёлся — чисел нет: опроса у него нет, они бы застыли; удача — вернулись', async () => {
    await open();
    const urgent = `${CUR}&mode=urgent`;
    answer('GET', urgent, dropped);
    await pick(NAMES.mode, 'Срочный');
    expect(screen.getByText(words.api.noResponse)).toBeVisible();
    expect(screen.queryByText(/в очереди 3/)).toBeNull();
    says(urgent, list([17], 1));
    await press(button(RETRY));
    expect(row(17)).toBeVisible();
    expect(screen.getByText(WHOLE)).toBeVisible();
  });
});

describe('A1900: смена вида', () => {
  it('A1900: «Статус» снят, режим остался; запросов с чужим статусом нет', async () => {
    await open();
    for (const tail of ['&status=queued', '&status=queued&mode=urgent', '&mode=urgent']) {
      says(`${CUR}${tail}`, list([17], 1));
    }
    for (const tail of ['&mode=urgent', '&status=done&mode=urgent']) {
      says(`${FIN}${tail}`, { ...L_fin, page: 1 });
    }
    await press(status('В очереди'));
    await pick(NAMES.mode, 'Срочный');
    await press(view('Завершённые'));
    const boxes = ticks() as HTMLInputElement[];
    expect(boxes.map((box) => box.labels?.[0]?.textContent)).toEqual(['Готов', 'Отменён']);
    expect([boxes.some((box) => box.checked), chosen(NAMES.mode)]).toEqual([false, 'Срочный']);
    await press(status('Готов'));
    await press(view('Текущие'));
    expect((ticks() as HTMLInputElement[]).some((box) => box.checked)).toBe(false);
    expect(chosen(NAMES.mode)).toBe('Срочный');
    expect(listed()).toEqual([
      CUR,
      `${CUR}&status=queued`,
      `${CUR}&status=queued&mode=urgent`,
      `${FIN}&mode=urgent`,
      `${FIN}&status=done&mode=urgent`,
      `${CUR}&mode=urgent`,
    ]);
  });
});

describe('A1901: пусто при отборах', () => {
  it('A1901: свои слова и «Сбросить отборы»; после сброса — прежние слова пустой очереди', async () => {
    await open();
    says(`${CUR}&set=4`, list([], 0));
    await pick(NAMES.set, 'Набор А');
    expect(screen.getByRole('cell', { name: NOTHING })).toBeVisible();
    expect(screen.queryByText(EMPTY)).toBeNull();
    says(CUR, EMPTY_CURRENT);
    await press(button(RESET));
    expect(listed()).toEqual([CUR, `${CUR}&set=4`, CUR]);
    expect(screen.getByRole('cell', { name: EMPTY })).toBeVisible();
    expect([screen.queryByText(NOTHING), absent(RESET)]).toEqual([null, true]);
    expect(chosen(NAMES.set)).toBe('Все наборы');
  });

  it('после сброса фокус — на первом отборе: кнопка исчезла, а место на странице не потеряно', async () => {
    await open();
    says(`${CUR}&mode=urgent`, list([17], 1));
    await pick(NAMES.mode, 'Срочный');
    act(() => button(RESET).focus());
    await press(button(RESET));
    expect(status('В работе')).toHaveFocus();
  });
});

describe('A1902: опрос с отбором', () => {
  it('A1902: опрос — с тем же отбором; сбой — строкой, под другим отбором её нет', async () => {
    await open();
    const urgent = `${CUR}&mode=urgent`;
    const working = { ...EMPTY_CURRENT.queue.counts, running: 1 };
    says(urgent, { ...EMPTY_CURRENT, queue: { ...EMPTY_CURRENT.queue, counts: working } });
    await pick(NAMES.mode, 'Срочный');
    await tick(4_999);
    expect(requests(urgent)).toHaveLength(1);
    answer('GET', urgent, dropped);
    await tick(1);
    expect(requests(urgent)).toHaveLength(2);
    expect(screen.getByRole('status')).toHaveTextContent(`Не обновилось: ${words.api.noResponse}`);
    answer('GET', `${CUR}&mode=economy`, never);
    await pick(NAMES.mode, 'Экономный');
    expect([screen.queryByRole('status'), screen.queryByText(/^Не обновилось/)]).toEqual([
      null,
      null,
    ]);
  });

  it('сбой отбора до его данных под другим отбором не показан', async () => {
    const container = await open();
    answer('GET', `${CUR}&mode=urgent`, dropped);
    await pick(NAMES.mode, 'Срочный');
    expect(screen.getByText(words.api.noResponse)).toBeVisible();
    answer('GET', `${CUR}&mode=economy`, never);
    await pick(NAMES.mode, 'Экономный');
    expect([screen.queryByText(words.api.noResponse), placeholders(container)]).toEqual([null, 3]);
  });
});

describe('A1903: карточка и возврат', () => {
  it('A1903: «Открыть» и «К аудитам» — отбор, вид и страница прежние', async () => {
    await open();
    says(`${CUR}&set=4`, list([21], 130));
    says(`${CUR_2}&set=4`, list([22], 130, 2));
    await pick(NAMES.set, 'Набор А');
    await press(button('Дальше'));
    answer('GET', '/api/audits/22', json(200, { ...CARDS.running, id: 22 }));
    await press(button('Открыть'));
    expect(screen.queryByRole('table')).toBeNull();
    await press(button('К аудитам'));
    expect([chosen(NAMES.set), row(22) !== null]).toEqual(['Набор А', true]);
    expect(view('Текущие')).toBeChecked();
    expect(screen.getByText('Показаны 101–130 из 130')).toBeVisible();
    expect(listed().at(-1)).toBe(`${CUR_2}&set=4`);
    expect(setReads()).toEqual([listPath()]);
  });
});

describe('форма создания и возврат', () => {
  it('«Создать аудит» и «К аудитам» — отбор и страница прежние, наборы заново не читаются', async () => {
    answerForm();
    await open();
    says(`${CUR}&set=4`, list([21], 130));
    says(`${CUR_2}&set=4`, list([22], 130, 2));
    await pick(NAMES.set, 'Набор А');
    await press(button('Дальше'));
    await press(button('Создать аудит'));
    expect(screen.queryByRole('table')).toBeNull();
    await press(button('К аудитам'));
    expect([chosen(NAMES.set), row(22) !== null]).toEqual(['Набор А', true]);
    expect(listed().at(-1)).toBe(`${CUR_2}&set=4`);
    expect(setReads()).toEqual([listPath()]);
  });
});

describe('A1904: список наборов', () => {
  it('A1904: страницы до `total` и больше ни одного; архив — с пометкой, черновика нет', async () => {
    const markup = '<img src=x onerror=alert(1)>';
    const many: SetItem[] = Array.from({ length: 46 }, (_, at) =>
      setItem(100 + at, at === 0 ? markup : `Набор № ${String(at)}`, 'active'),
    );
    const first = [...ITEMS_CHOICE, ...many];
    const twice = first[49] as SetItem;
    answerSetList({ items: first, total: 52 });
    const tail = [twice, setItem(300, 'Я последний', 'active')];
    answer('GET', listPath(50), json(200, { items: tail, total: 52 }));
    const container = await open();
    await tick(60_000);
    expect(setReads()).toEqual([listPath(), listPath(50)]);
    const names = options(NAMES.set);
    expect(names).toEqual([
      'Все наборы',
      'Все проверки',
      'Набор А',
      'Набор Б — в архиве',
      ...many.map(({ name }) => name),
      'Я последний',
    ]);
    expect(names).toContain(markup);
    expect(container.querySelector('img')).toBeNull();
  });
});

describe('A1905: сбой списка наборов', () => {
  it('A1905: таблица и прочие отборы работают; «Набор» закрыт до удачи, повтор — в срок', async () => {
    const first = Array.from({ length: 50 }, (_, at) => setItem(1 + at, `Н ${at}`, 'active'));
    answer('GET', listPath(), dropped);
    await open();
    expect(row(21)).toBeVisible();
    expect([select(NAMES.set).disabled, options(NAMES.set)]).toEqual([true, ['Все наборы']]);
    expect(screen.getByText(words.api.noResponse)).toBeVisible();
    says(`${CUR}&status=queued`, list([17], 1));
    says(`${CUR}&status=queued&mode=urgent`, list([19], 1));
    await press(status('В очереди'));
    await pick(NAMES.mode, 'Срочный');
    expect(row(19)).toBeVisible();

    answerSetList({ items: first, total: 51 });
    answer('GET', listPath(50), json(503, BUSY, { 'retry-after': '7' }));
    await press(button(RETRY));
    expect(screen.getByText(BUSY.detail ?? '')).toBeVisible();
    expect([select(NAMES.set).disabled, options(NAMES.set)]).toEqual([true, ['Все наборы']]);
    await tick(6_000);
    expect(button(RETRY)).toBeDisabled();
    await tick(1_000);
    expect(button(RETRY)).toBeEnabled();
    const rest = [setItem(90, 'Последний', 'active')];
    answer('GET', listPath(50), json(200, { items: rest, total: 51 }));
    await press(button(RETRY));
    expect([select(NAMES.set).disabled, options(NAMES.set).length]).toEqual([false, 52]);
    expect([absent(RETRY), screen.queryByText(BUSY.detail ?? '')]).toEqual([true, null]);
  });

  it('до ответа «Набор» закрыт, сбоя не видно', async () => {
    answer('GET', listPath(), never);
    await open();
    expect([select(NAMES.set).disabled, absent(RETRY)]).toEqual([true, true]);
  });
});

describe('A1906: числа при отборе', () => {
  it('A1906: числа и место — всей очереди, с подписью; без отбора подписи нет', async () => {
    await open();
    expect(screen.queryByText(/по всей очереди/i)).toBeNull();
    const item = { ...(L_cur.items[3] as AuditItem), place: 3 };
    const counts = { ...L_cur.queue.counts, queued: 4 };
    says(`${CUR}&mode=urgent`, {
      ...L_cur,
      items: [item],
      total: 1,
      queue: { ...L_cur.queue, counts },
    });
    await pick(NAMES.mode, 'Срочный');
    expect(screen.getByText(WHOLE.replace('в очереди 3', 'в очереди 4'))).toBeVisible();
    expect(screen.getByText('3-й в очереди')).toBeVisible();
  });
});

/** Перечитывание наборов поверх данных — как при новом открытии экрана с ответом в кэше. */
function Reread() {
  const client = useQueryClient();
  return (
    <button type="button" onClick={() => void client.invalidateQueries({ queryKey: SETS_KEY })}>
      перечитать
    </button>
  );
}

describe('перечитывание наборов поверх данных', () => {
  it('новый список — в отбор; сбой перечитывания — прежний список и текст с повтором', async () => {
    says(CUR, L_cur);
    const both = (
      <>
        <QueuePage />
        <Reread />
      </>
    );
    renderWithProviders(both, { signedIn: true });
    await tick();
    answerSetList({ items: [...ITEMS_CHOICE, setItem(13, 'Новый', 'active')], total: 5 });
    await press(button('перечитать'));
    expect(options(NAMES.set).at(-1)).toBe('Новый');
    answer('GET', listPath(), dropped);
    await press(button('перечитать'));
    expect([select(NAMES.set).disabled, options(NAMES.set).at(-1)]).toEqual([false, 'Новый']);
    expect(screen.getByText(words.api.noResponse)).toBeVisible();
    expect(button(RETRY)).toBeEnabled();
  });
});

const HERE = dirname(fileURLToPath(import.meta.url));
const RULES = parseBlocks(readFileSync(join(HERE, 'queue.module.css'), 'utf8'));
const PHONE = '@media (max-width: 48em)';

describe('A1907: раскладка отборов', () => {
  it('A1907: в ряд с переносом; на телефоне — в столбец, поля во всю ширину', () => {
    expect(RULES.get('.filters')).toMatchObject({ display: 'flex', 'flex-wrap': 'wrap' });
    expect(RULES.get('.choice')).toEqual({
      flex: '0 1 var(--audit-choice-width)',
      'min-width': '0',
    });
    expect(RULES.get(`${PHONE} .filters`)).toEqual({
      'flex-direction': 'column',
      'align-items': 'stretch',
    });
    expect(RULES.get(`${PHONE} .choice`)).toEqual({ flex: 'none' });
    expect(RULES.get(`${PHONE} .statuses`)).toEqual({
      'flex-direction': 'column',
      'align-items': 'stretch',
    });
  });

  it('A1907: ряд, поля, статусы и сброс — с классами правил', async () => {
    await open();
    says(`${CUR}&mode=urgent`, list([17], 1));
    await pick(NAMES.mode, 'Срочный');
    const filters = button(RESET).parentElement;
    expect(filters).toHaveClass(classes.filters ?? 'нет filters');
    expect(filters).toContainElement(select(NAMES.set));
    for (const name of Object.values(NAMES)) {
      expect(select(name).closest(`.${classes.choice ?? 'нет choice'}`)).not.toBeNull();
    }
    expect(ticks()[0]?.closest(`.${classes.statuses ?? 'нет statuses'}`)).not.toBeNull();
  });
});
