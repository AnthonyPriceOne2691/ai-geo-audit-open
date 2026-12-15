// Ячейка «Статус» экрана «Аудиты» (Ч3.12а2, A802, A811): метка словом и цветом, под ней по порядку
// — этап, полоса хода и «N %», место в очереди, пауза по лимиту, возврат после зависания. Метка и
// полоса — свои элементы на токенах: у `Badge` и `Progress` библиотеки белые цвета мимо токенов.
import { Text } from '@mantine/core';
import type { ReactNode } from 'react';

import type { AuditItem, AuditStatus } from '../api/audits';
import { cssVar } from '../theme/tokens';
import { words } from '../words';

import { DASH } from './format';

/** Статус → цвет: текст метки и её подложка — токены темы. Лазурь «в работе» — исключение,
 *  записанное в `UI_RULES.md`. */
const PAINT: Readonly<Record<AuditStatus, readonly [text: string, back: string]>> = {
  queued: ['faint', 'sunken'],
  running: ['accent', 'tint'],
  paused: ['warn', 'warnTint'],
  review: ['warn', 'warnTint'],
  done: ['ok', 'okTint'],
  cancelled: ['faint', 'sunken'],
  failed: ['crit', 'critTint'],
};

/** Ход у «в работе» и «на паузе» виден всегда: процента нет — прочерк вместо полосы. */
const PROGRESS_ALWAYS: readonly AuditStatus[] = ['running', 'paused'];

const Line = ({ children }: { children: ReactNode }) => <Text fz="sm">{children}</Text>;

function Label({ status }: { status: AuditStatus }) {
  const [text, back] = PAINT[status];
  return (
    <Text
      span
      display="inline-block"
      fz="sm"
      fw={600}
      px="xs"
      py={4}
      style={{
        color: cssVar(text),
        backgroundColor: cssVar(back),
        borderRadius: cssVar('radiusControl'),
      }}
    >
      {words.audits.statuses[status]}
    </Text>
  );
}

/** Полоса хода: заливка шириной в процентах на `sunken`, лазурь — только у «в работе». */
function Bar({ item, progress }: { item: AuditItem; progress: number }) {
  const fill = item.status === 'running' ? 'accent' : 'soft';
  return (
    <Text component="div" fz="sm">
      <span
        role="progressbar"
        aria-label={words.audits.progress(item.id)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={progress}
        style={{
          display: 'inline-block',
          width: '6rem',
          height: '0.375rem',
          verticalAlign: 'middle',
          overflow: 'hidden',
          backgroundColor: cssVar('sunken'),
          borderRadius: cssVar('radiusControl'),
        }}
      >
        <span
          style={{
            display: 'block',
            width: `${progress}%`,
            height: '100%',
            backgroundColor: cssVar(fill),
          }}
        />
      </span>{' '}
      <span>{words.audits.percent(progress)}</span>
    </Text>
  );
}

function Progress({ item }: { item: AuditItem }) {
  if (item.progress !== null) return <Bar item={item} progress={item.progress} />;
  return PROGRESS_ALWAYS.includes(item.status) ? <Line>{DASH}</Line> : null;
}

/** Этап: у «в работе» — всегда (названия нет — прочерк), у прочих — если название есть. */
function stageText({ status, stage }: AuditItem): string | null {
  const title = stage?.title ?? null;
  return status === 'running' ? (title ?? DASH) : title;
}

/** Ячейка «Статус»: место сервер шлёт только у «в очереди», причину паузы — только у паузы. */
export function StatusCell({ item }: { item: AuditItem }) {
  const stage = stageText(item);
  return (
    <>
      <Label status={item.status} />
      {stage !== null && <Line>{stage}</Line>}
      <Progress item={item} />
      {item.place !== null && <Line>{words.audits.place(item.place)}</Line>}
      {item.pause_reason === 'limit' && <Line>{words.audits.byLimit}</Line>}
      {item.after_hang && <Line>{words.audits.afterHang}</Line>}
    </>
  );
}
