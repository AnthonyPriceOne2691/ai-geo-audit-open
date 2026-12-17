// Наборы Н и каталог К для тестов экрана наборов — выдуманные, по форме примеров договора Ч2.3:
// «Все проверки»; `альфа` — активная 1 и черновик 2; `Бета` — только черновик 1; `Гамма` — в
// архиве. Каталог: проверки 91–94 в двух блоках, три метрики (две — в GEO Score), две проверки
// выдачи; коды метрик и выдачи выдуманы.
import type { Catalog, SetCard, SetItem, SetPage } from '../api/sets';

import { answer, json } from './server';

export const CATALOG_K: Catalog = {
  revision: 1,
  checks: [
    { code: '91', block: 'Блок А', name: 'Образец первый' },
    { code: '92', block: 'Блок А', name: 'Образец второй' },
    { code: '93', block: 'Блок Б', name: 'Образец третий' },
    { code: '94', block: 'Блок Б', name: 'Образец четвёртый' },
  ],
  metrics: [
    { code: 'm_one', name: 'Метрика один', in_geo_score: true },
    { code: 'm_two', name: 'Метрика два', in_geo_score: true },
    { code: 'm_three', name: 'Метрика три', in_geo_score: false },
  ],
  answers: [
    { code: 'a_one', name: 'Выдача один' },
    { code: 'a_two', name: 'Выдача два' },
  ],
};

export const CATALOG_EMPTY: Catalog = { ...CATALOG_K, revision: null, checks: [] };

export const ITEMS_N: SetItem[] = [
  {
    id: 1,
    name: 'Все проверки',
    kind: 'all_checks',
    status: 'active',
    active: { version_id: 1, number: 1 },
    draft: null,
  },
  {
    id: 2,
    name: 'альфа',
    kind: 'custom',
    status: 'active',
    active: { version_id: 11, number: 1 },
    draft: { version_id: 12, number: 2, saves: 3 },
  },
  {
    id: 3,
    name: 'Бета',
    kind: 'custom',
    status: 'draft',
    active: null,
    draft: { version_id: 21, number: 1, saves: 0 },
  },
  { id: 4, name: 'Гамма', kind: 'custom', status: 'archived', active: null, draft: null },
];

export const ALL_CHECKS: SetCard = {
  id: 1,
  name: 'Все проверки',
  description: '',
  kind: 'all_checks',
  versions: [
    {
      version_id: 1,
      number: 1,
      status: 'active',
      saves: 0,
      platform_models: 'base',
      codes: ['91', '92', '93', '94', 'a_one', 'a_two', 'm_one', 'm_three', 'm_two'],
      published_at: '2026-12-01T09:00:00Z',
      archived_at: null,
    },
  ],
};

export const ALPHA: SetCard = {
  id: 2,
  name: 'альфа',
  description: 'Короткий набор для первого знакомства',
  kind: 'custom',
  versions: [
    {
      version_id: 11,
      number: 1,
      status: 'active',
      saves: 2,
      platform_models: 'lite',
      codes: ['91', '92', 'm_one'],
      published_at: '2026-12-02T10:00:00Z',
      archived_at: null,
    },
    {
      version_id: 12,
      number: 2,
      status: 'draft',
      saves: 3,
      platform_models: 'base',
      codes: ['91', '93', 'm_one', 'm_two', 'm_three', 'zz_old'],
      published_at: null,
      archived_at: null,
    },
  ],
};

export const BETA: SetCard = {
  id: 3,
  name: 'Бета',
  description: '',
  kind: 'custom',
  versions: [
    {
      version_id: 21,
      number: 1,
      status: 'draft',
      saves: 0,
      platform_models: 'base',
      codes: ['94', 'a_one'],
      published_at: null,
      archived_at: null,
    },
  ],
};

export const GAMMA: SetCard = {
  id: 4,
  name: 'Гамма',
  description: 'Старый набор',
  kind: 'custom',
  versions: [
    {
      version_id: 31,
      number: 2,
      status: 'archived',
      saves: 1,
      platform_models: 'lite',
      codes: ['92', 'a_two'],
      published_at: '2026-12-03T08:00:00Z',
      archived_at: '2026-12-05T08:00:00Z',
    },
  ],
};

/** Пути договора — литералами: порчу пути тест видит промахом. */
export const CATALOG_PATH = '/api/sets/catalog';
export const listPath = (offset = 0): string => `/api/sets?limit=50&offset=${offset}`;
export const setPath = (id: number): string => `/api/sets/${id}`;

/** Только «Все проверки» — своих наборов нет. */
export const ONLY_ALL: SetPage = { items: [ITEMS_N[0] as SetItem], total: 1 };

/** Набор списка с номером, именем и состоянием — без черновика рядом с активной версией. */
export const setItem = (id: number, name: string, status: SetItem['status']): SetItem => ({
  id,
  name,
  kind: id === 1 ? 'all_checks' : 'custom',
  status,
  active: status === 'active' ? { version_id: id * 10, number: 1 } : null,
  draft: status === 'draft' ? { version_id: id * 10, number: 1, saves: 0 } : null,
});

/** `Н` спеки отборов (Ч3.12г): активные № 1 и № 4, № 9 — в архиве, № 12 — только черновик. */
export const ITEMS_CHOICE: readonly SetItem[] = [
  setItem(1, 'Все проверки', 'active'),
  setItem(4, 'Набор А', 'active'),
  setItem(9, 'Набор Б', 'archived'),
  setItem(12, 'Набор В', 'draft'),
];

/** Ответ на первую страницу списка — его читают раздел наборов и отбор «Набор» у «Аудитов». */
export function answerSetList(page: SetPage = ONLY_ALL): void {
  answer('GET', listPath(), json(200, page));
}

/** Ответы раздела наборов: каталог и первая страница списка. */
export function answerSets(page: SetPage = ONLY_ALL, catalog: Catalog = CATALOG_K): void {
  answer('GET', CATALOG_PATH, json(200, catalog));
  answerSetList(page);
}
