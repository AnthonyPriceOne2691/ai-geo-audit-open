// Таблица справочника (A1650, A1653): строки активной редакции по месту; код открывает карточку;
// слова важности, охвата, области и единиц — из ответа, способа — у экрана; у проверки по сайту
// доля — прочерк. В правке важность — выбором из слов ответа, доля и пороги — полем; подпись под
// полем — до отправки (A1654). На телефоне строка — ярусами с подписями (`table.module.css`).
import { Button, NativeSelect, Stack, Table, TextInput } from '@mantine/core';

import type { CheckRow, Reference } from '../api/reference';
import { TableHead } from '../theme/table';
import classes from '../theme/table.module.css';
import { words } from '../words';

import { keyOf, originalOf, shown, type Change, type Field } from './edit';
import type { Editing } from './useEditing';
import { methodWord, wordOf } from './words';

const DASH = '—';
const COLUMNS = words.reference.columns;
const TABLE_CLASS = classes.table ?? '';

/** Что нужно ячейке правки: открыта ли правка, заперты ли поля, ввод, подписи и запись ввода. */
interface Fields {
  open: boolean;
  locked: boolean;
  texts: ReadonlyMap<string, string>;
  problems: ReadonlyMap<string, string>;
  put: (change: Change, row: CheckRow) => void;
}

type Words = Reference['words'];

function NumberField({
  row,
  field,
  label,
  hint,
  fields,
}: {
  row: CheckRow;
  field: Field;
  label: string;
  hint?: string;
  fields: Fields;
}) {
  const key = keyOf({ code: row.code, field });
  const text = fields.texts.get(key) ?? shown(originalOf(row, field) ?? '');
  return (
    <TextInput
      size="xs"
      aria-label={label}
      description={hint}
      value={text}
      disabled={fields.locked}
      error={fields.problems.get(key)}
      onChange={(event) =>
        fields.put({ code: row.code, field, value: event.currentTarget.value }, row)
      }
    />
  );
}

function ImportanceCell({
  row,
  fields,
  importance,
}: {
  row: CheckRow;
  fields: Fields;
  importance: Words['importance'];
}) {
  if (!fields.open) return <>{wordOf(importance, row.importance)}</>;
  const value = fields.texts.get(keyOf({ code: row.code, field: 'importance' })) ?? row.importance;
  return (
    <NativeSelect
      size="xs"
      aria-label={`${row.code} · ${COLUMNS[5]}`}
      value={value}
      disabled={fields.locked}
      data={Object.entries(importance).map(([code, word]) => ({ value: code, label: word }))}
      onChange={(event) =>
        fields.put({ code: row.code, field: 'importance', value: event.currentTarget.value }, row)
      }
    />
  );
}

function ShareCell({ row, fields }: { row: CheckRow; fields: Fields }) {
  if (row.share_percent === null) return <>{DASH}</>;
  if (!fields.open) return <>{words.reference.share(shown(row.share_percent))}</>;
  return (
    <NumberField
      row={row}
      field="share_percent"
      label={`${row.code} · ${COLUMNS[7]}`}
      fields={fields}
    />
  );
}

function ParamsCell({
  row,
  fields,
  units,
}: {
  row: CheckRow;
  fields: Fields;
  units: Words['unit'];
}) {
  if (row.params.length === 0) return <>{DASH}</>;
  const lines = row.params.map((param) => {
    const unit = wordOf(units, param.unit);
    const bounds = `${shown(param.min)}–${shown(param.max)} ${unit}`.trimEnd();
    if (!fields.open) {
      const line = words.reference.threshold(
        param.name,
        shown(param.value),
        unit,
        shown(param.min),
        shown(param.max),
      );
      return <span key={param.name}>{line}</span>;
    }
    const field: Field = `param:${param.name}`;
    const label = `${row.code} · ${param.name}`;
    return (
      <NumberField
        key={param.name}
        row={row}
        field={field}
        label={label}
        hint={bounds}
        fields={fields}
      />
    );
  });
  return <Stack gap={4}>{lines}</Stack>;
}

function Row({
  row,
  said,
  fields,
  onOpen,
}: {
  row: CheckRow;
  said: Words;
  fields: Fields;
  onOpen: (code: string) => void;
}) {
  return (
    <Table.Tr>
      <Table.Td data-label={COLUMNS[0]}>
        <Button variant="link" onClick={() => onOpen(row.code)}>
          {row.code}
        </Button>
      </Table.Td>
      <Table.Td data-label={COLUMNS[1]}>{row.block}</Table.Td>
      <Table.Td data-label={COLUMNS[2]}>{row.name}</Table.Td>
      <Table.Td data-label={COLUMNS[3]}>{methodWord(row.method)}</Table.Td>
      <Table.Td data-label={COLUMNS[4]}>{wordOf(said.coverage, row.coverage)}</Table.Td>
      <Table.Td data-label={COLUMNS[5]}>
        <ImportanceCell row={row} fields={fields} importance={said.importance} />
      </Table.Td>
      <Table.Td data-label={COLUMNS[6]}>{wordOf(said.scope, row.scope)}</Table.Td>
      <Table.Td data-label={COLUMNS[7]}>
        <ShareCell row={row} fields={fields} />
      </Table.Td>
      <Table.Td data-label={COLUMNS[8]}>
        <ParamsCell row={row} fields={fields} units={said.unit} />
      </Table.Td>
    </Table.Tr>
  );
}

/** Таблица редакции; `problems` — что не так с правками, по ключу правки. */
export function ReferenceTable({
  reference,
  editing,
  problems,
  onOpen,
}: {
  reference: Reference;
  editing: Editing;
  problems: ReadonlyMap<string, string>;
  onOpen: (code: string) => void;
}) {
  const fields: Fields = {
    open: editing.step !== 'view',
    locked: editing.step === 'preview' || editing.pending,
    texts: editing.texts,
    problems,
    put: editing.put,
  };
  return (
    <Table.ScrollContainer minWidth={0} mt="md">
      <Table className={TABLE_CLASS}>
        <TableHead columns={COLUMNS} />
        <Table.Tbody>
          {reference.checks.map((row) => (
            <Row key={row.code} row={row} said={reference.words} fields={fields} onOpen={onOpen} />
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}
