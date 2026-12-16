# Tasks — Ч3.11 «Форма создания аудита»

Критерий → тесты. Сервер: ядро — `backend/tests/test_audits_form.py`, маршрут —
`backend/tests/test_api_audit_form.py`. Форма: ядро — `frontend/src/audits/form.test.ts`,
`draft.test.ts`, `launch.test.ts`, `frontend/src/api/auditForm.test.ts`; экран —
`frontend/src/audits/CreatePage.test.tsx`, `CreatePage.fields.test.tsx`,
`CreatePage.launch.test.tsx`, `CreatePage.draft.test.tsx`, `CreatePage.sets.test.tsx` и
`QueuePage.create.test.tsx`.

| Пример | Критерий | Тест |
|---|---|---|
| A1400 | К2, К5, К6 | `test_audits_form.py::test_the_form_has_active_sets_by_name_pairs_limits_and_the_crawl_right`, `::test_the_limits_come_from_the_settings_and_the_constants`; маршрут — `test_api_audit_form.py::test_a1400_the_form_for_every_role`; живой сервер с одними ключами api — `test_api_audits_live.py::test_a1400_live_form_answers_with_only_the_keys_of_api` |
| A1401 | К2 | `test_audits_form.py::test_form_sets_fit_and_one_more_is_refused_with_the_count_logged`; маршрут — `test_api_audit_form.py::test_a1401_too_many_sets_is_the_sample_of_the_contract` |
| A1402 | К2, К11 | `test_audits_form.py::test_an_unfit_pairs_setting_is_null_without_its_value_in_the_log`; маршрут — `test_api_audit_form.py::test_a1402_unfit_pairs_are_null_and_the_answer_is_200` |
| A1403 | К6 | `test_audits_form.py::test_sets_pairs_and_role_are_of_one_moment` |
| A1404 | К5, К6 | `test_api_audit_form.py::test_a1400_the_form_for_every_role` — `crawl` формы у `pu`, `pm`, `pa`; сверка с `POST /api/audits` — поставкой Ч3.9в: маршрута создания ещё нет, правило одно — `rules.can_crawl` |
| A1405 | К11 | `test_api_audit_form.py::test_a1405_no_pass_and_post_are_refused`; записей нет — обход GET `test_api_walks.py` (A658): снимок всех таблиц до и после |
| A1429 | К2 | `test_audits_form.py::test_an_unset_limits_key_is_a_failure_with_the_key_name`; маршрут — `test_api_audit_form.py::test_a1429_an_unset_limits_key_is_internal` |
| A1406 | К2, К3, К4, К6, К11 | `form.test.ts` — имена пар по `Intl.DisplayNames`, без него — коды; экран — поля по `KEYS`, набор и описание, подписи пустых полей, обход при `F` и `F_u`, разметка текстом |
| A1407 | К1, К3 | `form.test.ts` — пустые строки убраны, поле переписано; экран — «Выберите набор проверок», запроса нет |
| A1408 | К1, К2, К4, К5, К6, К8 | `form.test.ts` — тело ровно `KEYS` и `set_id`, «не отмечено» — `null`, коды пары, без полей обхода при `F_u`; `draft.test.ts` — новый UUID на каждый запуск; экран — `Idempotency-Key`, тело на пределе меньше `BODY_LIMIT_BYTES` |
| A1409 | К1, К9 | `draft.test.ts` — ответ на запрос до стирания не трогает нового; экран — один запрос, карточка из кэша, ответ прежней учётки не тронут |
| A1410 | К4, К7, К11 | `form.test.ts`, `draft.test.ts` — 400 — исход известен, запомненное снято; экран — причины у полей, `aria-describedby`, фокус, разметка текстом |
| A1411 | К7, К10 | `auditForm.test.ts` — пустые наборы, пары `[]` и `null` — того вида; экран — три строки договора, обрыв и 409 `too-many-sets`; проба в браузере (`eval-smoke.md`) |
| A1412 | К8 | `form.test.ts` — обрыв и предел — исход не известен; `draft.test.ts` — тот же ключ и тело побайтно; экран — «Повторить запрос» |
| A1413 | К8 | `form.test.ts` — 503 `busy`, сбой `internal`, 502 — исход не известен; экран — `Retry-After` по поддельным часам |
| A1414 | К8 | `draft.test.ts` — правка поля снимает запомненное; экран — новый ключ, тело с правкой |
| A1415 | К7 | экран — «Открыть аудит № 17», без `id` и `id` 2^53 — без ссылки |
| A1416 | К7, К8 | `form.test.ts` — 429 — исход не известен; экран — повтор после `Retry-After: 125` |
| A1417 | К6, К7 | `form.test.ts` — 422 и ответ не по договору — исход известен; экран — `form` перечитан |
| A1418 | К9 | `draft.test.ts` — черновик в памяти модуля, стирание, записей в хранилище браузера нет; экран — пять стираний и обрыв с тремя исходами |
| A1419 | К2 | `form.test.ts` — счётчик: на пределе и на одну больше; экран — слово «больше предела» и `crit` |
| A1428 | К1 | экран — `/audits/new` при таблице адресов Ч3.12 (если Ч3.12 разбирает номер раньше слияния); на основе Ч3.12б адресов нет — карточку и форму открывает состояние `QueuePage`, условие примера не наступило, теста нет |

Сверх примеров, без номера — сервер:

- `test_audits_form.py::test_the_page_limit_variants_go_in_ascending_order` — варианты предела по
  возрастанию при записи не по порядку;
- `test_audits_form.py::test_without_limits_the_base_is_not_touched` — ключа нет — сбой до базы;
- `test_audits_form.py::test_a_started_transaction_is_refused` — снимок только с новой транзакции;
- `test_audits_form.py::test_the_form_is_read_in_a_repeatable_read_read_only_transaction` — уровень
  и режим транзакции с её соединения;
- `test_audits_form.py::test_an_unknown_user_has_no_crawl_right` — учётки нет в снимке — права нет;
- `test_audits_form.py::test_the_crawl_rule_is_the_manager_and_the_admin` — правило обхода по ролям;
- обходы `create_app()` — счёт маршрутов и запросов (A51, A52), объявленный доступ (A656), GET не
  меняет базы (A658): новый маршрут в них;
- `frontend/src/api/contract.test.ts` — новый вид `too-many-sets` в образцах отказов клиента.

Сверх примеров, без номера — форма: деление строк по `\r\n` и `\r`, неразрывный пробел как пустая
строка; имена пар, когда имён не дали или у кода нет имени; вид ответа `form` без поля, с лишним
полем или с полем не того вида; чтение формы — ответ как есть и ответ не того вида — ошибка клиента
«не сервис»; форма рядом с разделом наборов — шаг раздела и «Обновить» её перечитывают, причина у
набора — тоже; набор черновика, которого в форме нет, — поле пустое и запроса нет.

Уроки по тронутым путям (`archive/INDEX.md`, §2.2a):

- L165 — заглушка `ResizeObserver` уже в обвязке; `SegmentedControl` режима и отметок на ней.
- L166 — новая заглушка `scrollIntoView` в `setup.ts` — под `typeof window !== 'undefined'`, как
  прочие.
- L167 — уборка в одном месте: черновик стирает `clearDraft` самих файлов (`beforeEach` экрана,
  `afterEach` ядра), в обвязке уборки черновика нет — повтор её не прячет.
- L230 — `onlineManager` и `focusManager` не тронуты; уборка обвязки прежняя.
- L232 — путь `POST /api/audits` — постоянная строка, проверка пути клиента не менялась.
- L237 — новой базы разбора URL в клиенте нет: правка `client.ts` — код удачи `expect`.
- L526, L527 — уроки этой поставки: значение `Select` — только из ответа; счёт A52 пересобран по
  приложению после каждого переноса.
