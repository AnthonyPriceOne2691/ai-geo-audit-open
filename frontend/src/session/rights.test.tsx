// Право вошедшего для экранов (A1653): из «кто я» в кэше ворот сеанса, без своего запроса; новое
// «кто я» и очистка кэша — новое право на той же отрисовке.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it } from 'vitest';

import { requests } from '../test/server';
import { ME_A } from '../test/session';

import { useRight } from './rights';

function mount(right: string) {
  const client = new QueryClient();
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  const { result } = renderHook(() => useRight(right), { wrapper });
  return { client, result };
}

describe('A1653: право из «кто я»', () => {
  it('A1653: «кто я» нет — права нет, запросов нет', () => {
    const { result } = mount('settings');
    expect(result.current).toBe(false);
    expect(requests()).toHaveLength(0);
  });

  it('A1653: право есть у «кто я» — да; другого права нет — нет', () => {
    const { client, result } = mount('settings');
    act(() => client.setQueryData(['me'], ME_A));
    expect(result.current).toBe(true);
    const other = mount('billing');
    act(() => other.client.setQueryData(['me'], ME_A));
    expect(other.result.current).toBe(false);
  });

  it('A1653: «кто я» перечитан без права, затем кэш очищен — права нет', () => {
    const { client, result } = mount('settings');
    act(() => client.setQueryData(['me'], ME_A));
    act(() => client.setQueryData(['me'], { ...ME_A, rights: ['costs'] }));
    expect(result.current).toBe(false);
    act(() => client.setQueryData(['me'], ME_A));
    expect(result.current).toBe(true);
    act(() => client.clear());
    expect(result.current).toBe(false);
  });
});
