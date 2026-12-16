// Ч3.11б: форма и раздел наборов на одной странице (Ч2.5) — шаг раздела перечитывает открытую форму,
// и набор, который опубликовали рядом, в ней виден без ухода с формы; набор, которого в форме больше
// нет, выбранным не показан и не отправлен. Тексты — литералами экрана; наборы выдуманы
// (`test/sets.ts`).
import { screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Outcome } from '../api/sets';
import { SetsPage } from '../sets/SetsPage';
import { answerForm, F, FORM_PATH, NOW_FORM } from '../test/auditForm';
import { press, startClock, tick } from '../test/clock';
import {
  button,
  choose,
  field,
  LAUNCH,
  launches,
  optionsOf,
  said,
  shown,
  type,
} from '../test/createPage';
import { CONFLICT } from '../test/reference';
import { renderWithProviders } from '../test/render';
import { answer, json, requests } from '../test/server';
import { ALPHA, answerSets, ITEMS_N, setPath } from '../test/sets';

import { CreatePage } from './CreatePage';
import { clearDraft } from './draft';

const NO_SETS = /^Нет наборов с действующей версией/;
const NO_SET = 'Выберите набор проверок';
const SET = 'Набор проверок';
const PUBLISH = '/api/sets/2/publish';
const PUBLISHED: Outcome = {
  set_id: 2,
  version_id: 12,
  number: 2,
  saves: 3,
  words: 'опубликован: версия 2',
  written: true,
};
/** Форма после публикации: у набора «альфа» действует версия 2. */
const F_ALPHA = { ...F, sets: [{ id: 2, name: 'альфа', description: '', version: 2 }] };

/** Форма, по умолчанию без наборов, и раздел наборов под ней; открыта карточка «альфа»,
 *  подтверждение — на экране. */
async function besideSets(form: unknown = { ...F, sets: [] }): Promise<void> {
  answerForm(form);
  answerSets({ items: ITEMS_N, total: ITEMS_N.length });
  answer('GET', setPath(2), json(200, ALPHA));
  renderWithProviders(
    <>
      <CreatePage onBack={vi.fn()} onCreated={vi.fn()} onOpen={vi.fn()} />
      <SetsPage canEdit />
    </>,
    { signedIn: true },
  );
  await tick();
  await press(button('альфа'));
  await press(button('Опубликовать'));
}

beforeEach(() => {
  startClock(NOW_FORM);
  clearDraft();
});

afterEach(() => {
  clearDraft();
  vi.useRealTimers();
});

describe('форма рядом с разделом наборов', () => {
  it('набор опубликован — форма перечитана: он в списке, «Запустить» доступна, ввод цел', async () => {
    await besideSets();
    type('Домен', 'site.example.test');
    expect(screen.getByText(NO_SETS)).toBeInTheDocument();
    expect(button(LAUNCH)).toBeDisabled();
    answer('POST', PUBLISH, json(200, PUBLISHED));
    answerForm(F_ALPHA);
    await press(button('Да'));
    expect(requests(FORM_PATH)).toHaveLength(2);
    expect(screen.queryByText(NO_SETS)).toBeNull();
    expect(button(LAUNCH)).toBeEnabled();
    expect(field('Домен')).toHaveValue('site.example.test');
    expect((await optionsOf('Набор проверок')).map((item) => item.textContent)).toEqual([
      'альфа, версия 2',
    ]);
  });

  it('набор уже изменён — отказ форму не перечитывает, «Обновить» раздела — перечитывает', async () => {
    await besideSets();
    answer('POST', PUBLISH, json(409, CONFLICT));
    await press(button('Да'));
    expect(requests(FORM_PATH)).toHaveLength(1);
    answerForm(F_ALPHA);
    await press(button('Обновить'));
    expect(requests(FORM_PATH)).toHaveLength(2);
    expect(screen.queryByText(NO_SETS)).toBeNull();
  });

  it('форма не перечиталась — шаг раздела прошёл: строка исхода на месте, форма — с прежним', async () => {
    await besideSets();
    answer('POST', PUBLISH, json(200, PUBLISHED));
    answer('GET', FORM_PATH, () => new Promise<Response>(() => undefined));
    await press(button('Да'));
    expect(requests(FORM_PATH)).toHaveLength(2);
    expect(screen.getByText('Опубликован: версия 2')).toBeInTheDocument();
    expect(screen.getByText(NO_SETS)).toBeInTheDocument();
  });

  it('выбранного набора в форме больше нет — поле пустое, «Запустить» просит набор; вернулся — выбран снова', async () => {
    await besideSets(F_ALPHA);
    await choose(SET, 'альфа, версия 2');
    answer('POST', PUBLISH, json(409, CONFLICT));
    await press(button('Да'));
    answerForm(F);
    await press(button('Обновить'));
    expect(field(SET)).toHaveValue('');
    await press(button(LAUNCH));
    type('Домен', 'site.example.test');
    expect(said(field(SET))).toBe(NO_SET);
    expect(launches()).toHaveLength(0);
    answer('POST', PUBLISH, json(200, PUBLISHED));
    answerForm(F_ALPHA);
    await press(button('Опубликовать'));
    await press(button('Да'));
    expect(field(SET)).toHaveValue('альфа, версия 2');
    expect(said(field(SET))).toBe('');
  });
});

describe('возврат на форму', () => {
  it('набор из черновика сняли — поле пустое, запроса нет; снова действует — выбран', async () => {
    const first = await shown();
    await choose(SET, 'Набор А, версия 3');
    first.unmount();
    const second = await shown({ ...F, sets: F.sets.slice(1) });
    expect(field(SET)).toHaveValue('');
    await press(button(LAUNCH));
    expect(said(field(SET))).toBe(NO_SET);
    expect(launches()).toHaveLength(0);
    second.unmount();
    await shown();
    expect(field(SET)).toHaveValue('Набор А, версия 3');
  });
});
