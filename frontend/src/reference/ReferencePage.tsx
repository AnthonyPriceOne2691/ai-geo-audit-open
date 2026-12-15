// Экран «Справочник проверок» (Ч2.4, A1650–A1661): активная редакция — номер, откуда она и дата,
// таблица по месту; карточка проверки по коду; правка — тому, у кого право «Основные настройки».
// До первого ответа — «Спрашиваем справочник…»; сбой — словами клиента и «Повторить»; пока едет
// повтор, на экране прежний ответ (`UI_RULES.md`, «Отказы на экране»). Не вышло перечитать — прежняя
// таблица и «Не обновилось…» над ней.
import { Button, Container, Text, Title } from '@mantine/core';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { useReading, type Reading } from '../api/failure';
import { getReference, REFERENCE_KEY, type Reference, type Revision } from '../api/reference';
import { Stale } from '../theme/refusal';
import { words } from '../words';

import { CheckCardView } from './CheckCardView';
import { problemsOf } from './edit';
import { EditBar } from './EditBar';
import { ReferenceTable } from './ReferenceTable';
import { useEditing } from './useEditing';

const SAY = words.reference;
const TITLE_ID = 'reference-title';
const STAMP = new Intl.DateTimeFormat('ru', { dateStyle: 'short', timeStyle: 'short' });

/** Дата файла `ГГГГ-ММ-ДД` — как есть, без часового пояса: это дата, а не миг. */
const dayOf = (date: string): string => date.split('-').reverse().join('.');

/** Редакция словами: номер, откуда и когда; у файла без даты — миг загрузки. */
function revisionLine(revision: Revision): string {
  const stamp = STAMP.format(new Date(revision.created_at));
  const source =
    revision.source === 'edit'
      ? SAY.fromEdit(stamp)
      : SAY.fromFile(revision.source_date === null ? stamp : dayOf(revision.source_date));
  return `${SAY.revision(revision.number)} · ${source}`;
}

function Asking({ failure, waiting, loading, onRetry }: Reading) {
  return (
    <>
      <Text role="status" mt="sm">
        {failure ?? SAY.asking}
      </Text>
      {failure === null ? null : (
        <Button mt="sm" loading={loading} disabled={waiting} onClick={onRetry}>
          {SAY.retry}
        </Button>
      )}
    </>
  );
}

function Loaded({
  reference,
  revision,
  canEdit,
}: {
  reference: Reference;
  revision: Revision;
  canEdit: boolean;
}) {
  const editing = useEditing(revision.number);
  const [open, setOpen] = useState<string | null>(null);
  const problems = problemsOf(editing.edits, reference.checks, reference.words.unit);
  const ready = editing.edits.size > 0 && problems.size === 0;
  return (
    <>
      <Text mt="xs" c="dimmed">
        {revisionLine(revision)}
      </Text>
      {open === null ? null : (
        <CheckCardView key={open} code={open} onClose={() => setOpen(null)} />
      )}
      {canEdit ? <EditBar editing={editing} ready={ready} /> : null}
      <ReferenceTable
        reference={reference}
        editing={editing}
        problems={problems}
        onOpen={setOpen}
      />
    </>
  );
}

function Body({
  data,
  reading,
  canEdit,
}: {
  data: Reference | undefined;
  reading: Reading;
  canEdit: boolean;
}) {
  if (data === undefined) return <Asking {...reading} />;
  if (data.revision === null) {
    return (
      <Text role="status" mt="sm">
        {SAY.notLoaded}
      </Text>
    );
  }
  return <Loaded reference={data} revision={data.revision} canEdit={canEdit} />;
}

/** Раздел справочника — область с именем заголовка; `canEdit` — у вошедшего право «Основные
 *  настройки». */
export function ReferencePage({ canEdit }: { canEdit: boolean }) {
  const query = useQuery({
    queryKey: REFERENCE_KEY,
    queryFn: ({ signal }) => getReference({ signal }),
  });
  const reading = useReading(query);
  return (
    <Container component="section" pt="xl" aria-labelledby={TITLE_ID}>
      <Title order={2} id={TITLE_ID}>
        {SAY.title}
      </Title>
      <Stale {...reading} />
      <Body data={query.data} reading={reading} canEdit={canEdit} />
    </Container>
  );
}
