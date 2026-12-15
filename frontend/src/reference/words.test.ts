// Т3, A1650: слова способа — на каждый код договора Ч2.3; незнакомый код — сам код, без пустой
// ячейки; слова ответа берутся как есть, пустое слово единицы «число» — пустое.
import { describe, expect, it } from 'vitest';

import { methodWord, wordOf } from './words';

describe('A1650: слова справочника на экране', () => {
  it.each<[string, string]>([
    ['rules', 'Правила'],
    ['rules_model', 'Правила и ИИ'],
    ['model', 'ИИ'],
    ['platforms', 'Ответы ИИ-платформ'],
    ['external', 'Внешние данные'],
  ])('A1650: способ %s — «%s»', (code, word) => {
    expect(methodWord(code)).toBe(word);
  });

  it('A1650: незнакомый код и ключ прототипа — сам код', () => {
    expect(methodWord('manual')).toBe('manual');
    expect(methodWord('constructor')).toBe('constructor');
    expect(wordOf({ low: 'Низкий приоритет' }, 'toString')).toBe('toString');
  });

  it('A1650: слово ответа — как есть, пустое тоже', () => {
    expect(wordOf({ s: 'с', number: '' }, 's')).toBe('с');
    expect(wordOf({ s: 'с', number: '' }, 'number')).toBe('');
  });
});
