// Что рама слушает (Ч1.11): переход после входа, отказы сервиса 403 `permission` в запросах
// страниц, продления входа и снятые права. Каждое — свой хук: у рамы — только сборка.
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';

import { ApiError } from '../api/client';
import type { Back } from '../session/context';

import type { Page } from './pages';
import { HOME, navigate, returnTo } from './router';

/**
 * Вход через экран входа (вопрос 4, A1640): той же учётке или тому, кто вошёл без прежнего входа, —
 * страница, с которой пришли, если она есть в списке; другой учётке и чужому пути — начальная.
 * Пока переход не сделан, рамы нет: страница по прежнему адресу не рисуется и запросов не шлёт.
 */
export function useArrival(back: Back | null, who: number, pages: readonly Page[]): boolean {
  const [arrived, setArrived] = useState(back === null);
  useEffect(() => {
    if (arrived || back === null) return;
    navigate(back.who === null || back.who === who ? returnTo(back.path, pages) : HOME);
    setArrived(true);
  }, [arrived, back, who, pages]);
  return arrived;
}

interface Refusal {
  path: string;
  text: string;
}

/**
 * Отказ сервиса 403 `permission` в запросе страницы (договор Ч1.9, A1636): его текст — месту
 * страницы, пока на ней; после отрисовки — «кто я» заново: перечитывание уходит за показом.
 */
export function useRefusal(path: string, reread: () => void): string | null {
  const client = useQueryClient();
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  useEffect(() => {
    // Новый адрес — прежний отказ не его: вернувшись, страница спросит сервис заново.
    setRefusal(null);
    return client.getQueryCache().subscribe((event) => {
      if (event.type !== 'updated' || event.action.type !== 'error') return;
      const { error } = event.action;
      if (error instanceof ApiError && error.refusal === 'permission') {
        setRefusal({ path, text: error.message });
      }
    });
  }, [client, path]);
  useEffect(() => {
    if (refusal !== null) reread();
  }, [refusal, reread]);
  return refusal !== null && refusal.path === path ? refusal.text : null;
}

/** Продление входа этой вкладкой — «кто я» заново: права видны за минуты (вопрос 3, A1637). */
export function useRenewals(renewals: number, reread: () => void): void {
  const seen = useRef(renewals);
  useEffect(() => {
    if (renewals === seen.current) return;
    seen.current = renewals;
    reread();
  }, [renewals, reread]);
}

/**
 * Права сняты — данные страниц не на экране из кэша убраны (A1638). Страница без права уже снята
 * в этой же отрисовке, её запросы без наблюдателей; «кто я» и запросы на экране остаются.
 */
export function useDropOnLoss(rights: readonly string[]): void {
  const client = useQueryClient();
  const had = useRef(rights);
  useEffect(() => {
    const lost = had.current.some((right) => !rights.includes(right));
    had.current = rights;
    if (lost) client.removeQueries({ type: 'inactive' });
  }, [client, rights]);
}
