// Образцы формы создания аудита (Ч3.11б): ответ `form` Руководителя `F` и Юзера `F_u`, карточка
// № 31 ответа 201 и отказы создания по договору Ч3.9 — с полями `reasons` и `audit`. «Сейчас» —
// `NOW_FORM`, пояс — UTC (спека, «Acceptance examples»).
import type { AuditForm } from '../api/auditForm';
import type { AuditCard } from '../api/audits';

import { CARDS } from './audits';
import { answer, json, type Reply } from './server';

export const NOW_FORM = '2026-12-11T10:00:00Z';
export const FORM_PATH = '/api/audit-form';
export const CREATE_PATH = '/api/audits';

/** Пределы — копия ответа A1400 при первом наборе образцов параметров сервера. */
export const LIMITS = {
  page_limits: [263, 389, 911],
  page_limit: 389,
  priority_pages: 6,
  page_length: 2048,
  queries: { most: 100, longest: 500 },
  competitors: { most: 8, longest: 200 },
};

/** `F` — `form` Руководителя: наборы № 4 и № 9, три пары, право на параметры обхода. */
export const F: AuditForm = {
  sets: [
    { id: 4, name: 'Набор А', description: 'Сайт целиком', version: 3 },
    { id: 9, name: 'Набор Б', description: '', version: 1 },
  ],
  locales: [
    { country: 'DE', language: 'de' },
    { country: 'UA', language: 'uk' },
    { country: 'GB', language: 'en' },
  ],
  limits: LIMITS,
  crawl: true,
};

/** `F_u` — то же у Юзера: без права на параметры обхода. */
export const F_u: AuditForm = { ...F, crawl: false };

/** Карточка № 31 — ответ 201 на создание. */
export const C31: AuditCard = { ...CARDS.queued, id: 31, domain: 'site.example.test' };

/** Путь прогноза (Ч3.11г) — литералом договора Ч3.7. */
export const forecastAt = (mode: 'urgent' | 'economy', limit: number): string =>
  `/api/forecast?mode=${mode}&page_limit=${String(limit)}`;

/** Прогноз образцов: дата и длительность. */
export const P1 = { ready_at: '2026-12-11T18:30:00Z', forecast: 1200 };

/** Один ответ на прогноз обоих режимов при каждом пределе `LIMITS`. */
export function answerForecast(reply: Reply = json(200, P1)): void {
  for (const limit of LIMITS.page_limits) {
    answer('GET', forecastAt('urgent', limit), reply);
    answer('GET', forecastAt('economy', limit), reply);
  }
}

/** Ответ на чтение формы; прогноз под режимом — образцом `P1`. */
export function answerForm(form: unknown = F): void {
  answer('GET', FORM_PATH, json(200, form));
  answerForecast();
}

/** Отказ сервиса по договору: `detail`, `kind`, `retry` и поля сверх общих. */
export const refusal =
  (
    status: number,
    kind: string,
    extra: Record<string, unknown> = {},
    headers: Record<string, string> = {},
  ): Reply =>
  () =>
    json(status, { detail: `Отказ ${kind}`, kind, retry: false, ...extra }, headers)();

/** 400 `audit-refused` с причинами по порядку полей. */
export const refusedWith = (reasons: readonly { field: string | null; text: string }[]): Reply =>
  refusal(400, 'audit-refused', { detail: 'Аудит не создан — поправьте поля', reasons });
