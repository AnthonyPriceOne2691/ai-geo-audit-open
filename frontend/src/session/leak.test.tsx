// A716: пропуск и пароли не утекают — текста пропусков (`t1`, `t2`, продлённого `t3`) и паролей
// (`P`, `P2`) нет в адресе страницы, в тексте документа и в вызовах `console`. Сверяет страж утечки:
// обвязка ставит его над каждым тестом в окне, и сценарии входа, выхода, продления и смены пароля
// проходят под ним все. Здесь — что страж ловит утечку в каждом месте, включая атрибуты и куки, что
// значение поля пароля и чужое слово с токеном внутри — не утечка, что он стоит и что сценарии
// спеки — тестами под ним.
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { LEAK_SECRETS, watching, watchLeaks } from '../test/leaks';
import { P, P2, S, S2, S3 } from '../test/session';

/** Корень исходников: тесты в окне лежат по всему `src`, страж стоит над каждым. */
const SRC = join(dirname(fileURLToPath(import.meta.url)), '..');
/** Проба стража — своя строка: страж обвязки её не ищет, и тест не краснеет сам от себя. */
const PROBE = 'leak-probe-7f3a';

afterEach(() => {
  vi.restoreAllMocks();
  window.history.replaceState(null, '', '/');
  document.title = '';
  document.cookie = 'probe=; expires=Thu, 01 Jan 1970 00:00:00 GMT';
});

/** Номера примеров в названиях тестов — строка, что начинается с `A<номер>` и идёт до двоеточия:
 *  `'A712: …'`, `'A700, A701: …'`, `'A1602–A1604: …'`; диапазон раскрывается. */
function examplesIn(source: string): Set<number> {
  const numbers = new Set<number>();
  for (const [, head] of source.matchAll(/['"`](A\d+(?:(?:, |–)A\d+)*):/g)) {
    for (const part of (head ?? '').split(', ')) {
      const [from, to = from] = part.split('–').map((n) => Number(n.slice(1)));
      for (let n = from ?? 0; n <= (to ?? 0); n += 1) numbers.add(n);
    }
  }
  return numbers;
}

const range = (from: number, to: number): number[] =>
  Array.from({ length: to - from + 1 }, (_, i) => from + i);

describe('A716: страж утечки', () => {
  it('A716: страж ловит строку в тексте экрана, в заголовке вкладки, в адресе и в вызове console', async () => {
    const quiet = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const probe = watchLeaks([PROBE]);
    render(<p>{`текст ${PROBE}`}</p>);
    await Promise.resolve();
    document.title = PROBE;
    window.history.replaceState(null, '', `/?q=${PROBE}`);
    console.warn('пропуск', { token: PROBE });
    const found = probe.stop();
    expect(found).toEqual(
      expect.arrayContaining([
        `текст документа: «${PROBE}»`,
        `заголовок вкладки: «${PROBE}»`,
        `адрес страницы: «${PROBE}»`,
        `console.warn: «${PROBE}»`,
      ]),
    );
    expect(quiet).toHaveBeenCalledTimes(1);
  });

  it('A716: строка, что мелькнула на экране и ушла до конца теста, — тоже утечка', async () => {
    const probe = watchLeaks([PROBE]);
    const { rerender } = render(<p>{PROBE}</p>);
    await Promise.resolve();
    rerender(<p>пусто</p>);
    expect(probe.stop()).toEqual([`текст документа: «${PROBE}»`]);
  });

  it('A716: страж ловит строку в атрибутах — title, aria-label, data-*, значение текстового поля — и в куках', async () => {
    const probe = watchLeaks([PROBE]);
    const { rerender } = render(<p title={PROBE}>a</p>);
    await Promise.resolve();
    rerender(<p aria-label={PROBE}>a</p>);
    await Promise.resolve();
    rerender(<p data-pass={PROBE}>a</p>);
    await Promise.resolve();
    rerender(<input type="text" readOnly value={PROBE} />);
    await Promise.resolve();
    rerender(<p>a</p>);
    document.cookie = `probe=${PROBE}`;
    expect(probe.stop()).toEqual([`атрибуты документа: «${PROBE}»`, `куки: «${PROBE}»`]);
  });

  it('A716: значение поля пароля — и после кнопки показа — и чужое слово с токеном внутри не утечка', () => {
    const probe = watchLeaks([PROBE, 't1']);
    render(
      <>
        <input type="password" readOnly value={PROBE} />
        <input type="text" autoComplete="new-password" readOnly value={PROBE} />
        <p data-x="art1st">mantine-t1 t1x</p>
      </>,
    );
    expect(probe.stop()).toEqual([]);
  });

  it('A716: без утечки страж молчит', () => {
    const probe = watchLeaks([PROBE]);
    render(<p>чисто</p>);
    expect(probe.stop()).toEqual([]);
  });

  it('A716: страж обвязки стоит над этим тестом и ищет пропуски t1, t2, t3 и пароли P, P2', () => {
    expect([S.token, S2.token, S3.token]).toEqual(['t1', 't2', 't3']);
    expect(LEAK_SECRETS).toEqual([S.token, S2.token, S3.token, P, P2]);
    expect(watching()).toEqual(LEAK_SECRETS);
  });

  it('A716: сценарии A696–A715, A1600–A1619, A1622 и A1623 — тестами под стражем', () => {
    const found = new Set<number>();
    const files = readdirSync(SRC, { recursive: true, encoding: 'utf8' });
    for (const name of files.filter((file) => /\.test\.tsx?$/.test(file))) {
      for (const n of examplesIn(readFileSync(join(SRC, name), 'utf8'))) found.add(n);
    }
    const wanted = [...range(696, 715), ...range(1600, 1619), 1622, 1623];
    expect(wanted.filter((n) => !found.has(n)).map((n) => `A${n}`)).toEqual([]);
  });
});
