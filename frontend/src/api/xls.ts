// Книга аудита — двоичный ответ GET /api/audits/{id}/xls под текущим входом.
import { words } from '../words';

import { cardPath } from './audits';
import { ApiError, type SessionEvent } from './client';
import { dropPass, readPass } from './pass';

const XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
const TIMEOUT_MS = 30_000;
const ATTACHMENT =
  /^attachment;\s*filename="([A-Za-z0-9][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)*\.xlsx)"$/;

export interface XlsFile {
  name: string;
  blob: Blob;
}

const sessionListeners = new Set<(event: SessionEvent) => void>();

/** Подписка на отказы сеанса при получении двоичного ответа. */
export function onXlsSession(listener: (event: SessionEvent) => void): () => void {
  sessionListeners.add(listener);
  return () => sessionListeners.delete(listener);
}

/** Запоздалый отказ прежнего входа не должен менять новый сеанс и его кэш. */
function notifySession(refusal: string | null, token: string | undefined): void {
  if (refusal !== 'signed-out' && refusal !== 'change-password') return;
  if (token === undefined || readPass()?.token !== token) return;
  const event: SessionEvent = refusal === 'signed-out' ? 'ended' : 'change-password';
  if (event === 'ended') dropPass(token);
  for (const listener of sessionListeners) listener(event);
}

/** Имя берём только из заголовка вложения по договору сервера. */
function fileName(response: Response): string {
  const type = response.headers.get('content-type')?.split(';')[0]?.trim().toLowerCase();
  const disposition = response.headers.get('content-disposition') ?? '';
  const name = ATTACHMENT.exec(disposition)?.[1];
  if (response.status !== 200 || type !== XLSX_MIME || !name) {
    throw new ApiError('not-service', words.xls.invalid, { status: response.status });
  }
  return name;
}

/** Retry-After задаёт целые секунды или дату HTTP. Неверный или истёкший срок не блокирует повтор. */
function retryDelay(headers: Headers): number | null {
  const value = headers.get('retry-after');
  if (value === null) return null;
  if (/^\d+$/.test(value)) {
    const seconds = Number(value);
    return Number.isSafeInteger(seconds) && seconds > 0 ? seconds : null;
  }
  const date = new Date(value);
  if (date.toUTCString() !== value) return null;
  const remaining = Math.ceil((date.getTime() - Date.now()) / 1000);
  return remaining > 0 ? remaining : null;
}

/** Причину удержания и произвольное тело отказа на экран не передаём. */
function refusalError(response: Response, token: string | undefined): ApiError {
  const { status } = response;
  const details = { status, retryAfter: retryDelay(response.headers) };
  if (status === 401) return new ApiError('proxy-password', words.api.proxyPassword, details);
  if (status === 403) {
    const refusal = response.headers.get('x-access-refusal');
    notifySession(refusal, token);
    if (refusal === 'signed-out') {
      return new ApiError('signed-out', words.session.reasons.ended, { ...details, refusal });
    }
    const text = refusal === 'change-password' ? words.login.changePassword : words.xls.forbidden;
    return new ApiError('refused', text, { ...details, refusal });
  }
  if (status === 404) return new ApiError('server', words.xls.missing, details);
  if (status === 409) return new ApiError('server', words.xls.conflict, details);
  if (status === 429) {
    const text = details.retryAfter === null ? words.api.tooMany(status) : words.xls.limited;
    return new ApiError('server', text, details);
  }
  const text = status >= 500 ? words.api.failed(status) : words.api.unexpected(status);
  return new ApiError('server', text, details);
}

/** Браузер распаковывает тело, поэтому длину сверяем только для ответа без кодирования. */
function checkBody(response: Response, blob: Blob): void {
  const length = response.headers.get('content-length');
  const encoded = response.headers.has('content-encoding');
  if (blob.size === 0 || (!encoded && length !== null && Number(length) !== blob.size)) {
    throw new ApiError('no-response', words.xls.interrupted);
  }
}

async function download(id: number, signal: AbortSignal): Promise<XlsFile> {
  const token = readPass()?.token;
  const headers: Record<string, string> = { Accept: XLSX_MIME };
  if (token !== undefined) headers['X-Access-Token'] = token;
  const response = await fetch(`${cardPath(id)}/xls`, {
    method: 'GET',
    headers,
    credentials: 'same-origin',
    cache: 'no-store',
    redirect: 'manual',
    signal,
  });
  const { status } = response;
  if (response.type === 'opaqueredirect' || (status >= 300 && status < 400)) {
    throw new ApiError('redirect', words.api.redirect, { status });
  }
  if (!response.ok) throw refusalError(response, token);
  const name = fileName(response);
  const blob = await response.blob();
  checkBody(response, blob);
  return { name, blob };
}

/** Сначала различаем отмену и истечение срока, затем прекращаем чтение при прочих сбоях. */
function failDownload(
  error: unknown,
  caller: AbortSignal | undefined,
  controller: AbortController,
): never {
  if (caller?.aborted) throw caller.reason as Error;
  if (controller.signal.aborted) throw new ApiError('timeout', words.xls.timeout);
  controller.abort();
  if (error instanceof ApiError) throw error;
  if (error instanceof TypeError || (error instanceof Error && error.name === 'AbortError')) {
    throw new ApiError('no-response', words.xls.interrupted);
  }
  throw error;
}

/** Один срок на заголовки и тело. Отмена вызывающего сохраняет исходную причину. */
export async function fetchXls(id: number, caller?: AbortSignal): Promise<XlsFile> {
  if (!Number.isSafeInteger(id) || id < 1) throw new ApiError('path', words.api.path);
  if (caller?.aborted) throw caller.reason as Error;
  const controller = new AbortController();
  const { signal } = controller;
  const abort = (): void => controller.abort();
  const stopped = new Promise<never>((_resolve, reject) => {
    signal.addEventListener('abort', () => reject(signal.reason as Error), { once: true });
  });
  caller?.addEventListener('abort', abort);
  const timer = setTimeout(abort, TIMEOUT_MS);
  try {
    // Даже если чтение Blob не реагирует на сигнал, ожидание завершится по общему сроку.
    return await Promise.race([download(id, signal), stopped]);
  } catch (error) {
    return failDownload(error, caller, controller);
  } finally {
    clearTimeout(timer);
    caller?.removeEventListener('abort', abort);
  }
}
