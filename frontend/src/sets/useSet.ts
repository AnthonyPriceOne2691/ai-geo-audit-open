// Запрос карточки набора: один ключ кэша на карточку и сборку своего набора.
import { useQuery } from '@tanstack/react-query';

import { getSet, SETS_KEY } from '../api/sets';

/** Карточка набора `id` из кэша наборов. */
export function useSet(id: number) {
  return useQuery({
    queryKey: [...SETS_KEY, 'set', id],
    queryFn: ({ signal }) => getSet(id, { signal }),
  });
}
