// Сеанс для экранов под воротами (Ч1.10б): кто вошёл, выход, смена пароля и строка после неё.
// Ворота кладут его в контекст; вне ворот (тесты заглушки) его нет, и блок «кто я» не рисуется.
import { createContext, useContext } from 'react';

import type { Pass } from '../api/pass';

import type { Me } from './me';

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
}

export const SessionContext = createContext<Session | null>(null);

export const useSession = (): Session | null => useContext(SessionContext);
