// Правка справочника на экране (A1653–A1658): поля правки, предпросмотр, запись и отказы. Шаги —
// общим ходом записи экранов (`useWrite`): шаг в пути — второй не уходит, «Повторить» — тот же шаг.
import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useState } from 'react';

import { useWrite, type Refused } from '../api/failure';
import {
  previewChanges,
  REFERENCE_KEY,
  saveChanges,
  type CheckRow,
  type Report,
} from '../api/reference';

import { changeBody, keyOf, normalized, withEdit, type Change } from './edit';

type Step = 'view' | 'edit' | 'preview';

export interface Editing {
  step: Step;
  edits: ReadonlyMap<string, Change>;
  /** Что ввёл человек — по ключу правки: поле показывает ввод, а не строку договора. */
  texts: ReadonlyMap<string, string>;
  report: Report | null;
  saved: number | null;
  refused: Refused | null;
  pending: boolean;
  start: () => void;
  put: (change: Change, row: CheckRow) => void;
  check: () => void;
  save: () => void;
  back: () => void;
  cancel: () => void;
  refresh: () => void;
  retry: () => void;
}

function useFields() {
  const [edits, setEdits] = useState<ReadonlyMap<string, Change>>(() => new Map());
  const [texts, setTexts] = useState<ReadonlyMap<string, string>>(() => new Map());
  const put = useCallback((change: Change, row: CheckRow) => {
    setTexts((was) => new Map(was).set(keyOf(change), change.value));
    setEdits((was) => withEdit(was, { ...change, value: normalized(change.value) }, row));
  }, []);
  const clear = useCallback(() => {
    setEdits(new Map());
    setTexts(new Map());
  }, []);
  return { edits, texts, put, clear };
}

/** Правка справочника редакции `expected` — той, что видит человек. */
export function useEditing(expected: number): Editing {
  const client = useQueryClient();
  const fields = useFields();
  const write = useWrite();
  const [step, setStep] = useState<Step>('view');
  const [report, setReport] = useState<Report | null>(null);
  const [saved, setSaved] = useState<number | null>(null);
  const reset = (): void => {
    fields.clear();
    setReport(null);
    setStep('view');
  };
  const reread = (): Promise<void> => client.invalidateQueries({ queryKey: REFERENCE_KEY });
  const body = changeBody(expected, fields.edits);
  return {
    step,
    edits: fields.edits,
    texts: fields.texts,
    report,
    saved,
    refused: write.refused,
    pending: write.pending,
    start: () => {
      setSaved(null);
      setStep('edit');
    },
    put: fields.put,
    check: () =>
      write.run(async () => {
        setReport(await previewChanges(body));
        setStep('preview');
      }),
    save: () =>
      write.run(async () => {
        setSaved((await saveChanges(body)).number);
        reset();
        await reread();
      }),
    back: () => setStep('edit'),
    cancel: () => {
      write.dismiss();
      reset();
    },
    refresh: () => {
      write.dismiss();
      reset();
      void reread();
    },
    retry: write.retry,
  };
}
