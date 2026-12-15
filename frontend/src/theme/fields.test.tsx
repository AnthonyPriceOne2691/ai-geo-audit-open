// A711: поля ввода в теме — кромка, фон, кольцо фокуса, текст ошибки, подпись, подсказка и кнопка
// показа пароля — токены «Фарфор и лазурь» в обеих схемах. Каскад CSS jsdom не считает (проба T0 4):
// тест судит, что и в какой элемент пишет тема, а строками места — что правила фокуса и ошибки
// Mantine не перебиты; итоговые цвета в фокусе и при ошибке — проба в Chrome на verify.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { NativeSelect, PasswordInput, Textarea, TextInput } from '@mantine/core';
import { describe, expect, it } from 'vitest';

import { contrast } from '../test/contrast';
import { renderWithProviders } from '../test/render';

import { SCHEME_KEY } from './scheme';
import { SCHEMES, cssVar, parseBlocks, schemeColors, type Scheme } from './tokens';

const TOKENS = join(dirname(fileURLToPath(import.meta.url)), 'tokens.css');
const blocks = parseBlocks(readFileSync(TOKENS, 'utf8'));
const colors = { light: schemeColors(blocks, 'light'), dark: schemeColors(blocks, 'dark') };

const FIELDS = {
  поле: TextInput,
  'поле пароля': PasswordInput,
  список: NativeSelect,
  'поле текста': Textarea,
} as const;
type Kind = keyof typeof FIELDS;
const NAMES: Readonly<Record<Kind, string>> = {
  поле: 'TextInput',
  'поле пароля': 'PasswordInput',
  список: 'NativeSelect',
  'поле текста': 'Textarea',
};

/** Поле с подписью и подсказкой; с ошибкой — ещё и текст ошибки. */
function Field({ kind, error }: { kind: Kind; error: boolean }) {
  const Component = FIELDS[kind];
  return <Component label="Подпись" description="Подсказка" error={error ? 'Ошибка' : undefined} />;
}

type Read = (part: (name: string) => HTMLElement) => string;
const color: (name: string) => Read = (name) => (part) => part(name).style.color;
const own: (name: string, variable: string) => Read = (name, variable) => (part) =>
  part(name).style.getPropertyValue(variable);

// Что, где, токен: у каждой ветки условия темы — своя строка (с ошибкой и без, L39, L40).
const ROWS: readonly (readonly [string, boolean, Read, string])[] = [
  ['кромка', false, own('wrapper', '--input-bd'), 'edge'],
  ['фон', false, own('wrapper', '--input-bg'), 'surface'],
  ['фон при ошибке', true, own('wrapper', '--input-bg'), 'surface'],
  ['кольцо фокуса', false, own('wrapper', '--input-bd-focus'), 'ring'],
  ['кольцо фокуса при ошибке', true, own('wrapper', '--input-bd-focus'), 'ring'],
  ['подпись', false, color('label'), 'ink'],
  ['подсказка', false, color('description'), 'soft'],
  ['текст ошибки', true, color('error'), 'crit'],
  ['фон текста ошибки', true, (part) => part('error').style.backgroundColor, 'critTint'],
];

const CASES = SCHEMES.flatMap((scheme) =>
  Object.keys(FIELDS).flatMap((kind) =>
    ROWS.map((row) => [scheme, kind as Kind, row[0], row] as const),
  ),
);

/** Рендер в схеме: выбор — менеджером схемы, как у человека; подмена сверена атрибутом (L38). */
function inScheme(scheme: Scheme, kind: Kind, error: boolean) {
  localStorage.setItem(SCHEME_KEY, scheme);
  const { container } = renderWithProviders(<Field kind={kind} error={error} />);
  const part = (name: string): HTMLElement => {
    const found = container.querySelector<HTMLElement>(`.mantine-${NAMES[kind]}-${name}`);
    if (!found) throw new Error(`нет ${name}`);
    return found;
  };
  return { part, scheme: document.documentElement.getAttribute('data-mantine-color-scheme') };
}

describe('A711: поля ввода — токены', () => {
  it.each(CASES)('A711: схема %s, %s — %s: токен', (scheme, kind, _name, [, error, read, role]) => {
    const field = inScheme(scheme, kind, error);
    expect(field.scheme).toBe(scheme);
    expect(read(field.part)).toBe(cssVar(role));
  });

  // Правила фокуса и ошибки Mantine пишут `--input-bd` на самом поле: инлайн темы там перебил бы
  // их, а при ошибке на обёртке — правило `data-error` (проба T0 4).
  it.each(Object.keys(FIELDS) as Kind[])(
    'A711: %s — на самом поле кромки темы нет; при ошибке на обёртке data-error и своей кромки нет',
    (kind) => {
      const plain = inScheme('light', kind, false);
      expect(plain.part('input').style.getPropertyValue('--input-bd')).toBe('');
      expect(plain.part('wrapper')).not.toHaveAttribute('data-error');
      const failed = inScheme('dark', kind, true);
      expect(failed.part('wrapper')).toHaveAttribute('data-error');
      expect(failed.part('wrapper').style.getPropertyValue('--input-bd')).toBe('');
    },
  );

  it.each(SCHEMES)(
    'A711: схема %s — кнопка показа пароля: значок soft, под курсором подложка tint и значок soft',
    (scheme) => {
      const field = inScheme(scheme, 'поле пароля', false);
      const show = field.part('visibilityToggle');
      const paint = ['--ai-color', '--ai-hover', '--ai-hover-color'].map((name) =>
        show.style.getPropertyValue(name),
      );
      expect(paint).toEqual([cssVar('soft'), cssVar('tint'), cssVar('soft')]);
    },
  );
});

// Сочетания полей своим списком, как у компонентов: «29 пар» темы не трогаются. Новая — значок
// кнопки показа под курсором, `soft` на `tint` (проба T0 4).
const FIELD_PAIRS: readonly (readonly [string, string, number])[] = [
  ['ink', 'surface', 4.5],
  ['soft', 'surface', 4.5],
  ['crit', 'critTint', 4.5],
  ['soft', 'tint', 4.5],
  ['edge', 'surface', 3],
  ['ring', 'surface', 3],
  ['crit', 'surface', 3],
];

describe('A711: контраст полей', () => {
  it.each(SCHEMES)('A711: схема %s — текст полей ≥ 4,5 : 1, кромка и кольцо ≥ 3 : 1', (scheme) => {
    const roles = FIELD_PAIRS.flatMap(([fg, bg]) => [fg, bg]);
    expect(roles.filter((role) => !(role in colors[scheme]))).toEqual([]);
    const low = FIELD_PAIRS.flatMap(([fg, bg, need]) => {
      const ratio = contrast(colors[scheme][fg] ?? '', colors[scheme][bg] ?? '');
      return ratio < need ? [`${fg} на ${bg}: ${ratio.toFixed(2)}`] : [];
    });
    expect(low).toEqual([]);
  });
});
