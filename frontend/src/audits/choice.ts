// Отборы экрана «Аудиты» чистыми функциями (Ч3.12г1): что выбрано, статусы вида и строки списка
// «Набор». Невыбранное — пустой список статусов и `null`: параметра запроса оно не даёт.
import type { AuditFilters, AuditMode, AuditStatus, AuditView } from '../api/audits';
import type { SetItem } from '../api/sets';
import { words } from '../words';

export const NO_FILTERS: AuditFilters = { status: [], mode: null, set: null };

export const MODES: readonly AuditMode[] = ['urgent', 'economy'];

/** Статусы вида: код чужого вида сервер отвергает. Порядок — экрана и запроса. */
export const STATUSES_OF: Readonly<Record<AuditView, readonly AuditStatus[]>> = {
  current: ['running', 'queued', 'paused', 'review', 'failed'],
  finished: ['done', 'cancelled'],
};

export const isFiltered = ({ status, mode, set }: AuditFilters): boolean =>
  status.length > 0 || mode !== null || set !== null;

/** Режим из значения списка; пустое и незнакомое — «все режимы». */
export const modeOf = (value: string): AuditMode | null =>
  MODES.find((mode) => mode === value) ?? null;

/** Отборы с отмеченными статусами — в порядке вида, а не нажатий: тот же выбор — тот же запрос. */
export const withStatuses = (
  view: AuditView,
  filters: AuditFilters,
  picked: readonly string[],
): AuditFilters => ({
  ...filters,
  status: STATUSES_OF[view].filter((status) => picked.includes(status)),
});

export interface Choice {
  value: string;
  label: string;
}

/** Строки списка «Набор»: «Все наборы», затем наборы в порядке сервера, архив — с пометкой. Набора
 *  в состоянии «черновик» нет: он ни разу не публиковался, и аудитов у него быть не может. */
export function setChoices(items: readonly SetItem[] = []): Choice[] {
  const published = items.filter(({ status }) => status !== 'draft');
  return [
    { value: '', label: words.audits.filters.allSets },
    ...published.map(({ id, name, status }) => ({
      value: String(id),
      label: status === 'archived' ? words.audits.filters.archived(name) : name,
    })),
  ];
}
