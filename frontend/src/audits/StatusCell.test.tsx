// A811: метка статуса и полоса хода — свои элементы на токенах в обеих схемах. Цвета рендера — по
// таблице «Статус → цвет» спеки (литералами), текст метки — не ниже 4,5 : 1 на своей подложке по
// значениям токенов схемы; белого и чёрного библиотеки нет; строку исключения «в работе — лазурь»
// тест читает из `frontend/UI_RULES.md` с диска. Каскад CSS jsdom не считает: судится, что и в
// какой элемент пишет экран, — как у полей ввода (A711).
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import type { AuditItem, AuditStatus } from '../api/audits';
import { L_cur } from '../test/audits';
import { contrast } from '../test/contrast';
import { renderWithProviders } from '../test/render';
import { SCHEME_KEY } from '../theme/scheme';
import { SCHEMES, cssVar, parseBlocks, schemeColors, type Scheme } from '../theme/tokens';

import { StatusCell } from './StatusCell';

const HERE = dirname(fileURLToPath(import.meta.url));
const blocks = parseBlocks(readFileSync(join(HERE, '..', 'theme', 'tokens.css'), 'utf8'));
const colors = { light: schemeColors(blocks, 'light'), dark: schemeColors(blocks, 'dark') };
const RULES = join(HERE, '..', '..', 'UI_RULES.md');

/** Таблица «Статус → цвет»: слово, текст, подложка. */
const TABLE: Readonly<Record<AuditStatus, readonly [string, string, string]>> = {
  queued: ['В очереди', 'faint', 'sunken'],
  running: ['В работе', 'accent', 'tint'],
  paused: ['На паузе', 'warn', 'warnTint'],
  review: ['Ждёт подтверждения', 'warn', 'warnTint'],
  done: ['Готов', 'ok', 'okTint'],
  cancelled: ['Отменён', 'faint', 'sunken'],
  failed: ['Остановлен сбоем', 'crit', 'critTint'],
};
const STATUSES = Object.keys(TABLE) as AuditStatus[];
const CASES = SCHEMES.flatMap((scheme) => STATUSES.map((status) => [scheme, status] as const));
const BARS = SCHEMES.flatMap(
  (scheme) =>
    [
      [scheme, 'running', 'accent'],
      [scheme, 'paused', 'soft'],
    ] as const,
);

/** Строка образца № 21 — основа ячейки; статус и процент — свои у теста. */
function itemWith(status: AuditStatus): AuditItem {
  const [first] = L_cur.items;
  if (!first) throw new Error('в образце `L_cur` нет строк');
  return { ...first, status, progress: 50 };
}

/** Ячейка в схеме: выбор — менеджером схемы, как у человека; схема сверена атрибутом (L38). */
function inScheme(scheme: Scheme, status: AuditStatus) {
  localStorage.setItem(SCHEME_KEY, scheme);
  const { container } = renderWithProviders(<StatusCell item={itemWith(status)} />);
  return { container, scheme: document.documentElement.getAttribute('data-mantine-color-scheme') };
}

describe('A811: метки семи статусов — по таблице «Статус → цвет»', () => {
  it.each(CASES)('A811: схема %s, %s — слово, текст, подложка, контраст', (scheme, status) => {
    const [word, text, back] = TABLE[status];
    expect(inScheme(scheme, status).scheme).toBe(scheme);
    const label = screen.getByText(word);
    expect([label.style.color, label.style.backgroundColor]).toEqual([cssVar(text), cssVar(back)]);
    const pair = [colors[scheme][text] ?? '', colors[scheme][back] ?? ''] as const;
    expect(contrast(...pair)).toBeGreaterThanOrEqual(4.5);
  });

  it.each(CASES)('A811: схема %s, %s — белого и чёрного библиотеки нет', (scheme, status) => {
    const { container } = inScheme(scheme, status);
    const paint = [...container.querySelectorAll('*')].map((node) => node.getAttribute('style'));
    expect(paint.join(';')).not.toMatch(/white|black/);
    expect(container.querySelector('.mantine-Badge-root, .mantine-Progress-root')).toBeNull();
  });
});

describe('A811: полоса хода «в работе» и «на паузе»', () => {
  it.each(BARS)('A811: схема %s, %s — заливка `%s` на `sunken`', (scheme, status, fill) => {
    expect(inScheme(scheme, status).scheme).toBe(scheme);
    const bar = screen.getByRole('progressbar');
    const filled = bar.firstElementChild as HTMLElement | null;
    const paint = [bar.style.backgroundColor, filled?.style.backgroundColor];
    expect(paint).toEqual([cssVar('sunken'), cssVar(fill)]);
  });
});

describe('A811: исключение «в работе — лазурь»', () => {
  it('A811: строка исключения — в `frontend/UI_RULES.md`', () => {
    expect(readFileSync(RULES, 'utf8')).toContain('«в работе — лазурь, как в образце»');
  });
});
