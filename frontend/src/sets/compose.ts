// Сборка набора (A1684–A1687): блоки каталога и галочка блока, счёт отмеченного, слово блока
// AI-видимости, проверка имени, описания и состава до отправки, знак правки и тела шагов — по
// договору маршрутов наборов Ч2.3 и правилам слоя данных наборов.
import type { Catalog, Models, SetCard, SetItem, SetPage, SetVersion } from '../api/sets';
import { words } from '../words';

const NAME_LIMIT = 200;
const DESCRIPTION_LIMIT = 1000;
const CODES_LIMIT = 300;
const NEWLINE = 10;

export type Tick = 'all' | 'some' | 'none';
export type AiBlock = keyof typeof words.sets.aiBlock;
export type Sign = readonly [number, number];

type Check = Catalog['checks'][number];

export interface Block {
  block: string;
  checks: Check[];
}

export interface Parts {
  blocks: Block[];
  metrics: Catalog['metrics'];
  answers: Catalog['answers'];
  strangers: string[];
}

/** Проверки по блокам — блоки в порядке первого появления в каталоге, проверки — по месту. */
export function blocksOf(checks: readonly Check[]): Block[] {
  const blocks = new Map<string, Block>();
  for (const check of checks) {
    const found = blocks.get(check.block) ?? { block: check.block, checks: [] };
    found.checks.push(check);
    blocks.set(check.block, found);
  }
  return [...blocks.values()];
}

/** Галочка блока: все отмечены, часть или ни одной. */
export function tickOf(codes: readonly string[], chosen: ReadonlySet<string>): Tick {
  const marked = codes.filter((code) => chosen.has(code)).length;
  if (marked === 0) return 'none';
  return marked === codes.length ? 'all' : 'some';
}

/** Нажата галочка блока: отмеченный целиком блок снимается, иначе отмечается весь. */
export function withBlock(codes: readonly string[], chosen: ReadonlySet<string>): Set<string> {
  const next = new Set(chosen);
  const all = tickOf(codes, chosen) === 'all';
  for (const code of codes) {
    if (all) next.delete(code);
    else next.add(code);
  }
  return next;
}

/** Нажата галочка кода. */
export function withCode(code: string, chosen: ReadonlySet<string>): Set<string> {
  const next = new Set(chosen);
  if (next.has(code)) next.delete(code);
  else next.add(code);
  return next;
}

/** Отмечено из списка каталога: код не из каталога не считается. */
export function markedOf(items: readonly { code: string }[], chosen: ReadonlySet<string>): number {
  return items.filter((item) => chosen.has(item.code)).length;
}

/**
 * Блок AI-видимости — правилом слоя данных: все метрики каталога — «целиком», часть — «частично»,
 * ни одной — «нет в наборе». У «Все проверки» в составе все метрики — значит, «целиком».
 */
export function aiBlockOf(chosen: ReadonlySet<string>, metrics: Catalog['metrics']): AiBlock {
  const marked = markedOf(metrics, chosen);
  if (marked === 0) return 'absent';
  return marked === metrics.length ? 'whole' : 'part';
}

/** Состав версии для карточки: проверки по блокам, метрики, проверки выдачи и чужие коды. */
export function partsOf(codes: readonly string[], catalog: Catalog): Parts {
  const chosen = new Set(codes);
  const known = new Set(
    [...catalog.checks, ...catalog.metrics, ...catalog.answers].map((item) => item.code),
  );
  return {
    blocks: blocksOf(catalog.checks.filter((check) => chosen.has(check.code))),
    metrics: catalog.metrics.filter((metric) => chosen.has(metric.code)),
    answers: catalog.answers.filter((answer) => chosen.has(answer.code)),
    strangers: codes.filter((code) => !known.has(code)),
  };
}

function isControl(point: number, newline: boolean): boolean {
  if (newline && point === NEWLINE) return false;
  return point < 32 || (point >= 127 && point <= 159) || point === 0x2028 || point === 0x2029;
}

function hasControl(text: string, newline: boolean): boolean {
  return [...text].some((char) => isControl(char.codePointAt(0) ?? 0, newline));
}

/** Длина в знаках, как у сервиса: пара суррогатов — один знак. */
const lengthOf = (text: string): number => [...text].length;

/** Имя: без управляющих знаков, 1–200 знаков после обрезки пробелов. */
export function nameProblem(name: string): string | null {
  if (hasControl(name, false)) return words.sets.nameControl;
  const length = lengthOf(name.trim());
  return length >= 1 && length <= NAME_LIMIT ? null : words.sets.nameLength;
}

/** Описание: перевод строки можно, другие управляющие знаки — нет; до 1000 знаков. */
export function descriptionProblem(description: string): string | null {
  if (hasControl(description, true)) return words.sets.descriptionControl;
  return lengthOf(description) <= DESCRIPTION_LIMIT ? null : words.sets.descriptionLength;
}

/** Состав: хотя бы один код и не больше 300. */
export function codesProblem(chosen: ReadonlySet<string>): string | null {
  if (chosen.size === 0) return words.sets.noCodes;
  return chosen.size <= CODES_LIMIT ? null : words.sets.tooManyCodes;
}

function versionOf(card: SetCard, status: SetVersion['status']): SetVersion | undefined {
  return card.versions.find((version) => version.status === status);
}

const signOf = (version: SetVersion | undefined): Sign | null =>
  version ? [version.version_id, version.saves] : null;

/** Знак сохранения черновика: черновика, а без него — активной версии. */
export const saveSign = (card: SetCard): Sign | null =>
  signOf(versionOf(card, 'draft') ?? versionOf(card, 'active'));

/** Знак публикации и удаления черновика — только черновика. */
export const draftSign = (card: SetCard): Sign | null => signOf(versionOf(card, 'draft'));

/** Черновик набора, если он есть. */
export const draftOf = (card: SetCard): SetVersion | undefined => versionOf(card, 'draft');

/** Номер активной версии — знак архива. */
export const activeNumber = (card: SetCard): number | null =>
  versionOf(card, 'active')?.number ?? null;

/** С чего начинается правка состава: черновик, иначе активная, иначе последняя показанная. */
export function startOf(card: SetCard): { chosen: Set<string>; models: Models } {
  const base = versionOf(card, 'draft') ?? versionOf(card, 'active') ?? card.versions.at(-1);
  return { chosen: new Set(base?.codes ?? []), models: base?.platform_models ?? 'base' };
}

const sorted = (chosen: ReadonlySet<string>): string[] => [...chosen].sort();

/** Тело создания набора: имя без пробелов по краям, коды по алфавиту. */
export const createBody = (
  name: string,
  description: string,
  chosen: ReadonlySet<string>,
  models: Models,
) => ({ name: name.trim(), description, codes: sorted(chosen), platform_models: models });

/** Тело сохранения черновика: знак той версии, которую видел человек. */
export const draftBody = (expected: Sign, chosen: ReadonlySet<string>, models: Models) => ({
  expected: [...expected],
  codes: sorted(chosen),
  platform_models: models,
});

/** Строки списка по страницам — без повторов: набор, что съехал на следующую страницу, — один раз. */
export function rowsOf(pages: readonly SetPage[]): SetItem[] {
  const seen = new Map<number, SetItem>();
  for (const item of pages.flatMap((page) => page.items)) {
    if (!seen.has(item.id)) seen.set(item.id, item);
  }
  return [...seen.values()];
}

/** Сдвиг следующей страницы — сколько строк уже пришло; всё пришло или страница пуста — конец. */
export function nextOffset(pages: readonly SetPage[]): number | undefined {
  const last = pages.at(-1);
  const loaded = pages.reduce((sum, page) => sum + page.items.length, 0);
  return last !== undefined && last.items.length > 0 && loaded < last.total ? loaded : undefined;
}

/** Состояние набора словами (A1680). */
export function statusWord(item: SetItem): string {
  const { status } = words.sets;
  if (item.status !== 'active') return status[item.status];
  return item.draft === null ? status.active : status.activeWithDraft(item.draft.number);
}

/** Своих наборов нет: всего один, и это «Все проверки». */
export const onlyAllChecks = (rows: readonly SetItem[], total: number): boolean =>
  total <= 1 && rows.every((row) => row.kind === 'all_checks');

/** Версии карточки: активная и черновик; без них — последняя архивная (A1682). */
export function shownVersions(card: SetCard): SetVersion[] {
  const live = card.versions.filter((version) => version.status !== 'archived');
  const last = card.versions.at(-1);
  return live.length > 0 || last === undefined ? live : [last];
}

/** С чего копировать: активная, без неё — последняя архивная; у черновика копии нет (A1689). */
export function copySource(card: SetCard): SetVersion | null {
  const published = card.versions.filter((version) => version.status !== 'draft');
  return versionOf(card, 'active') ?? published.at(-1) ?? null;
}

/** Набор удалится целиком с черновиком: опубликованных версий нет (A1688). */
export const wholeOnDiscard = (card: SetCard): boolean =>
  card.versions.every((version) => version.status === 'draft');
