// Шаги правки и отказы записи (A1653, A1655–A1658): «Изменить», «Проверить изменения» —
// предпросмотр «было — станет» и «редакция N → N+1», «Сохранить», «Отменить»; отказ — текст сервера,
// причины списком, срок повтора; «уже изменено» и сбой фиксации — «Обновить». Пока ждём срока
// предела или «занято», кнопки записи выключены.
import { Button, Group, List, Paper, Text, Title } from '@mantine/core';

import { linesOf, minutesOf, remedyOf, useWaiting, type Refused } from '../api/failure';
import { Countdown, RefusalBox } from '../theme/refusal';
import { words } from '../words';

import type { Editing } from './useEditing';

const SAY = words.reference;

function Preview({ lines }: { lines: readonly string[] }) {
  return (
    <Paper withBorder mt="sm" p="sm">
      <Title order={2} size="h3">
        {SAY.preview}
      </Title>
      <List mt="xs">
        {lines.map((line, at) => (
          <List.Item key={at}>{line}</List.Item>
        ))}
      </List>
    </Paper>
  );
}

function Steps({
  editing,
  ready,
  blocked,
}: {
  editing: Editing;
  ready: boolean;
  blocked: boolean;
}) {
  if (editing.step === 'view') {
    return (
      <Group mt="sm">
        <Button onClick={editing.start}>{SAY.edit}</Button>
      </Group>
    );
  }
  const preview = editing.step === 'preview';
  return (
    <>
      {preview && editing.report ? <Preview lines={editing.report.lines} /> : null}
      <Group mt="sm" gap="sm">
        <Button
          variant="filled"
          disabled={blocked || (!preview && !ready)}
          loading={editing.pending}
          onClick={preview ? editing.save : editing.check}
        >
          {preview ? SAY.save : SAY.check}
        </Button>
        {preview ? <Button onClick={editing.back}>{SAY.back}</Button> : null}
        <Button disabled={editing.pending} onClick={editing.cancel}>
          {SAY.cancel}
        </Button>
      </Group>
    </>
  );
}

/** Отказ шага: строки и причины — общим видом; «Обновить» или «Повторить» — по виду отказа,
 *  повтор — не раньше срока. */
function RefusalView({
  refused,
  waiting,
  editing,
}: {
  refused: Refused;
  waiting: boolean;
  editing: Editing;
}) {
  const { failure } = refused;
  const remedy = remedyOf(failure);
  return (
    <RefusalBox lines={linesOf(failure)} reasons={failure.reasons}>
      {remedy === 'refresh' ? <Button onClick={editing.refresh}>{SAY.refresh}</Button> : null}
      {remedy === 'retry' ? (
        <Button disabled={waiting} loading={editing.pending} onClick={editing.retry}>
          {SAY.retry}
        </Button>
      ) : null}
    </RefusalBox>
  );
}

/** «Сохранено: редакция N» — после записи, пока правка не начата снова. */
function SavedLine({ editing }: { editing: Editing }) {
  if (editing.saved === null) return null;
  return (
    <Text role="status" mt="sm">
      {SAY.saved(editing.saved)}
    </Text>
  );
}

/** Шаги правки для того, у кого есть право; `ready` — правки есть и все годны. */
export function EditBar({ editing, ready }: { editing: Editing; ready: boolean }) {
  const { refused } = editing;
  const { left, blocked } = useWaiting(refused);
  return (
    <>
      <SavedLine editing={editing} />
      <Steps editing={editing} ready={ready} blocked={blocked} />
      {refused ? <RefusalView refused={refused} waiting={left > 0} editing={editing} /> : null}
      <Countdown minutes={minutesOf(left)} />
    </>
  );
}
