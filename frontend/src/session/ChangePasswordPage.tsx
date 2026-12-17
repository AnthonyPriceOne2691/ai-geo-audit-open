// Страница смены разового пароля (Ч1.10б, A1613): признак «сменить пароль» у «кто я» или отказ 403
// `change-password` — вместо приложения «кто я» с «Выйти» и форма смены; данных приложения нет.
import { Container, Title } from '@mantine/core';

import { words } from '../words';

import { PasswordForm } from './PasswordForm';
import { WhoAmI } from './WhoAmI';

/** Разовый пароль (A1613): страница смены вместо приложения — «кто я» с «Выйти» и форма. */
export function ChangePasswordPage() {
  return (
    <Container component="main" size="xs" py="xl">
      <Title order={1}>{words.password.forced}</Title>
      <WhoAmI withChange={false} />
      <PasswordForm forced />
    </Container>
  );
}
