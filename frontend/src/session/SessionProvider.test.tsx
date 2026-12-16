// A696–A702: ворота сеанса — старт с пропуском и без него, сбой «кто я», потеря пропуска событием
// клиента и событием хранилища, «кто я» при возврате во вкладку. Ожидания — литералами спеки (L36,
// L317); «кэш пуст» — данных нет ни у одного запроса кэша (проба T0 3).
import { focusManager, type QueryClient, useQueryClient } from '@tanstack/react-query';
import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest';

import { App } from '../App';
import { SERVICE_NAME } from '../brand';
import { StubPage } from '../StubPage';
import { reply, sample } from '../test/contract';
import { answerSections } from '../test/frame';
import { renderWithProviders } from '../test/render';
import { answer, json, type Reply, requests, type Seen } from '../test/server';
import { KEY, ME_A, ME_PATH, refusedFor, S, S2, signIn } from '../test/session';

const HEALTH = '/api/health';
const HEALTHY = reply(sample('health-ok'));
const BAD_GATEWAY = sample('proxy-bad-gateway');
// Причина «ended» — словами спеки Ч1.10б (A1601, A1605): «Вход», а не «Сеанс», как у примеров Ч1.10а.
const ENDED = 'Вход закончился — войдите снова';
const RETRY = 'Повторить';
// Строк спеки у них нет: заголовок входа и ожидание «кто я» — литералы слов экрана; слова клиента
// и блока связи — литералы подписанной спеки клиента (F26, F29, F31).
const TITLE = 'Вход';
const CHECKING = 'Проверяем вход…';
const NO_RESPONSE = 'Ответа нет: связь оборвалась или запрос не ушёл — проверьте сеть и повторите';
const NOT_SERVICE =
  'Ответил не сервис: вместо данных пришло другое — проверьте, что адрес /api ведёт к сервису';
const SERVER_OK = 'Сервер отвечает';

// Область состояния — внутри главной области страницы.
const status = (): string | null =>
  within(screen.getByRole('main')).getByRole('status').textContent;
const retry = (): HTMLElement => screen.getByRole('button', { name: RETRY });
const login = (): HTMLElement | null => screen.queryByRole('heading', { level: 1, name: TITLE });
/** Приложение на экране — имя сервиса: у заглушки — заголовок, у рамы Ч1.11 — шапка. На входе,
 *  проверке входа и смене пароля его нет. */
const app = (): Promise<HTMLElement> => screen.findByText(SERVICE_NAME);
const token = (seen: Seen): string | null => seen.headers.get('x-access-token');
const tick = (ms = 30): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));
const hang = (): Promise<Response> => new Promise<Response>(() => undefined);
const dropped = (): never => {
  throw new TypeError('Failed to fetch');
};

/** Ответ держится, пока тест его не отпустит: повтор «в пути» виден на экране. */
function held(late: Reply): { reply: Reply; release: () => void } {
  let release = (): void => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  return {
    reply: async (seen) => {
      await gate;
      return late(seen);
    },
    release,
  };
}

/** Ключи запросов кэша с данными; пробы не было — `null`, и «кэш пуст» без неё не проходит. */
const withData = (client: QueryClient | undefined) =>
  client
    ?.getQueryCache()
    .getAll()
    .filter((query) => query.state.data !== undefined)
    .map((query) => query.queryKey) ?? null;

/** Вошёл с `S`: заглушка и проба клиента кэша под воротами — `App` клиента не отдаёт. */
function signedInApp(): () => QueryClient | undefined {
  let client: QueryClient | undefined;
  function Probe() {
    client = useQueryClient();
    return null;
  }
  renderWithProviders(
    <>
      <StubPage />
      <Probe />
    </>,
    { signedIn: true },
  );
  return () => client;
}

/** Другая вкладка пишет ключ пропуска; событие хранилища своей записи вкладка не получает (проба
 *  T0 1) — его шлёт тест, как браузер шлёт прочим вкладкам. */
function otherTab(newValue: string | null): void {
  const oldValue = localStorage.getItem(KEY);
  if (newValue === null) localStorage.removeItem(KEY);
  else localStorage.setItem(KEY, newValue);
  const init = { key: KEY, oldValue, newValue, storageArea: localStorage };
  window.dispatchEvent(new StorageEvent('storage', init));
}

// Тест, что рисует заглушку, называет ответ здоровья, а `App` со входом — и страниц рамы (F30).
beforeEach(() => {
  answer('GET', HEALTH, HEALTHY);
  answerSections();
});

describe('A696–A698: старт с пропуском и без него', () => {
  it('A696: старт с S, «кто я» — me_a: приложение, «кто я» в кэше, запрос me один', async () => {
    const client = signedInApp();
    await app();
    expect(client()?.getQueryData(['me'])).toEqual(ME_A);
    await tick();
    expect(requests(ME_PATH).map(token)).toEqual(['t1']);
  });

  // Идёт после A696: без уборки ключа пропуска в обвязке (`setup.ts`) он видел бы пропуск A696.
  it.each(['/', '/audits/7?tab=2'])(
    'A697: старт без пропуска на %s — экран входа на том же адресе, адрес не меняется',
    (address) => {
      window.history.replaceState(null, '', address);
      onTestFinished(() => window.history.replaceState(null, '', '/'));
      render(<App />);
      expect(login()).toBeInTheDocument();
      expect(`${window.location.pathname}${window.location.search}`).toBe(address);
    },
  );

  it('сверх спеки: старт без пропуска — вход без строки причины, «кто я» не спрошен', () => {
    render(<App />);
    expect(login()).toBeInTheDocument();
    expect(screen.queryByRole('status')).toBeNull();
    expect(requests()).toHaveLength(0);
  });

  it('A698: старт с S, «кто я» — 403 signed-out: вход с причиной «Вход закончился — войдите снова», ключ снят', async () => {
    signIn(reply(sample('signed-out')));
    render(<App />);
    await waitFor(() => expect(status()).toBe(ENDED));
    expect(login()).toBeInTheDocument();
    expect(localStorage.getItem(KEY)).toBeNull();
  });
});

describe('сверх спеки: «кто я» занято — повтор не раньше срока ответа', () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('503 busy, Retry-After 60: до срока «Повторить» не нажимается и запроса нет; после — ровно один запрос, и приложение на экране', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    signIn(reply(sample('busy')));
    render(<App />);
    await waitFor(() => expect(status()).toBe('Сервис занят — повторите через минуту'));
    await waitFor(() => expect(retry()).not.toHaveAttribute('data-loading'));
    answer('GET', ME_PATH, json(200, ME_A));
    expect(retry()).toBeDisabled();
    act(() => retry().click());
    await act(() => vi.advanceTimersByTimeAsync(58_000));
    expect(retry()).toBeDisabled();
    expect(requests(ME_PATH)).toHaveLength(1);
    await act(() => vi.advanceTimersByTimeAsync(2_000));
    expect(retry()).toBeEnabled();
    await user.click(retry());
    await app();
    expect(requests(ME_PATH)).toHaveLength(2);
  });
});

describe('A699: сбой «кто я» — слова и повтор кнопкой', () => {
  it('A699: «кто я» — обрыв, затем 502 прокси, затем «Повторить»: слова клиента, текст сервера и «Повторить»; пропуск цел; повтор — один запрос', async () => {
    const user = userEvent.setup();
    signIn(dropped);
    render(<App />);
    await waitFor(() => expect(status()).toBe(NO_RESPONSE));
    const badGateway = held(reply(BAD_GATEWAY));
    answer('GET', ME_PATH, badGateway.reply);
    await user.click(retry());
    await waitFor(() => expect(requests(ME_PATH)).toHaveLength(2));
    // Пока едет повтор, на экране прежний ответ, а «Проверяем вход…» не появляется: ожидание — только
    // до первого ответа (правило экрана «Отказы на экране»).
    expect(status()).toBe(NO_RESPONSE);
    expect(screen.queryByText(CHECKING)).toBeNull();
    badGateway.release();
    await waitFor(() => expect(status()).toBe(BAD_GATEWAY.body.detail));
    expect(retry()).toBeEnabled();
    expect(localStorage.getItem(KEY)).toBe(JSON.stringify(S));
    expect(requests(ME_PATH)).toHaveLength(2);
    answer('GET', ME_PATH, json(200, ME_A));
    await user.click(retry());
    await app();
    expect(requests(ME_PATH)).toHaveLength(3);
  });

  it('сверх спеки: «Проверяем вход…» без «Повторить» — до первого ответа; пока едет повтор — прежний ответ и кнопка в загрузке, два нажатия — один запрос', async () => {
    signIn(dropped);
    render(<App />);
    expect(status()).toBe(CHECKING);
    expect(screen.queryByRole('button', { name: RETRY })).toBeNull();
    await waitFor(() => expect(status()).toBe(NO_RESPONSE));
    answer('GET', ME_PATH, hang);
    act(() => {
      retry().click();
      retry().click();
    });
    await waitFor(() => expect(retry()).toBeDisabled());
    expect(retry()).toHaveAttribute('data-loading');
    expect(status()).toBe(NO_RESPONSE);
    expect(requests(ME_PATH)).toHaveLength(2);
  });

  it.each([
    ['id строкой', { ...ME_A, id: '1' }],
    ['email числом', { ...ME_A, email: 1 }],
    ['role нет', { ...ME_A, role: undefined }],
    ['rights строкой', { ...ME_A, rights: 'users' }],
    ['must_change_password строкой', { ...ME_A, must_change_password: String(false) }],
  ])(
    'сверх спеки: «кто я» не того вида — %s: «Ответил не сервис» и «Повторить»',
    async (_, body) => {
      signIn(json(200, body));
      render(<App />);
      await waitFor(() => expect(status()).toBe(NOT_SERVICE));
      expect(retry()).toBeEnabled();
    },
  );
});

describe('A700, A701: потеря пропуска — кэш пуст', () => {
  it('A700: вошёл с S, запрос данных — 403 signed-out: вход с «ended», кэш пуст — «кто я» и данные прежнего входа не показаны, ключ снят', async () => {
    answer('GET', HEALTH, refusedFor('t1', HEALTHY));
    const client = signedInApp();
    await waitFor(() => expect(status()).toBe(ENDED));
    expect(requests(HEALTH).map(token)).toEqual(['t1']);
    expect(withData(client())).toEqual([]);
    expect(screen.queryByText(SERVICE_NAME)).toBeNull();
    expect(localStorage.getItem(KEY)).toBeNull();
  });

  it('A700: к отказу данных в хранилище уже S2 другой вкладки — кэш пуст и входа нет: S2 цел, «кто я» перечитан одним запросом с t2', async () => {
    answer('GET', HEALTH, (seen) => {
      localStorage.setItem(KEY, JSON.stringify(S2));
      return refusedFor('t1', HEALTHY)(seen);
    });
    const client = signedInApp();
    // Первый «кто я» ушёл с t1 до подмены ответа: отказан теперь только t1, как у сервиса.
    expect(requests(ME_PATH).map(token)).toEqual(['t1']);
    answer('GET', ME_PATH, refusedFor('t1', hang));
    await waitFor(() => expect(requests(ME_PATH)).toHaveLength(2));
    expect(withData(client())).toEqual([]);
    expect(login()).toBeNull();
    expect(localStorage.getItem(KEY)).toBe(JSON.stringify(S2));
    await tick();
    expect(requests(ME_PATH).map(token)).toEqual(['t1', 't2']);
  });

  it('A701: в другой вкладке 403 снял ключ — вход с причиной «Вход закончился — войдите снова», кэш пуст', async () => {
    const client = signedInApp();
    await app();
    act(() => otherTab(null));
    expect(status()).toBe(ENDED);
    expect(withData(client())).toEqual([]);
  });

  it('A701: в другой вкладке вошли заново (S2) — кэш пуст, входа нет, «кто я» перечитан одним запросом с t2', async () => {
    const client = signedInApp();
    await app();
    answer('GET', ME_PATH, refusedFor('t1', hang));
    act(() => otherTab(JSON.stringify(S2)));
    expect(withData(client())).toEqual([]);
    expect(login()).toBeNull();
    await tick();
    expect(requests(ME_PATH).map(token)).toEqual(['t1', 't2']);
  });

  it('сверх спеки: «кто я» с t1 ещё в пути, в другой вкладке вошли заново (S2) — старый запрос снят: его поздний 403 вход не кончает, «кто я» с t2 — один', async () => {
    // Ответ первому «кто я» держит тест: гонку задаёт порядок обещаний, а не срок.
    const late = held(reply(sample('signed-out')));
    signIn(late.reply);
    render(<App />);
    await waitFor(() => expect(requests(ME_PATH)).toHaveLength(1));
    answer('GET', ME_PATH, json(200, ME_A));
    act(() => otherTab(JSON.stringify(S2)));
    expect(requests(ME_PATH)[0]?.init.signal?.aborted).toBe(true);
    await app();
    late.release();
    await tick();
    expect(requests(ME_PATH).map(token)).toEqual(['t1', 't2']);
    expect(localStorage.getItem(KEY)).toBe(JSON.stringify(S2));
    expect(login()).toBeNull();
  });

  it('сверх спеки: событие хранилища по чужому ключу — вход и кэш целы', async () => {
    const client = signedInApp();
    await app();
    act(() => {
      const init = { key: 'ai-geo-audit-other', newValue: 'x', storageArea: localStorage };
      window.dispatchEvent(new StorageEvent('storage', init));
    });
    expect(client()?.getQueryData(['me'])).toEqual(ME_A);
    await tick();
    expect(requests(ME_PATH)).toHaveLength(1);
  });

  it('сверх спеки: снятые ворота событий хранилища не слушают — кэш прежнего рендера не тронут', async () => {
    const client = signedInApp();
    await app();
    cleanup();
    act(() => otherTab(null));
    expect(client()?.getQueryData(['me'])).toEqual(ME_A);
  });
});

// Событие хранилища с `key: null` — другая вкладка очистила хранилище целиком: ключа пропуска нет.
describe('сверх спеки: полная очистка хранилища другой вкладкой', () => {
  const otherTabCleared = (): void => {
    localStorage.clear();
    window.dispatchEvent(new StorageEvent('storage', { key: null, storageArea: localStorage }));
  };

  it('сверх спеки: вошёл, другая вкладка очистила хранилище (key: null) — вход с причиной «Вход закончился — войдите снова», кэш пуст', async () => {
    const client = signedInApp();
    await app();
    act(() => otherTabCleared());
    expect(status()).toBe(ENDED);
    expect(withData(client())).toEqual([]);
  });

  it('сверх спеки: на входе без причины другая вкладка очистила хранилище — причины нет: сеанса не было', () => {
    render(<App />);
    act(() => otherTabCleared());
    expect(login()).toBeInTheDocument();
    expect(screen.queryByRole('status')).toBeNull();
    expect(requests()).toHaveLength(0);
  });
});

describe('A702: возврат во вкладку', () => {
  it('A702: вошёл; уход из вкладки и возврат — «кто я» перечитан одним запросом, здоровье не перезапрошено', async () => {
    signedInApp();
    await waitFor(() => expect(status()).toBe(SERVER_OK));
    act(() => focusManager.setFocused(false));
    act(() => focusManager.setFocused(true));
    await waitFor(() => expect(requests(ME_PATH)).toHaveLength(2));
    await tick();
    expect(requests(ME_PATH)).toHaveLength(2);
    expect(requests(HEALTH)).toHaveLength(1);
  });
});
