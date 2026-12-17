// Рама приложения (Ч1.11): шапка с именем сервиса, выбором схемы (F20) и блоком «кто я», меню по
// правам учётки и место страницы с её заголовком. «Нет права» и «нет такой страницы» — в раме
// (A1635, A1639); отказ сервиса 403 `permission` — его текст в раме текстом и «кто я» заново
// (договор Ч1.9, A1636). Права сняты — данные страниц не на экране из кэша убраны (A1638);
// продление входа — «кто я» заново (A1637). Вход через экран входа — та же страница той же учётке,
// другой — начальная (A1640). Вне ворот рамы нет.
import { Anchor, Box, Container, Group, NavLink, Paper, Text, Title } from '@mantine/core';
import { useEffect, useRef, type ReactNode, type RefObject } from 'react';

import { SERVICE_NAME } from '../brand';
import { type Session, useSession } from '../session/context';
import { WhoAmI } from '../session/WhoAmI';
import { SchemeSwitch } from '../theme/scheme';
import { words } from '../words';

import { menuFor, opens } from './menu';
import { PAGES, type Page } from './pages';
import { follow, HOME, usePath } from './router';
import shellClasses from './Shell.module.css';
import { useArrival, useDropOnLoss, useRefusal, useRenewals } from './watch';

const classes = shellClasses as Readonly<Record<'body' | 'nav' | 'main', string>>;

/** Заголовок вкладки по словам страницы; рама снята — снова имя сервиса. */
function useTitle(title: string | null): void {
  useEffect(() => {
    if (title !== null) document.title = `${title} — ${SERVICE_NAME}`;
  }, [title]);
  useEffect(
    () => () => {
      document.title = SERVICE_NAME;
    },
    [],
  );
}

/** После перехода фокус — на заголовке страницы: читалка называет новую страницу (A1643). */
function useFocusOnMove(path: string, heading: RefObject<HTMLHeadingElement | null>): void {
  const was = useRef(path);
  useEffect(() => {
    if (was.current === path) return;
    was.current = path;
    heading.current?.focus();
  }, [path, heading]);
}

/** Слова права страницы — как у сервиса; незнакомый код — слова самой страницы. */
const rightWords = (page: Page): string =>
  page.right !== null && Object.hasOwn(words.rights, page.right)
    ? (words.rights[page.right] ?? page.title)
    : page.title;

/** Меню — область `nav` с названием; у текущего пункта `aria-current="page"` (A1643). */
function Menu({ pages, path }: { pages: readonly Page[]; path: string }) {
  return (
    <Box component="nav" aria-label={words.shell.menu} p="sm" className={classes.nav}>
      {pages.map((page) => {
        const current = page.path === path;
        return (
          <NavLink
            key={page.path}
            href={page.path}
            label={page.title}
            active={current}
            aria-current={current ? 'page' : undefined}
            onClick={(event) => follow(event, page.path)}
          />
        );
      })}
    </Box>
  );
}

/** Слова на месте страницы — с теми же полями, что у заголовка. */
function Said({ children }: { children: ReactNode }) {
  return <Container pt="md">{children}</Container>;
}

/** Место страницы: нет такой — ссылка на начальную; отказ сервиса — его текст; нет права — фраза
 *  отказа словами права; иначе — вид страницы со своими полями. Текст сервиса — узлом текста:
 *  разметка в нём не становится элементом (A1636). */
function Place({ page, refusal, rights }: PlaceProps) {
  if (page === undefined) {
    return (
      <Said>
        <Anchor href={HOME} onClick={(event) => follow(event, HOME)}>
          {words.shell.home}
        </Anchor>
      </Said>
    );
  }
  const denied = opens(page, rights) ? null : words.shell.noRight(rightWords(page));
  const said = refusal ?? denied;
  if (said !== null) {
    return (
      <Said>
        <Text>{said}</Text>
      </Said>
    );
  }
  const View = page.view;
  return <View key={page.path} />;
}

interface PlaceProps {
  page: Page | undefined;
  refusal: string | null;
  rights: readonly string[];
}

function Frame({ session, pages }: { session: Session; pages: readonly Page[] }) {
  const path = usePath();
  const heading = useRef<HTMLHeadingElement>(null);
  const arrived = useArrival(session.back, session.me.id, pages);
  const refusal = useRefusal(path, session.reread);
  useRenewals(session.renewals, session.reread);
  useDropOnLoss(session.me.rights);
  useFocusOnMove(path, heading);
  const page = pages.find((candidate) => candidate.path === path);
  const title = page?.title ?? words.shell.noPage;
  useTitle(arrived ? title : null);
  if (!arrived) return null;
  return (
    <>
      <Paper component="header" radius={0} px="md" py="sm" withBorder>
        <Group justify="space-between" align="flex-start" gap="md">
          <Group gap="lg" mt="md">
            <Text fw={700} size="xl">
              {SERVICE_NAME}
            </Text>
            <SchemeSwitch />
          </Group>
          <WhoAmI />
        </Group>
      </Paper>
      <Box className={classes.body}>
        <Menu pages={menuFor(pages, session.me.rights)} path={path} />
        <Box component="main" py="lg" className={classes.main}>
          <Container>
            <Title order={1} tabIndex={-1} ref={heading}>
              {title}
            </Title>
          </Container>
          <Place page={page} refusal={refusal} rights={session.me.rights} />
        </Box>
      </Box>
    </>
  );
}

/** Рама над страницами сборки; в тестах — над своим списком. */
export function Shell({ pages = PAGES }: { pages?: readonly Page[] }) {
  const session = useSession();
  return session === null ? null : <Frame session={session} pages={pages} />;
}
