// Экран «Аудиты» (Ч3.12а2, б1; A801–A808, A814, A815): «Текущие» по 100 и «Завершённые» по 20 —
// страницами, таблица на карточке темы. Строки — в порядке ответа; до первого ответа — заготовка
// строк без анимации; сбой до данных — слова клиента или текст сервера и «Повторить запрос», не
// раньше срока `Retry-After`. «Текущие» опрашиваются по часам (`poll.ts`); сбой после данных —
// строка «Не обновилось» над таблицей, данные остаются. «Действия» (б2, A819): «Открыть» показывает
// карточку на месте списка, «К аудитам» возвращает прежние вид и страницу; пока карточка открыта,
// список не опрашивается. На телефоне строка — ярусами, домен обрезан «…» (`queue.module.css`).
// «Создать аудит» (Ч3.11б, A1409) над таблицей — форма на месте списка; 201 — карточка из кэша и
// «Аудит № N создан». Черновик формы стирают сигналы сеанса, пока экран на месте.
import {
  Button,
  Card,
  Container,
  Group,
  SegmentedControl,
  Table,
  Text,
  Title,
} from '@mantine/core';
import { useQuery } from '@tanstack/react-query';
import { useEffect, useState, type ReactNode } from 'react';

import {
  type AuditItem,
  type AuditList,
  type AuditQueue,
  type AuditStatus,
  type AuditView,
  fetchAuditList,
} from '../api/audits';
import { TableHead } from '../theme/table';
import { words } from '../words';

import { AuditPage } from './AuditPage';
import { CreatePage, useDraftReset } from './CreatePage';
import { formatDuration, formatMoment, formatReady } from './format';
import { pollInterval } from './poll';
import classes from './queue.module.css';
import { Blank, Failure, type Retry, Stale, useReading } from './states';
import { StatusCell } from './StatusCell';

const TITLE_ID = 'audits-title';
const PLACEHOLDER_ROWS = 3;
const VIEWS: readonly AuditView[] = ['current', 'finished'];
const LIMIT: Readonly<Record<AuditView, number>> = { current: 100, finished: 20 };

const { columns } = words.audits;
const COLUMNS: Readonly<Record<AuditView, readonly string[]>> = {
  current: [
    columns.id,
    columns.site,
    columns.mode,
    columns.status,
    columns.ready,
    columns.created,
    columns.actions,
  ],
  finished: [
    columns.id,
    columns.site,
    columns.mode,
    columns.status,
    columns.duration,
    columns.finished,
    columns.created,
    columns.actions,
  ],
};

/** Классы `queue.module.css`: ярусы на телефоне и обрезка домена (A810). */
const queue = classes as Readonly<Record<'table' | 'lead' | 'action' | 'domain', string>>;

/** Ячейка на телефоне: номер и сайт — сверху, «Действия» — во всю ширину, прочие — парами. */
const TIER: Readonly<Partial<Record<string, string>>> = {
  [columns.id]: queue.lead,
  [columns.site]: queue.lead,
  [columns.actions]: queue.action,
};

/** Статусы строки чисел после «В работе» — в порядке спеки. */
const COUNTED: readonly AuditStatus[] = [
  'queued',
  'paused',
  'review',
  'failed',
  'done',
  'cancelled',
];

/** Строка во всю ширину — «пусто» и отказ: с левого края (`UI_RULES.md`, «Таблицы»). */
function Wide({ span, children }: { span: number; children: ReactNode }) {
  return (
    <Table.Tr>
      <Table.Td colSpan={span} ta="left">
        {children}
      </Table.Td>
    </Table.Tr>
  );
}

/** Заготовка строк до первого ответа: полосы на токенах, без анимации — экран обновляется сам. */
function Placeholder({ view }: { view: AuditView }) {
  return Array.from({ length: PLACEHOLDER_ROWS }, (_, row) => (
    <Table.Tr key={row} aria-hidden>
      {COLUMNS[view].map((column) => (
        <Table.Td key={column}>
          <Blank />
        </Table.Td>
      ))}
    </Table.Tr>
  ));
}

function Site({ item }: { item: AuditItem }) {
  return (
    <>
      <Text fz="sm" className={queue.domain}>
        {item.domain}
      </Text>
      <Text fz="xs" c="dimmed">
        <span>{item.language}</span> <span>{item.country}</span>
      </Text>
    </>
  );
}

/** Ячейки после «Статуса»: у «Текущих» — срок и создание, у «Завершённых» — длительность факта,
 *  конец и создание. */
function tailCells(view: AuditView, item: AuditItem, now: Date): [string, ReactNode][] {
  const created: [string, ReactNode] = [columns.created, formatMoment(item.created_at, now)];
  if (view === 'current') return [[columns.ready, formatReady(item.ready_at, now)], created];
  return [
    [columns.duration, formatDuration(item.duration.fact)],
    [columns.finished, formatMoment(item.finished_at, now)],
    created,
  ];
}

/** Открыть карточку аудита № `id` на месте списка. */
type OnOpen = (id: number) => void;

interface RowProps {
  view: AuditView;
  item: AuditItem;
  now: Date;
  onOpen: OnOpen;
}

/** Строка аудита: у каждой ячейки — подпись её колонки атрибутом и класс яруса; значение — одним
 *  блоком, пара на телефоне раздвинута по краям (A810). */
function Row({ view, item, now, onOpen }: RowProps) {
  const open = (
    <Button variant="default" size="xs" onClick={() => onOpen(item.id)}>
      {words.audits.open}
    </Button>
  );
  const cells: [string, ReactNode][] = [
    [columns.id, item.id],
    [columns.site, <Site item={item} />],
    [columns.mode, words.audits.modes[item.mode]],
    [columns.status, <StatusCell item={item} />],
    ...tailCells(view, item, now),
    [columns.actions, open],
  ];
  return (
    <Table.Tr>
      {cells.map(([label, content]) => (
        <Table.Td key={label} data-label={label} className={TIER[label] ?? ''}>
          <div>{content}</div>
        </Table.Td>
      ))}
    </Table.Tr>
  );
}

/** Строки страницы. Пусто — только при `total` 0: пустая страница при `total` больше нуля —
 *  переход на последнюю, слов пустоты нет. */
function Rows({ view, list, onOpen }: { view: AuditView; list: AuditList; onOpen: OnOpen }) {
  if (list.total === 0) {
    const empty = view === 'current' ? words.audits.empty : words.audits.emptyFinished;
    return <Wide span={COLUMNS[view].length}>{empty}</Wide>;
  }
  const now = new Date();
  return list.items.map((item) => (
    <Row key={item.id} view={view} item={item} now={now} onOpen={onOpen} />
  ));
}

/** Строка чисел над «Текущими»: «В работе k из N», затем сколько аудитов в каждом статусе. */
function Counts({ queue: { limit, counts } }: { queue: AuditQueue }) {
  const inWork = words.audits.inWork(counts.running);
  const head = limit === null ? inWork : `${inWork} ${words.audits.ofLimit(limit)}`;
  const rest = COUNTED.map((status) => {
    const word = words.audits.statuses[status].toLowerCase();
    return `${word} ${String(counts[status])}`;
  });
  return <Text mt="md">{[head, ...rest].join(words.audits.countsSeparator)}</Text>;
}

/** «Назад», «Дальше» и «Показаны a–b из n» под таблицей; одна страница — ничего. */
function Pages({ list, onPage }: { list: AuditList; onPage: (page: number) => void }) {
  const last = Math.ceil(list.total / list.limit);
  if (last <= 1) return null;
  const from = (list.page - 1) * list.limit + 1;
  const to = Math.min(list.page * list.limit, list.total);
  return (
    <Group mt="md" justify="space-between">
      <Text>{words.audits.shown(from, to, list.total)}</Text>
      <Group>
        <Button variant="default" disabled={list.page <= 1} onClick={() => onPage(list.page - 1)}>
          {words.audits.back}
        </Button>
        <Button
          variant="default"
          disabled={list.page >= last}
          onClick={() => onPage(list.page + 1)}
        >
          {words.audits.next}
        </Button>
      </Group>
    </Group>
  );
}

/** Карточка на месте списка; после создания над ней — «Аудит № N создан» (A1409). */
function Opened({ id, made, onBack }: { id: number; made: boolean; onBack: () => void }) {
  return (
    <>
      {made && (
        <Container pt="xl">
          <Text role="status">{words.create.created(id)}</Text>
        </Container>
      )}
      <AuditPage id={id} onBack={onBack} />
    </>
  );
}

/** Последний удачный ответ вида и время его прихода. */
interface Kept {
  view: AuditView;
  list: AuditList;
  at: number;
}

/**
 * Показанное — последний удачный ответ этого вида: переход страницы показывает его до ответа и при
 * сбое, с его подписью и временем; чужой вид его не даёт. У библиотеки заготовка данных при сбое
 * пропадает — ответ помнит экран.
 */
function useKept(view: AuditView, data: AuditList | undefined, at: number): Kept | null {
  const [kept, setKept] = useState<Kept | null>(null);
  if (data && (kept?.list !== data || kept.at !== at)) setKept({ view, list: data, at });
  return kept?.view === view ? kept : null;
}

/**
 * Список вида и страницы: смена вида и страницы отменяет прежний запрос — запрос берёт сигнал;
 * опрос — `pollInterval` от вида, данных и ошибки; пока открыта карточка, запроса нет. Пустая
 * страница при `total` больше нуля — переход на последнюю.
 */
function useAuditList(
  view: AuditView,
  page: number,
  onPage: (page: number) => void,
  enabled: boolean,
) {
  const query = useQuery({
    queryKey: ['audits', view, page],
    enabled,
    queryFn: ({ signal }) => fetchAuditList({ view, page, limit: LIMIT[view] }, signal),
    refetchInterval: ({ state }) => pollInterval({ view, data: state.data, error: state.error }),
  });
  const { data } = query;
  useEffect(() => {
    if (data && data.items.length === 0 && data.total > 0) {
      onPage(Math.ceil(data.total / data.limit));
    }
  }, [data, onPage]);
  return query;
}

interface BodyProps {
  view: AuditView;
  shown: AuditList | undefined;
  failure: string | null;
  onOpen: OnOpen;
}

/** Тело таблицы: данные — строки; сбой до данных — текст и повтор; до ответа — заготовка. */
function Body({ view, shown, failure, onOpen, ...retry }: Retry & BodyProps) {
  if (shown) return <Rows view={view} list={shown} onOpen={onOpen} />;
  if (failure === null) return <Placeholder view={view} />;
  return (
    <Wide span={COLUMNS[view].length}>
      <Failure text={failure} {...retry} />
    </Wide>
  );
}

/** Экран «Аудиты». Повтор — только кнопкой, двойное нажатие — один запрос. Открытая карточка —
 *  состояние экрана рядом с видом и страницей: адрес — с б3. */
export function QueuePage() {
  const [view, setView] = useState<AuditView>('current');
  const [page, setPage] = useState(1);
  const [opened, setOpened] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const [created, setCreated] = useState<number | null>(null);
  useDraftReset();
  const query = useAuditList(view, page, setPage, opened === null && !creating);
  const { data, dataUpdatedAt } = query;
  const kept = useKept(view, data, dataUpdatedAt);
  const { failure, stale, retry } = useReading(query, `${view}:${String(page)}`);
  const onView = (next: string) => {
    setView(VIEWS.find((known) => known === next) ?? 'current');
    setPage(1);
  };
  const shown = kept?.list;
  const show = (id: number, made: boolean): void => {
    setCreating(false);
    setCreated(made ? id : null);
    setOpened(id);
  };
  if (creating) {
    return (
      <CreatePage
        onBack={() => setCreating(false)}
        onCreated={(card) => show(card.id, true)}
        onOpen={(id) => show(id, false)}
      />
    );
  }
  if (opened !== null) {
    const back = (): void => {
      setOpened(null);
      setCreated(null);
    };
    return <Opened id={opened} made={created === opened} onBack={back} />;
  }
  return (
    <Container component="section" pt="xl" aria-labelledby={TITLE_ID}>
      <Group justify="flex-end" mb="md">
        <Button onClick={() => setCreating(true)}>{words.create.open}</Button>
      </Group>
      <Card p="lg">
        <Title order={2} id={TITLE_ID}>
          {words.audits.title}
        </Title>
        <SegmentedControl
          mt="md"
          value={view}
          onChange={onView}
          data={VIEWS.map((value) => ({ value, label: words.audits.views[value] }))}
        />
        {view === 'current' && shown && <Counts queue={shown.queue} />}
        {kept && stale !== null && <Stale text={stale} at={kept.at} {...retry} />}
        <Table mt="md" aria-labelledby={TITLE_ID} className={queue.table}>
          <TableHead columns={COLUMNS[view]} />
          <Table.Tbody>
            <Body view={view} shown={shown} failure={failure} onOpen={setOpened} {...retry} />
          </Table.Tbody>
        </Table>
        {shown && <Pages list={shown} onPage={setPage} />}
      </Card>
    </Container>
  );
}
