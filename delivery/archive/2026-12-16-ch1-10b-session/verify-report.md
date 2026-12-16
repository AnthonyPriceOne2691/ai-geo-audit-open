# Verify report — Ч1.10б «Сеанс, выход и смена пароля на экране»

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**Чтецы:** r4 и третья проверяющая — что читал каждый, ставит ведущая при приёмке.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T18:53:53Z) — что прочла, у поля в `STATUS.md`

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T08:42:30Z на `84e2cd5`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: r4 и третья.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

Дайджест — `BASE=2fc6e6a LINT_SPEC=delivery/active/spec.md bash scripts/lint/assert_digest.sh` на
`95a50fe`, 2026-12-15T18:43:51Z; вывод ниже — дословно. Против дайджеста, что прочла ведущая
(`50e3b83` от `5a02734`, 172 утверждения), прежние строки все на месте, новых — 19:
12 — форма создания после продления входа (`audits/QueuePage.create.test.tsx`), 4 — A713, «Выйти» при
продлении (`session/WhoAmI.test.tsx`), 3 — смена пароля при продлении и при «Выйти»
(`session/ChangePasswordPage.test.tsx`).

## Assertion digest (ревью ожиданий, не кода)

База: `2fc6e6a` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **191**, из них без ссылки на пример спеки:
**24**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	expect(client()?.getQueryData(['audit', 31])).toEqual(C31);
-	expect(requests(CARD_PATH)).toHaveLength(0);
-	expect(statuses()).toContain(CREATED);
-	expect(launches()).toHaveLength(1);
-	expect(statusLines()[0]).toBe(UNKNOWN);
-	expect(launches()).toHaveLength(2);
-	expect(new Set(launches().map(keyOf)).size).toBe(1);
-	expect(statuses()).toContain(CREATED);
-	expect((field('Домен') as HTMLInputElement).value).toBe('site.example.test');
-	expect(launches()).toHaveLength(2);
-	expect(new Set(launches().map(keyOf)).size).toBe(1);
-	expect(statuses()).toContain(CREATED);
A1613	expect(field('Временный пароль')).toHaveAttribute('type', 'password');
A1613	expect(field('Новый пароль')).toHaveAttribute('type', 'password');
A1613	expect(screen.queryByLabelText('Текущий пароль')).toBeNull();
A1613	expect(screen.queryByLabelText('Повторите новый пароль')).toBeNull();
A1613	expect(shows).toHaveLength(2);
A1613	expect(screen.getByRole('button', { name: 'Выйти' })).toBeInTheDocument();
A1613	expect(screen.queryByRole('heading', { name: SERVICE_NAME })).toBeNull();
A1613	expect(requests(HEALTH)).toHaveLength(0);
A1613	expect(await screen.findByRole('heading', { level: 1, name: CHANGE })).toBeInTheDocument();
A1613	expect(field('Временный пароль')).toBeInTheDocument();
A1614	expect(field('Текущий пароль')).toHaveAttribute('type', 'password');
A1614	expect(field('Новый пароль')).toHaveAttribute('type', 'password');
A1614	expect(screen.queryByLabelText('Временный пароль')).toBeNull();
A1615	expect(screen.getByText(CHANGED)).toBeInTheDocument();
A1615	expect(stored()).toEqual(S3);
A1615	expect(client()?.getQueryData(['me'])).toEqual(after);
A1615	expect(token(sent)).toBe('t1');
A1615	expect(JSON.parse(String(sent?.init.body))).toEqual({ current: P, new: P2 });
A1615	await waitFor(() => expect(requests(HEALTH).map(token)).toEqual(['t3']));
A1615	await waitFor(() => expect(requests(HEALTH)).toHaveLength(1));
A1615	expect(await screen.findByText(CHANGED)).toBeInTheDocument();
A1615	expect(stored()).toEqual(S3);
A1615	await waitFor(() => expect(requests(HEALTH).map(token)).toEqual(['t1', 't3']));
A1615	expect(withData(client())).toEqual(expect.arrayContaining([['me']]));
A1616	await waitFor(() => expect(field(label)).toHaveAccessibleDescription(phrase));
A1616	expect(field(label)).toHaveAttribute('aria-invalid', 'true');
A1616	expect(field('Текущий пароль')).toHaveAccessibleDescription('Пароль не подошёл'),
A1616	expect(field('Временный пароль')).toHaveAccessibleDescription(
A1617	await waitFor(() => expect(alert()).toBe(TOO_MANY.detail));
A1617	expect(screen.getByRole('timer')).toHaveTextContent('Повторить можно через 30 с');
A1617	expect(submit()).toBeDisabled();
A1617	expect(submit()).toBeDisabled();
A1617	expect(submit()).toBeEnabled();
A1617	expect(requests(PASSWORD)).toHaveLength(1);
A1617	await waitFor(() => expect(alert()).toBe(UNAVAILABLE.body.detail));
A1617	expect(submit()).toBeEnabled();
A1615	expect(await screen.findByText(CHANGED)).toBeInTheDocument();
A1615	expect(stored()).toEqual(FRESH);
A713	expect(screen.getByRole('status')).toHaveTextContent('Вы вышли на всех устройствах'),
A713	expect(stored()).toBeNull();
A1618	expect(requests(PASSWORD)).toHaveLength(1);
A1618	expect(requests(PASSWORD)).toHaveLength(1);
A1619	await waitFor(() => expect(requests(PASSWORD)).toHaveLength(1));
A1619	if (screen.queryByLabelText(label)) expect(field(label).value).toBe('');
A1619	expect(mutations?.filter(has)).toEqual([]);
A1619	expect(requests().filter((seen) => has(seen.path))).toEqual([]);
A1619	expect(bodies.map((seen) => `${seen.method} ${seen.path}`)).toEqual([`POST ${PASSWORD}`]);
A1619	expect(writes.mock.calls.filter((call) => has(call.join(' ')))).toEqual([]);
A1619	expect(idb.open).not.toHaveBeenCalled();
A1623	expect(field('Текущий пароль')).toHaveAttribute('autocomplete', 'current-password');
A1623	expect(field('Новый пароль')).toHaveAttribute('autocomplete', 'new-password');
A1623	expect(field(label).value).toBe(P);
A1623	expect(field('Временный пароль')).toHaveAttribute('autocomplete', 'current-password');
A1623	expect(field('Новый пароль')).toHaveAttribute('autocomplete', 'new-password');
A1623	expect(field(label).value).toBe(P2);
A712	expect(body()).toContain(me.email);
A712	expect(ROLES.filter((word) => body().includes(word))).toEqual([role]);
A712	expect(screen.getByText(EVERYWHERE)).toBeInTheDocument();
A712	expect(out()).toHaveAccessibleDescription(EVERYWHERE);
A1600	expect(body()).toContain(ME_U.email);
A1600	expect(ROLES.filter((word) => body().includes(word))).toEqual(['Юзер']);
A1600	expect(body()).toContain(ME_N.email);
A1600	expect(out()).toHaveAccessibleDescription(EVERYWHERE);
A1600	expect(screen.queryByRole('heading', { name: SERVICE_NAME })).toBeNull();
A713	await waitFor(() => expect(status()).toBe(BYE));
A713	expect(requests(LOGOUT).map(token)).toEqual(['t1']);
A713	expect(stored()).toBeNull();
A713	expect(withData(client())).toEqual([]);
A713	await waitFor(() => expect(body()).toContain(ME_M.email));
A713	expect(body()).not.toContain(ME_A.email);
A713	expect(client()?.getQueryData(['me'])).toEqual(ME_M);
A713	expect(requests().slice(before).map(token)).not.toContain('t1');
A714	await waitFor(() => expect(status()).toBe(reason));
A714	expect(stored()).toBeNull();
A714	expect(withData(client())).toEqual([]);
A714	await waitFor(() => expect(status()).toBe(UNCONFIRMED));
A714	expect(stored()).toBeNull();
A714	expect(withData(client())).toEqual([]);
A715	expect(requests(LOGOUT)).toHaveLength(1);
A715	await waitFor(() => expect(status()).toBe(BYE));
A715	expect(requests(LOGOUT)).toHaveLength(1);
A713	await waitFor(() => expect(status()).toBe(reason));
A713	expect(stored()).toBeNull();
A713	expect(withData(client())).toEqual([]);
A1601	await waitFor(() => expect(status()).toBe(ENDED));
A1601	expect(login()).toBeInTheDocument();
A1601	expect(withData(client())).toEqual([]);
A1601	expect(requests()).toHaveLength(before);
A1601	expect(body()).not.toContain(BYE);
A1601	expect(requests(ME_PATH).map(token)).toEqual(['t1']);
A1601	await waitFor(() => expect(status()).toBe(ENDED));
A1601	expect(login()).toBeInTheDocument();
A1601	expect(withData(client())).toEqual([]);
A1601	expect(requests()).toHaveLength(before);
A1608	expect(inApp()).toBe(true);
A1608	await waitFor(() => expect(status()).toBe(IDLE));
A1608	expect(stored()).toBeNull();
A1608	expect(withData(client())).toEqual([]);
A1608	expect(requests()).toHaveLength(before);
A1609	await waitFor(() => expect(status()).toBe(SESSION_END));
A1609	expect(stored()).toBeNull();
A1609	expect(withData(client())).toEqual([]);
A1609	expect(requests()).toHaveLength(before);
A1610	expect(inApp()).toBe(true);
A1610	await waitFor(() => expect(status()).toBe(IDLE));
A1611	await waitFor(() => expect(status()).toBe(IDLE));
A1611	expect(stored()).toBeNull();
A1611	expect(requests().slice(before).map(token)).not.toContain('t1');
A1611	expect(requests().slice(before).map(token)).not.toContain('t1');
A1611	await waitFor(() => expect(status()).toBe(IDLE));
A1611	expect(stored()).toBeNull();
A1612	expect(screen.queryByText(WARNING)).toBeNull();
A1612	expect(await screen.findByText(WARNING)).toBeInTheDocument();
A1612	await waitFor(() => expect(stored()?.token).toBe('t3'));
A1612	expect(requests(RENEW).map(token)).toEqual(['t1']);
A1612	await waitFor(() => expect(screen.queryByText(WARNING)).toBeNull());
A1612	expect(inApp()).toBe(true);
A716	expect(found).toEqual(
A716	expect(quiet).toHaveBeenCalledTimes(1);
A716	expect(probe.stop()).toEqual([`текст документа: «${PROBE}»`]);
A716	expect(probe.stop()).toEqual([`атрибуты документа: «${PROBE}»`, `куки: «${PROBE}»`]);
A716	expect(probe.stop()).toEqual([]);
A716	expect(probe.stop()).toEqual([]);
A716	expect([S.token, S2.token, S3.token]).toEqual(['t1', 't2', 't3']);
A716	expect(LEAK_SECRETS).toEqual([S.token, S2.token, S3.token, P, P2]);
A716	expect(watching()).toEqual(LEAK_SECRETS);
A716	expect(wanted.filter((n) => !found.has(n)).map((n) => `A${n}`)).toEqual([]);
A1602	await waitFor(() => expect(stored()?.token).toBe('t3'));
A1602	expect(requests(RENEW).map(token)).toEqual(['t1']);
A1602	await waitFor(() => expect(requests(ME_PATH).map(token)).toEqual(['t3']));
A1603	expect(requests(RENEW)).toHaveLength(0);
A1603	await waitFor(() => expect(stored()?.token).toBe('t3'));
A1603	expect(requests(RENEW)).toHaveLength(1);
A1603	expect(requests(RENEW)).toHaveLength(1);
A1603	expect(requests(RENEW)).toHaveLength(0);
A1603	await waitFor(() => expect(requests(RENEW)).toHaveLength(1));
A1604	await waitFor(() => expect(requests(ME_PATH)).toHaveLength(1));
A1604	expect(requests(RENEW)).toHaveLength(0);
A1605	await waitFor(() => expect(status()).toBe(ENDED));
A1605	expect(stored()).toBeNull();
A1605	expect(withData(client())).toEqual([]);
A1606	await waitFor(() => expect(requests(RENEW)).toHaveLength(1));
A1606	expect(stored()).toEqual(S);
A1606	expect(screen.queryByRole('heading', { name: 'Вход' })).toBeNull();
A1606	expect(await app()).toBeInTheDocument();
A1606	await waitFor(() => expect(stored()?.token).toBe('t3'));
A1606	expect(requests(RENEW).map(token)).toEqual(['t1', 't1']);
A1607	expect(client()?.getQueryData(['me'])).toEqual(ME_A);
A1607	expect(screen.queryByRole('heading', { name: 'Вход' })).toBeNull();
A1607	await waitFor(() => expect(requests(ME_PATH).map(token)).toEqual(['t3']));
A1607	expect(withData(client())).toEqual([]);
A1607	await waitFor(() => expect(requests(ME_PATH).map(token)).toEqual(['t2']));
A1607	expect(kept).not.toEqual([]);
A1607	expect(withData(client())).toEqual(kept);
A1607	expect(screen.queryByRole('heading', { name: 'Вход' })).toBeNull();
A1607	expect(withData(client())).toEqual([]);
A1607	await waitFor(() => expect(requests(ME_PATH).map(token)).toEqual(['t2']));
-	await waitFor(() => expect(requests(RENEW)).toHaveLength(1));
-	await waitFor(() => expect(requests(PASSWORD)).toHaveLength(1));
-	await waitFor(() => expect(status()).toBe(BYE));
-	await waitFor(() => expect(status()).toBe(IDLE));
-	await waitFor(() => expect(status()).toBe(ENDED));
A1622	expect(stored()?.token ?? null).toBe(left);
A1622	expect(requests().map(token)).not.toContain('t3');
A1622	expect(stored()?.token ?? null).toBe(left);
A1622	expect(requests().map(token)).not.toContain('t3');
-	expect(screen.getByText('настройки: нет, чужое: нет')).toBeInTheDocument();
-	expect(await screen.findByText('настройки: да, чужое: нет')).toBeInTheDocument();
-	expect(requests().map((seen) => seen.path)).toEqual([ME_PATH]);
-	expect(await screen.findByText('настройки: нет, чужое: нет')).toBeInTheDocument();
-	expect(await screen.findByText('настройки: да, чужое: нет')).toBeInTheDocument();
-	expect(screen.getByRole('heading', { level: 1, name: 'Вход' })).toBeInTheDocument(),
-	expect(errors.mock.calls).toEqual([]);
A1620	expect(wavesOnPress()).toBe(1);
A1620	expect(wavesOnPress()).toBe(0);
A1621	expect(PHRASES.filter((phrase) => !all.has(phrase))).toEqual([]);
A1621	expect(found).toEqual([]);
A1621	expect(found).toEqual([]);
A1621	expect(screenStrings(source, 'probe.tsx')).toEqual(['строка', 'шаблон', 'хвост', 'разметка']);
```

Примеры спеки (`delivery/active/spec.md`): A1600 A1601 A1602 A1603 A1604 A1605 A1606 A1607 A1608 A1609 A1610 A1611 A1612 A1613 A1614 A1615 A1616 A1617 A1618 A1619 A1620 A1621 A1622 A1623 A712 A713 A714 A715 A716.

Привязаны к примерам: **A1600 A1601 A1602 A1603 A1604 A1605 A1606 A1607 A1608 A1609 A1610 A1611 A1612 A1613 A1614 A1615 A1616 A1617 A1618 A1619 A1620 A1621 A1622 A1623 A712 A713 A714 A715 A716**. Остальные 24 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 24

Без примера — 24. Двенадцать — `QueuePage.create.test.tsx`: примеры A1409 и A1418 — из спеки Ч3.11
(ответ 201, обрыв с «Повторить запрос», черновик); ожидания те же, что у её тестов, новое — вход продлён
посреди запроса. Семь — `rights.test.tsx`: пример A1653 — из спеки Ч2.4 (право правки по «кто я»),
ожидания «право есть», «права нет» и «запрос «кто я» один» — прежние; новое одно — при выходе React в
консоль не пишет. Пять прежних — в `frontend/src/session/renew.test.ts` у A1622: помощники `renewing`
(:238) и `changing` (:252) ждут, что ответ с пропуском ушёл и висит, — один `renew` или одна
смена; таблица `INTERRUPTS` (:266, :275, :287) ждёт, что случай до ответа дошёл до конца —
«вышли», «долго не работали», «вход закончился». Случаи и порядок — из строки A1622 спеки;
метки нет, потому что утверждения стоят вне `it`, в помощниках и таблице над `it.each`.

## Ревью рисковых мест

Классы — гейт на диффе от `2fc6e6a` (37 путей в `frontend/` и `README.md`): безопасность (пароль,
пропуск, пути `auth`) и новый модуль (`api/clock.ts`, `session/lifetime.ts`, `me.ts`,
`refusal.tsx`, `PasswordForm.tsx`, `ChangePasswordPage.tsx`, `WhoAmI.tsx`, `context.ts`, обвязка
`test/leaks.ts`, `test/signedin.tsx`). Строки — по коду после переноса; держат — тесты `tasks.md` (CI,
джоба `frontend`) и пробы Chrome ниже. «Остаётся» — вывод по коду, пробой не проверено.

**Безопасность: пропуск.**
- Новые пути наружу — `/api/auth/renew`, `/api/auth/logout`, `/api/auth/password`: все через
  `checkPath` (`client.ts:371`, `:383`, `:390`) и `initFor` (`:304–306`) — заголовок
  `X-Access-Token` только к `/api/`, у входа его нет (L232).
- Просроченный по часам сервиса пропуск не уходит: `tokenFor` (`client.ts:274`) снимает его и шлёт
  событие до `fetch` (A1611, второй случай).
- Ответ с пропуском ложится, только если в хранилище всё ещё прежний вход (A1622): продление сверяет
  сам токен (`lifetime.ts:160`), смена пароля — вход, `loginOf` (`SessionProvider.tsx:194`).
  Сломается — поздний ответ вернёт вход после выхода или положит пропуск `u` поверх вошедшего `m`.
- Смена пароля в пути, а человек нажал «Выйти»: ответ смены не берётся (`SessionProvider.tsx:194`),
  иначе новый пропуск пережил бы выход. Остаётся: строки «Пароль сменён» он не увидит.
- Выход снимает пропуск своего входа, и продлённый тоже, при любом исходе и чистит кэш
  (`SessionProvider.tsx:133`, `:136`); пропуск нового входа цел.
- Форма создания аудита (Ч3.11) держит вход, а не токен (`audits/launch.ts`, `CreatePage.tsx`,
  `draft.ts`): продление посреди запроса не теряет ни ответ 201, ни «Повторить запрос», ни черновик.
  Остаётся: сбой выхода — «сервер не подтвердил выход», а вкладка вышла (вопрос 1 спеки); если
  запрос не дошёл, на сервере пропуск жив до конца своего простоя.
- Тот же вход другой вкладки — по `session_ends_at`, одной сверкой `follow` (`lifetime.ts:183`):
  её зовут событие хранилища (`SessionProvider.tsx:68`) и пробуждение вкладки до сверки сроков
  (`lifetime.ts:106`). Тот же вход — кэш цел (A1607); иной срок или снятый ключ — потеря и
  `clear()` (A700, A701, A1601). Пробуждение — правка [М]1 чтения третьей 2026-12-15: страница из
  кэша «назад/вперёд» событий хранилища не получает, а пробуждение сверяло только срок, и вкладка
  `u` после «Назад» шла с пропуском `m` и кэшем `u`. Остаётся: два разных входа с одинаковым до
  секунды `session_ends_at` вкладка примет за один и кэш не очистит, а «кто я» перечитает
  только при возврате во вкладку (`:208`); черновик формы создания живёт по тому же правилу; номера учётки в пропуске договор Ч1.9 не даёт.
- Право экрана `useRight` (`rights.ts`) — из сеанса ворот, а не из подписки на весь кэш запросов: на
  `clear()` при выходе подписка срабатывала посреди отрисовки ворот, и React писал в консоль. Право —
  показ: судит сервис. Вне ворот права нет, экран без права рисуется без правки.
- Остаётся (мелочи чтения третьей, `decisions.md`): программный `click()` своей страницы
  продлевает вход, как действие человека, — `isTrusted` не сверяется; 403 `signed-out` на выходе в
  окно погрешности часов (около секунды) у конца срока — «вышли на всех устройствах», хотя отказ
  — по сроку этого пропуска.
- Часы сервиса — по `Date` любого ответа `/api/` (`client.ts:327`), и прокси тоже. Остаётся: чужой
  `Date` вперёд гасит вход раньше срока (доступность, не утечка); назад — просроченный пропуск
  уходит, и сервис отвечает 403 `signed-out` (A1605): судья срока — сервис.
- Остаётся: вкладка стартует с просроченным пропуском — сверка сроков на подъёме ворот
  (`lifetime.ts:109`) снимает его раньше первого «кто я», а запрос «кто я» в том же коммите ещё
  включён (`SessionProvider.tsx:206`) и уходит без пропуска одним запросом. Пропуска в нём нет,
  сервис отвечает 403 `signed-out`, причина на экране — «долго не работали». Проба 2026-12-15 —
  временным тестом на этой копии, после пробы удалён; правки нет (решение ведущей, `decisions.md`).

**Безопасность: пароль.**
- Пароли — только в полях и в теле `POST /api/auth/password` (`PasswordForm.tsx:87`, `:107`):
  мутация с `gcTime: 0` и `reset()` в `onSettled` (`:88–91`), поля пусты после любого ответа
  (`:92–93`) — A1619 держит кэш мутаций, адреса и хранилища.
- `noValidate` и `preventDefault()` первой строкой (`:110`, `:103`): обычной отправки формы с
  паролем в адресе нет. Подсказки менеджеру паролей и вставка — A1623.
- Страж утечки A716 (`test/leaks.ts`) стоит над каждым тестом в окне: текст, атрибуты, адрес,
  `console` и куки на каждой правке DOM; значение поля пароля — не утечка (`:32–36`).

**Новые модули — что может сломаться.**
- `lifetime.ts`: слушатели действий и пробуждения — на фазе захвата окна (`:31`), раньше перечитки
  «кто я» на `visibilitychange`; снимаются, когда вход кончился (`:111–114`, `:177–179`), иначе
  продление шло бы после выхода. Таймер не длиннее `MAX_DELAY` (`:23`, `:72`): дольше браузер
  зовёт его сразу.
- Продление: одно в полёте на пропуск (`flying`, `:152`, `:156`), не чаще шага (`due`, `:58–62`),
  сбой не повторяется на каждое действие (`tried`, A1606). Сломается — каждая клавиша шлёт `renew`.
- `me.ts` и `refusal.tsx` вынесены против круга импортов (A384) и дубля счёта срока (`jscpd`) —
  `decisions.md`; слой `session/` держит правило Ч1.10а `session-below-pages`.

## Исполнение рисковых путей

- `frontend/src/`: прогнал `bash .front-tools/c110/transfer/slot.sh 10b` (сценарии вне git) — Chrome без
  окна на Vite копии `95a50fe` с заглушкой API на 127.0.0.1, увидел: все проверки сошлись
  at=2026-12-15T18:43:49Z:
  - критерий 2 — выход `POST /api/auth/logout` с заголовком, ключ пропуска снят; первая вкладка —
    вход с причиной «вышли», вторая — «вход закончился» без единого запроса;
  - критерий 4 (A1608) — за 18,5 с простоя показалась полоса предупреждения, затем вход с причиной
    «долго не работали», ключ снят, запросов к API 0;
  - критерий 5 (A1613, A1615) — до смены приложения нет; `POST /api/auth/password` с заголовком,
    пропуск сменился, приложение и строка удачи;
  - ошибок консоли и исключений страницы 0; пик памяти дерева пробы 796 МБ.
- Тот же сценарий на `f56743d` (17:45:06Z) нашёл в консоли «Cannot update a component while rendering a
  different component» — стык с Ч2.4, правка `50e3b83`. Её тест на прежнем `rights.ts` красный этим
  предупреждением, на новом — 4 из 4 (17:48Z).
- Vitest на машине после переноса на `2fc6e6a`: весь набор на `22c5378` вместе с Ч1.11 поверх — 1512 и
  одно ожидаемое падение, файлов 65 из 65 (18:33:46Z); после него правлены только форма и смена
  пароля. Форма: новый тест отказа красный, если в ветке отказа сверять токен; на правке 46 из 46 в
  3 файлах (18:36:02Z). Смена пароля: на прежнем коде два новых теста красные, 68 зелёные; на правке —
  70 из 70 в 3 файлах (18:40:08Z). Весь набор на `95a50fe` — за CI. После неё в коде другие только имя
  группы тестов A1622 (`session/renew.test.ts`) и два комментария — по подписанной паре.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 2fc6e6a; MANUAL — исполнитель на сдаче -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 38 code (+7 outside breakers §3.4) / +2657/-227 (net +2430) |
| commits | 32 — 31 до сдачи и коммит сдачи |
| time_to_accepted_spec | 0.0h |
| rework_after_done | 0 |
| harness_hardened | yes — ChangePasswordPage.test.tsx, WhoAmI.test.tsx, expiry.test.ts, renew.test.ts, leak.test.tsx и страж утечки над каждым тестом (`test/leaks.ts`) |
| implement_retries | 6 — по чтению третьей: чужой пропуск на пробуждении вкладки, «Выйти», пока смена пароля в пути; по пробе Chrome: право экрана из сеанса; на стыке с Ч3.11: форма создания, «Выйти» и смена пароля при продлённом входе. Все — тестом, красным до правки |
| verify_fails_before_green | 2 — проба Chrome на `f56743d` (предупреждение React в консоли) и `jscpd` после переноса на `2fc6e6a` (два одинаковых помощника). CI запроса ещё не шёл |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Сдача

Сдача 2026-12-16 — исполнитель; READY, вердикт и файлы подписи необратимого кладёт ведущая.

- Перенос `delivery/active/` → `delivery/archive/2026-12-16-ch1-10b-session/` одним коммитом, `.gitkeep` остался; уроки — L539 и
  L540 в `archive/INDEX.md`.
- Чтение: третья проверяющая — вход, выход, продление и смена пароля, «да» на `95a50fe`; r4 — форма создания
  при продлённом входе и документы, «да».
- Две правки спеки подписаны ведущей: заголовок примеров (2026-12-14) и A1622 с «Откуда» критерия 3
  (2026-12-15T18:44:49Z).
- Наблюдение §13.1 — до 2026-12-23, сигнал — `observe_signal` в STATUS.
- Судья — CI запроса, номер прогона — в его описании.

## Убрано

Убрано исполнителем: сценарии проб, снимки Chrome, журналы прогонов и черновики — вне git. Ветки, копию поставки, рабочие
деревья и бандлы снимаю после слияния.
