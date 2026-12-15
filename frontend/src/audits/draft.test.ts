// Черновик формы создания аудита и запомненный запрос (Ч3.11б, К8, К9): только память модуля, ключ
// запроса — новый на каждое «Запустить», правка поля и стирание снимают запомненное.
import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  claimDraft,
  clearDraft,
  lastUnsure,
  launch,
  noteUnsure,
  readDraft,
  remembered,
  settle,
  writeDraft,
} from './draft';
import { EMPTY_DRAFT } from './form';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

afterEach(() => {
  clearDraft();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('черновик в памяти модуля', () => {
  it('A1418: пустой до ввода; введённое читается тем же видом', () => {
    expect(readDraft()).toBe(EMPTY_DRAFT);
    const next = { ...EMPTY_DRAFT, domain: 'приклад.example' };
    writeDraft(next);
    expect(readDraft()).toBe(next);
  });

  it('A1418: стирание — пустой черновик и запомненного нет', () => {
    writeDraft({ ...EMPTY_DRAFT, queries: 'один' });
    launch('{}');
    clearDraft();
    expect(readDraft()).toBe(EMPTY_DRAFT);
    expect(remembered()).toBeNull();
  });

  it('A1418: черновик под другим пропуском — стёрт вместе с запомненным; под тем же — цел', () => {
    claimDraft('t1');
    const typed = { ...EMPTY_DRAFT, domain: 'приклад.example' };
    writeDraft(typed);
    const sent = launch('{}', () => 'k1');
    claimDraft('t1');
    expect([readDraft(), remembered()]).toEqual([typed, sent]);
    claimDraft('t2');
    expect([readDraft(), remembered()]).toEqual([EMPTY_DRAFT, null]);
  });

  it('A1418: пропуска нет — черновик прежнего стёрт; вход после выхода — тоже пусто', () => {
    claimDraft('t1');
    writeDraft({ ...EMPTY_DRAFT, domain: 'приклад.example' });
    claimDraft(null);
    expect(readDraft()).toBe(EMPTY_DRAFT);
    writeDraft({ ...EMPTY_DRAFT, domain: 'без пропуска' });
    claimDraft('t1');
    expect(readDraft()).toBe(EMPTY_DRAFT);
  });

  it('A1418: в хранилище браузера ничего не пишется', () => {
    const write = vi.spyOn(Storage.prototype, 'setItem');
    // в jsdom IndexedDB нет: шпион на его месте поймает и открытие базы
    const open = vi.fn();
    vi.stubGlobal('indexedDB', { open });
    writeDraft({ ...EMPTY_DRAFT, domain: 'приклад.example' });
    settle(launch('{"domain":"приклад.example"}'));
    clearDraft();
    expect(write).not.toHaveBeenCalled();
    expect(open).not.toHaveBeenCalled();
    expect(localStorage).toHaveLength(0);
    expect(sessionStorage).toHaveLength(0);
  });
});

describe('ключ запроса', () => {
  it('A1408, A1412: каждое «Запустить» — новый UUID; тело запоминается побайтно', () => {
    const first = launch('{"a":1}');
    const second = launch('{"a":1}');
    expect(first.key).toMatch(UUID);
    expect(second.key).toMatch(UUID);
    expect(second.key).not.toBe(first.key);
    expect(remembered()).toEqual({ key: second.key, body: '{"a":1}' });
  });

  it('A1408: ключ — от `crypto.randomUUID`, если вызывающий не дал своего', () => {
    vi.spyOn(crypto, 'randomUUID').mockReturnValue('00000000-0000-4000-8000-000000000001');
    expect(launch('{}').key).toBe('00000000-0000-4000-8000-000000000001');
  });

  it('A1414: правка поля снимает запомненное', () => {
    launch('{}', () => 'k1');
    writeDraft({ ...EMPTY_DRAFT, queries: 'два' });
    expect(remembered()).toBeNull();
  });

  it('A1410: исход известен — запомненное снято', () => {
    const sent = launch('{}', () => 'k1');
    settle(sent);
    expect(remembered()).toBeNull();
  });

  it('ответ на прежний запрос не снимает нового', () => {
    const old = launch('{}', () => 'k1');
    const current = launch('{}', () => 'k2');
    settle(old);
    expect(remembered()).toBe(current);
  });

  it('A1409: ответ на запрос до стирания не трогает запомненного после него', () => {
    const old = launch('{}', () => 'k1');
    clearDraft();
    const current = launch('{}', () => 'k2');
    settle(old);
    expect(remembered()).toBe(current);
  });
});

describe('неизвестный исход запомненного запроса — переживает уход с формы', () => {
  const SAID = { text: 'Запусков слишком много — подождите', unknown: false, until: 125_000 };

  it('ответ на запомненный запрос пишет исход; уход и возврат его читают', () => {
    const sent = launch('{}', () => 'k1');
    expect(lastUnsure()).toBeNull();
    noteUnsure(sent, SAID);
    expect(lastUnsure()).toBe(SAID);
  });

  it('запрос снова в пути — исхода нет до ответа', () => {
    const sent = launch('{}', () => 'k1');
    noteUnsure(sent, SAID);
    noteUnsure(sent, null);
    expect(lastUnsure()).toBeNull();
  });

  it('ответ прежнего запроса исход нового не пишет', () => {
    const old = launch('{}', () => 'k1');
    launch('{}', () => 'k2');
    noteUnsure(old, SAID);
    expect(lastUnsure()).toBeNull();
  });

  it('исход стирают новое «Запустить», правка поля, известный исход и стирание черновика', () => {
    const wipes: ((sent: ReturnType<typeof launch>) => void)[] = [
      () => launch('{}', () => 'k2'),
      () => writeDraft({ ...EMPTY_DRAFT, domain: 'другой.example' }),
      (sent) => settle(sent),
      () => clearDraft(),
    ];
    for (const wipe of wipes) {
      const sent = launch('{}', () => 'k1');
      noteUnsure(sent, SAID);
      wipe(sent);
      expect(lastUnsure()).toBeNull();
    }
  });

  it('ответ прежнего запроса исход нового не стирает', () => {
    const old = launch('{}', () => 'k1');
    const current = launch('{}', () => 'k2');
    noteUnsure(current, SAID);
    settle(old);
    expect(lastUnsure()).toBe(SAID);
  });
});
