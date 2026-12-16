// Состав версии набора (A1682, A1685): версия с номером, датой и вариантом моделей; проверки по
// блокам с названиями из каталога, метрики и проверки выдачи; код вне каталога — кодом с пометкой;
// счёт «проверок X из Y» и слово блока AI-видимости с подписью про GEO Score.
import { List, Paper, Text, Title } from '@mantine/core';

import type { Catalog, SetVersion } from '../api/sets';
import { words } from '../words';

import { aiBlockOf, markedOf, partsOf, type AiBlock, type Parts } from './compose';

const SAY = words.sets;
const DAY = new Intl.DateTimeFormat('ru', { dateStyle: 'short' });

/** Слово блока AI-видимости; не целиком — подпись: GEO Score в аудите не будет (A1685). */
export function AiLine({ ai }: { ai: AiBlock }) {
  return (
    <>
      <Text mt="xs">{SAY.aiLine(SAY.aiBlock[ai])}</Text>
      {ai === 'whole' ? null : <Text c="dimmed">{SAY.noGeoScore}</Text>}
    </>
  );
}

function Listed({ title, lines }: { title: string; lines: readonly string[] }) {
  if (lines.length === 0) return null;
  return (
    <>
      <Text mt="xs" fw={600}>
        {title}
      </Text>
      <List>
        {lines.map((line) => (
          <List.Item key={line}>{line}</List.Item>
        ))}
      </List>
    </>
  );
}

const named = (item: { code: string; name: string }): string => `${item.code} · ${item.name}`;

function Composition({ parts }: { parts: Parts }) {
  return (
    <>
      {parts.blocks.map((block) => (
        <Listed key={block.block} title={block.block} lines={block.checks.map(named)} />
      ))}
      <Listed title={SAY.metricsTitle} lines={parts.metrics.map((metric) => metric.name)} />
      <Listed title={SAY.answersTitle} lines={parts.answers.map((answer) => answer.name)} />
      <Listed title={SAY.strangersTitle} lines={parts.strangers.map(SAY.stranger)} />
    </>
  );
}

/** Когда версия опубликована или ушла в архив; у черновика дат нет. */
function datesOf(version: SetVersion): string | null {
  if (version.archived_at !== null)
    return SAY.archivedAt(DAY.format(new Date(version.archived_at)));
  if (version.published_at !== null)
    return SAY.published(DAY.format(new Date(version.published_at)));
  return null;
}

export function VersionView({ version, catalog }: { version: SetVersion; catalog: Catalog }) {
  const chosen = new Set(version.codes);
  const dates = datesOf(version);
  return (
    <Paper withBorder mt="md" p="sm">
      <Title
        order={3}
        size="h4"
      >{`${SAY.version(version.number)} · ${SAY.versionStatus[version.status]}`}</Title>
      {dates === null ? null : <Text c="dimmed">{dates}</Text>}
      <Text>{SAY.modelsLine(SAY.models[version.platform_models])}</Text>
      {version.status === 'draft' ? <Text>{SAY.draftHidden}</Text> : null}
      <Text mt="xs">{SAY.checksOf(markedOf(catalog.checks, chosen), catalog.checks.length)}</Text>
      <AiLine ai={aiBlockOf(chosen, catalog.metrics)} />
      <Composition parts={partsOf(version.codes, catalog)} />
    </Paper>
  );
}
