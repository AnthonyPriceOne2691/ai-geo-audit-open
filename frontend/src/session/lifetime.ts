// Жизнь входа (Ч1.10б): продление по действиям человека не чаще шага (A1602–A1607), простой и конец
// входа без запроса к сервису (A1608–A1611), полоса за 2 мин до конца простоя (A1612). Сроки — по
// часам сервиса (`api/clock`); ответ с пропуском ложится, только если в хранилище всё ещё пропуск,
// ушедший с запросом (A1622). Чей пропуск в хранилище — на событии хранилища и на пробуждении:
// страница из кэша «назад/вперёд» событий хранилища не получает (A1601, A1607).
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { postJson } from '../api/client';
import { expiryOf, serverNow, type Expiry } from '../api/clock';
import { dropPass, isPass, readPass, savePass, type Pass } from '../api/pass';

export const RENEW_PATH = '/api/auth/renew';

const MIN = 60_000;
/** Простой, когда вкладка его не знает (пропуск пришёл до её запуска): час — по слову владельца
 *  2026-11-19, настройка по умолчанию. Знает — по пропуску из ответа: `expires_at` минус `Date`. */
const DEFAULT_IDLE = 60 * MIN;
/** Шаг продления — двенадцатая часть простоя: при часе — 5 мин (вопрос 2 спеки). */
const STEP_SHARE = 12;
/** Полоса — за 2 мин до конца простоя (вопрос 3 спеки). */
const WARN_AHEAD = 2 * MIN;
/** Самый долгий срок таймера: дольше браузер зовёт его сразу. */
const MAX_DELAY = 2_147_483_647;
/** Действия человека — продлевают (вопрос 2): движение мыши и возврат во вкладку — нет (A1604). */
const ACTIONS = ['keydown', 'click', 'touchstart', 'wheel'] as const;
/** Пробуждение вкладки: таймеры спящего компьютера не сработали, страница из кэша «назад/вперёд» не
 *  получила событий хранилища — чей пропуск и сроки сверяются здесь (A1601, A1607, A1611). */
const WAKES = ['visibilitychange', 'focus', 'pageshow'] as const;
/** Слушатели — на фазе захвата окна: раньше библиотеки кэша, что на `visibilitychange` перечитывает
 *  «кто я», — просроченный пропуск снят до её запроса. */
const CAPTURE = { capture: true, passive: true } as const;

/** Пропуск, выданный при этой вкладке: когда (по часам сервиса) и на какой простой. */
interface Issued {
  token: string;
  at: number;
  idle: number;
}

const issuedOf = (pass: Pass): Issued => {
  const at = serverNow();
  return { token: pass.token, at, idle: Math.max(Date.parse(pass.expires_at) - at, 0) };
};

/** Сколько пропуску от выдачи: свой — по отметке, чужой (другая вкладка, запуск) — по сроку. */
function age(pass: Pass, issued: Issued | null, now: number): number {
  if (issued?.token === pass.token) return now - issued.at;
  return (issued?.idle ?? DEFAULT_IDLE) - (Date.parse(pass.expires_at) - now);
}

/** Последняя попытка продления: сбой не даёт повторять её на каждое действие (A1606). */
interface Tried {
  token: string;
  at: number;
}

/** Пора продлевать: от выдачи и от прошлой попытки того же пропуска прошёл шаг. */
function due(pass: Pass, issued: Issued | null, tried: Tried | null, now: number): boolean {
  const step = (issued?.idle ?? DEFAULT_IDLE) / STEP_SHARE;
  const last = tried?.token === pass.token ? tried.at : -Infinity;
  return age(pass, issued, now) >= step && now - last >= step;
}

const isRenewReply = (body: unknown): body is { pass: Pass } =>
  typeof body === 'object' && body !== null && isPass((body as { pass: unknown }).pass);

/** Когда звать проверку сроков снова: полоса, конец простоя или конец входа — что раньше. */
function nextCheck(pass: Pass, now: number): number {
  const idleEnd = Date.parse(pass.expires_at);
  const warnAt = idleEnd - WARN_AHEAD;
  const next = Math.min(now < warnAt ? warnAt : idleEnd, Date.parse(pass.session_ends_at));
  return Math.min(Math.max(next - now, 0), MAX_DELAY);
}

/** Полоса — только когда раньше кончится простой, а не срок входа: тогда «не работали» — правда. */
const warns = (pass: Pass, now: number): boolean =>
  Date.parse(pass.expires_at) < Date.parse(pass.session_ends_at) &&
  now >= Date.parse(pass.expires_at) - WARN_AHEAD;

/** Сроки: таймер до ближайшего; на пробуждении — сперва чей пропуск (`follow`), затем сроки. Срок
 *  вышел — пропуск снят, `end`. */
function useDeadlines(
  active: boolean,
  version: number,
  end: (why: Expiry) => void,
  follow: (pass: Pass | null) => boolean,
): boolean {
  const [warning, setWarning] = useState(false);
  useEffect(() => {
    if (!active) return undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const check = (): void => {
      clearTimeout(timer);
      const pass = readPass();
      if (pass === null) return;
      const now = serverNow();
      const expiry = expiryOf(pass, now);
      if (expiry !== null) {
        dropPass(pass.token);
        end(expiry);
        return;
      }
      setWarning(warns(pass, now));
      timer = setTimeout(check, nextCheck(pass, now));
    };
    const wake = (): void => {
      if (follow(readPass())) check();
    };
    check();
    for (const type of WAKES) window.addEventListener(type, wake, CAPTURE);
    return () => {
      clearTimeout(timer);
      for (const type of WAKES) window.removeEventListener(type, wake, CAPTURE);
    };
  }, [active, version, end, follow]);
  return active && warning;
}

export interface Lifetime {
  warning: boolean;
  /** Продления этой вкладки, что удались: рама перечитывает по ним «кто я» (Ч1.11, A1637). */
  renewals: number;
  /** «Продолжить работу» — продление без шага (A1612). */
  goOn: () => void;
  /** Пропуск выдан при этой вкладке — вход, смена пароля: от него шаг и простой. */
  note: (pass: Pass) => void;
  /** Пропуск хранилища против входа вкладки. Тот же вход (другая вкладка продлила) — взять его, кэш
   *  цел, `true` (A1607). Другой вход, снятый ключ, очистка хранилища (`cleared`) — конец входа, и
   *  дальше «тот же вход» — новый (A700, A701, A1601). */
  follow: (pass: Pass | null, cleared?: boolean) => boolean;
}

/** Жизнь входа, пока `active`: продление по действиям человека и сроки. */
export function useLifetime(active: boolean, end: (why: Expiry | 'ended') => void): Lifetime {
  const [version, setVersion] = useState(0);
  const [renewals, setRenewals] = useState(0);
  const issued = useRef<Issued | null>(null);
  const known = useRef<Pass | null>(readPass());
  const tried = useRef<Tried | null>(null);
  const flying = useRef<string | null>(null);
  const adopt = useCallback((pass: Pass) => {
    known.current = pass;
    setVersion((v) => v + 1);
  }, []);
  const note = useCallback(
    (pass: Pass) => {
      issued.current = issuedOf(pass);
      adopt(pass);
    },
    [adopt],
  );
  const renew = useCallback(
    (force: boolean) => {
      const pass = readPass();
      if (!active || pass === null || flying.current === pass.token) return;
      const now = serverNow();
      if (expiryOf(pass, now) !== null) return;
      if (!force && !due(pass, issued.current, tried.current, now)) return;
      flying.current = pass.token;
      tried.current = { token: pass.token, at: now };
      postJson(RENEW_PATH, undefined, isRenewReply)
        .then(({ pass: next }) => {
          if (readPass()?.token !== pass.token) return;
          savePass(next);
          note(next);
          setRenewals((n) => n + 1);
        })
        // 403 `signed-out` — событие клиента, вход кончает провайдер (A1605); сбой — пропуск
        // прежний, следующее действие после шага — новое продление (A1606).
        .catch(() => undefined)
        .finally(() => {
          if (flying.current === pass.token) flying.current = null;
        });
    },
    [active, note],
  );
  useEffect(() => {
    if (!active) return undefined;
    const act = (): void => renew(false);
    for (const type of ACTIONS) window.addEventListener(type, act, CAPTURE);
    return () => {
      for (const type of ACTIONS) window.removeEventListener(type, act, CAPTURE);
    };
  }, [active, renew]);
  const follow = useCallback(
    (pass: Pass | null, cleared = false): boolean => {
      if (!cleared && pass !== null && known.current?.session_ends_at === pass.session_ends_at) {
        adopt(pass);
        return true;
      }
      end('ended');
      // Вошли заново в другой вкладке: дальше «тот же вход» — её.
      if (pass !== null) adopt(pass);
      return false;
    },
    [adopt, end],
  );
  const warning = useDeadlines(active, version, end, follow);
  const goOn = useCallback(() => renew(true), [renew]);
  return useMemo(
    () => ({ warning, renewals, goOn, note, follow }),
    [warning, renewals, goOn, note, follow],
  );
}
