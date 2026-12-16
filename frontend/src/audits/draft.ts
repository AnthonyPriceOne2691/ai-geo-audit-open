// Черновик формы создания аудита и запомненный запрос (Ч3.11б): только в памяти модуля — переживают
// уход со страницы и возврат, умирают с вкладкой; в хранилище браузера не пишутся (слово владельца
// 14.12). Стираются вместе одним вызовом `clearDraft`; черновик держит вход, под которым введён
// (`claimDraft`). Неизвестный исход запомненного запроса — рядом с ним: возврат на форму показывает
// те же слова и тот же срок повтора.
import { EMPTY_DRAFT, type Draft } from './form';

/** Запрос, исход которого ещё не известен: ключ `Idempotency-Key` и тело побайтно. */
export interface Pending {
  readonly key: string;
  readonly body: string;
}

/** Неизвестный исход запомненного запроса: слова ответа, неизвестно ли, создан ли аудит, срок повтора. */
export interface Unsure {
  readonly text: string;
  readonly unknown: boolean;
  readonly until: number;
}

let draft: Draft = EMPTY_DRAFT;
let pending: Pending | null = null;
/** Исход запомненного запроса; `null` — запрос в пути или ушли, пока он был в пути. */
let unsure: Unsure | null = null;
/** Вход (`loginOf`), под которым введён черновик; `null` — пропуска не было. */
let owner: string | null = null;

export const readDraft = (): Draft => draft;

/** Запомненный запрос — для «Повторить запрос»; `null` — повторять нечего. */
export const remembered = (): Pending | null => pending;

/** Исход запомненного запроса — для возврата на форму; `null` — его нет. */
export const lastUnsure = (): Unsure | null => unsure;

/**
 * Ответ на запомненный запрос с неизвестным исходом — `said`; запрос снова ушёл — `null`. Пишется,
 * только если это тот же запрос: ответ прежнего на новый не ложится.
 */
export function noteUnsure(sent: Pending, said: Unsure | null): void {
  if (pending === sent) unsure = said;
}

/** Правка поля: запомненное снимается — следующее нажатие «Запустить» уйдёт с новым ключом. */
export function writeDraft(next: Draft): void {
  draft = next;
  pending = null;
  unsure = null;
}

/** Нажатие «Запустить»: всегда новый ключ; ключ и тело запоминаются до известного исхода. */
export function launch(body: string, newKey: () => string = () => crypto.randomUUID()): Pending {
  pending = { key: newKey(), body };
  unsure = null;
  return pending;
}

/**
 * Исход известен: запомненное снимается, только если это тот же запрос. Ответ на запрос, после
 * которого черновик стёрли или ушёл новый запрос, нынешнего не трогает.
 */
export function settle(sent: Pending): void {
  if (pending !== sent) return;
  pending = null;
  unsure = null;
}

/** Создан аудит, выход, вход другой учёткой, 403 входа, «Очистить форму»: стереть всё. */
export function clearDraft(): void {
  draft = EMPTY_DRAFT;
  pending = null;
  unsure = null;
}

/**
 * Черновик — под входом `login` (`loginOf`). Введён под другим — стереть всё: выход, вход другой
 * учёткой и вход той же учёткой заново дают другой вход. Под тем же — цел: продление меняет лишь
 * токен, а поздний отказ прежней учётки чистит кэш ворот, но черновика новой учётки не трогает.
 */
export function claimDraft(login: string | null): void {
  if (login === owner) return;
  clearDraft();
  owner = login;
}
