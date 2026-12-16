// Помощники тестов формы создания аудита (Ч3.11б): форма под воротами сеанса, поля по подписям,
// ввод и выбор как у человека, текст причин по `aria-describedby`, заполненная форма и тело,
// которого она ждёт. Подписи полей — литералами слов экрана: порчу подписи тест видит.
import { act, fireEvent, screen, within } from '@testing-library/react';
import { vi } from 'vitest';

import { CreatePage } from '../audits/CreatePage';

import { answerForm, F } from './auditForm';
import { press, tick } from './clock';
import { renderWithProviders } from './render';
import { requests, type Reply, type Seen } from './server';
import { KEY } from './session';

export const LAUNCH = 'Запустить';
export const RETRY = 'Повторить запрос';
export const CLEAR = 'Очистить форму';
export const UNKNOWN = 'Неизвестно, создан ли аудит';
export const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

/** Форма под воротами сеанса; колбэки — шпионы. */
export function open() {
  const calls = { onBack: vi.fn(), onCreated: vi.fn(), onOpen: vi.fn() };
  const view = renderWithProviders(<CreatePage {...calls} />, { signedIn: true });
  return { ...calls, ...view };
}

/** Форма с ответом `form`. */
export async function shown(form: unknown = F) {
  answerForm(form);
  const calls = open();
  await tick();
  return calls;
}

export const field = (name: string): HTMLElement => screen.getByRole('textbox', { name });
export const group = (name: string): HTMLElement => screen.getByRole('radiogroup', { name });
export const button = (name: string): HTMLElement => screen.getByRole('button', { name });

/** Ввод в поле. */
export function type(name: string, value: string): void {
  fireEvent.change(field(name), { target: { value } });
}

/**
 * Варианты списка поля по порядку — после нажатия на поле, как у человека. В jsdom у элементов нет
 * размеров, и открытый список Mantine прячет как оторванный от поля (проба 14.12): варианты берутся
 * из списка, названного подписью поля, со скрытыми.
 */
export async function optionsOf(name: string): Promise<HTMLElement[]> {
  fireEvent.click(field(name));
  await tick();
  const list = screen.getByRole('listbox', { name, hidden: true });
  return within(list).getAllByRole('option', { hidden: true });
}

/** Выбор в списке по подписи варианта. */
export async function choose(name: string, option: string): Promise<void> {
  const found = (await optionsOf(name)).find((item) => item.textContent === option);
  if (!found) throw new Error(`в списке «${name}» нет варианта «${option}»`);
  fireEvent.click(found);
  await tick();
}

/** Положение в группе по подписи. */
export function mark(name: string, option: string): void {
  fireEvent.click(within(group(name)).getByRole('radio', { name: option }));
}

/** Текст всего, на что ссылается `aria-describedby` элемента. */
export function said(element: HTMLElement): string {
  const ids = (element.getAttribute('aria-describedby') ?? '').split(/\s+/).filter(Boolean);
  return ids.map((id) => document.getElementById(id)?.textContent ?? '').join(' | ');
}

/** Ключ и тело запроса. */
export const keyOf = (seen: Seen | undefined): string | null =>
  seen?.headers.get('idempotency-key') ?? null;
export const bodyOf = (seen: Seen | undefined): unknown => seen?.init.body;

/** Запросы создания по порядку. */
export const launches = (): readonly Seen[] => requests('/api/audits');

/** Форма при `F`, заполненная во всех полях: пара «Украина», «Экономный», предел 911, без
 *  robots.txt, отметки «да», «не отмечено», «получают отказ», набор № 9. */
export async function fill(crawl = true): Promise<void> {
  type('Домен', 'site.example.test');
  type('Приоритетные страницы', '/a\n\n/b');
  type('Запросы', 'аудит сайта');
  await choose('Страна и язык', pairLabel(1));
  mark('Режим', 'Экономный');
  if (crawl) {
    await choose('Предел страниц', '911');
    fireEvent.click(screen.getByRole('switch', { name: 'без robots.txt' }));
  }
  mark('Карта сайта отправлена в Search Console', 'да');
  mark('ИИ-боты по логам', 'получают отказ');
  await choose('Набор проверок', 'Набор Б, версия 1');
}

/** Тело при `fill()`: ровно поля ввода по порядку `KEYS`, затем `set_id`. */
export const FILLED = {
  domain: 'site.example.test',
  priority_pages: ['/a', '/b'],
  queries: ['аудит сайта'],
  competitors: [],
  language: 'uk',
  country: 'UA',
  mode: 'economy',
  page_limit: 911,
  ignore_robots: true,
  sc_sitemap_submitted: true,
  sc_video_indexed: null,
  logs_ai_bots: 'blocked',
  set_id: 9,
};

/** Имя пары `F` по номеру — так, как назовёт браузер. */
export function pairLabel(index: number): string {
  const pair = F.locales?.[index];
  if (!pair) throw new Error(`в образце F нет пары № ${String(index)}`);
  const region = new Intl.DisplayNames(['ru'], { type: 'region' }).of(pair.country);
  const tongue = new Intl.DisplayNames(['ru'], { type: 'language' }).of(pair.language);
  return `${region ?? pair.country} — ${tongue ?? pair.language}`;
}

/** Набор выбран, остальное пусто, — и «Запустить». */
export async function launchWithSet(): Promise<void> {
  await choose('Набор проверок', 'Набор А, версия 3');
  await press(button(LAUNCH));
}

/** Ответ держится, пока тест его не отпустит: запрос «в пути» на время шагов теста. */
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

/** Другая вкладка пишет ключ пропуска; событие хранилища шлёт тест, как браузер прочим вкладкам:
 *  `null` — вышли, пропуск строкой — вошли. */
export function otherTab(newValue: string | null): void {
  const oldValue = localStorage.getItem(KEY);
  if (newValue === null) localStorage.removeItem(KEY);
  else localStorage.setItem(KEY, newValue);
  const init = { key: KEY, oldValue, newValue, storageArea: localStorage };
  act(() => {
    window.dispatchEvent(new StorageEvent('storage', init));
  });
}
