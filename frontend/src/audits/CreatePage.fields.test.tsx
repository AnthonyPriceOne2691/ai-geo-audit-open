// Ч3.11б: поля формы и её рамка — положения отметок в теле, пары одной страны, предел и набор,
// проверка набора до отправки, причины цветом `crit`, перечитывание `form`, заготовка до ответа и
// сбой перечитывания над данными. Тексты — литералами экрана; имена пар — `Intl.DisplayNames`.
import { screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { AuditForm, Locale } from '../api/auditForm';
import {
  answerForm,
  C31,
  CREATE_PATH,
  F,
  F_u,
  FORM_PATH,
  NOW_FORM,
  refusal,
  refusedWith,
} from '../test/auditForm';
import { press, startClock, tick } from '../test/clock';
import {
  bodyOf,
  button,
  choose,
  CLEAR,
  field,
  group,
  held,
  LAUNCH,
  launches,
  launchWithSet,
  mark,
  open,
  optionsOf,
  RETRY,
  said,
  shown,
  type,
} from '../test/createPage';
import { answer, json, requests } from '../test/server';

import { clearDraft } from './draft';

const NEVER = (): Promise<Response> => new Promise<Response>(() => undefined);
const NO_SET = 'Выберите набор проверок';

/** Тело первого запроса создания. */
const sent = (): Record<string, unknown> =>
  JSON.parse(String(bodyOf(launches()[0]))) as Record<string, unknown>;

/** Имя пары так, как назовёт браузер. */
function nameOf(pair: Locale): string {
  const region = new Intl.DisplayNames(['ru'], { type: 'region' }).of(pair.country);
  const tongue = new Intl.DisplayNames(['ru'], { type: 'language' }).of(pair.language);
  return `${region ?? pair.country} — ${tongue ?? pair.language}`;
}

/** Цвет `crit` в стиле элемента. */
const crit = (element: Element | null | undefined): boolean =>
  (element?.getAttribute('style') ?? '').includes('var(--audit-crit)');

beforeEach(() => {
  startClock(NOW_FORM);
  clearDraft();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('положения отметок — в теле', () => {
  it('ИИ-боты «получают страницы» — `served`; карта сайта «да», затем «не отмечено» — `null`', async () => {
    await shown();
    answer('POST', CREATE_PATH, NEVER);
    mark('ИИ-боты по логам', 'получают страницы');
    mark('Карта сайта отправлена в Search Console', 'да');
    mark('Карта сайта отправлена в Search Console', 'не отмечено');
    await launchWithSet();
    expect([sent().logs_ai_bots, sent().sc_sitemap_submitted]).toEqual(['served', null]);
  });

  it('ИИ-боты «получают отказ», затем «не отмечено» — `null`', async () => {
    await shown();
    answer('POST', CREATE_PATH, NEVER);
    mark('ИИ-боты по логам', 'получают отказ');
    mark('ИИ-боты по логам', 'не отмечено');
    await launchWithSet();
    expect(sent().logs_ai_bots).toBeNull();
  });

  it('отметки без причин — без `aria-describedby`', async () => {
    await shown();
    const names = [
      'Карта сайта отправлена в Search Console',
      'Видео в индексе Search Console',
      'ИИ-боты по логам',
    ];
    expect(names.filter((name) => group(name).hasAttribute('aria-describedby'))).toEqual([]);
  });
});

describe('пара страны и языка', () => {
  const BE: readonly Locale[] = [
    { country: 'BE', language: 'nl' },
    { country: 'BE', language: 'fr' },
  ];

  it('две пары одной страны — выбрана вторая: в поле и в теле она', async () => {
    await shown({ ...F, locales: BE } satisfies AuditForm);
    answer('POST', CREATE_PATH, NEVER);
    await choose('Страна и язык', nameOf(BE[1] as Locale));
    expect((field('Страна и язык') as HTMLInputElement).value).toBe(nameOf(BE[1] as Locale));
    await launchWithSet();
    expect([sent().country, sent().language]).toEqual(['BE', 'fr']);
  });

  it('выбрана первая пара — в поле она', async () => {
    await shown();
    const first = F.locales?.[0] as Locale;
    await choose('Страна и язык', nameOf(first));
    expect((field('Страна и язык') as HTMLInputElement).value).toBe(nameOf(first));
  });
});

describe('предел страниц и набор', () => {
  it('выбранный предел повторным нажатием не снимается', async () => {
    await shown();
    answer('POST', CREATE_PATH, NEVER);
    await choose('Предел страниц', '911');
    await choose('Предел страниц', '911');
    expect((field('Предел страниц') as HTMLInputElement).value).toBe('911');
    await launchWithSet();
    expect(sent().page_limit).toBe(911);
  });

  it('открытая форма: у набора ни ошибки, ни подписи', async () => {
    await shown();
    expect(field('Набор проверок')).not.toHaveAttribute('aria-invalid', 'true');
    expect(said(field('Набор проверок'))).toBe('');
  });

  it(`набор снят повторным нажатием — «${NO_SET}», запроса нет`, async () => {
    await shown();
    await choose('Набор проверок', 'Набор А, версия 3');
    await choose('Набор проверок', 'Набор А, версия 3');
    await press(button(LAUNCH));
    expect(said(field('Набор проверок'))).toBe(NO_SET);
    expect(launches()).toHaveLength(0);
  });

  it(`«${NO_SET}» правка другого поля не снимает; «Очистить форму» — снимает`, async () => {
    await shown();
    await press(button(LAUNCH));
    type('Домен', 'site.example.test');
    expect(said(field('Набор проверок'))).toBe(NO_SET);
    await press(button(CLEAR));
    expect(said(field('Набор проверок'))).toBe('');
  });
});

describe('исход запуска на рамке формы', () => {
  it('раздел формы назван заголовком', async () => {
    await shown();
    expect(screen.getByRole('region', { name: 'Новый аудит' })).toBeTruthy();
  });

  it('первый запрос в пути — «Повторить запрос» нет', async () => {
    await shown();
    const late = held(json(201, C31));
    answer('POST', CREATE_PATH, late.reply);
    await launchWithSet();
    expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
    late.release();
    await tick();
  });

  it('причины у группы, без поля и у строки обхода — цветом `crit`', async () => {
    await shown(F_u);
    answer(
      'POST',
      CREATE_PATH,
      refusedWith([
        { field: 'mode', text: 'режим не выбран' },
        { field: null, text: 'общая причина' },
        { field: 'page_limit', text: 'параметры обхода — только с правом' },
      ]),
    );
    await launchWithSet();
    // Причина — последней в описании группы: раньше неё — подсказки режимов (Ч3.11г).
    const reasonOfMode = document.getElementById(
      group('Режим').getAttribute('aria-describedby')?.split(' ').at(-1) ?? '',
    );
    expect([
      crit(reasonOfMode),
      crit(screen.getByText('общая причина')),
      crit(screen.getByText('параметры обхода — только с правом').parentElement),
    ]).toEqual([true, true, true]);
  });

  it('без права обхода причина у параметров обхода — строкой, `form` перечитан; поля для фокуса нет', async () => {
    await shown(F_u);
    answer('POST', CREATE_PATH, refusedWith([{ field: 'page_limit', text: 'без права обхода' }]));
    await launchWithSet();
    expect(screen.getByText('без права обхода')).toBeTruthy();
    expect(requests(FORM_PATH)).toHaveLength(2);
  });

  it('причина у набора — `form` перечитан: снятого набора в списке нет, причина на месте', async () => {
    await shown();
    answer('POST', CREATE_PATH, refusedWith([{ field: 'set_id', text: 'набор снят в архив' }]));
    await choose('Набор проверок', 'Набор А, версия 3');
    answerForm({ ...F, sets: F.sets.slice(1) });
    await press(button(LAUNCH));
    expect(requests(FORM_PATH)).toHaveLength(2);
    expect(said(field('Набор проверок'))).toContain('набор снят в архив');
    expect((await optionsOf('Набор проверок')).map((item) => item.textContent)).toEqual([
      'Набор Б, версия 1',
    ]);
  });

  it('отказ без причин у набора и параметров обхода — `form` не перечитывается', async () => {
    await shown();
    answer('POST', CREATE_PATH, refusedWith([{ field: 'domain', text: 'домен — без схемы' }]));
    await launchWithSet();
    expect(requests(FORM_PATH)).toHaveLength(1);
  });

  it('сбой перечитывания `form` над данными — строкой с «Повторить запрос», форма на месте', async () => {
    await shown();
    answer('POST', CREATE_PATH, refusedWith([{ field: 'page_limit', text: 'роль сменилась' }]));
    answer('GET', FORM_PATH, refusal(503, 'busy', { retry: true, detail: 'Сервис занят' }));
    await launchWithSet();
    const stale = screen
      .getAllByRole('status')
      .find((s) => s.textContent?.includes('Сервис занят'));
    expect(stale?.textContent).toContain('Сервис занят');
    expect(field('Домен')).toBeTruthy();
  });
});

describe('до ответа `form`', () => {
  it('заготовка — по полосе на каждое место формы, «Запустить» недоступна', async () => {
    answer('GET', FORM_PATH, NEVER);
    open();
    await tick();
    // Заготовка — над строкой с «Запустить».
    const blanks = button(LAUNCH).parentElement?.previousElementSibling;
    expect(blanks).toHaveAttribute('aria-hidden', 'true');
    expect(blanks?.children).toHaveLength(11);
    expect(button(LAUNCH)).toBeDisabled();
  });

  it('форма снята, пока чтение `form` в пути, — чтение отменено', async () => {
    answer('GET', FORM_PATH, NEVER);
    const view = open();
    await tick();
    view.unmount();
    await tick();
    expect(requests(FORM_PATH)[0]?.init.signal?.aborted).toBe(true);
  });
});
