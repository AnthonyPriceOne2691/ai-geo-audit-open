// Страницы сборки (Ч1.11): адрес, слова меню и заголовка, право пункта и вид. Страницы кладут сюда
// их поставки. Право — код права договора Ч1.9 или `null`; `null` — только у страниц явного списка
// «без права» (A1646): начальная и страницы «смотреть всем, править по праву» — справочник и
// наборы, их пути вносят их поставки, право правки такая страница проверяет сама. Изменяющий запрос
// страницы на 403 `permission` зовёт `session.reread()`: договор Ч1.9 велит перечитать «кто я» на
// любой такой отказ, а рама слушает только запросы страниц (`useRefusal`). Справочник и наборы при
// отказе записи пока лишь показывают его текст: кнопки правки уйдут с ближайшим «кто я».
import type { ComponentType } from 'react';

import { QueuePage } from '../audits/QueuePage';
import { words } from '../words';

import { ReferenceView, SetsView } from './views';

export interface Page {
  /** Путь страницы — целиком, без запроса и якоря. */
  path: string;
  /** Слова пункта меню, заголовка страницы и вкладки. */
  title: string;
  /** Код права, что открывает страницу, или `null` — страница без права. */
  right: string | null;
  view: ComponentType;
}

/** Пути страниц без права. Право `null` вне этого списка — забытое право: тест обхода красный. */
export const OPEN_TO_ALL: readonly string[] = ['/', '/reference', '/sets'];

/** Страницы сборки по порядку меню; начальная — «Аудиты» (Ч3.12). Вид кладёт под заголовок рамы
 *  свою область с полями страницы и своего заголовка с теми же словами не рисует. */
export const PAGES: readonly Page[] = [
  { path: '/', title: words.audits.title, right: null, view: QueuePage },
  { path: '/reference', title: words.reference.title, right: null, view: ReferenceView },
  { path: '/sets', title: words.sets.title, right: null, view: SetsView },
];
