// A1654 (К5, Т8) и A1655 (К6, Т10): правило правки справочника чистыми функциями — форма числа,
// края доли и порога, то же значение — не правка, тело — по порядку ввода. Справочник выдуман.
import { describe, expect, it } from 'vitest';

import { words } from '../words';

import {
  changeBody,
  compareDecimal,
  formProblem,
  normalized,
  problemOf,
  problemsOf,
  shown,
  withEdit,
  type Change,
  type RowLike,
} from './edit';

const ROW_92: RowLike = {
  code: '92',
  importance: 'important',
  share_percent: '7',
  params: [{ name: 'max_seconds', value: '4', unit: 's', min: '0.5', max: '90' }],
};
const ROW_91: RowLike = { code: '91', importance: 'critical', share_percent: null, params: [] };

const share = (value: string): Change => ({ code: '92', field: 'share_percent', value });
const seconds = (value: string): Change => ({ code: '92', field: 'param:max_seconds', value });

describe('A1654: сравнение десятичных строк — точно, без Number', () => {
  it.each<[string, string, number]>([
    ['3', '3.000', 0],
    ['060', '60', 0],
    ['0060', '60', 0],
    ['-0', '0', 0],
    ['0', '-0', 0],
    ['0.1', '0.10001', -1],
    ['10', '9.999999', 1],
    ['123456789012345', '123456789012344', 1],
    ['0.000001', '0', 1],
    ['-1', '0', -1],
    ['-2', '-1', -1],
    ['0', '-0.5', 1],
    ['100', '99.5', 1],
    ['0.05', '0.5', -1],
  ])('A1654: %s против %s — %i', (a, b, expected) => {
    expect(compareDecimal(a, b)).toBe(expected);
  });
});

describe('A1654: форма числа — как у слоя данных', () => {
  it.each(['', '1e3', '-1', '+1', ' 1', '1.', '.5', '1,5', '1 000', 'NaN', '٣'])(
    'A1654: «%s» — не число договора',
    (value) => {
      expect(formProblem(value)).toBe(words.reference.form);
    },
  );

  it.each(['1.1234567', '0.0000001', '1234567890123456', '1.23456789012345'])(
    'A1654: «%s» — тоньше предела',
    (value) => {
      expect(formProblem(value)).toBe(words.reference.tooFine);
    },
  );

  it.each([
    '0',
    '1.123456',
    '1.1234560000',
    '1000000000000000000000',
    '1010000000000000000000',
    '123456789.012345',
  ])('A1654: «%s» — годно', (value) => {
    expect(formProblem(value)).toBeNull();
  });

  it('A1654: ввод с запятой и пробелами уходит строкой договора, на экране — с запятой', () => {
    expect(normalized(' 0,5 ')).toBe('0.5');
    expect(formProblem(normalized('1,2,3'))).toBe(words.reference.form);
    expect(shown('0.5')).toBe('0,5');
  });
});

describe('A1654: края доли и порога', () => {
  it.each<[string, string | null]>([
    ['0', words.reference.shareRange],
    ['0.000001', null],
    ['100', null],
    ['100.0', null],
    ['100.000001', words.reference.shareRange],
    ['7,5', words.reference.form],
  ])('A1654: доля «%s»', (value, expected) => {
    expect(problemOf(share(value), ROW_92)).toBe(expected);
  });

  it('A1654: у проверки по сайту доли нет', () => {
    expect(problemOf({ code: '91', field: 'share_percent', value: '5' }, ROW_91)).toBe(
      words.reference.noShare,
    );
  });

  it.each<[string, string | null]>([
    ['0.5', null],
    ['90', null],
    ['90.000000', null],
    ['0.499999', words.reference.outside('0,5', '90', 'с')],
    ['90.000001', words.reference.outside('0,5', '90', 'с')],
    ['4,5', words.reference.form],
  ])('A1654: порог «%s» при пределах 0,5–90 с', (value, expected) => {
    expect(problemOf(seconds(value), ROW_92, { s: 'с' })).toBe(expected);
  });

  it('A1654: порога, которого у строки нет, — отказ до отправки', () => {
    const change: Change = { code: '92', field: 'param:max_pages', value: '3' };
    expect(problemOf(change, ROW_92)).toBe(words.reference.noParam);
  });

  it('A1654: без слова единицы пределы — без хвостового пробела', () => {
    expect(problemOf(seconds('100'), ROW_92, { s: '' })).toBe('Вне пределов: от 0,5 до 90');
    expect(problemOf(seconds('100'), ROW_92)).toBe('Вне пределов: от 0,5 до 90 s');
  });

  it('A1654: важность экран даёт выбором — её не судит', () => {
    expect(problemOf({ code: '92', field: 'importance', value: 'low' }, ROW_92)).toBeNull();
  });
});

describe('A1654: что не так со всеми правками', () => {
  it('A1654: по ключу правки — только негодные; строки нет — порога нет', () => {
    let edits = withEdit(new Map(), share('0'), ROW_92);
    edits = withEdit(edits, seconds('5'), ROW_92);
    edits = withEdit(edits, seconds('100'), ROW_92);
    edits = withEdit(edits, { code: '95', field: 'share_percent', value: '5' }, ROW_92);
    expect([...problemsOf(edits, [ROW_91, ROW_92], { s: 'с' })]).toEqual([
      ['92:share_percent', words.reference.shareRange],
      ['92:param:max_seconds', words.reference.outside('0,5', '90', 'с')],
      ['95:share_percent', words.reference.noParam],
    ]);
  });
});

describe('A1654, A1655: правки — по порядку ввода, то же значение — не правка', () => {
  it('A1654: значение, равное прежнему, правку снимает; другое — ставит', () => {
    let edits = withEdit(new Map(), seconds('5'), ROW_92);
    expect([...edits.values()]).toEqual([seconds('5')]);
    edits = withEdit(edits, seconds('4.000'), ROW_92);
    expect(edits.size).toBe(0);
    edits = withEdit(edits, { code: '92', field: 'importance', value: 'important' }, ROW_92);
    expect(edits.size).toBe(0);
  });

  it('A1654: негодное значение остаётся правкой — экран показывает подпись', () => {
    const edits = withEdit(new Map(), share('0'), ROW_92);
    expect([...edits.values()]).toEqual([share('0')]);
    expect(withEdit(new Map(), seconds('4.'), ROW_92).size).toBe(1);
  });

  it('A1654: доля, равная прежней по числу, — не правка; поля без прежнего значения — правка', () => {
    expect(withEdit(new Map(), share('7.0'), ROW_92).size).toBe(0);
    const site: Change = { code: '91', field: 'share_percent', value: '5' };
    expect(withEdit(new Map(), site, ROW_91).size).toBe(1);
    const missing: Change = { code: '92', field: 'param:max_pages', value: '3' };
    expect(withEdit(new Map(), missing, ROW_92).size).toBe(1);
  });

  it('A1655: тело — номер редакции и правки по порядку первого ввода, значения строкой', () => {
    let edits = withEdit(new Map(), share('8'), ROW_92);
    edits = withEdit(edits, { code: '92', field: 'importance', value: 'low' }, ROW_92);
    edits = withEdit(edits, seconds('6.5'), ROW_92);
    edits = withEdit(edits, share('9'), ROW_92);
    expect(changeBody(1, edits)).toEqual({
      expected: 1,
      changes: [
        { code: '92', field: 'share_percent', value: '9' },
        { code: '92', field: 'importance', value: 'low' },
        { code: '92', field: 'param:max_seconds', value: '6.5' },
      ],
    });
  });

  it('A1655: тело несёт только поля договора — лишних ключей нет', () => {
    const edits = new Map([['92:share_percent', { ...share('8'), extra: 'x' } as Change]]);
    expect(Object.keys(changeBody(2, edits).changes[0] ?? {})).toEqual(['code', 'field', 'value']);
  });
});

describe('A1654: подписи под полем — словами экрана', () => {
  it('A1654: тексты подписей', () => {
    expect(words.reference).toMatchObject({
      form: 'Нужно число: цифры и точка или запятая, без знака и пробелов',
      tooFine: 'Не больше 6 знаков после запятой и 15 значащих цифр',
      noShare: 'У проверки по сайту доли нет',
      shareRange: 'Доля — больше 0 и не больше 100',
      noParam: 'Такого порога у проверки нет — обновите страницу',
    });
    expect(words.reference.outside('0,5', '90', 'с')).toBe('Вне пределов: от 0,5 до 90 с');
  });
});
