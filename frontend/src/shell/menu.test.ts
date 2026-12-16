// A1632–A1634, A1646: меню — по правам учётки, а не по роли; пункты — только из списка страниц
// сборки; у каждой страницы поле права задано, `null` — только у страниц явного списка «без права».
// Права — итог `me.rights` договора Ч1.9: личные поверх роли. Ожидания — литералами спеки (L36, L317).
import { describe, expect, it } from 'vitest';

import { ME_A, ME_M, ME_U } from '../test/session';
import { HOME, KEYS, REFERENCE, SETTINGS, TEST_PAGES } from '../test/shell';

import { menuFor } from './menu';
import { OPEN_TO_ALL, PAGES, type Page } from './pages';

const titles = (pages: readonly Page[]): string[] => pages.map((page) => page.title);

/** Страницы с `null` вне явного списка «без права» — забытое право. */
const forgotten = (pages: readonly Page[]): string[] =>
  pages
    .filter((page) => page.right === null && !OPEN_TO_ALL.includes(page.path))
    .map((p) => p.path);

describe('A1632–A1634: меню по правам учётки', () => {
  it.each([
    ['u', ME_U.rights, ['Аудиты', 'Справочник']],
    ['m', ME_M.rights, ['Аудиты', 'Справочник', 'Основные настройки']],
    ['a', ME_A.rights, ['Аудиты', 'Справочник', 'Основные настройки', 'Ключи API']],
  ])(
    'A1632: вошёл %s — пункты без права, «смотреть всем, править по праву» и пункты своих прав',
    (_, rights, wanted) => {
      expect(titles(menuFor(TEST_PAGES, rights))).toEqual(wanted);
    },
  );

  it('A1633: u с личным правом «Основные настройки» — пункт есть; m, у которого право снято лично, — нет: меню берёт me.rights, роль меню не решает', () => {
    expect(titles(menuFor(TEST_PAGES, [...ME_U.rights, 'settings']))).toContain(SETTINGS.title);
    const mWithout = ME_M.rights.filter((right) => right !== 'settings');
    expect(titles(menuFor(TEST_PAGES, mWithout))).not.toContain(SETTINGS.title);
  });

  it('A1634: в сборке нет страницы права «Стоимость аудитов», право у m есть — пункта нет: меню из списка страниц сборки', () => {
    expect(ME_M.rights).toContain('costs');
    expect(titles(menuFor(TEST_PAGES, ME_M.rights))).not.toContain('Стоимость аудитов');
    expect(menuFor(PAGES, ME_A.rights).every((page) => PAGES.includes(page))).toBe(true);
  });

  it('сверх спеки: порядок пунктов — порядок списка страниц', () => {
    const reversed = [KEYS, SETTINGS, REFERENCE, HOME];
    expect(titles(menuFor(reversed, ME_A.rights))).toEqual(titles(reversed));
  });
});

describe('A1646: поле права у страницы обязательно', () => {
  it('A1646: обход списка страниц сборки — у каждой страницы право задано; null — только у страниц явного списка «без права»', () => {
    expect(PAGES.length).toBeGreaterThan(0);
    for (const page of PAGES) expect(page).toHaveProperty('right');
    expect(PAGES.filter((page) => page.right === undefined)).toEqual([]);
    expect(forgotten(PAGES)).toEqual([]);
  });

  it('A1646: начальная — в явном списке «без права»', () => {
    expect(OPEN_TO_ALL).toContain(HOME.path);
  });

  // Меню само `null` вне списка «без права» не прячет: у страницы «смотреть всем» теста
  // (`/reference`) право `null`, а пути таких страниц в список сборки вносят их поставки. Забытое
  // право держит обход сборки выше.
  it('A1646: порча — у страницы «Ключи API» право null: обход её находит — на такой сборке тест обхода красный', () => {
    const spoiled: Page = { ...KEYS, right: null };
    expect(forgotten([...PAGES, spoiled])).toEqual([KEYS.path]);
  });
});
