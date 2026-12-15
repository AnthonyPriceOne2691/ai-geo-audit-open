# Verify report — 6в-5 «Публикация, памятка и наблюдения»

**Date:** 2026-12-15
**Verifier:** agent:reviewer3-session — приёмка по слову владельца 2026-12-14 (новый режим):
тесты, CI и одно чтение рискованной части (выкат, сеть, права); числа прогонов, итог чтения и
решения — строкой в описании PR.
**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-15T12:18:57Z)
**CI run:** прогон 49538062238 на вершине `2706439` (запрос №17, слияние с main `06e71e4`),
кончен 2026-12-15T12:34:55Z — зелёные все джобы, кроме `delivery`: она ждёт подпись необратимого;
`tests` — 5846 passed за 975,84 с, `stack` — 503 с: шагов 10, красных 0, «наблюдений памятки 10 —
по ожидаемому», копия восстановления — 20261215T122224014290Z-d986819833c3. Прогон вершины сдачи —
после подписи владельца и слияния main, условие слияния
**Commit:** открытие `495e7e7`; T1–T5 — `7f5b4b4`…`3802116` (2026-12-14, база `fc35984`);
вливание main `70e150e` — `8219abf`; T3 — тесты `2162128`, код `4b52363`, номер A213 в наборе A76
`1bd55c0`, маска с прежней парой — тесты `7b93e85`, код `16146a0`; находка третьей [П]1 (файл
пробы A62 в образе публикации) — тесты `003c7ba`, код и строка памятки `66977aa`, случай флага
`94d8403`. База меры — `70e150e`.

## Тесты

- Пути выката, оракула и CI — 43 файла (`test_deploy_*.py`, `test_stack_oracle*.py`,
  `test_ci_publish.py`, `test_registry_rehearsal.py`, `test_oracle_guard.py`) на рабочем дереве
  поверх `16146a0` (числа памятки в `memo_fakes.py` — в коммите сверки), без базы и контейнеров:
  1727 passed, 2026-12-15T09:09:07Z → 09:09:37Z. Ещё два — тесты A512 `test_stack_oracle_worker.py`
  с Postgres и Redis: прогон без базы (адрес `127.0.0.1:1`, `--noconftest`) — отказ связи и нет
  фикстуры `redis_url`; файл 6в-5 не трогает, их гоняет CI со службами.
- Наблюдения worker (T7): `test_stack_oracle_observe.py`, `test_deploy_memo.py`, шаг живого
  подъёма (`test_stack_oracle_up.py`, `test_stack_oracle_up_memo.py`), таблица шагов,
  репетиция по реестру, `test_stack_oracle.py`, `test_oracle_guard.py` — 296 passed, в окне
  2026-12-15T12:10:45Z → 12:11:01Z, архив `e7c177c` (правки бандлов -6…-9).
- В CI — джоба `tests` прогона 49516184266 на `5c122db`: 2 failed, 5826 passed — A290 (снимок
  длины скрипта выката) и A122 (пароли адресов); исправлены `78c7b61` и `d739471`. Прогон
  49530277845 на `0b0e0dc` — 5839 passed. Вершина -9 — прогон 49538062238, 5846 passed.

## Красное до кода (T3)

- `2162128` на своём архиве — 6 красных, все — новые ожидания: строка шага (главный тест живого
  подъёма), порядок команд памятки и три красных команды (`test_stack_oracle_up_memo.py`), номер
  A213 шага (`test_stack_oracle_deploy.py`); прочие тесты пяти файлов шага — зелёные.
- `4b52363` — красное A76 «номер A213 — не пример оракула» (`test_stack_oracle.py`): набор
  примеров таблицы шагов (L212) — правкой `1bd55c0`.
- `7b93e85` на своём архиве — 4 красных: маска прежней пары в трёх местах
  (`test_k7_red_after_password_change_masks_the_prior_pair`) и `prior` в вызовах шага.
- `003c7ba` на своём архиве — 4 красных: файл пробы в копии прогона публикации и три случая
  пакета образа публикации (`test_stack_oracle.py`); прочие тесты файла — зелёные.
- `068d45b` на своём архиве (T7) — 16 красных: порядок и подменённые значения наблюдений,
  заглушка worker, соединения задач, выходы копий (3), журнал копий (5), реестр упавших (2) и
  два теста шага по числу наблюдений; прочие тесты файла — зелёные.
- `a05985a` на своём архиве (правки r4 и третьей) — 11 красных: журнал по каждой копии,
  неотвечающая очередь заглушки, «остановлен» по выходам.
- `a109242` на своём архиве (красный шаг прогона 49510942498) — 6 красных: все случаи
  `test_a213_worker_exits_soft_restart_each_copy` — выходы мягким перезапуском каждой копии.
- `8e79663` на своём архиве (мелочь третьей [М]1) — 13 красных: все случаи выходов — чтение
  занятости до перезапуска, и четыре случая сценария занятости в копии.
- `9c259c1` на своём архиве (r4 [П]1 и [М]1 бандла -6) — 15 красных: случаи выходов — задачи в
  работе и ждущие порознь, сценарий занятости — та же строка, журнал — два случая «исходов
  меньше стартов» с перечитыванием до предела.
- `a1f053f` на своём архиве (красный шаг прогона 49516184266) — 5 красных: зелёные случаи
  выходов — конец окна событий позже его начала.
- `0abc9df` на своём коммите (r4 [П]1 и [М]1 бандла -7) — 12 красных: все случаи выходов —
  старт каждой копии после перезапуска и целая оболочка оператора; блоки памятки без скобок.
- `e0d6182` на своём коммите (третья [М]1 и [М]2 бандла -8) — 10 красных: случаи выходов с
  перезапуском — список копий по меткам сервиса с остановленными, лежащая копия, остановка цикла
  на неудавшемся перезапуске.
- `0542b4b` поверх памятки `a2eada9` — 5 красных: все случаи сорванного перезапуска — отказ и
  Ctrl-C на перезапуске и на чтении событий, клиент докера умирает от сигнала и ловит его сам.
  Случай Ctrl-C на ожидании старта (`e7c177c`) написан после кода: его держит порча «ловля не
  снята после цикла».

## Порчи (T3)

На архиве вершины, отбор `-k`, без `-x`; контроль — тот же отбор без порчи (L279).

- Место команд памятки: 12 из 12 убиты, контроль — 38 прошло: без проверочной строки; строка до
  первого `up` и после второго; `up` без `--rehearsal`; восстановление до счёта сверок и до
  четвёртого `up`; наблюдения до восстановления; оба после поиска значений; вывод восстановления
  и наблюдений мимо поиска; без наблюдений в строке шага; без A213 в номерах шага.
- Маска с прежней парой: 6 из 6 убиты, контроль — 50 прошло: шаг без `prior` у восстановления и у
  наблюдений; маска без окружения; без `prior` у шага рецепта, у `up` и у наблюдения.
- Файл пробы A62 в прогоне публикации: 6 из 6 убиты, контроль — 22 прошло: проба всегда в копии;
  прежняя проверка образа; образ без проверки пробы; признак публикации наоборот; признак —
  любое значение флага (выжила на `66977aa`, убита случаем «флаг не 1» `94d8403`).
- Наблюдения worker в памятке (T7 и правки -6 и -7, архив `78c7b61`, файлы
  `test_stack_oracle_observe.py` и `test_deploy_memo.py` целиком): 39 из 39 убиты, контроль —
  59 прошло, 10:46:39–10:49:41Z. Занятость до перезапуска: не судится; перезапуск после «занято»;
  «свободны» при одной ждущей; пустой ответ без строки; реестр начатых с уборкой; ждущие и
  начатые — нулём. Исходы звонка: против копий — в ожидании и в строке; без ожидания; предел 3;
  без паузы; старты иной строкой; строго больше; журнал тега за сутки. Выходы: пустой отбор
  зелёный — в каждой из двух строк; код выхода не судится;
  «остановлен» — не меньше одной; события без отбора копии; события и журнал за 2 ч; без
  перезапуска; окно событий без конца, до «сейчас» и до своего начала; журнал не копии; любое
  из двух условий — не в коде блока. Журнал и прочие: журнал за сутки; реестр с уборкой; реестр
  чужой очереди; соединения не задач; заглушка не у worker; заглушка роли миграций; сбой
  звонка — иной строкой; сбой звонка, копии и реестр — не в коде блока. Выжила на `28d18fb`
  «пустой отбор у строки «остановлен»» — убита случаем `9bf3cd4`; на `9622baf` — «остановлен»
  не в коде блока, убита сверкой кода блока с судом строк (`a109242`); на `aa9fac1` —
  перезапуск после «не прочитано» (лишняя строка, перезапуска нет) и порог выше одной задачи —
  убиты случаями `f98185c`.
  Блок выходов после правки -8 — заново, архив `fd91e45`, те же два файла: 33 из 33 убиты,
  контроль — 62 прошло, 11:24:03–11:29:04Z. К прежним 21 порче выходов и занятости — 12 новых:
  старт копии не судится кодом; без ожидания; предел 3; без паузы; старт за 2 ч; старт любой
  копии; список копий — новый `dc ps`; старт не с секунды своего перезапуска; пустой отбор
  старта зелёный; ноль стартов — «слушает»; старт иной строкой; блок без скобок. 18 порч журнала,
  соединений и заглушки — на `78c7b61`: их блоки с тех пор не менялись.
  Блок выходов после правок -9 — ещё раз целиком, архив `e7c177c`, те же два файла: 45 из 45
  убиты, контроль — 69 прошло, в трёх частях 11:58:51–12:10:45Z. К прежним 33 — 12 новых: список
  копий без остановленных, с разовыми, чужого стека, всех сервисов и с коротким Id; сорванный
  перезапуск не судится, не останавливает цикл, не называет нетронутые копии, после срыва цикл идёт
  дальше; Ctrl-C не ловится; прерванное чтение исхода — не срыв; ловля не снята после цикла. Вместе
  с 18 прежними — 63 порчи блоков наблюдений worker.
  Прежний набор на `db4faf6` (37 из 37) шёл без «можно» центра — сказано центру 10:36Z; этот —
  в окне центра, на 1 мин 51 с дольше окна — сказано центру.

Покрытие изменённого (L278): операторы диффа `8219abf..16146a0` в `scripts/stack_oracle_up.py` —
4 из 4, в `scripts/stack_oracle_observe.py` — 7 из 7 (`coverage` по файлам тестов шага).

## Исполнение рисковых путей

`runtime_paths` в STATUS — `deploy/**`, `scripts/**`, `.github/workflows/**`. До выкладки —
тесты на подставных командах; живьём — джоба `stack` запроса (К7) и `publish` на main после
слияния (К1–К4, наблюдение).

- `.github/workflows/publish.yml`: прогнал `pytest tests/test_ci_publish.py` в наборе 43 файлов,
  увидел зелёные разбор файла публикации и порчи контракта at=2026-12-15T09:09:37Z
- `deploy/README.md`: прогнал `pytest tests/test_deploy_memo.py tests/test_stack_oracle_observe.py`,
  увидел зелёные разбор памятки, рецепт из 4 шагов и 7 наблюдений по порядку
  at=2026-12-15T09:09:37Z; после строки о дайджестах прогона публикации —
  `pytest tests/test_deploy_memo.py` снова зелёные at=2026-12-15T09:24:18Z; после наблюдений
  worker — 10 наблюдений по порядку, сценарии выходов и журнала под `bash` с подставными
  `docker` и `journalctl`, реестр подставным клиентом, порчи — 11 из 11 убиты
  at=2026-12-15T09:40:11Z; после правок -6 — выходы мягким перезапуском каждой копии, журнал по
  копиям, неотвечающая очередь заглушки: 278 passed, порчи — 22 из 22 убиты
  at=2026-12-15T10:09:55Z; после правки -7 — перезапуск только без задач, исходы звонка не
  меньше стартов с перечитыванием, конец окна событий — «сейчас+1»: 286 passed, порчи — 39 из
  39 убиты at=2026-12-15T10:49:51Z; после правки -8 — каждая копия после перезапуска снова
  слушает очередь, отказ блока не закрывает оболочку: 289 passed, порчи блока выходов — 33 из 33
  убиты at=2026-12-15T11:29:04Z; после правок -9 — список копий с остановленными, сорванный
  перезапуск и Ctrl-C останавливают цикл и называют нетронутые копии: 296 passed, порчи блока
  выходов — 45 из 45 убиты at=2026-12-15T12:11:01Z
- `deploy/deploy.py`: прогнал `pytest tests/test_deploy_*.py` (с `test_deploy_rehearsal.py` — `up
  --rehearsal` с обоими дайджестами), увидел зелёные at=2026-12-15T09:09:37Z
- `scripts/deploy_memo.py`: прогнал `pytest tests/test_deploy_memo.py
  tests/test_stack_oracle_observe.py`, увидел зелёные суд наблюдений и рецепт
  at=2026-12-15T09:09:37Z
- `scripts/registry_rehearsal.py`: прогнал `pytest tests/test_registry_rehearsal.py`, увидел зелёные
  порядок, суд строк, обрыв и повтор, уборку на красном at=2026-12-15T09:09:37Z
- `scripts/stack_oracle.py`: прогнал `pytest tests/test_stack_oracle.py tests/test_oracle_guard.py`,
  увидел зелёные таблицу шагов, набор A76 с A213 и A62 прогона публикации без файла пробы
  at=2026-12-15T09:24:18Z
- `scripts/stack_oracle_deploy.py`: прогнал `pytest tests/test_stack_oracle_deploy.py`, увидел
  зелёные номера шага «A401 A188 A194 A190 A213» at=2026-12-15T09:09:37Z
- `scripts/stack_oracle_docker.py`: прогнал `pytest tests/test_stack_oracle_docker.py`, увидел
  зелёные at=2026-12-15T09:09:37Z
- `scripts/stack_oracle_observe.py`: прогнал `pytest tests/test_stack_oracle_observe.py`, увидел
  зелёные, порчи маски с прежней парой — 6 из 6 убиты at=2026-12-15T09:09:37Z
- `scripts/stack_oracle_publish.py`: прогнал `pytest tests/test_stack_oracle_publish.py`, увидел
  зелёные порядок, отказ при красном шаге и другом Id, строку итога; признак `publishing()`
  at=2026-12-15T09:24:18Z
- `scripts/stack_oracle_up.py`: прогнал `pytest tests/test_stack_oracle_up.py
  tests/test_stack_oracle_up_memo.py`, увидел зелёные, порчи места команд памятки — 12 из 12
  убиты at=2026-12-15T09:09:37Z
- Живьём — джоба `stack` запроса, строка шага «A401 A188 A194 A190 A213»: впишу по прогону.
  Прогон 49505765600 на `7f96951` — зелёный, «наблюдений памятки 7 — по ожидаемому». Прогон
  49510942498 на `1bc11ef` — красный одним шагом: «observe-worker-exits: код 1, ждали 0; …
  выходов копий worker за 2 ч: нет»; третий `up` сменил Id копий, но выходов прежних копий
  наблюдение не нашло — блок переделан (decisions); прочие 9 наблюдений — по ожидаемому, журнал
  копий — прежним счётом по тегу. Прогон 49516184266 на `5c122db` — красный одним шагом:
  «observe-worker-exits: код 1, ждали 0; … кодом выхода 0 после мягкого перезапуска: 0 из 2»
  при «одной записью «воркер: остановлен»: все» — `--until 0s` не выдаёт события текущей
  секунды (проба 2026-12-15T10:38Z, decisions); конец окна — «сейчас+1»; журнал по копиям и
  прочие 8 наблюдений — по ожидаемому. Прогон 49527075039 на вершине -7 `5f9345a` — зелёные все
  джобы, кроме `delivery`: она ждёт подпись необратимого. Прогон 49530277845 на вершине -8
  `0b0e0dc` (слияние с main `9d9487a`) — зелёные все джобы, кроме той же `delivery`: `stack` —
  51 шаг, красных 0, «наблюдений памятки 10 — по ожидаемому», блок выходов worker впервые зелёный
  на настоящем докере; второй оракул — 10 шагов, красных 0; `tests` — 5839 passed. Прогон
  49538062238 на вершине -9 `2706439` (слияние с main `06e71e4`) — зелёные все джобы, кроме той же
  `delivery`: блоки -9 живьём — «наблюдений памятки 10 — по ожидаемому».

## Чего защита не ловит

- Наблюдение выходов worker: окно между чтением задач копии и перезапуском — аудит,
  поставленный в эти секунды, копия может взять и прервать на границе шага. Названо в
  памятке и в decisions.
- Журнал копий worker: исход звонка, записанный позже 30 перечитываний (≈ 30 с), — красное
  «нет — i при стартах s»; повтор наблюдения его снимает.
- Старт копии worker после перезапуска судится по записи в журнале: копия, что записала «слушаю
  очередь» и упала следом, в этом блоке зелёная. Её ловит `verify`, названный в памятке сразу
  после блока, — по здоровью копий.

## Shape oracles

- Гейт `scripts/delivery_check.py --diff-base 70e150e`, фаза verify — 0 ошибок, 3
  предупреждения: ревью рисковых мест (чтение третьей), подпись необратимого (окно владельца),
  `asserts_reviewed_by` (ведущая); breakers — файлов 22, `net_loc` 3245 (+3300/−55).
- Хуки: pre-commit на всех файлах каждого коммита T3, T6, T7 и правок -6…-9 — чисто; pre-push
  `--from-ref 70e150e --to-ref e7c177c` — dead-code, delivery-gate, baseline-ratchet,
  new-dependency, root-guard — Passed.
- mypy по `scripts/stack_oracle_up.py`, `scripts/stack_oracle_deploy.py`, `memo_fakes.py`,
  `test_stack_oracle_up_memo.py`, после правки пробы A62 — по `scripts/stack_oracle.py` и
  `scripts/stack_oracle_publish.py`, после T7 — по `memo_fakes.py` — без замечаний;
  `test_stack_oracle_observe.py` — 4 прежних замечания файла, новых нет (и после правок -6…-9).
- A23: скан слов и поясов на каждом новом и изменённом файле T3, T6, T7 и правок -6…-9 — 0.
  Пункт 1: «имени
  соседа» в строке шага (`stack_oracle_up.py`, `eval-smoke.md`) — прежняя фраза о чужом стеке
  сервера (`NEIGHBOR_NAME`), перенесена переносом строки; «(п. 12)» — заголовок сверки.
- Длина: `stack_oracle_up.py` — 490 из 500; `test_stack_oracle_up.py` — 996 из 1000: новые
  тесты — своим файлом `test_stack_oracle_up_memo.py`, подставные команды — `memo_fakes.py`.

## Сверка с ТЗ (п. 12)

- **Исполняет 6в-5:** публикация проверенных образов на push в main, памятка выката, восстановление
  копии по её рецепту и разовые наблюдения против стека оракула (A180, A195 вторая, A213), скан A23.
- **Сверх ТЗ:** маска прежней пары в красном восстановления и наблюдений (урок о смене пароля,
  decisions); наблюдения worker после выката в памятке — разовый старт с заглушкой, соединения
  задач, коды выхода копий при мягком перезапуске, журнал копий и реестр упавших (решение
  ведущей 2026-12-15).
- **Меньше ТЗ нет:** раздел отката, прокси и выкат на сервер — своими поставками и словом
  владельца (спека, Out of scope).

## Ревью рисковых мест

Чтение риска третьей — на `7f96951` (находка [П]1 закрыта на `428263f`), блоки worker — на `1bc11ef`
и далее по разнице; чтение четвёртой — по разнице бандлов -5…-9. Итог: третья — «да» на
`2706439`, находок нет; четвёртая — «да» на `2706439`, [П] 0, [М] 3 — все о втором выкате: отбор
выходов копий при `up`, фраза о втором сеансе в «Выкате по шагам», общая причина падения копий;
получатель — 6б, срок — до второго выката («Остаётся»).

- **безопасность** — опасна публикация не того: `publish.yml` — только push в main, `packages:
  write` — у одной джобы, чужих действий нет, токен — `--password-stdin`; `stack_oracle_publish.py`
  публикует только при SHA клона, равном SHA прогона, и без красных шагов, в выход джобы идут
  дайджесты, сверенные образцом. Нашла третья: файл пробы A62 уезжал в боевой образ; теперь прогон
  публикации его не кладёт и судит образ без него (`step_package`). Пароли в памятке и тестах
  выдуманы, исключения A122 — поимённые; красное шага — под маской и с прежней парой.
- **производительность** — риска нет, потому что ожидания ограничены: перечитывание журнала — до
  30 раз по секунде, окно событий кончается само, шаги оракула — под пределами `LIMITS` и `limit`;
  живой подъём с восстановлением и наблюдениями — джоба `stack` 503 с.
- **цепочка гейтов** — `scripts/lint/file_length_baseline.txt`: снимок исключения `deploy/deploy.py`
  3064 → 3070 строкой `baseline_growth_waiver`; порог и сам гейт не тронуты, A290 держит равенство
  снимка и длины.
- **интеграция** — опасны живой докер и journald там, где тесты видят подставные: окно событий до
  «сейчас» было зелёным в тестах и красным на живом стеке (прогон 49516184266). Держит джоба
  `stack`: 10 наблюдений памятки — по ожидаемому (прогон 49538062238). Отбор копий несколькими
  метками живьём судит она же. Репетиция по реестру (`registry_rehearsal.py`, `urllib`) впервые
  пойдёт на main после слияния — наблюдением.
- **новый модуль** — `scripts/stack_oracle_publish.py`, `scripts/stack_oracle_observe.py`,
  `scripts/registry_rehearsal.py`, `scripts/deploy_memo.py`: зовут их таблица шагов оракула, шаг
  живого подъёма и джоба `publish`; тесты — своим файлом у каждого. Боевой скрипт выката их не
  берёт.
- Блок выходов worker меняет живую систему: перезапускает копии. Держат: занятые копии не
  трогаются, сбой или Ctrl-C останавливает цикл и называет нетронутые, лежащая копия — красное, блок
  в скобках не закрывает оболочку. Остаётся окно между чтением занятости и перезапуском — «Чего
  защита не ловит».

## Verdict

- [x] READY FOR HANDOFF

Третья — «да» по чтению риска на `428263f` и по разнице `0b0e0dc..2706439` (2026-12-15T12:23Z);
чтение блоков worker — «да» четвёртой проверяющей на `0b0e0dc` и на `2706439` (2026-12-15), три
её замечания — в «Остаётся». Дайджест подписала ведущая (`asserts_reviewed_by`).

## Assertion digest (ревью ожиданий, не кода)

База: `70e150e` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **209**, из них без ссылки на пример спеки:
**176**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
A180	assert publish_check(PUBLISH.read_text(encoding="utf-8")) == []
A180	assert "ORACLE_PUBLISH" not in text and "packages" not in text
A180	assert found == {contract.python_minor()} == {"3.12"}
A180	assert text.count(old) == 1, f"{case}: в publish.yml нет места порчи {old!r}"
A180	assert named in "\n".join(publish_check(text.replace(old, new)))
-	assert needed in joined(steps)
-	assert f"python3 -I deploy/deploy.py {name}" in steps
-	assert lines
-	assert command in tool.COMMANDS, line
-	assert set(flags) <= set(known), line
-	assert len(rest) - len(flags) - valued == len(positional), line
-	assert done.returncode == 0, done.stderr
-	assert done.stdout == "пара роли сервиса: пароль и адреса api и worker — новые\n"
-	assert "".join(rows[:3]) == OTHER
-	assert re.fullmatch(r"[0-9a-f]{48}", new)
-	assert rows[4:] == [row.replace(OLD, new) for row in PAIR.splitlines(keepends=True)[1:]]
-	assert OLD not in "".join(rows) and new not in done.stdout + done.stderr
-	assert stat.S_IMODE((tmp_path / ".env").stat().st_mode) == 0o600
-	assert sorted(p.name for p in tmp_path.iterdir()) == [".env"]
-	assert block.rstrip().endswith("python3 -I deploy/deploy.py check")
-	assert done.returncode == 1
-	assert "пары роли сервиса нет — пароль в адресе не ровно раз; файл прежний" in done.stderr
-	assert (tmp_path / ".env").read_text(encoding="utf-8") == content
-	assert OLD not in done.stdout + done.stderr
-	assert "## Восстановление копии — только словом владельца\n" in text
-	assert [name for name, _ in steps] == [
-	assert tool.DUMP_SH in body["restore-keep"]
-	assert f"docker volume rm {tool.PROJECT}_db-data" in body["restore-stop"]
-	assert "< /srv/ai-geo-audit-backups/predeploy/x/db.dump" in body["restore-load"]
-	assert f"--project-name {tool.PROJECT} {head}" in compose
-	assert "Затем `up` того же SHA" in " ".join(text.split())
-	assert code == 1
-	assert rows(log)[-1] == f"итог: отказ — вход: {BOTH.format(missing)}"
-	assert ctx.runner.calls == []
-	assert rows(log)[-1] == "итог: отказ — вход: --backend-digest — не sha256:<64 знака hex>"
-	assert code == 0
-	assert {BY_REGISTRY, PULLED, SKIPPED, END} <= set(found)
-	assert BY_LABEL not in found
-	assert set(TAGGED.values()) <= set(pulled(ctx))
-	assert [argv for argv, _env in ctx.runner.calls if argv[:4] == tool.CURL] == []
-	assert all(f"\n{name.upper()}_IMAGE={ref}\n" in text for name, ref in PINNED.items())
-	assert {key: row[key] for key in PINNED} == PINNED
-	assert machine.named() == [
-	assert ups == [ARGS] * 4
-	assert machine.limits == [up_mod.UP_LIMIT] * 4 == [1200] * 4
-	assert machine.started == [ARGS]
-	assert ("root", "kill", "-KILL", PID) in machine.calls
-	assert machine.envs["roots"] == {"NB_DECLARED_PORT": str(NEIGHBOR)}
-	assert machine.envs["owner"]["NEIGHBOR_HEALTH_URLS"] == f"http://127.0.0.1:{NEIGHBOR}/"
-	assert server.killed and run.docker.cleaned
-	assert run.docker.images == [*REFS.values(), *labels]
-	assert f"восстановление — копия {copy}, шагов 4, up — сверка ок, проверочная строка" in line
-	assert "обрыв — процесс снят после копии, метка устаревшая; повтор — метка снята" in line
-	assert asked == {
-	assert inspected == list(REFS.values())
-	assert len(up_mod.WORKERS) > 1
-	assert server.killed and run.docker.cleaned
-	assert ("sudo", check.HELPER, "clean") in machine.calls
-	assert machine.ups == 1
-	assert str(red.value) == "первый up: код 1; итог: отказ — сбой; уборка: не снято — стек"
-	assert not [call for call in machine.calls if call[:2] == ("root", "kill")]
-	assert ("root", "kill", "-KILL", PID, "501", str(SUDO)) in machine.calls
-	assert not [call for call in machine.calls if call[:2] == ("root", "pkill")]
-	assert server.killed
-	assert kills == [("root", "kill", "-KILL", "9001", str(SUDO))]
-	assert server.killed
-	assert ("root", "kill", "-KILL", PID) in machine.calls
-	assert str(red.value).startswith(
-	assert run.docker.cleaned
-	assert reh.main() == 1
-	assert f"репетиция по реестру: отказ — {why}" in capsys.readouterr().out
-	assert machine.calls == []
-	assert machine.calls == []
-	assert answer.status == 200
A180	assert (tmp_path / oracle.PACKAGE / oracle.PROBE_DATA).is_file() is planted
A180	assert (tmp_path / oracle.PACKAGE / ".env").is_file()
-	assert oracle.step_package(run).startswith("пакет — ")
-	assert str(red.value) == why
A213	assert oracle.STEPS[at + 2][0] == "A401 A188 A194 A190 A213"
A213	assert tuple(o.name for o in seen) == WANTED
A213	assert all(o.expected and o.code for o in seen)
A213	assert not [o.name for o in seen if "psql" in o.command]
A213	assert "build_engine" in found("observe-database").command
A213	assert "dc exec -T api python" in found("observe-database").command
A195	assert memo.judge(obs, 1, out) == []
-	assert memo.judge(obs, code, "\n".join(obs.expected)) == [why]
-	assert memo.judge(obs, 1, out) == ["ожидаемых строк подряд нет"]
A195	assert memo.judge(obs, 1, leaked) == [
A195	assert memo.judge(lock, 1, NOISE + tail) == []
A195	assert memo.judge(lock, 1, f"{tail}\n  got abc\n") == ["подменённое значение в выводе"]
-	assert memo.injected(found("observe-api-stub").command) == ["CHANGE_ME"]
-	assert memo.injected(found("observe-migrate-lock-wait").command) == ["abc"]
-	assert short == [URL_HEAD + "short-pw-11" + URL_TAIL, "short-pw-11"]
-	assert stub == [URL_HEAD + "CHANGE_ME" + URL_TAIL, "CHANGE_ME"]
-	assert worker[:2] == [APP_HEAD + "CHANGE_ME" + URL_TAIL, "CHANGE_ME"]
-	assert len(worker) == 4 and worker[3] == urlsplit(worker[2]).password
-	assert memo.injected(found(name).command) == [], name
-	assert text.startswith("set -u\nexec 2>&1\ncd /srv/ai-geo-audit\ndc() {")
-	assert text.endswith("dc run --rm -T --no-deps migrate alembic check\n")
-	assert "set -e" not in text
-	assert kept.exists(), f"блок закрыл оболочку оператора: {out}"
-	assert f"{run} -e REDIS_URL worker" in " ".join(obs.command.replace("\\\n", " ").split())
-	assert (silent.scheme, silent.hostname, silent.port) == ("redis", "127.0.0.1", 1)
-	assert len(silent.password or "") >= 12
-	assert obs.code == "!0"
-	assert obs.expected == (
-	assert f'build_engine("{TASK}"' in inspect.getsource(jobs)
-	assert f"application_name = '{name}'" in obs.command
-	assert f"соединений {name}: 0" in obs.expected
-	assert (problems == []) == (not red), out
-	assert "код выхода не по суду" not in problems, out
-	assert not red or red in out.splitlines()
-	assert calls[0] == "docker compose exec -T worker python -"
-	assert (out.splitlines(), calls[1:]) == ([busy.strip() or UNREAD, red], [""]), calls
-	assert out.splitlines()[0] == FREE, out
-	assert copies or out.splitlines()[1:] == none, out
-	assert calls[1] == LISTED
-	assert next(rows) == f"docker restart {copy}"
-	assert events, calls
-	assert int(events[2]) > int(events[1]), "конец окна — позже начала: секунда выхода в окне"
-	assert next(rows) == again[-1]
-	assert list(rows) == [*[*again, "sleep 1"] * (reads - 1), *again, ""], calls
-	assert problems, out
-	assert out.splitlines() == [FREE, ZERO + "1 из 2", ONCE + "1 из 2", BACK + "все"]
-	assert "docker restart b2" in calls
-	assert problems, out
-	assert out.splitlines() == [FREE, stop, "не перезапускались: b2"]
-	assert calls[1:3] == [LISTED, "docker restart a1"]
-	assert "docker restart b2" not in calls
-	assert problems, out
-	assert out.splitlines() == [FREE]
-	assert calls.count("sleep 1") == 1
-	assert blocks
-	assert bare == []
-	assert (problems == []) == (not red), out
-	assert "код выхода не по суду" not in problems, out
-	assert not red or red in out.splitlines()
-	assert calls[0].endswith(" ps -q worker")
-	assert calls[1 : 1 + len(ids)] == [f"journalctl {each.format(i)}" for i in ids]
-	assert calls[1 + len(ids) : 1 + len(ids) + len(waited)] == waited
-	assert " exec -T worker python -" in calls[1 + len(ids) + len(waited)]
-	assert capsys.readouterr().out == f"задач в работе: {started}, ждут в очереди: {waiting}\n"
-	assert client.keys == ["rq:wip:audits", "rq:queue:audits"]
-	assert urls == [config.storage.redis_url.get_secret_value()]
-	assert capsys.readouterr().out == f"упавших задач в реестре: {failed}\n"
-	assert client.keys == ["rq:failed:audits"]
-	assert urls == [config.storage.redis_url.get_secret_value()]
-	assert argv[:2] == ("bash", "-c")
-	assert argv[:2] == (check.DEPLOY, "up")
-	assert argv[:3] == ("exec", "ai-geo-audit-db-1", "sh")
-	assert text != real()
-	assert len(db.queries) == 1
-	assert "CREATE SCHEMA rehearsal" in db.queries[0] and step.ROW in db.queries[0]
-	assert machine.scripts == [f"set -eu -o pipefail\n{preamble}{body}" for _, body in steps]
-	assert machine.ups == [("--rehearsal", SHA)]
-	assert db.queries == [step.database_sql(step.READ_ROW)]
-	assert said_line == (
-	assert "стек поднят, сверка — ок" in said[-1]
-	assert any("# правка памятки" in script for script in machine.scripts)
-	assert str(red.value).startswith("восстановление, restore-stop: код 1; ")
-	assert "<значение>" in str(red.value) and SERVER_VALUE not in str(red.value)
-	assert len(machine.scripts) == 2 and machine.ups == []
-	assert machine.scripts == []
-	assert str(red.value) == "восстановление: имя копии в истории — не по образцу копии"
-	assert machine.scripts == [] and machine.ups == []
-	assert step.observe(said) == f"наблюдений памятки {len(WANTED)} — по ожидаемому"
-	assert machine.scripts == [memo.script(real(), obs.command) for obs in seen]
-	assert len(said) == len(WANTED)
-	assert text.startswith("наблюдения памятки: observe-alembic-check: код 1, ждали 0; ")
-	assert "| observe-database: ожидаемых строк подряд нет" in text
-	assert "<значение>" in text and SERVER_VALUE not in text
-	assert len(machine.scripts) == len(WANTED)
-	assert any("alembic check  # правка памятки" in script for script in machine.scripts)
-	assert "<значение>" in str(red.value) and PRIOR_VALUE not in str(red.value)
A180	assert publish.publish(job.run, 0) == 0
A180	assert job.docker.calls[at + 1 : at + 5] == [
A180	assert not [c for c in job.docker.calls if "build" in c]
A180	assert job.docker.images == [f"{path}:{SHA}" for path in PATHS]
A180	assert f"публикация {SHA}" in summary and all(f"`{line}`" in summary for line in lines)
A180	assert job.output.read_text(encoding="utf-8") == (
A180	assert job.said == [f"публикация — ок: {line}" for line in lines]
-	assert publish.publish(job.run, 0) == 0
-	assert publish.publish(job.run, 3) == 3
-	assert job.docker.calls == [] and job.said == []
A180	assert publish.publish(job.run, 2) == 2
A180	assert job.docker.calls == []
A180	assert job.said == ["публикация: нет — красных шагов 2"]
A180	assert publish.publish(job.run, 0) == 1
A180	assert job.docker.calls == []
A180	assert job.said == [f"публикация: отказ — {why}"]
A180	assert publish.publish(job.run, 0) == 1
A180	assert job.said == [
A180	assert ("push", f"{PATHS[1]}:{SHA}") not in job.docker.calls
-	assert publish.publish(job.run, 0) == 1
-	assert job.said == ["публикация — КРАСНОЕ: SHA клона — не SHA события"]
-	assert job.docker.calls == []
-	assert publish.publish(job.run, 0) == 1
-	assert job.said == [f"публикация — КРАСНОЕ: {PATHS[0]}:{SHA}: дайджеста реестра нет"]
-	assert publish.publish(job.run, 0) == 1
-	assert job.said == ["публикация — КРАСНОЕ: docker push — код 1: denied ***"]
-	assert publish.publish(job.run, 0) == 1
-	assert job.said[0].startswith("публикация — КРАСНОЕ: адрес origin клона: ")
-	assert job.docker.calls == []
-	assert live(step, monkeypatch, machine) == up.LINE
-	assert machine.memo.calls == [("plant", first), restore, ("observe", fourth, prior)]
-	assert memo_fakes.RECIPE_OUT in data and memo_fakes.SEEN_OUT in data
-	assert [call[0] for call in machine.memo.calls] == called
-	assert "leaks" not in machine.modes()
-	assert (machine.modes()[-1], ("stub", "close") in machine.calls) == ("clean", True)
```

Примеры спеки (`delivery/active/spec.md`): A180 A195 A213 A23.

Привязаны к примерам: **A180 A195 A213**. Остальные 176 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 176

## Сдача — исполнитель

- Коммит сдачи — поверх `2706439`: архив `delivery/archive/2026-12-15-ch1-06c5-publish/`, уроки L492
  и L493 в `archive/INDEX.md`, STATUS — фаза handoff и `observe_until`, T6. Пробный проход — во
  временном клоне: гейт — одна ошибка, подпись необратимого, и предупреждение «активной поставки
  нет»; иных нет.
- Подпись необратимого — окно владельца на вершине сдачи, просит ведущая; слияние main и
  запроса — её же.

## Остаётся

Три замечания четвёртой проверяющей к памятке на `2706439`; касаются второго выката — у первого
прежних копий нет. Получатель — 6б, срок — до второго выката:

- файл выходов при `up`: отбор — метками `service=worker` и `oneoff=False`, как в блоке
  перезапуска, с тестом: сейчас в счёт попадает и разовая проверка конфига;
- «Выкат по шагам», шаг 2: фраза о втором сеансе с записью выходов — до `up`;
- общая причина падения копий после перезапуска — Redis или файл мастер-ключа, а не файл сервера:
  `docker restart` окружение не перечитывает.

## Убрано исполнителем на сдаче (CONSTITUTION, п. 10)

- Архивы вершин для прогонов и порч, пробный клон сдачи и прежние бандлы полосы — сняты.
- Остаются до слияния: рабочая копия поставки и бандл вершины; после слияния — снять.

## Harness metrics (this shipment)

<!-- generated by scripts/delivery_metrics.py --base 70e150e -->

| Metric | Value |
|---|---|
| files_touched / loc_diff | 22 code (+10 outside breakers §3.4) / +3300/−55 (net +3245) |
| commits | 64 — с коммитом сдачи |
| time_to_accepted_spec | 0.0h — спека и план приехали подписанными (слово владельца 2026-11-20T08:32Z) |
| rework_after_done | 0 |
| harness_hardened | yes — новые оракулы: `test_ci_publish.py`, `test_registry_rehearsal.py`, `test_stack_oracle_observe.py`, `test_stack_oracle_publish.py`, `test_stack_oracle_up_memo.py`; живой шаг: восстановление по рецепту и 10 наблюдений памятки; джоба `publish` |
| implement_retries | 5 — правки после красного оракула: номер A213 в наборе A76 (`1bd55c0`); выходы копий мягким перезапуском (прогон 49510942498); конец окна событий, снимок длины A290 и исключения A122 (прогон 49516184266) |
| verify_fails_before_green | 7 — возвраты чтений: файл пробы A62 (бандл -3); журнал по копиям (-5); исходы звонка против стартов (-6); копия не вернулась, `exit` закрывает оболочку (-7); лежащая копия и сбой перезапуска (-8); красные прогоны CI 49510942498 и 49516184266. Не в счёт — `delivery` без подписи необратимого: ждёт окна владельца |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |
