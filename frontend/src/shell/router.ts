// Свой маршрутизатор рамы (Ч1.11, решение ведущей 2026-12-14): адрес → страница из списка,
// переход — запись истории `pushState` без перезагрузки, «Назад» и «Вперёд» — событие
// `popstate`. Пакета нет: путь плоский, страниц немного. Адрес возврата после входа — только
// путь страницы из списка (A1640): чужой источник, путь с `//` и кодами, схема `javascript:`
// до истории не доходят.
import { useSyncExternalStore, type MouseEvent } from 'react';

import type { Page } from './pages';

/** Путь начальной страницы. */
export const HOME = '/';

const moved = new Set<() => void>();

function subscribe(listener: () => void): () => void {
  moved.add(listener);
  window.addEventListener('popstate', listener);
  return () => {
    moved.delete(listener);
    window.removeEventListener('popstate', listener);
  };
}

const currentPath = (): string => window.location.pathname;

/** Путь вкладки — после переходов приложения и после «Назад» и «Вперёд» браузера. */
export const usePath = (): string => useSyncExternalStore(subscribe, currentPath);

/** Переход приложения — запись истории без перезагрузки; на тот же путь записи нет. */
export function navigate(path: string): void {
  if (path === currentPath()) return;
  window.history.pushState(null, '', path);
  for (const listener of moved) listener();
}

/** Нажатие ссылки приложения: левой кнопкой без клавиш — переход историей; с клавишей или другой
 *  кнопкой — как решит браузер: новая вкладка, окно. */
export function follow(event: MouseEvent<HTMLElement>, path: string): void {
  const own = event.button === 0 && !event.metaKey && !event.ctrlKey;
  if (event.defaultPrevented || !own || event.shiftKey || event.altKey) return;
  event.preventDefault();
  navigate(path);
}

/** Адрес возврата после входа — путь страницы из списка как есть; любой другой — начальная. */
export const returnTo = (raw: string, pages: readonly Page[]): string =>
  pages.find((page) => page.path === raw)?.path ?? HOME;
