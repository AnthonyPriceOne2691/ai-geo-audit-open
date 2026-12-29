// Состояния запроса у экрана «Аудиты» и карточки (Ч3.12б2, перенос из а и б1): текст сбоя до
// данных, срок `Retry-After`, сбой до данных — текст и «Повторить запрос», строка «Не обновилось»
// после данных и полоса заготовки. Одно правило у таблицы и карточки (A806, A808, A853).
import { Button, Group, Text } from '@mantine/core';
import type { UseQueryResult } from '@tanstack/react-query';
import { useEffect, useState } from 'react';

import { ApiError } from '../api/client';
import { cssVar } from '../theme/tokens';
import { words } from '../words';

import { formatClock } from './format';

/** Текст сбоя до данных. У запроса без данных библиотека стирает ошибку на каждой новой попытке:
 *  прежний ответ, пока едет повтор, помнит экран — как ворота сеанса (`UI_RULES.md`, «Отказы на
 *  экране»). Помнит только для своей области `scope` — вида и страницы экрана, номера карточки:
 *  где сбоя не было, его и нет. */
function useFailureText(error: Error | null, scope: string): string | null {
  const [last, setLast] = useState<{ scope: string; text: string | null }>({ scope, text: null });
  const before = last.scope === scope ? last.text : null;
  const text = error?.message ?? before;
  if (last.scope !== scope || text !== last.text) setLast({ scope, text });
  return text;
}

/** Ждём срок `Retry-After` отказа: до него «Повторить запрос» не нажимается (A808). */
export function useWaiting(error: Error | null, failedAt: number): boolean {
  const seconds = error instanceof ApiError ? error.retryAfter : null;
  const until = seconds === null ? 0 : failedAt + seconds * 1000;
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (now >= until) return undefined;
    // Длинный срок ждём частями в пределах допустимой задержки таймера браузера.
    const left = Math.max(0, until - Date.now());
    const timer = setTimeout(() => setNow(Date.now()), Math.min(left, 2_147_483_647));
    return () => clearTimeout(timer);
  }, [now, until]);
  return now < until;
}

export interface Retry {
  fetching: boolean;
  waiting: boolean;
  onRetry: () => void;
}

/** Состояния запроса для экрана: текст сбоя до данных своей области `scope`, текст строки «Не
 *  обновилось» и повтор кнопкой — не раньше срока `Retry-After`, двойное нажатие — один запрос.
 *  Строку снимает только удача: у страницы без своих данных («Дальше» не прочлось) библиотека
 *  стирает ошибку на повторе — текст даёт память `failure`. */
export function useReading<T>(query: UseQueryResult<T>, scope: string) {
  const { data, error, isFetching, errorUpdatedAt } = query;
  const failure = useFailureText(error, scope);
  const stale = data === undefined ? failure : (error?.message ?? null);
  const retry: Retry = {
    fetching: isFetching,
    waiting: useWaiting(error, errorUpdatedAt),
    onRetry: () => void query.refetch({ cancelRefetch: false }),
  };
  return { failure, stale, retry };
}

/** Сбой до данных: текст — в области `role="status"`; повтор — кнопкой, не раньше срока. */
export function Failure({ text, waiting, fetching, onRetry }: Retry & { text: string }) {
  return (
    <>
      <Text role="status">{text}</Text>
      <Group mt="sm" justify="center">
        <Button loading={fetching} disabled={waiting} onClick={onRetry}>
          {words.audits.retry}
        </Button>
      </Group>
    </>
  );
}

/** Сбой после данных — над ними, в области `role="status"`: данные в неё не входят, иначе опрос
 *  объявлял бы их каждые 5 с. Повтор — не раньше срока, как до данных. */
export function Stale({
  text,
  at,
  waiting,
  fetching,
  onRetry,
}: Retry & { text: string; at: number }) {
  return (
    <Group role="status" mt="md" justify="space-between">
      <Text>{words.audits.stale(text, formatClock(at))}</Text>
      <Button loading={fetching} disabled={waiting} onClick={onRetry}>
        {words.audits.retry}
      </Button>
    </Group>
  );
}

/** Полоса заготовки до первого ответа: на токенах, без анимации — экран обновляется сам. */
export function Blank() {
  return (
    <span
      style={{
        display: 'inline-block',
        width: '4rem',
        height: '0.75rem',
        backgroundColor: cssVar('sunken'),
        borderRadius: cssVar('radiusControl'),
      }}
    />
  );
}
