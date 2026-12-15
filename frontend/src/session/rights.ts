// Права вошедшего для экранов (Ч2.4, A1653): «кто я» — из кэша `['me']` ворот сеанса, без своего
// запроса и без своего наблюдателя: второй наблюдатель того же ключа без функции запроса подменил
// бы её у кэша при чужом перечитывании. Перечитали «кто я» ворота — экран видит новые права.
import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useSyncExternalStore } from 'react';

import type { Me } from './LoginPage';

/** Ключ «кто я» в кэше — тот же, что у ворот сеанса. */
const ME_KEY = ['me'];

/** Есть ли у вошедшего право `right` (код права договора, например `settings`); до «кто я» — нет. */
export function useRight(right: string): boolean {
  const client = useQueryClient();
  const subscribe = useCallback(
    (changed: () => void) => client.getQueryCache().subscribe(changed),
    [client],
  );
  const me = useSyncExternalStore(subscribe, () => client.getQueryData<Me>(ME_KEY));
  return me?.rights.includes(right) ?? false;
}
