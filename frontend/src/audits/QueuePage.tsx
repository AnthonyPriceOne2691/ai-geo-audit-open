// Экран «Аудиты» (Ч3.12а2, A801, A802, A805, A806): вид «Текущие» одной страницей до 100 — таблица
// на карточке темы. Строки — в порядке ответа; до первого ответа — заготовка строк без анимации;
// сбой до данных — слова клиента или текст сервера и «Повторить запрос». Опрос, страницы и строка
// чисел — с б1; «Действия» и вид на телефоне — с б2.
import { Button, Card, Container, Group, Table, Text, Title } from '@mantine/core';
import { useQuery } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';

import { type AuditItem, type AuditList, fetchAuditList, type ListQuery } from '../api/audits';
import { cssVar } from '../theme/tokens';
import { words } from '../words';

import { formatMoment } from './format';
import { StatusCell } from './StatusCell';

const CURRENT: ListQuery = { view: 'current', page: 1, limit: 100 };
const TITLE_ID = 'audits-title';
const PLACEHOLDER_ROWS = 3;

const { columns } = words.audits;
const COLUMNS = [
  columns.id,
  columns.site,
  columns.mode,
  columns.status,
  columns.ready,
  columns.created,
];

/** Текст сбоя до данных. У запроса без данных библиотека стирает ошибку на каждой новой попытке:
 *  прежний ответ, пока едет повтор, помнит экран — как ворота сеанса (`UI_RULES.md`, «Отказы на
 *  экране»). */
function useFailureText(error: Error | null): string | null {
  const [last, setLast] = useState<string | null>(null);
  const text = error?.message ?? last;
  if (text !== last) setLast(text);
  return text;
}

/** Строка во всю ширину — «пусто» и отказ: с левого края (`UI_RULES.md`, «Таблицы»). */
function Wide({ children }: { children: ReactNode }) {
  return (
    <Table.Tr>
      <Table.Td colSpan={COLUMNS.length} ta="left">
        {children}
      </Table.Td>
    </Table.Tr>
  );
}

/** Заготовка строк до первого ответа: полосы на токенах, без анимации — экран обновляется сам. */
function Placeholder() {
  return Array.from({ length: PLACEHOLDER_ROWS }, (_, row) => (
    <Table.Tr key={row} aria-hidden>
      {COLUMNS.map((column) => (
        <Table.Td key={column}>
          <span
            style={{
              display: 'inline-block',
              width: '4rem',
              height: '0.75rem',
              backgroundColor: cssVar('sunken'),
              borderRadius: cssVar('radiusControl'),
            }}
          />
        </Table.Td>
      ))}
    </Table.Tr>
  ));
}

function Site({ item }: { item: AuditItem }) {
  return (
    <>
      <Text fz="sm">{item.domain}</Text>
      <Text fz="xs" c="dimmed">
        <span>{item.language}</span> <span>{item.country}</span>
      </Text>
    </>
  );
}

/** «Готов к»: прогноз сервер шлёт только у «в очереди» и «в работе» — у незаконченных; прошёл —
 *  «… — задерживается»; нет — прочерк. */
function readyText(item: AuditItem, now: Date): string {
  const shown = formatMoment(item.ready_at, now);
  const late = item.ready_at !== null && Date.parse(item.ready_at) < now.getTime();
  return late ? words.audits.late(shown) : shown;
}

/** Строка аудита: у каждой ячейки — подпись её колонки атрибутом, для ярусов на телефоне (б2). */
function Row({ item, now }: { item: AuditItem; now: Date }) {
  const cells: readonly (readonly [string, ReactNode])[] = [
    [columns.id, item.id],
    [columns.site, <Site item={item} />],
    [columns.mode, words.audits.modes[item.mode]],
    [columns.status, <StatusCell item={item} />],
    [columns.ready, readyText(item, now)],
    [columns.created, formatMoment(item.created_at, now)],
  ];
  return (
    <Table.Tr>
      {cells.map(([label, content]) => (
        <Table.Td key={label} data-label={label}>
          {content}
        </Table.Td>
      ))}
    </Table.Tr>
  );
}

function Rows({ list }: { list: AuditList }) {
  if (list.total === 0) return <Wide>{words.audits.empty}</Wide>;
  const now = new Date();
  return list.items.map((item) => <Row key={item.id} item={item} now={now} />);
}

interface Retry {
  fetching: boolean;
  onRetry: () => void;
}

/** Сбой до данных: текст — в области `role="status"`; повтор — кнопкой, пока ждём — в загрузке. */
function Failure({ text, fetching, onRetry }: Retry & { text: string }) {
  return (
    <Wide>
      <Text role="status">{text}</Text>
      <Group mt="sm" justify="center">
        <Button loading={fetching} onClick={onRetry}>
          {words.audits.retry}
        </Button>
      </Group>
    </Wide>
  );
}

// `data` без `?`: при `exactOptionalPropertyTypes` необязательное поле не берёт `undefined`.
interface BodyProps {
  data: AuditList | undefined;
  failure: string | null;
}

/** Тело таблицы: данные — строки; сбой до данных — текст и повтор; до ответа — заготовка. */
function Body({ data, failure, ...retry }: Retry & BodyProps) {
  if (data) return <Rows list={data} />;
  if (failure === null) return <Placeholder />;
  return <Failure text={failure} {...retry} />;
}

/** Экран «Аудиты». Повтор — только кнопкой, двойное нажатие — один запрос. */
export function QueuePage() {
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: ['audits', 'current', 1],
    queryFn: ({ signal }) => fetchAuditList(CURRENT, signal),
  });
  const failure = useFailureText(error);
  const onRetry = () => void refetch({ cancelRefetch: false });
  return (
    <Container component="section" pt="xl" aria-labelledby={TITLE_ID}>
      <Card p="lg">
        <Title order={2} id={TITLE_ID}>
          {words.audits.title}
        </Title>
        <Table mt="md" aria-labelledby={TITLE_ID}>
          <Table.Thead>
            <Table.Tr>
              {COLUMNS.map((column) => (
                <Table.Th key={column}>{column}</Table.Th>
              ))}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            <Body data={data} failure={failure} fetching={isFetching} onRetry={onRetry} />
          </Table.Tbody>
        </Table>
      </Card>
    </Container>
  );
}
