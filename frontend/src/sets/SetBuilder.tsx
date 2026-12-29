// Сборка набора галочками (A1684–A1687): проверки по блокам — галочка блока отмечает и снимает весь
// блок, у части — среднее положение; метрики с пометкой «входит в GEO Score»; проверки выдачи;
// вариант моделей, у нового набора — «базовый». Счёт отмеченного и слово блока AI-видимости — сразу.
// До отправки: имя, описание и состав по правилам слоя данных; нарушение — подпись под полем,
// «Сохранить черновик» не нажимается. Новый набор — черновиком 1, свой — черновик со знаком той
// версии, которую видел человек. Код версии, которого нет в справочнике, — своей галочкой: снять его
// можно, отметить новый такой — нельзя.
import {
  Button,
  Checkbox,
  Group,
  Radio,
  Stack,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core';
import { useId, useState, type ReactNode } from 'react';

import { useReading, useWaiting } from '../api/failure';
import { createSet, saveDraft, type Catalog, type Models, type SetCard } from '../api/sets';
import { Asking, Stale } from '../theme/refusal';
import { words } from '../words';

import {
  aiBlockOf,
  blocksOf,
  codesProblem,
  createBody,
  descriptionProblem,
  draftBody,
  markedOf,
  nameProblem,
  partsOf,
  saveSign,
  startOf,
  tickOf,
  type Sign,
  withBlock,
  withCode,
} from './compose';
import { AiLine } from './parts';
import { SetCardView } from './SetCard';
import { placeOf, StepRefusal, useSteps, type Go, type Steps } from './steps';
import { useSet } from './useSet';

const SAY = words.sets;

type Chosen = ReadonlySet<string>;

/** Галочка метрики; пометка «входит в GEO Score» — описанием поля: Mantine 8 его не связывает. */
function MetricTick({
  metric,
  chosen,
  put,
}: {
  metric: Catalog['metrics'][number];
  chosen: Chosen;
  put: (next: Chosen) => void;
}) {
  const id = useId();
  const mark = metric.in_geo_score ? id : undefined;
  return (
    <Checkbox
      label={metric.name}
      description={mark === undefined ? undefined : <span id={mark}>{SAY.inGeoScore}</span>}
      aria-describedby={mark}
      checked={chosen.has(metric.code)}
      onChange={() => put(withCode(metric.code, chosen))}
    />
  );
}

function Ticks({
  catalog,
  chosen,
  put,
}: {
  catalog: Catalog;
  chosen: Chosen;
  put: (next: Chosen) => void;
}) {
  return (
    <Stack gap="xs" mt="md">
      <Title order={4}>{SAY.checksTitle}</Title>
      {blocksOf(catalog.checks).map(({ block, checks }) => {
        const codes = checks.map((check) => check.code);
        const tick = tickOf(codes, chosen);
        return (
          <Stack key={block} gap={4}>
            <Checkbox
              label={block}
              checked={tick === 'all'}
              indeterminate={tick === 'some'}
              onChange={() => put(withBlock(codes, chosen))}
            />
            {checks.map((check) => (
              <Checkbox
                key={check.code}
                ml="lg"
                label={`${check.code} · ${check.name}`}
                checked={chosen.has(check.code)}
                onChange={() => put(withCode(check.code, chosen))}
              />
            ))}
          </Stack>
        );
      })}
      <Title order={4}>{SAY.metricsTitle}</Title>
      {catalog.metrics.map((metric) => (
        <MetricTick key={metric.code} metric={metric} chosen={chosen} put={put} />
      ))}
      <Title order={4}>{SAY.answersTitle}</Title>
      {catalog.answers.map((answer) => (
        <Checkbox
          key={answer.code}
          label={answer.name}
          checked={chosen.has(answer.code)}
          onChange={() => put(withCode(answer.code, chosen))}
        />
      ))}
    </Stack>
  );
}

/** Коды версии вне справочника — галочками: снять их можно, пока сервис их не отклонил. */
function StrangerTicks({
  strangers,
  chosen,
  put,
}: {
  strangers: readonly string[];
  chosen: Chosen;
  put: (next: Chosen) => void;
}) {
  if (strangers.length === 0) return null;
  return (
    <Stack gap="xs" mt="md">
      <Title order={4}>{SAY.strangersTitle}</Title>
      {strangers.map((code) => (
        <Checkbox
          key={code}
          label={SAY.stranger(code)}
          checked={chosen.has(code)}
          onChange={() => put(withCode(code, chosen))}
        />
      ))}
    </Stack>
  );
}

/** Имя и описание нового набора; подпись имени — после первой правки поля. */
function Naming({ fields }: { fields: ReturnType<typeof useNaming> }) {
  return (
    <>
      <TextInput
        mt="sm"
        label={SAY.name}
        value={fields.name}
        error={fields.touched ? fields.nameProblem : null}
        onChange={(event) => fields.setName(event.currentTarget.value)}
      />
      <Textarea
        mt="sm"
        label={SAY.description}
        value={fields.description}
        error={fields.descriptionProblem}
        autosize
        minRows={2}
        onChange={(event) => fields.setDescription(event.currentTarget.value)}
      />
    </>
  );
}

function useNaming() {
  const [name, setNameText] = useState('');
  const [touched, setTouched] = useState(false);
  const [description, setDescription] = useState('');
  return {
    name,
    touched,
    description,
    setName: (value: string) => {
      setTouched(true);
      setNameText(value);
    },
    setDescription,
    nameProblem: nameProblem(name),
    descriptionProblem: descriptionProblem(description),
  };
}

function Tally({ catalog, chosen }: { catalog: Catalog; chosen: Chosen }) {
  const problem = codesProblem(chosen);
  return (
    <>
      <Text role="status" mt="md">
        {SAY.marked(
          markedOf(catalog.checks, chosen),
          markedOf(catalog.metrics, chosen),
          markedOf(catalog.answers, chosen),
        )}
      </Text>
      <AiLine ai={aiBlockOf(chosen, catalog.metrics)} />
      {problem === null ? null : <Text c="dimmed">{problem}</Text>}
    </>
  );
}

/** Отметки и вариант моделей сборки — с начального состояния. */
function useDraft(start: { chosen: Chosen; models: Models }) {
  const [chosen, setChosen] = useState<Chosen>(start.chosen);
  const [models, setModels] = useState<Models>(start.models);
  return { chosen, setChosen, models, setModels };
}

type Draft = ReturnType<typeof useDraft>;

/** Общая часть сборки: галочки, вариант моделей, счёт, кнопки шага и отказ. */
function Form({
  catalog,
  draft,
  strangers = [],
  steps,
  ready,
  save,
  back,
  children,
}: {
  catalog: Catalog;
  draft: Draft;
  strangers?: readonly string[];
  steps: Steps;
  ready: boolean;
  save: () => void;
  back: () => void;
  children: ReactNode;
}) {
  const { blocked } = useWaiting(steps.refused);
  return (
    <>
      {children}
      <Ticks catalog={catalog} chosen={draft.chosen} put={draft.setChosen} />
      <StrangerTicks strangers={strangers} chosen={draft.chosen} put={draft.setChosen} />
      <Radio.Group
        mt="md"
        label={SAY.modelsLabel}
        description={SAY.modelsHint}
        inputWrapperOrder={['label', 'input', 'description', 'error']}
        value={draft.models}
        onChange={(value) => draft.setModels(value as Models)}
      >
        <Group mt="xs">
          <Radio value="base" label={SAY.models.base} />
          <Radio value="lite" label={SAY.models.lite} />
        </Group>
      </Radio.Group>
      <Tally catalog={catalog} chosen={draft.chosen} />
      <Text mt="xs">{SAY.draftHidden}</Text>
      <Group mt="md" gap="sm">
        <Button
          variant="filled"
          disabled={!ready || blocked}
          loading={steps.pending}
          onClick={save}
        >
          {SAY.saveDraft}
        </Button>
        <Button disabled={steps.pending} onClick={back}>
          {SAY.cancel}
        </Button>
      </Group>
      <StepRefusal steps={steps} />
    </>
  );
}

/** Новый набор: имя, описание и состав — черновиком 1; «Отменить» — к списку. */
function NewBuilder({ catalog, go }: { catalog: Catalog; go: Go }) {
  const draft = useDraft({ chosen: new Set(), models: 'base' });
  const naming = useNaming();
  const steps = useSteps(go, { at: 'build', id: null });
  const ready =
    codesProblem(draft.chosen) === null &&
    naming.nameProblem === null &&
    naming.descriptionProblem === null;
  const body = createBody(naming.name, naming.description, draft.chosen, draft.models);
  return (
    <Form
      catalog={catalog}
      draft={draft}
      steps={steps}
      ready={ready}
      save={() => steps.step(() => createSet(body), placeOf)}
      back={() => go({ at: 'list' })}
    >
      <Naming fields={naming} />
    </Form>
  );
}

/** Свой набор: состав и вариант моделей — черновик со знаком той версии, что видел человек. */
function CardBuilder({
  card,
  sign,
  catalog,
  go,
  refreshDraft,
  refreshing,
}: {
  card: SetCard;
  sign: Sign;
  catalog: Catalog;
  go: Go;
  refreshDraft: () => void;
  refreshing: boolean;
}) {
  const start = startOf(card);
  const draft = useDraft(start);
  const steps = useSteps(go, { at: 'build', id: card.id }, refreshDraft);
  const conflict = steps.refused?.failure.kind === 'conflict';
  const body = draftBody(sign, draft.chosen, draft.models);
  return (
    <Form
      catalog={catalog}
      draft={draft}
      strangers={partsOf([...start.chosen], catalog).strangers}
      steps={refreshing && conflict ? { ...steps, refused: null } : steps}
      ready={!conflict && codesProblem(draft.chosen) === null}
      save={() => steps.step(() => saveDraft(card.id, body), placeOf)}
      back={() => go({ at: 'card', id: card.id })}
    >
      <Title order={3}>{card.name}</Title>
    </Form>
  );
}

/** Сборка своего набора: карточка из кэша; новый ответ с другим знаком — отметки с нуля. Без
 *  черновика и активной версии собирать не с чего: набор ушёл в архив по дороге — его карточка. */
function OwnBuilder({ id, catalog, go }: { id: number; catalog: Catalog; go: Go }) {
  const card = useSet(id);
  const reading = useReading(card);
  const [refreshing, setRefreshing] = useState(false);
  const [revision, setRevision] = useState(0);
  // После 409 оставляем форму на месте. При сбое повтором управляет Stale.
  const refreshDraft = (): void => {
    if (reading.waiting) return;
    setRefreshing(true);
    void card.refetch({ cancelRefetch: false }).then((result) => {
      if (!result.isSuccess) return;
      setRevision((value) => value + 1);
      setRefreshing(false);
    });
  };
  if (card.data === undefined) return <Asking asking={SAY.asking} retry={SAY.retry} {...reading} />;
  const sign = saveSign(card.data);
  if (sign === null) return <SetCardView id={id} catalog={catalog} canEdit go={go} />;
  return (
    <>
      {refreshing && reading.loading && reading.stale === null ? (
        <Text role="status" mt="sm">
          {SAY.asking}
        </Text>
      ) : null}
      <Stale {...reading} onRetry={refreshing ? refreshDraft : reading.onRetry} />
      <CardBuilder
        key={`${sign.join(':')}:${revision}`}
        card={card.data}
        sign={sign}
        catalog={catalog}
        go={go}
        refreshDraft={refreshDraft}
        refreshing={refreshing}
      />
    </>
  );
}

export function SetBuilder({ id, catalog, go }: { id: number | null; catalog: Catalog; go: Go }) {
  if (id === null) return <NewBuilder catalog={catalog} go={go} />;
  return <OwnBuilder id={id} catalog={catalog} go={go} />;
}
