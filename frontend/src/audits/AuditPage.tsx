// Карточка аудита (Ч3.12б2; A818–A820, A852–A854, A819): «К аудитам» над заголовком «Аудит № N ·
// домен»; ход, причина сбоя, время, длительность, параметры и «Запустил» — текстом, разметка данных
// не исполняется. Опрос — по статусу (`poll.ts`); до ответа — заготовка; сбой до данных и после —
// как у таблицы (`states.tsx`); 404 — текст сервера, без повтора и опроса. Роль вошедшего карточка
// не читает: «Запустил» — из ответа.
import { Button, Card, Container, Group, List, Stack, Text, Title } from '@mantine/core';
import { useQuery } from '@tanstack/react-query';
import { useId, useLayoutEffect, useRef, useState } from 'react';

import { type AuditCard, fetchAuditCard } from '../api/audits';
import { ApiError } from '../api/client';
import { fetchXls, type XlsFile } from '../api/xls';
import { words } from '../words';

import classes from './card.module.css';
import {
  DASH,
  formatDeviation,
  formatDuration,
  formatMoment,
  formatPage,
  formatReady,
} from './format';
import { CARD_FRESH_MS, cardPollInterval, FINAL } from './poll';
import { Blank, Failure, type Retry, Stale, useReading, useWaiting } from './states';
import { StatusCell } from './StatusCell';

const TITLE_ID = 'audit-title';
/** Длинное в карточке переносится по любому знаку (A829). */
const { wrap, summary, book } = classes as Readonly<Record<'wrap' | 'summary' | 'book', string>>;
const BLANK_LINES = 6;

const { card: said, columns } = words.audits;
const { pair } = said;

const Line = ({ children }: { children: string }) => <Text fz="sm">{children}</Text>;

const yesNo = (value: boolean): string => (value ? said.yes : said.no);
const marked = (value: string | null): string => value ?? said.notMarked;

/** Строка длительности: у «готов» — с отклонением, у «отменён» — без, у незаконченных — «Прошло в
 *  работе». Нет значения — прочерк на его месте (A820). */
function timing({ status, duration: { fact, forecast } }: AuditCard): string {
  const label = FINAL.includes(status) ? columns.duration : said.elapsed;
  const line = said.timing(label, formatDuration(fact), formatDuration(forecast));
  const deviation = status === 'done' ? formatDeviation(fact, forecast) : null;
  return deviation === null ? line : said.deviation(line, deviation);
}

/** «Запустил»: роль словом; почта — только если её дал сервер; нет запуска — прочерк (A852). */
function launcher({ launched_by: launched }: AuditCard): string {
  if (launched === null) return DASH;
  const role = said.roles[launched.role];
  return launched.email === null ? role : said.withEmail(role, launched.email);
}

/** Список текстом; пустой — подписью и словами пустоты. */
function Listed({ label, items, empty }: { label: string; items: string[]; empty: string }) {
  if (items.length === 0) return <Line>{pair(label, empty)}</Line>;
  return (
    <div>
      <Line>{label}</Line>
      <List fz="sm">
        {items.map((item, index) => (
          <List.Item key={index}>{item}</List.Item>
        ))}
      </List>
    </div>
  );
}

/** Время: «Готов к» — у незаконченных, как в таблице; «Создан», «Взят в работу», «Закончен». */
function Moments({ card, now }: { card: AuditCard; now: Date }) {
  return (
    <Stack gap={4}>
      {!FINAL.includes(card.status) && (
        <Line>{pair(columns.ready, formatReady(card.ready_at, now))}</Line>
      )}
      <Line>{pair(columns.created, formatMoment(card.created_at, now))}</Line>
      <Line>{pair(said.started, formatMoment(card.started_at, now))}</Line>
      <Line>{pair(columns.finished, formatMoment(card.finished_at, now))}</Line>
      <Line>{timing(card)}</Line>
    </Stack>
  );
}

/** Параметры запуска: набор, язык и страна, режим, предел, списки, отметки специалиста (A854). */
function Params({ card }: { card: AuditCard }) {
  const bots = card.logs_ai_bots === null ? null : said.botsValue[card.logs_ai_bots];
  const sitemap = card.sc_sitemap_submitted === null ? null : yesNo(card.sc_sitemap_submitted);
  const video = card.sc_video_indexed === null ? null : yesNo(card.sc_video_indexed);
  const pages = card.priority_pages.map((path) => formatPage(card.domain, path));
  return (
    <Stack gap={4}>
      <Line>{pair(columns.mode, words.audits.modes[card.mode])}</Line>
      <Line>{pair(said.languageCountry, said.both(card.language, card.country))}</Line>
      <Line>{pair(said.set, said.setValue(card.set.name, card.set.version))}</Line>
      <Line>{pair(said.pageLimit, String(card.page_limit))}</Line>
      <Listed label={said.pages} items={pages} empty={DASH} />
      <Listed label={said.queries} items={card.queries} empty={said.noQueries} />
      <Listed label={said.competitors} items={card.competitors} empty={said.noCompetitors} />
      <Line>{pair(said.ignoreRobots, yesNo(card.ignore_robots))}</Line>
      <Line>{pair(said.sitemap, marked(sitemap))}</Line>
      <Line>{pair(said.video, marked(video))}</Line>
      <Line>{pair(said.bots, marked(bots))}</Line>
      <Line>{pair(said.launchedBy, launcher(card))}</Line>
    </Stack>
  );
}

/** Имя и содержимое уже проверены клиентом. URL живёт до передачи файла браузеру. */
function saveBook({ name, blob }: XlsFile): void {
  const link = document.createElement('a');
  const url = URL.createObjectURL(blob);
  try {
    link.href = url;
    link.download = name;
    link.hidden = true;
    document.body.append(link);
    link.click();
  } finally {
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }
}

/** Один запрос на кнопку. Ссылка на контроллер ставится до первой отрисовки ожидания. */
function DownloadBook({ id }: { id: number }) {
  const active = useRef<AbortController | null>(null);
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState<{ error: Error; at: number } | null>(null);
  const waiting = useWaiting(failure?.error ?? null, failure?.at ?? 0);
  const errorId = useId();

  useLayoutEffect(() => {
    return () => {
      active.current?.abort();
      active.current = null;
    };
  }, []);

  async function download(): Promise<void> {
    if (waiting || active.current !== null) return;
    const controller = new AbortController();
    active.current = controller;
    setPending(true);
    try {
      const file = await fetchXls(id, controller.signal);
      if (!controller.signal.aborted) {
        saveBook(file);
        setFailure(null);
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        const reason = error instanceof ApiError ? error : new Error(said.saveFailed);
        setFailure({ error: reason, at: Date.now() });
      }
    } finally {
      if (active.current === controller) {
        active.current = null;
        setPending(false);
      }
    }
  }

  return (
    <div className={book}>
      <Button
        type="button"
        loading={pending}
        disabled={pending || waiting}
        aria-busy={pending}
        aria-describedby={failure === null ? undefined : errorId}
        onClick={() => void download()}
      >
        {said.download}
      </Button>
      {failure !== null && (
        <Text id={errorId} role="alert" fz="sm">
          {failure.error.message}
        </Text>
      )}
    </div>
  );
}

/** Оценка и число проверенных приходят со сводкой независимо от доступности книги. */
function Summary({ card }: { card: AuditCard }) {
  const { results, file_state: state } = card;
  const score = results?.score ?? null;
  return (
    <div className={summary}>
      <div>
        <Text fw={600}>{score === null ? said.noScore : said.score(score)}</Text>
        {results !== undefined && <Line>{said.checked(results.checked, results.total)}</Line>}
      </div>
      {state === 'ready' ? (
        <DownloadBook key={card.id} id={card.id} />
      ) : (
        <Line>{said.book[state]}</Line>
      )}
    </div>
  );
}

/** Карточка из ответа: ход, сводка, книга, время и параметры. */
function Details({ card }: { card: AuditCard }) {
  return (
    <Stack mt="md" gap="md">
      <div>
        <StatusCell item={card} />
        {card.reason !== null && <Line>{card.reason}</Line>}
      </div>
      <Summary card={card} />
      <Moments card={card} now={new Date()} />
      <Params card={card} />
    </Stack>
  );
}

/** Заготовка до первого ответа: полосы, скрытые от дерева доступности. */
function Placeholder() {
  return (
    <Stack mt="md" gap="xs" aria-hidden>
      {Array.from({ length: BLANK_LINES }, (_, line) => (
        <Blank key={line} />
      ))}
    </Stack>
  );
}

interface BodyProps {
  card: AuditCard | undefined;
  failure: string | null;
  missing: boolean;
}

/** Под заголовком: данные — карточка; до ответа — заготовка; 404 — текст сервера без повтора;
 *  прочий сбой до данных — текст и «Повторить запрос». */
function Body({ card, failure, missing, ...retry }: Retry & BodyProps) {
  if (card) return <Details card={card} />;
  if (failure === null) return <Placeholder />;
  if (missing) {
    return (
      <Text role="status" mt="md">
        {failure}
      </Text>
    );
  }
  return <Failure text={failure} {...retry} />;
}

/** Карточка по номеру и опрос по её статусу; сбой со сроком — опрос по сроку; карточка
 *  моложе такта опроса открывается из кэша без запроса. */
function useAuditCard(id: number) {
  return useQuery({
    queryKey: ['audit', id],
    queryFn: ({ signal }) => fetchAuditCard(id, signal),
    staleTime: CARD_FRESH_MS,
    refetchInterval: ({ state }) => cardPollInterval({ data: state.data, error: state.error }),
  });
}

/** Карточка аудита № `id`; «К аудитам» — `onBack`. Повтор — только кнопкой. */
export function AuditPage({ id, onBack }: { id: number; onBack: () => void }) {
  const query = useAuditCard(id);
  const { data, error, dataUpdatedAt } = query;
  const { failure, retry } = useReading(query, String(id));
  const missing = error instanceof ApiError && error.status === 404;
  return (
    <Container component="section" pt="xl" aria-labelledby={TITLE_ID} className={wrap}>
      <Card p="lg">
        <Group>
          <Button variant="default" onClick={onBack}>
            {said.back}
          </Button>
        </Group>
        <Title order={2} mt="md" id={TITLE_ID}>
          {data ? said.titleOf(id, data.domain) : said.title(id)}
        </Title>
        {data && error && <Stale text={error.message} at={dataUpdatedAt} {...retry} />}
        <Body card={data} failure={failure} missing={missing} {...retry} />
      </Card>
    </Container>
  );
}
