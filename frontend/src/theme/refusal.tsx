// Вид сбоя чтения и отказа шага записи (`UI_RULES.md`, «Отказы на экране»; A1657): «Спрашиваем…» —
// до первого ответа, сбой чтения — его текст и «Повторить»; данные на экране, а новый ответ не
// пришёл — «Не обновилось…» над ними. Строки отказа — в области `role="alert"`, причины — списком,
// действия — под ними; срок повтора — обратным счётом своей областью `role="timer"`, вне `alert`:
// что ждать, называет отказ рядом. Что сказать и какие действия — решает экран.
import { Button, Group, List, Paper, Text } from '@mantine/core';
import type { ReactNode } from 'react';

import { words } from '../words';

const CLOCK = new Intl.DateTimeFormat('ru', { hour: '2-digit', minute: '2-digit' });

/** Повтор чтения: в загрузке, пока едет; до срока `Retry-After` не нажимается. */
interface Again {
  waiting: boolean;
  loading: boolean;
  onRetry: () => void;
}

/** Сбой перечитывания — над прежними данными: текст сбоя, время прежнего ответа и повтор. */
export function Stale({
  stale,
  waiting,
  loading,
  onRetry,
}: Again & { stale: { text: string; at: number } | null }) {
  if (stale === null) return null;
  return (
    <Group role="status" mt="md" justify="space-between">
      <Text>{words.read.stale(stale.text, CLOCK.format(stale.at))}</Text>
      <Button loading={loading} disabled={waiting} onClick={onRetry}>
        {words.read.retry}
      </Button>
    </Group>
  );
}

/** До первого ответа — `asking`; сбой — его текст и кнопка повтора, в загрузке, пока едет повтор. */
export function Asking({
  asking,
  failure,
  retry,
  waiting,
  loading,
  onRetry,
}: Again & { asking: string; failure: string | null; retry: string }) {
  return (
    <>
      <Text role="status" mt="sm">
        {failure ?? asking}
      </Text>
      {failure === null ? null : (
        <Button mt="sm" loading={loading} disabled={waiting} onClick={onRetry}>
          {retry}
        </Button>
      )}
    </>
  );
}

export function RefusalBox({
  lines,
  reasons,
  children,
}: {
  lines: readonly string[];
  reasons: readonly string[];
  children?: ReactNode;
}) {
  return (
    <Paper withBorder mt="sm" p="sm" role="alert">
      {lines.map((line) => (
        <Text key={line}>{line}</Text>
      ))}
      {reasons.length > 0 ? (
        <List mt="xs">
          {reasons.map((reason, at) => (
            <List.Item key={at}>{reason}</List.Item>
          ))}
        </List>
      ) : null}
      {children ? <Group mt="xs">{children}</Group> : null}
    </Paper>
  );
}

/** Сколько минут ждать; срок вышел — ничего. */
export function Countdown({ minutes }: { minutes: number }) {
  if (minutes <= 0) return null;
  return (
    <Text role="timer" mt="xs">
      {words.write.againIn(minutes)}
    </Text>
  );
}
