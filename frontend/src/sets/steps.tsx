// Шаги записи наборов (A1687–A1691): общий ход записи экранов, исход словами сервиса, переход и
// перечитывание наборов; набора нет — строка «Набора уже нет — список обновлён» и список заново.
// Переход всегда рисует место заново: устаревшие ответы кэша перечитываются, отметки и поля — с
// нуля.
import { Button } from '@mantine/core';
import { useQueryClient } from '@tanstack/react-query';

import { FORM_KEY } from '../api/auditForm';
import {
  failureOf,
  linesOf,
  minutesOf,
  remedyOf,
  useWaiting,
  useWrite,
  type Write,
} from '../api/failure';
import { SETS_KEY, type Outcome, type SetCard } from '../api/sets';
import { Countdown, RefusalBox } from '../theme/refusal';
import { words } from '../words';

const SAY = words.sets;

/** Место раздела: список, карточка набора или сборка — нового (`id` `null`) или своего. */
export type View = { at: 'list' } | { at: 'card'; id: number } | { at: 'build'; id: number | null };

/** При смене посещения показать только поздний итог, сохранив текущие поля. */
export type Go = (view: View, line?: string | null, lateLine?: string) => void;

/** Исход шага словами сервиса, с заглавной буквы: у сервиса они продолжают строку команды; без
 *  записи — «Без изменений» (A1687). */
const outcomeLine = (outcome: Outcome): string =>
  outcome.written ? outcome.words.charAt(0).toUpperCase() + outcome.words.slice(1) : SAY.unchanged;

/** Куда после удачи: набор удалён целиком — к списку, иначе — к его карточке. */
export const placeOf = (outcome: Outcome): View =>
  outcome.set_id === null ? { at: 'list' } : { at: 'card', id: outcome.set_id };

export interface Steps extends Write {
  /** Шаг: запрос и куда после удачи. */
  step: (call: () => Promise<Outcome>, next: (outcome: Outcome) => View) => void;
  /** После конфликта состава перечитать карточку без перехода. */
  refresh: () => void;
}

export function useSteps(go: Go, here: View, refreshDraft?: () => void): Steps {
  const client = useQueryClient();
  const write = useWrite();
  // Наборы перечитает новое место; форма создания аудита стоит на той же странице — открытая
  // перечитывается сразу, и шаг её ответа не ждёт.
  const stale = (): Promise<void> => {
    void client.invalidateQueries({ queryKey: FORM_KEY });
    return client.invalidateQueries({ queryKey: SETS_KEY, refetchType: 'none' });
  };
  const step: Steps['step'] = (call, next) =>
    write.run(async () => {
      const id = here.at === 'list' ? null : here.id;
      const card = id === null ? undefined : client.getQueryData<SetCard>([...SETS_KEY, 'set', id]);
      const source = card?.name ?? (id === null ? null : SAY.setNumber(id));
      let view: View = { at: 'list' };
      let line: string = SAY.gone;
      let lateLine: string = SAY.goneLate;
      try {
        const outcome = await call();
        view = next(outcome);
        line = outcomeLine(outcome);
        lateLine = line;
      } catch (error) {
        if (failureOf(error).kind !== 'gone') throw error;
      }
      await stale();
      go(view, line, source === null ? lateLine : SAY.lateOutcome(source, lateLine));
    });
  const refresh = (): void => {
    if (refreshDraft && write.refused?.failure.kind === 'conflict') {
      void stale();
      refreshDraft();
      return;
    }
    void stale().then(() => go(here));
  };
  return { ...write, step, refresh };
}

/** Отказ шага: строки и причины — общим видом; «Обновить» или «Повторить» не раньше срока. */
export function StepRefusal({ steps }: { steps: Steps }) {
  const { refused } = steps;
  const { left } = useWaiting(refused);
  if (refused === null) return null;
  const remedy = remedyOf(refused.failure);
  return (
    <>
      <RefusalBox lines={linesOf(refused.failure)} reasons={refused.failure.reasons}>
        {remedy === 'refresh' ? <Button onClick={steps.refresh}>{SAY.refresh}</Button> : null}
        {remedy === 'retry' ? (
          <Button disabled={left > 0} loading={steps.pending} onClick={steps.retry}>
            {SAY.retry}
          </Button>
        ) : null}
      </RefusalBox>
      <Countdown minutes={minutesOf(left)} />
    </>
  );
}
