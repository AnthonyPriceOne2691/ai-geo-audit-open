// Сеанс для экранов под воротами (Ч1.10б, Ч1.11): кто вошёл, выход, смена пароля и строка после
// неё; откуда пришли на вход, продления и перечитывание «кто я» — для рамы. Ворота кладут его
// в контекст; вне ворот (тесты заглушки) его нет, и блок «кто я» не рисуется.
import { createContext, useContext } from 'react';

import type { Pass } from '../api/pass';

import type { Me } from './me';

/** Откуда пришли на вход: путь вкладки и кто был внутри; `who: null` — никого (Ч1.11, A1640). */
export interface Back {
  path: string;
  who: number | null;
}

export interface Session {
  me: Me;
  /** Выход в пути: кнопка в загрузке, второе нажатие запроса не шлёт (A715). */
  leaving: boolean;
  leave: () => void;
  /** Смена удалась: пропуск и «кто я» из ответа и вход (`loginOf`), с которым ушёл запрос (A1615,
   *  A1622). */
  changed: (pass: Pass, me: Me, sent: string | null) => void;
  /** Строка после смены пароля — до следующего входа или выхода (A1615). */
  notice: string | null;
  /** Вход через экран входа — откуда на него пришли; без экрана входа — `null` (A1640). */
  back: Back | null;
  /** Сколько раз эта вкладка продлила вход: рама перечитывает «кто я» (вопрос 3 Ч1.11, A1637). */
  renewals: number;
  /** Перечитать «кто я» одним запросом (A1636, A1637). */
  reread: () => void;
}

export const SessionContext = createContext<Session | null>(null);

export const useSession = (): Session | null => useContext(SessionContext);
