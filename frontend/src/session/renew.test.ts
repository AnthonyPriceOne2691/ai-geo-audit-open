// A1602–A1607, A1622: продление пропуска — только по действиям человека и не чаще шага. Шаг — по
// вопросу 2 спеки, «Предлагаю так»: двенадцатая часть простоя, при часе — 5 мин; простой экран
// берёт из пропуска — `expires_at` минус часы сервиса в заголовке `Date` ответа, что принёс пропуск.
// Договор Ч1.9: `POST /api/auth/renew` → 200 `{pass}`; продлённый и прежний пропуск годны оба.
// Ожидания — литералами спеки (L36, L317).
import { act, screen, waitFor } from '@testing-library/react';
import type { UserEvent } from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { SERVICE_NAME } from '../brand';
import { reply, sample } from '../test/contract';
import { answer, json, type Reply, requests } from '../test/server';
import { ME_A, ME_M, ME_N, ME_PATH, ME_U, P, P2, S, S2, S3, T0 } from '../test/session';
import {
  advance,
  clocked,
  dated,
  dropped,
  enter,
  fire,
  hang,
  HEALTH,
  held,
  iso,
  LOGOUT,
  MIN,
  otherTab,
  PASSWORD,
  refocus,
  RENEW,
  renderApp,
  renewedAs,
  SECOND,
  signedOut,
  stored,
  tick,
  token,
  unseen,
  WAKES,
  withData,
} from '../test/signedin';

const ENDED = 'Вход закончился — войдите снова';
const IDLE = 'Вы долго не работали — войдите снова';
const BYE = 'Вы вышли на всех устройствах';

const app = (): Promise<HTMLElement> =>
  screen.findByRole('heading', { level: 1, name: SERVICE_NAME });
const status = (): string | null => screen.getByRole('status').textContent;

/** Действия человека в окне приложения — то, что продлевает вход (вопрос 2 спеки). */
const ACTIONS: [string, (user: UserEvent) => Promise<void> | void][] = [
  ['нажатие клавиши', (user) => user.keyboard('a')],
  ['клик', (user) => user.click(document.body)],
  ['касание', () => fire(document.body, 'touchstart')],
  ['прокрутка колесом', () => fire(document.body, 'wheel')],
];

beforeEach(() => {
  answer('GET', HEALTH, reply(sample('health-ok')));
});

afterEach(() => {
  vi.useRealTimers();
});

/** Вошёл формой в `T0` с `S` — час простоя, шаг 5 мин; ответ продления — `t3`. */
async function enteredAt(
  pass = S,
): Promise<{ user: UserEvent; client: ReturnType<typeof renderApp> }> {
  const user = clocked();
  const client = renderApp();
  await enter(user, { pass, at: T0 });
  await app();
  answer('POST', RENEW, renewedAs('t3'));
  return { user, client };
}

describe('A1602–A1604: продление — по действиям человека, не чаще шага', () => {
  it.each(ACTIONS)(
    'A1602: пропуск выдан больше шага назад; %s — один renew; новый pass в хранилище, следующий запрос — с ним',
    async (_, act) => {
      const { user } = await enteredAt();
      await advance(5 * MIN + SECOND);
      await act(user);
      await waitFor(() => expect(stored()?.token).toBe('t3'));
      expect(requests(RENEW).map(token)).toEqual(['t1']);
      answer('GET', ME_PATH, json(200, ME_A));
      refocus();
      await waitFor(() => expect(requests(ME_PATH).map(token)).toEqual(['t3']));
    },
  );

  it('A1603: пропуск выдан меньше шага назад — действия подряд не продлевают; после шага — одно продление на серию', async () => {
    const { user } = await enteredAt();
    await advance(MIN);
    await user.keyboard('abc');
    await user.click(document.body);
    fire(document.body, 'wheel');
    await tick();
    expect(requests(RENEW)).toHaveLength(0);
    await advance(4 * MIN + SECOND);
    await user.keyboard('abc');
    await user.click(document.body);
    fire(document.body, 'touchstart');
    await waitFor(() => expect(stored()?.token).toBe('t3'));
    expect(requests(RENEW)).toHaveLength(1);
    // Новый пропуск выдан только что: следующий шаг — от него.
    await advance(4 * MIN);
    await user.keyboard('a');
    await tick();
    expect(requests(RENEW)).toHaveLength(1);
  });

  it('A1603: простой другой настройкой — шаг его двенадцатая часть: при 24 мин — 2 мин', async () => {
    const short = { ...S, expires_at: iso(T0 + 24 * MIN) };
    const { user } = await enteredAt(short);
    await advance(2 * MIN - 5 * SECOND);
    await user.keyboard('a');
    await tick();
    expect(requests(RENEW)).toHaveLength(0);
    await advance(10 * SECOND);
    await user.keyboard('a');
    await waitFor(() => expect(requests(RENEW)).toHaveLength(1));
  });

  it('A1604: человек не трогает окно — renew ни разу: «кто я» при возврате во вкладку, фоновые запросы экрана, движение мыши', async () => {
    const { client } = await enteredAt();
    answer('GET', ME_PATH, json(200, ME_A));
    await advance(10 * MIN);
    refocus();
    await waitFor(() => expect(requests(ME_PATH)).toHaveLength(1));
    await act(() => client()?.refetchQueries());
    fire(document.body, 'mousemove');
    fire(document.body, 'pointermove');
    fire(document, 'visibilitychange');
    fire(window, 'focus');
    await advance(10 * MIN);
    await tick();
    expect(requests(RENEW)).toHaveLength(0);
  });
});

describe('A1605, A1606: отказ и сбой продления', () => {
  it('A1605: продление → 403 signed-out — вход с причиной «Вход закончился — войдите снова», ключ снят, кэш пуст', async () => {
    const { user, client } = await enteredAt();
    answer('POST', RENEW, reply(sample('signed-out')));
    await advance(5 * MIN + SECOND);
    await user.keyboard('a');
    await waitFor(() => expect(status()).toBe(ENDED));
    expect(stored()).toBeNull();
    expect(withData(client())).toEqual([]);
  });

  it.each<[string, Reply]>([
    ['обрыв', dropped],
    ['503 busy', reply(sample('busy'))],
  ])(
    'A1606: продление → %s — пропуск прежний, человек работает дальше; следующее действие после шага — новое продление',
    async (_, failed) => {
      const { user } = await enteredAt();
      answer('POST', RENEW, failed);
      await advance(5 * MIN + SECOND);
      await user.keyboard('a');
      await waitFor(() => expect(requests(RENEW)).toHaveLength(1));
      await tick();
      expect(stored()).toEqual(S);
      expect(screen.queryByRole('heading', { name: 'Вход' })).toBeNull();
      expect(await app()).toBeInTheDocument();
      answer('POST', RENEW, renewedAs('t3'));
      await advance(5 * MIN + SECOND);
      await user.keyboard('a');
      await waitFor(() => expect(stored()?.token).toBe('t3'));
      expect(requests(RENEW).map(token)).toEqual(['t1', 't1']);
    },
  );
});

describe('A1607: продление в другой вкладке', () => {
  it('A1607: вторая вкладка продлила пропуск (тот же session_ends_at) — первая берёт его следующим запросом, кэш не чистится', async () => {
    const { client } = await enteredAt();
    act(() => otherTab(S3));
    await tick();
    expect(client()?.getQueryData(['me'])).toEqual(ME_A);
    expect(screen.queryByRole('heading', { name: 'Вход' })).toBeNull();
    answer('GET', ME_PATH, json(200, ME_A));
    refocus();
    await waitFor(() => expect(requests(ME_PATH).map(token)).toEqual(['t3']));
  });

  it('A1607: в другой вкладке пропуск с другим session_ends_at — новый вход: кэш пуст, «кто я» перечитан с t2 (как A700, A701)', async () => {
    const { client } = await enteredAt();
    answer('GET', ME_PATH, json(200, ME_M));
    act(() => otherTab(S2));
    expect(withData(client())).toEqual([]);
    await waitFor(() => expect(requests(ME_PATH).map(token)).toEqual(['t2']));
  });

  it.each(WAKES)(
    'A1607: вторая вкладка продлила пропуск, событие хранилища сюда не дошло (страница из кэша «назад/вперёд»); проснулась — %s: тот же вход, кэш не чистится',
    async (type, target) => {
      const { client } = await enteredAt();
      const kept = withData(client());
      answer('GET', ME_PATH, json(200, ME_A));
      unseen(S3);
      fire(target, type);
      // Чистка кэша при потере синхронна; пауза — чтобы проверки не прошли раньше чистки, если та
      // станет асинхронной.
      await tick();
      expect(kept).not.toEqual([]);
      expect(withData(client())).toEqual(kept);
      expect(screen.queryByRole('heading', { name: 'Вход' })).toBeNull();
    },
  );

  it.each(WAKES)(
    'A1607: в другой вкладке вошёл m (другой session_ends_at), событие хранилища сюда не дошло (страница из кэша «назад/вперёд»); проснулась — %s: новый вход, кэш пуст, «кто я» перечитан с t2 (как A700, A701)',
    async (type, target) => {
      const { client } = await enteredAt();
      answer('GET', ME_PATH, json(200, ME_M));
      unseen(S2);
      fire(target, type);
      expect(withData(client())).toEqual([]);
      await waitFor(() => expect(requests(ME_PATH).map(token)).toEqual(['t2']));
    },
  );
});

/** Ответ с пропуском в полёте: продление по действию или смена пароля `n`; `lead` — сколько
 *  человек не трогал окно до этого. Ответ держит тест, и в полёте он — меньше предела клиента 15 с. */
type Flight = (user: UserEvent, lead: number) => Promise<{ release: () => void }>;

const renewing: Flight = async (user, lead) => {
  const late = held(renewedAs('t3'));
  answer('POST', RENEW, late.reply);
  await advance(lead);
  await user.keyboard('a');
  await waitFor(() => expect(requests(RENEW)).toHaveLength(1));
  return late;
};

const changing: Flight = async (user, lead) => {
  const after = { ...ME_N, must_change_password: false };
  const late = held(dated(200, { pass: S3, me: after }));
  answer('POST', PASSWORD, late.reply);
  // Набор пароля — тоже действие: продление, если шаг прошёл, висит и в гонку не входит.
  answer('POST', RENEW, hang);
  await advance(lead);
  await user.type(screen.getByLabelText('Временный пароль'), P);
  await user.type(screen.getByLabelText('Новый пароль'), P2);
  await user.keyboard('{Enter}');
  await waitFor(() => expect(requests(PASSWORD)).toHaveLength(1));
  return late;
};

/** Что случилось, пока ответ в полёте; сколько до этого человек не трогал окно; чей пропуск после
 *  этого лежит в хранилище. Конец простоя — через 6 с после действия за 5 с до конца пропуска: ответ
 *  ещё в полёте. */
const INTERRUPTS: [string, number, (user: UserEvent) => Promise<void>, string | null][] = [
  [
    '«Выйти» → 204',
    5 * MIN + SECOND,
    async (user) => {
      answer('POST', LOGOUT, signedOut);
      await user.click(screen.getByRole('button', { name: 'Выйти' }));
      await waitFor(() => expect(status()).toBe(BYE));
    },
    null,
  ],
  [
    'конец простоя и вход m',
    60 * MIN - 5 * SECOND,
    async (user) => {
      await advance(6 * SECOND);
      await waitFor(() => expect(status()).toBe(IDLE));
      // Пропуск m — свежий: у S2 срок простоя тот же, что у S, и к концу простоя u он уже вышел.
      await enter(user, { pass: { ...S2, expires_at: iso(Date.now() + 60 * MIN) }, me: ME_M });
      await app();
    },
    't2',
  ],
  [
    'выход в другой вкладке',
    5 * MIN + SECOND,
    async () => {
      act(() => otherTab(null));
      await waitFor(() => expect(status()).toBe(ENDED));
    },
    null,
  ],
];

describe('A1622: ответ с пропуском — только поверх пропуска того же входа', () => {
  it.each(INTERRUPTS)(
    'A1622: продление u в полёте; до ответа — %s; затем renew → 200: продлённого пропуска нет ни в хранилище, ни в запросах',
    async (_, lead, interrupt, left) => {
      const user = clocked();
      renderApp();
      await enter(user, { me: ME_U, at: T0 });
      await app();
      const late = await renewing(user, lead);
      await interrupt(user);
      late.release();
      await tick();
      expect(stored()?.token ?? null).toBe(left);
      expect(requests().map(token)).not.toContain('t3');
    },
  );

  it.each(INTERRUPTS)(
    'A1622: смена пароля n в полёте; до ответа — %s; затем 200 смены: нового пропуска нет ни в хранилище, ни в запросах',
    async (_, lead, interrupt, left) => {
      const user = clocked();
      renderApp();
      await enter(user, { me: ME_N, at: T0 });
      await screen.findByLabelText('Новый пароль');
      const late = await changing(user, lead);
      await interrupt(user);
      late.release();
      await tick();
      expect(stored()?.token ?? null).toBe(left);
      expect(requests().map(token)).not.toContain('t3');
    },
  );
});
