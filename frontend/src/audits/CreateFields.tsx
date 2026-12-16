// Поля формы создания аудита (Ч3.11б): по порядку `KEYS`, затем набор. Поля со строками — со
// счётчиком «k из N» и, пустые, — с подписью, откуда возьмутся значения; пара страны и языка —
// одним выбором с именами браузера; режим и отметки — выбором положений, под режимом — когда какой
// брать и «Готов примерно к …» (Ч3.11г); параметры обхода — полями при `crawl`, иначе строкой. Причины сервера — у
// своих полей, связаны `aria-describedby`.
import { Select, SegmentedControl, Stack, Switch, Text, Textarea, TextInput } from '@mantine/core';
import type { ReactNode } from 'react';

import type { AuditForm, Locale } from '../api/auditForm';
import { cssVar } from '../theme/tokens';
import { words } from '../words';

import { useReadyLine } from './forecast';
import { type Bots, count, type Draft, type Mode, pairName } from './form';
import type { Placed, Slot } from './launch';

const said = words.create;
const { card } = words.audits;
const ORDER: ['label', 'input', 'description', 'error'] = [
  'label',
  'input',
  'description',
  'error',
];
const block = { display: 'block' } as const;

/** Места формы — `id` элементов: по ним фокус на первое поле с причиной. */
export type Ids = Readonly<Record<Slot, string>>;

export interface FieldsProps {
  form: AuditForm;
  draft: Draft;
  onChange: (next: Draft) => void;
  reasons: Placed['at'];
  noSet: boolean;
  ids: Ids;
}

/** Причины места строками; нет — `undefined`, и поле без ошибки. */
function reasonsOf(texts: readonly string[] | undefined): ReactNode {
  if (texts === undefined) return undefined;
  return texts.map((text, index) => (
    <span key={index} style={block}>
      {text}
    </span>
  ));
}

interface LinesProps {
  id: string;
  label: string;
  value: string;
  most: number;
  counter: (count: number, most: number) => string;
  empty?: string;
  reasons: readonly string[] | undefined;
  onChange: (value: string) => void;
}

/** Поле со строками: счётчик, сверх предела — словом и цветом `crit`; пустое — подпись. */
function Lines({ id, label, value, most, counter, empty, reasons, onChange }: LinesProps) {
  const counted = count(value, most);
  const line = counter(counted.count, counted.most);
  const description = (
    <>
      <span style={counted.over ? { ...block, color: cssVar('crit') } : block}>
        {counted.over ? said.over(line) : line}
      </span>
      {empty !== undefined && counted.count === 0 && <span style={block}>{empty}</span>}
    </>
  );
  return (
    <Textarea
      id={id}
      label={label}
      rows={3}
      value={value}
      onChange={(event) => onChange(event.currentTarget.value)}
      description={description}
      error={reasonsOf(reasons)}
      inputWrapperOrder={ORDER}
    />
  );
}

interface ChoiceProps {
  id: string;
  label: string;
  value: string;
  data: { value: string; label: string }[];
  reasons: readonly string[] | undefined;
  /** Подсказки к положениям — строками, видны всегда. */
  hints?: readonly string[];
  /** Строка под положениями; `null` — строки нет, место под неё остаётся. */
  note?: string | null;
  onChange: (value: string) => void;
}

/** Подпись положения переносится, положение сжимается: Mantine держит подпись одной строкой и не
 *  сжимает положение — на 375 третье положение «ИИ-ботов» уходило за край (проба A1411, снимок
 *  2026-12-14). */
const CHOICE_STYLES = { control: { minWidth: 0 }, label: { whiteSpace: 'normal' } } as const;

/** Место строки под положениями, пока строки нет: ответ прогноза форму не сдвигает. Знаком, а не
 *  высотой `1lh`: её нет в Safari до 16.4. */
const NO_NOTE = '\u00a0';

/** Выбор положения: подпись группы, положения, под ними подсказки, строка `note` и причины. */
function Choice({ id, label, value, data, reasons, hints = [], note, onChange }: ChoiceProps) {
  const reasonId = `${id}-reason`;
  const noteId = `${id}-note`;
  const hintIds = hints.map((_, index) => `${id}-hint-${index}`);
  const described = [
    ...hintIds,
    ...(note ? [noteId] : []),
    ...(reasons === undefined ? [] : [reasonId]),
  ];
  return (
    <div>
      <Text id={`${id}-label`} fz="sm" fw={500}>
        {label}
      </Text>
      <SegmentedControl
        id={id}
        aria-labelledby={`${id}-label`}
        aria-describedby={described.length === 0 ? undefined : described.join(' ')}
        fullWidth
        styles={CHOICE_STYLES}
        value={value}
        data={data}
        onChange={onChange}
      />
      {hints.map((hint, index) => (
        <Text key={hint} id={hintIds[index]} fz="xs" c="dimmed">
          {hint}
        </Text>
      ))}
      {note !== undefined && (
        <Text id={noteId} fz="sm">
          {note ?? NO_NOTE}
        </Text>
      )}
      {reasons !== undefined && (
        <Text id={reasonId} fz="sm" style={{ color: cssVar('crit') }}>
          {reasonsOf(reasons)}
        </Text>
      )}
    </div>
  );
}

const MODES: { value: Mode; label: string }[] = [
  { value: 'urgent', label: words.audits.modes.urgent },
  { value: 'economy', label: words.audits.modes.economy },
];
const MODE_HINTS = [said.modeHints.urgent, said.modeHints.economy];
const NONE = 'none';
const YES_NO = [
  { value: 'yes', label: card.yes },
  { value: 'no', label: card.no },
  { value: NONE, label: said.notMarked },
];
const BOTS: { value: string; label: string }[] = [
  { value: 'served', label: card.botsValue.served },
  { value: 'blocked', label: card.botsValue.blocked },
  { value: NONE, label: said.notMarked },
];

const yesNo = (value: boolean | null): string => {
  if (value === null) return NONE;
  return value ? 'yes' : 'no';
};
const fromYesNo = (value: string): boolean | null => {
  if (value === NONE) return null;
  return value === 'yes';
};
const fromMode = (value: string): Mode | null =>
  MODES.find((mode) => mode.value === value)?.value ?? null;
const fromBots = (value: string): Bots | null =>
  value === 'served' || value === 'blocked' ? value : null;

const samePair = (a: Locale, b: Locale): boolean =>
  a.country === b.country && a.language === b.language;

/** Пара страны и языка: варианты — номера в `locales`, подписи — имена браузера. */
function Pair({ form, draft, onChange, reasons, ids }: FieldsProps) {
  const locales = form.locales ?? [];
  const { locale } = draft;
  const chosen = locale === null ? -1 : locales.findIndex((pair) => samePair(pair, locale));
  return (
    <Select
      id={ids.pair}
      label={said.pair}
      data={locales.map((pair, index) => ({ value: String(index), label: pairName(pair) }))}
      value={chosen < 0 ? null : String(chosen)}
      onChange={(value) => onChange({ ...draft, locale: locales[Number(value)] ?? null })}
      error={reasonsOf(reasons.pair)}
    />
  );
}

/** Режим, под ним — когда какой брать и срок готовности: предел страниц — тот, с которым форма создаст аудит. */
function ModeChoice({ form, draft, onChange, reasons, ids }: FieldsProps) {
  const standard = form.limits.page_limit;
  const note = useReadyLine(draft.mode, form.crawl ? (draft.page_limit ?? standard) : standard);
  return (
    <Choice
      id={ids.mode}
      label={words.audits.columns.mode}
      value={draft.mode ?? ''}
      data={MODES}
      reasons={reasons.mode}
      hints={MODE_HINTS}
      note={note}
      onChange={(value) => onChange({ ...draft, mode: fromMode(value) })}
    />
  );
}

/** Параметры обхода: при `crawl` — предел и «без robots.txt», иначе строка умолчаний. */
function Crawl({ form, draft, onChange, reasons, ids }: FieldsProps) {
  const { page_limits: limits, page_limit: standard } = form.limits;
  if (!form.crawl) {
    return (
      <div>
        <Text fz="sm">{said.crawlLine(standard)}</Text>
        {reasons.crawl !== undefined && (
          <Text fz="sm" style={{ color: cssVar('crit') }}>
            {reasonsOf(reasons.crawl)}
          </Text>
        )}
      </div>
    );
  }
  return (
    <Stack gap="xs">
      <Select
        id={ids.crawl}
        label={said.pageLimit}
        data={limits.map(String)}
        value={String(draft.page_limit ?? standard)}
        allowDeselect={false}
        onChange={(value) =>
          onChange({ ...draft, page_limit: value === null ? null : Number(value) })
        }
        error={reasonsOf(reasons.crawl)}
      />
      <Switch
        label={said.ignoreRobots}
        checked={draft.ignore_robots}
        onChange={(event) => onChange({ ...draft, ignore_robots: event.currentTarget.checked })}
      />
    </Stack>
  );
}

/** Набор: «имя, версия N», описание под полем; без выбора — причина формы. Набора черновика в ответе
 *  нет — поле пустое: подпись исчезнувшего варианта `Select` помнит сам. */
function CheckSet({ form, draft, onChange, reasons, noSet, ids }: FieldsProps) {
  const chosen = form.sets.find((set) => set.id === draft.set_id);
  const texts = [...(noSet ? [said.noSet] : []), ...(reasons.set ?? [])];
  return (
    <Select
      id={ids.set}
      label={said.set}
      data={form.sets.map((set) => ({
        value: String(set.id),
        label: card.setValue(set.name, set.version),
      }))}
      value={chosen === undefined ? null : String(chosen.id)}
      onChange={(value) => onChange({ ...draft, set_id: value === null ? null : Number(value) })}
      description={chosen && chosen.description !== '' ? chosen.description : undefined}
      error={reasonsOf(texts.length === 0 ? undefined : texts)}
      inputWrapperOrder={ORDER}
    />
  );
}

/** Отметки специалиста — три выбора с «не отмечено». */
function Marks({ draft, onChange, reasons, ids }: FieldsProps) {
  return (
    <>
      <Choice
        id={ids.sc_sitemap_submitted}
        label={card.sitemap}
        value={yesNo(draft.sc_sitemap_submitted)}
        data={YES_NO}
        reasons={reasons.sc_sitemap_submitted}
        onChange={(value) => onChange({ ...draft, sc_sitemap_submitted: fromYesNo(value) })}
      />
      <Choice
        id={ids.sc_video_indexed}
        label={card.video}
        value={yesNo(draft.sc_video_indexed)}
        data={YES_NO}
        reasons={reasons.sc_video_indexed}
        onChange={(value) => onChange({ ...draft, sc_video_indexed: fromYesNo(value) })}
      />
      <Choice
        id={ids.logs_ai_bots}
        label={card.bots}
        value={draft.logs_ai_bots ?? NONE}
        data={BOTS}
        reasons={reasons.logs_ai_bots}
        onChange={(value) => onChange({ ...draft, logs_ai_bots: fromBots(value) })}
      />
    </>
  );
}

/** Поля формы по порядку `KEYS`, затем набор. */
export function Fields(props: FieldsProps) {
  const { form, draft, onChange, reasons, ids } = props;
  const { limits } = form;
  return (
    <Stack gap="md">
      <TextInput
        id={ids.domain}
        label={said.domain}
        value={draft.domain}
        onChange={(event) => onChange({ ...draft, domain: event.currentTarget.value })}
        error={reasonsOf(reasons.domain)}
      />
      <Lines
        id={ids.priority_pages}
        label={card.pages}
        value={draft.priority_pages}
        most={limits.priority_pages}
        counter={said.counts.pages}
        reasons={reasons.priority_pages}
        onChange={(value) => onChange({ ...draft, priority_pages: value })}
      />
      <Lines
        id={ids.queries}
        label={card.queries}
        value={draft.queries}
        most={limits.queries.most}
        counter={said.counts.queries}
        empty={card.noQueries}
        reasons={reasons.queries}
        onChange={(value) => onChange({ ...draft, queries: value })}
      />
      <Lines
        id={ids.competitors}
        label={card.competitors}
        value={draft.competitors}
        most={limits.competitors.most}
        counter={said.counts.competitors}
        empty={card.noCompetitors}
        reasons={reasons.competitors}
        onChange={(value) => onChange({ ...draft, competitors: value })}
      />
      <Pair {...props} />
      <ModeChoice {...props} />
      <Crawl {...props} />
      <Marks {...props} />
      <CheckSet {...props} />
    </Stack>
  );
}
