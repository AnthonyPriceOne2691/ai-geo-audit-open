// Меню по правам учётки (Ч1.11, A1632–A1634): пункт — страница сборки без права или с правом,
// которое у учётки есть. Роль меню не решает: `me.rights` — уже итог прав, личные поверх роли
// (договор Ч1.9). Порядок пунктов — порядок списка страниц.
import type { Page } from './pages';

/** Страница открыта учётке: права не нужно или оно у неё есть. */
export const opens = (page: Page, rights: readonly string[]): boolean =>
  page.right === null || rights.includes(page.right);

/** Пункты меню учётки — страницы из списка, что ей открыты. */
export const menuFor = (pages: readonly Page[], rights: readonly string[]): readonly Page[] =>
  pages.filter((page) => opens(page, rights));
