// Справочник Ф для тестов экрана справочника — выдуманный, по форме примеров договора Ч2.3:
// редакция 1 из файла, проверки 91–94; у 92 доля 7, важность «Важно» и порог max_seconds 4 с с
// пределами 0.5–90; у 91 область «сайт» и доли нет. Слова — словами слоя данных.
import type { CheckCard, CheckRow, Reference, Report } from '../api/reference';

import { sample } from './contract';
import { answer, json } from './server';

const WORDS_F = {
  importance: { critical: 'Критично', important: 'Важно', low: 'Низкий приоритет' },
  coverage: { full: 'проверяет', partial: 'частично', no_data: 'Нет данных' },
  scope: {
    site: 'сайт',
    pages: 'все страницы',
    sample: 'выборка',
    priority: 'приоритетные страницы',
  },
  unit: {
    s: 'с',
    ms: 'мс',
    mb: 'МБ',
    percent: '%',
    chars: 'знаков',
    clicks: 'кликов',
    count: 'шт.',
    number: '',
    months: 'мес.',
  },
};

const ROW_91: CheckRow = {
  code: '91',
  position: 1,
  block: 'Блок А',
  name: 'Образец первый',
  method: 'rules',
  coverage: 'full',
  importance: 'critical',
  scope: 'site',
  share_percent: null,
  params: [],
};

export const ROW_92: CheckRow = {
  code: '92',
  position: 2,
  block: 'Блок Б',
  name: 'Образец второй',
  method: 'external',
  coverage: 'partial',
  importance: 'important',
  scope: 'pages',
  share_percent: '7',
  params: [{ name: 'max_seconds', value: '4', unit: 's', min: '0.5', max: '90' }],
};

const ROW_93: CheckRow = {
  code: '93',
  position: 3,
  block: 'Блок Б',
  name: 'Образец третий',
  method: 'rules_model',
  coverage: 'full',
  importance: 'low',
  scope: 'sample',
  share_percent: '11.5',
  params: [{ name: 'max_megabytes', value: '2.75', unit: 'mb', min: '0.25', max: '40' }],
};

const ROW_94: CheckRow = {
  code: '94',
  position: 4,
  block: 'Блок В',
  name: 'Образец четвёртый',
  method: 'platforms',
  coverage: 'no_data',
  importance: 'important',
  scope: 'priority',
  share_percent: '6',
  params: [],
};

export const REFERENCE_F: Reference = {
  revision: {
    number: 1,
    source: 'file',
    created_at: '2026-12-01T09:00:00Z',
    source_date: '2026-11-30',
  },
  checks: [ROW_91, ROW_92, ROW_93, ROW_94],
  words: WORDS_F,
};

export const NOT_LOADED_F: Reference = { revision: null, checks: [], words: WORDS_F };

/** Путь справочника договора — литералом: порчу пути тест видит промахом. */
export const REFERENCE_PATH = '/api/reference';

/** Ответ справочника: тесты `App` со входом называют его — раздел справочника стоит в рамке (F30). */
export function answerReference(body: Reference = NOT_LOADED_F): void {
  answer('GET', REFERENCE_PATH, json(200, body));
}

export const CARD_92: CheckCard = {
  ...ROW_92,
  norm: 'Норма образца 92 — <b>как текст</b>',
  error: 'Ошибка образца 92',
  recommendation: 'Рекомендация образца 92',
};

/** Редакция 2 правкой: у 92 важность «Критично» и доля 8.25, прочее — как в редакции 1. */
export const REFERENCE_2: Reference = {
  revision: { number: 2, source: 'edit', created_at: '2026-12-14T12:00:00Z', source_date: null },
  checks: [ROW_91, { ...ROW_92, importance: 'critical', share_percent: '8.25' }, ROW_93, ROW_94],
  words: WORDS_F,
};

/** Отчёт «было — станет» этих двух правок: строки — сервиса, последняя — «редакция 1 → 2». */
export const REPORT_F: Report = {
  lines: ['92 · важность: Важно → Критично', '92 · доля: 7 → 8.25', 'редакция 1 → 2'],
  number: 2,
};

// Отказы записи — тела образцов файла договора; у `rejected` причин две: их порядок виден на экране.
const refusal = (id: string) => ({ detail: '', ...sample(id).body });
export const CONFLICT = refusal('conflict');
export const REJECTED = {
  ...refusal('rejected'),
  reasons: [
    { field: null, text: 'Причина образца первая' },
    { field: null, text: 'Причина образца вторая' },
  ],
};
export const TOO_MANY_CHANGES = refusal('too-many-changes');
export const PERMISSION = refusal('permission');
