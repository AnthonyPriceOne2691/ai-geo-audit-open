// @vitest-environment node
import { afterEach, describe, expect, it, vi } from 'vitest';

import { answer, json, requests } from '../test/server';
import { words } from '../words';

import { dropPass, readPass, savePass } from './pass';
import { fetchXls } from './xls';

const PATH = '/api/audits/21/xls';
const MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
const NAME = 'n21.example.test_2026-12-11_v2.xlsx';
const BYTES = new Uint8Array([80, 75, 3, 4, 0, 255, 17]);
const PASS = {
  token: 'sample-audit-user',
  expires_at: '2027-01-03T11:00:00Z',
  session_ends_at: '2027-01-04T11:00:00Z',
};
const NEXT = { ...PASS, token: 'sample-next-user' };

function book(name = NAME): Response {
  return new Response(BYTES, {
    status: 200,
    headers: {
      'Content-Type': MIME,
      'Content-Disposition': `attachment; filename="${name}"`,
      'Content-Length': String(BYTES.length),
    },
  });
}

afterEach(() => {
  dropPass(PASS.token);
  dropPass(NEXT.token);
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe('Получение книги аудита', () => {
  it('один запрос под текущим входом, имя и все байты из ответа', async () => {
    savePass(PASS);
    answer('GET', PATH, () => book());
    const file = await fetchXls(21);
    expect(file.name).toBe(NAME);
    expect(file.blob.type).toBe(MIME);
    expect(new Uint8Array(await file.blob.arrayBuffer())).toEqual(BYTES);
    expect(requests()).toHaveLength(1);
    const [seen] = requests();
    expect(seen?.path).toBe(PATH);
    expect(seen?.method).toBe('GET');
    expect(seen?.headers.get('X-Access-Token')).toBe(PASS.token);
    expect(seen?.headers.has('Authorization')).toBe(false);
    expect(seen?.headers.get('Accept')).toBe(MIME);
    expect(seen?.init).toMatchObject({
      credentials: 'same-origin',
      cache: 'no-store',
      redirect: 'manual',
    });
  });

  it('сохраняет номер аудита и версию в имени книги из заголовка', async () => {
    const name = 'n21.example.test_2026-12-11_a21_v2.xlsx';
    answer('GET', PATH, () => book(name));
    const file = await fetchXls(21);
    expect(file.name).toBe(name);
    expect(new Uint8Array(await file.blob.arrayBuffer())).toEqual(BYTES);
  });

  it('отклоняет путь даже при правильном номере аудита и версии', async () => {
    answer('GET', PATH, () => book('../example.test_2026-12-11_a21_v2.xlsx'));
    await expect(fetchXls(21)).rejects.toMatchObject({ kind: 'not-service' });
  });

  it('каждое скачивание читает актуальный пропуск и имя', async () => {
    savePass(PASS);
    answer('GET', PATH, () => book());
    await fetchXls(21);
    savePass(NEXT);
    answer('GET', PATH, () => book('audit-21.xlsx'));
    expect((await fetchXls(21)).name).toBe('audit-21.xlsx');
    expect(requests().map((seen) => seen.headers.get('X-Access-Token'))).toEqual([
      PASS.token,
      NEXT.token,
    ]);
  });

  it.each([0, -1, 1.5, 2 ** 53, NaN])('неверный номер %s не отправляется', async (id) => {
    await expect(fetchXls(id)).rejects.toMatchObject({ kind: 'path' });
    expect(requests()).toHaveLength(0);
  });
});

describe('Проверка ответа при скачивании книги аудита', () => {
  const unsafe = ['../report.xlsx', 'other.xlsm', 'a..b.xlsx', 'a/b.xlsx', 'a\\b.xlsx', ''];
  it.each(unsafe)('отклоняет небезопасное имя «%s»', async (name) => {
    answer('GET', PATH, () => book(name));
    await expect(fetchXls(21)).rejects.toMatchObject({
      kind: 'not-service',
      message: words.xls.invalid,
    });
  });

  it('не принимает ответ без имени', async () => {
    const response = book();
    response.headers.delete('Content-Disposition');
    answer('GET', PATH, () => response);
    await expect(fetchXls(21)).rejects.toMatchObject({ kind: 'not-service' });
  });

  it('не выдаёт JSON вместо книги', async () => {
    answer('GET', PATH, json(200, { detail: 'sample' }));
    await expect(fetchXls(21)).rejects.toMatchObject({ kind: 'not-service' });
  });

  it('не принимает неполное тело', async () => {
    const response = book();
    response.headers.set('Content-Length', String(BYTES.length + 1));
    answer('GET', PATH, () => response);
    await expect(fetchXls(21)).rejects.toMatchObject({
      kind: 'no-response',
      message: words.xls.interrupted,
    });
  });

  it('отклоняет пустое тело даже без объявленной длины', async () => {
    const headers = book().headers;
    headers.delete('Content-Length');
    answer('GET', PATH, () => new Response(null, { headers }));
    await expect(fetchXls(21)).rejects.toMatchObject({
      kind: 'no-response',
      message: words.xls.interrupted,
    });
  });

  it('длина сжатого ответа может отличаться от размера распакованной книги', async () => {
    const response = book();
    response.headers.set('Content-Encoding', 'gzip');
    response.headers.set('Content-Length', String(BYTES.length + 20));
    answer('GET', PATH, () => response);
    const file = await fetchXls(21);
    expect(file.name).toBe(NAME);
    expect(new Uint8Array(await file.blob.arrayBuffer())).toEqual(BYTES);
  });

  it('перенаправление не открывает второй адрес', async () => {
    savePass(PASS);
    answer('GET', PATH, () => new Response(null, { status: 302, headers: { Location: '/' } }));
    await expect(fetchXls(21)).rejects.toMatchObject({ kind: 'redirect', status: 302 });
    expect(requests()).toHaveLength(1);
  });
});

describe('Отказы при скачивании', () => {
  it.each([
    { status: 403, message: words.xls.forbidden },
    { status: 404, message: words.xls.missing },
    { status: 409, message: words.xls.conflict },
  ])('ответ $status — понятный текст без содержимого отказа', async ({ status, message }) => {
    answer('GET', PATH, json(status, { detail: 'hidden-marker', kind: 'sample', retry: false }));
    await expect(fetchXls(21)).rejects.toMatchObject({ name: 'ApiError', status, message });
    expect(message).not.toContain('hidden-marker');
    if (status === 409) expect(message).toContain('обновите карточку');
  });

  it('без входа заголовка пропуска нет', async () => {
    answer('GET', PATH, json(403, {}, { 'X-Access-Refusal': 'signed-out' }));
    await expect(fetchXls(21)).rejects.toMatchObject({
      kind: 'signed-out',
      message: words.session.reasons.ended,
    });
    expect(requests()[0]?.headers.has('X-Access-Token')).toBe(false);
  });

  it('signed-out снимает отправленный пропуск', async () => {
    savePass(PASS);
    answer('GET', PATH, json(403, {}, { 'X-Access-Refusal': 'signed-out' }));
    await expect(fetchXls(21)).rejects.toMatchObject({ kind: 'signed-out', status: 403 });
    expect(readPass()).toBeNull();
  });

  it('запоздалый отказ не снимает новый пропуск', async () => {
    savePass(PASS);
    answer('GET', PATH, () => {
      savePass(NEXT);
      return json(403, {}, { 'X-Access-Refusal': 'signed-out' })();
    });
    await expect(fetchXls(21)).rejects.toMatchObject({ kind: 'signed-out' });
    expect(readPass()).toEqual(NEXT);
  });

  it('обязательная смена пароля сохраняет пропуск', async () => {
    savePass(PASS);
    answer('GET', PATH, json(403, {}, { 'X-Access-Refusal': 'change-password' }));
    await expect(fetchXls(21)).rejects.toMatchObject({
      kind: 'refused',
      refusal: 'change-password',
      message: words.login.changePassword,
    });
    expect(readPass()).toEqual(PASS);
  });

  it('AbortError при чтении без отмены вызывающего означает обрыв связи', async () => {
    const response = book();
    const error = new Error('interrupted');
    error.name = 'AbortError';
    vi.spyOn(response, 'blob').mockRejectedValue(error);
    answer('GET', PATH, () => response);
    await expect(fetchXls(21)).rejects.toMatchObject({
      kind: 'no-response',
      message: words.xls.interrupted,
    });
    expect(requests()[0]?.init.signal?.aborted).toBe(true);
  });

  it('неожиданная ошибка чтения возвращается без подмены', async () => {
    const response = book();
    const error = new Error('unexpected');
    vi.spyOn(response, 'blob').mockRejectedValue(error);
    answer('GET', PATH, () => response);
    await expect(fetchXls(21)).rejects.toBe(error);
    expect(requests()[0]?.init.signal?.aborted).toBe(true);
  });

  it.each(['headers', 'body'])('обрыв связи при чтении %s', async (point) => {
    answer('GET', PATH, () => {
      if (point === 'headers') throw new TypeError('network');
      const response = book();
      vi.spyOn(response, 'blob').mockRejectedValue(new TypeError('interrupted'));
      return response;
    });
    await expect(fetchXls(21)).rejects.toMatchObject({
      kind: 'no-response',
      message: words.xls.interrupted,
    });
  });
});

describe('Срок и отмена скачивания', () => {
  it('после 20 секунд до заголовков на тело остаётся 10 секунд', async () => {
    vi.useFakeTimers();
    const response = book();
    const body = vi.spyOn(response, 'blob').mockReturnValue(new Promise<Blob>(() => undefined));
    answer(
      'GET',
      PATH,
      () =>
        new Promise<Response>((resolve) => {
          setTimeout(() => resolve(response), 20_000);
        }),
    );
    const result = expect(fetchXls(21)).rejects.toMatchObject({
      kind: 'timeout',
      message: words.xls.timeout,
    });
    await vi.advanceTimersByTimeAsync(29_999);
    expect(body).toHaveBeenCalledOnce();
    expect(requests()[0]?.init.signal?.aborted).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    expect(requests()[0]?.init.signal?.aborted).toBe(true);
    await result;
    expect(vi.getTimerCount()).toBe(0);
  });

  it('молчание до заголовков ограничено теми же 30 секундами', async () => {
    vi.useFakeTimers();
    answer('GET', PATH, () => new Promise<Response>(() => undefined));
    const result = expect(fetchXls(21)).rejects.toMatchObject({ kind: 'timeout' });
    await vi.advanceTimersByTimeAsync(29_999);
    expect(requests()[0]?.init.signal?.aborted).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    await result;
    expect(requests()[0]?.init.signal?.aborted).toBe(true);
  });

  it('отмена до начала не отправляет запрос', async () => {
    const caller = new AbortController();
    caller.abort();
    await expect(fetchXls(21, caller.signal)).rejects.toBe(caller.signal.reason);
    expect(requests()).toHaveLength(0);
  });

  it('отмена при чтении тела возвращает причину вызывающего и снимает таймер', async () => {
    vi.useFakeTimers();
    const caller = new AbortController();
    const response = book();
    const body = vi.spyOn(response, 'blob').mockReturnValue(new Promise<Blob>(() => undefined));
    answer('GET', PATH, () => response);
    const pending = fetchXls(21, caller.signal);
    await vi.advanceTimersByTimeAsync(0);
    expect(body).toHaveBeenCalledOnce();
    caller.abort();
    await expect(pending).rejects.toBe(caller.signal.reason);
    expect(requests()[0]?.init.signal?.aborted).toBe(true);
    expect(vi.getTimerCount()).toBe(0);
  });
});
