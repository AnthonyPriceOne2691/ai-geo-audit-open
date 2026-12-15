// Ответы разделов временной рамки (Ч3.12а, Ч2.4, Ч2.5): тесты `App` со входом называют их —
// «Аудиты», справочник и наборы стоят на главной странице после входа (F30).
import type { Reference } from '../api/reference';

import { answerQueue } from './audits';
import { answerReference, NOT_LOADED_F } from './reference';
import { answerSets } from './sets';

export function answerSections(reference: Reference = NOT_LOADED_F): void {
  answerQueue();
  answerReference(reference);
  answerSets();
}
