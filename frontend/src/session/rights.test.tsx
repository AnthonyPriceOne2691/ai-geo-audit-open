// Право вошедшего для экранов (A1653): из «кто я» сеанса, без своего запроса; новое «кто я» —
// новое право на той же отрисовке. Выход — без жалоб React: право не пишет в экран, пока ворота
// рисуются.
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, onTestFinished, vi } from 'vitest';

import { renderWithProviders } from '../test/render';
import { answer, json, requests } from '../test/server';
import { ME_A, ME_PATH, ME_U, S2 } from '../test/session';
import { held, LOGOUT, otherTab, refocus, signedOut } from '../test/signedin';

import { useRight } from './rights';
import { WhoAmI } from './WhoAmI';

function Rights() {
  return (
    <p>
      настройки: {useRight('settings') ? 'да' : 'нет'}, чужое: {useRight('billing') ? 'да' : 'нет'}
    </p>
  );
}

describe('A1653: право из «кто я»', () => {
  it('A1653: вне ворот «кто я» нет — права нет, запросов нет', () => {
    render(<Rights />);
    expect(screen.getByText('настройки: нет, чужое: нет')).toBeInTheDocument();
    expect(requests()).toHaveLength(0);
  });

  it('A1653: право есть у «кто я» — да, другого права нет — нет; запрос «кто я» один — ворот', async () => {
    renderWithProviders(<Rights />, { signedIn: true });
    expect(await screen.findByText('настройки: да, чужое: нет')).toBeInTheDocument();
    expect(requests().map((seen) => seen.path)).toEqual([ME_PATH]);
  });

  it('A1653: «кто я» перечитан без права — права нет на той же отрисовке; вернули — есть', async () => {
    renderWithProviders(<Rights />, { signedIn: true });
    await screen.findByText('настройки: да, чужое: нет');
    answer('GET', ME_PATH, json(200, { ...ME_A, rights: ['costs'] }));
    refocus();
    expect(await screen.findByText('настройки: нет, чужое: нет')).toBeInTheDocument();
    answer('GET', ME_PATH, json(200, ME_A));
    refocus();
    expect(await screen.findByText('настройки: да, чужое: нет')).toBeInTheDocument();
  });

  it('A1653: во вкладке сменилась учётка, у новой права нет — правки нет и до её «кто я», и после', async () => {
    renderWithProviders(<Rights />, { signedIn: true });
    await screen.findByText('настройки: да, чужое: нет');
    const { reply, release } = held(json(200, ME_U));
    answer('GET', ME_PATH, reply);
    otherTab(S2);
    await waitFor(() => expect(screen.queryByText(/настройки: да/)).toBeNull());
    release();
    expect(await screen.findByText('настройки: нет, чужое: нет')).toBeInTheDocument();
  });

  it('A1653: выход со страницы, что читает право, — вход на экране, React в консоль не пишет', async () => {
    const errors = vi.spyOn(console, 'error');
    onTestFinished(() => errors.mockRestore());
    answer('POST', LOGOUT, signedOut);
    renderWithProviders(
      <>
        <WhoAmI />
        <Rights />
      </>,
      { signedIn: true },
    );
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Выйти' }));
    await waitFor(() =>
      expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument(),
    );
    expect(errors.mock.calls).toEqual([]);
  });
});
