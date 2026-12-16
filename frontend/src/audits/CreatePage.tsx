// Форма создания аудита (Ч3.11б; A1406–A1419): чтение `form`, поля по `KEYS`, запуск с ключом
// запроса, отказы у полей и над кнопками, «Повторить запрос» тем же ключом и телом не раньше
// `Retry-After`, черновик в памяти вкладки. Сбой чтения — как у таблицы (`states.tsx`). Форма
// открывается состоянием экрана «Аудиты»: 201 — `onCreated(card)`, «Открыть аудит № N» —
// `onOpen(id)`, «К аудитам» — `onBack`; адрес `/audits/new` — с рамой адресов.
import { Button, Card, Container, Group, Stack, Text, Title } from '@mantine/core';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useId, useMemo, useState } from 'react';

import type { AuditCard } from '../api/audits';
import { type AuditForm, FORM_KEY, getAuditForm } from '../api/auditForm';
import { onSession } from '../api/client';
import { useLeft } from '../api/failure';
import { readPass } from '../api/pass';
import { cssVar } from '../theme/tokens';
import { words } from '../words';

import { Fields, type Ids } from './CreateFields';
import { claimDraft, clearDraft, readDraft, remembered, writeDraft } from './draft';
import { body, EMPTY_DRAFT, type Draft, rewrite } from './form';
import { type Outcome, type Slot, useLaunch } from './launch';
import { Blank, Failure, Stale, useReading } from './states';

const TITLE_ID = 'create-title';
const said = words.create;
const NOTHING: readonly string[] = [];

const SLOTS: readonly Slot[] = [
  'domain',
  'priority_pages',
  'queries',
  'competitors',
  'pair',
  'mode',
  'crawl',
  'sc_sitemap_submitted',
  'sc_video_indexed',
  'logs_ai_bots',
  'set',
];

/**
 * Черновик стирается сигналами сеанса, пока экран «Аудиты» на месте: очистка кэша ворот — выход,
 * потеря пропуска, вход другой учёткой — стирает черновик, введённый под другим пропуском
 * (`claimDraft`); «сменить пароль» — всегда.
 */
export function useDraftReset(): void {
  const client = useQueryClient();
  useEffect(
    () =>
      client.getQueryCache().subscribe((event) => {
        if (event.type === 'removed' && event.query.queryKey[0] === 'me') {
          claimDraft(readPass()?.token ?? null);
        }
      }),
    [client],
  );
  useEffect(
    () =>
      onSession((event) => {
        if (event === 'change-password') clearDraft();
      }),
    [],
  );
}

/** Строки исхода в `role="status"` над кнопками. */
function statusLines(outcome: Outcome): readonly string[] {
  switch (outcome.kind) {
    case 'idle':
      return NOTHING;
    case 'unsure':
      return [...(outcome.unknown ? [said.unknown] : []), outcome.text].filter(
        (line) => line !== '',
      );
    default:
      return [outcome.text];
  }
}

/** Строки пустой формы: наборов нет, пар нет, пары не читаются. */
function emptyLines(form: AuditForm): readonly string[] {
  const lines: string[] = [];
  if (form.sets.length === 0) lines.push(said.noSets);
  if (form.locales === null) lines.push(said.badLocales);
  else if (form.locales.length === 0) lines.push(said.noLocales);
  return lines;
}

/** Фокус на место с причиной: поле ввода или первое положение группы. */
function focusOn(id: string): void {
  const element = document.getElementById(id);
  const target =
    element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement
      ? element
      : element?.querySelector('input');
  target?.focus();
}

/** Поля со строками переписаны без пустых строк: номер в причине — номер строки поля. */
const rewritten = (draft: Draft): Draft => ({
  ...draft,
  priority_pages: rewrite(draft.priority_pages),
  queries: rewrite(draft.queries),
  competitors: rewrite(draft.competitors),
});

interface Callbacks {
  onCreated: (card: AuditCard) => void;
  onOpen: (id: number) => void;
}

/** Исход над кнопками: строки, причины без поля, ссылка на тот же аудит. */
function Said({ outcome, onOpen }: { outcome: Outcome; onOpen: (id: number) => void }) {
  const rest = outcome.kind === 'refused' ? outcome.reasons.rest : NOTHING;
  const same = outcome.kind === 'same' ? outcome.id : null;
  return (
    <>
      <div role="status">
        {statusLines(outcome).map((line, index) => (
          <Text key={index}>{line}</Text>
        ))}
      </div>
      {rest.map((text, index) => (
        <Text key={index} fz="sm" style={{ color: cssVar('crit') }}>
          {text}
        </Text>
      ))}
      {same !== null && (
        <Group>
          <Button variant="default" onClick={() => onOpen(same)}>
            {said.openAudit(same)}
          </Button>
        </Group>
      )}
    </>
  );
}

interface ButtonsProps {
  sending: boolean;
  blocked: boolean;
  canRetry: boolean;
  waiting: boolean;
  onLaunch: () => void;
  onRetry: () => void;
  onClear: () => void;
}

/** «Запустить», «Повторить запрос» — пока исход неизвестен и запрос запомнен, «Очистить форму». */
function Buttons({
  sending,
  blocked,
  canRetry,
  waiting,
  onLaunch,
  onRetry,
  onClear,
}: ButtonsProps) {
  return (
    <Group>
      <Button variant="filled" loading={sending} disabled={blocked} onClick={onLaunch}>
        {said.launch}
      </Button>
      {canRetry && (
        <Button loading={sending} disabled={waiting} onClick={onRetry}>
          {words.audits.retry}
        </Button>
      )}
      <Button variant="default" onClick={onClear}>
        {said.clear}
      </Button>
    </Group>
  );
}

/** Форма по ответу `form`: черновик, запуск и исход. */
function Filled({
  form,
  refetch,
  onCreated,
  onOpen,
}: Callbacks & { form: AuditForm; refetch: () => void }) {
  const [draft, setDraft] = useState(() => {
    claimDraft(readPass()?.token ?? null);
    return readDraft();
  });
  const [noSet, setNoSet] = useState(false);
  const created = useCallback(
    (card: AuditCard) => {
      setDraft(EMPTY_DRAFT);
      onCreated(card);
    },
    [onCreated],
  );
  const { outcome, sending, start, retry, reset } = useLaunch(created);
  // Нужен лишь знак «срок не вышел»: отметку отказа (`since`) счёт не ждёт.
  const waiting = useLeft(outcome.kind === 'unsure' ? outcome.until : null, 0) > 0;
  const base = useId();
  const ids = useMemo(
    () => Object.fromEntries(SLOTS.map((slot) => [slot, `${base}${slot}`])) as Ids,
    [base],
  );
  const reasons = outcome.kind === 'refused' ? outcome.reasons : null;
  // Новый отказ: фокус — на первое место с причиной; причина у параметров обхода или у набора —
  // `form` перечитан: после чтения роль могла смениться, а набор — уйти в архив.
  useEffect(() => {
    if (reasons === null) return;
    if (reasons.first !== null) focusOn(ids[reasons.first]);
    if (reasons.at.crawl !== undefined || reasons.at.set !== undefined) refetch();
  }, [reasons, ids, refetch]);
  const change = (next: Draft): void => {
    writeDraft(next);
    setDraft(next);
  };
  // Набор черновика могли снять: выбран только тот, что есть в ответе. Номер в черновике остаётся —
  // вернётся набор, вернётся и выбор.
  const picked = form.sets.some((set) => set.id === draft.set_id);
  const onLaunch = (): void => {
    setNoSet(!picked);
    if (!picked) return;
    const clean = rewritten(draft);
    change(clean);
    start(JSON.stringify(body(clean, { crawl: form.crawl, page_limit: form.limits.page_limit })));
  };
  const onClear = (): void => {
    clearDraft();
    setDraft(EMPTY_DRAFT);
    setNoSet(false);
    reset();
  };
  const empty = emptyLines(form);
  return (
    <Stack mt="md" gap="md">
      <Fields
        form={form}
        draft={draft}
        onChange={change}
        reasons={reasons?.at ?? {}}
        noSet={noSet && !picked}
        ids={ids}
      />
      {empty.map((line) => (
        <Text key={line}>{line}</Text>
      ))}
      <Said outcome={outcome} onOpen={onOpen} />
      <Buttons
        sending={sending}
        blocked={empty.length > 0}
        canRetry={outcome.kind === 'unsure' && remembered() !== null}
        waiting={waiting}
        onLaunch={onLaunch}
        onRetry={retry}
        onClear={onClear}
      />
    </Stack>
  );
}

/** До ответа `form`: заготовка полей и недоступная «Запустить». */
function Placeholder() {
  return (
    <Stack mt="md" gap="xs">
      <Stack gap="xs" aria-hidden>
        {SLOTS.map((slot) => (
          <Blank key={slot} />
        ))}
      </Stack>
      <Group>
        <Button variant="filled" disabled>
          {said.launch}
        </Button>
      </Group>
    </Stack>
  );
}

/** Форма создания аудита; «К аудитам» — `onBack`. */
export function CreatePage({ onBack, onCreated, onOpen }: Callbacks & { onBack: () => void }) {
  const query = useQuery({
    queryKey: FORM_KEY,
    queryFn: ({ signal }) => getAuditForm({ signal }),
  });
  const { data, dataUpdatedAt, refetch: reread } = query;
  const { failure, stale, retry } = useReading(query, 'audit-form');
  const refetch = useCallback(() => void reread(), [reread]);
  let content = <Placeholder />;
  if (data) {
    content = <Filled form={data} refetch={refetch} onCreated={onCreated} onOpen={onOpen} />;
  } else if (failure !== null) {
    content = <Failure text={failure} {...retry} />;
  }
  return (
    <Container component="section" pt="xl" aria-labelledby={TITLE_ID}>
      <Card p="lg">
        <Group>
          <Button variant="default" onClick={onBack}>
            {words.audits.card.back}
          </Button>
        </Group>
        <Title order={2} mt="md" id={TITLE_ID}>
          {said.title}
        </Title>
        {data && stale !== null && <Stale text={stale} at={dataUpdatedAt} {...retry} />}
        {content}
      </Card>
    </Container>
  );
}
