// Слова справочника на экране (A1650): способ проверки — словами экрана, договор шлёт только код;
// важность, охват, область и единица — словами ответа. Незнакомый код — сам код: пустой ячейки нет.
import { words } from '../words';

/** Слово кода из словаря; ключи прототипа объекта — не слова. */
export function wordOf(map: Readonly<Record<string, string>>, code: string): string {
  const word = Object.hasOwn(map, code) ? map[code] : undefined;
  return word ?? code;
}

export const methodWord = (code: string): string => wordOf(words.reference.method, code);
