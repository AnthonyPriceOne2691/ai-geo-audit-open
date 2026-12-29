// Экран «Наборы проверок» (Ч2.5, A1680–A1694): список, карточка набора и сборка — одно место за
// раз, без адреса. Каталог сборки — один запрос на раздел; строка исхода шага — над местом. Переход
// рисует место заново: устаревшие ответы перечитываются, поля — с нуля.
import { Container, Text, Title } from '@mantine/core';
import { useQuery } from '@tanstack/react-query';
import { useCallback, useState } from 'react';

import { useReading } from '../api/failure';
import { getCatalog, SETS_KEY, type Catalog } from '../api/sets';
import { Asking, Stale } from '../theme/refusal';
import { words } from '../words';

import { SetBuilder } from './SetBuilder';
import { SetCardView } from './SetCard';
import { SetList } from './SetList';
import type { Go, View } from './steps';

const SAY = words.sets;
const TITLE_ID = 'sets-title';

interface Place {
  view: View;
  line: string | null;
  visit: number;
}

function Here({
  view,
  catalog,
  canEdit,
  go,
}: {
  view: View;
  catalog: Catalog;
  canEdit: boolean;
  go: Go;
}) {
  if (view.at === 'card') {
    return <SetCardView id={view.id} catalog={catalog} canEdit={canEdit} go={go} />;
  }
  if (view.at === 'build' && canEdit) return <SetBuilder id={view.id} catalog={catalog} go={go} />;
  return <SetList catalog={catalog} canEdit={canEdit} go={go} />;
}

/** Раздел наборов — область с именем заголовка; `canEdit` — у вошедшего право «Основные
 *  настройки». */
export function SetsPage({ canEdit }: { canEdit: boolean }) {
  const [place, setPlace] = useState<Place>({ view: { at: 'list' }, line: null, visit: 0 });
  const visit = place.visit;
  const go = useCallback<Go>(
    (view, line = null, lateLine) => {
      setPlace((was) => {
        if (was.visit !== visit) {
          return lateLine === undefined ? was : { ...was, line: lateLine };
        }
        return { view, line, visit: was.visit + 1 };
      });
    },
    [visit],
  );
  const catalog = useQuery({
    queryKey: [...SETS_KEY, 'catalog'],
    queryFn: ({ signal }) => getCatalog({ signal }),
  });
  const reading = useReading(catalog);
  return (
    <Container component="section" pt="xl" aria-labelledby={TITLE_ID}>
      <Title order={2} id={TITLE_ID}>
        {SAY.title}
      </Title>
      {place.line === null ? null : (
        <Text role="status" mt="sm">
          {place.line}
        </Text>
      )}
      <Stale {...reading} />
      {catalog.data === undefined ? (
        <Asking asking={SAY.asking} retry={SAY.retry} {...reading} />
      ) : (
        <Here
          key={place.visit}
          view={place.view}
          catalog={catalog.data}
          canEdit={canEdit}
          go={go}
        />
      )}
    </Container>
  );
}
