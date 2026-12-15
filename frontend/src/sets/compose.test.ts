// Т8 (A1684, A1685), Т10 (A1686), Т12 (A1687): правила сборки набора чистыми функциями — галочка
// блока, счёт, слово блока AI-видимости теми же случаями, что у правила слоя данных; имя, описание и
// состав на краях; знак правки и тела шагов. Списку, карточке и шагам (A1680–A1682, A1688, A1689) —
// строки страниц без повторов, слова состояния, показанные версии и источник копии. Наборы и каталог
// выдуманы (`test/sets.ts`).
import { describe, expect, it } from 'vitest';

import type { SetItem, SetPage, SetVersion } from '../api/sets';
import { ALL_CHECKS, ALPHA, BETA, CATALOG_K, GAMMA, ITEMS_N } from '../test/sets';
import { words } from '../words';

import {
  activeNumber,
  aiBlockOf,
  blocksOf,
  codesProblem,
  copySource,
  createBody,
  descriptionProblem,
  draftBody,
  draftOf,
  draftSign,
  markedOf,
  nameProblem,
  nextOffset,
  onlyAllChecks,
  partsOf,
  rowsOf,
  saveSign,
  shownVersions,
  startOf,
  statusWord,
  tickOf,
  wholeOnDiscard,
  withBlock,
  withCode,
} from './compose';

const set = (...codes: string[]): Set<string> => new Set(codes);
const char = (point: number): string => String.fromCodePoint(point);

describe('A1684: галочки и счёт', () => {
  it('A1684: блоки — в порядке каталога, проверки — по месту', () => {
    const shuffled = [CATALOG_K.checks[0], CATALOG_K.checks[2], CATALOG_K.checks[1]].flatMap(
      (check) => (check ? [check] : []),
    );
    expect(
      blocksOf(shuffled).map((block) => [block.block, block.checks.map((c) => c.code)]),
    ).toEqual([
      ['Блок А', ['91', '92']],
      ['Блок Б', ['93']],
    ]);
    expect(blocksOf([])).toEqual([]);
  });

  it('A1684: галочка блока — все, часть, ни одной', () => {
    expect(tickOf(['91', '92'], set('91', '92', '93'))).toBe('all');
    expect(tickOf(['91', '92'], set('92'))).toBe('some');
    expect(tickOf(['91', '92'], set('93'))).toBe('none');
    expect(tickOf([], set('91'))).toBe('none');
  });

  it('A1684: нажатие галочки блока — отмечает весь блок, отмеченный целиком — снимает', () => {
    expect([...withBlock(['91', '92'], set('92', '93'))].sort()).toEqual(['91', '92', '93']);
    expect([...withBlock(['91', '92'], set('91', '92', '93'))]).toEqual(['93']);
    expect([...withBlock(['91', '92'], set())].sort()).toEqual(['91', '92']);
  });

  it('A1684: нажатие галочки кода — ставит и снимает; прежнее не меняется', () => {
    const before = set('91');
    expect([...withCode('92', before)].sort()).toEqual(['91', '92']);
    expect([...withCode('91', before)]).toEqual([]);
    expect([...before]).toEqual(['91']);
  });

  it('A1684: счёт — только коды каталога', () => {
    expect(markedOf(CATALOG_K.checks, set('91', '93', 'zz_old', 'm_one'))).toBe(2);
    expect(markedOf(CATALOG_K.answers, set('a_two'))).toBe(1);
  });
});

describe('A1685: слово блока AI-видимости — случаи правила слоя данных', () => {
  it.each<[string, Set<string>, string]>([
    ['все метрики каталога', set('m_one', 'm_two', 'm_three'), 'whole'],
    ['часть метрик', set('m_one', '91'), 'part'],
    ['ни одной метрики', set('91', 'a_one'), 'absent'],
    ['код метрики не из каталога не считается', set('m_old', 'm_one', 'm_two'), 'part'],
    ['только чужой код метрики', set('m_old'), 'absent'],
  ])('A1685: %s', (_name, chosen, expected) => {
    expect(aiBlockOf(chosen, CATALOG_K.metrics)).toBe(expected);
  });

  it('A1685: «Все проверки» по своим кодам — «целиком»', () => {
    expect(aiBlockOf(new Set(ALL_CHECKS.versions[0]?.codes), CATALOG_K.metrics)).toBe('whole');
  });

  it('A1685: каталог без метрик — «нет в наборе»', () => {
    expect(aiBlockOf(set('m_one'), [])).toBe('absent');
  });

  it('A1685: слова блока', () => {
    expect(words.sets.aiBlock).toEqual({
      whole: 'целиком',
      part: 'частично',
      absent: 'нет в наборе',
    });
  });
});

describe('A1682: состав версии для карточки', () => {
  it('A1682: проверки по блокам, метрики, выдача и коды не из каталога', () => {
    const parts = partsOf(ALPHA.versions[1]?.codes ?? [], CATALOG_K);
    expect(parts.blocks.map((block) => [block.block, block.checks.map((c) => c.code)])).toEqual([
      ['Блок А', ['91']],
      ['Блок Б', ['93']],
    ]);
    expect(parts.metrics.map((metric) => metric.code)).toEqual(['m_one', 'm_two', 'm_three']);
    expect(parts.answers).toEqual([]);
    expect(parts.strangers).toEqual(['zz_old']);
  });

  it('A1682: выдача — из каталога; ответ без чужих кодов', () => {
    const parts = partsOf(GAMMA.versions[0]?.codes ?? [], CATALOG_K);
    expect(parts.answers.map((answer) => answer.code)).toEqual(['a_two']);
    expect(parts.strangers).toEqual([]);
  });
});

describe('A1686: имя, описание и состав — до отправки', () => {
  it.each<[string, string | null]>([
    ['', words.sets.nameLength],
    ['   ', words.sets.nameLength],
    ['а', null],
    [' а ', null],
    ['я'.repeat(200), null],
    [` ${'я'.repeat(200)} `, null],
    ['я'.repeat(201), words.sets.nameLength],
    ['😀'.repeat(200), null],
    ['😀'.repeat(201), words.sets.nameLength],
    [`а${char(10)}б`, words.sets.nameControl],
    [`а${char(0)}`, words.sets.nameControl],
    [`а${char(31)}`, words.sets.nameControl],
    [`а${char(127)}`, words.sets.nameControl],
    [`а${char(159)}`, words.sets.nameControl],
    [`а${char(0x2028)}`, words.sets.nameControl],
    [`а${char(0x2029)}`, words.sets.nameControl],
    [`а${char(32)}б${char(126)}${char(160)}`, null],
  ])('A1686: имя %j', (name, expected) => {
    expect(nameProblem(name)).toBe(expected);
  });

  it.each<[string, string | null]>([
    ['', null],
    [`строка${char(10)}строка`, null],
    [`строка${char(13)}`, words.sets.descriptionControl],
    [`строка${char(9)}`, words.sets.descriptionControl],
    ['я'.repeat(1000), null],
    ['я'.repeat(1001), words.sets.descriptionLength],
  ])('A1686: описание %#', (description, expected) => {
    expect(descriptionProblem(description)).toBe(expected);
  });

  it('A1686: состав — ноль, 300 и 301 код', () => {
    const many = (count: number): Set<string> =>
      new Set(Array.from({ length: count }, (_, at) => `c${at}`));
    expect(codesProblem(set())).toBe(words.sets.noCodes);
    expect(codesProblem(set('91'))).toBeNull();
    expect(codesProblem(many(300))).toBeNull();
    expect(codesProblem(many(301))).toBe(words.sets.tooManyCodes);
  });

  it('A1686: подписи — словами экрана', () => {
    expect(words.sets).toMatchObject({
      nameControl: 'В имени не должно быть управляющих знаков и переводов строки',
      nameLength: 'Имя — от 1 до 200 знаков',
      descriptionControl: 'В описании не должно быть управляющих знаков, кроме перевода строки',
      descriptionLength: 'Описание — не длиннее 1000 знаков',
      noCodes: 'Отметьте хотя бы одну проверку или метрику',
      tooManyCodes: 'Не больше 300 отметок в наборе',
    });
  });
});

describe('A1687: знак правки и тела шагов', () => {
  it('A1687: знак сохранения — черновика, без него — активной; у архивного — нет', () => {
    expect(saveSign(ALPHA)).toEqual([12, 3]);
    expect(saveSign(ALL_CHECKS)).toEqual([1, 0]);
    expect(saveSign(BETA)).toEqual([21, 0]);
    expect(saveSign(GAMMA)).toBeNull();
  });

  it('A1687: знак публикации — только черновика; номер активной — для архива', () => {
    expect(draftSign(ALPHA)).toEqual([12, 3]);
    expect(draftSign(ALL_CHECKS)).toBeNull();
    expect([activeNumber(ALPHA), activeNumber(BETA), activeNumber(GAMMA)]).toEqual([1, null, null]);
  });

  it('A1687: правка начинается с черновика, иначе с активной, иначе с последней', () => {
    expect([...startOf(ALPHA).chosen]).toEqual(ALPHA.versions[1]?.codes);
    expect(startOf(ALPHA).models).toBe('base');
    const activeOnly = { ...ALPHA, versions: ALPHA.versions.slice(0, 1) };
    expect([[...startOf(activeOnly).chosen], startOf(activeOnly).models]).toEqual([
      ['91', '92', 'm_one'],
      'lite',
    ]);
    expect([[...startOf(GAMMA).chosen], startOf(GAMMA).models]).toEqual([['92', 'a_two'], 'lite']);
    expect(startOf({ ...GAMMA, versions: [] })).toEqual({ chosen: new Set(), models: 'base' });
  });

  it('A1687: тело создания — имя без пробелов по краям, коды по алфавиту без повторов', () => {
    expect(createBody('  Новый  ', 'Для проверки', set('m_one', '92', '91'), 'lite')).toEqual({
      name: 'Новый',
      description: 'Для проверки',
      codes: ['91', '92', 'm_one'],
      platform_models: 'lite',
    });
  });

  it('A1687: тело черновика — знак той версии, что видел человек', () => {
    expect(draftBody([12, 3], set('93', '91'), 'base')).toEqual({
      expected: [12, 3],
      codes: ['91', '93'],
      platform_models: 'base',
    });
  });
});

const [ALL, A, B, G] = ITEMS_N as [SetItem, SetItem, SetItem, SetItem];
const page = (items: SetItem[], total: number): SetPage => ({ items, total });
const numbers = (versions: readonly SetVersion[]): number[] => versions.map((v) => v.number);

describe('A1680, A1681: строки списка, слова состояния и пустой список', () => {
  it('A1680: страницы — строки по порядку, съехавший набор — один раз, первым приходом', () => {
    const moved = { ...B, name: 'Бета позже' };
    expect(rowsOf([page([ALL, A, B], 5), page([moved, G], 5)])).toEqual([ALL, A, B, G]);
    expect(rowsOf([])).toEqual([]);
  });

  it('A1680: следующая страница — сдвиг по пришедшим строкам; всё пришло или пусто — конца', () => {
    expect(nextOffset([page([ALL, A], 4)])).toBe(2);
    expect(nextOffset([page([ALL, A], 4), page([B], 4)])).toBe(3);
    expect(nextOffset([page([ALL, A], 4), page([B, G], 4)])).toBeUndefined();
    expect(nextOffset([page([ALL, A], 4), page([], 4)])).toBeUndefined();
    expect(nextOffset([])).toBeUndefined();
  });

  it('A1680: состояние словами — черновик, активен, активен с черновиком N, в архиве', () => {
    expect(ITEMS_N.map(statusWord)).toEqual([
      'активен',
      'активен, есть черновик 2',
      'черновик',
      'в архиве',
    ]);
  });

  it('A1681: своих наборов нет — один набор, и это «Все проверки»', () => {
    expect(onlyAllChecks([ALL], 1)).toBe(true);
    expect(onlyAllChecks([], 0)).toBe(true);
    expect(onlyAllChecks([ALL], 2)).toBe(false);
    expect(onlyAllChecks([A], 1)).toBe(false);
  });
});

describe('A1682, A1688, A1689: версии карточки, удаление черновика и копия', () => {
  const archived = (number: number): SetVersion => ({
    ...(GAMMA.versions[0] as SetVersion),
    version_id: 30 + number,
    number,
  });
  const twoArchived = { ...GAMMA, versions: [archived(1), archived(2)] };

  it('A1682: показаны активная и черновик; без них — последняя архивная', () => {
    expect(numbers(shownVersions(ALPHA))).toEqual([1, 2]);
    expect(numbers(shownVersions(BETA))).toEqual([1]);
    expect(numbers(shownVersions(twoArchived))).toEqual([2]);
    const withOld = { ...ALPHA, versions: [archived(1), ...ALPHA.versions] };
    expect(shownVersions(withOld).map((v) => v.status)).toEqual(['active', 'draft']);
    expect(shownVersions({ ...GAMMA, versions: [] })).toEqual([]);
  });

  it('A1689: копия — с активной, без неё — с последней архивной; у одного черновика — нет', () => {
    expect(copySource(ALPHA)?.version_id).toBe(11);
    expect(copySource(ALL_CHECKS)?.version_id).toBe(1);
    expect(copySource(twoArchived)?.version_id).toBe(32);
    expect(copySource(BETA)).toBeNull();
  });

  it('A1688: черновик удалится с набором целиком, только если публикаций нет', () => {
    expect([wholeOnDiscard(ALPHA), wholeOnDiscard(BETA), wholeOnDiscard(GAMMA)]).toEqual([
      false,
      true,
      false,
    ]);
    expect([draftOf(ALPHA)?.number, draftOf(BETA)?.number, draftOf(GAMMA)]).toEqual([
      2,
      1,
      undefined,
    ]);
  });
});
