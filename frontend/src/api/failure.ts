// Чтение экрана и его сбой (`UI_RULES.md`, «Отказы на экране»): что сказать и когда повторить. Шаг
// записи и его отказ (A1656–A1658): какой это отказ, что сказать и предложить, через сколько можно
// снова; один запрос шага в пути. Вид — по `kind` отказа договора Ч2.3, текст —
// сервера как есть, причины `rejected` — списком; срок — из `Retry-After` отказа с повтором.
import { useCallback, useEffect, useRef, useState } from 'react';

import { words } from '../words';

import { ApiError } from './client';

type FailureKind = 'conflict' | 'rejected' | 'limit' | 'busy' | 'unavailable' | 'gone' | 'other';

export interface Failure {
  kind: FailureKind;
  text: string;
  reasons: readonly string[];
  retryAfter: number | null;
}

/** Виды отказов договора — словарём без прототипа: чужой `kind` вроде `constructor` — «прочее». */
const KINDS: ReadonlyMap<string, FailureKind> = new Map<string, FailureKind>([
  ['conflict', 'conflict'],
  ['rejected', 'rejected'],
  ['too-many-changes', 'limit'],
  ['busy', 'busy'],
  ['unavailable', 'unavailable'],
  ['not-found', 'gone'],
]);

/** Сбой запроса записи — отказ экрана; не ошибка клиента — текстом ошибки, вид «прочее». */
export function failureOf(error: unknown): Failure {
  if (!(error instanceof ApiError)) {
    const text = error instanceof Error ? error.message : String(error);
    return { kind: 'other', text, reasons: [], retryAfter: null };
  }
  const kind = KINDS.get(error.serverKind ?? '') ?? 'other';
  const reasons = error.reasons.map(({ text }) => text);
  return { kind, text: error.message, reasons, retryAfter: error.retryAfter };
}

/**
 * Текст сбоя чтения, что на экране. Пока едет повтор, библиотека у запроса без данных стирает
 * ошибку на каждой попытке, а на экране остаётся прежний ответ (`UI_RULES.md`, «Отказы на экране»):
 * его помнит экран.
 */
export function useLastFailure(failure: string | null): string | null {
  const [said, setSaid] = useState<string | null>(null);
  const shown = failure ?? said;
  if (shown !== said) setSaid(shown);
  return shown;
}

/** Строки отказа на экране: сбой фиксации — словами экрана, прочее — текстом сервера как есть;
 *  «уже изменено» — ещё «Правки не сохранены» (A1656, A1657). */
export function linesOf(failure: Failure): string[] {
  if (failure.kind === 'unavailable') return [words.write.mayHavePassed];
  return failure.kind === 'conflict' ? [failure.text, words.write.notSaved] : [failure.text];
}

/** Что предложить: «уже изменено» и сбой фиксации — перечитать, «занято» — тот же шаг ещё раз;
 *  прочее — ничего. */
export function remedyOf(failure: Failure): 'refresh' | 'retry' | null {
  if (failure.kind === 'conflict' || failure.kind === 'unavailable') return 'refresh';
  return failure.kind === 'busy' ? 'retry' : null;
}

/** Минуты до повтора — вверх: «через 1 мин» и при 20 секундах. */
export const minutesOf = (seconds: number): number => Math.ceil(seconds / 60);

/**
 * Секунды до отметки часов `until` (мс) — обратный счёт срока повтора, как у формы входа: тик раз в
 * секунду лишь перечитывает часы, и фоновая вкладка после возврата видит верный остаток; один
 * `setInterval` на весь срок (цепочку `setTimeout` из эффекта под одним `act` React откладывает).
 * `since` — отметка отказа: часы экрана не старше неё, и первый счёт — полный срок. Срока нет или
 * он вышел — 0.
 */
export function useLeft(until: number | null, since: number): number {
  const [now, setNow] = useState(Date.now);
  const seen = Math.max(now, since);
  const over = until === null || seen >= until;
  useEffect(() => {
    if (over) return undefined;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [over]);
  return until === null || over ? 0 : Math.ceil((until - seen) / 1000);
}

/** Сколько секунд ждать срока отказа и держит ли счёт кнопки шагов: держит у предела правок и у
 *  «занято» (A1657). */
export function useWaiting(refused: Refused | null): { left: number; blocked: boolean } {
  const left = useLeft(refused?.until ?? null, refused?.at ?? 0);
  const kind = refused?.failure.kind;
  return { left, blocked: left > 0 && (kind === 'limit' || kind === 'busy') };
}

/** Запрос чтения в том виде, что нужен строкам сбоя. */
interface Read {
  data: unknown;
  error: Error | null;
  dataUpdatedAt: number;
  errorUpdatedAt: number;
  isFetching: boolean;
  refetch: (options: { cancelRefetch: boolean }) => Promise<unknown>;
}

export interface Reading {
  /** Текст сбоя до данных — прежний, пока едет повтор. */
  failure: string | null;
  /** Сбой перечитывания при показанных данных: его текст и время прежнего ответа; удача снимает. */
  stale: { text: string; at: number } | null;
  /** Срок `Retry-After` сбоя не вышел: повтор не нажимается. */
  waiting: boolean;
  loading: boolean;
  onRetry: () => void;
}

/** Чтение экрана: что сказать о сбое, с данными и без них, и повтор — один запрос, не раньше срока. */
export function useReading(query: Read): Reading {
  const { data, error, errorUpdatedAt } = query;
  const failure = useLastFailure(error?.message ?? null);
  const seconds = error instanceof ApiError ? error.retryAfter : null;
  const until = seconds === null ? null : errorUpdatedAt + seconds * 1000;
  const waiting = useLeft(until, errorUpdatedAt) > 0;
  const stale =
    data === undefined || error === null ? null : { text: error.message, at: query.dataUpdatedAt };
  return {
    failure,
    stale,
    waiting,
    loading: query.isFetching,
    onRetry: () => void query.refetch({ cancelRefetch: false }),
  };
}

/** Отказ шага, его отметка часов и конец срока повтора (мс); срока нет — `null`. */
export interface Refused {
  failure: Failure;
  at: number;
  until: number | null;
}

/** Отказ шага — сейчас: срок повтора — от этой отметки часов. */
function refusedNow(error: unknown): Refused {
  const failure = failureOf(error);
  const at = Date.now();
  const until = failure.retryAfter === null ? null : at + failure.retryAfter * 1000;
  return { failure, at, until };
}

/** Работа шага: запрос и что сделать после удачи. */
type Work = () => Promise<void>;

export interface Write {
  /** Шаг; пока прежний в пути — не уходит. */
  run: (work: Work) => void;
  /** Тот же шаг ещё раз. */
  retry: () => void;
  /** Снять отказ с экрана. */
  dismiss: () => void;
  pending: boolean;
  refused: Refused | null;
}

/**
 * Шаги записи экрана (A1658): пока шаг в пути, второй не уходит — флаг ставится до запроса и
 * снимается по его концу: два нажатия в одном такте `pending` ещё не видят, `pending` — только вид
 * кнопки. Удача — отказ снят; сбой — отказ со сроком повтора; «Повторить» — тот же шаг с тем же
 * телом.
 */
export function useWrite(): Write {
  const sending = useRef(false);
  const last = useRef<Work | null>(null);
  const [pending, setPending] = useState(false);
  const [refused, setRefused] = useState<Refused | null>(null);
  const run = useCallback((work: Work): void => {
    if (sending.current) return;
    sending.current = true;
    last.current = work;
    setPending(true);
    void work()
      .then(
        () => setRefused(null),
        (error: unknown) => setRefused(refusedNow(error)),
      )
      .finally(() => {
        sending.current = false;
        setPending(false);
      });
  }, []);
  const retry = useCallback(() => {
    if (last.current !== null) run(last.current);
  }, [run]);
  const dismiss = useCallback(() => setRefused(null), []);
  return { run, retry, dismiss, pending, refused };
}
