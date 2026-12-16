// Страж утечки (A716): текста пропусков и паролей нет в адресе страницы, в тексте документа и в
// вызовах `console`. Стоит над каждым тестом в окне (обвязка `setup.ts`): сценарии входа, выхода,
// продления и смены пароля проходят под ним все. Документ сверяется на каждой правке DOM, а не только
// в конце теста: строка, что мелькнула и ушла, — тоже утечка. Документ — текст и значения атрибутов
// (`title`, `aria-label`, `data-*`…), кроме значения полей пароля и геометрии SVG; там же куки:
// пропуск уходит только заголовком. Строка ищется целым словом: короткий токен `t1` внутри другого
// слова — не он.
import { P, P2, S, S2, S3 } from './session';

/** Что ищет страж обвязки: токены пропусков образца и пароли образца. */
export const LEAK_SECRETS: readonly string[] = [S.token, S2.token, S3.token, P, P2];

const CONSOLE = ['log', 'info', 'warn', 'error', 'debug', 'trace', 'dir', 'table'] as const;
type ConsoleMethod = (typeof CONSOLE)[number];
type Say = (...args: unknown[]) => void;
/** `console` с общим видом методов: у `table` и `dir` свои параметры, страж их только пропускает. */
const out = console as unknown as Record<ConsoleMethod, Say>;

export interface Guard {
  readonly secrets: readonly string[];
  /** Снять стража: последняя сверка, `console` и история — прежние; ответ — найденное. */
  stop: () => string[];
}

const guards: Guard[] = [];

/** Что ищут стражи, что стоят сейчас: обвязка ставит своего перед каждым тестом в окне. */
export const watching = (): readonly string[] => guards.flatMap((guard) => guard.secrets);

/** Поле пароля: его значение — набранный пароль, это не утечка. Поле с кнопкой показа меняет `type`
 *  на `text`, подсказка менеджеру паролей остаётся. */
function isPasswordField(element: Element): boolean {
  if (!(element instanceof HTMLInputElement)) return false;
  const hint = element.getAttribute('autocomplete') ?? '';
  return element.type === 'password' || /password/.test(hint);
}

/** Геометрия SVG — числа и буквы команд пути (`t1.5`), не текст. */
const GEOMETRY = new Set(['d', 'points', 'viewBox', 'transform']);

/** Значения атрибутов документа построчно, кроме значения полей пароля и геометрии SVG. */
function attributeValues(): string {
  const values: string[] = [];
  for (const element of document.querySelectorAll('*')) {
    for (const { name, value } of element.attributes) {
      if (GEOMETRY.has(name) || (name === 'value' && isPasswordField(element))) continue;
      values.push(value);
    }
  }
  return values.join('\n');
}

/** Строка целым словом: по краям — не буква, не цифра, не `_` и не `-`. */
function asWord(secret: string): RegExp {
  const escaped = secret.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return new RegExp(`(?<![A-Za-z0-9_-])${escaped}(?![A-Za-z0-9_-])`);
}

/** Значение вызова `console` строкой: ошибка — текстом и стеком, объект — JSON, если выйдет. */
function asText(value: unknown): string {
  if (typeof value === 'string') return value;
  if (value instanceof Error) return `${value.message} ${value.stack ?? ''}`;
  try {
    return JSON.stringify(value) ?? String(value);
  } catch {
    return String(value);
  }
}

/** Поставить стража: правки DOM, атрибуты, заголовок вкладки, адрес, `pushState`/`replaceState`,
 *  куки и `console`. */
export function watchLeaks(secrets: readonly string[]): Guard {
  const found = new Set<string>();
  const words = secrets.map((secret) => [secret, asWord(secret)] as const);
  const look = (where: string, text: string): void => {
    for (const [secret, word] of words) if (word.test(text)) found.add(`${where}: «${secret}»`);
  };
  const scan = (): void => {
    look('текст документа', document.body.textContent ?? '');
    look('атрибуты документа', attributeValues());
    look('заголовок вкладки', document.title);
    look('адрес страницы', window.location.href);
    look('куки', document.cookie);
  };
  const observer = new MutationObserver(scan);
  observer.observe(document, {
    subtree: true,
    childList: true,
    characterData: true,
    attributes: true,
  });
  const saved = CONSOLE.map((name): [ConsoleMethod, Say] => [name, out[name]]);
  for (const [name, original] of saved) {
    out[name] = (...args: unknown[]): void => {
      look(`console.${name}`, args.map(asText).join(' '));
      original.apply(console, args);
    };
  }
  const { pushState, replaceState } = window.history;
  const address =
    (original: History['pushState']): History['pushState'] =>
    (data, unused, url) => {
      look('адрес страницы', String(url ?? ''));
      original.call(window.history, data, unused, url);
    };
  window.history.pushState = address(pushState);
  window.history.replaceState = address(replaceState);
  const guard: Guard = {
    secrets,
    stop: () => {
      scan();
      observer.disconnect();
      for (const [name, original] of saved) out[name] = original;
      window.history.pushState = pushState;
      window.history.replaceState = replaceState;
      const at = guards.indexOf(guard);
      if (at >= 0) guards.splice(at, 1);
      return [...found];
    },
  };
  guards.push(guard);
  return guard;
}
