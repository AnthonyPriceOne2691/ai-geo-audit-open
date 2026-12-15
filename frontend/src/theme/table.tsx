// Шапка таблиц экранов: подписи колонок строкой заголовков; выравнивание и вид — из темы и
// `table.module.css`, в месте вызова их не задают (UI_RULES.md, «Таблицы»).
import { Table } from '@mantine/core';

export function TableHead({ columns }: { columns: readonly string[] }) {
  return (
    <Table.Thead>
      <Table.Tr>
        {columns.map((column) => (
          <Table.Th key={column}>{column}</Table.Th>
        ))}
      </Table.Tr>
    </Table.Thead>
  );
}
