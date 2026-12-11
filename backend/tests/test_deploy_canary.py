"""Канарейка в конце удачного `up` (Ч1.6в-4, срез 1): A187, шестая строка — «`verify` →
канарейка → строка истории»; A190, третья строка, с правкой — одно сообщение «[ai-geo-audit]
выкат <12 знаков SHA> прошёл», адрес с токеном и тело — настройками `curl` через stdin, удача —
только `"ok": true`, причина словами без токена, `up` не откатывается; A549 — строка отдельного
`verify` по записи `.deploy/canary.json`, не красная; A550 — адрес заглушки только на репетиции и
только `http://127.0.0.1:<порт>`. Машина — подставной исполнитель (`deploy_fakes`), `curl` — ответ
по ключу «curl»; без сети и без настоящих процессов, кроме `git check-ignore` (L341)."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
from pathlib import Path
from typing import Any

import deploy_records as rec
import pytest
from deploy_fakes import CURL, ROOT, make_ctx, server_values, tool
from test_deploy_history import OLD, canon, deployed, history, lines, refused, seed
from test_deploy_raise import stack_ctx
from test_deploy_rehearsal import REHEARSAL
from test_deploy_up import END, GOOD, TAGGED, rows, up
from test_deploy_up_verify import other_api_image
from test_deploy_verify import fresh, unhealthy_api, verify

#: Настоящий `Popen` — до подмены `make_ctx`: `git check-ignore` имени временного файла (L341).
POPEN = subprocess.Popen
VALUES = server_values()
TOKEN, CHAT = VALUES["ALERT_TELEGRAM_BOT_TOKEN"], VALUES["ALERT_TELEGRAM_CHAT_ID"]
#: Часть токена после двоеточия — её нет нигде, и в `%`-виде адреса тоже.
TAIL = TOKEN.partition(":")[2]
TEXT = f"[ai-geo-audit] выкат {rec.SHA[:12]} прошёл"
TELEGRAM = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
#: Адрес заглушки — окружением процесса `up --rehearsal` (A550; имя — решение «рук»).
STUB_ENV, STUB = "DEPLOY_CANARY_URL", "http://127.0.0.1:18443"
DELIVERED, NOT_DELIVERED = "канарейка: доставлено", "канарейка: не доставлено — "
SKIP = "канарейка: пропуск — на репетиции нет адреса заглушки"
OFF_LOOP = f"{NOT_DELIVERED}адрес заглушки не на петле"
MISSING = f"{NOT_DELIVERED}в файле сервера нет ALERT_TELEGRAM_BOT_TOKEN или ALERT_TELEGRAM_CHAT_ID"
UNFIT = f"{NOT_DELIVERED}токен или чат не того вида"
NO_RECORD, NOT_READ = "канарейка: записи нет", "канарейка: запись не прочитана — "
COUNTED = "сверено строк: 9, красных: 0"
#: Время отправки в записи — выдумано; строка `verify` печатает его как есть.
SENT = "2026-12-09T09:00:00Z"
CURRENT = f"канарейка: доставлено — выкат {rec.SHA[:12]}, {SENT}"
PRIOR = f"канарейка: запись прежнего выката {rec.SHA[:12]}, {SENT}"
#: Метка в описании ответа и в stderr `curl`: ни её, ни токена в выводе нет.
MARK = "a190-mark"
#: Строка настроек `curl -K -`: имя и значение — в кавычках или без; имя без значения.
SETTING = re.compile(r'([a-z][a-z-]*)(?:\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^\s"]+)))?')


@pytest.fixture(autouse=True)
def no_stub(monkeypatch: pytest.MonkeyPatch) -> None:
    """Адреса заглушки в окружении нет, пока тест не задаст свой."""
    monkeypatch.delenv(STUB_ENV, raising=False)


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Сервер с нашим стеком: `up` по флагам доходит до сверки «ок» (`stack_ctx`)."""
    return stack_ctx(tmp_path, monkeypatch)


@pytest.fixture
def ci(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Машина джобы CI с нашим стеком: образы прогона — под метками SHA."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    made = stack_ctx(tmp_path, monkeypatch)
    for label in TAGGED.values():
        made.runner.images[label] = (0, rec.repo_digests())
    return made


@pytest.fixture
def bare(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Корни и подставной исполнитель: помощник канарейки — сам, без `up` (L217)."""
    made = make_ctx(tmp_path, monkeypatch)
    made.paths.deploy_dir.mkdir(mode=0o700)
    return made


@pytest.fixture
def after(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Машина после удачного выката (`fresh`): девять сверок «ок»."""
    return fresh(tmp_path, monkeypatch)


def curls(ctx: Any) -> list[int]:
    """Номера вызовов `curl` среди команд исполнителя."""
    return [at for at, (argv, _env) in enumerate(ctx.runner.calls) if argv[:1] == ("curl",)]


def settings(data: Any) -> list[tuple[str, str]]:
    """Строки настроек `curl -K -` из stdin процесса; строка не того вида — красное без её текста:
    в ней бывает токен."""
    assert isinstance(data, bytes), "настройки curl — байтами в stdin процесса"
    found = [SETTING.fullmatch(line.strip()) for line in data.decode().splitlines() if line.strip()]
    assert all(found), "строка настроек curl не того вида"
    return [(m[1], m[2] if m[2] is not None else m[3] or "") for m in found if m]


def url_of(ctx: Any, at: int) -> list[str]:
    return [value for name, value in settings(ctx.runner.stdins[at]) if name == "url"]


def canary_file(ctx: Any) -> Path:
    return Path(ctx.paths.deploy_dir, "canary.json")


def sent(sha: str = rec.SHA, delivered: bool = True, why: str | None = None) -> dict[str, Any]:
    return {"delivered": delivered, "sha": sha, "time": SENT, "why": why}


def put(ctx: Any, data: bytes | dict[str, Any], mode: int = 0o600) -> None:
    """Запись канарейки до команды — каноническая по полям или байты как есть."""
    ctx.paths.deploy_dir.mkdir(mode=0o700, exist_ok=True)
    canary_file(ctx).write_bytes(data if isinstance(data, bytes) else canon(data).encode())
    canary_file(ctx).chmod(mode)


def record(ctx: Any) -> dict[str, Any]:
    """Запись после `up`: 600, каноническая, четыре поля — SHA, время, доставлено ли, причина."""
    assert stat.S_IMODE(canary_file(ctx).stat().st_mode) == 0o600
    raw = canary_file(ctx).read_text(encoding="utf-8")
    found = json.loads(raw)
    assert raw == canon(found)
    assert set(found) == {"delivered", "sha", "time", "why"}
    return dict(found)


def everywhere(ctx: Any, log: str) -> str:
    """Вывод, журнал хода, файлы `.deploy/` и история — одним текстом."""
    files = [path for path in sorted(ctx.paths.deploy_dir.iterdir()) if path.is_file()]
    files += [history(ctx)] if history(ctx).is_file() else []
    texts = (path.read_text(encoding="utf-8", errors="replace") for path in files)
    return "\n".join([ctx.out.getvalue(), log, *texts])


def leaks(ctx: Any, log: str) -> list[str]:
    seen = everywhere(ctx, log)
    return [word for word in (TOKEN, TAIL, MARK) if word in seen]


def canary_rows(log: str) -> list[str]:
    return [row for row in rows(log) if row.startswith("канарейка")]


def failed_up(ctx: Any, answer: Any) -> tuple[str, str]:
    """`up` с ответом `curl`: код 0, строка истории «выкат», канарейка — одной строкой, `curl` —
    один раз; токена, описания ответа и stderr `curl` нигде нет; строка и журнал хода."""
    ctx.runner.answers["curl"] = answer
    code, log = up(ctx, *GOOD)
    found = canary_rows(log)
    assert (code, len(found), len(curls(ctx))) == (0, 1, 1)
    assert lines(ctx)[-1]["outcome"] == "выкат"
    assert leaks(ctx, log) == []
    return found[0], log


def test_a187_canary_after_verify_and_before_the_history_line(ctx: Any) -> None:
    """A187, шестая строка: «`verify` → канарейка → строка истории» — в момент `curl` строки
    «выкат» этого `up` в истории ещё нет; в ходе — «стек поднят, сверка — ок», «канарейка:
    доставлено», итог."""
    before = seed(ctx, deployed())
    done, ctx.runner.watch = len(ctx.runner.calls), history(ctx)
    code, log = up(ctx, *GOOD)
    at = curls(ctx)
    assert (code, len(at)) == (0, 1)
    assert ctx.runner.seen[at[0] - done] == before
    assert [(r["outcome"], r["sha"]) for r in lines(ctx)] == [("выкат", OLD), ("выкат", rec.SHA)]
    found = rows(log)
    assert found[-3:] == [END, DELIVERED, "итог: ок"]
    assert found.index(COUNTED) < found.index(END)


def test_a187_red_verify_sends_no_canary(ctx: Any) -> None:
    """A187, A540: сверка в конце `up` красная — отказ до канарейки: сообщения о выкате, который
    не сверен, нет; `curl` не зван, строки «канарейка» и записи нет."""
    ctx.runner.on_up = lambda: other_api_image(ctx)
    code, log = up(ctx, *GOOD)
    assert (code, curls(ctx), canary_rows(log)) == (1, [], [])
    assert not canary_file(ctx).exists()


def test_a190_address_and_body_only_in_the_curl_settings_on_stdin(ctx: Any) -> None:
    """A190, третья строка; безопасность 6в-4: argv — `curl -q -K -` (`-q` первым: чужой
    `.curlrc` не читается, проба П4б), без токена, чата и текста, и в окружении тоже; в stdin —
    адрес Telegram с токеном, чат и текст через `data-urlencode`, `disable_notification=true`,
    `max-time = 10`, `write-out` с кодом ответа; без `parse_mode`, `verbose` и трассы; предел
    исполнителя больше 10 с — первым срабатывает предел `curl` (L217)."""
    code, _log = up(ctx, *GOOD)
    at = curls(ctx)
    assert (code, len(at)) == (0, 1)
    argv, env = ctx.runner.calls[at[0]]
    assert argv == CURL
    shown = " ".join([*argv, *env.values()])
    assert [word for word in (TOKEN, TAIL, CHAT, "выкат") if word in shown] == []
    data, pairs = ctx.runner.stdins[at[0]], settings(ctx.runner.stdins[at[0]])
    assert url_of(ctx, at[0]) == [TELEGRAM]
    assert {("data-urlencode", f"chat_id={CHAT}"), ("data-urlencode", f"text={TEXT}")} <= set(pairs)
    assert any(n.startswith("data") and v == "disable_notification=true" for n, v in pairs)
    assert ("max-time", "10") in pairs
    assert [n for n, v in pairs if n == "write-out" and "%{http_code}" in v] == ["write-out"]
    assert b"parse_mode" not in data
    assert not {"verbose", "trace", "trace-ascii"} & {name for name, _value in pairs}
    assert ctx.runner.timeouts[at[0]] > 10


@pytest.mark.parametrize(
    "body",
    [
        pytest.param('{"ok":false,"description":"a190-mark"}', id="ok-false"),
        pytest.param('{"ok":"true"}', id="ok-string"),
        pytest.param('{"ok":1}', id="ok-one"),
        pytest.param('[{"ok":true}]', id="list"),
        pytest.param('{"result":{"message_id":1}}', id="no-ok"),
        pytest.param("<html>a190-mark</html>", id="proxy-page"),
        pytest.param("<html>\n<body>a190-mark</body>\n</html>", id="proxy-page-lines"),
        pytest.param("[" * 100_000, id="deep-nesting"),
        pytest.param("", id="empty"),
    ],
)
def test_a190_delivered_only_with_ok_true(ctx: Any, body: str) -> None:
    """A190: удача — только тело JSON с `"ok": true`; ответ 200 без него — «не доставлено —
    ответ 200 без ok»: посредник на пути к Telegram может ответить 200 своей страницей, и в
    несколько строк — код ответа в последней; тело глубже предела разбора JSON — тоже."""
    line, _log = failed_up(ctx, (0, f"{body}\n200"))
    assert line == f"{NOT_DELIVERED}ответ 200 без ok"
    assert (record(ctx)["delivered"], record(ctx)["why"]) == (False, "ответ 200 без ok")


@pytest.mark.parametrize(
    ("status", "why"),
    [
        (400, "чат или текст не приняты"),
        (401, "токен не принят"),
        (403, "бота нет в чате"),
        (404, "адрес или токен не того бота"),
        (429, "слишком часто"),
        (500, "ответ 500 без ok"),
        (502, "ответ 502 без ok"),
    ],
)
def test_a190_reason_in_words_by_the_answer_code(ctx: Any, status: int, why: str) -> None:
    """A190: причина словами по коду ответа, иной код — «ответ <код> без ok»; описание ответа с
    токеном и меткой не печатается — ни в выводе, ни в журнале хода, ни в записи, ни в истории;
    запись — «не доставлено» с той же причиной; `up` — код 0, строка «выкат»."""
    body = json.dumps({"ok": False, "error_code": status, "description": f"{MARK} {TOKEN}"})
    line, _log = failed_up(ctx, (0, f"{body}\n{status}"))
    assert line == f"{NOT_DELIVERED}{why}"
    assert (record(ctx)["delivered"], record(ctx)["why"]) == (False, why)


@pytest.mark.parametrize(
    ("exit_code", "why"), [(28, "нет ответа за 10 с"), (7, "нет связи"), (6, "нет связи")]
)
def test_a190_reason_in_words_by_the_curl_code(ctx: Any, exit_code: int, why: str) -> None:
    """A190: нет ответа за 10 с — код `curl` 28, нет связи — 7 (проба П4) и 6, имя не разрешилось
    (справка `curl`); stderr `curl` с адресом, токеном и меткой не печатается."""
    err = f"curl: ({exit_code}) {MARK} https://api.telegram.org/bot{TOKEN}/sendMessage"
    line, _log = failed_up(ctx, (exit_code, "\n000", err))
    assert line == f"{NOT_DELIVERED}{why}"


@pytest.mark.parametrize(
    ("answer", "said"),
    [
        pytest.param((35, "\n000", f"curl: (35) {MARK} bot{TOKEN}"), "", id="other-code"),
        pytest.param(
            tool.TimedOutError("curl -q: не уложилась в 15 с — повторить позже"),
            "нет ответа за 10 с",
            id="runner-limit",
        ),
        pytest.param(
            tool.RefusedError("curl -q: не запустилась (No such file or directory)"),
            "",
            id="no-curl",
        ),
        pytest.param((0, ""), "", id="no-status-line"),
    ],
)
def test_a190_other_curl_failures_are_not_delivered(ctx: Any, answer: Any, said: str) -> None:
    """A190: иной код `curl`, предел исполнителя, `curl`, что не запустился, и вывод без строки
    кода ответа — тоже «не доставлено — …», `up` не откатывается; предел исполнителя — «нет
    ответа за 10 с»."""
    line, _log = failed_up(ctx, answer)
    assert line.startswith(NOT_DELIVERED) and line.endswith(said)


def test_a190_canary_record_not_written_does_not_stop_up(
    ctx: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A190 (сверх спеки): запись `.deploy/canary.json` не легла — сообщение ушло, `up` не
    откатывается: код 0, строка истории «выкат», строка о доставке в ходе."""
    write = tool.Files.write

    def failing(self: Any, path: Path, data: bytes, *, mode: int = 0o600) -> None:
        if Path(path).name == "canary.json":
            raise OSError(28, "No space left on device")
        write(self, path, data, mode=mode)

    monkeypatch.setattr(tool.Files, "write", failing)
    code, log = up(ctx, *GOOD)
    assert (code, lines(ctx)[-1]["outcome"]) == (0, "выкат")
    assert [row for row in canary_rows(log) if row.startswith(DELIVERED)] != []


def test_a190_helper_delivers_values_of_their_form(bare: Any) -> None:
    """A190, помощник канарейки сам (L217): значения своего вида — один `curl`, «канарейка:
    доставлено», запись «доставлено» с SHA выката."""
    assert tool.canary(bare, rec.SHA, VALUES, False) == DELIVERED
    assert len(curls(bare)) == 1
    found = record(bare)
    assert (found["sha"], found["delivered"], found["why"]) == (rec.SHA, True, None)


@pytest.mark.parametrize("name", ["ALERT_TELEGRAM_BOT_TOKEN", "ALERT_TELEGRAM_CHAT_ID"])
def test_a190_missing_token_or_chat_is_not_sent(bare: Any, name: str) -> None:
    """A190 (In scope 1): нет имени в файле сервера — «не доставлено — в файле сервера нет …»,
    `curl` не зван; через `up` случай не дойдёт — compose требует оба имени (`:?`)."""
    values = {key: value for key, value in VALUES.items() if key != name}
    assert (tool.canary(bare, rec.SHA, values, False), curls(bare)) == (MISSING, [])


@pytest.mark.parametrize(
    ("name", "value"),
    [
        pytest.param("ALERT_TELEGRAM_BOT_TOKEN", f"{TOKEN}\n", id="token-newline-at-end"),
        pytest.param(
            "ALERT_TELEGRAM_BOT_TOKEN", f'{TOKEN}\nurl = "http://127.0.0.1:9/"', id="token-line"
        ),
        pytest.param("ALERT_TELEGRAM_BOT_TOKEN", f'{TOKEN}"', id="token-quote"),
        pytest.param("ALERT_TELEGRAM_BOT_TOKEN", f"{TOKEN} x", id="token-space"),
        pytest.param("ALERT_TELEGRAM_BOT_TOKEN", TAIL, id="token-no-number"),
        pytest.param("ALERT_TELEGRAM_BOT_TOKEN", f"{TOKEN.partition(':')[0]}:", id="token-no-tail"),
        pytest.param("ALERT_TELEGRAM_BOT_TOKEN", f"{chr(0x661) * 7}:{TAIL}", id="token-digits"),
        pytest.param("ALERT_TELEGRAM_CHAT_ID", f"{CHAT}\n", id="chat-newline-at-end"),
        pytest.param("ALERT_TELEGRAM_CHAT_ID", f'{CHAT}"', id="chat-quote"),
        pytest.param("ALERT_TELEGRAM_CHAT_ID", "12.5", id="chat-fraction"),
        pytest.param("ALERT_TELEGRAM_CHAT_ID", "--100", id="chat-two-minuses"),
        pytest.param("ALERT_TELEGRAM_CHAT_ID", "chat", id="chat-word"),
        pytest.param("ALERT_TELEGRAM_CHAT_ID", chr(0x661) * 3, id="chat-digits"),
    ],
)
def test_a190_value_not_of_its_form_is_not_sent(bare: Any, name: str, value: str) -> None:
    """A190, безопасность 6в-4: токен — «<цифры>:<буквы, цифры, `_`, `-`>», чат — целое, цифры
    ASCII, как у проверки приложения; иное в настройки `curl` не идёт — перевод строки дописал бы
    свою строку настроек: «не доставлено — токен или чат не того вида», без значения; `curl` не
    зван; запись — «не доставлено», значений в ней нет."""
    line = tool.canary(bare, rec.SHA, VALUES | {name: value}, False)
    assert (line, curls(bare)) == (UNFIT, [])
    found = record(bare)
    assert (found["delivered"], found["why"]) == (False, UNFIT.removeprefix(NOT_DELIVERED))
    raw = canary_file(bare).read_text(encoding="utf-8")
    assert [word for word in (TOKEN, TAIL, CHAT) if word in raw] == []


def test_a549_record_600_canonical_without_values_temp_name_ignored(
    ctx: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A549: запись `.deploy/canary.json` — 600, каноническая, SHA выката, время отправки,
    «доставлено», причины нет; токена и чата в ней нет; временный файл записи — в `.deploy/`, имя
    под игнором дерева сервиса (`git check-ignore`, L341)."""
    moved: list[tuple[Path, Path]] = []
    replace = os.replace

    def spy(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
        moved.append((Path(source), Path(target)))
        replace(source, target)

    monkeypatch.setattr(os, "replace", spy)
    assert up(ctx, *GOOD)[0] == 0
    found = record(ctx)
    assert (found["sha"], found["delivered"], found["why"]) == (rec.SHA, True, None)
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", found["time"])
    raw = canary_file(ctx).read_text(encoding="utf-8")
    assert [word for word in (TOKEN, TAIL, CHAT) if word in raw] == []
    temp = [source for source, target in moved if target.name == "canary.json"]
    assert [path.parent for path in temp] == [ctx.paths.deploy_dir]
    monkeypatch.setattr(subprocess, "Popen", POPEN)
    argv = ["git", "-C", str(ROOT), "check-ignore", "--no-index", "-q", f".deploy/{temp[0].name}"]
    assert subprocess.run(argv, capture_output=True, check=False).returncode == 0


def test_a549_no_record_line_in_the_verify_inside_up(ctx: Any) -> None:
    """План, «Порядок строк»: в сверке внутри `up` строки по записи нет — она показала бы прежнюю
    запись перед новой канарейкой; строка «канарейка» одна — после «стек поднят, сверка — ок»;
    запись — нового выката."""
    seed(ctx, deployed())
    put(ctx, sent(sha=OLD))
    code, log = up(ctx, *GOOD)
    assert (code, canary_rows(log)) == (0, [DELIVERED])
    assert rows(log)[-3:] == [END, DELIVERED, "итог: ок"]
    assert record(ctx)["sha"] == rec.SHA


def test_a549_no_record_is_said_and_not_red(after: Any) -> None:
    """A549: записи нет — «канарейка: записи нет» после «сверено строк»; строка не красная: код 0,
    число сверенных строк прежнее."""
    code, log = verify(after)
    found = rows(log)
    assert (code, found[-2:]) == (0, [NO_RECORD, "итог: ок"])
    assert found.index(COUNTED) < found.index(NO_RECORD)


@pytest.mark.parametrize(
    ("made", "line"),
    [
        pytest.param(sent(), CURRENT, id="delivered"),
        pytest.param(
            sent(delivered=False, why="токен не принят"),
            f"{NOT_DELIVERED}токен не принят; выкат {rec.SHA[:12]}, {SENT}",
            id="not-delivered",
        ),
    ],
)
def test_a549_current_record_line(after: Any, made: dict[str, Any], line: str) -> None:
    """A549: запись текущая — последняя строка истории «выкат» с SHA записи: «доставлено — выкат
    <SHA>, <время>» или «не доставлено — <причина>; выкат <SHA>, <время>»."""
    seed(after, deployed(), deployed(rec.SHA))
    put(after, made)
    code, log = verify(after)
    assert (code, rows(log)[-2:]) == (0, [line, "итог: ок"])


@pytest.mark.parametrize(
    "tail",
    [
        pytest.param([refused(OLD)], id="refusal-other-sha"),
        pytest.param([refused(rec.SHA)], id="refusal-same-sha"),
        pytest.param([deployed(OLD)], id="deploy-other-sha"),
        pytest.param([refused(rec.SHA, "обрыв")], id="break"),
    ],
)
def test_a549_record_of_a_prior_deploy(after: Any, tail: list[dict[str, Any]]) -> None:
    """A549 (решение ведущей 2026-12-08, [М10]): последняя строка истории не «выкат» с SHA записи
    — «отказ» с другим SHA или с тем же при повторе, «выкат» другого SHA, «обрыв» — «канарейка:
    запись прежнего выката <SHA>, <время>»."""
    seed(after, deployed(rec.SHA), *tail)
    put(after, sent())
    code, log = verify(after)
    assert (code, rows(log)[-2:]) == (0, [PRIOR, "итог: ок"])


@pytest.mark.parametrize(
    ("raw", "mode"),
    [
        pytest.param(None, 0o600, id="no-history"),
        pytest.param(canon(deployed()).encode(), 0o644, id="history-wider-than-600"),
        pytest.param(b"not json\n", 0o600, id="history-not-json"),
    ],
)
def test_a549_without_a_read_history_the_line_by_the_record(
    after: Any, raw: bytes | None, mode: int
) -> None:
    """A549: истории нет или она не прочитана — строка по записи без сверки; `verify` историю не
    судит — код 0."""
    if raw is not None:
        seed(after, raw=raw, mode=mode)
    put(after, sent())
    code, log = verify(after)
    assert (code, rows(log)[-2:]) == (0, [CURRENT, "итог: ок"])


GOOD_RECORD = sent()


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(b"not json\n", id="not-json"),
        pytest.param(canon({k: v for k, v in GOOD_RECORD.items() if k != "why"}), id="no-why"),
        pytest.param(canon(GOOD_RECORD | {"extra": 1}), id="extra-key"),
        pytest.param(canon(GOOD_RECORD | {"sha": rec.SHA[:12]}), id="short-sha"),
        pytest.param(canon(GOOD_RECORD | {"sha": rec.SHA.upper()}), id="upper-sha"),
        pytest.param(canon(GOOD_RECORD | {"time": "2026-12-09 09:00:00"}), id="time-form"),
        pytest.param(canon(GOOD_RECORD | {"delivered": "true"}), id="delivered-string"),
        pytest.param(canon(GOOD_RECORD | {"delivered": 1}), id="delivered-one"),
        pytest.param(canon(GOOD_RECORD | {"why": 5}), id="why-number"),
        pytest.param(canon(GOOD_RECORD | {"why": "токен не принят"}), id="delivered-with-why"),
        pytest.param(canon(GOOD_RECORD | {"delivered": False}), id="not-delivered-no-why"),
        pytest.param(
            canon(GOOD_RECORD | {"delivered": False, "why": "нет связи\nкрасное"}), id="why-newline"
        ),
        pytest.param(json.dumps(GOOD_RECORD, indent=1) + "\n", id="not-canonical"),
        pytest.param(canon(GOOD_RECORD)[:-1], id="no-newline-at-end"),
        pytest.param(canon(GOOD_RECORD) * 2, id="two-records"),
        pytest.param(f"[{canon(GOOD_RECORD)[:-1]}]\n", id="list"),
        pytest.param(b"\xff\xfe\n", id="not-utf8"),
        pytest.param(b"", id="empty"),
    ],
)
def test_a549_record_not_of_its_form_is_said_not_read(after: Any, raw: bytes | str) -> None:
    """A549: запись не того вида — «канарейка: запись не прочитана — <причина>»; строка не
    красная: код 0, число сверенных строк прежнее."""
    seed(after, deployed(rec.SHA))
    put(after, raw if isinstance(raw, bytes) else raw.encode())
    code, log = verify(after)
    found = rows(log)
    assert (code, found[-1], COUNTED in found) == (0, "итог: ок", True)
    assert found[-2].startswith(NOT_READ)


@pytest.mark.parametrize("kind", ["wider-than-600", "link", "directory"])
def test_a549_record_not_a_600_file_is_said_not_read(after: Any, kind: str) -> None:
    """A549: права шире 600 — «запись не прочитана — права шире 600 …»; ссылка и каталог на месте
    записи — тоже «не прочитана»; код 0."""
    seed(after, deployed(rec.SHA))
    if kind == "wider-than-600":
        put(after, sent(), mode=0o644)
    elif kind == "link":
        put(after, sent())
        canary_file(after).rename(after.paths.deploy_dir / "elsewhere.json")
        canary_file(after).symlink_to(after.paths.deploy_dir / "elsewhere.json")
    else:
        after.paths.deploy_dir.mkdir(mode=0o700, exist_ok=True)
        canary_file(after).mkdir(mode=0o700)
    code, log = verify(after)
    found = rows(log)
    assert (code, found[-1]) == (0, "итог: ок")
    assert found[-2].startswith(NOT_READ)
    if kind == "wider-than-600":
        assert "права шире 600" in found[-2]


def test_a549_red_verify_keeps_its_verdict_and_count(after: Any) -> None:
    """A549: при красной сверке строка по записи та же, приговор и число сверенных строк — сверки:
    код 1, «красных: 1», итог — отказ по здоровью."""
    unhealthy_api(after)
    seed(after, deployed(rec.SHA))
    put(after, sent())
    code, log = verify(after)
    found = rows(log)
    assert (code, found[-2]) == (1, CURRENT)
    assert found[-1] == "итог: отказ — сверка красная: здоровье — нужен `up` или разбор"
    assert found.index("сверено строк: 9, красных: 1") < found.index(CURRENT)


def test_a549_refused_up_of_the_same_sha_leaves_the_prior_record(ctx: Any) -> None:
    """A549 ([М10]): удачный `up`, затем `up` того же SHA, что отказал после изменений (упал
    разовый migrate), — канарейки у него нет; `verify` — «запись прежнего выката» по записи
    первого: последняя строка истории — «отказ» с тем же SHA (как четвёртый `up` живого шага)."""
    assert up(ctx, *GOOD)[0] == 0
    first = record(ctx)
    ctx.runner.answers["run migrate"] = (1, "", rec.RUN_MIGRATE_FAILED)
    assert up(ctx, *GOOD)[0] == 1
    found = [(row["outcome"], row["sha"]) for row in lines(ctx)]
    assert found == [("выкат", rec.SHA), ("отказ", rec.SHA)]
    assert len(curls(ctx)) == 1 and record(ctx) == first
    _code, log = verify(ctx)
    line = f"канарейка: запись прежнего выката {rec.SHA[:12]}, {first['time']}"
    assert line in rows(log)


def test_a550_rehearsal_sends_to_the_stub_on_the_loop(
    ci: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A550: `up --rehearsal` с адресом заглушки в окружении — канарейка на заглушку:
    `<адрес>/bot<токен>/sendMessage`, «канарейка: доставлено»."""
    monkeypatch.setenv(STUB_ENV, STUB)
    code, log = up(ci, *REHEARSAL)
    at = curls(ci)
    assert (code, len(at), canary_rows(log)) == (0, 1, [DELIVERED])
    assert url_of(ci, at[0]) == [f"{STUB}/bot{TOKEN}/sendMessage"]


@pytest.mark.parametrize(
    "address", [STUB, "http://example.invalid:1/a550-mark"], ids=["loop", "off-loop"]
)
@pytest.mark.parametrize("actions", [None, "true"], ids=["laptop", "ci-without-flag"])
def test_a550_stub_address_without_rehearsal_is_not_read(
    ctx: Any, monkeypatch: pytest.MonkeyPatch, actions: str | None, address: str
) -> None:
    """A550: вне репетиции адрес заглушки из окружения не читается — и на машине CI без
    `--rehearsal`, и не на петле: только Telegram, «доставлено»."""
    if actions is None:
        monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    else:
        monkeypatch.setenv("GITHUB_ACTIONS", actions)
    monkeypatch.setenv(STUB_ENV, address)
    code, log = up(ctx, *GOOD)
    at = curls(ctx)
    assert (code, len(at), canary_rows(log)) == (0, 1, [DELIVERED])
    assert url_of(ctx, at[0]) == [TELEGRAM]


def test_a550_rehearsal_without_the_stub_skips_without_curl(ci: Any) -> None:
    """A550: репетиция без адреса заглушки — сообщения нет: «канарейка: пропуск — на репетиции
    нет адреса заглушки», `curl` не зван — токен файла репетиции в Telegram не уходит; `up` —
    код 0, строка «выкат»."""
    code, log = up(ci, *REHEARSAL)
    assert (code, curls(ci), canary_rows(log)) == (0, [], [SKIP])
    assert lines(ci)[-1]["outcome"] == "выкат"


def test_a550_rehearsal_stub_off_the_loop_via_up(ci: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A550: `up --rehearsal` с адресом не на петле — «не доставлено — адрес заглушки не на
    петле», `curl` не зван, адреса нет ни в выводе, ни в журнале, ни в записи."""
    monkeypatch.setenv(STUB_ENV, "http://a550-mark@127.0.0.1:18443")
    code, log = up(ci, *REHEARSAL)
    assert (code, curls(ci), canary_rows(log)) == (0, [], [OFF_LOOP])
    assert "a550-mark" not in everywhere(ci, log)


@pytest.mark.parametrize(
    "address",
    [
        "http://127.0.0.2:18443",
        "http://localhost:18443",
        "https://127.0.0.1:18443",
        "http://127.0.0.1",
        "http://127.0.0.1:0",
        "http://127.0.0.1:65536",
        "http://127.0.0.1:18443/a550",
        "http://127.0.0.1:18443?a550",
        "http://a550@127.0.0.1:18443",
        "http://:a550@127.0.0.1:18443",
        "http://@127.0.0.1:18443",
        "http://127.0.0.1:18443@a550",
        "http://[::1]:18443",
        "http://[::1/",
        "http://[a550]:1/",
        "http://127.0.0.1:18443\n",
        " http://127.0.0.1:18443",
    ],
)
def test_a550_stub_address_off_the_loop_is_refused_without_it(
    bare: Any, monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    """A550; L208, L209: на репетиции адрес заглушки — только `http://127.0.0.1:<порт>`, порт от 1
    до 65535, без пути, учётных данных и иного хоста; иначе «не доставлено — адрес заглушки не на
    петле» без адреса, `curl` не зван. Разбор — без исключения наружу: кривой хост в скобках
    `urlsplit` отдаёт `ValueError` со значением (L209), пустое имя — не `None` (L208)."""
    monkeypatch.setenv(STUB_ENV, address)
    assert (tool.canary(bare, rec.SHA, VALUES, True), curls(bare)) == (OFF_LOOP, [])
    assert address.strip() not in canary_file(bare).read_text(encoding="utf-8")
