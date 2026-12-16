// Ворота сеанса (Ч1.10а, Ч1.10б): пропуск есть — «кто я» запросом кэша, затем приложение; нет —
// вход на том же адресе (A696–A699, A704). Потеря пропуска — кэш пуст и вход с причиной
// (A700, A701); признак «сменить пароль» — страница смены вместо приложения (A710, A1613).
// Ч1.10б: выход на всех устройствах (A713–A715), жизнь входа — продление, простой и конец срока
// (`lifetime.ts`), смена пароля — новый вход (A1615), ответ с пропуском — только поверх пропуска
// того же входа (A1622).
import { Button, Container, Group, Paper, Text } from '@mantine/core';
import {
  type QueryClient,
  useQuery,
  useQueryClient,
  type UseQueryResult,
} from '@tanstack/react-query';
import { Fragment, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

import { ApiError, getJson, onSession, postEmpty, type SessionEvent } from '../api/client';
import { useReading } from '../api/failure';
import { dropPass, loginOf, PASS_KEY, readPass, savePass, type Pass } from '../api/pass';
import { words } from '../words';

import { ChangePasswordPage } from './ChangePasswordPage';
import { type Back, type Session, SessionContext } from './context';
import { useLifetime, type Lifetime } from './lifetime';
import { LoginPage, type Reason } from './LoginPage';
import { isMe, type Me } from './me';

export const LOGOUT_PATH = '/api/auth/logout';

/** Пропуск есть — вошёл: ждём «кто я» или знаем его, `change` — сервер велел сменить пароль; нет —
 *  вход с причиной. `back` — откуда пришли на вход (Ч1.11, A1640): у входа через экран входа он
 *  есть, у пропуска из хранилища и после смены пароля — `null`. */
type Entry =
  | { pass: true; change: boolean; back: Back | null }
  | { pass: false; reason: Reason; back: Back };

/** Вход по хранилищу сейчас. Новый объект — новая отрисовка: после `clear()` наблюдатель «кто я»
 *  строит запрос заново только на ней (проба T0 3). */
const entryOf = (reason: Reason, back: Back): Entry =>
  readPass() ? { pass: true, change: false, back } : { pass: false, reason, back };

/** Корень приложения — адрес вкладки на экране входа после ухода изнутри (A1644). */
const ROOT = '/';

/** Первый вход вкладки: пропуск в хранилище — без экрана входа; нет — с этого адреса, никого. */
const firstEntry = (): Entry =>
  readPass()
    ? { pass: true, change: false, back: null }
    : { pass: false, reason: null, back: { path: window.location.pathname, who: null } };

/** Событие клиента — причина конца входа; «сменить пароль» — не конец. */
const REASONS: Partial<Record<SessionEvent, Reason>> = {
  ended: 'ended',
  idle: 'idle',
  expired: 'expired',
};

/**
 * События клиента и хранилища. Отказ 403 `signed-out` и просроченный пропуск — конец входа, кроме
 * отказа выхода: выход назовёт причину сам (A714). Ключ пропуска другой вкладки — `follow` жизни
 * входа: тот же вход с новым пропуском — взять его, кэш цел (A1607); другой вход, снятый ключ и
 * очистка хранилища (`key: null`) — потеря (A700, A701, A1601). «Сменить пароль» клиента —
 * страница смены (A710).
 */
function useEvents(
  lose: (reason: Reason) => void,
  change: () => void,
  life: Lifetime,
  leaving: { current: boolean },
): void {
  useEffect(
    () =>
      onSession((event) => {
        const reason = REASONS[event];
        if (reason === undefined) change();
        else if (!(event === 'ended' && leaving.current)) lose(reason);
      }),
    [lose, change, leaving],
  );
  useEffect(() => {
    const listen = (event: StorageEvent): void => {
      if (event.key === PASS_KEY || event.key === null) life.follow(readPass(), event.key === null);
    };
    window.addEventListener('storage', listen);
    return () => window.removeEventListener('storage', listen);
  }, [life]);
}

/**
 * Ждём «кто я»: до первого ответа — «Проверяем вход…»; сбой — словами клиента или текстом сервера
 * и «Повторить», повтор — один запрос (A699), не раньше срока ответа «занято». Срок и прежний
 * ответ, пока едет повтор, держит общее чтение экранов `useReading` (`UI_RULES.md`, «Отказы на
 * экране»).
 */
function Checking({ me }: { me: UseQueryResult<Me> }) {
  const { failure, waiting, loading, onRetry } = useReading(me);
  return (
    <Container component="main" py="xl">
      <Text role="status">{failure ?? words.session.checking}</Text>
      {failure === null ? null : (
        <Button mt="sm" disabled={waiting} loading={loading} onClick={onRetry}>
          {words.session.retry}
        </Button>
      )}
    </Container>
  );
}

/** Полоса за 2 мин до конца простоя и «Продолжить работу» — продление (A1612). */
function Warning({ onGoOn }: { onGoOn: () => void }) {
  return (
    <Paper role="alert" p="sm" radius={0}>
      <Group justify="center" gap="md">
        <Text>{words.session.warning}</Text>
        <Button onClick={onGoOn}>{words.session.goOn}</Button>
      </Group>
    </Paper>
  );
}

/** Выход (A713–A715): одно нажатие — один запрос; 204 и 403 `signed-out` — «вышли на всех
 *  устройствах»; прочее — «сервер не подтвердил выход», и здесь вышли всё равно (вопрос 1 спеки):
 *  пропуск этого входа снят, кэш пуст. Вход, а не токен: нажатие «Выйти» могло и продлить его, и
 *  продлённый пропуск остался бы в хранилище. Пропуск нового входа цел. */
function useLeave(finish: (reason: Reason) => void) {
  const leaving = useRef(false);
  const [busy, setBusy] = useState(false);
  const leave = useCallback(() => {
    if (leaving.current) return;
    leaving.current = true;
    setBusy(true);
    const leftLogin = loginOf(readPass());
    postEmpty(LOGOUT_PATH)
      .then(
        (): Reason => 'bye',
        (error: unknown): Reason =>
          error instanceof ApiError && error.kind === 'signed-out' ? 'bye' : 'unconfirmed',
      )
      .then((reason) => {
        const now = readPass();
        if (now !== null && loginOf(now) === leftLogin) dropPass(now.token);
        leaving.current = false;
        setBusy(false);
        finish(reason);
      })
      .catch(() => undefined);
  }, [finish]);
  return { leaving, busy, leave };
}

/**
 * Вход вкладки. Уход на вход — выход (`finish`) или потеря пропуска (`lose`): кэш пуст, строки
 * после смены пароля нет, а адрес вкладки и учётка запомнены до `clear()`, пока «кто я» в кэше
 * (Ч1.11, A1640). Путь — в памяти вкладки, в адресе — корень: перезагрузка экрана входа пути
 * прежней страницы не найдёт и не отдаст его «ничьим» (A1644). «Кто я» не пришёл — чей был вход,
 * неизвестно, и возврата нет никому. «Сменить пароль» клиента — `change`.
 */
function useEntry(client: QueryClient, say: (notice: string | null) => void) {
  const [entry, setEntry] = useState(firstEntry);
  const away = useCallback((): Back => {
    const who = client.getQueryData<Me>(['me'])?.id ?? null;
    const back = { path: who === null ? ROOT : window.location.pathname, who };
    window.history.replaceState(null, '', ROOT);
    client.clear();
    say(null);
    return back;
  }, [client, say]);
  const finish = useCallback(
    (reason: Reason) => {
      const back = away();
      setEntry({ pass: false, reason, back });
    },
    [away],
  );
  const lose = useCallback(
    (reason: Reason) => {
      const back = away();
      setEntry((was) => (was.pass ? entryOf(reason, back) : entryOf(was.reason, was.back)));
    },
    [away],
  );
  const change = useCallback(
    () => setEntry((was) => (was.pass ? { ...was, change: true } : was)),
    [],
  );
  return { entry, setEntry, finish, lose, change };
}

/**
 * Ворота сеанса над приложением. «Кто я» — запрос кэша `['me']`: `clear()` того же клиента снимает
 * его вместе с данными прежнего входа (A700, A701). Он свежий, пока его не перечитали, и
 * перечитывается при возврате во вкладку — только он (A702): так «кто я» из ответа входа ложится в
 * кэш без второго запроса (A704, проба T0 7). Причина «ended» — только если вкладка была внутри: на
 * входе без причины сеанса не было, и чужая очистка хранилища его не кончает. Новый вход без
 * отрисовки «Проверяем вход…» (смена пароля) — новое поколение приложения: его запросы — заново.
 */
export function SessionProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);
  const [generation, setGeneration] = useState(0);
  const { entry, setEntry, finish, lose, change } = useEntry(client, setNotice);
  const life = useLifetime(entry.pass, lose);
  const out = useLeave(finish);
  const begin = useCallback(
    (pass: Pass, me: Me) => {
      savePass(pass);
      life.note(pass);
      client.setQueryData(['me'], me);
      setEntry((was) => ({ pass: true, change: false, back: was.pass ? null : was.back }));
    },
    [client, life, setEntry],
  );
  const enter = useCallback(
    (pass: Pass, me: Me) => {
      setNotice(null);
      begin(pass, me);
    },
    [begin],
  );
  const changed = useCallback(
    (pass: Pass, me: Me, sent: string | null) => {
      // «Выйти» уже нажато — новый вход не начинаем: его пропуск пережил бы выход (A713).
      if (out.leaving.current || sent === null || loginOf(readPass()) !== sent) return;
      client.clear();
      setNotice(words.password.changed);
      setGeneration((g) => g + 1);
      begin(pass, me);
    },
    [client, begin, out.leaving],
  );
  useEvents(lose, change, life, out.leaving);
  const me = useQuery({
    queryKey: ['me'],
    queryFn: ({ signal }) => getJson('/api/auth/me', isMe, { signal }),
    enabled: entry.pass,
    staleTime: Infinity,
    refetchOnWindowFocus: 'always',
  });
  const reread = useCallback(() => void client.invalidateQueries({ queryKey: ['me'] }), [client]);
  const back = entry.pass ? entry.back : null;
  const session = useMemo<Session | null>(
    () =>
      me.data === undefined
        ? null
        : {
            me: me.data,
            leaving: out.busy,
            leave: out.leave,
            changed,
            notice,
            back,
            renewals: life.renewals,
            reread,
          },
    [me.data, out.busy, out.leave, changed, notice, back, life.renewals, reread],
  );
  if (!entry.pass) return <LoginPage reason={entry.reason} onEnter={enter} />;
  if (session === null) return <Checking me={me} />;
  const forced = entry.change || session.me.must_change_password;
  return (
    <SessionContext.Provider value={session}>
      {life.warning ? <Warning onGoOn={life.goOn} /> : null}
      {forced ? <ChangePasswordPage /> : <Fragment key={generation}>{children}</Fragment>}
    </SessionContext.Provider>
  );
}
