// Помощники тестов рамы Ч1.11: список страниц теста и рама над ним под воротами сеанса. Страница —
// адрес, слова меню и право пункта (код права или `null`) и вид; заголовок страницы и вкладки рисует
// рама по словам страницы. Вид страницы «Основные настройки» читает свои данные запросом кэша — так
// видно «запросов страницы нет» и «данные страницы из кэша убраны».
import { useQuery } from '@tanstack/react-query';
import { screen, within } from '@testing-library/react';

import { getJson } from '../api/client';
import type { Page } from '../shell/pages';
import { Shell } from '../shell/Shell';

import { renderApp } from './signedin';

export const SETTINGS_API = '/api/settings';
export const SETTINGS_DATA = { idle_minutes: 60 };

const isSettings = (body: unknown): body is typeof SETTINGS_DATA =>
  typeof body === 'object' && body !== null && 'idle_minutes' in body;

/** Вид страницы настроек: данные — запросом кэша `['settings']`; отказ рисует рама, не вид. */
function SettingsView() {
  const settings = useQuery({
    queryKey: ['settings'],
    queryFn: ({ signal }) => getJson(SETTINGS_API, isSettings, { signal }),
    retry: false,
  });
  return <p>{settings.data ? `простой ${settings.data.idle_minutes}` : null}</p>;
}

const plain = (text: string) =>
  function Plain() {
    return <p>{text}</p>;
  };

export const HOME: Page = { path: '/', title: 'Аудиты', right: null, view: plain('начальная') };
/** Страница «смотреть всем, править по праву»: пункт без права, правку проверяет сама. */
export const REFERENCE: Page = {
  path: '/reference',
  title: 'Справочник',
  right: null,
  view: plain('справочник'),
};
export const SETTINGS: Page = {
  path: '/settings',
  title: 'Основные настройки',
  right: 'settings',
  view: SettingsView,
};
export const KEYS: Page = {
  path: '/keys',
  title: 'Ключи API',
  right: 'keys',
  view: plain('ключи'),
};

/** Список страниц теста: без права, «смотреть всем», «Основные настройки», «Ключи API». */
export const TEST_PAGES: readonly Page[] = [HOME, REFERENCE, SETTINGS, KEYS];

/** Рама над списком страниц теста — под воротами сеанса, с пробой клиента кэша. */
export const renderShell = (pages: readonly Page[] = TEST_PAGES) =>
  renderApp(<Shell pages={pages} />);

/** Пункты меню словами — по порядку. */
export const menu = (): string[] =>
  within(screen.getByRole('navigation'))
    .getAllByRole('link')
    .map((link) => link.textContent ?? '');

/** Заголовок страницы в раме. */
export const pageTitle = (): string | null =>
  screen.queryByRole('heading', { level: 1 })?.textContent ?? null;

/** Адрес вкладки: путь, запрос и якорь. */
export const address = (): string =>
  `${window.location.pathname}${window.location.search}${window.location.hash}`;

/** Открыть адрес до рендера, как ссылкой: история — с него. */
export function openAt(url: string): void {
  window.history.replaceState(null, '', url);
}
