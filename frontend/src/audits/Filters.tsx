// Ряд отборов экрана «Аудиты» (Ч3.12г1; A1897–A1907): «Статус» — флажками, «Режим» и «Набор» —
// списками, «Сбросить отборы» — когда выбран хоть один. Отборы хранит экран, здесь — только выбор.
// Список наборов не прочтён — «Набор» закрыт, рядом текст сбоя и повтор: таблице и прочим отборам
// это не мешает. Сбой перечитывания прежний список не убирает.
import { Button, Checkbox, NativeSelect } from '@mantine/core';
import type { UseQueryResult } from '@tanstack/react-query';
import { useRef } from 'react';

import type { AuditFilters, AuditView } from '../api/audits';
import type { SetItem } from '../api/sets';
import { words } from '../words';

import {
  type Choice,
  isFiltered,
  modeOf,
  MODES,
  NO_FILTERS,
  setChoices,
  STATUSES_OF,
  withStatuses,
} from './choice';
import classes from './queue.module.css';
import { Failure, useReading } from './states';

/** Классы `queue.module.css`: ряд, поле и флажки — на телефоне столбцом (A1907). */
const css = classes as Readonly<Record<'filters' | 'choice' | 'statuses', string>>;

const { columns, filters: labels, modes, statuses } = words.audits;

const MODE_CHOICES: Choice[] = [
  { value: '', label: labels.allModes },
  ...MODES.map((mode) => ({ value: mode, label: modes[mode] })),
];

interface FiltersProps {
  view: AuditView;
  filters: AuditFilters;
  sets: UseQueryResult<SetItem[]>;
  onFilters: (next: AuditFilters) => void;
}

export function Filters({ view, filters, sets, onFilters }: FiltersProps) {
  const { stale: failure, retry } = useReading(sets, 'sets');
  const group = useRef<HTMLDivElement>(null);
  const onSet = (value: string) =>
    onFilters({ ...filters, set: value === '' ? null : Number(value) });
  // Кнопка сброса исчезает вместе с нажатием: фокус — на первый отбор, а не на начало страницы.
  const onReset = () => {
    onFilters(NO_FILTERS);
    group.current?.querySelector('input')?.focus();
  };
  return (
    <div className={css.filters}>
      <Checkbox.Group
        ref={group}
        label={columns.status}
        value={[...filters.status]}
        onChange={(picked) => onFilters(withStatuses(view, filters, picked))}
      >
        <div className={css.statuses}>
          {STATUSES_OF[view].map((status) => (
            <Checkbox key={status} value={status} label={statuses[status]} />
          ))}
        </div>
      </Checkbox.Group>
      <NativeSelect
        className={css.choice}
        label={columns.mode}
        data={MODE_CHOICES}
        value={filters.mode ?? ''}
        onChange={(event) => onFilters({ ...filters, mode: modeOf(event.currentTarget.value) })}
      />
      <div className={css.choice}>
        <NativeSelect
          label={labels.set}
          data={setChoices(sets.data)}
          value={filters.set ?? ''}
          disabled={sets.data === undefined}
          onChange={(event) => onSet(event.currentTarget.value)}
        />
        {failure !== null && <Failure text={failure} {...retry} />}
      </div>
      {isFiltered(filters) && (
        <Button variant="default" onClick={onReset}>
          {labels.reset}
        </Button>
      )}
    </div>
  );
}
