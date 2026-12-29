import { useQueryClient, type QueryClient } from '@tanstack/react-query';
import { act, screen } from '@testing-library/react';
import { createRef, useImperativeHandle, type Ref } from 'react';
import { describe, expect, it } from 'vitest';

import { AuditPage } from '../audits/AuditPage';
import { CARDS } from '../test/audits';
import { renderWithProviders } from '../test/render';
import { answer, json, requests } from '../test/server';
import { words } from '../words';

import { PASS_KEY, readPass, savePass } from './pass';
import { fetchXls } from './xls';

const CARD_PATH = '/api/audits/21';
const XLS_PATH = `${CARD_PATH}/xls`;
const ME_PATH = '/api/auth/me';
const CARD_KEY = ['audit', 21] as const;
const TITLE = words.audits.card.titleOf(21, CARDS.done.domain);
const REFUSALS = ['signed-out', 'change-password'] as const;

/** Сохраняем ссылку на тот же кэш, которым пользуются карточка и ворота сеанса. */
function Card({ clientRef }: { clientRef: Ref<QueryClient> }) {
  const client = useQueryClient();
  useImperativeHandle(clientRef, () => client, [client]);
  return <AuditPage id={21} onBack={() => undefined} />;
}

async function openCard() {
  const clientRef = createRef<QueryClient>();
  answer('GET', CARD_PATH, json(200, CARDS.done));
  renderWithProviders(<Card clientRef={clientRef} />, { signedIn: true });
  expect(await screen.findByRole('heading', { name: TITLE })).toBeInTheDocument();
  const client = clientRef.current;
  const pass = readPass();
  if (client === null || pass === null) throw new Error('Карточка открылась без кэша или пропуска');
  expect(client.getQueryData(CARD_KEY)).toEqual(CARDS.done);
  expect(client.getQueryData(['me'])).toBeDefined();
  return { client, pass };
}

function refused(refusal: string): Response {
  const body = { detail: 'Отказ', kind: 'access', retry: false };
  return json(403, body, { 'X-Access-Refusal': refusal })();
}

async function downloadRefused(refusal: string): Promise<void> {
  answer('GET', XLS_PATH, () => refused(refusal));
  await act(async () => {
    await expect(fetchXls(21)).rejects.toMatchObject({ status: 403, refusal });
  });
  expect(requests(XLS_PATH)).toHaveLength(1);
}

describe('Отказ сеанса при скачивании книги из открытой карточки', () => {
  it('signed-out очищает данные и показывает вход с причиной в той же вкладке', async () => {
    const { client, pass } = await openCard();
    await downloadRefused('signed-out');
    expect(requests(XLS_PATH)[0]?.headers.get('X-Access-Token')).toBe(pass.token);
    expect(readPass()).toBeNull();
    expect(client.getQueryData(CARD_KEY)).toBeUndefined();
    expect(client.getQueryData(['me'])).toBeUndefined();
    expect(screen.queryByRole('heading', { name: TITLE })).not.toBeInTheDocument();
    expect(screen.getByText(words.session.reasons.ended)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: words.login.submit })).toBeInTheDocument();
  });

  it('change-password закрывает карточку и сохраняет пропуск для смены пароля', async () => {
    const { pass } = await openCard();
    await downloadRefused('change-password');
    expect(readPass()).toEqual(pass);
    expect(screen.queryByRole('heading', { name: TITLE })).not.toBeInTheDocument();
    const name = words.login.changePassword;
    expect(screen.getByRole('heading', { name })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: words.login.submit })).not.toBeInTheDocument();
  });

  it('обычный отказ в доступе к книге оставляет карточку открытой', async () => {
    const { client, pass } = await openCard();
    await downloadRefused('forbidden');
    expect(readPass()).toEqual(pass);
    expect(client.getQueryData(CARD_KEY)).toEqual(CARDS.done);
    expect(screen.getByRole('heading', { name: TITLE })).toBeInTheDocument();
  });

  it.each(REFUSALS)('запоздалый %s сохраняет новый сеанс и его кэш', async (refusal) => {
    const { client, pass } = await openCard();
    let finish!: (response: Response) => void;
    const delayed = new Promise<Response>((resolve) => {
      finish = resolve;
    });
    answer('GET', XLS_PATH, () => delayed);
    const pending = fetchXls(21);
    expect(requests(XLS_PATH)[0]?.headers.get('X-Access-Token')).toBe(pass.token);

    // Другая вкладка вошла заново, пока ответ на прежний запрос ещё в пути.
    const next = { ...pass, token: 'sample-next-audit-session' };
    const card = { ...CARDS.done, domain: 'next.example.test' };
    const name = words.audits.card.titleOf(21, card.domain);
    expect(next.token).not.toBe(pass.token);
    answer('GET', ME_PATH, json(200, client.getQueryData(['me'])));
    answer('GET', CARD_PATH, json(200, card));
    act(() => {
      savePass(next);
      window.dispatchEvent(new StorageEvent('storage', { key: PASS_KEY }));
    });
    expect(await screen.findByRole('heading', { name })).toBeInTheDocument();
    expect(requests(CARD_PATH).at(-1)?.headers.get('X-Access-Token')).toBe(next.token);
    const cached = client.getQueryData(CARD_KEY);
    const me = client.getQueryData(['me']);
    expect(cached).toEqual(card);
    expect(me).toBeDefined();
    const count = requests().length;

    await act(async () => {
      finish(refused(refusal));
      await expect(pending).rejects.toMatchObject({ status: 403, refusal });
    });
    expect(readPass()).toEqual(next);
    expect(client.getQueryData(CARD_KEY)).toBe(cached);
    expect(client.getQueryData(['me'])).toBe(me);
    expect(requests()).toHaveLength(count);
    expect(screen.getByRole('heading', { name })).toBeInTheDocument();
    expect(screen.queryByText(words.login.changePassword)).not.toBeInTheDocument();
    expect(screen.queryByText(words.session.reasons.ended)).not.toBeInTheDocument();
  });
});
