// Карточка набора (A1682, A1683): имя, описание, версии — активная и черновик, у набора в архиве —
// последняя архивная; у «Все проверки» — весь каталог. Шаги записи — тому, у кого право.
import { Button, Card, Group, Text, Title } from '@mantine/core';

import { useReading } from '../api/failure';
import type { Catalog, SetCard } from '../api/sets';
import { Asking, Stale } from '../theme/refusal';
import { words } from '../words';

import { CardSteps } from './CardSteps';
import { shownVersions } from './compose';
import { VersionView } from './parts';
import type { Go } from './steps';
import { useSet } from './useSet';

const SAY = words.sets;

function Body({
  card,
  catalog,
  canEdit,
  go,
}: {
  card: SetCard;
  catalog: Catalog;
  canEdit: boolean;
  go: Go;
}) {
  return (
    <Card withBorder mt="sm" p="md" component="section" aria-label={card.name}>
      <Title order={2} size="h3">
        {card.name}
      </Title>
      {card.description === '' ? null : (
        <Text mt="xs" style={{ whiteSpace: 'pre-line' }}>
          {card.description}
        </Text>
      )}
      {shownVersions(card).map((version) => (
        <VersionView key={version.version_id} version={version} catalog={catalog} />
      ))}
      {canEdit ? <CardSteps card={card} catalog={catalog} go={go} /> : null}
    </Card>
  );
}

export function SetCardView({
  id,
  catalog,
  canEdit,
  go,
}: {
  id: number;
  catalog: Catalog;
  canEdit: boolean;
  go: Go;
}) {
  const card = useSet(id);
  const reading = useReading(card);
  return (
    <>
      <Group mt="sm">
        <Button variant="link" onClick={() => go({ at: 'list' })}>
          {SAY.back}
        </Button>
      </Group>
      <Stale {...reading} />
      {card.data === undefined ? (
        <Asking asking={SAY.asking} retry={SAY.retry} {...reading} />
      ) : (
        <Body card={card.data} catalog={catalog} canEdit={canEdit} go={go} />
      )}
    </>
  );
}
