// A1608–A1612: простой и конец входа — экран гаснет сам, без запроса к сервису. Сроки `expires_at` и
// `session_ends_at` приходят с пропуском (договор Ч1.9); остаток — от часов сервиса в заголовке
// `Date` ответа, что принёс пропуск. Сон компьютера — `vi.setSystemTime` без прокрутки таймеров:
// часы стены прыгают, таймеры сдвигаются вместе с ними и не срабатывают. Предупреждение перед
// концом простоя — «да» на вопрос 3 спеки. Ожидания — литералами спеки (L36, L317).
import { screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { getJson } from '../api/client';
import { SERVICE_NAME } from '../brand';
import { reply, sample } from '../test/contract';
import { answer, json, requests } from '../test/server';
import { ME_A, ME_PATH, S, T0 } from '../test/session';
import {
  advance,
  clocked,
  enter,
  fire,
  HEALTH,
  iso,
  MIN,
  RENEW,
  renderApp,
  renewedAs,
  SECOND,
  stored,
  tick,
  token,
  withData,
} from '../test/signedin';

const IDLE = 'Вы долго не работали — войдите снова';
const SESSION_END = 'Срок входа закончился — войдите снова';
const WARNING = 'Через 2 мин вход закончится — вы долго не работали';
const GO_ON = 'Продолжить работу';

const app = (): Promise<HTMLElement> =>
  screen.findByRole('heading', { level: 1, name: SERVICE_NAME });
const inApp = (): boolean => screen.queryByRole('heading', { name: SERVICE_NAME }) !== null;
const status = (): string | null => screen.queryByRole('status')?.textContent ?? null;
const anything = (body: unknown): body is unknown => body !== undefined;

beforeEach(() => {
  answer('GET', HEALTH, reply(sample('health-ok')));
});

afterEach(() => {
  vi.useRealTimers();
});

describe('A1608, A1609: простой и конец входа', () => {
  it('A1608: наступил expires_at, действий не было — без запроса: ключ снят, кэш пуст, вход с причиной «Вы долго не работали — войдите снова»', async () => {
    const user = clocked();
    const client = renderApp();
    await enter(user, { at: T0 });
    await app();
    const before = requests().length;
    await advance(59 * MIN);
    expect(inApp()).toBe(true);
    await advance(MIN + SECOND);
    await waitFor(() => expect(status()).toBe(IDLE));
    expect(stored()).toBeNull();
    expect(withData(client())).toEqual([]);
    expect(requests()).toHaveLength(before);
  });

  it('A1609: наступил session_ends_at — без запроса: ключ снят, кэш пуст, вход с причиной «Срок входа закончился — войдите снова»', async () => {
    // Конец входа ближе часа простоя: сервис кладёт в `expires_at` его же (договор Ч1.9).
    const last = { ...S, expires_at: iso(T0 + 40 * MIN), session_ends_at: iso(T0 + 40 * MIN) };
    const user = clocked();
    const client = renderApp();
    await enter(user, { pass: last, at: T0 });
    await app();
    const before = requests().length;
    await advance(40 * MIN + SECOND);
    await waitFor(() => expect(status()).toBe(SESSION_END));
    expect(stored()).toBeNull();
    expect(withData(client())).toEqual([]);
    expect(requests()).toHaveLength(before);
  });
});

describe('A1610, A1611: часы компьютера и сон', () => {
  it('A1610: часы компьютера на 10 мин впереди сервера — экран гаснет по сроку сервера, а не на 10 мин раньше', async () => {
    const user = clocked(T0 + 10 * MIN);
    renderApp();
    await enter(user, { at: T0 });
    await app();
    // 55 мин по часам сервиса: по часам компьютера срок уже 5 мин как вышел, по сервису — нет.
    await advance(55 * MIN);
    expect(inApp()).toBe(true);
    await advance(5 * MIN + SECOND);
    await waitFor(() => expect(status()).toBe(IDLE));
  });

  it.each<[string, EventTarget, string]>([
    ['visibilitychange', document, 'visibilitychange'],
    ['focus', window, 'focus'],
    ['pageshow', window, 'pageshow'],
  ])(
    'A1611: компьютер спал дольше expires_at, таймеры не сработали; проснулся — %s: экран гаснет на этом событии',
    async (_, target, type) => {
      const user = clocked();
      renderApp();
      await enter(user, { at: T0 });
      await app();
      const before = requests().length;
      vi.setSystemTime(T0 + 61 * MIN);
      await tick();
      fire(target, type);
      await waitFor(() => expect(status()).toBe(IDLE));
      expect(stored()).toBeNull();
      expect(requests().slice(before).map(token)).not.toContain('t1');
    },
  );

  it('A1611: компьютер спал дольше expires_at; запрос раньше событий пробуждения — с просроченным пропуском не уходит: срок сверяется и перед запросом', async () => {
    const user = clocked();
    renderApp();
    await enter(user, { at: T0 });
    await app();
    const before = requests().length;
    vi.setSystemTime(T0 + 61 * MIN);
    // Запрос экрана, который проснулся раньше событий окна: таймер опроса, поздний ответ. Путь — под
    // пропуском по договору: «кто я» без пропуска не ходит, и тест не пустеет.
    answer('GET', ME_PATH, json(200, ME_A));
    await getJson(ME_PATH, anything).catch(() => undefined);
    expect(requests().slice(before).map(token)).not.toContain('t1');
    await waitFor(() => expect(status()).toBe(IDLE));
    expect(stored()).toBeNull();
  });
});

describe('A1612: предупреждение перед концом простоя', () => {
  it('A1612: до конца простоя 2 мин — полоса «Через 2 мин вход закончится — вы долго не работали» и «Продолжить работу»; нажатие — продление, полоса уходит', async () => {
    const user = clocked();
    renderApp();
    await enter(user, { at: T0 });
    await app();
    answer('POST', RENEW, renewedAs('t3'));
    await advance(58 * MIN - SECOND);
    expect(screen.queryByText(WARNING)).toBeNull();
    await advance(2 * SECOND);
    expect(await screen.findByText(WARNING)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: GO_ON }));
    await waitFor(() => expect(stored()?.token).toBe('t3'));
    expect(requests(RENEW).map(token)).toEqual(['t1']);
    await waitFor(() => expect(screen.queryByText(WARNING)).toBeNull());
    // Продлённый пропуск — на час от ответа: в прежний срок экран не гаснет.
    await advance(3 * MIN);
    expect(inApp()).toBe(true);
  });
});
