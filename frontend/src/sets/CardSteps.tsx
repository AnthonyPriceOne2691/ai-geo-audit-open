// Шаги карточки набора (A1683, A1687–A1689): «Изменить состав»; «Опубликовать» и «Удалить
// черновик» — с подтверждением номерами; «В архив» — с подтверждением по номеру активной, при
// черновике выключена с подписью, у «Все проверки» её нет; «Копировать» — имя по правилам сборки,
// с опубликованной версии; «Изменить описание» — без новой версии. Пока шаг в пути или идёт срок
// повтора — кнопки шагов не нажимаются.
import { Button, Group, Paper, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { useState } from 'react';

import { useWaiting } from '../api/failure';
import {
  archiveSet,
  copySet,
  describeSet,
  discardDraft,
  publishDraft,
  type Catalog,
  type SetCard,
} from '../api/sets';
import { words } from '../words';

import {
  activeNumber,
  copySource,
  descriptionProblem,
  draftOf,
  draftSign,
  nameProblem,
  saveSign,
  wholeOnDiscard,
} from './compose';
import { placeOf, StepRefusal, useSteps, type Go, type Steps } from './steps';

const SAY = words.sets;

type Panel =
  | { kind: 'confirm'; text: string; act: () => void }
  | { kind: 'copy' }
  | { kind: 'describe' };

/** Что нужно кнопкам и панелям шага. */
interface Ctx {
  card: SetCard;
  steps: Steps;
  lock: boolean;
  open: (panel: Panel) => void;
  close: () => void;
}

function DraftButtons({ ctx }: { ctx: Ctx }) {
  const { card, steps, lock, open } = ctx;
  const draft = draftOf(card);
  const sign = draftSign(card);
  if (draft === undefined || sign === null) return null;
  const publish = (): void => steps.step(() => publishDraft(card.id, sign), placeOf);
  const discard = (): void => steps.step(() => discardDraft(card.id, sign), placeOf);
  const publishText = SAY.confirmPublish(draft.number, activeNumber(card));
  const discardText = SAY.confirmDiscard(draft.number, wholeOnDiscard(card));
  return (
    <>
      <Button
        disabled={lock}
        onClick={() => open({ kind: 'confirm', text: publishText, act: publish })}
      >
        {SAY.publish}
      </Button>
      <Button
        disabled={lock}
        onClick={() => open({ kind: 'confirm', text: discardText, act: discard })}
      >
        {SAY.discard}
      </Button>
    </>
  );
}

function ArchiveButton({ ctx }: { ctx: Ctx }) {
  const { card, steps, lock, open } = ctx;
  const active = activeNumber(card);
  if (active === null) return null;
  const blockedByDraft = draftOf(card) !== undefined;
  const archive = (): void => steps.step(() => archiveSet(card.id, active), placeOf);
  return (
    <Stack gap={2}>
      <Button
        disabled={lock || blockedByDraft}
        onClick={() => open({ kind: 'confirm', text: SAY.confirmArchive(active), act: archive })}
      >
        {SAY.archive}
      </Button>
      {blockedByDraft ? (
        <Text size="sm" c="dimmed">
          {SAY.archiveBlocked}
        </Text>
      ) : null}
    </Stack>
  );
}

function StepButtons({ ctx, loaded, go }: { ctx: Ctx; loaded: boolean; go: Go }) {
  const { card, lock, open } = ctx;
  const custom = card.kind === 'custom';
  return (
    <Group mt="md" gap="sm" align="flex-start">
      {custom && loaded && saveSign(card) !== null ? (
        <Button disabled={lock} onClick={() => go({ at: 'build', id: card.id })}>
          {SAY.editCodes}
        </Button>
      ) : null}
      {custom ? <DraftButtons ctx={ctx} /> : null}
      {custom ? <ArchiveButton ctx={ctx} /> : null}
      {loaded && copySource(card) !== null ? (
        <Button disabled={lock} onClick={() => open({ kind: 'copy' })}>
          {SAY.copy}
        </Button>
      ) : null}
      {custom ? (
        <Button disabled={lock} onClick={() => open({ kind: 'describe' })}>
          {SAY.editDescription}
        </Button>
      ) : null}
    </Group>
  );
}

/** Кнопки панели: шаг (в загрузке, пока в пути) и «Отменить». */
function PanelButtons({
  ctx,
  label,
  ready,
  act,
}: {
  ctx: Ctx;
  label: string;
  ready: boolean;
  act: () => void;
}) {
  return (
    <Group mt="sm" gap="sm">
      <Button
        variant="filled"
        disabled={!ready || ctx.lock}
        loading={ctx.steps.pending}
        onClick={act}
      >
        {label}
      </Button>
      <Button disabled={ctx.steps.pending} onClick={ctx.close}>
        {SAY.cancel}
      </Button>
    </Group>
  );
}

function CopyPanel({ ctx }: { ctx: Ctx }) {
  const [name, setName] = useState('');
  const [touched, setTouched] = useState(false);
  const source = copySource(ctx.card);
  const problem = nameProblem(name);
  if (source === null) return null;
  const copy = (): void => ctx.steps.step(() => copySet(source.version_id, name.trim()), placeOf);
  return (
    <>
      <TextInput
        label={SAY.copyName}
        value={name}
        error={touched ? problem : null}
        disabled={ctx.steps.pending}
        onChange={(event) => {
          setTouched(true);
          setName(event.currentTarget.value);
        }}
      />
      <PanelButtons ctx={ctx} label={SAY.makeCopy} ready={problem === null} act={copy} />
    </>
  );
}

function DescribePanel({ ctx }: { ctx: Ctx }) {
  const [text, setText] = useState(ctx.card.description);
  const problem = descriptionProblem(text);
  const save = (): void => ctx.steps.step(() => describeSet(ctx.card.id, text), placeOf);
  return (
    <>
      <Textarea
        label={SAY.description}
        value={text}
        error={problem}
        autosize
        minRows={2}
        disabled={ctx.steps.pending}
        onChange={(event) => setText(event.currentTarget.value)}
      />
      <PanelButtons ctx={ctx} label={SAY.saveDescription} ready={problem === null} act={save} />
    </>
  );
}

function PanelView({ panel, ctx }: { panel: Panel; ctx: Ctx }) {
  return (
    <Paper withBorder mt="sm" p="sm">
      {panel.kind === 'confirm' ? (
        <>
          <Text>{panel.text}</Text>
          <PanelButtons ctx={ctx} label={SAY.confirm} ready act={panel.act} />
        </>
      ) : null}
      {panel.kind === 'copy' ? <CopyPanel ctx={ctx} /> : null}
      {panel.kind === 'describe' ? <DescribePanel ctx={ctx} /> : null}
    </Paper>
  );
}

export function CardSteps({ card, catalog, go }: { card: SetCard; catalog: Catalog; go: Go }) {
  const steps = useSteps(go, { at: 'card', id: card.id });
  const { blocked } = useWaiting(steps.refused);
  const [panel, setPanel] = useState<Panel | null>(null);
  const ctx: Ctx = {
    card,
    steps,
    lock: steps.pending || blocked,
    open: (next) => {
      steps.dismiss();
      setPanel(next);
    },
    close: () => setPanel(null),
  };
  return (
    <>
      <StepButtons ctx={ctx} loaded={catalog.revision !== null} go={go} />
      {panel === null ? null : <PanelView panel={panel} ctx={ctx} />}
      <StepRefusal steps={steps} />
    </>
  );
}
