// A1635–A1638: страница без права — «нет права» словами в раме; права сменились — меню догоняет.
// Договор Ч1.9: 403 `permission` — текст сервиса, экран заново читает «кто я»; фраза отказа называет
// право словами и того, кто его выдаёт (Ч1.7в). Когда экран перечитывает «кто я» — вопрос 3 спеки,
// «Предлагаю так»: при отказе, при возврате во вкладку и при продлении входа. Ожидания — литералами
// спеки (L36, L317).
import { screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { reply, sample } from '../test/contract';
import { answer, json, requests } from '../test/server';
import { ME_M, ME_PATH, ME_U, S, signIn, T0 } from '../test/session';
import { menu, openAt, pageTitle, renderShell, SETTINGS_API, SETTINGS_DATA } from '../test/shell';
import {
  advance,
  clocked,
  enter,
  HEALTH,
  MIN,
  refocus,
  RENEW,
  renewedAs,
  SECOND,
  withData,
} from '../test/signedin';

const NO_SETTINGS = 'Действие «Основные настройки» не выдано этой учётке — права выдаёт Админ';
/** Текст сервиса с разметкой: экран выводит её текстом, элемента нет (как A1410 Ч3.11). */
const MARKED = 'Действие «<img src=x onerror=alert(1)>Основные настройки» не выдано этой учётке';
const M_WITHOUT = { ...ME_M, rights: ['costs'] };
const U_WITH = { ...ME_U, rights: ['settings'] };

const permission = (detail: string) =>
  json(403, { detail, kind: 'permission', retry: false }, { 'x-access-refusal': 'permission' });

beforeEach(() => {
  answer('GET', HEALTH, reply(sample('health-ok')));
});

afterEach(() => {
  vi.useRealTimers();
  openAt('/');
});

describe('A1635, A1636: страница без права — «нет права» словами', () => {
  it('A1635: u открывает по ссылке адрес страницы «Основные настройки» — в раме фраза отказа; заголовок и вкладка — слова страницы; запросов страницы к сервису нет', async () => {
    openAt('/settings');
    signIn(json(200, ME_U));
    renderShell();
    expect(await screen.findByText(NO_SETTINGS)).toBeInTheDocument();
    expect(screen.getByRole('navigation')).toBeInTheDocument();
    expect(menu()).not.toContain('Основные настройки');
    expect(pageTitle()).toBe('Основные настройки');
    expect(document.title).toBe('Основные настройки — AI GEO Audit');
    expect(requests(SETTINGS_API)).toHaveLength(0);
  });

  it('A1636: у m сняли право, пока он на странице; её запрос → 403 permission — текст сервера в раме, разметка — текстом; затем заново «кто я», пункт пропал', async () => {
    openAt('/settings');
    answer('GET', SETTINGS_API, permission(MARKED));
    // Каждое чтение «кто я» помнит, был ли уже на экране текст отказа: первое — до него, второе —
    // только после («затем»). Метка — по экрану, а не по ответу страницы: перечитывание при
    // открытии страницы уходит после её запроса, но до показа отказа.
    const late: boolean[] = [];
    signIn(() => {
      const shown = screen.queryByText(MARKED) !== null;
      late.push(shown);
      return json(200, shown ? M_WITHOUT : ME_M)();
    });
    renderShell();
    await waitFor(() => expect(requests(SETTINGS_API)).toHaveLength(1));
    expect(await screen.findByText(MARKED)).toBeInTheDocument();
    // Разметки сервера нет нигде в документе — ни в `main`, ни в шапке, ни в сообщениях.
    expect(document.querySelector('img')).toBeNull();
    expect(document.querySelector('[onerror]')).toBeNull();
    await waitFor(() => expect(late).toEqual([false, true]));
    await waitFor(() => expect(menu()).not.toContain('Основные настройки'));
  });
});

describe('A1637, A1638: права сменились — меню догоняет', () => {
  it('A1637: u получил право, пока работал; возврат во вкладку — один GET /api/auth/me, пункт появился без перезагрузки', async () => {
    signIn(json(200, ME_U));
    renderShell();
    await screen.findByRole('navigation');
    expect(menu()).not.toContain('Основные настройки');
    answer('GET', ME_PATH, json(200, U_WITH));
    refocus();
    await waitFor(() => expect(menu()).toContain('Основные настройки'));
    expect(requests(ME_PATH)).toHaveLength(2);
  });

  it('A1637: u получил право; продление пропуска — после него один GET /api/auth/me, пункт появился', async () => {
    const user = clocked();
    renderShell();
    await enter(user, { pass: S, me: ME_U, at: T0 });
    await screen.findByRole('navigation');
    answer('POST', RENEW, renewedAs('t3'));
    answer('GET', ME_PATH, json(200, U_WITH));
    await advance(5 * MIN + SECOND);
    await user.keyboard('a');
    await waitFor(() => expect(requests(RENEW)).toHaveLength(1));
    await waitFor(() => expect(menu()).toContain('Основные настройки'));
    expect(requests(ME_PATH)).toHaveLength(1);
  });

  it('A1638: «кто я» после смены прав — у текущей страницы права больше нет: в раме «нет права», данные страницы из кэша убраны', async () => {
    openAt('/settings');
    answer('GET', SETTINGS_API, json(200, SETTINGS_DATA));
    signIn(json(200, ME_M));
    const client = renderShell();
    await waitFor(() => expect(pageTitle()).toBe('Основные настройки'));
    await waitFor(() => expect(client()?.getQueryData(['settings'])).toEqual(SETTINGS_DATA));
    answer('GET', ME_PATH, json(200, M_WITHOUT));
    refocus();
    expect(await screen.findByText(NO_SETTINGS)).toBeInTheDocument();
    expect(client()?.getQueryData(['settings'])).toBeUndefined();
    expect(withData(client())).not.toContainEqual(['settings']);
  });
});
