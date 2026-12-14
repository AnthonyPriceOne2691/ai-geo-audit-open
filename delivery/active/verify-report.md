# Verify report — ch1-09a-pass-rights-session

**Verifier:** agent:lead-session — приёмка по слову владельца 2026-12-14 (новый режим): тесты, CI
и одно чтение рискованной части; числа прогонов, итог чтения и решения — строкой в описании PR.

**asserts_reviewed_by:** deferred (reason=дайджест ниже ждёт чтения ведущей)

## Verdict

- [ ] READY FOR HANDOFF

## Assertion digest (ревью ожиданий, не кода)

База: `ch1-08a-draft` · сгенерировано `assert_digest.sh`

Новых/изменённых утверждений: **95**, из них без ссылки на пример спеки:
**11**. Вопрос к каждому непривязанному один: **откуда взято ожидаемое
значение — из спеки или придумано под реализацию?**

```
-	assert sorted(body["paths"]) == SCHEMA_PATHS
-	assert own == [{"type": "apiKey", "in": "header", "name": "X-Access-Token"}]
-	assert (response.status_code, response.json()) == (404, probes.sample("not-found")["body"])
-	assert response.headers.get("x-probe-kept") == "kept-1"
-	assert (len(contract.KINDS), set(contract.KINDS)) == (10, ids)  # пара A58 «а», на подписи
A652	assert (response.status_code, response.json()) == (200, {"right": right})
A652	assert [f"{right}:{authtools.EMAILS[who]}"] == probes.CALLS
A652	assert authtools.refused(response, "permission") == []
A652	assert response.json()["detail"] == no_right(right)
A652	assert probes.CALLS == []
A652	assert (response.status_code, response.json()) == (200, {"visitor": authtools.EMAILS[who]})
A654	assert authtools.refused(response, "change-password") == []
A654	assert probes.CALLS == []
A659	assert {"permission", "change-password"} <= ids
A659	assert (permission["status"], permission["headers"]) == (
A659	assert {k: v for k, v in permission["body"].items() if k != "detail"} == {
A659	assert re.fullmatch(permission["detail_pattern"], no_right("keys"))
A659	assert re.fullmatch(permission["detail_pattern"], permission["body"]["detail"])
A659	assert not re.fullmatch(permission["detail_pattern"], "Нет права на это действие")
A659	assert (change["status"], change["headers"], change["body"]) == (
A659	assert authtools.refused(refused, "permission") == []
A659	assert authtools.refused(flagged, "change-password") == []
-	assert (dev.findings, dev.routes, dev.requests) == ([], 7, 20)
-	assert (prod.findings, prod.routes, prod.requests) == ([], 4, 8)
-	assert MOMENT.fullmatch(value), value
A650	assert response.status_code == 200
A650	assert set(response.json()) == ME_KEYS
A650	assert response.json() == {
A650	assert states == ["idle"]
A651	assert rights == {"u": ["keys"], "m": ["settings"]}[who]
A651	assert sorted(str(r) for r, answer in probed.items() if answer.status_code == 200) == rights
A651	assert {r: problems for r, problems in refused.items() if r not in rights and problems} == {}
A654	assert response.status_code == 200
A654	assert response.json()["must_change_password"] is True
A660	assert response.status_code == 200
A660	assert set(response.json()) == {"pass"}
A660	assert set(given) == {"token", "expires_at", "session_ends_at"}
A660	assert given["token"] != sent["X-Access-Token"]
A660	assert read_pass(given["token"]).user_id == accounts["a"].id
A660	assert before + hour <= moment_of(given["expires_at"]) <= after + hour
A660	assert moment_of(given["session_ends_at"]) == entry + timedelta(hours=12)
A660	assert still.status_code == 200
A661	assert response.status_code == 200
A661	assert (moment_of(given["expires_at"]), moment_of(given["session_ends_at"])) == (end, end)
A662	assert (await http.post(LOGOUT, headers=sent)).status_code == 204
A662	assert authtools.refused(response, "signed-out") == []
A662	assert "pass" not in response.json()
A663	assert (out.status_code, out.content) == (204, b"")
A663	assert authtools.refused(first, "signed-out") == []
A663	assert authtools.refused(second, "signed-out") == []
A663	assert user.session_epoch == epoch + 1
A663	assert await entries() == [("logout", mark, mark, {"address": authtools.AD1})]
A663	assert fresh.status_code == 200
A664	assert first.status_code == 204
A664	assert authtools.refused(second, "signed-out") == []
A664	assert await authtools.epoch_of(committed, user) == epoch + 1
A664	assert [e[0] for e in await entries()] == ["logout"]
A686	assert waiting == 2
A686	assert sorted(a.status_code for a in answers) == [204, 403]
A686	assert authtools.refused(refused, "signed-out") == []
A686	assert await authtools.epoch_of(committed, user) == epoch + 1
A686	assert [e[0] for e in await entries()] == ["logout"]
A653	assert authtools.refused(response, "signed-out") == []
A653	assert probes.CALLS == []
A653	assert value not in err
A653	assert said, err[-1500:]
A653	assert any(authtools.mentions(message, number) for message in said), said
A655	assert (response.status_code, response.json()["kind"]) == (500, "internal")
A655	assert number in response.json()["detail"]
A655	assert probes.CALLS == []
A655	assert [(r["request_id"], bool(r.get("exc"))) for r in errors] == [(number, True)]
-	assert (response.status_code, response.json()) == (200, {"visitor": "a@example.test"})
-	assert probes.CALLS == ["a@example.test"]
A656	assert declared(create_app()) == []
A656	assert declared(app) == [
A657	assert oracle(create_app(), EXCEPTIONS) == []
A657	assert EXCEPTIONS == {
A657	assert oracle(app, EXCEPTIONS) == ["исключение лишнее: keys"]
A657	assert oracle(create_app(), fewer) == ["право без маршрута: costs"]
A658	assert {"/api/health", "/api/auth/me"} <= set(walked)
A658	assert changed == []
A658	assert changed == ["/api/probe/walk/writes"]
A687	assert {file.split("/")[1] for file in files} == {"src", "migrations"}
A687	assert {"backend/src/ai_geo_audit/access/models.py"} <= files
A687	assert guard(texts, LISTED) == []
A687	assert [(f.file, f.line, f.function) for f in found] == [
A687	assert guard([*modules(), (PROBE_PATH, PROBE)], LISTED) == [
A687	assert guard(modules(), listed) == [
A665	assert {what: run.stderr[-800:] for what, run in runs.items() if run.returncode} == {}
A665	assert (head, found, below, head_again) == (ACTIONS_REVISION, [], BEFORE, ACTIONS_REVISION)
A665	assert entries == {
A665	assert down.returncode != 0
A665	assert REFUSED in down.stderr, down.stderr[-1500:]
A665	assert (head, kept) == (ACTIONS_REVISION, ["logout"])
-	expect([error.kind, error.message, error.refusal, error.status]).toEqual([
```

Примеры спеки (`delivery/active/spec.md`): A650 A651 A652 A653 A654 A655 A656 A657 A658 A659 A660 A661 A662 A663 A664 A665 A666 A667 A668 A669 A670 A671 A672 A673 A674 A675 A676 A677 A678 A679 A680 A681 A682 A683 A684 A685 A686 A687 A688.

Привязаны к примерам: **A650 A651 A652 A653 A654 A655 A656 A657 A658 A659 A660 A661 A662 A663 A664 A665 A686 A687**. Остальные 11 — нет.

Читать нужно **только строки с `-` в первой колонке**: их ожидание
ничем не подписано. Подпись: `asserts_reviewed_by: human:… at=…`.
Старый тест, чьё ожидание поменял пример этой спеки, называет в метке и номер нового — прежний к ней не привязывает.

asserts_without_example: 11

## Исполнение рисковых путей

- `backend/migrations/versions/` — ревизия `0013` исполнена на своём Postgres 16 (образ — пин CI,
  порт на 127.0.0.1) тестами A665: `pytest tests/test_journal_actions.py tests/test_migrations.py`
  со своим `TEST_DATABASE_URL`; увидел подъём, откат на пустом журнале и отказ отката словами при
  записи нового действия — зелёный прогон вершины 526 из 526, at=2026-12-14T10:38:32Z.
- `backend/src/ai_geo_audit/api/` — живой сервер: `python -m ai_geo_audit.api` подпроцессом на
  настоящем сокете, тест A55 `tests/test_api_live.py`; увидел ответы, вывод нашего формата и
  остановку по `SIGTERM` — дополнительный набор 356 из 356, at=2026-12-14T10:40:01Z.
