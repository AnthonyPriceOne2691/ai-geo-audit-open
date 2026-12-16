// Форма создания аудита (Ч3.11а): `GET /api/audit-form` — наборы с активной версией, пары страны и
// языка, пределы полей и право на параметры обхода. Ответ не того вида — ошибка клиента словами.
// Создание (Ч3.9) — `POST /api/audits` с ключом запроса: карточка 201.
import { type AuditCard, isAuditCard } from './audits';
import { getJson, type GetOptions, postJson } from './client';
import { exactly, isCount, isFlag, isNumber, isText, listOf, orNull } from './shape';

/** Пара страны и языка — коды как пришли в `locales`: страна — прописные, язык — строчные. */
export interface Locale {
  readonly country: string;
  readonly language: string;
}

export interface FormSet {
  readonly id: number;
  readonly name: string;
  readonly description: string;
  readonly version: number;
}

/** Предел списка: сколько строк и какой длины строка. */
export interface ListLimit {
  readonly most: number;
  readonly longest: number;
}

export interface FormLimits {
  readonly page_limits: readonly number[];
  readonly page_limit: number;
  readonly priority_pages: number;
  readonly page_length: number;
  readonly queries: ListLimit;
  readonly competitors: ListLimit;
}

/** Ключ кэша формы: шаг раздела наборов перечитывает её вместе с наборами. */
export const FORM_KEY = ['audit-form'];

/** Ответ `form`; `locales` — `null`, если настройка пар не читается. */
export interface AuditForm {
  readonly sets: readonly FormSet[];
  readonly locales: readonly Locale[] | null;
  readonly limits: FormLimits;
  readonly crawl: boolean;
}

const isListLimit = exactly<ListLimit>({ most: isCount, longest: isCount });

/** Вид ответа `form`: ровно поля договора, каждое своего типа. */
export const isAuditForm = exactly<AuditForm>({
  sets: listOf(
    exactly<FormSet>({ id: isNumber, name: isText, description: isText, version: isNumber }),
  ),
  locales: orNull(listOf(exactly<Locale>({ country: isText, language: isText }))),
  limits: exactly<FormLimits>({
    page_limits: listOf(isCount),
    page_limit: isCount,
    priority_pages: isCount,
    page_length: isCount,
    queries: isListLimit,
    competitors: isListLimit,
  }),
  crawl: isFlag,
});

/** Форма создания: ответ сервиса нужного вида или ошибка клиента словами. */
export const getAuditForm = (options: GetOptions = {}): Promise<AuditForm> =>
  getJson('/api/audit-form', isAuditForm, options);

/**
 * Создание аудита (Ч3.9): тело — текст, запомненный формой, побайтно; ключ — `Idempotency-Key`.
 * Удача — только 201 с карточкой: 200 и чужое тело — «ответил не сервис». Сигнал — отмена
 * вызывающего: форма снята.
 */
export const createAudit = (body: string, key: string, signal?: AbortSignal): Promise<AuditCard> =>
  postJson('/api/audits', JSON.parse(body) as unknown, isAuditCard, {
    key,
    expect: 201,
    ...(signal === undefined ? {} : { signal }),
  });
