# Verify report — ch4-05-crawl

**Verifier:** agent:lead-session — приёмка нового режима (слово владельца 2026-12-14): тесты, CI и
одно чтение рискованной части.

**asserts_reviewed_by:** yes (by=agent:lead-session at=2026-12-16T13:09:18Z)

## Verdict

- [x] READY FOR HANDOFF

Вердикт ведущей (agent:lead-session) 2026-12-16T13:09:39Z на `59e0647`: меньше спеки нет — примеры с
тестами; чтение риска — «да»: третья и r5, 2026-12-16.
Подпись необратимого — владелец, 2026-12-16. Условие — зелёный CI запроса.

Вердикт — место ведущей.

Чтение риска — третья проверяющая, 2026-12-16: «да» на `84993c5`,
блокирующих находок нет; разница до `0da6e42` (спека v0.5.9) прочитана. Условия чтения: зелёные
тесты с базой и порчи; число A1728; номер ревизии — при укладке; до включения этапа в main — оба
предела длины хоста. Перенос на основу с Ч3.4 и `161319f` прочитала пятая, 2026-12-16: «да» при
зелёном тесте и убитой порче — то и другое есть. Запись чтения — у третьей, дата в имени.

## Прогоны

| Что | Где | Итог |
|---|---|---|
| красный: тесты до кода | `16dc484`, `ce1139c` | каждый по причине «зависимость не в main» |
| соседи воркера, с базой | `8a21cd7`, своя база машины, 2026-12-16 | 66 из 66 |
| тесты обхода, с базой | там же | 108 из 109; красный — ошибка самого теста, поправлен в `6c34189` |
| задетое переносом: ревизии, списки таблиц, этап «файл» | `43184b8`, с базой | 175 из 175 |
| продолжение и здоровье сайта после правки тестов | `43184b8`, с базой | 22 из 22 |
| ручные порчи цикла и записи в базу | `8a21cd7`, затем `43184b8` и `74046cc` | 29 из 29 убиты; четыре сперва выжили — на них два новых теста и утверждение в A1720 |
| без базы: пауза, конец, записи, список этапов, настройки | `161319f` | 358 из 358 |
| перенос на основу с Ч3.4 и Ч5.2б, с базой | `161319f`, 2026-12-16T11:32Z | 599 из 601; красный один тест в двух вариантах — A1019 Ч5.6в: его ожидание сменила Ч3.4, правка её же |
| A1019 Ч5.6в с правкой Ч3.4, с базой | `9fd2adc` | 2 из 2; весь файл с той же по смыслу правкой — 41 из 41 |
| пик памяти, A1728 | контейнер с пределом 256 МиБ | **красный: 238–256 МиБ при пороге 192**; критерий — в Ч4.5б (Р22), числа — «Известные красные» |
| порчи пачки по времени и весу и собранной заново очереди, с базой | `161319f` | 3 из 3 убиты |
| скан A23 | разница с основой и сообщения коммитов | два совпадения, оба ложные: поле `ru_maxrss` и пояс в дате `Retry-After` |

Покрытие и порчи mutmut судит CI запроса: на машине их не было.

## Assertion digest (ревью ожиданий, не кода)

База: `refs/stack/r10-five` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **293**, из них без ссылки на пример спеки:
**129**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert closed.written, closed
-	assert robots is not None, "запись robots.txt не читается"
-	assert moved is not None, "аудит ещё не захватывали — сдвигать нечего"
-	assert found.end == limit_end(limit), found.end
-	assert raw.endswith("m"), raw
-	assert queue is not None
-	assert item is not None, "очередь кончилась раньше лимита"
-	assert request.url.host == HOST, "запрос чужого сайта"
-	assert changed.written, changed
-	assert claimed.number == audit, claimed
-	assert code == -signal.SIGKILL, f"задача не дошла до обрыва: {said}"
-	assert process.returncode is not None
-	assert code == 0, f"проба памяти упала с кодом {code}: {said}"
-	assert await stages.execute(work, time.monotonic(), stage_list.STAGES) is Outcome.DONE
A1715	assert await seed.rows(audit) == []
A1715	assert first == [(path, 1, "running") for path in begun]
A1715	assert (before.written, before.issued_paths) == (0, ())
A1715	assert landed == ORDER[:batch]
A1715	assert sorted(await paths_of(audit, "done")) == sorted(landed)
A1715	assert await paths_of(audit, "running") == ORDER[batch : ORDER.index(late) + 1]
A1715	assert (after.written, after.issued_paths) == (batch, tuple(ORDER[:batch]))
A1715	assert [row.path for row in await seed.rows(audit)] == ORDER
A1715	assert await paths_of(audit, "running") == []
A1715	assert [row.path for row in await seed.rows(audit)] == ORDER[:20]
A1715	assert sorted(await paths_of(audit, "done")) == sorted(ORDER[:20])
A1715	assert (torn.written, torn.issued_paths) == (10, tuple(ORDER[:10]))
A1715	assert [row.path for row in await seed.rows(audit)] == [*ORDER, "/deep"]
A1715	assert {path: site.asked(path) for path in ORDER[:20]} == dict.fromkeys(ORDER[:20], 1)
A1715	assert (found.written, found.end) == (26, seed.WHOLE)
A1716	assert marks == [(10, 10, 30), (20, 20, 30), (25, 25, 30)]
A1716	assert await seed.counts(audit) == {"read": 24, "error": 1}
A1716	assert {row.path: row.outcome for row in written}["/p3"] == "error"
A1716	assert len(written) == 25
-	assert seen == marks
-	assert (await seed.record(audit)).end == seed.WHOLE
A1730	assert fields["CRAWL_COPY_BUDGET_MIB"].default == 1024
A1730	assert (await seed.record(audit)).copies == SMALL + HALF
A1730	assert {path: row.copy for path, row in found.items()} == {
A1730	assert (found[bare].outcome, found[bare].reason) == ("read", seed.NO_COPY)
A1730	assert site.pages() == ["/", "/p1", "/p2", "/p3"]
A1730	assert (await seed.record(audit)).copies == sum(sizes[path] for path in kept)
A1730	assert (ran.outcome, ran.stages) == ("готов", (seed.STAGE, seed.NEXT))
A1730	assert len(landed) == 10
A1730	assert found == sum(row.copy for row in landed) == sum(sizes[row.path] for row in landed)
A1730	assert (site.asked("/p10"), site.asked("/p11")) == (2, 2)
A1730	assert len(rows) == 16
A1730	assert found == sum(row.copy for row in rows) == sum(sizes.values())
-	assert end_of(seen) == end
-	assert [kind.value for kind in EndKind] == values
-	assert {end.kind for _seen, end in CASES.values()} == set(EndKind)
-	assert NOT_BEGUN == DOWN
-	assert main is not None
-	assert queue.end is not None
-	assert end_of(Seen(written=3, read=3, queue=queue_end(limit, links))) == end
-	assert page_host(url) == host
-	assert item is not None, queue.end
-	assert crawl(queue, {}) == items(("/m1", 2, 1), ("/m2", 2, 1), ("/x", 4, 1))
-	assert queue.snapshot().issued == ("/", "/home/", "/m1", "/m2", "/x")
-	assert queue.end == ""
-	assert crawl(queue, {}) == items(("/m", 4, 2))
-	assert (state.issued, [row[0] for row in state.waiting]) == (("/", "/t"), ["/last"])
-	assert queue.used == len("/") + len("/t") + len("/last")
-	assert state.sections == (((section_print("last"), 0),) if sitemap else ())
-	assert again.used == queue.used
-	assert [item.path for item in crawl(kept, {})] == ["/last"]
-	assert (queue.next(), queue.end) == (None, "")
-	assert sorted(queue.snapshot().issued) == sorted(expected)
-	assert (queue.next(), queue.end) == (None, "лимит 3")
-	assert queue.snapshot().issued == ("/", "/home/", "/a", "/b")
-	assert state.issued == ("/", "/a", "/b", "/t", "/c")
-	assert queue.used == sum(map(len, state.issued))
-	assert (again.next(), again.snapshot().in_flight) == (None, ())
-	assert queue.snapshot().issued == ("/",)
-	assert crawl(queue, {}) == items(("/a", 4, 1))
-	assert queue.snapshot() == before
A1725	assert site.asked("/p7") == 3
A1725	assert [step for _mode, _delay, step in site.paces] == STEPS
A1725	assert site.slept == [pause_for(AuditMode.ECONOMY, None, slowdown=step) for step in STEPS]
A1725	assert max(site.slept) == 1.0
A1725	assert (await seed.record(second)).slowdown == 3
A1725	assert resumed.paces[0][2] == 3
A1726	assert (site.asked("/robots.txt"), site.asked("/p20")) == (reads, p20)
A1726	assert site.requests[stopped] == ("/robots.txt" if reads == 2 else "/p3")
A1726	assert (after.robots_at > before.robots_at) == (reads == 2)
A1726	assert ("/p20" in {row.path for row in await seed.rows(audit)}) == bool(p20)
-	assert [n for n, path in enumerate(seen) if path == "/robots.txt"] == [0, 11, 22]
-	assert len(site.pages()) == 25
A1713	assert site.pages() == ["/", "/a", "/old", "/docs/", "/docs/guide"]
A1713	assert site.asked("/guide") == 0
A1713	assert sorted(done) == sorted(issued)
A1713	assert sorted(row.path for row in await seed.rows(audit)) == sorted([*issued, "/docs/"])
A1713	assert (found.end, found.end_kind) == (seed.WHOLE, "whole")
A1713	assert (ran.outcome, ran.stages, ran.status) == ("готов", (seed.STAGE, seed.NEXT), "done")
A1714	assert (found.issued, found.end, found.end_kind) == (5, seed.limit_end(5), "limit")
A1714	assert site.pages() == ["/", "/p1", "/p2", "/p2", "/p2", "/p3", "/p4"]
A1714	assert await seed.counts(audit) == {"read": 3, "error": 1, "failed": 1}
A1727	assert site.pages() == WHOLE_ORDER
A1727	assert {row.path for row in await seed.rows(first)} == set(TARGETS)
A1727	assert (await seed.record(first)).end == seed.WHOLE
A1727	assert again.pages() == WHOLE_ORDER[:-1]
A1727	assert [row.path for row in await seed.rows(second)] == WHOLE_ORDER[:-1]
A1727	assert (await seed.record(second)).end == seed.limit_end(6)
A1729	assert "CRAWL_PAGE_ATTEMPTS" in fields, "настройки попыток страницы нет"
A1729	assert fields["CRAWL_PAGE_ATTEMPTS"].default == 3
A1729	assert site.pages() == asked
A1729	assert len(site.slept) == len(asked) - 1
A1729	assert found == [*failed, (attempts, "done", None)]
A1729	assert outcomes == {"/": "read", "/slow": slow, "/never": "failed", "/after": "read"}
A1728	assert peak.issued == peak.page_limit
A1728	assert peak.peak_bytes > 0
A1728	assert peak.peak_bytes * 4 <= peak.limit_bytes * 3, (peak.peak_bytes, peak.limit_bytes)
-	assert "test_a1728" not in plain
-	assert "1 deselected" in plain
-	assert "test_a1728" in asked
-	assert "test_slow_probe_runs_only_when_asked" not in asked
-	assert len(paths) == 1, f"файлов ревизии {table}: {[path.name for path in paths]}"
-	assert isinstance(below, str), f"{paths[0].name}: под ревизией не одна ревизия: {below!r}"
A1712	assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
A1712	assert number == f"{int(below) + 1:04d}"
A1712	assert (current, seed.TABLE in made, found) == (dbtools.HEAD, True, [])
A1712	assert twice in {f"pk_{seed.TABLE}", f"uq_{seed.TABLE}_audit_id"}
A1712	assert (seed.TABLE in after_down, seed.TABLE in after_again) == (False, True)
-	assert await refused_by(*BASE, audit(id=NUMBER), (seed.TABLE, row)) == name
-	assert fresh == (0, 0, 0, 0, "{}", "00:00:00", False, None, None, None, None, None, None)
-	assert refused.value.constraint_name == "ck_audit_crawls_counts"
-	assert full == "UPDATE 1"
-	assert stored.robots_from(stored.robots_bytes(record)) == record
-	assert record.robots is not None
-	assert len(record.robots.text.encode()) > robots.LIMIT
-	assert again == record
-	assert not again.allows("https://site.example/closed")
-	assert record.robots is not None
-	assert record.robots.truncated
-	assert stored.robots_from(stored.robots_bytes(record)) == record
-	assert again == short
-	assert not again.allows("https://site.example/private")
-	assert again == record
-	assert (again.found, again.complete) == (record.found, record.complete)
-	assert [type(file.kind) for file in again.files] == [type(file.kind) for file in record.files]
-	assert all(type(file.outcome) is Outcome for file in again.files)
-	assert all(type(file.source) is Source for file in again.files)
-	assert text is not None
-	assert again is not None
-	assert [item.path for item in rest] == ["/x", "/y", "/z", "/deep"]
-	assert crawl(again, SITE) == rest
-	assert stored.queue_from(data, stored.SNAPSHOT_VERSION, START, L, own, Robots()) is None
-	assert stored.queue_from(text, version, START, L, own, Robots()) is None
-	assert stored.text_of(b'{"start": "\xff"}') is None
-	assert stored.robots_from(data) is None
-	assert stored.sitemap_from(data) is None
-	assert b"later" in data
-	assert read(data) is None
-	assert (stored.SNAPSHOT_VERSION, names) == (
-	assert found.links == (f"{START}near",)
-	assert crawl_book.copy_links(copy, headers, START).links == (f"{START}цены",)
A1717	assert site.paces == [(mode.value, 2.0, step) for step in steps]
A1717	assert site.slept == [pause_for(mode, 2.0, slowdown=step) for step in steps]
A1717	assert site.clients == 1
-	assert slowdown.step == step
-	assert slowdown.step == STEP_MAX
-	assert pause_for("urgent", slowdown=slowdown.step) == 60
-	assert pause_for("urgent", slowdown=slowdown.step - 1) < 60
-	assert Slowdown(step).step == min(max(step, 0), STEP_MAX)
-	assert answer_of(status, late=late) is answer
-	assert retry_after([("Content-Type", "text/html"), ("Retry-After", value)], NOW) == seconds
-	assert retry_after([("retry-after", "7"), ("RETRY-AFTER", "9")], NOW) == 7.0
-	assert retry_after([], NOW) is None
-	assert fetched.late is late
-	assert (fetched.status, fetched.reason) == (200, "ответ дольше 0,1 с — оборван")
A1724	assert (record.end, record.end_kind, record.end_detail) == (seed.partial(reason), kind, detail)
A1724	assert site.pages() == asked
A1724	assert (ran.outcome, ran.stages, ran.status) == ("готов", (seed.STAGE, seed.NEXT), "done")
-	assert (pages - 1) * step < deadline <= pages * step - MODE_PAUSE
A1724	assert (expected < started_within(deadline)) == (reserve > 0), "условие набора"
A1724	assert (record.end, record.end_detail) == (seed.partial(seed.MODE_TIME), None)
A1724	assert record.end_kind == "time"
A1724	assert site.pages() == ["/", *(f"/p{n}" for n in range(1, expected))]
A1724	assert [row.path for row in await seed.rows(audit)] == site.pages()
A1724	assert (ran.outcome, ran.stages[-1], ran.status) == ("готов", seed.NEXT, "done")
A1724	assert (record.end, record.slowdown) == (seed.partial(seed.DOWN), 1)
A1724	assert site.pages() == ["/"] * 3
A1724	assert site.slept == [pause, pause]
A1724	assert (record.end, record.end_detail, record.slowdown) == (seed.WHOLE, None, 0)
A1724	assert site.pages() == ["/", "/", "/p1", "/p2"]
A1724	assert main == [(1, "failed", "retry"), (2, "done", None)]
A1724	assert outcomes == {"/": "read", "/p1": "read", "/p2": "read"}
A1724	assert (ran.outcome, ran.status) == ("готов", "done")
A1724	assert (record.end, record.end_detail) == (seed.WHOLE, None)
A1724	assert site.pages() == ["/p1"]
A1724	assert {row.path: row.outcome for row in await seed.rows(audit)} == {"/p1": "read"}
A1724	assert (ran.outcome, ran.status) == ("готов", "done")
A1718	assert (await seed.record(audit)).issued_paths == tuple(ORDER[:10])
A1718	assert resumed == ["/p10", "/p12", "/p13", "/p14", "/p15"]
A1718	assert {path: site.asked(path) for path in ORDER[:10]} == dict.fromkeys(ORDER[:10], 1)
A1718	assert [row.path for row in await seed.rows(audit)] == [p for p in ORDER if p != "/p11"]
A1718	assert (await seed.record(audit)).end == seed.WHOLE
A1718	assert [row.path for row in await seed.rows(audit)] == ORDER[:11]
A1718	assert site.asked("/p11") == 0
A1718	assert (found.issued, found.end) == (11, seed.limit_end(11))
-	assert stopped.outcome == "в очереди"
-	assert [row.path for row in await seed.rows(audit)] == ["/", "/p2", "/p3"]
-	assert site.pages() == ["/", "/p2", "/p3", "/p1", "/p1"]
-	assert [row.path for row in await seed.rows(audit)] == ["/", "/p2", "/p3", "/p1"]
-	assert (found.issued, found.end) == (4, seed.limit_end(4))
A1719	assert sorted(order) == sorted(ORDERED)
A1719	assert list(dict.fromkeys(again.pages())) == order
A1719	assert [row.path for row in await seed.rows(second)] == order
A1720	assert marks == [("/p3", 0), ("/p3", 1), ("/p3", 2)]
A1720	assert (after.in_work, after.falls) == (None, 0)
A1720	assert falls == "{}"
A1720	assert asked == {"/": 4, "/p1": 4, "/p2": 4, "/p3": 3, "/p4": 1, "/p7": 1}
A1720	assert {row.path: row.outcome for row in await seed.rows(audit)}["/p3"] == "failed"
A1720	assert await seed.counts(audit) == {"read": 7, "failed": 1}
A1720	assert [step for step in tried if step.status == "running"] == []
A1720	assert found == [*lost, (4, "done", None)]
A1720	assert site.waited == []
A1720	assert limit - 10 <= sum(site.waited) <= limit + 2
A1720	assert site.pages() == ["/", "/p1", "/", "/p1", "/p2"]
A1720	assert (await seed.record(audit)).end == seed.WHOLE
-	assert site.pages() == ["/", "/p1", "/p1", "/p2"]
-	assert [row.path for row in await seed.rows(audit)] == ["/", "/p1", "/p2"]
-	assert (await seed.record(audit)).end == seed.WHOLE
A1721	assert stopped.outcome == "в очереди"
A1721	assert (ran.outcome, ran.stages) == ("готов", (seed.STAGE, seed.NEXT))
A1721	assert {path: site.asked(path) for path in scene.asked} == scene.asked
A1721	assert site.paces[paced:] == [("economy", None, 0)] * max(len(resumed) - 1, 0)
A1721	assert resumed[:2] == list(BARE)
A1721	assert map_reads(site) == maps
A1721	assert (after.end, after.end_kind, after.version) == (scene.end, kind, own)
A1721	assert (before.issued, after.issued) == (3, 3 + grown)
A1721	assert {path: rows[path] for path in written} == written
A1721	assert len(warned) == 1
A1721	assert seed.MARK not in caplog.text
A1721	assert {path: site.asked(path) for path in ("/p2", "/p3", "/p4", "/p5")} == {
A1721	assert [row.path for row in await seed.rows(audit)] == ORDER[:5]
A1721	assert (found.end, found.end_kind) == (seed.limit_end(5), "limit")
A1721	assert ran.outcome == "готов"
-	assert [issued for _age, issued in seen] == [0, 1, 2, 3]
-	assert [age < 60 for age, _issued in seen] == [True] * 4
-	assert (ran.outcome, site.pages()) == ("готов", ORDER[:5])
-	assert (ran.outcome, found.sitemap) == ("готов", ("/from-map",))
-	assert maps["/sitemap.xml"] == 1
-	assert map_reads(site) == {path: 2 * times for path, times in maps.items()}
-	assert site.pages() == ["/", "/from-map"]
-	assert (found.end, found.end_kind) == (seed.WHOLE, "whole")
-	assert (stopped.outcome, site.pages()) == ("в очереди", ["/"])
-	assert (ran.outcome, site.pages()) == ("готов", ["/", "/from-map"])
-	assert (found.sitemap, found.end_kind) == (("/from-map",), "whole")
A1711	assert (STAGE.name, STAGE.title) == ("crawl", "обход")
A1711	assert ran.stages == (STAGE.name, seed.NEXT)
A1711	assert (found.robots, found.ignore_robots) == ("прочитан", ignore_robots)
A1711	assert (found.sitemap, found.limit, found.end) == (("/from-map",), 6, seed.WHOLE)
A1711	assert requests.index("/robots.txt") < requests.index("/sitemap.xml")
A1711	assert requests.index("/sitemap.xml") < requests.index("/pricing")
A1711	assert site.pages() == ["/pricing", "/", "/from-map", *allowed]
A1722	assert (ran.outcome, ran.stages) == ("в очереди", (seed.STAGE,))
A1722	assert (ran.status, ran.stage) == ("queued", seed.STAGE)
A1722	assert site.pages() == landed
A1722	assert [row.path for row in await seed.rows(audit)] == landed
A1722	assert sorted(done) == landed
A1722	assert (found.written, found.in_work) == (4, None)
A1722	assert (found.end, found.end_kind) == (None, None)
A1722	assert ran.stop_seconds < seed.stop_grace()
A1723	assert (ran.outcome, ran.status, ran.stages) == ("потерян", status, (seed.STAGE,))
A1723	assert site.pages() == ORDER[:13]
A1723	assert [row.path for row in await seed.rows(audit)] == ORDER[:landed]
A1723	assert tried == [*((path, "done") for path in done), *((path, "running") for path in open_)]
A1723	assert (found.written, found.issued_paths, found.end) == (10, tuple(ORDER[:10]), None)
A1723	assert (ran.outcome, ran.status) == ("потерян", "paused")
A1723	assert site.pages() == ["/", "/p1", "/p2"]
A1723	assert tried == [("/", "done", None), ("/p1", "done", None), ("/p2", "failed", "retry")]
A1723	assert [row.path for row in await seed.rows(audit)] == ["/", "/p1"]
A1723	assert site.waited == []
A1723	assert site.pages() == ["/", "/p1", "/p2", "/p2", "/p3"]
A1723	assert [row.path for row in await seed.rows(audit)] == ["/", "/p1", "/p2", "/p3"]
A1723	assert (await seed.record(audit)).end == seed.WHOLE
A1723	assert site.pages() == [*ORDER, "/deep"]
A1723	assert [row.path for row in await seed.rows(audit)] == [*ORDER, "/deep"]
A1723	assert (found.written, found.end) == (26, seed.WHOLE)
A1723	assert (ran.outcome, ran.status) == ("готов", "done")
-	assert not out_of_order([item.name for item in stage_list.STAGES])
-	assert (stage_list.FILE.name, stage_list.FILE.title) == ("file", "Файл отчёта")
-	assert await stages.execute(work, time.monotonic(), (stage_list.FILE,)) is Outcome.DONE
-	assert await stage_list.FILE.run(stages.Work(committed, number, JOB_A)) is Ended.STOPPED
-	assert await stages.execute(work, time.monotonic(), (stage_list.FILE,)) is Outcome.DONE
-	assert await stages.execute(work, time.monotonic(), (stage_list.FILE,)) is Outcome.FAILED
-	assert (await files(), await file_steps(), heads) == ([], [], [stopped])
-	assert problems([stage.name for stage in STAGES]) == []
-	assert problems(names) == expected
-	assert await stages.execute(work, time.monotonic(), stage_list.STAGES) is Outcome.LATER
-	assert await stages.execute(old, 0.0, stage_list.STAGES) is Outcome.LOST
-	assert stage_list.STAGES == ()
-	assert stage_list.STAGES == ()
```

Примеры спеки (`delivery/active/spec.md`): A1711 A1712 A1713 A1714 A1715 A1716 A1717 A1718 A1719 A1720 A1721 A1722 A1723 A1724 A1725 A1726 A1727 A1728 A1729 A1730.

Привязаны к примерам: **A1711 A1712 A1713 A1714 A1715 A1716 A1717 A1718 A1719 A1720 A1721 A1722 A1723 A1724 A1725 A1726 A1727 A1728 A1729 A1730**. Остальные 129 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 129

## Откуда ожидание у утверждений без примера

| Строка дайджеста | Где | Откуда ожидаемое |
|---|---|---|
| 1–7 | `crawl_seed.py` | условия засева: аудит заведён, запись есть, очередь длиннее лимита; без них пример не судит |
| 8–13 | `crawl_stand.py` | условия стенда: запрос — только к сайту теста, задача взяла свой аудит, обрыв — именно SIGKILL |
| 14, 290, 291 | `test_audits_beat.py`, `test_watch_alerts.py`, `test_watch_returns.py` (Ч3.4) | ожидания прежние: исполнитель получает список этапов доводом (К1), проверяемое поведение — Ч3.4 |
| 34 | `test_crawl_batch.py` | Р21: пачка закрывается и на 8 МиБ копий — отметки по весу страниц, счётом в тесте |
| 35, 222 | `test_crawl_batch.py`, `test_crawl_resume.py` | К14: у дошедшего обхода конец — «сайт целиком» |
| 48–54 | `test_crawl_ending.py` | К14 и Р20: слова и вид каждого конца литералами, порядок причин; виды — те, что согласованы с Ч5.2б |
| 55 | `test_crawl_ending.py`, хост цели | канон меток, как у домена аудита: К14, слово «главная ведёт на другой сайт: хост» |
| 56–75 | `test_crawl_ending.py`, цель перенаправления | К17: цель перенаправления — выданная один раз, в счёт лимита; ожидаемый порядок — по ярусам Ч4.4 |
| 86, 87 | `test_crawl_health.py` | К16: robots.txt перечитан на границе пачки — между его запросами по десять страниц, предел пачки К5 |
| 112–115 | `test_crawl_memory.py` | К18: проба в обычный сбор не входит, по `-m slow` идёт только она |
| 116, 117, 123–126 | `test_crawl_models.py` | К2: одна ревизия под таблицей; умолчания и ограничения строки обхода |
| 127–155 | `test_crawl_models.py`, байты записи | К3 и К11: запись, прочитанная назад, равна исходной; негодная — `None`, а не отказ; ссылки копии — те же, что у тела |
| 159–169 | `test_crawl_pace.py` | К15: три плохих — вверх, десять хороших — вниз; `Retry-After` — по RFC 9110 §10.2.3: секунды и дата |
| 173 | `test_crawl_partial.py` | условие примера A1724: срок режима выходит внутри обхода, а не до него и не после |
| 200–204 | `test_crawl_resume.py` | К8, К11: страница в работе запрошена снова, хотя строки уже занимают лимит; «выдано» считает и записанные |
| 220, 221 | `test_crawl_resume.py` | К10: ответ прежней задачи лёг, пока этап ждал, — страница не запрошена в третий раз |
| 238–240 | `test_crawl_resume.py` | К5, К11 и порог сторожа Ч3.4: пачка по времени ложится и у пересбора очереди — отметка жизни свежая, снимок держит собранное |
| 241–248 | `test_crawl_resume.py` | К11: битые карты перечитаны и записаны; остановка посреди чтения страниц не теряет |
| 281–286 | `test_reports_stage.py` (Ч5.6в) | ожидания прежние, сменилось место: готовый этап «файл» переехал в `stage_list.py`, исполнитель получает его списком из одного этапа |
| 287 | `test_reports_stage.py`, A1019 (Ч5.6в) | правка Ч3.4, её же текстом: сбой этапа сперва возвращает аудит в очередь, поэтому остановку судят на последнем возврате; сообщение одно — об остановке |
| 288, 289 | `test_stage_list.py` | Р17: порядок боевого списка — «обход» до «проверок», «файл» только после них |
| 292, 293 | `test_worker_stages.py`, `test_worker_audit_run.py` | К1 и Р17: боевой список этапов в этой поставке пуст |

## Ревью рисковых мест

- Сеть наружу (`httpx`): запросы страниц — только `page_client` защиты Ч4.1б, один на обход; перед
  каждым, кроме первого, — пауза режима, `Crawl-delay` и ступень замедления (A1717, A1725). Закрытый
  robots.txt адрес не запрашивается, и ради ссылок записанной страницы тоже (A1721). Перенаправление
  на чужой сайт не читается: в строке — хост (A1724).
- Транзакция БД (`commit`, `rollback`, `transaction`): каждая запись — своя короткая транзакция под
  `hold`, ответы пачки — под `hold_answer`; попытка и отметка «в работе» фиксируются до запроса.
  Обрыв между двумя фиксациями пачки — A1715 своим SIGKILL; счёт строк и байт копий — из базы.
  Порядок замков: `hold`, `fail_step`, `take_in`; `hold_answer` до `take_in` в одной транзакции нет.
- Производительность и память: пачка закрывается на десяти страницах, 15 с или 8 МиБ копий; снимок
  очереди читается отдельным запросом и текстом; ссылки копии — порциями. Запросов к базе на
  страницу — взятие попытки и доля пачки; пути записанных и попытки читаются один раз на задачу.
  Пик — A1728:
  238–256 МиБ
  при пороге 192, замер красный: критерий — в Ч4.5б (Р22), числа — «Известные красные».
- Деньги (`/pricing`): риска нет, потому что это путь страницы в `test_crawl_stage.py`; платных
  вызовов у обхода нет.
- Безопасность (`token`, `secret`, `парол`): ключей и паролей поставка не вносит; новые ключи
  окружения — предел попыток страницы и бюджет копий, оба с умолчанием. В журнале — номер аудита,
  причина конца и счёт, адресов и текстов страниц нет.
- Что ломается тихо: обход, кончившийся раньше срока, но названный «сайт целиком», дал бы проверкам
  ложное «нет ссылок на страницу». Поэтому `whole` — только без единой другой причины
  (`test_crawl_ending.py`), а потерянные ссылки переживают продолжение (A1721).

## Исполнение рисковых путей

- `backend/migrations/versions/` — ревизия поднята, откачена и поднята снова `alembic` подпроцессом
  на своём Postgres 16 (порт на 127.0.0.1): таблица есть, после отката её нет, `alembic check` чист
  (`test_crawl_models.py`, `test_migrations.py`), at=2026-12-16T11:36:32Z.
  Под ролью migrate — джоба `stack`.

## Известные красные

- **Замер памяти A1728 красный: 238–256 МиБ при пороге 192 и пределе 256.** «Обход» в бою не
  включён: список этапов пуст. Критерий К18 переехал в Ч4.5б, в её К8, парой v0.5.10 (Р22): пока пик
  выше порога, боевой список не сливается. Порог и проба — прежние; проба идёт только по `-m slow`,
  CI её не гоняет. Замер 2026-12-16 на `9fd2adc`, контейнер с боевыми пределами, наибольший лимит
  аудита, МиБ:

  | Потолок ответа | Начало обхода: карта и очередь до пределов | Продолжение: тяжёлые страницы |
  |---|---|---|
  | по умолчанию | 256,0 | 238,1 |
  | верхний | 229,3 | 236,8 |

  Все четыре задачи дошли до конца, `oom_kill` — 0, но в первой память 31 раз упёрлась в предел:
  запаса нет. Пик считает копию целиком — главный процесс (после задачи — 61 МиБ) и процесс задачи;
  прежние 186 МиБ — один процесс без контейнера.

## Harness metrics (this shipment)

| Metric | Value |
|---|---|
| files_touched / loc_diff | 60 файлов кода и 6 документов поставки; +5276/−221 (net 5055) |
| commits | 4 до сдачи |
| time_to_accepted_spec | v0.5.9 подписана 2026-12-16T09:18:09Z, v0.5.10 после замера памяти — 2026-12-16T13:02:21Z |
| rework_after_done | 0 |
| harness_hardened | yes — стенд обхода (`crawl_stand.py`, `crawl_seed.py`), отбор долгих проб (`slow_probe.py`), страж списка этапов (`test_stage_list.py`) |
| implement_retries | n/a — красные оракулы до verify по журналу не считались |
| verify_fails_before_green | 3 — первый прогон с базой (ошибка теста и четыре выжившие порчи), контракт слоёв при переносе на основу с Ч5.2б и A1019 Ч5.6в, чьё ожидание сменила Ч3.4. Прогоны CI — в описании запроса |
| est_token_or_cost | n/a — работа по подписке, расход сессии не измерялся |

## Убрано

Исполнителем: контейнеры прогонов сняты вместе со своими томами, новых томов нет; снимки коммитов
для прогонов стёрты. Ветки переноса и бандлы прежних вершин уйдут после слияния.
