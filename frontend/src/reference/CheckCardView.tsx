// Карточка проверки (A1651): норма, ошибка и рекомендация — текстом, разметка в них не исполняется;
// закрывается без потери таблицы. Сбой — словами клиента и «Повторить»; тексты уже на экране —
// «Не обновилось…» над ними.
import { Button, Card, Group, Text, Title } from '@mantine/core';
import { useQuery } from '@tanstack/react-query';

import { useReading } from '../api/failure';
import { getCheck, REFERENCE_KEY, type CheckCard } from '../api/reference';
import { Stale } from '../theme/refusal';
import { words } from '../words';

const PARTS = ['norm', 'error', 'recommendation'] as const;

function Texts({ card }: { card: CheckCard }) {
  return (
    <>
      <Title order={2} size="h3">{`${card.code} · ${card.name}`}</Title>
      {PARTS.map((part) => (
        <div key={part}>
          <Text mt="sm" fw={600}>
            {words.reference.card[part]}
          </Text>
          <Text>{card[part]}</Text>
        </div>
      ))}
    </>
  );
}

export function CheckCardView({ code, onClose }: { code: string; onClose: () => void }) {
  const card = useQuery({
    queryKey: [...REFERENCE_KEY, 'check', code],
    queryFn: ({ signal }) => getCheck(code, { signal }),
  });
  const reading = useReading(card);
  const failed = card.data === undefined && reading.failure !== null;
  return (
    <Card
      withBorder
      mt="md"
      p="md"
      component="section"
      aria-label={words.reference.card.label(code)}
    >
      <Stale {...reading} />
      {card.data ? (
        <Texts card={card.data} />
      ) : (
        <Text role="status">{reading.failure ?? words.reference.asking}</Text>
      )}
      <Group mt="sm" gap="sm">
        {failed ? (
          <Button loading={reading.loading} disabled={reading.waiting} onClick={reading.onRetry}>
            {words.reference.retry}
          </Button>
        ) : null}
        <Button onClick={onClose}>{words.reference.card.close}</Button>
      </Group>
    </Card>
  );
}
