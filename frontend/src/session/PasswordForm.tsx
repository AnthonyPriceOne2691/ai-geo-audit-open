// Форма смены пароля (Ч1.10б): своего — под блоком «кто я» (A1614), разового — на странице смены
// (A1613). Новый пароль — один раз, рядом кнопка показа (вопрос 4 спеки). Удача — новый вход:
// пропуск и «кто я» из ответа (A1615); отказ 422 — фраза таблицы спеки у своего поля (A1616); 429 —
// срок и запертая кнопка, 503 — текст и повтор (A1617). Пароли живут только в полях и в теле
// запроса: после ответа поля пусты, мутация снята (A1619).
import { Button, PasswordInput } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useRef, useState, type FormEvent } from 'react';

import { ApiError, postJson } from '../api/client';
import { isPass, loginOf, readPass, type Pass } from '../api/pass';
import { words } from '../words';

import { useSession } from './context';
import { isMe, type Me } from './me';
import { RefusalLine, useCountdown } from './refusal';

export const PASSWORD_PATH = '/api/auth/password';

/** Поле формы по полю тела договора Ч1.9: `current` — текущий или временный, `new` — новый. */
type Field = 'current' | 'new';

interface ChangeReply {
  pass: Pass;
  me: Me;
}

const isChangeReply = (body: unknown): body is ChangeReply =>
  typeof body === 'object' &&
  body !== null &&
  isPass((body as ChangeReply).pass) &&
  isMe((body as ChangeReply).me);

/** Отказ смены на экране: фразы у полей, строка отказа и срок до повтора. */
interface Refusal {
  fields: Partial<Record<Field, string>>;
  text: string | null;
  wait: number | null;
}

/** Фраза отказа 422 у поля: «не подошёл» у разового — своя; незнакомый вид — запасная фраза. */
function phraseOf(field: Field, type: string, forced: boolean): string {
  const { refusals } = words.password;
  if (field === 'current' && type === 'password_wrong' && forced) return refusals.temporary_wrong;
  const byType: Readonly<Record<string, string | undefined>> = refusals;
  return (Object.hasOwn(refusals, type) ? byType[type] : undefined) ?? refusals.other;
}

/** Отказ по виду ошибки клиента: 422 `invalid` — у полей (поле не наше — у нового), прочее —
 *  строкой; срок — только у 429 сервиса (как у входа, A707). */
function refusalOf(error: Error, forced: boolean): Refusal {
  if (!(error instanceof ApiError)) return { fields: {}, text: error.message, wait: null };
  if (error.status === 422 && error.serverKind === 'invalid') {
    const fields: Partial<Record<Field, string>> = {};
    for (const { field, type } of error.fields) {
      const own: Field = field === 'current' ? 'current' : 'new';
      fields[own] ??= phraseOf(own, type, forced);
    }
    if (Object.keys(fields).length === 0) fields.new = words.password.refusals.other;
    return { fields, text: null, wait: null };
  }
  const wait = error.serverKind === 'too-many-attempts' ? error.retryAfter : null;
  return { fields: {}, text: error.message, wait };
}

const NO_REFUSAL: Refusal = { fields: {}, text: null, wait: null };

/** Запрос смены: пароли — в теле и в переменных мутации; вход, с которым он ушёл. */
interface Change {
  body: { current: string; new: string };
  sent: string | null;
}

/**
 * Форма смены. `forced` — разовый пароль: первое поле «Временный пароль». Второе нажатие, пока
 * ответа нет, запроса не шлёт: флаг ставится до `mutate` (A1618, как A709). Мутация снята после
 * ответа и убрана сразу — копии паролей в кэше мутаций нет (A1619).
 */
export function PasswordForm({ forced }: { forced: boolean }) {
  const session = useSession();
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [refusal, setRefusal] = useState<Refusal>(NO_REFUSAL);
  const sending = useRef(false);
  const countdown = useCountdown();
  const change = useMutation({
    mutationFn: ({ body }: Change) => postJson(PASSWORD_PATH, body, isChangeReply),
    gcTime: 0,
    onSettled: () => {
      sending.current = false;
      change.reset();
      setCurrent('');
      setNext('');
    },
    onSuccess: (reply, { sent }) => session?.changed(reply.pass, reply.me, sent),
    onError: (error) => {
      const shown = refusalOf(error, forced);
      setRefusal(shown);
      if (shown.wait !== null) countdown.start(shown.wait);
    },
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (sending.current || countdown.left > 0) return;
    sending.current = true;
    setRefusal(NO_REFUSAL);
    change.mutate({ body: { current, new: next }, sent: loginOf(readPass()) });
  };
  return (
    <form noValidate onSubmit={submit}>
      <PasswordInput
        mt="md"
        autoComplete="current-password"
        label={forced ? words.password.temporary : words.password.current}
        value={current}
        onChange={(event) => setCurrent(event.currentTarget.value)}
        error={refusal.fields.current}
        aria-invalid={refusal.fields.current !== undefined}
      />
      <PasswordInput
        mt="sm"
        autoComplete="new-password"
        label={words.password.next}
        value={next}
        onChange={(event) => setNext(event.currentTarget.value)}
        error={refusal.fields.new}
        aria-invalid={refusal.fields.new !== undefined}
      />
      {refusal.text === null ? null : <RefusalLine text={refusal.text} left={countdown.left} />}
      <Button
        type="submit"
        variant="filled"
        mt="md"
        loading={change.isPending}
        disabled={countdown.left > 0}
      >
        {words.password.submit}
      </Button>
    </form>
  );
}
