// Запуск аудита с формы (Ч3.11б): запрос создания с ключом, исход по договору Ч3.9 и повтор тем
// же ключом и телом. Ответ, пришедший к другому пропуску, экран не трогает: ни кэша, ни перехода,
// ни строк. Причины отказа — по местам формы: `country` и `language` — у пары, `page_limit` и
// `ignore_robots` — у параметров обхода, незнакомое имя и `null` — над кнопками.
import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState } from 'react';

import type { AuditCard } from '../api/audits';
import { createAudit } from '../api/auditForm';
import { ApiError, type Reason } from '../api/client';
import { loginOf, readPass } from '../api/pass';

import {
  clearDraft,
  lastUnsure,
  launch,
  noteUnsure,
  type Pending,
  remembered,
  settle,
  type Unsure,
} from './draft';
import { settled } from './form';

/** Место причины на форме. */
export type Slot =
  | 'domain'
  | 'priority_pages'
  | 'queries'
  | 'competitors'
  | 'pair'
  | 'mode'
  | 'crawl'
  | 'sc_sitemap_submitted'
  | 'sc_video_indexed'
  | 'logs_ai_bots'
  | 'set';

const SLOTS: ReadonlyMap<string, Slot> = new Map<string, Slot>([
  ['domain', 'domain'],
  ['priority_pages', 'priority_pages'],
  ['queries', 'queries'],
  ['competitors', 'competitors'],
  ['language', 'pair'],
  ['country', 'pair'],
  ['mode', 'mode'],
  ['page_limit', 'crawl'],
  ['ignore_robots', 'crawl'],
  ['sc_sitemap_submitted', 'sc_sitemap_submitted'],
  ['sc_video_indexed', 'sc_video_indexed'],
  ['logs_ai_bots', 'logs_ai_bots'],
  ['set_id', 'set'],
]);

/** Причины по местам: у полей, над кнопками; первое место с причиной — для фокуса. */
export interface Placed {
  readonly at: Readonly<Partial<Record<Slot, readonly string[]>>>;
  readonly rest: readonly string[];
  readonly first: Slot | null;
}

export function place(reasons: readonly Reason[]): Placed {
  const at: Partial<Record<Slot, string[]>> = {};
  const rest: string[] = [];
  let first: Slot | null = null;
  for (const { field, text } of reasons) {
    const slot = field === null ? undefined : SLOTS.get(field);
    if (slot === undefined) {
      rest.push(text);
      continue;
    }
    (at[slot] ??= []).push(text);
    first ??= slot;
  }
  return { at, rest, first };
}

/**
 * Исход запуска: `refused` — 400 `audit-refused` с причинами; `same` — 409 `same-audit` с номером
 * для ссылки; `unsure` — повтор тем же ключом не раньше `until`, `unknown` — неизвестно, создан
 * ли аудит (у `too-many-launches` известно: не создан); `said` — прочий известный исход.
 */
export type Outcome =
  | { readonly kind: 'idle' }
  | { readonly kind: 'refused'; readonly text: string; readonly reasons: Placed }
  | { readonly kind: 'same'; readonly text: string; readonly id: number | null }
  | {
      readonly kind: 'unsure';
      readonly text: string;
      readonly unknown: boolean;
      readonly until: number;
    }
  | { readonly kind: 'said'; readonly text: string };

const IDLE: Outcome = { kind: 'idle' };
/** Ушли с формы, пока запрос был в пути: исход неизвестен, слов и срока нет. */
const LEFT: Unsure = { text: '', unknown: true, until: 0 };

export function outcomeOf(error: ApiError, now: number): Outcome {
  const text = error.message;
  if (!settled(error)) {
    const until = error.retryAfter === null ? 0 : now + error.retryAfter * 1000;
    return { kind: 'unsure', text, unknown: error.serverKind !== 'too-many-launches', until };
  }
  if (error.serverKind === 'audit-refused') {
    return { kind: 'refused', text, reasons: place(error.reasons) };
  }
  if (error.serverKind === 'same-audit') return { kind: 'same', text, id: error.auditId };
  return { kind: 'said', text };
}

/** Ключ кэша карточки Ч3.12 (`AuditPage`): после 201 карточка открывается из него. */
const cardKey = (id: number): readonly unknown[] => ['audit', id];

/**
 * Запуск и повтор. `start` — новый ключ на каждое нажатие; `retry` — запомненный запрос тем же
 * ключом и телом; двойное нажатие, пока запрос в пути, второго не шлёт. Форма снята — запрос в пути
 * отменён: ответ снятой форме не нужен, а поздний отказ прежней учётки иначе дошёл бы до ворот
 * сеанса; запомненное остаётся — при возврате «Повторить запрос» тем же ключом, со словами и сроком
 * ответа, если он пришёл до ухода.
 */
export function useLaunch(onCreated: (card: AuditCard) => void) {
  const client = useQueryClient();
  const [outcome, setOutcome] = useState<Outcome>(() =>
    remembered() === null ? IDLE : { kind: 'unsure', ...(lastUnsure() ?? LEFT) },
  );
  const [sending, setSending] = useState(false);
  // Запрос в пути — и до новой отрисовки: второе нажатие в том же такте второго запроса не шлёт.
  const flight = useRef<AbortController | null>(null);
  useEffect(() => () => flight.current?.abort(), []);
  const send = useCallback(
    async (sent: Pending) => {
      // Вход, а не токен: продление посреди запроса токен меняет, а ответ — этому же человеку.
      const login = loginOf(readPass());
      const controller = new AbortController();
      flight.current = controller;
      noteUnsure(sent, null);
      setSending(true);
      try {
        const card = await createAudit(sent.body, sent.key, controller.signal);
        if (loginOf(readPass()) !== login) return;
        clearDraft();
        client.setQueryData(cardKey(card.id), card);
        setOutcome(IDLE);
        onCreated(card);
      } catch (error) {
        if (controller.signal.aborted || loginOf(readPass()) !== login) return;
        if (!(error instanceof ApiError)) throw error;
        const next = outcomeOf(error, Date.now());
        if (next.kind === 'unsure') noteUnsure(sent, next);
        else settle(sent);
        setOutcome(next);
      } finally {
        flight.current = null;
        setSending(false);
      }
    },
    [client, onCreated],
  );
  const start = (body: string): void => {
    if (flight.current !== null) return;
    setOutcome(IDLE);
    void send(launch(body));
  };
  const retry = (): void => {
    const sent = remembered();
    if (sent !== null && flight.current === null) void send(sent);
  };
  const reset = (): void => setOutcome(IDLE);
  return { outcome, sending, start, retry, reset };
}
