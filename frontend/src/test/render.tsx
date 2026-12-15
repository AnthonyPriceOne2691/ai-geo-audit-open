import { render, type RenderResult } from '@testing-library/react';
import type { ReactElement, ReactNode } from 'react';

import { AppProviders } from '../App';
import { SessionProvider } from '../session/SessionProvider';

import type { Reply } from './server';
import { signIn } from './session';

/** Провайдеры приложения и ворота сеанса над тем, что рисует тест, — как у `App`. */
function SignedIn({ children }: { children: ReactNode }) {
  return (
    <AppProviders>
      <SessionProvider>{children}</SessionProvider>
    </AppProviders>
  );
}

/** Рендер для тестов — через те же провайдеры, что у приложения (F9). `signedIn` — вошёл до рендера
 *  (`signIn`) и ворота сеанса над `ui`: так тесты сеанса кладут под ворота пробу клиента кэша —
 *  «кто я» в кэше и «кэш пуст» (A696, A700, A701). `me` — свой ответ «кто я» (A852). */
export function renderWithProviders(
  ui: ReactElement,
  { signedIn = false, me }: { signedIn?: boolean; me?: Reply | undefined } = {},
): RenderResult {
  if (!signedIn) return render(ui, { wrapper: AppProviders });
  signIn(me);
  return render(ui, { wrapper: SignedIn });
}
