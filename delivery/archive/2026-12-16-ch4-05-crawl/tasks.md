# Tasks — ch4-05-crawl

Критерии и примеры — `spec.md` v0.5.10 (`b89b2184a10e`, подпись ведущей 2026-12-16T13:02:21Z).
Номер примера A… — тот же, что в имени теста. Тесты — на настоящем Postgres и Redis, своими `TEST_DATABASE_URL` и
`TEST_REDIS_URL`; сайт — подменой транспорта клиента защиты, без сети.

## Критерий → тесты

| Пример | Критерий | Тест |
|---|---|---|
| A1711 | К1 | `backend/tests/test_crawl_stage.py::test_a1711_crawl_stage_starts_with_robots_maps_and_the_queue` |
| A1712 | К2 | `backend/tests/test_crawl_models.py::test_a1712_crawl_record_table_comes_over_the_main_head_and_back` |
| A1713 | К3 | `backend/tests/test_crawl_loop.py::test_a1713_small_site_is_crawled_whole_and_the_stage_ends` |
| A1714 | К4 | `backend/tests/test_crawl_loop.py::test_a1714_the_limit_ends_the_crawl_and_refusals_count` |
| A1715 | К5 | `backend/tests/test_crawl_batch.py::test_a1715_a_batch_lands_whole_or_not_at_all`, `::test_a1715_a_kill_between_the_two_commits_is_settled_on_resume` |
| A1716 | К6 | `backend/tests/test_crawl_batch.py::test_a1716_progress_mark_follows_the_batches` |
| A1717 | К7 | `backend/tests/test_crawl_pace.py::test_a1717_pause_between_pages_follows_mode_delay_and_slowdown` |
| A1718 | К8 | `backend/tests/test_crawl_resume.py::test_a1718_killed_crawl_resumes_without_fetching_written_pages`, `::test_a1718_lost_pages_keep_their_place_in_the_limit` |
| A1719 | К9 | `backend/tests/test_crawl_resume.py::test_a1719_resume_keeps_the_order_of_an_unbroken_crawl` |
| A1720 | К10 | `backend/tests/test_crawl_resume.py::test_a1720_only_the_page_in_work_counts_falls_and_is_given_up`, `::test_a1720_open_attempts_of_a_killed_task_are_waited_out` |
| A1721 | К11 | `backend/tests/test_crawl_resume.py::test_a1721_a_broken_snapshot_takes_links_from_copy_or_one_refetch`, `::test_a1721_limit_end_stays_the_limit_when_a_bare_page_gives_no_links` |
| A1722 | К12 | `backend/tests/test_crawl_stop.py::test_a1722_soft_stop_lands_the_batch_at_a_page_boundary` |
| A1723 | К13 | `backend/tests/test_crawl_stop.py::test_a1723_pause_and_cancel_stop_the_crawl_at_the_next_page`, `::test_a1723_unpaused_crawl_settles_the_rows_newer_than_the_snapshot`, `::test_a1723_a_failed_attempt_is_closed_under_the_pause_and_retried_after_it` |
| A1724 | К14 | `backend/tests/test_crawl_partial.py::test_a1724_partial_crawl_names_its_reason_and_the_audit_goes_on`, `::test_a1724_mode_time_ends_the_crawl_at_the_audit_deadline`, `::test_a1724_main_page_retries_wait_for_retry_after_under_the_ceiling`, `::test_a1724_main_page_answering_after_a_503_is_crawled_as_usual`, `::test_a1724_closed_main_with_an_open_map_page_is_crawled_as_usual` |
| A1725 | К15 | `backend/tests/test_crawl_health.py::test_a1725_slowdown_steps_follow_the_site_health` |
| A1726 | К16 | `backend/tests/test_crawl_health.py::test_a1726_robots_older_than_a_day_is_read_again` |
| A1727 | К17 | `backend/tests/test_crawl_loop.py::test_a1727_redirect_target_is_known_to_the_queue_and_counted` |
| A1728 | К18 | `backend/tests/test_crawl_memory.py::test_a1728_crawl_peak_stays_under_the_worker_copy_limit` (`slow`: только по `-m slow`; приёмка — Ч4.5б, К8) |
| A1729 | К19 | `backend/tests/test_crawl_loop.py::test_a1729_a_retryable_page_gets_its_attempts_then_its_row` |
| A1730 | К20 | `backend/tests/test_crawl_copies.py::test_a1730_copies_stop_at_the_audit_budget_and_pages_go_on`, `::test_a1730_copy_sum_holds_after_a_kill_mid_batch` |
| A23 | К21 | скан стоп-листа по новым и изменённым файлам перед выкладкой |

Заметка к A1721 (слово ведущей 2026-12-14, без правки спеки): в случае «копии нет» «выдано» в
записи обхода до и после запроса ради ссылок — одно и то же число.

Заметки к коду (Т3):
- Имена зависимостей сверены с ветками 14.12: ch3-03b-job, ch4-03c, Ч4.4, Ч4.1б. «Память чтения
  карт» — `crawl.sitemap_bounds.PAGES_OVER`, имя дала строка 13 (кода ещё нет; о смене она скажет
  до коммита К7).
- Стенд `run_stage` не зовёт `setup_logging`: тот снимает обработчики корня вместе с `caplog`, и
  A1721 судит WARNING о снимке по `caplog`. Стенд с ним — журнал из stderr, как у Ч5.7.
- Прочтения спеки, которые засев принял: «всего по лимиту» — сам лимит (К6); падений после первого
  обрыва — 0 (К10); мягкий срок остановки — `stop_grace_period` worker в compose (К12); карты при
  продолжении не перечитываются (К16).
- Попытки потерянных страниц (К5, К10): взятие зафиксировано до запроса, значит, обрыв тратит номер
  попытки шага и у страниц, чьи падения не считаются. Предел в `next_attempt` для такой страницы —
  номер последней попытки до старта задачи плюс `CRAWL_PAGE_ATTEMPTS`, иначе после трёх обрывов
  главная была бы «попытки исчерпаны»; «не прочитана» ставит счёт падений записи обхода (A1720).
- Предел открытой попытки прежней задачи ещё не истёк — обход ждёт его остаток, а не бросает
  страницу и не кончает этап (К10; A1720, второй тест). Остаток — из базы: `created_at` попытки плюс
  предел минус `now()`, и секунда сверху — сравнение Ч3.5 строгое. Ждать — после конца транзакции
  (`take_in` держит строку аудита), после ожидания — новая: `now()` в старой стоит.
- Предел `limit_seconds` у `take_in` — целое: `CRAWL_PAGE_SECONDS` — целым вверх.
- Повтор страницы (К19, Р12): закрытие неудачной попытки — в транзакции взятия следующей: живая
  попытка у шага одна, ждать пачки ей нельзя. Порядок — `hold`, `fail_step`, `take_in`:
  `fail_step` раньше `hold` берёт строки в порядке, обратном ответу попытки; `hold_answer` в той же
  транзакции до `take_in` не брать — замок строки аудита рос бы от `FOR SHARE`. `hold` не держит
  (пауза) — неудачная попытка закрывается отдельной транзакцией под `hold_answer` (A1723). Исход
  «попытки исчерпаны» тоже фиксируется: тем же вызовом могла закрыться истёкшая попытка. Строку
  страницы пишет последняя попытка — в пачке.
- Паузы стенда двигают его часы: срок режима (Р15) считается по ответам и паузам К7.
- Venv копии одолжен: проверки и pytest — с `PYTHONPATH` на `backend/src` этой копии.
- `slow` отобран прочь хуком `tests/slow_probe.py`: A1728 нет в обычном прогоне, в CI и под
  mutmut; проба — `pytest -m slow` отдельным запуском. Отбор держит тест без номера
  `test_crawl_memory.py::test_slow_probe_runs_only_when_asked`.
- К15: попытки одной страницы — ответы подряд, как любые (A1725, три срока `/p7`).
- Главная на 429 и 5xx (Р12): повтор — шаг `next_attempt`, как у срока (К19); пауза повтора —
  в `slept` стенда. Тест `Retry-After` ставит паузу К7 1 с и потолок 8 с; дата HTTP — 2000 и
  2099 год, от часов стенда не зависит. Деталь конца — `end_detail` записи обхода.
- Деталь «главная ведёт на другой сайт» — хост цели каноном меток, как у домена аудита: нижний
  регистр, метки не латиницей — `xn--`. `httpx.URL.host` метку раскрывает — канон берётся из
  `raw_host` (чтение r4 v0.5.4, случай `elsewhere-xn`).
- robots.txt ответом (Р14) — `Reply` в `robots` стенда: «не прочитан» после повторов Ч4.2, обход
  не начат. Закрыта только главная — `Disallow: /$` (разбор Ч4.2 знает `$`, проба 14.12).

- Проба A1728: `TEST_CRAWL_PEAK_PAGES=<наибольший лимит аудита> pytest -m slow
  tests/test_crawl_memory.py`; две задачи — начало с картами у границ и продолжение у конца лимита;
  процесс пробы — главный и форк задачи, как у rq. Мера — пик группы контейнера, а без неё
  (машина) — процесса задачи; клиент TLS и соединение с базой — в замере.
- Сверх примеров, без номера: страж списка этапов (`test_stage_list.py`); битая запись карт
  перечитана и записана, остановка посреди этого страниц не теряет (`test_crawl_resume.py`); пачка
  по весу копий (`test_crawl_batch.py`); ссылки копии до предела текста при любой ширине знака
  (`test_crawl_models.py`); страница в работе запрошена снова,
  хотя строки уже занимают лимит (`test_crawl_resume.py`); срок robots.txt вышел посреди пачки —
  перечитан на её границе (`test_crawl_health.py`); очередь, собранная заново, держит отметку жизни
  и своё место (`test_crawl_resume.py`).

Строки PR (их слова увидит клиент, когда их выведут Ч3.9, Ч4.11 и файл):
- конец «собрано частично» — «собрано частично: <причина>», причина словами без хвоста: «пределы
  очереди», «срок режима», «сайт недоступен», «главная ведёт на другой сайт» (хост цели —
  деталью конца), «robots.txt закрывает сайт», «ссылки записанной страницы не получены»;
- хост в детали «главная ведёт на другой сайт» — канон, как у домена аудита (`xn--…`); человеку —
  через `audits.domain.display`;
- «всего» в отметке прогресса — лимит аудита, а не число найденных страниц: сайт меньше лимита
  кончается, например, отметкой 25 из 30, доля на экране до полной не доходит.

## Шаги

- [x] Т1. Открытие — `delivery/active/` отдельным коммитом.
- [x] Т2. Засев обхода и тесты по таблице — красные по причине «зависимость не в main».
- [x] Т3. Код — после зависимостей в main: запись обхода и ревизия, цикл, пачка, продолжение,
      остановка, здоровье сайта, бюджет копий.
- [x] Т4. Verify — отчёт с дайджестом утверждений, исполнение рисковых путей.
- [x] Т5. Handoff — перенос в архив, уроки (L580, L581, L582), метрики, «убрано».
