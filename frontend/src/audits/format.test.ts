// A809: время — «ДД.ММ, ЧЧ:ММ» в поясе браузера, год — если не текущий; нет значения — прочерк.
// Пояс тестов — `UTC` (`test.env` в `vite.config.ts`); пример с другим поясом меняет
// `process.env.TZ` на время теста.
import { afterEach, describe, expect, it } from 'vitest';

import { NOW } from '../test/audits';

import { formatMoment } from './format';

const now = new Date(NOW);

describe('A809: время в поясе браузера', () => {
  afterEach(() => {
    process.env.TZ = 'UTC';
  });

  it('A809: пояс `UTC` — день, месяц и время, без года', () => {
    expect(formatMoment('2026-12-10T16:20:05Z', now)).toBe('10.12, 16:20');
  });

  it('A809: прошлый год — с годом', () => {
    expect(formatMoment('2025-11-03T08:07:00Z', now)).toBe('03.11.2025, 08:07');
  });

  it('A809: значения нет — прочерк', () => {
    expect(formatMoment(null, now)).toBe('—');
  });

  it('A809: пояс Asia/Tokyo — день, время и год по поясу браузера', () => {
    process.env.TZ = 'Asia/Tokyo';
    const newYear = new Date('2027-01-01T00:00:00Z');
    expect(formatMoment('2026-12-31T16:30:00Z', newYear)).toBe('01.01, 01:30');
  });
});
