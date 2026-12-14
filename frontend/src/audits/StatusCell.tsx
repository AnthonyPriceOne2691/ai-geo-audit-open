// Ячейка «Статус» (Ч3.12а2) — заглушка красного коммита: ничего не рисует. Метку, этап, полосу хода,
// место, лимит и пометку после зависания кладёт зелёный (L170).
import type { AuditItem } from '../api/audits';

export function StatusCell(_props: { item: AuditItem }) {
  return null;
}
