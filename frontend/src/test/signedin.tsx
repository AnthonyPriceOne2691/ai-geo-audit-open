// Помощники тестов экрана сеанса Ч1.10б: приложение с пробой клиента кэша, вход формой с часами
// сервиса в заголовке `Date`, управляемые часы, другая вкладка и ответы, которые держит тест.
// Ожидания тестов — литералами спеки (L36, L317); пути договора Ч1.9 — литералами: порчу пути тест
// видит промахом.
import { focusManager, type QueryClient, useQueryClient } from '@tanstack/react-query';
import { act, render, screen } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import type { ReactNode } from 'react';
import { vi } from 'vitest';

import type { Pass } from '../api/pass';
import { AppProviders } from '../App';
import { SessionProvider } from '../session/SessionProvider';
import { StubPage } from '../StubPage';

import { answer, json, type Reply, type Seen } from './server';
import { KEY, ME_A, P, S, T0 } from './session';

export const LOGIN = '/api/auth/login';
export const RENEW = '/api/auth/renew';
export const LOGOUT = '/api/auth/logout';
export const PASSWORD = '/api/auth/password';
export const HEALTH = '/api/health';

export const SECOND = 1000;
export const MIN = 60 * SECOND;

/** «Кто я» образца: учётка и её почта — для входа формой. */
interface Account {
  email: string;
  must_change_password: boolean;
}

/** Время ISO 8601 по договору Ч1.9: UTC, секунды, `Z`. */
export const iso = (ms: number): string => new Date(ms).toISOString().replace(/\.\d{3}Z$/, 'Z');

/** Ответ JSON с заголовком `Date` сервиса: по нему экран считает остаток пропуска (A1610). Время
 *  сервиса — `at`, без него — часы теста в миг ответа. */
export const dated =
  (status: number, body: unknown, at?: number): Reply =>
  () =>
    json(status, body, { date: new Date(at ?? Date.now()).toUTCString() })();

/** Ответ продления: новый пропуск `token` на час простоя от мига ответа, конец входа — прежний. */
export const renewedAs =
  (token: string, ends = S.session_ends_at): Reply =>
  () => {
    const now = Date.now();
    const pass: Pass = { token, expires_at: iso(now + 60 * MIN), session_ends_at: ends };
    return json(200, { pass }, { date: new Date(now).toUTCString() })();
  };

/** Выход удался: 204 без тела. */
export const signedOut: Reply = () => new Response(null, { status: 204 });

export const token = (seen: Seen | undefined): string | null | undefined =>
  seen?.headers.get('x-access-token');
export const tick = (ms = 30): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));
export const hang = (): Promise<Response> => new Promise<Response>(() => undefined);
export const dropped = (): never => {
  throw new TypeError('Failed to fetch');
};

/** Пропуск в хранилище сейчас — JSON ключа спеки; ключа нет — `null`. */
export function stored(): Pass | null {
  const raw = localStorage.getItem(KEY);
  return raw === null ? null : (JSON.parse(raw) as Pass);
}

/** Ответ держится, пока тест его не отпустит: гонку задаёт порядок обещаний, а не срок. */
export function held(late: Reply): { reply: Reply; release: () => void } {
  let release = (): void => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  return {
    reply: async (seen) => {
      await gate;
      return late(seen);
    },
    release,
  };
}

/** Ключи запросов кэша с данными; пробы не было — `null`, и «кэш пуст» без неё не проходит. */
export const withData = (client: QueryClient | undefined) =>
  client
    ?.getQueryCache()
    .getAll()
    .filter((query) => query.state.data !== undefined)
    .map((query) => query.queryKey) ?? null;

/** Приложение, как у `App`, и проба клиента кэша рядом с воротами: `App` клиента не отдаёт, а под
 *  воротами на странице смены разового пароля приложения нет — и пробы бы не было. Под воротами —
 *  `ui`: заглушка с блоком «кто я» в шапке (спека Ч1.10б, «Граница») или рама Ч1.11. */
export function renderApp(ui: ReactNode = <StubPage />): () => QueryClient | undefined {
  let client: QueryClient | undefined;
  function Probe() {
    client = useQueryClient();
    return null;
  }
  render(
    <AppProviders>
      <SessionProvider>{ui}</SessionProvider>
      <Probe />
    </AppProviders>,
  );
  return () => client;
}

/** Управляемые часы с `now` теста; таймеры идут и сами, ввод человека двигает их же. */
export function clocked(now = T0): UserEvent {
  vi.useFakeTimers({ now, shouldAdvanceTime: true });
  return userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
}

/** Сдвиг часов теста на `ms` с таймерами — время идёт, человек ничего не делает. */
export async function advance(ms: number): Promise<void> {
  await act(() => vi.advanceTimersByTimeAsync(ms));
}

/** Вход формой: ответ входа — `pass` и `me` с часами сервиса `at`; почта — учётки, пароль — `P`. */
export async function enter(
  user: UserEvent,
  { pass = S, me = ME_A as Account, at }: { pass?: Pass; me?: Account; at?: number } = {},
): Promise<void> {
  answer('POST', LOGIN, dated(200, { pass, me }, at));
  await user.type(screen.getByLabelText('Почта'), me.email);
  await user.type(screen.getByLabelText('Пароль'), P);
  await user.click(screen.getByRole('button', { name: 'Войти' }));
}

/** Другая вкладка пишет ключ пропуска; событие хранилища своей записи вкладка не получает (проба
 *  T0 1 Ч1.10а) — его шлёт тест, как браузер шлёт прочим вкладкам. */
export function otherTab(pass: Pass | null): void {
  const oldValue = localStorage.getItem(KEY);
  const newValue = pass === null ? null : JSON.stringify(pass);
  if (newValue === null) localStorage.removeItem(KEY);
  else localStorage.setItem(KEY, newValue);
  const init = { key: KEY, oldValue, newValue, storageArea: localStorage };
  window.dispatchEvent(new StorageEvent('storage', init));
}

/** Другая вкладка пишет ключ, а событие хранилища сюда не доходит: страница лежала в кэше
 *  «назад/вперёд» (чтение риска третьей 2026-12-15). Узнать об этом вкладка может только проснувшись. */
export function unseen(pass: Pass | null): void {
  if (pass === null) localStorage.removeItem(KEY);
  else localStorage.setItem(KEY, JSON.stringify(pass));
}

/** Пробуждение вкладки — событие и цель, на которой его шлёт браузер (A1611). */
export const WAKES: [string, EventTarget][] = [
  ['visibilitychange', document],
  ['focus', window],
  ['pageshow', window],
];

/** Уход из вкладки и возврат: библиотека кэша перечитывает «кто я» (A702). */
export function refocus(): void {
  act(() => focusManager.setFocused(false));
  act(() => focusManager.setFocused(true));
}

/** Событие без данных на цели — касание, прокрутка колесом, движение мыши, пробуждение. */
export function fire(target: EventTarget, type: string): void {
  act(() => {
    target.dispatchEvent(new Event(type, { bubbles: true }));
  });
}
