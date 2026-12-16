// Экран входа (Ч1.10а): форма на карточке темы — «Почта», «Пароль», «Войти» — и строка причины.
// Вид «кто я» — в `./me`: здесь он замкнул бы круг через «кто я» на странице заглушки.
import { Button, Card, Container, PasswordInput, Text, TextInput, Title } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useRef, useState, type FormEvent } from 'react';

import { ApiError, LOGIN_PATH, postJson } from '../api/client';
import { isPass, type Pass } from '../api/pass';
import { words } from '../words';

import { isMe, type Me } from './me';
import { RefusalLine, useCountdown } from './refusal';

/** Причина на входе — ключ слов причин: «ended» — вход закончился, выход, простой, конец срока;
 *  `null` — первый вход, строки причины нет. */
export type Reason = keyof typeof words.session.reasons | null;

/** Вход удался: пропуск и «кто я» из ответа — провайдеру сеанса (A704). */
type Enter = (pass: Pass, me: Me) => void;

/** Ответ входа договора Ч1.9 — пропуск и «кто я», каждый своей проверкой. */
interface LoginReply {
  pass: Pass;
  me: Me;
}

const isLoginReply = (body: unknown): body is LoginReply =>
  typeof body === 'object' &&
  body !== null &&
  isPass((body as LoginReply).pass) &&
  isMe((body as LoginReply).me);

/** Предел строки тела входа по договору Ч1.9 — у обоих полей (A703). */
const MAX_LENGTH = 1024;

/** Отказ входа на экране: текст и что делать с формой. */
interface Refusal {
  text: string;
  again: boolean;
  wait: number | null;
}

/** Отказ — по виду ошибки клиента, не по тексту (A705–A708): текст — сервера или слова клиента как
 *  есть; неверные данные — пароль заново; срок — только у 429 сервиса: у 429 прокси формы нет. */
function refusalOf(error: Error): Refusal {
  const kind = error instanceof ApiError ? error.serverKind : null;
  const wait = error instanceof ApiError ? error.retryAfter : null;
  return {
    text: error.message,
    again: kind === 'bad-credentials',
    wait: kind === 'too-many-attempts' ? wait : null,
  };
}

/**
 * Форма входа. Пустое поле — подсказка у поля, запроса нет (A703); `aria-invalid` у пароля ставит
 * форма: `PasswordInput` Mantine 8.3.18 его на поле не пишет. Запрос в пути — второй не уходит: флаг
 * ставится до `mutate` и снимается в `onSettled` — два нажатия в одном такте `isPending` ещё не
 * видят; `isPending` — только вид кнопки (A709). Удача — пароль пуст и вход провайдеру (A704).
 */
function LoginForm({ onEnter }: { onEnter: Enter }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [tried, setTried] = useState(false);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const sending = useRef(false);
  const countdown = useCountdown();
  const login = useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      postJson(LOGIN_PATH, body, isLoginReply),
    // Копии пароля в кэше мутаций нет: после ответа мутация снята и сразу убрана (сверх спеки).
    gcTime: 0,
    onSettled: () => {
      sending.current = false;
      login.reset();
    },
    onSuccess: (reply) => {
      setPassword('');
      onEnter(reply.pass, reply.me);
    },
    onError: (error) => {
      const next = refusalOf(error);
      setRefusal(next);
      if (next.wait !== null) countdown.start(next.wait);
      if (!next.again) return;
      setPassword('');
      passwordRef.current?.focus();
    },
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (sending.current || countdown.left > 0) return;
    const empty = email === '' || password === '';
    setTried(empty);
    if (empty) return;
    sending.current = true;
    login.mutate({ email, password });
  };
  const emailHint = tried && email === '' ? words.login.emptyEmail : undefined;
  const passwordHint = tried && password === '' ? words.login.emptyPassword : undefined;
  return (
    <form noValidate onSubmit={submit}>
      <TextInput
        mt="md"
        type="email"
        autoComplete="username"
        maxLength={MAX_LENGTH}
        label={words.login.email}
        value={email}
        onChange={(event) => setEmail(event.currentTarget.value)}
        error={emailHint}
      />
      <PasswordInput
        mt="sm"
        ref={passwordRef}
        autoComplete="current-password"
        maxLength={MAX_LENGTH}
        label={words.login.password}
        value={password}
        onChange={(event) => setPassword(event.currentTarget.value)}
        error={passwordHint}
        aria-invalid={passwordHint !== undefined}
      />
      {refusal === null ? null : <RefusalLine text={refusal.text} left={countdown.left} />}
      <Button
        type="submit"
        variant="filled"
        mt="md"
        loading={login.isPending}
        disabled={countdown.left > 0}
      >
        {words.login.submit}
      </Button>
    </form>
  );
}

/** Вход — на том адресе, куда шёл человек (A697); причина — одной строкой над формой в области
 *  `role="status"` (A698, A700, A701); под формой — кто заводит учётку и сбрасывает пароль. */
export function LoginPage({ reason, onEnter }: { reason: Reason; onEnter: Enter }) {
  return (
    <Container component="main" size="xs" py="xl">
      <Card p="lg">
        <Title order={1}>{words.session.title}</Title>
        {reason === null ? null : (
          <Text role="status" mt="sm">
            {words.session.reasons[reason]}
          </Text>
        )}
        <LoginForm onEnter={onEnter} />
        <Text size="sm" mt="md">
          {words.login.help}
        </Text>
      </Card>
    </Container>
  );
}
