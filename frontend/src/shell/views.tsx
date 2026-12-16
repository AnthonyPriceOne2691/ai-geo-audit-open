// Виды страниц, которым рама передаёт право вошедшего (Ч1.11): справочник и наборы смотрят все,
// правку открывает «Основные настройки» (`settings`; A1653, A1683). Сами экраны сеанса не знают.
import { ReferencePage } from '../reference/ReferencePage';
import { useRight } from '../session/rights';
import { SetsPage } from '../sets/SetsPage';

export function ReferenceView() {
  return <ReferencePage canEdit={useRight('settings')} />;
}

export function SetsView() {
  return <SetsPage canEdit={useRight('settings')} />;
}
