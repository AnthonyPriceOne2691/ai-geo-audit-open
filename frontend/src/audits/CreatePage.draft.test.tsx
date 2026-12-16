// A1418 (Ч3.11б, К9): черновик формы и запомненный запрос — переживают уход со страницы и возврат,
// в хранилище браузера не пишутся и стираются по одному списку: новая вкладка, 403 `signed-out` и
// вход другой учёткой, выход и вход той же учёткой, «Очистить форму»; 403 `change-password` и
// стирание при закрытой форме — сигналами экрана «Аудиты» (`QueuePage.create.test.tsx`). Выход
// и вход на пробной основе — событием хранилища другой вкладки: кнопки выхода в основе нет (Ч1.10б
// или рама Ч1.11), сигнал тот же — очистка кэша ворот сеанса.
import { act, cleanup, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ApiError, getJson } from '../api/client';
import { CREATE_PATH, C31, NOW_FORM } from '../test/auditForm';
import { press, startClock, tick } from '../test/clock';
import { reply, sample } from '../test/contract';
import {
  button,
  CLEAR,
  field,
  fill,
  group,
  keyOf,
  LAUNCH,
  launches,
  launchWithSet,
  mark,
  otherTab,
  pairLabel,
  RETRY,
  shown,
  type,
} from '../test/createPage';
import { answer, json, type Reply } from '../test/server';
import { KEY, S, S2 } from '../test/session';

import { clearDraft, readDraft } from './draft';
import { EMPTY_DRAFT } from './form';

const OTHER = '/api/audits/1';
/** Та же учётка вошла заново: у нового входа свой конец. */
const AGAIN = { ...S, token: 't3', session_ends_at: '2099-12-11T03:00:00Z' };

const dropped = (): never => {
  throw new TypeError('Failed to fetch');
};

/** Запрос другого экрана с нынешним пропуском получает 403 `refused`. */
async function refusedElsewhere(refused: Reply): Promise<void> {
  answer('GET', OTHER, refused);
  await act(() =>
    getJson(OTHER, (body): body is unknown => body !== undefined).catch((e: unknown) => {
      if (!(e instanceof ApiError)) throw e;
    }),
  );
  await tick();
}

const value = (name: string): string => (field(name) as HTMLInputElement).value;
const checked = (name: string): string | null | undefined =>
  (within(group(name)).queryByRole('radio', { checked: true }) as HTMLInputElement | null)
    ?.labels?.[0]?.textContent;
const signInPage = (): HTMLElement | null => screen.queryByRole('heading', { name: 'Вход' });

/** Форма пуста: поля и выборы — как до ввода. */
function expectEmpty(): void {
  expect([value('Домен'), value('Запросы'), value('Набор проверок')]).toEqual(['', '', '']);
  expect(checked('Режим')).toBeUndefined();
}

beforeEach(() => {
  startClock(NOW_FORM);
  clearDraft();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('A1418: черновик переживает уход и возврат', () => {
  it('A1418: ввод во все поля, уход на «Аудиты» и назад — поля на месте', async () => {
    await shown();
    await fill();
    type('Конкуренты', 'b.example.test');
    mark('Видео в индексе Search Console', 'нет');
    cleanup();
    await shown();
    expect([
      value('Домен'),
      value('Приоритетные страницы'),
      value('Запросы'),
      value('Конкуренты'),
    ]).toEqual(['site.example.test', '/a\n\n/b', 'аудит сайта', 'b.example.test']);
    expect(checked('Видео в индексе Search Console')).toBe('нет');
    expect([value('Страна и язык'), value('Предел страниц'), value('Набор проверок')]).toEqual([
      pairLabel(1),
      '911',
      'Набор Б, версия 1',
    ]);
    expect(checked('Режим')).toBe('Экономный');
    expect(screen.getByRole('switch', { name: 'без robots.txt' })).toBeChecked();
    expect(checked('Карта сайта отправлена в Search Console')).toBe('да');
    expect(checked('ИИ-боты по логам')).toBe('получают отказ');
  });

  it('A1418: новая вкладка — пусто: черновик только в памяти модуля', async () => {
    await shown();
    await fill();
    vi.resetModules();
    const fresh = await import('./draft');
    expect([fresh.readDraft(), fresh.remembered()]).toEqual([EMPTY_DRAFT, null]);
  });

  it('A1418: записей в `localStorage`, `sessionStorage` и IndexedDB нет — шпион на запись от ввода до ухода, возврата и закрытия страницы', async () => {
    const open = vi.fn();
    vi.stubGlobal('indexedDB', { open });
    const write = vi.spyOn(Storage.prototype, 'setItem');
    await shown();
    answer('POST', CREATE_PATH, dropped);
    await fill();
    await press(button(LAUNCH));
    cleanup();
    await shown();
    act(() => {
      window.dispatchEvent(new Event('beforeunload'));
      window.dispatchEvent(new Event('pagehide'));
      document.dispatchEvent(new Event('visibilitychange'));
    });
    // Ключ пропуска пишет вход теста (`signIn`) — не форма.
    expect(write.mock.calls.filter(([key]) => key !== KEY)).toEqual([]);
    expect(open).not.toHaveBeenCalled();
    expect(value('Домен')).toBe('site.example.test');
  });
});

describe('A1418: черновик стёрт — пусто пять раз', () => {
  it('A1418: 403 `signed-out` посреди ввода и вход другой учёткой', async () => {
    await shown();
    await fill();
    await refusedElsewhere(reply(sample('signed-out')));
    expect(signInPage()).not.toBeNull();
    otherTab(JSON.stringify(S2));
    await tick();
    expectEmpty();
  });

  it('A1418: выход и вход той же учёткой', async () => {
    await shown();
    await fill();
    otherTab(null);
    await tick();
    otherTab(JSON.stringify(AGAIN));
    await tick();
    expectEmpty();
  });

  it('A1418: «Очистить форму»', async () => {
    await shown();
    await fill();
    await press(button(CLEAR));
    expectEmpty();
    expect(readDraft()).toEqual(EMPTY_DRAFT);
  });
});

describe('A1418: обрыв на «Запустить», затем стирание — повтора нет', () => {
  /** Обрыв на «Запустить»: исход неизвестен, «Повторить запрос» есть. */
  async function unknown(): Promise<string | null> {
    await shown();
    answer('POST', CREATE_PATH, dropped);
    await launchWithSet();
    expect(button(RETRY)).toBeEnabled();
    answer('POST', CREATE_PATH, json(201, C31));
    return keyOf(launches()[0]);
  }

  /** «Повторить запрос» нет; новый запуск — не старым ключом. */
  async function noOldKey(old: string | null): Promise<void> {
    expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
    await launchWithSet();
    expect(
      launches()
        .map(keyOf)
        .filter((key) => key === old),
    ).toHaveLength(1);
  }

  it('A1418: выход', async () => {
    const old = await unknown();
    otherTab(null);
    await tick();
    otherTab(JSON.stringify(AGAIN));
    await tick();
    await noOldKey(old);
  });

  it('A1418: вход другой учёткой', async () => {
    const old = await unknown();
    otherTab(JSON.stringify(S2));
    await tick();
    expect(signInPage()).toBeNull();
    await noOldKey(old);
  });

  it('A1418: «Очистить форму»', async () => {
    const old = await unknown();
    await press(button(CLEAR));
    await noOldKey(old);
  });
});
