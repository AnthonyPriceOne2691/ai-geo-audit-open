// A1621: слова экрана — из одного словаря. Тексты причин, отказов и подсказок Ч1.10б — значения
// `words.ts`; в модулях экрана сеанса строк на русском нет — ни в строках кода, ни в тексте разметки.
// Обход модулей читает их разбором TypeScript: комментарии и имена — не строки экрана. Прежней
// причины «Сеанс закончился» нет нигде на экране: ни в словаре, ни в строках модулей приложения.
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import ts from 'typescript';
import { describe, expect, it } from 'vitest';

import { words } from './words';

const SRC = dirname(fileURLToPath(import.meta.url));
const CYRILLIC = /\p{Script=Cyrillic}/u;
const OLD_ENDED = /сеанс закончился/iu;

/** Строки критериев 1–7 спеки Ч1.10б — литералами спеки (L36, L317). */
const PHRASES = [
  // Критерий 1: кто вошёл.
  'Админ',
  'Руководитель',
  'Юзер',
  'Выйти',
  'на всех устройствах',
  // Критерий 2: выход.
  'Вы вышли на всех устройствах',
  'Сервер не подтвердил выход. Здесь вы вышли, на других устройствах вход живёт до срока — ' +
    'войдите и выйдите снова, когда сервис ответит',
  'Вход закончился — войдите снова',
  // Критерий 4: простой и конец входа.
  'Вы долго не работали — войдите снова',
  'Срок входа закончился — войдите снова',
  'Через 2 мин вход закончится — вы долго не работали',
  'Продолжить работу',
  // Критерий 5: смена пароля, её поля и фразы отказов.
  'Сначала смените временный пароль',
  'Сменить пароль',
  'Текущий пароль',
  'Временный пароль',
  'Новый пароль',
  'Пароль сменён — на других устройствах войдите заново',
  'Пароль не подошёл',
  'Временный пароль не подошёл или его срок прошёл — новый выдаёт Админ',
  'Новый пароль совпадает с прежним — возьмите другой',
  'Пароль пуст',
  'Пароль короче 15 знаков. Длина надёжнее сложности: возьмите три-четыре случайных слова подряд',
  'Пароль длиннее 256 знаков',
  'В пароле знак, который нельзя сохранить: наберите пароль заново',
  'Этот пароль есть в списке частых и утёкших — его подбирают первым. Возьмите три-четыре ' +
    'случайных слова подряд',
  'В пароле имя сервиса или слова учётки — возьмите другой',
  'Пароль не подошёл под правило — возьмите другой',
];

/** Все строки `words` вглубь; у функции — её ответы на 2 и 30: минуты полосы и секунды срока. */
function texts(value: unknown): string[] {
  if (typeof value === 'string') return [value];
  if (typeof value === 'function') {
    const say = value as (n: number) => unknown;
    return [...texts(say(2)), ...texts(say(30))];
  }
  if (typeof value === 'object' && value !== null) return Object.values(value).flatMap(texts);
  return [];
}

/** Строки кода и текст разметки с русскими буквами; комментарии и имена — мимо. */
function screenStrings(source: string, name: string): string[] {
  const file = ts.createSourceFile(name, source, ts.ScriptTarget.Latest, true);
  const found: string[] = [];
  const visit = (node: ts.Node): void => {
    const literal =
      ts.isStringLiteral(node) ||
      ts.isNoSubstitutionTemplateLiteral(node) ||
      ts.isTemplateHead(node) ||
      ts.isTemplateMiddle(node) ||
      ts.isTemplateTail(node) ||
      ts.isJsxText(node);
    if (literal && CYRILLIC.test(node.text)) found.push(node.text.trim());
    ts.forEachChild(node, visit);
  };
  visit(file);
  return found;
}

/** Модули экрана сеанса и заглушки с блоком «кто я» — без тестов. */
function screenModules(): string[] {
  const session = readdirSync(join(SRC, 'session'))
    .filter((file) => /\.tsx?$/.test(file) && !/\.test\.tsx?$/.test(file))
    .map((file) => join('session', file));
  return [...session, 'StubPage.tsx'];
}

/** Все модули приложения без тестов и их помощников из `test/`. */
function appModules(dir = ''): string[] {
  return readdirSync(join(SRC, dir), { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === 'test' ? [] : appModules(path);
    return /\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name) ? [path] : [];
  });
}

describe('A1621: слова экрана — из words.ts', () => {
  it('A1621: тексты причин, отказов и подсказок критериев 1–7 — значения словаря', () => {
    const all = new Set(texts(words));
    expect(PHRASES.filter((phrase) => !all.has(phrase))).toEqual([]);
  });

  it('A1621: в модулях экрана сеанса строк на русском нет — ни в коде, ни в разметке', () => {
    const found = screenModules().flatMap((path) =>
      screenStrings(readFileSync(join(SRC, path), 'utf8'), path).map((s) => `${path}: ${s}`),
    );
    expect(found).toEqual([]);
  });

  it('A1621: прежней причины «Сеанс закончился» нет ни в словаре, ни в строках модулей', () => {
    const found = [
      ...texts(words).map((s) => `words: ${s}`),
      ...appModules().flatMap((path) =>
        screenStrings(readFileSync(join(SRC, path), 'utf8'), path).map((s) => `${path}: ${s}`),
      ),
    ].filter((line) => OLD_ENDED.test(line));
    expect(found).toEqual([]);
  });

  it('A1621: обход видит строку кода, шаблон и текст разметки, а комментарий — нет', () => {
    const source = [
      '// комментарий',
      "const a = 'строка';",
      'const b = `шаблон ${a} хвост`;',
      'const c = <p>разметка</p>;',
      "const d = 'latin';",
    ].join('\n');
    expect(screenStrings(source, 'probe.tsx')).toEqual(['строка', 'шаблон', 'хвост', 'разметка']);
  });
});
