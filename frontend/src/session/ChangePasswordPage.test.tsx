// A1613–A1619, A1623: смена пароля — своего и разового. Договор Ч1.9: `POST /api/auth/password` с
// телом `{current, new}` → 200 `{pass, me}` (смена — новый вход); 422 `invalid` с `errors` — `loc` и
// `type`; 429 `too-many-attempts` со сроком; 503 `unavailable`. Фразы отказов — таблица «Фразы отказов
// смены» спеки; повтора нового пароля нет — вопрос 4 спеки, «Предлагаю так». Ожидания — литералами
// спеки (L36, L317).
import { type QueryClient } from '@tanstack/react-query';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { SERVICE_NAME } from '../brand';
import { reply, sample } from '../test/contract';
import { answer, json, type Reply, requests } from '../test/server';
import { ME_N, ME_U, P, P2, S, S3, signIn } from '../test/session';
import {
  dated,
  HEALTH,
  held,
  LOGOUT,
  otherTab,
  PASSWORD,
  renderApp,
  stored,
  tick,
  token,
  withData,
} from '../test/signedin';

const CHANGE = 'Сначала смените временный пароль';
const CHANGED = 'Пароль сменён — на других устройствах войдите заново';
const TOO_MANY = {
  detail: 'Слишком много попыток — подождите и повторите',
  kind: 'too-many-attempts',
  retry: true,
};
const UNAVAILABLE = sample('unavailable');

type Label = 'Текущий пароль' | 'Временный пароль' | 'Новый пароль';
const field = (label: Label): HTMLInputElement => screen.getByLabelText(label);
/** Кнопка формы: «Сменить пароль» есть и в блоке «кто я» — берём ту, что в форме смены. */
const form = (): HTMLElement => field('Новый пароль').closest('form') as HTMLElement;
const submit = (): HTMLButtonElement =>
  within(form()).getByRole('button', { name: 'Сменить пароль' });
const alert = (): string | null => within(form()).getByRole('alert').textContent;
const app = (): Promise<HTMLElement> =>
  screen.findByRole('heading', { level: 1, name: SERVICE_NAME });
const after = { ...ME_N, must_change_password: false };
/** Пропуск после смены — новый вход, со своим концом. */
const FRESH = { ...S, token: 't4', session_ends_at: '2099-12-11T04:00:00Z' };
const CHANGED_REPLY = dated(200, { pass: S3, me: after });

/** Отказ 422 смены: одна запись `errors` с полем тела и видом причины. */
const invalid = (loc: 'current' | 'new', type: string): Reply =>
  json(422, {
    detail: 'Запрос заполнен неверно — проверьте данные',
    kind: 'invalid',
    retry: false,
    errors: [{ loc: ['body', loc], type }],
  });

/** Вошёл `n` с разовым паролем — страница смены; проба клиента кэша. */
async function asN(): Promise<() => QueryClient | undefined> {
  signIn(json(200, ME_N));
  const client = renderApp();
  await screen.findByRole('heading', { level: 1, name: CHANGE });
  return client;
}

/** Вошёл `u`; «Сменить пароль» в блоке «кто я» — форма с текущим паролем. */
async function asU(user: UserEvent): Promise<() => QueryClient | undefined> {
  signIn(json(200, ME_U));
  const client = renderApp();
  await app();
  await user.click(screen.getByRole('button', { name: 'Сменить пароль' }));
  await screen.findByLabelText('Текущий пароль');
  return client;
}

/** Ввод паролей и «Сменить пароль»: у `n` — временный, у `u` — текущий. */
async function change(user: UserEvent, first: Label, current = P, next = P2): Promise<void> {
  await user.type(field(first), current);
  await user.type(field('Новый пароль'), next);
  await user.click(submit());
}

beforeEach(() => {
  answer('GET', HEALTH, reply(sample('health-ok')));
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('A1613, A1614: форма смены', () => {
  it('A1613: n с признаком «сменить пароль» — страница «Сначала смените временный пароль»: временный и новый пароль, кнопки показа, «Выйти»; данных приложения нет', async () => {
    await asN();
    expect(field('Временный пароль')).toHaveAttribute('type', 'password');
    expect(field('Новый пароль')).toHaveAttribute('type', 'password');
    expect(screen.queryByLabelText('Текущий пароль')).toBeNull();
    expect(screen.queryByLabelText('Повторите новый пароль')).toBeNull();
    const shows = within(form())
      .getAllByRole('button', { hidden: true })
      .filter((b) => b.getAttribute('aria-hidden') === 'true');
    expect(shows).toHaveLength(2);
    expect(screen.getByRole('button', { name: 'Выйти' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: SERVICE_NAME })).toBeNull();
    expect(requests(HEALTH)).toHaveLength(0);
  });

  it('A1613: вошёл u, любой запрос → 403 change-password — та же страница вместо приложения', async () => {
    answer(
      'GET',
      HEALTH,
      json(
        403,
        { detail: CHANGE, kind: 'change-password', retry: false },
        {
          'x-access-refusal': 'change-password',
        },
      ),
    );
    signIn(json(200, ME_U));
    renderApp();
    expect(await screen.findByRole('heading', { level: 1, name: CHANGE })).toBeInTheDocument();
    expect(field('Временный пароль')).toBeInTheDocument();
  });

  it('A1614: вошедший u — «Сменить пароль» в блоке «кто я»: та же форма с полем «Текущий пароль»', async () => {
    const user = userEvent.setup();
    await asU(user);
    expect(field('Текущий пароль')).toHaveAttribute('type', 'password');
    expect(field('Новый пароль')).toHaveAttribute('type', 'password');
    expect(screen.queryByLabelText('Временный пароль')).toBeNull();
  });
});

describe('A1615: смена удалась — новый вход', () => {
  it('A1615: n, смена → 200 — новый pass и me в хранилище и кэше, кэш прежнего входа пуст; строка «Пароль сменён…»; приложение', async () => {
    const user = userEvent.setup();
    answer('POST', PASSWORD, CHANGED_REPLY);
    const client = await asN();
    await change(user, 'Временный пароль');
    await app();
    expect(screen.getByText(CHANGED)).toBeInTheDocument();
    expect(stored()).toEqual(S3);
    expect(client()?.getQueryData(['me'])).toEqual(after);
    const [sent] = requests(PASSWORD);
    expect(token(sent)).toBe('t1');
    expect(JSON.parse(String(sent?.init.body))).toEqual({ current: P, new: P2 });
    // Приложение после смены — с новым пропуском.
    await waitFor(() => expect(requests(HEALTH).map(token)).toEqual(['t3']));
  });

  it('A1615: u, смена → 200 — кэш прежнего входа пуст: данные приложения перечитаны с новым пропуском; строка «Пароль сменён…»', async () => {
    const user = userEvent.setup();
    answer('POST', PASSWORD, dated(200, { pass: S3, me: ME_U }));
    const client = await asU(user);
    await waitFor(() => expect(requests(HEALTH)).toHaveLength(1));
    await change(user, 'Текущий пароль');
    expect(await screen.findByText(CHANGED)).toBeInTheDocument();
    expect(stored()).toEqual(S3);
    await waitFor(() => expect(requests(HEALTH).map(token)).toEqual(['t1', 't3']));
    expect(withData(client())).toEqual(expect.arrayContaining([['me']]));
  });
});

/** Фразы отказов смены — таблица спеки: вид отказа, поле, фраза. */
const PHRASES: [string, 'current' | 'new', Label, string][] = [
  ['password_same', 'new', 'Новый пароль', 'Новый пароль совпадает с прежним — возьмите другой'],
  ['password_empty', 'new', 'Новый пароль', 'Пароль пуст'],
  [
    'password_short',
    'new',
    'Новый пароль',
    'Пароль короче 15 знаков. Длина надёжнее сложности: возьмите три-четыре случайных слова подряд',
  ],
  ['password_long', 'new', 'Новый пароль', 'Пароль длиннее 256 знаков'],
  [
    'password_encoding',
    'new',
    'Новый пароль',
    'В пароле знак, который нельзя сохранить: наберите пароль заново',
  ],
  [
    'password_common',
    'new',
    'Новый пароль',
    'Этот пароль есть в списке частых и утёкших — его подбирают первым. Возьмите три-четыре ' +
      'случайных слова подряд',
  ],
  [
    'password_context',
    'new',
    'Новый пароль',
    'В пароле имя сервиса или слова учётки — возьмите другой',
  ],
  ['password_novel', 'new', 'Новый пароль', 'Пароль не подошёл под правило — возьмите другой'],
];

describe('A1616: отказ 422 — фраза у своего поля', () => {
  it.each(PHRASES)('A1616: u, 422 %s — фраза у поля «%3$s»', async (type, loc, label, phrase) => {
    const user = userEvent.setup();
    answer('POST', PASSWORD, invalid(loc, type));
    await asU(user);
    await change(user, 'Текущий пароль');
    await waitFor(() => expect(field(label)).toHaveAccessibleDescription(phrase));
    expect(field(label)).toHaveAttribute('aria-invalid', 'true');
  });

  it('A1616: u, 422 password_wrong — «Пароль не подошёл» у поля «Текущий пароль»', async () => {
    const user = userEvent.setup();
    answer('POST', PASSWORD, invalid('current', 'password_wrong'));
    await asU(user);
    await change(user, 'Текущий пароль');
    await waitFor(() =>
      expect(field('Текущий пароль')).toHaveAccessibleDescription('Пароль не подошёл'),
    );
  });

  it('A1616: n, 422 password_wrong — у поля «Временный пароль»: срок прошёл или не подошёл, новый выдаёт Админ', async () => {
    const user = userEvent.setup();
    answer('POST', PASSWORD, invalid('current', 'password_wrong'));
    await asN();
    await change(user, 'Временный пароль');
    await waitFor(() =>
      expect(field('Временный пароль')).toHaveAccessibleDescription(
        'Временный пароль не подошёл или его срок прошёл — новый выдаёт Админ',
      ),
    );
  });
});

describe('A1617, A1618: срок, сбой и одно нажатие', () => {
  it('A1617: 429 too-many-attempts, Retry-After: 30 — текст и счёт срока, кнопка заперта до конца срока', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    answer('POST', PASSWORD, json(429, TOO_MANY, { 'retry-after': '30' }));
    await asU(user);
    await change(user, 'Текущий пароль');
    await waitFor(() => expect(alert()).toBe(TOO_MANY.detail));
    expect(screen.getByRole('timer')).toHaveTextContent('Повторить можно через 30 с');
    expect(submit()).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(29_000));
    expect(submit()).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(1_500));
    expect(submit()).toBeEnabled();
    expect(requests(PASSWORD)).toHaveLength(1);
  });

  it('A1617: 503 unavailable — текст сервиса и повтор', async () => {
    const user = userEvent.setup();
    answer('POST', PASSWORD, reply(UNAVAILABLE));
    await asU(user);
    await change(user, 'Текущий пароль');
    await waitFor(() => expect(alert()).toBe(UNAVAILABLE.body.detail));
    expect(submit()).toBeEnabled();
  });

  it('A1615, A1622: вход продлён, пока смена в пути, — ответ этому же человеку: новый пропуск в хранилище, строка «Пароль сменён…»', async () => {
    const user = userEvent.setup();
    const late = held(dated(200, { pass: FRESH, me: ME_U }));
    answer('POST', PASSWORD, late.reply);
    await asU(user);
    await change(user, 'Текущий пароль');
    act(() => otherTab(S3));
    late.release();
    expect(await screen.findByText(CHANGED)).toBeInTheDocument();
    expect(stored()).toEqual(FRESH);
  });

  it('A713, A1622: «Выйти», пока смена в пути; ответила смена, затем выход — 403: вышли, нового пропуска в хранилище нет', async () => {
    const user = userEvent.setup();
    const changing = held(dated(200, { pass: FRESH, me: ME_U }));
    const leaving = held(reply(sample('signed-out')));
    answer('POST', PASSWORD, changing.reply);
    answer('POST', LOGOUT, leaving.reply);
    await asU(user);
    await change(user, 'Текущий пароль');
    await user.click(screen.getByRole('button', { name: 'Выйти' }));
    changing.release();
    await tick();
    leaving.release();
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Вы вышли на всех устройствах'),
    );
    expect(stored()).toBeNull();
  });

  it('A1618: два нажатия «Сменить пароль», пока ответа нет, — запрос один', async () => {
    const user = userEvent.setup();
    const late = held(CHANGED_REPLY);
    answer('POST', PASSWORD, late.reply);
    await asN();
    await user.type(field('Временный пароль'), P);
    await user.type(field('Новый пароль'), P2);
    act(() => {
      submit().click();
      submit().click();
    });
    await tick();
    expect(requests(PASSWORD)).toHaveLength(1);
    late.release();
    await app();
    expect(requests(PASSWORD)).toHaveLength(1);
  });
});

describe('A1619, A1623: пароли — только в теле запроса; подсказки менеджеру паролей', () => {
  it.each<[string, Reply]>([
    ['200', CHANGED_REPLY],
    ['422', invalid('new', 'password_short')],
  ])(
    'A1619: смена → %s — поля паролей пусты; копий P и P2 нет в кэше мутаций, в адресах запросов и в записях хранилищ — только в теле запроса смены',
    async (_, answered) => {
      const user = userEvent.setup();
      const writes = vi.spyOn(Storage.prototype, 'setItem');
      const idb = { open: vi.fn() };
      vi.stubGlobal('indexedDB', idb);
      answer('POST', PASSWORD, answered);
      const client = await asN();
      await change(user, 'Временный пароль');
      await waitFor(() => expect(requests(PASSWORD)).toHaveLength(1));
      await tick();
      for (const label of ['Временный пароль', 'Новый пароль'] as const) {
        if (screen.queryByLabelText(label)) expect(field(label).value).toBe('');
      }
      const has = (text: string): boolean => text.includes(P) || text.includes(P2);
      const mutations = client()
        ?.getMutationCache()
        .getAll()
        .map((mutation) => JSON.stringify(mutation.state.variables ?? null));
      expect(mutations?.filter(has)).toEqual([]);
      expect(requests().filter((seen) => has(seen.path))).toEqual([]);
      const bodies = requests().filter((seen) => has(String(seen.init.body ?? '')));
      expect(bodies.map((seen) => `${seen.method} ${seen.path}`)).toEqual([`POST ${PASSWORD}`]);
      expect(writes.mock.calls.filter((call) => has(call.join(' ')))).toEqual([]);
      expect(idb.open).not.toHaveBeenCalled();
    },
  );

  it('A1623: подсказки менеджеру паролей — текущий и временный current-password, новый new-password; вставка не заперта ни в одном', async () => {
    const user = userEvent.setup();
    await asU(user);
    expect(field('Текущий пароль')).toHaveAttribute('autocomplete', 'current-password');
    expect(field('Новый пароль')).toHaveAttribute('autocomplete', 'new-password');
    for (const label of ['Текущий пароль', 'Новый пароль'] as const) {
      await user.click(field(label));
      await user.paste(P);
      expect(field(label).value).toBe(P);
    }
  });

  it('A1623: у n — временный current-password, новый new-password; вставка не заперта', async () => {
    const user = userEvent.setup();
    await asN();
    expect(field('Временный пароль')).toHaveAttribute('autocomplete', 'current-password');
    expect(field('Новый пароль')).toHaveAttribute('autocomplete', 'new-password');
    for (const label of ['Временный пароль', 'Новый пароль'] as const) {
      await user.click(field(label));
      await user.paste(P2);
      expect(field(label).value).toBe(P2);
    }
  });
});
