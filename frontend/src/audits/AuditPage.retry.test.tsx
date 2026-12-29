// Повтор скачивания книги по правилам отказов UI_RULES.md. Часы и сервер синтетические.
import { act, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CARDS, NOW } from '../test/audits';
import { press, startClock, tick } from '../test/clock';
import { renderWithProviders } from '../test/render';
import { answer, json, requests } from '../test/server';
import { words } from '../words';

import { AuditPage } from './AuditPage';

const PATH = '/api/audits/21';
const XLS_PATH = `${PATH}/xls`;
const DOWNLOAD = 'Скачать книгу';
const CONFLICT = 'Состояние книги изменилось — обновите карточку аудита';

beforeEach(() => {
  startClock(NOW);
  answer('GET', PATH, json(200, CARDS.done));
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

async function ready() {
  renderWithProviders(<AuditPage id={21} onBack={vi.fn()} />, { signedIn: true });
  await tick();
  expect(requests(PATH)).toHaveLength(1);
  const card = screen.getByRole('region', { name: 'Аудит № 21 · n21.example.test' });
  const button = within(card).getByRole('button', { name: DOWNLOAD });
  expect(button).toBeEnabled();
  expect(requests(XLS_PATH)).toHaveLength(0);
  return { card, button };
}

/** Новый ответ приходит только после проверки сообщения во время загрузки. */
async function retryBook(card: HTMLElement, button: HTMLElement, message: string) {
  const createObjectURL = vi.fn(() => 'blob:retry-21');
  const revokeObjectURL = vi.fn();
  class TestURL extends URL {}
  vi.stubGlobal('URL', Object.assign(TestURL, { createObjectURL, revokeObjectURL }));
  const save = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);
  let finish!: (response: Response) => void;
  const pending = new Promise<Response>((resolve) => {
    finish = resolve;
  });
  answer('GET', XLS_PATH, () => pending);
  await press(button);
  expect(button).toBeDisabled();
  expect(button).toHaveAttribute('aria-busy', 'true');
  expect(requests(XLS_PATH)).toHaveLength(2);
  const alert = within(card).getByRole('alert');
  expect(alert).toBeVisible();
  expect(alert).toHaveTextContent(message);
  expect(button).toHaveAttribute('aria-describedby', alert.id);
  expect(save).not.toHaveBeenCalled();
  const response = new Response(new Uint8Array([80, 75, 3, 4]), {
    headers: {
      'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      'Content-Disposition': 'attachment; filename="audit-21.xlsx"',
    },
  });
  await act(async () => {
    finish(response);
    await vi.advanceTimersByTimeAsync(1);
  });
  await tick(1);
  expect(save).toHaveBeenCalledOnce();
  expect(revokeObjectURL).toHaveBeenCalledWith('blob:retry-21');
  expect(within(card).queryByRole('alert')).toBeNull();
  expect(button).not.toHaveAttribute('aria-describedby');
  expect(button).toBeEnabled();
  expect(requests(XLS_PATH)).toHaveLength(2);
}

describe('Повтор скачивания книги', () => {
  it('429 со сроком 5 секунд разрешает один ручной повтор только в срок', async () => {
    const { card, button } = await ready();
    answer('GET', XLS_PATH, json(429, { detail: 'hidden-marker' }, { 'Retry-After': '5' }));
    await press(button);
    const alert = within(card).getByRole('alert');
    expect(alert).toHaveTextContent(words.xls.limited);
    expect(alert).not.toHaveTextContent('hidden-marker');
    expect(button).toHaveAttribute('aria-describedby', alert.id);
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute('aria-busy', 'false');
    await press(button);
    expect(requests(XLS_PATH)).toHaveLength(1);
    await tick(4_999);
    expect(button).toBeDisabled();
    await press(button);
    expect(requests(XLS_PATH)).toHaveLength(1);
    await tick(1);
    expect(button).toBeEnabled();
    expect(requests(XLS_PATH)).toHaveLength(1);
    expect(within(card).getByRole('alert')).toHaveTextContent(words.xls.limited);
    await retryBook(card, button, words.xls.limited);
  });

  it('409 без срока разрешает повтор сразу и остаётся у кнопки до ответа', async () => {
    const { card, button } = await ready();
    answer('GET', XLS_PATH, json(409, { detail: 'hidden-marker' }));
    await press(button);
    const alert = within(card).getByRole('alert');
    expect(alert).toHaveTextContent(CONFLICT);
    expect(alert).not.toHaveTextContent('hidden-marker');
    expect(button).toHaveAttribute('aria-describedby', alert.id);
    expect(button).toBeEnabled();
    expect(within(card).getByText('Оценка: 73')).toBeVisible();
    expect(requests(XLS_PATH)).toHaveLength(1);
    await retryBook(card, button, CONFLICT);
  });

  it('новый отказ заменяет прежнюю ошибку и задаёт собственный срок', async () => {
    const { card, button } = await ready();
    answer('GET', XLS_PATH, json(409, {}));
    await press(button);
    expect(within(card).getByRole('alert')).toHaveTextContent(CONFLICT);
    await tick(3_000);
    answer('GET', XLS_PATH, json(503, {}, { 'retry-after': '2' }));
    await press(button);
    expect(within(card).getByRole('alert')).toHaveTextContent(words.api.failed(503));
    expect(within(card).queryByText(CONFLICT)).toBeNull();
    await tick(1_999);
    expect(button).toBeDisabled();
    await tick(1);
    expect(button).toBeEnabled();
    expect(requests(XLS_PATH)).toHaveLength(2);
  });
});
