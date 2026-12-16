// A712–A715, A1600, A1601: блок «кто я» — почта, роль словами, «Выйти» на всех устройствах; выход и
// его ответы, одно нажатие — один запрос, выход в другой вкладке. Ответы выхода — по договору Ч1.9:
// 204 без тела, повторный выход — 403 `signed-out`. Текст выхода без подтверждения — «Предлагаю
// так» вопроса 1 спеки. Ожидания — литералами спеки (L36, L317).
import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { SERVICE_NAME } from '../brand';
import { reply, sample } from '../test/contract';
import { answer, json, type Reply, requests } from '../test/server';
import { ME_A, ME_M, ME_N, ME_PATH, ME_U, S2, S3, signIn } from '../test/session';
import {
  dropped,
  enter,
  fire,
  hang,
  HEALTH,
  held,
  LOGOUT,
  otherTab,
  renderApp,
  signedOut,
  stored,
  tick,
  token,
  unseen,
  WAKES,
  withData,
} from '../test/signedin';

const BYE = 'Вы вышли на всех устройствах';
const UNCONFIRMED =
  'Сервер не подтвердил выход. Здесь вы вышли, на других устройствах вход живёт до срока — ' +
  'войдите и выйдите снова, когда сервис ответит';
const ENDED = 'Вход закончился — войдите снова';
const EVERYWHERE = 'на всех устройствах';
const CHANGE = 'Сначала смените временный пароль';
const ROLES = ['Админ', 'Руководитель', 'Юзер'];
const PROXY_PAGE = '<html><body><h1>429 Too Many Requests</h1><hr>nginx</body></html>';

const out = (): HTMLElement => screen.getByRole('button', { name: 'Выйти' });
const status = (): string | null => screen.getByRole('status').textContent;
const app = (): Promise<HTMLElement> =>
  screen.findByRole('heading', { level: 1, name: SERVICE_NAME });
const login = (): HTMLElement | null => screen.queryByRole('heading', { level: 1, name: 'Вход' });
const body = (): string => document.body.textContent ?? '';

beforeEach(() => {
  answer('GET', HEALTH, reply(sample('health-ok')));
});

afterEach(() => {
  vi.useRealTimers();
});

describe('A712, A1600: кто вошёл — видно', () => {
  it.each([
    ['a', ME_A, 'Админ'],
    ['m', ME_M, 'Руководитель'],
  ])(
    'A712: вошёл как %s — почта текстом, роль словами; «Выйти» и рядом «на всех устройствах»',
    async (_, me, role) => {
      signIn(json(200, me));
      renderApp();
      await app();
      expect(body()).toContain(me.email);
      expect(ROLES.filter((word) => body().includes(word))).toEqual([role]);
      expect(screen.getByText(EVERYWHERE)).toBeInTheDocument();
      // «Рядом» — для чтеца экрана тоже: слова — описание кнопки.
      expect(out()).toHaveAccessibleDescription(EVERYWHERE);
    },
  );

  it('A1600: вошёл как u — роль «Юзер»', async () => {
    signIn(json(200, ME_U));
    renderApp();
    await app();
    expect(body()).toContain(ME_U.email);
    expect(ROLES.filter((word) => body().includes(word))).toEqual(['Юзер']);
  });

  it('A1600: у n с признаком «сменить пароль» — блок «кто я» и «Выйти» на странице смены временного пароля', async () => {
    signIn(json(200, ME_N));
    renderApp();
    await screen.findByRole('heading', { level: 1, name: CHANGE });
    expect(body()).toContain(ME_N.email);
    expect(out()).toHaveAccessibleDescription(EVERYWHERE);
    expect(screen.queryByRole('heading', { name: SERVICE_NAME })).toBeNull();
  });
});

describe('A713–A715: выход — на всех устройствах, словами', () => {
  it('A713: «Выйти» → 204: выход с t1, ключ снят, кэш пуст, вход с причиной «Вы вышли на всех устройствах»; после входа m — «кто я» и данные только его', async () => {
    const user = userEvent.setup();
    answer('POST', LOGOUT, signedOut);
    signIn();
    const client = renderApp();
    await app();
    await user.click(out());
    await waitFor(() => expect(status()).toBe(BYE));
    expect(requests(LOGOUT).map(token)).toEqual(['t1']);
    expect(stored()).toBeNull();
    expect(withData(client())).toEqual([]);
    const before = requests().length;
    await enter(user, { pass: S2, me: ME_M });
    await app();
    await waitFor(() => expect(body()).toContain(ME_M.email));
    expect(body()).not.toContain(ME_A.email);
    expect(client()?.getQueryData(['me'])).toEqual(ME_M);
    // После выхода запросы — только вход m и его данные: ни одного с прежним пропуском.
    expect(requests().slice(before).map(token)).not.toContain('t1');
  });

  // Выход без подтверждения — вопрос 1 спеки, «Предлагаю так»: здесь вышли всё равно.
  it.each<[string, Reply, string]>([
    ['403 signed-out', reply(sample('signed-out')), BYE],
    ['обрыв', dropped, UNCONFIRMED],
    ['503 busy', reply(sample('busy')), UNCONFIRMED],
    ['500 internal', reply(sample('internal')), UNCONFIRMED],
    ['429 страницей прокси', () => new Response(PROXY_PAGE, { status: 429 }), UNCONFIRMED],
    ['401 пароля сайта', () => new Response('', { status: 401 }), UNCONFIRMED],
  ])(
    'A714: «Выйти» → %s — ключ снят, кэш пуст, вход с причиной словами',
    async (_, answered, reason) => {
      const user = userEvent.setup();
      answer('POST', LOGOUT, answered);
      signIn();
      const client = renderApp();
      await app();
      await user.click(out());
      await waitFor(() => expect(status()).toBe(reason));
      expect(stored()).toBeNull();
      expect(withData(client())).toEqual([]);
    },
  );

  it('A714: «Выйти» — ответа нет 15 с: выход не подтверждён — ключ снят, кэш пуст, причина словами', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    answer('POST', LOGOUT, hang);
    signIn();
    const client = renderApp();
    await app();
    await user.click(out());
    await act(() => vi.advanceTimersByTimeAsync(15_000));
    await waitFor(() => expect(status()).toBe(UNCONFIRMED));
    expect(stored()).toBeNull();
    expect(withData(client())).toEqual([]);
  });

  it('A715: два нажатия «Выйти», пока ответа нет, — запрос выхода один', async () => {
    const late = held(signedOut);
    answer('POST', LOGOUT, late.reply);
    signIn();
    renderApp();
    await app();
    act(() => {
      out().click();
      out().click();
    });
    await tick();
    expect(requests(LOGOUT)).toHaveLength(1);
    late.release();
    await waitFor(() => expect(status()).toBe(BYE));
    expect(requests(LOGOUT)).toHaveLength(1);
  });
});

describe('A713, A714: нажатие «Выйти» продлило вход', () => {
  it.each<[string, Reply, string]>([
    ['204', signedOut, BYE],
    ['503 busy', reply(sample('busy')), UNCONFIRMED],
  ])(
    'A713, A714: вход продлён, пока «Выйти» в пути, → %s — продлённый пропуск тоже снят',
    async (_, answered, reason) => {
      const user = userEvent.setup();
      const late = held(answered);
      answer('POST', LOGOUT, late.reply);
      signIn();
      const client = renderApp();
      await app();
      await user.click(out());
      act(() => otherTab(S3));
      late.release();
      await waitFor(() => expect(status()).toBe(reason));
      expect(stored()).toBeNull();
      expect(withData(client())).toEqual([]);
    },
  );
});

describe('A1601: выход в другой вкладке', () => {
  it('A1601: в первой вкладке «Выйти» → 204 — вторая без запроса видит снятый ключ: вход с причиной «Вход закончился — войдите снова», кэш пуст', async () => {
    signIn();
    const client = renderApp();
    await app();
    const before = requests().length;
    act(() => otherTab(null));
    await waitFor(() => expect(status()).toBe(ENDED));
    expect(login()).toBeInTheDocument();
    expect(withData(client())).toEqual([]);
    await tick();
    expect(requests()).toHaveLength(before);
    // «Вы вышли на всех устройствах» — только во вкладке, где нажали «Выйти».
    expect(body()).not.toContain(BYE);
    expect(requests(ME_PATH).map(token)).toEqual(['t1']);
  });

  it.each(WAKES)(
    'A1601: в первой вкладке «Выйти» → 204, событие хранилища во вторую не дошло (страница из кэша «назад/вперёд»); вторая проснулась — %s: без запроса вход с причиной «Вход закончился — войдите снова», кэш пуст',
    async (type, target) => {
      signIn();
      const client = renderApp();
      await app();
      const before = requests().length;
      unseen(null);
      fire(target, type);
      await waitFor(() => expect(status()).toBe(ENDED));
      expect(login()).toBeInTheDocument();
      expect(withData(client())).toEqual([]);
      await tick();
      expect(requests()).toHaveLength(before);
    },
  );
});
