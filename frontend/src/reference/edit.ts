// Правка справочника до отправки (A1654, A1655): форма числа, доля и порог — по правилам слоя
// данных; значение, равное прежнему, — не правка; тело — по договору маршрутов справочника.
// Числа сравниваются десятичными строками, без `Number`: пятнадцать значащих цифр и край предела —
// точно, «3» и «3.000» равны.
import type { ChangeBody } from '../api/reference';
import { words } from '../words';

import { wordOf } from './words';

/** Знаков после точки и значащих цифр — не больше, как у слоя данных. */
const PLACES = 6;
const SIGNIFICANT = 15;

const DECIMAL = /^[0-9]+(?:\.[0-9]+)?$/;

export type Field = 'importance' | 'share_percent' | `param:${string}`;

export interface Change {
  readonly code: string;
  readonly field: Field;
  readonly value: string;
}

interface ParamLike {
  readonly name: string;
  readonly value: string;
  readonly unit: string;
  readonly min: string;
  readonly max: string;
}

export interface RowLike {
  readonly code: string;
  readonly importance: string;
  readonly share_percent: string | null;
  readonly params: readonly ParamLike[];
}

interface Parts {
  readonly negative: boolean;
  readonly whole: string;
  readonly fraction: string;
}

/** Целая часть без ведущих нулей, дробная — без хвостовых; знак — у пределов из ответа. */
function parts(value: string): Parts {
  const negative = value.startsWith('-');
  const [whole = '', fraction = ''] = (negative ? value.slice(1) : value).split('.');
  return { negative, whole: whole.replace(/^0+/, ''), fraction: fraction.replace(/0+$/, '') };
}

/** Целые одной длины без ведущих нулей и дроби без хвостовых — строки цифр сравнимы как есть:
 *  дополнять дробь нулями нечего. */
function magnitude(x: Parts, y: Parts): number {
  if (x.whole.length !== y.whole.length) return x.whole.length < y.whole.length ? -1 : 1;
  const left = x.whole + x.fraction;
  const right = y.whole + y.fraction;
  if (left === right) return 0;
  return left < right ? -1 : 1;
}

/** Сравнение десятичных строк: −1, 0 или 1; «-0» — ноль. */
export function compareDecimal(a: string, b: string): number {
  const x = parts(a);
  const y = parts(b);
  const xNegative = x.negative && (x.whole + x.fraction).length > 0;
  const yNegative = y.negative && (y.whole + y.fraction).length > 0;
  if (xNegative !== yNegative) return xNegative ? -1 : 1;
  return xNegative ? magnitude(y, x) : magnitude(x, y);
}

/** Ввод человека — строкой договора: пробелы по краям прочь, запятая — точкой. */
export function normalized(input: string): string {
  return input.trim().replace(',', '.');
}

/** Число на экране — с запятой, как пишут по-русски. */
export function shown(value: string): string {
  return value.replace('.', ',');
}

/**
 * Что не так с формой числа; годно — `null`. Значащие — без нулей по краям: целая часть уже без
 * ведущих, а дробная без целой длиннее `PLACES` не пройдёт и так; хвостовые нули целого — прочь.
 */
export function formProblem(value: string): string | null {
  if (!DECIMAL.test(value)) return words.reference.form;
  const { whole, fraction } = parts(value);
  const kept = (whole + fraction).replace(/0+$/, '');
  return fraction.length > PLACES || kept.length > SIGNIFICANT ? words.reference.tooFine : null;
}

function shareProblem(value: string, row: RowLike): string | null {
  if (row.share_percent === null) return words.reference.noShare;
  const form = formProblem(value);
  if (form !== null) return form;
  const inside = compareDecimal(value, '0') > 0 && compareDecimal(value, '100') <= 0;
  return inside ? null : words.reference.shareRange;
}

function paramProblem(
  value: string,
  param: ParamLike | undefined,
  units: Readonly<Record<string, string>>,
): string | null {
  if (param === undefined) return words.reference.noParam;
  const form = formProblem(value);
  if (form !== null) return form;
  const inside = compareDecimal(value, param.min) >= 0 && compareDecimal(value, param.max) <= 0;
  const unit = wordOf(units, param.unit);
  return inside ? null : words.reference.outside(shown(param.min), shown(param.max), unit);
}

function paramOf(row: RowLike, field: Field): ParamLike | undefined {
  const name = field.slice('param:'.length);
  return row.params.find((param) => param.name === name);
}

/**
 * Что не так с правкой строки; годна — `null`. Важность экран даёт выбором из слов ответа, её не
 * проверяет; `units` — слова единиц из ответа.
 */
export function problemOf(
  change: Change,
  row: RowLike,
  units: Readonly<Record<string, string>> = {},
): string | null {
  if (change.field === 'importance') return null;
  if (change.field === 'share_percent') return shareProblem(change.value, row);
  return paramProblem(change.value, paramOf(row, change.field), units);
}

/** Что не так со всеми правками — по ключу правки; строки нет — порога у неё тоже нет. */
export function problemsOf(
  edits: ReadonlyMap<string, Change>,
  rows: readonly RowLike[],
  units: Readonly<Record<string, string>>,
): Map<string, string> {
  const byCode = new Map(rows.map((row) => [row.code, row]));
  const found = new Map<string, string>();
  for (const [key, change] of edits) {
    const row = byCode.get(change.code);
    const problem = row ? problemOf(change, row, units) : words.reference.noParam;
    if (problem !== null) found.set(key, problem);
  }
  return found;
}

/** Прежнее значение поля строки; у доли проверки по сайту — `null`. */
export function originalOf(row: RowLike, field: Field): string | null {
  if (field === 'importance') return row.importance;
  if (field === 'share_percent') return row.share_percent;
  return paramOf(row, field)?.value ?? null;
}

function same(change: Change, original: string | null): boolean {
  if (original === null) return false;
  if (change.field === 'importance') return change.value === original;
  return formProblem(change.value) === null && compareDecimal(change.value, original) === 0;
}

/** Ключ правки — код и поле: одно поле строки правится одной правкой. */
export function keyOf(change: Pick<Change, 'code' | 'field'>): string {
  return `${change.code}:${change.field}`;
}

/**
 * Правки с новой: порядок — порядок первого ввода поля; значение, равное прежнему, правку снимает.
 * Прежние правки не меняются — экран держит их состоянием.
 */
export function withEdit(
  edits: ReadonlyMap<string, Change>,
  change: Change,
  row: RowLike,
): Map<string, Change> {
  const next = new Map(edits);
  if (same(change, originalOf(row, change.field))) next.delete(keyOf(change));
  else next.set(keyOf(change), change);
  return next;
}

/** Тело предпросмотра и записи: номер редакции, которую видел человек, и правки по порядку. */
export function changeBody(expected: number, edits: ReadonlyMap<string, Change>): ChangeBody {
  const changes = [...edits.values()].map(({ code, field, value }) => ({ code, field, value }));
  return { expected, changes };
}
