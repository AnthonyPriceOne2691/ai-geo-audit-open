// Отказ формы на экране (Ч1.10а, Ч1.10б): строка отказа и обратный счёт срока 429. Общие у входа и
// смены пароля: срок и запертая кнопка — одни и те же (A706, A1617).
import { Text } from '@mantine/core';
import { useCallback, useEffect, useState } from 'react';

import { words } from '../words';

/**
 * Обратный счёт срока 429 (A706): срок — отметкой часов, тик раз в секунду лишь перечитывает их, и
 * фоновая вкладка с редкими таймерами после возврата видит верный остаток. Один `setInterval` на
 * весь срок: цепочку `setTimeout` из эффекта под одним `act` React откладывает (проба T0 5).
 */
export function useCountdown(): { left: number; start: (seconds: number) => void } {
  const [deadline, setDeadline] = useState<number | null>(null);
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (deadline === null) return undefined;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [deadline]);
  const left = deadline === null ? 0 : Math.max(0, Math.ceil((deadline - now) / 1000));
  if (deadline !== null && left === 0) setDeadline(null);
  const start = useCallback((seconds: number) => {
    const at = Date.now();
    setNow(at);
    setDeadline(at + seconds * 1000);
  }, []);
  return { left, start };
}

/** Отказ у формы — `role="alert"`; срок — обратным счётом под ним, пока он идёт (A706), своей
 *  областью `role="timer"`: счёт меняется каждую секунду, и объявлять каждую нельзя. */
export function RefusalLine({ text, left }: { text: string; left: number }) {
  return (
    <>
      <Text role="alert" mt="md">
        {text}
      </Text>
      {left > 0 ? (
        <Text role="timer" mt="xs">
          {words.login.retryIn(left)}
        </Text>
      ) : null}
    </>
  );
}
