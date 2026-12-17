// Правка справочника и чужая запись (чтение риска третьей Ч1.11, 2026-12-15). Вернувшись на страницу,
// экран перечитывает справочник, и новая редакция приезжает посреди правки. Запись называет ту, по
// которой правка начата: чужое не затирается, человек видит «уже изменён». Сервис теста сверяет
// `expected`, как настоящий: редакция не та — 409.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';

import { App } from '../App';
import { reply, sample } from '../test/contract';
import { answerSections } from '../test/frame';
import { CONFLICT, REFERENCE_2, REFERENCE_F, REFERENCE_PATH, REPORT_F } from '../test/reference';
import { answer, json, requests, type Reply } from '../test/server';
import { ME_A, signIn } from '../test/session';
import { openAt } from '../test/shell';
import { held } from '../test/signedin';

const TITLE = 'Справочник проверок';
const PREVIEW = '/api/reference/preview';
const CHANGES = '/api/reference/changes';
const PREVIEWED = REPORT_F.lines[0] ?? '';

const press = (user: UserEvent, name: string): Promise<void> =>
  user.click(screen.getByRole('button', { name }));
const go = (user: UserEvent, page: string): Promise<void> =>
  user.click(within(screen.getByRole('navigation')).getByRole('link', { name: page }));
const expected = (path: string): number[] =>
  requests(path).map(
    (seen) => (JSON.parse(String(seen.init.body)) as { expected: number }).expected,
  );

/** Справочник у сервиса: первая редакция, пока не записали вторую — другой человек или этот экран. */
let live = REFERENCE_F;
const reading: Reply = () => json(200, live)();
const judged =
  (then: () => void): Reply =>
  (seen) => {
    const body = JSON.parse(String(seen.init.body)) as { expected: number };
    if (body.expected !== live.revision?.number) return json(409, CONFLICT)();
    then();
    return json(200, REPORT_F)();
  };

/** Админ на странице справочника, ушёл на наборы и готов вернуться. */
async function away(): Promise<UserEvent> {
  const user = userEvent.setup();
  render(<App />);
  await screen.findByText(/^Редакция 1 · /);
  await go(user, 'Наборы проверок');
  await screen.findByRole('heading', { level: 1, name: 'Наборы проверок' });
  return user;
}

/** Доля 92 — `share`: правка уже открыта. */
async function type(user: UserEvent, share: string): Promise<void> {
  const field = screen.getByRole('textbox', { name: '92 · Доля' });
  await user.clear(field);
  await user.type(field, share);
}

/** «Изменить» и доля 92 — `share`. */
async function edit(user: UserEvent, share: string): Promise<void> {
  await press(user, 'Изменить');
  await type(user, share);
}

describe('сверх спеки, A1656: новая редакция приехала посреди правки', () => {
  beforeEach(() => {
    live = REFERENCE_F;
    signIn(json(200, ME_A));
    answerSections(REFERENCE_F);
    answer('GET', REFERENCE_PATH, reading);
    answer(
      'POST',
      PREVIEW,
      judged(() => undefined),
    );
    answer(
      'POST',
      CHANGES,
      judged(() => {
        live = REFERENCE_2;
      }),
    );
    openAt('/reference');
  });

  it('сверх спеки, A1656: предпросмотр по редакции 1, другой записал вторую, «Повторить запрос» её привёз — «Сохранить»: 409 и «Правки не сохранены», чужое цело', async () => {
    const user = await away();
    answer('GET', REFERENCE_PATH, reply(sample('proxy-bad-gateway')));
    await go(user, TITLE);
    await screen.findByText(/^Не обновилось/);
    await edit(user, '9');
    await press(user, 'Проверить изменения');
    await screen.findByText(PREVIEWED);
    live = REFERENCE_2;
    answer('GET', REFERENCE_PATH, reading);
    await press(user, 'Повторить запрос');
    await screen.findByText(/^Редакция 2 · /);
    await press(user, 'Сохранить');
    expect(within(await screen.findByRole('alert')).getByText('Правки не сохранены')).toBeVisible();
    expect(expected(CHANGES)).toEqual([1]);
    expect(screen.queryByText(/^Сохранено/)).toBeNull();
  });

  it('сверх спеки, A1656: ответ возврата с чужой редакцией пришёл посреди ввода — «Проверить изменения»: 409, предпросмотра нет', async () => {
    const user = await away();
    live = REFERENCE_2;
    const late = held(reading);
    answer('GET', REFERENCE_PATH, late.reply);
    await go(user, TITLE);
    await edit(user, '9');
    late.release();
    await screen.findByText(/^Редакция 2 · /);
    await press(user, 'Проверить изменения');
    expect(within(await screen.findByRole('alert')).getByText(CONFLICT.detail)).toBeVisible();
    expect(expected(PREVIEW)).toEqual([1]);
    expect(screen.queryByText(PREVIEWED)).toBeNull();
  });

  it('сверх спеки, A1656: своя запись прошла, новая правка начата до перечитывания — «уже изменён» про своё же нет', async () => {
    const user = await away();
    await go(user, TITLE);
    await edit(user, '8,25');
    await press(user, 'Проверить изменения');
    await screen.findByText(PREVIEWED);
    const late = held(reading);
    answer('GET', REFERENCE_PATH, late.reply);
    await press(user, 'Сохранить');
    await screen.findByText('Сохранено: редакция 2');
    await press(user, 'Изменить');
    late.release();
    await screen.findByText(/^Редакция 2 · /);
    await waitFor(() => expect(screen.getByRole('textbox', { name: '92 · Доля' })).toBeEnabled());
    await type(user, '9');
    await press(user, 'Проверить изменения');
    await screen.findByText(PREVIEWED);
    expect(expected(PREVIEW)).toEqual([1, 2]);
    expect(screen.queryByRole('alert')).toBeNull();
  });
});
