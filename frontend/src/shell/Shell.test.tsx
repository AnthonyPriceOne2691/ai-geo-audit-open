// A1630, A1631, A1643: рама — только у вошедшего: шапка с именем сервиса, меню и блоком «кто я»,
// место страницы; без входа — экран входа, с признаком «сменить пароль» — страница смены без меню.
// Рама с клавиатуры и читалкой: меню — область `nav` с названием, текущий пункт помечен, после
// перехода фокус — на заголовке страницы. Ожидания — литералами спеки (L36, L317).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, onTestFinished } from 'vitest';

import { SERVICE_NAME } from '../brand';
import { reply, sample } from '../test/contract';
import { answer, json, requests } from '../test/server';
import { ME_N, ME_U, signIn } from '../test/session';
import { menu, openAt, pageTitle, renderShell, SETTINGS_API, SETTINGS_DATA } from '../test/shell';
import { HEALTH } from '../test/signedin';

beforeEach(() => {
  answer('GET', HEALTH, reply(sample('health-ok')));
  answer('GET', SETTINGS_API, json(200, SETTINGS_DATA));
  onTestFinished(() => openAt('/'));
});

afterEach(() => {
  openAt('/');
});

describe('A1630, A1631: рама — только у вошедшего', () => {
  it('A1630: вошёл u — шапка: «AI GEO Audit», меню, блок «кто я» с «Выйти»; место страницы — начальная страница', async () => {
    signIn(json(200, ME_U));
    renderShell();
    const banner = await screen.findByRole('banner');
    expect(banner).toHaveTextContent(SERVICE_NAME);
    expect(within(banner).getByRole('button', { name: 'Выйти' })).toBeInTheDocument();
    expect(banner).toHaveTextContent(ME_U.email);
    expect(menu()).toEqual(['Аудиты', 'Справочник']);
    expect(pageTitle()).toBe('Аудиты');
    expect(screen.getByRole('main')).toHaveTextContent('начальная');
  });

  it('сверх спеки: в шапке рамы — выбор схемы: «Светлая», «Тёмная», «Как в системе» (F20)', async () => {
    signIn(json(200, ME_U));
    renderShell();
    const scheme = within(await screen.findByRole('banner')).getByRole('radiogroup');
    expect(scheme).toHaveAccessibleName('Схема');
    for (const name of ['Светлая', 'Тёмная', 'Как в системе']) {
      expect(within(scheme).getByRole('radio', { name })).toBeEnabled();
    }
  });

  it('A1631: не вошёл — экран входа: ни рамы, ни меню', () => {
    renderShell();
    expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument();
    expect(screen.queryByRole('navigation')).toBeNull();
    expect(screen.queryByRole('banner')).toBeNull();
    expect(requests()).toHaveLength(0);
  });

  it('A1631: n с признаком «сменить пароль» — страница смены временного пароля с «кто я» и «Выйти», меню нет', async () => {
    signIn(json(200, ME_N));
    renderShell();
    await screen.findByRole('heading', { level: 1, name: 'Сначала смените временный пароль' });
    expect(screen.getByRole('button', { name: 'Выйти' })).toBeInTheDocument();
    expect(document.body).toHaveTextContent(ME_N.email);
    expect(screen.queryByRole('navigation')).toBeNull();
    expect(requests(SETTINGS_API)).toHaveLength(0);
  });
});

describe('A1643: рама с клавиатуры и читалкой', () => {
  it('A1643: меню — область nav с названием «Меню»; у текущего пункта aria-current="page", у прочих нет', async () => {
    signIn(json(200, ME_U));
    renderShell();
    const nav = await screen.findByRole('navigation');
    expect(nav).toHaveAccessibleName('Меню');
    const current = within(nav)
      .getAllByRole('link')
      .filter((link) => link.getAttribute('aria-current') === 'page');
    expect(current.map((link) => link.textContent)).toEqual(['Аудиты']);
  });

  it('A1643: переход с клавиатуры — Tab до пункта и Enter: страница сменилась, фокус — на её заголовке, пометка — на новом пункте', async () => {
    const user = userEvent.setup();
    signIn(json(200, { ...ME_U, rights: ['settings'] }));
    renderShell();
    const nav = await screen.findByRole('navigation');
    const target = within(nav).getByRole('link', { name: 'Основные настройки' });
    // До пункта — клавишей Tab с пределом шагов: пункт вне порядка Tab (`tabIndex=-1`) не достать.
    for (let step = 0; step < 20 && document.activeElement !== target; step += 1) await user.tab();
    expect(document.activeElement).toBe(target);
    await user.keyboard('{Enter}');
    await waitFor(() => expect(pageTitle()).toBe('Основные настройки'));
    expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1 }));
    expect(target).toHaveAttribute('aria-current', 'page');
    expect(within(nav).getByRole('link', { name: 'Аудиты' })).not.toHaveAttribute('aria-current');
  });
});
