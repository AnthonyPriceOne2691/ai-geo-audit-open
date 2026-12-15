// Вид ответа по договору — проверками полей: объект ровно с ключами договора, у каждого поля своя
// проверка. Лишний ключ — тоже не тот вид: в списке справочника, например, текстов норм быть не
// должно (A1650), а экран рисует только то, что знает.

export type Guard<T> = (value: unknown) => value is T;

type Shape<T> = { [K in keyof T]-?: Guard<T[K]> };

export const isText: Guard<string> = (value): value is string => typeof value === 'string';

/** Целое ≥ 0: место строки, счёт, смещение. */
export const isCount: Guard<number> = (value): value is number =>
  Number.isInteger(value) && (value as number) >= 0;

/** Целое ≥ 1: номер редакции, версии, набора. */
export const isNumber: Guard<number> = (value): value is number => isCount(value) && value >= 1;

export const isFlag: Guard<boolean> = (value): value is boolean => typeof value === 'boolean';

export function orNull<T>(guard: Guard<T>): Guard<T | null> {
  return (value): value is T | null => value === null || guard(value);
}

export function listOf<T>(guard: Guard<T>): Guard<T[]> {
  return (value): value is T[] => Array.isArray(value) && value.every((item) => guard(item));
}

export function oneOf<const T extends string>(...allowed: readonly T[]): Guard<T> {
  return (value): value is T => allowed.some((item) => item === value);
}

function isPlain(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/** Словарь «код → слово»: объект, все значения — строки. */
export const isWordMap: Guard<Record<string, string>> = (value): value is Record<string, string> =>
  isPlain(value) && Object.values(value).every(isText);

/**
 * Объект ровно с ключами `shape`, у каждого — своя проверка. Лишний или чужой ключ ловит сверка
 * списков ключей; недостающий — проверка поля: `undefined` не проходит ни одна проверка этого файла.
 */
export function exactly<T>(shape: Shape<T>): Guard<T> {
  const fields = Object.entries(shape as Record<string, Guard<unknown>>);
  const keys = fields.map(([key]) => key).sort();
  return (value): value is T => {
    if (!isPlain(value)) return false;
    const own = Object.keys(value).sort();
    if (own.some((key, at) => key !== keys[at])) return false;
    return fields.every(([key, guard]) => guard(value[key]));
  };
}
