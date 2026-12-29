// Ворота сеанса (Ч1.10а): пропуск есть — «кто я» запросом кэша, затем приложение; нет — вход на
// том же адресе (A696–A699, A704). Потеря пропуска — кэш пуст и вход с причиной (A700, A701);
// признак «сменить пароль» — страница смены вместо приложения (A710).
import { Button, Container, Text, Title } from '@mantine/core';
import { useQuery, useQueryClient, type UseQueryResult } from '@tanstack/react-query';
import { useCallback, useEffect, useState, type ReactNode } from 'react';

import { getJson, onSession, type SessionEvent } from '../api/client';
import { PASS_KEY, readPass, savePass, type Pass } from '../api/pass';
import { onXlsSession } from '../api/xls';
import { words } from '../words';

import { isMe, LoginPage, type Me, type Reason } from './LoginPage';

/** Пропуск есть — вошёл: ждём «кто я» или знаем его, `change` — сервер велел сменить пароль; нет —
 *  вход с причиной. */
type Entry = { pass: true; change: boolean } | { pass: false; reason: Reason };

/** Вход по хранилищу сейчас. Новый объект — новая отрисовка: после `clear()` наблюдатель «кто я»
 *  строит запрос заново только на ней (проба T0 3). */
const entryOf = (reason: Reason): Entry =>
  readPass() ? { pass: true, change: false } : { pass: false, reason };

/** События клиента и хранилища. Потеря пропуска — «сеанс закончился» клиента и ключ пропуска,
 *  снятый или положенный другой вкладкой (A700, A701), и полная очистка хранилища другой вкладкой
 *  (`key: null`): ключа пропуска после неё нет. «Сменить пароль» клиента — страница смены (A710). */
function useEvents(lose: () => void, change: () => void): void {
  useEffect(() => {
    const handle = (event: SessionEvent): void => {
      if (event === 'ended') lose();
      else change();
    };
    const offClient = onSession(handle);
    const offXls = onXlsSession(handle);
    return () => {
      offClient();
      offXls();
    };
  }, [lose, change]);
  useEffect(() => {
    const listen = (event: StorageEvent): void => {
      if (event.key === PASS_KEY || event.key === null) lose();
    };
    window.addEventListener('storage', listen);
    return () => window.removeEventListener('storage', listen);
  }, [lose]);
}

/**
 * Ждём «кто я»: до первого ответа — «Проверяем вход…»; сбой — словами клиента или текстом сервера
 * и «Повторить», повтор — один запрос (A699). Пока едет повтор, на экране прежний ответ, кнопка в
 * загрузке (`UI_RULES.md`, «Отказы на экране»): у запроса без данных библиотека стирает ошибку на
 * каждой новой попытке, и прежний ответ помнит сам экран.
 */
function Checking({ me }: { me: UseQueryResult<Me> }) {
  const [said, setSaid] = useState<string | null>(null);
  const failure = me.error?.message ?? said;
  if (failure !== said) setSaid(failure);
  return (
    <Container component="main" py="xl">
      <Text role="status">{failure ?? words.session.checking}</Text>
      {failure === null ? null : (
        <Button
          mt="sm"
          loading={me.isFetching}
          onClick={() => void me.refetch({ cancelRefetch: false })}
        >
          {words.session.retry}
        </Button>
      )}
    </Container>
  );
}

/** Признак «сменить пароль» (A710): данных приложения нет; форма смены и «Выйти» — Ч1.10б. */
function ChangePassword() {
  return (
    <Container component="main" py="xl">
      <Title order={1}>{words.login.changePassword}</Title>
    </Container>
  );
}

/**
 * Ворота сеанса над приложением. «Кто я» — запрос кэша `['me']`: `clear()` того же клиента снимает
 * его вместе с данными прежнего входа (A700, A701). Он свежий, пока его не перечитали, и
 * перечитывается при возврате во вкладку — только он (A702): так «кто я» из ответа входа ложится в
 * кэш без второго запроса (A704, проба T0 7). Причина «ended» — только если вкладка была внутри: на
 * входе без причины сеанса не было, и чужая очистка хранилища его не кончает.
 */
export function SessionProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [entry, setEntry] = useState(() => entryOf(null));
  const lose = useCallback(() => {
    client.clear();
    setEntry((was) => entryOf(was.pass ? 'ended' : was.reason));
  }, [client]);
  const change = useCallback(
    () => setEntry((was) => (was.pass ? { ...was, change: true } : was)),
    [],
  );
  const enter = useCallback(
    (pass: Pass, me: Me) => {
      savePass(pass);
      client.setQueryData(['me'], me);
      setEntry({ pass: true, change: false });
    },
    [client],
  );
  useEvents(lose, change);
  const me = useQuery({
    queryKey: ['me'],
    queryFn: ({ signal }) => getJson('/api/auth/me', isMe, { signal }),
    enabled: entry.pass,
    staleTime: Infinity,
    refetchOnWindowFocus: 'always',
  });
  if (!entry.pass) return <LoginPage reason={entry.reason} onEnter={enter} />;
  if (me.data === undefined) return <Checking me={me} />;
  return entry.change || me.data.must_change_password ? <ChangePassword /> : <>{children}</>;
}
