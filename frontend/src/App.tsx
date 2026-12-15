import { MantineProvider } from '@mantine/core';
import { QueryClientProvider } from '@tanstack/react-query';
import { useEffect, useState, type ReactNode } from 'react';

import { createQueryClient } from './api/cache';
import { QueuePage } from './audits/QueuePage';
import { ReferencePage } from './reference/ReferencePage';
import { useRight } from './session/rights';
import { SetsPage } from './sets/SetsPage';
import { SessionProvider } from './session/SessionProvider';
import { StubPage } from './StubPage';
import { installRipple } from './theme/ripple';
import { schemeManager } from './theme/scheme';
import { appVariablesResolver, theme } from './theme/theme';

/** Провайдеры — одни у приложения и у тестового рендера: тема и схема не расходятся (F9). Роли и
 *  ступени нейтральных палитр — вместе (F11); выбор схемы — менеджером с ключом скрипта схемы
 *  (F12). Клиент кэша запросов — один на жизнь провайдеров: ленивым состоянием, а не в разметке,
 *  и новый рендер родителя не заводит нового кэша и второй проверки связи (F34). Волна нажатия —
 *  один слушатель на документ у каждой кнопки темы, снимается с провайдерами (F43). */
export function AppProviders({ children }: { children: ReactNode }) {
  const [client] = useState(createQueryClient);
  useEffect(() => installRipple(document), []);
  return (
    <QueryClientProvider client={client}>
      <MantineProvider
        theme={theme}
        cssVariablesResolver={appVariablesResolver}
        colorSchemeManager={schemeManager}
        defaultColorScheme="auto"
      >
        {children}
      </MantineProvider>
    </QueryClientProvider>
  );
}

/** Временная рамка до меню (A855, A1661, A1694): разделы — на главной странице после входа, без
 *  меню и адреса; «Аудиты» первыми, под ними справочник, под ним наборы — над заглушкой, заглушка —
 *  как была. Правка справочника и шаги наборов — тому, у кого право «Основные настройки»
 *  (`settings`, A1653, A1683). */
function Workspace() {
  const canEdit = useRight('settings');
  return (
    <>
      <QueuePage />
      <ReferencePage canEdit={canEdit} />
      <SetsPage canEdit={canEdit} />
      <StubPage />
    </>
  );
}

/** Приложение — ворота сеанса над рабочей областью: без пропуска на том же адресе вход (A697), с
 *  ним — разделы после «кто я» (A696). Тесты `App` с пропуском отвечают на запросы каждого раздела. */
export function App() {
  return (
    <AppProviders>
      <SessionProvider>
        <Workspace />
      </SessionProvider>
    </AppProviders>
  );
}
