// Блок «кто я» (Ч1.10б): почта текстом, роль словами, «Выйти» с описанием «на всех устройствах»
// (A712, A1600); «Сменить пароль» открывает форму смены своего пароля под блоком (A1614). Строка
// после смены — здесь же (A1615). Вне ворот сеанса блока нет.
import { Button, Group, Stack, Text } from '@mantine/core';
import { useId, useState } from 'react';

import { words } from '../words';

import { PasswordForm } from './PasswordForm';
import { useSession } from './context';

/** Роль словами по коду договора Ч1.9; незнакомый код — как есть. */
const roleWords = (role: string): string =>
  Object.hasOwn(words.whoami.roles, role) ? (words.whoami.roles[role] ?? role) : role;

/** «Кто я» и выход; `withChange` — кнопка смены своего пароля: на странице разовой смены её нет. */
export function WhoAmI({ withChange = true }: { withChange?: boolean }) {
  const session = useSession();
  const [open, setOpen] = useState(false);
  const everywhere = useId();
  if (session === null) return null;
  return (
    <Stack gap="xs" mt="md">
      <Group gap="sm" wrap="wrap" align="center">
        <Text fw={600}>{session.me.email}</Text>
        <Text>{roleWords(session.me.role)}</Text>
        {withChange ? (
          <Button aria-expanded={open} onClick={() => setOpen((was) => !was)}>
            {words.whoami.change}
          </Button>
        ) : null}
        <Button aria-describedby={everywhere} loading={session.leaving} onClick={session.leave}>
          {words.whoami.out}
        </Button>
        <Text id={everywhere} size="sm">
          {words.whoami.everywhere}
        </Text>
      </Group>
      {session.notice === null ? null : <Text role="status">{session.notice}</Text>}
      {withChange && open ? <PasswordForm forced={false} /> : null}
    </Stack>
  );
}
