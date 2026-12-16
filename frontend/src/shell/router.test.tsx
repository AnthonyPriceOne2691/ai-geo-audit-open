// A1639–A1642: нет такой страницы, возврат после входа, переходы без перезагрузки и заголовок
// вкладки. Маршрутизатор — свой: адрес → страница из списка, ссылки через History API, «Назад» и
// «Вперёд» — по событию истории (решение ведущей 2026-12-14). Возврат после входа — вопрос 4 спеки,
// «Предлагаю так»: только путь своего приложения из списка и только той же учётке. Чужой путь в
// адресе вкладки — абсолютным адресом своего источника: путь `//evil…` сам по себе — другой источник.
// Ожидания — литералами спеки (L36, L317).
import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { SERVICE_NAME } from '../brand';
import { reply, sample } from '../test/contract';
import { answer, json, requests } from '../test/server';
import { KEY, ME_A, ME_M, ME_PATH, ME_U, S, S2, signIn, T0 } from '../test/session';
import {
  address,
  menu,
  openAt,
  pageTitle,
  renderShell,
  SETTINGS_API,
  SETTINGS_DATA,
  TEST_PAGES,
} from '../test/shell';
import {
  advance,
  clocked,
  enter,
  hang,
  HEALTH,
  iso,
  LOGOUT,
  MIN,
  SECOND,
  signedOut,
} from '../test/signedin';

import { returnTo } from './router';

const NO_PAGE = 'Такой страницы нет';
const IDLE = 'Вы долго не работали — войдите снова';
const origin = (): string => window.location.origin;

/** Чужие адреса возврата спеки: всё это ведёт на начальную. */
const HOSTILE = [
  '//evil.example.invalid',
  '/\\evil.example.invalid',
  '/%2F%2Fevil.example.invalid',
  'https://evil.example.invalid/settings',
  'javascript:void(0)',
  '/nope',
];

const link = (name: string): HTMLElement =>
  within(screen.getByRole('navigation')).getByRole('link', { name });

beforeEach(() => {
  answer('GET', HEALTH, reply(sample('health-ok')));
  answer('GET', SETTINGS_API, json(200, SETTINGS_DATA));
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  openAt('/');
});

describe('A1639: нет такой страницы', () => {
  it('A1639: вошедший открывает адрес, которого нет в списке страниц, — в раме заголовок «Такой страницы нет» и ссылка «На начальную»; вкладка — «Такой страницы нет — AI GEO Audit»; ни один пункт меню не текущий', async () => {
    openAt('/nope');
    signIn(json(200, ME_U));
    renderShell();
    expect(await screen.findByRole('heading', { level: 1, name: NO_PAGE })).toBeInTheDocument();
    const nav = screen.getByRole('navigation');
    const main = screen.getByRole('main');
    expect(within(main).getByRole('link', { name: 'На начальную' })).toHaveAttribute('href', '/');
    expect(document.title).toBe('Такой страницы нет — AI GEO Audit');
    const current = within(nav)
      .getAllByRole('link')
      .filter((a) => a.hasAttribute('aria-current'));
    expect(current).toEqual([]);
  });
});

describe('A1640: возврат после входа', () => {
  it('A1640: не вошёл, открыл адрес страницы, вошёл — та же страница', async () => {
    const user = userEvent.setup();
    openAt('/settings');
    renderShell();
    await enter(user, { me: ME_A });
    await waitFor(() => expect(pageTitle()).toBe('Основные настройки'));
    expect(address()).toBe('/settings');
  });

  it.each(HOSTILE.slice(0, 3).concat('/nope'))(
    'A1640: адрес вкладки до входа — %s; вошёл — начальная, переход историей приложения (pushState)',
    async (path) => {
      const user = userEvent.setup();
      openAt(`${origin()}${path}`);
      const push = vi.spyOn(window.history, 'pushState');
      renderShell();
      await enter(user, { me: ME_A });
      await waitFor(() => expect(pageTitle()).toBe('Аудиты'));
      expect(address()).toBe('/');
      expect(window.location.origin).toBe(origin());
      expect(push.mock.calls.map((call) => String(call[2]))).toContain('/');
    },
  );

  it.each(HOSTILE)(
    'A1640: адрес возврата %s — только путь своего приложения из списка: начальная',
    (raw) => {
      expect(returnTo(raw, TEST_PAGES)).toBe('/');
    },
  );

  it.each(['/', '/reference', '/settings'])(
    'A1640: адрес возврата %s — страница из списка: она',
    (path) => {
      expect(returnTo(path, TEST_PAGES)).toBe(path);
    },
  );

  it.each([
    ['вошёл m — начальная: возврат только той же учётке', ME_M, '/'],
    ['вошёл снова u — та же страница', ME_U, '/reference'],
  ])('A1640: u выброшен простоем со страницы «Справочник»; %s', async (_, next, wanted) => {
    const user = clocked();
    renderShell();
    await enter(user, { me: ME_U, at: T0 });
    await user.click(await screen.findByRole('link', { name: 'Справочник' }));
    await waitFor(() => expect(address()).toBe('/reference'));
    await advance(60 * MIN + SECOND);
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(IDLE));
    // Пропуск второго входа — свежий: у S2 срок простоя тот же, что у S, и к концу простоя u
    // он уже вышел.
    await enter(user, { pass: { ...S2, expires_at: iso(Date.now() + 60 * MIN) }, me: next });
    await waitFor(() => expect(address()).toBe(wanted));
    expect(screen.getByRole('navigation')).toBeInTheDocument();
  });

  it('сверх спеки, A1640: u сам нажал «Выйти» на странице «Справочник», вошёл m — начальная: возврат только той же учётке', async () => {
    const user = userEvent.setup();
    answer('POST', LOGOUT, signedOut);
    signIn(json(200, ME_U));
    renderShell();
    await user.click(await screen.findByRole('link', { name: 'Справочник' }));
    await waitFor(() => expect(address()).toBe('/reference'));
    await user.click(screen.getByRole('button', { name: 'Выйти' }));
    await screen.findByRole('heading', { level: 1, name: 'Вход' });
    await enter(user, { pass: S2, me: ME_M });
    await waitFor(() => expect(pageTitle()).toBe('Аудиты'));
    expect(address()).toBe('/');
    expect(screen.getByRole('navigation')).toBeInTheDocument();
  });
});

describe('A1640: перезагрузка экрана входа — возврат только той же учётке', () => {
  it('A1640: u выброшен простоем со страницы «Справочник»; вкладку перезагрузили на экране входа, вошёл m — начальная', async () => {
    const user = clocked();
    renderShell();
    await enter(user, { me: ME_U, at: T0 });
    await user.click(await screen.findByRole('link', { name: 'Справочник' }));
    await waitFor(() => expect(address()).toBe('/reference'));
    await advance(60 * MIN + SECOND);
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(IDLE));
    // Перезагрузка: рама снята и поставлена заново с адресом вкладки, пропуска нет.
    cleanup();
    renderShell();
    await enter(user, { pass: { ...S2, expires_at: iso(Date.now() + 60 * MIN) }, me: ME_M });
    await waitFor(() => expect(pageTitle()).toBe('Аудиты'));
    expect(address()).toBe('/');
  });

  it('A1640: вкладку со страницы «Справочник» подняли заново с просроченным пропуском u — «кто я» не пришёл, чей был вход, неизвестно; вошёл m — начальная', async () => {
    const user = clocked();
    openAt('/reference');
    localStorage.setItem(KEY, JSON.stringify({ ...S, expires_at: iso(T0 - MIN) }));
    // Старт с просроченным пропуском: сверка сроков снимает его раньше первого запроса «кто я», и тот
    // уходит без пропуска (так с Ч1.10б, проба 2026-12-15). Ответ сервиса — 403 `signed-out`.
    answer('GET', ME_PATH, reply(sample('signed-out')));
    renderShell();
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(IDLE));
    await enter(user, { pass: { ...S2, expires_at: iso(Date.now() + 60 * MIN) }, me: ME_M });
    await waitFor(() => expect(pageTitle()).toBe('Аудиты'));
    expect(address()).toBe('/');
  });
});

describe('A1641, A1642: переходы без перезагрузки, заголовок вкладки', () => {
  it('A1641: клик по пункту меню, «Назад» и «Вперёд» браузера — адрес меняется без перезагрузки, кэш запросов цел: страница сразу с прежними данными, история ведёт по шагам', async () => {
    const user = userEvent.setup();
    const errors = vi.spyOn(console, 'error');
    signIn(json(200, ME_A));
    const client = renderShell();
    await screen.findByRole('navigation');
    await user.click(link('Основные настройки'));
    await waitFor(() => expect(pageTitle()).toBe('Основные настройки'));
    expect(address()).toBe('/settings');
    await waitFor(() => expect(client()?.getQueryData(['settings'])).toEqual(SETTINGS_DATA));
    window.history.back();
    await waitFor(() => expect(pageTitle()).toBe('Аудиты'));
    expect(address()).toBe('/');
    // Страница перечитывает своё при возврате; ответа ещё нет — на экране прежнее из кэша.
    answer('GET', SETTINGS_API, hang);
    window.history.forward();
    await waitFor(() => expect(pageTitle()).toBe('Основные настройки'));
    expect(client()?.getQueryData(['me'])).toEqual(ME_A);
    expect(screen.getByRole('main')).toHaveTextContent('простой 60');
    expect(requests(ME_PATH)).toHaveLength(1);
    await waitFor(() => expect(requests(SETTINGS_API)).toHaveLength(2));
    // Переход браузера — перезагрузка: jsdom говорит о нём в console.error.
    const navigations = errors.mock.calls.filter((call) => /navigation/i.test(String(call[0])));
    expect(navigations).toEqual([]);
  });

  it('A1642: переход на страницу — заголовок вкладки «<Страница> — AI GEO Audit»; в адресе нет ни пропуска, ни параметров рамы', async () => {
    const user = userEvent.setup();
    signIn(json(200, ME_A));
    renderShell();
    await screen.findByRole('navigation');
    await waitFor(() => expect(document.title).toBe(`Аудиты — ${SERVICE_NAME}`));
    await user.click(link('Основные настройки'));
    await waitFor(() => expect(document.title).toBe(`Основные настройки — ${SERVICE_NAME}`));
    expect(window.location.search).toBe('');
    expect(window.location.hash).toBe('');
    expect(window.location.href).not.toContain('t1');
    expect(menu()).toEqual(['Аудиты', 'Справочник', 'Основные настройки', 'Ключи API']);
  });
});
