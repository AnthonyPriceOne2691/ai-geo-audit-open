// A703–A710: форма входа — поля и подсказки, вход и его отказы, срок 429 обратным счётом, одно
// нажатие — один запрос, «сменить пароль». Ожидания — литералами спеки (L36, L317). Образцы
// `bad-credentials`, `too-many-attempts` и `change-password` в файле договора есть; ответы здесь —
// литералами того же договора Ч1.9, как 429 входа в тесте клиента.
import { type QueryClient, useQueryClient } from '@tanstack/react-query';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest';

import { dropPass, readPass, savePass } from '../api/pass';
import { App } from '../App';
import { SERVICE_NAME } from '../brand';
import { reply, sample } from '../test/contract';
import { CURRENT_PATH } from '../test/audits';
import { answerSections } from '../test/frame';
import { renderWithProviders } from '../test/render';
import { answer, json, requests, type Seen } from '../test/server';
import { KEY, ME_A, ME_PATH, S, S2, signIn } from '../test/session';

import { LoginPage } from './LoginPage';

const LOGIN = '/api/auth/login';
const EMAIL = 'a@example.test';
// Пароль образца спеки — `P`.
const P = 'P';
const ENTERED = json(200, { pass: S, me: ME_A });
const BAD_CREDENTIALS = {
  detail: 'Неверная почта или пароль',
  kind: 'bad-credentials',
  retry: false,
};
const TOO_MANY = {
  detail: 'Слишком много попыток — подождите и повторите',
  kind: 'too-many-attempts',
  retry: true,
};
const CHANGE = 'Сначала смените временный пароль';
const CHANGE_PASSWORD = { detail: CHANGE, kind: 'change-password', retry: false };
const UNAVAILABLE = sample('unavailable');
const PAGE = '<html><body><h1>429 Too Many Requests</h1><hr>nginx</body></html>';
// Строк спеки у них нет: подписи и подсказки — литералы слов экрана; слова клиента — литералы
// подписанной спеки клиента (F25, F26, F29).
const TOO_MANY_PROXY = 'Слишком много запросов (ответ 429) — подождите минуту и повторите';
const NO_RESPONSE = 'Ответа нет: связь оборвалась или запрос не ушёл — проверьте сеть и повторите';
const NOT_SERVICE =
  'Ответил не сервис: вместо данных пришло другое — проверьте, что адрес /api ведёт к сервису';
// Причина «ended» — словами спеки Ч1.10б (A1601, A1605): «Вход», а не «Сеанс», как у примеров Ч1.10а.
const ENDED = 'Вход закончился — войдите снова';

const field = (label: 'Почта' | 'Пароль'): HTMLInputElement => screen.getByLabelText(label);
const submit = (): HTMLButtonElement => screen.getByRole('button', { name: 'Войти' });
const alert = (): string | null => screen.getByRole('alert').textContent;
/** Приложение на экране — имя сервиса: у заглушки — заголовок, у рамы Ч1.11 — шапка. На входе,
 *  проверке входа и смене пароля его нет. */
const app = (): Promise<HTMLElement> => screen.findByText(SERVICE_NAME);
const token = (seen: Seen | undefined): string | null | undefined =>
  seen?.headers.get('x-access-token');
const tick = (ms = 30): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));
/** Строка срока: текст области `timer` и есть ли она в объявляемых областях — `alert` и `status`. */
const countdown = () => ({
  timer: screen.queryByRole('timer')?.textContent ?? null,
  announced: [...screen.queryAllByRole('alert'), ...screen.queryAllByRole('status')].some(
    (region) => within(region).queryByText(/^Повторить можно через/) !== null,
  ),
});
const dropped = (): never => {
  throw new TypeError('Failed to fetch');
};

/** Вход на экране: почта и пароль образца, затем «Войти». */
async function signInWith(user: UserEvent, email = EMAIL): Promise<void> {
  await user.type(field('Почта'), email);
  await user.type(field('Пароль'), P);
  await user.click(submit());
}

/** `variables` каждой мутации кэша; пробы не было — `null`, и «мутаций нет» без неё не проходит. */
const mutationsOf = (client: QueryClient | undefined) =>
  client
    ?.getMutationCache()
    .getAll()
    .map((mutation) => mutation.state.variables) ?? null;

/** Форма входа и проба клиента кэша в тех же провайдерах: `LoginPage` клиента не отдаёт. */
function loginWithProbe(): () => QueryClient | undefined {
  let client: QueryClient | undefined;
  function Probe() {
    client = useQueryClient();
    return null;
  }
  renderWithProviders(
    <>
      <LoginPage reason={null} onEnter={() => undefined} />
      <Probe />
    </>,
  );
  return () => client;
}

// Тест, что входит в приложение, называет ответы страниц рамы (F30).
beforeEach(() => {
  answerSections();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('A703: поля формы', () => {
  it('A703: экран входа — «Почта» type="email" и autocomplete="username", «Пароль» autocomplete="current-password" и кнопка показа, подписи, «Войти»', async () => {
    const user = userEvent.setup();
    render(<App />);
    expect(field('Почта')).toHaveAttribute('type', 'email');
    expect(field('Почта')).toHaveAttribute('autocomplete', 'username');
    expect(field('Пароль')).toHaveAttribute('type', 'password');
    expect(field('Пароль')).toHaveAttribute('autocomplete', 'current-password');
    expect(submit()).toHaveAttribute('type', 'submit');
    // Кнопка показа Mantine скрыта от чтения с экрана (`aria-hidden`): её ищут среди скрытых.
    const show = screen.getAllByRole('button', { hidden: true }).find((b) => b !== submit());
    expect(show).toHaveAttribute('aria-hidden', 'true');
    await user.click(show as HTMLElement);
    expect(field('Пароль')).toHaveAttribute('type', 'text');
  });

  it.each(['Почта', 'Пароль'] as const)(
    'A703: поле «%s» — до 1024 знаков: 1024 входят целиком, 1025-й — нет',
    async (label) => {
      const user = userEvent.setup();
      render(<App />);
      await user.click(field(label));
      await user.paste('x'.repeat(1024));
      expect(field(label).value).toHaveLength(1024);
      await user.paste('y');
      expect(field(label).value).toBe('x'.repeat(1024));
    },
  );

  it('A703: Enter в поле пароля — отправка: запрос входа один', async () => {
    const user = userEvent.setup();
    answer('POST', LOGIN, ENTERED);
    render(<App />);
    await user.type(field('Почта'), EMAIL);
    await user.type(field('Пароль'), `${P}{Enter}`);
    await app();
    expect(requests(LOGIN)).toHaveLength(1);
  });

  it.each([
    ['Почта', 'Введите почту', 'Пароль'],
    ['Пароль', 'Введите пароль', 'Почта'],
  ] as const)(
    'A703: пустое поле «%s» — запроса нет, подсказка у поля «%s»',
    async (label, hint, other) => {
      const user = userEvent.setup();
      render(<App />);
      await user.type(field(other), other === 'Почта' ? EMAIL : P);
      await user.click(submit());
      expect(field(label)).toHaveAccessibleDescription(hint);
      // `aria-invalid` — на самом поле ввода (`input`), не на обёртке; у заполненного — `false`.
      expect([field(label), field(other)].map((f) => f.getAttribute('aria-invalid'))).toEqual([
        'true',
        'false',
      ]);
      expect(screen.getAllByText(/^Введите/)).toHaveLength(1);
      await tick();
      expect(requests()).toHaveLength(0);
    },
  );
});

describe('A704, A697: вход', () => {
  it('A704: вход a@example.test и P → 200 {pass: S, me: me_a}: POST /api/auth/login с телом {"email", "password"} без X-Access-Token; пропуск S в хранилище; «кто я» из ответа, запросов me — 0; приложение', async () => {
    const user = userEvent.setup();
    answer('POST', LOGIN, ENTERED);
    render(<App />);
    await signInWith(user);
    await app();
    const [sent] = requests(LOGIN);
    expect(sent?.method).toBe('POST');
    expect(sent?.headers.get('content-type')).toBe('application/json');
    expect(JSON.parse(String(sent?.init.body))).toEqual({ email: EMAIL, password: P });
    expect(token(sent)).toBeNull();
    expect(localStorage.getItem(KEY)).toBe(JSON.stringify(S));
    await tick();
    expect(requests(ME_PATH)).toHaveLength(0);
  });

  it('A704: к нажатию «Войти» в хранилище уже лежит S2 (гонка вкладок) — вход без X-Access-Token; пропуск S в хранилище', async () => {
    const user = userEvent.setup();
    answer('POST', LOGIN, ENTERED);
    render(<App />);
    await user.type(field('Почта'), EMAIL);
    await user.type(field('Пароль'), P);
    // Другая вкладка положила S2; событие хранилища до этой вкладки ещё не дошло.
    localStorage.setItem(KEY, JSON.stringify(S2));
    await user.click(submit());
    await app();
    expect(requests(LOGIN).map(token)).toEqual([null]);
    expect(localStorage.getItem(KEY)).toBe(JSON.stringify(S));
  });

  it('A704: пропуск в памяти вкладки — вход без X-Access-Token; поле пароля пусто', async () => {
    const user = userEvent.setup();
    const write = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('запись запрещена', 'SecurityError');
    });
    onTestFinished(() => {
      write.mockRestore();
      dropPass(S.token);
    });
    savePass(S);
    // Подмена стоит: хранилище не пишет, пропуск — в памяти вкладки (L38).
    expect([localStorage.getItem(KEY), readPass()]).toEqual([null, S]);
    answer('POST', LOGIN, ENTERED);
    const onEnter = vi.fn();
    renderWithProviders(<LoginPage reason={null} onEnter={onEnter} />);
    await signInWith(user);
    await waitFor(() => expect(onEnter).toHaveBeenCalledWith(S, ME_A));
    expect(requests(LOGIN).map(token)).toEqual([null]);
    expect(field('Пароль')).toHaveValue('');
  });

  // Адрес — страница сборки: чужой путь после входа ведёт на начальную (Ч1.11, A1640).
  it('A697: старт без пропуска на /?tab=2, затем вход — после входа приложение на том же адресе', async () => {
    window.history.replaceState(null, '', '/?tab=2');
    onTestFinished(() => window.history.replaceState(null, '', '/'));
    const user = userEvent.setup();
    answer('POST', LOGIN, ENTERED);
    render(<App />);
    await signInWith(user);
    await app();
    expect(`${window.location.pathname}${window.location.search}`).toBe('/?tab=2');
  });

  it.each([
    ['pass без token', { pass: { ...S, token: undefined }, me: ME_A }],
    ['me без role', { pass: S, me: { ...ME_A, role: undefined } }],
  ])(
    'сверх спеки: ответ входа не того вида — %s: «Ответил не сервис», ключа нет, входа нет',
    async (_, body) => {
      const user = userEvent.setup();
      answer('POST', LOGIN, json(200, body));
      render(<App />);
      await signInWith(user);
      await waitFor(() => expect(alert()).toBe(NOT_SERVICE));
      expect(localStorage.getItem(KEY)).toBeNull();
      expect(screen.queryByText(SERVICE_NAME)).toBeNull();
    },
  );
});

describe('A705–A707: неверные данные и 429', () => {
  it('A705: вход → 400 bad-credentials — текст сервера «Неверная почта или пароль» у формы, role="alert"; поле пароля пусто и в фокусе; почта цела; ключа нет', async () => {
    const user = userEvent.setup();
    answer('POST', LOGIN, json(400, BAD_CREDENTIALS));
    render(<App />);
    await signInWith(user);
    await waitFor(() => expect(alert()).toBe('Неверная почта или пароль'));
    expect(field('Пароль')).toHaveValue('');
    expect(field('Пароль')).toHaveFocus();
    expect(field('Почта')).toHaveValue(EMAIL);
    expect(localStorage.getItem(KEY)).toBeNull();
  });

  it('A706: вход → 429 too-many-attempts, Retry-After: 37; часы вперёд на 36 с и на 37 с — текст сервера и «Повторить можно через 37 с», счёт идёт; «Войти» не нажимается до 37-й секунды и нажимается после; запросов входа за это время — 0', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    answer('POST', LOGIN, json(429, TOO_MANY, { 'retry-after': '37' }));
    render(<App />);
    await signInWith(user);
    await screen.findByRole('timer');
    // Счёт — своей областью `timer`, вне объявляемых областей: отказ рядом — `alert`.
    expect(countdown()).toEqual({ timer: 'Повторить можно через 37 с', announced: false });
    expect(alert()).toBe(TOO_MANY.detail);
    answer('POST', LOGIN, ENTERED);
    await act(() => vi.advanceTimersByTimeAsync(36_000));
    expect(countdown()).toEqual({ timer: 'Повторить можно через 1 с', announced: false });
    expect(submit()).toBeDisabled();
    await user.click(submit());
    // Отправка формы мимо кнопки — её может прислать и менеджер паролей: срок держит и она.
    act(() => submit().form?.requestSubmit());
    expect(requests(LOGIN)).toHaveLength(1);
    await act(() => vi.advanceTimersByTimeAsync(1_000));
    expect(submit()).toBeEnabled();
    expect(countdown()).toEqual({ timer: null, announced: false });
    expect(requests(LOGIN)).toHaveLength(1);
    await user.click(submit());
    await app();
    expect(requests(LOGIN)).toHaveLength(2);
  });

  it('сверх спеки: на входе с причиной «ended» счёт — своей областью timer, вне строки причины status; тик не в фазе срока — «Войти» выключена и за полсекунды до конца срока', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    signIn(reply(sample('signed-out')));
    answer('POST', LOGIN, json(429, TOO_MANY, { 'retry-after': '37' }));
    render(<App />);
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(ENDED));
    const reason = screen.getByRole('status');
    await signInWith(user);
    expect((await screen.findByRole('timer')).textContent).toBe('Повторить можно через 37 с');
    expect(within(reason).queryByText(/^Повторить можно через/)).toBeNull();
    // Часы — на полсекунды вперёд без тика: в браузере таймер встаёт позже ответа, и тики не в фазе.
    vi.setSystemTime(Date.now() + 500);
    await act(() => vi.advanceTimersByTimeAsync(36_000));
    expect(submit()).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(1_000));
    expect(submit()).toBeEnabled();
  });

  it('сверх спеки: после отказа «неверные данные» пароль пуст без подсказки; подсказка — на отправке пустого', async () => {
    const user = userEvent.setup();
    answer('POST', LOGIN, json(400, BAD_CREDENTIALS));
    render(<App />);
    await signInWith(user);
    await waitFor(() => expect(alert()).toBe('Неверная почта или пароль'));
    expect(screen.queryByText('Введите пароль')).toBeNull();
    await user.click(submit());
    expect(field('Пароль')).toHaveAccessibleDescription('Введите пароль');
    expect(requests(LOGIN)).toHaveLength(1);
  });

  it('A707: вход → 429 прокси (страница без формы) — слова клиента по коду; строки срока нет; кнопка доступна', async () => {
    const user = userEvent.setup();
    const headers = { 'content-type': 'text/html', 'retry-after': '37' };
    answer('POST', LOGIN, () => new Response(PAGE, { status: 429, headers }));
    render(<App />);
    await signInWith(user);
    await waitFor(() => expect(alert()).toBe(TOO_MANY_PROXY));
    expect(countdown()).toEqual({ timer: null, announced: false });
    expect(submit()).toBeEnabled();
  });
});

describe('A708, A709: сбой входа и двойное нажатие', () => {
  it.each([
    ['503 unavailable', reply(UNAVAILABLE), UNAVAILABLE.body.detail],
    ['обрыв', dropped, NO_RESPONSE],
  ])(
    'A708: вход → %s — текст сервера или слова клиента; «Войти» доступна, поля целы',
    async (_, answerWith, text) => {
      const user = userEvent.setup();
      answer('POST', LOGIN, answerWith);
      render(<App />);
      await signInWith(user);
      await waitFor(() => expect(alert()).toBe(text));
      expect(submit()).toBeEnabled();
      expect([field('Почта').value, field('Пароль').value]).toEqual([EMAIL, P]);
    },
  );

  // Прочие отказы входа по договору Ч1.9 экран ведёт так же: строка спеки под «Договором экрана».
  it.each(['invalid', 'internal', 'busy', 'too-large', 'method-not-allowed'])(
    'прочие отказы входа — %s: текст сервера, «Войти» доступна, поля целы',
    async (id) => {
      const user = userEvent.setup();
      answer('POST', LOGIN, reply(sample(id)));
      render(<App />);
      await signInWith(user);
      await waitFor(() => expect(alert()).toBe(sample(id).body.detail));
      expect(submit()).toBeEnabled();
      expect([field('Почта').value, field('Пароль').value]).toEqual([EMAIL, P]);
    },
  );

  it('A709: два нажатия «Войти» и Enter, пока ответа нет — запрос входа один; кнопка в загрузке и не нажимается', async () => {
    const user = userEvent.setup();
    // Ответ держит тест и отпускает в конце: висящий запрос оставил бы мутацию входа в пути, и её
    // уборка таймаутом 0 мс шла бы под следующими тестами файла (решение ведущей 2026-12-11).
    let release = (): void => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    answer('POST', LOGIN, () => gate.then(json(400, BAD_CREDENTIALS)));
    render(<App />);
    await user.type(field('Почта'), EMAIL);
    await user.type(field('Пароль'), P);
    // В одном такте: `isPending` в разметке ещё нет; Enter — неявная отправка той же формы.
    act(() => {
      submit().click();
      submit().click();
      submit().form?.requestSubmit();
    });
    await waitFor(() => expect(submit()).toBeDisabled());
    expect(submit()).toHaveAttribute('data-loading');
    await user.type(field('Пароль'), '{Enter}');
    await tick();
    expect(requests(LOGIN)).toHaveLength(1);
    release();
    await waitFor(() => expect(submit()).toBeEnabled());
  });
});

describe('A710: сменить пароль', () => {
  it('A710: вход с me.must_change_password = true — страница «Сначала смените временный пароль»; данных приложения нет', async () => {
    const user = userEvent.setup();
    const me = { ...ME_A, must_change_password: true };
    answer('POST', LOGIN, json(200, { pass: S, me }));
    render(<App />);
    await signInWith(user);
    expect(await screen.findByRole('heading', { level: 1, name: CHANGE })).toBeInTheDocument();
    expect(screen.queryByText(SERVICE_NAME)).toBeNull();
    await tick();
    expect(requests(CURRENT_PATH)).toHaveLength(0);
  });

  it('A710: вошёл, запрос → 403 change-password — страница «Сначала смените временный пароль»; данных приложения нет', async () => {
    const headers = { 'x-access-refusal': 'change-password' };
    answer('GET', CURRENT_PATH, json(403, CHANGE_PASSWORD, headers));
    signIn();
    render(<App />);
    expect(await screen.findByRole('heading', { level: 1, name: CHANGE })).toBeInTheDocument();
    expect(screen.queryByText(SERVICE_NAME)).toBeNull();
    expect(localStorage.getItem(KEY)).toBe(JSON.stringify(S));
  });
});

// Сверх спеки (решение ведущей 2026-12-11): поле пароля пусто после отказа и после входа — и копии
// пароля нет и в кэше мутаций клиента: мутация входа после ответа снята и убрана.
describe('сверх спеки: копии пароля в кэше мутаций нет', () => {
  it.each([
    ['отказа 400 bad-credentials', json(400, BAD_CREDENTIALS)],
    ['входа', ENTERED],
  ])('после %s кэш мутаций пуст: копии пароля нет', async (_, response) => {
    const user = userEvent.setup();
    answer('POST', LOGIN, response);
    const client = loginWithProbe();
    await signInWith(user);
    await waitFor(() => expect(field('Пароль')).toHaveValue(''));
    await tick();
    expect(mutationsOf(client())).toEqual([]);
  });
});

// Сверх спеки (решение ведущей 2026-12-11, разбор выживших порч): форму не отправляет браузер,
// подсказки — только после первого «Войти», а тик счёта срока идёт, лишь пока идёт срок.
describe('сверх спеки: отправка формы, подсказки и тик счёта', () => {
  const spies: { mockRestore: () => void }[] = [];
  // Шпионы снимаются раньше, чем файл вернёт настоящие часы: иначе на место встали бы подменные.
  afterEach(() => {
    for (const spy of spies.splice(0)) spy.mockRestore();
  });

  /** Счёт идущих интервалов в 1 с — поставлены и не сняты; шпионы — поверх подменных часов. */
  function ticking(): () => number {
    const set = vi.spyOn(globalThis, 'setInterval');
    const clear = vi.spyOn(globalThis, 'clearInterval');
    spies.push(set, clear);
    return () => {
      const cleared = new Set<unknown>(clear.mock.calls.map((call) => call[0]));
      const ids = set.mock.results.map((result): unknown => result.value);
      return set.mock.calls.filter((call, i) => call[1] === 1000 && !cleared.has(ids[i])).length;
    };
  }

  it('сверх спеки: «Войти» — отправки формы браузером нет: submit снят и с пустыми полями, и с заполненными', async () => {
    const user = userEvent.setup();
    answer('POST', LOGIN, ENTERED);
    const prevented: boolean[] = [];
    const seen = (event: Event): void => {
      prevented.push(event.defaultPrevented);
    };
    // Слушатель документа — выше корня React: событие доходит до него после `onSubmit` формы.
    document.addEventListener('submit', seen);
    onTestFinished(() => document.removeEventListener('submit', seen));
    render(<App />);
    await user.click(submit());
    await signInWith(user);
    await app();
    expect(prevented).toEqual([true, true]);
  });

  it('сверх спеки: до первого «Войти» подсказок у пустых полей нет', () => {
    render(<App />);
    expect(screen.queryAllByText(/^Введите/)).toEqual([]);
    const invalid = [field('Почта'), field('Пароль')].map((f) => f.getAttribute('aria-invalid'));
    expect(invalid).toEqual(['false', 'false']);
  });

  it('сверх спеки: счёт срока 429 — интервал в 1 с идёт, лишь пока идёт срок: до отказа его нет, к концу срока и при уходе с экрана он снят', async () => {
    // Подменены только интервалы и `Date` — на них идёт счёт срока. Таймауты настоящие: чужой
    // таймаут, оставшийся от другого теста, на подменных часах растянул бы перемотку сроком теста.
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'], shouldAdvanceTime: true });
    const live = ticking();
    const user = userEvent.setup();
    answer('POST', LOGIN, json(429, TOO_MANY, { 'retry-after': '37' }));
    const { unmount } = render(<App />);
    expect(live()).toBe(0);
    await signInWith(user);
    await screen.findByRole('timer');
    expect(live()).toBe(1);
    await act(() => vi.advanceTimersByTimeAsync(37_000));
    expect(screen.queryByRole('timer')).toBeNull();
    expect(live()).toBe(0);
    await user.click(submit());
    await screen.findByRole('timer');
    expect(live()).toBe(1);
    unmount();
    expect(live()).toBe(0);
  });
});
