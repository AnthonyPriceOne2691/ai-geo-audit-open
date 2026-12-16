// @vitest-environment node
// Отборы экрана «Аудиты» чистыми функциями (Ч3.12г1): что выбрано, какие статусы у вида, порядок
// статусов в запросе и строки списка «Набор». Экран с ними — `Filters.test.tsx`.
import { describe, expect, it } from 'vitest';

import { ITEMS_CHOICE, setItem } from '../test/sets';

import { isFiltered, modeOf, NO_FILTERS, setChoices, STATUSES_OF, withStatuses } from './choice';

describe('что выбрано', () => {
  it('ничего — не выбрано; каждый отбор сам по себе — выбран', () => {
    expect(isFiltered(NO_FILTERS)).toBe(false);
    expect(isFiltered({ ...NO_FILTERS, status: ['queued'] })).toBe(true);
    expect(isFiltered({ ...NO_FILTERS, mode: 'economy' })).toBe(true);
    expect(isFiltered({ ...NO_FILTERS, set: 4 })).toBe(true);
  });

  it('режим — только из договора; пустое и чужое — «все»', () => {
    expect(['urgent', 'economy', '', 'fast'].map(modeOf)).toEqual([
      'urgent',
      'economy',
      null,
      null,
    ]);
  });
});

describe('статусы вида', () => {
  it('у «Текущих» — пять, у «Завершённых» — два', () => {
    expect(STATUSES_OF).toEqual({
      current: ['running', 'queued', 'paused', 'review', 'failed'],
      finished: ['done', 'cancelled'],
    });
  });

  it('порядок — вида, а не нажатий: тот же выбор — тот же запрос; чужого статуса нет', () => {
    const chosen = { status: [], mode: 'urgent', set: 4 } as const;
    expect(withStatuses('current', chosen, ['paused', 'queued', 'done'])).toEqual({
      status: ['queued', 'paused'],
      mode: 'urgent',
      set: 4,
    });
    expect(withStatuses('finished', chosen, ['cancelled', 'done']).status).toEqual([
      'done',
      'cancelled',
    ]);
  });
});

describe('строки списка «Набор»', () => {
  it('«Все наборы», затем наборы в порядке сервера; архив — с пометкой; черновика нет', () => {
    expect(setChoices(ITEMS_CHOICE)).toEqual([
      { value: '', label: 'Все наборы' },
      { value: '1', label: 'Все проверки' },
      { value: '4', label: 'Набор А' },
      { value: '9', label: 'Набор Б — в архиве' },
    ]);
    const mixed = [setItem(7, 'Я', 'active'), setItem(3, 'А', 'archived')];
    expect(setChoices(mixed).map(({ value }) => value)).toEqual(['', '7', '3']);
  });

  it('списка ещё нет — только «Все наборы»', () => {
    expect(setChoices(undefined)).toEqual([{ value: '', label: 'Все наборы' }]);
  });
});
