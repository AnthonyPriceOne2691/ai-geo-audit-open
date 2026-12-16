// A809: время — «ДД.ММ, ЧЧ:ММ» в поясе браузера, год — если не текущий; нет значения — прочерк.
// A815: длительность завершённых — вниз до минуты; A808: «ЧЧ:ММ» последнего обновления.
// «Готов к» — одной функцией у таблицы и карточки (Ч3.12б2, A820).
// Пояс тестов — `UTC` (`test.env` в `vite.config.ts`); пример с другим поясом меняет
// `process.env.TZ` на время теста.
import { afterEach, describe, expect, it } from 'vitest';

import { NOW } from '../test/audits';

import {
  formatClock,
  formatDeviation,
  formatDuration,
  formatMoment,
  formatPage,
  formatReady,
} from './format';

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

describe('A815: длительность завершённых', () => {
  it.each([
    [8100, '2 ч 15 мин'],
    [2700, '45 мин'],
    [30, 'меньше минуты'],
    [3600, '1 ч'],
    [5430, '1 ч 30 мин'],
    [null, '—'],
  ] as const)('A815: %s с — «%s»', (seconds, shown) => {
    expect(formatDuration(seconds)).toBe(shown);
  });
});

// Края минуты и часа строка примера A815 не называет — тесты без номера (L225).
describe('Длительность на краях минуты и часа', () => {
  it.each([
    [0, 'меньше минуты'],
    [59, 'меньше минуты'],
    [60, '1 мин'],
    [3599, '59 мин'],
    [3600, '1 ч'],
    [3659, '1 ч'],
    [3660, '1 ч 1 мин'],
  ] as const)('%s с — «%s»', (seconds, shown) => {
    expect(formatDuration(seconds)).toBe(shown);
  });
});

describe('A808: время последнего обновления', () => {
  afterEach(() => {
    process.env.TZ = 'UTC';
  });

  it('A808: «ЧЧ:ММ» в поясе браузера — 16:20', () => {
    expect(formatClock(now.getTime())).toBe('16:20');
  });

  it('пояс Asia/Tokyo — часы по поясу браузера', () => {
    process.env.TZ = 'Asia/Tokyo';
    expect(formatClock(now.getTime())).toBe('01:20');
  });
});

describe('A820: «Готов к»', () => {
  it('A820: прогноз впереди — «10.12, 18:00»; прошёл — «10.12, 16:00 — задерживается»', () => {
    expect(formatReady('2026-12-10T18:00:00Z', now)).toBe('10.12, 18:00');
    expect(formatReady('2026-12-10T16:00:00Z', now)).toBe('10.12, 16:00 — задерживается');
  });

  it('прогноза нет — прочерк; прогноз ровно «сейчас» — без «задерживается»', () => {
    expect(formatReady(null, now)).toBe('—');
    expect(formatReady(NOW, now)).toBe('10.12, 16:20');
  });
});

// Отклонение — (факт ÷ прогноз − 1) × 100 к ближайшему целому со знаком; половина — от нуля с
// обеих сторон. Края строка A820 не называет — тесты без номера (L225, L269).
describe('Отклонение длительности — края', () => {
  it.each([
    [7500, 7200, '+4 %'],
    [7200, 7200, '0 %'],
    [6900, 7200, '−4 %'],
    [7236, 7200, '+1 %'],
    [7164, 7200, '−1 %'],
  ] as const)('факт %s с, прогноз %s с — «%s»', (fact, forecast, shown) => {
    expect(formatDeviation(fact, forecast)).toBe(shown);
  });

  it('прогноз 0 или `null`, факт `null` — отклонения нет', () => {
    const none = [
      formatDeviation(7200, 0),
      formatDeviation(7200, null),
      formatDeviation(null, 7200),
    ];
    expect(none).toEqual([null, null, null]);
  });
});

// Приоритетная страница карточки — домен и раскодированный путь (A818, A854). Управляющие знаки и
// знаки направления текста остаются кодами процента: переворот строки не прячет хвост адреса.
describe('Приоритетная страница — путь для показа', () => {
  const DOMAIN = 'n21.example.test';

  it('путь раскодирован в текст', () => {
    expect(formatPage(DOMAIN, '/%D1%86%D0%B5%D0%BD%D0%B0?from=main')).toBe(
      'n21.example.test/цена?from=main',
    );
  });

  it.each([
    ['переворот строки', '/a%E2%80%AEb', '/a%E2%80%AEb'],
    ['метка направления', '/a%E2%80%8Fb', '/a%E2%80%8Fb'],
    ['изоляция направления', '/a%E2%81%A6b', '/a%E2%81%A6b'],
    ['перевод строки', '/a%0Ab', '/a%0Ab'],
    ['знак удаления', '/a%7Fb', '/a%7Fb'],
  ])('%s — кодом процента', (_, path, shown) => {
    expect(formatPage(DOMAIN, path)).toBe(`${DOMAIN}${shown}`);
  });

  it('не раскодировался — как пришёл, но знак направления в нём — кодом процента', () => {
    expect(formatPage(DOMAIN, '/%E0%A4%A\u202Eb')).toBe(`${DOMAIN}/%E0%A4%A%E2%80%AEb`);
  });
});
