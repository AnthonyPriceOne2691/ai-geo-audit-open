// Список наборов (A1680, A1681): страницами по 50 — «Все проверки» первым, дальше по имени, порядок
// сервиса; у строки — имя, состояние словами и номер активной версии; всего — числом из ответа.
// «Показать ещё» дочитывает следующую страницу; набор, что съехал между страницами, — один раз.
// Страница не дочиталась — текст сбоя у кнопки; не перечитался весь список — «Не обновилось…» над ним,
// и дочитывать к старым строкам нечего, пока повтор не прошёл.
// Своих наборов нет или справочник не загружен — экран говорит, что делать.
import { Button, Group, Table, Text } from '@mantine/core';
import { useInfiniteQuery } from '@tanstack/react-query';

import { useReading } from '../api/failure';
import { getSets, SETS_KEY, type Catalog, type SetItem } from '../api/sets';
import { Asking, Stale } from '../theme/refusal';
import { TableHead } from '../theme/table';
import classes from '../theme/table.module.css';
import { words } from '../words';

import { nextOffset, onlyAllChecks, rowsOf, statusWord } from './compose';
import type { Go } from './steps';

const SAY = words.sets;
const DASH = '—';
const TABLE_CLASS = classes.table ?? '';

/** Что сказать над списком: справочник не загружен, своих наборов нет; с правом — «Собрать набор». */
function Lead({
  loaded,
  empty,
  canEdit,
  go,
}: {
  loaded: boolean;
  empty: boolean;
  canEdit: boolean;
  go: Go;
}) {
  return (
    <>
      {loaded ? null : (
        <>
          <Text role="status" mt="sm">
            {SAY.notLoaded}
          </Text>
          <Text>{SAY.afterLoad}</Text>
        </>
      )}
      {loaded && empty ? <Text mt="sm">{canEdit ? SAY.emptyCan : SAY.emptyCannot}</Text> : null}
      {loaded && canEdit ? (
        <Group mt="sm">
          <Button variant="filled" onClick={() => go({ at: 'build', id: null })}>
            {SAY.build}
          </Button>
        </Group>
      ) : null}
    </>
  );
}

function Rows({ rows, go }: { rows: readonly SetItem[]; go: Go }) {
  return (
    <Table.ScrollContainer minWidth={0} mt="md">
      <Table className={TABLE_CLASS}>
        <TableHead columns={SAY.columns} />
        <Table.Tbody>
          {rows.map((row) => (
            <Table.Tr key={row.id}>
              <Table.Td data-label={SAY.columns[0]}>
                <Button variant="link" onClick={() => go({ at: 'card', id: row.id })}>
                  {row.name}
                </Button>
              </Table.Td>
              <Table.Td data-label={SAY.columns[1]}>{statusWord(row)}</Table.Td>
              <Table.Td data-label={SAY.columns[2]}>{row.active?.number ?? DASH}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

export function SetList({ catalog, canEdit, go }: { catalog: Catalog; canEdit: boolean; go: Go }) {
  const list = useInfiniteQuery({
    queryKey: [...SETS_KEY, 'list'],
    queryFn: ({ pageParam, signal }) => getSets(pageParam, { signal }),
    initialPageParam: 0,
    getNextPageParam: (_last, pages) => nextOffset(pages),
  });
  const reading = useReading(list);
  if (list.data === undefined) return <Asking asking={SAY.asking} retry={SAY.retry} {...reading} />;
  const rows = rowsOf(list.data.pages);
  const total = list.data.pages.at(-1)?.total ?? rows.length;
  const nextFailed = list.isFetchNextPageError;
  const stale = nextFailed ? null : reading.stale;
  return (
    <>
      <Stale {...reading} stale={stale} />
      <Lead
        loaded={catalog.revision !== null}
        empty={onlyAllChecks(rows, total)}
        canEdit={canEdit}
        go={go}
      />
      <Rows rows={rows} go={go} />
      <Text mt="xs">{SAY.total(total)}</Text>
      {list.hasNextPage ? (
        <Group mt="sm">
          {nextFailed ? <Text role="status">{reading.failure}</Text> : null}
          <Button
            loading={list.isFetching}
            disabled={stale !== null || reading.waiting}
            onClick={() => void list.fetchNextPage({ cancelRefetch: false })}
          >
            {SAY.more}
          </Button>
        </Group>
      ) : null}
    </>
  );
}
