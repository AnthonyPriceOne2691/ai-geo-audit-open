"""Живой шаг 6в-4 (A190, третья строка; A550; A549; A195, первая строка; A196; A548) — своим
модулем, его зовёт `stack_oracle_up.py` (L343): заглушка канарейки на петле для трёх `up` живого
подъёма, суд строк `verify` по записи канарейки, пересоздание api и суд строк `verify --logs` и
`--journal` после третьего `up`, суд строки о хранилище journald у каждой сверки шага и ответа
поиска значений в конце. Команды
`deploy.py` и их порядок — у шага; красное — `StepError`; в строках шага — имена частей и числа,
значений нет (A183)."""

from __future__ import annotations

import json
import re
import socket
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import TYPE_CHECKING
from urllib.parse import parse_qs

from stack_oracle_check import must, root
from stack_oracle_compose import StepError

if TYPE_CHECKING:
    from stack_oracle import Run

#: Адрес заглушки — окружением процесса `up --rehearsal` (A550; `deploy.py`, `STUB_ENV`).
STUB_ENV = "DEPLOY_CANARY_URL"
#: Строки канарейки трёх `up` по номеру запроса к заглушке (спека, «Живой шаг»): ответ с
#: `"ok": true`, 401 с токеном в описании, заглушка снята.
CANARY = (
    "канарейка: доставлено",
    "канарейка: не доставлено — токен не принят",
    "канарейка: не доставлено — нет связи",
)
STAMP = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ"
#: N > 0 (L345): пустой журнал — не «чисто». Id api — от двух: в окне третьего `up` бывают
#: строки и контейнера до него, и того, что он поднял, и пересозданного шагом.
CLEAN = re.compile(r"журналы: строк просмотрено [1-9]\d*, совпадений 0")
IDS = re.compile(r"журнал api: Id прежний и новый — (?:[2-9]|[1-9]\d+)")
#: Строки `verify --logs`, которых у чистого нет (спека, Acceptance): ядро их красит само, шаг —
#: ещё раз.
BROKEN = ("журнал неполный", "строк журнала не прочитано")
KINDS = {"volume": "томов", "network": "сетей"}
#: A548: строка сразу после «сверено строк: N, красных: K» — у каждого `verify` и у сверки внутри
#: `up`, одна из двух; приговор она не меняет — шаг судит её вид и число сверок и печатает.
COUNTED = re.compile(r"сверено строк: \d+, красных: \d+")
STORED = re.compile(
    r"хранилище journald: (?:постоянное|не постоянное — журнал живёт до перезагрузки)"
)


class Stub:
    """Заглушка Telegram на петле — свой поток шага (A550). Запрос 1 — 200 и `"ok": true`, если
    путь с токеном и поля тела — те, что шлёт ядро, иначе 400: настройки `curl` проверены живьём;
    запрос 2 — 401 с токеном в описании; дальше — 503. В `asked` — по запросу имена частей не того
    вида, без значений. Строк запросов в stderr нет: в пути — токен."""

    def __init__(self, token: str, chat: str, sha: str) -> None:
        self.token, text = token, f"[ai-geo-audit] выкат {sha[:12]} прошёл"
        self.want = {"путь": f"/bot{token}/sendMessage", "chat_id": chat, "text": text}
        self.want["disable_notification"] = "true"
        self.asked: list[list[str]] = []
        self.server: HTTPServer | None = None
        self.thread: threading.Thread | None = None

    def answer(self, path: str, body: bytes) -> tuple[int, dict[str, object]]:
        form = parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True)
        got = {name: ",".join(form.get(name, [])) for name in self.want} | {"путь": path}
        wrong = [name for name, value in self.want.items() if got[name] != value]
        self.asked.append(wrong + (["поля сверх"] if set(form) - set(self.want) else []))
        if len(self.asked) == 2:
            return 401, {"ok": False, "error_code": 401, "description": f"bot {self.token}"}
        if len(self.asked) > 2:
            return 503, {"ok": False, "error_code": 503}
        if self.asked[0]:
            return 400, {"ok": False, "error_code": 400}
        return 200, {"ok": True, "result": {"message_id": 1}}

    def start(self) -> dict[str, str]:
        """Слушать на петле, порт — от системы; возвращает окружение `up` с адресом заглушки."""
        stub = self

        class Answer(BaseHTTPRequestHandler):
            timeout = 5  # запрос без тела не держит снятие заглушки

            def do_POST(self) -> None:
                size = int(self.headers.get("Content-Length") or 0)
                code, body = stub.answer(self.path, self.rfile.read(size))
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args: object) -> None:
                """Строка запроса — с токеном в пути: в stderr шага её нет."""

        self.server = HTTPServer(("127.0.0.1", 0), Answer)
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.1,), daemon=True)
        self.thread.start()
        return {STUB_ENV: f"http://127.0.0.1:{self.server.server_address[1]}"}

    def close(self) -> list[str]:
        """Снятие — на любом выходе шага и повторно (L257, L261): цикл остановлен, сокет закрыт,
        поток кончился, порт не принимает; что осталось — словами; не поднятая — пусто."""
        if self.server is None or self.thread is None:
            return []
        port = self.server.server_address[1]
        if self.thread.is_alive():
            self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        left = ["поток жив"] if self.thread.is_alive() else []
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
        except ConnectionRefusedError:
            return left
        except OSError as failure:
            return [*left, f"порт не проверен — {type(failure).__name__}"]
        return [*left, "порт принимает"]


def mismatched(stub: Stub) -> list[str]:
    """Запросы не того вида — номер и имена частей, без значений: их говорит `removed`, а на
    красном до него — снятие шага (запрос 1 не того вида краснит первый `up` раньше)."""
    asked = enumerate(stub.asked, 1)
    return [f"запрос {n} — не тот: {', '.join(parts)}" for n, parts in asked if parts]


def removed(stub: Stub) -> list[str]:
    """После второго `up`: два запроса того вида — путь с токеном и три поля тела — и заглушка
    снята: третий `up` — «нет связи». Не то — словами, без значений."""
    wrong = mismatched(stub)
    wrong += [] if len(stub.asked) == 2 else [f"запросов {len(stub.asked)}, а не 2"]
    return wrong + stub.close()


def record(rows: list[str], sha: str, *, prior: bool = False) -> list[str]:
    """A549: строка отдельного `verify` по записи канарейки — после первого `up` «доставлено —
    выкат <SHA>, <время>», после четвёртого (отказ migrate на том же SHA) — «запись прежнего
    выката <SHA>, <время>»; нет такой — словами."""
    said = f"{'запись прежнего выката' if prior else 'доставлено — выкат'} {sha[:12]}"
    line = re.compile(f"канарейка: {said}, {STAMP}")
    return [] if any(line.fullmatch(row) for row in rows) else [f"нет «канарейка: {said}, …»"]


def listed(run: Run, kind: str, label: str) -> set[str]:
    """Тома или сети машины; `ls` с кодом не 0 — красное `label` хвостом обёртки docker, а не
    пустое множество: пустое — «новых 0» у пересоздания api и «тома сняты» у уборки шага, зелёное
    при сбое."""
    try:
        return set(run.docker(kind, "ls", "-q", limit="docker").split())
    except StepError as failure:
        raise StepError(f"{label}: {failure}") from None


def recreate(run: Run, head: tuple[str, ...], images: dict[str, str], api: tuple[str, str]) -> str:
    """A196, вход: `docker compose up -d --force-recreate api` от root тем же проектом и файлами,
    что уборка шага, образы — окружением; код — первым (L275); без `run` и без новых томов и сетей
    (L220, L273, L274); Id api (`api` — имя и Id до) — новый. Возвращает новый Id: с ним
    четвёртый `up` сверяет «Id api прежний»."""
    label = "пересоздание api"
    before = {kind: listed(run, kind, label) for kind in KINDS}
    argv = (*head, "up", "-d", "--no-build", "--wait", "--force-recreate", "api")
    done = root(*argv, env=images)
    if done.returncode:
        raise StepError(f"{label}: код {done.returncode}")
    new = {kind: len(listed(run, kind, label) - before[kind]) for kind in KINDS}
    wrong = [f"новых {KINDS[kind]} {count}" for kind, count in new.items() if count]
    ident = run.docker("inspect", "--format", "{{.Id}}", api[0], limit="docker").strip()
    wrong += ["Id api прежний"] if ident == api[1] else []
    if wrong:
        raise StepError(f"{label}: {'; '.join(wrong)}")
    return ident


def clean_line(rows: list[str]) -> str:
    """`verify --logs` после третьего `up` (A195, первая строка; спека, Acceptance): «строк
    просмотрено N, совпадений 0» с N > 0 (L345), без «журнал неполный» и «строк журнала не
    прочитано»; строка — в строку шага (L34)."""
    clean = next((row for row in rows if CLEAN.fullmatch(row)), "")
    wrong = [] if clean else ["нет «журналы: строк просмотрено N, совпадений 0» с N > 0"]
    wrong += [f"есть «{head}»" for head in BROKEN if any(row.startswith(head) for row in rows)]
    if wrong:
        raise StepError(f"verify --logs: {'; '.join(wrong)}")
    return clean


def ids_line(rows: list[str]) -> str:
    """`verify --journal` после пересоздания api (A196): «журнал api: Id прежний и новый — N», N от
    двух; строка — в строку шага (L34)."""
    ids = next((row for row in rows if IDS.fullmatch(row)), "")
    if not ids:
        raise StepError("verify --journal: нет «журнал api: Id прежний и новый — N» с N от 2")
    return ids


def stored(said: list[str], checks: int) -> str:
    """A548: в выводах команд шага (`said`) сразу после каждой «сверено строк: N, красных: K» —
    строка о хранилище journald одного из двух видов, сверок — `checks`; вывод без сверки (отказ
    `up` до неё) не судится. Не то — красное числами; строки — в строку шага, каждая раз (L34)."""
    after: list[str] = []
    for text in said:
        rows = [line.split(" ", 1)[-1] for line in text.splitlines()] + [""]
        after += [rows[n + 1] for n, row in enumerate(rows[:-1]) if COUNTED.fullmatch(row)]
    wrong = [] if len(after) == checks else [f"сверок {len(after)}, а не {checks}"]
    if bad := sum(not STORED.fullmatch(row) for row in after):
        wrong.append(f"без строки того вида — {bad}")
    if wrong:
        raise StepError(f"хранилище journald: {'; '.join(wrong)}")
    return "; ".join(dict.fromkeys(after))


def no_values(done: subprocess.CompletedProcess[str]) -> None:
    """Ответ помощника `leaks` в конце шага (A183, A545): помощник отказал или нашёл — красное;
    в нём имена, самих значений нет."""
    must(done, "поиск значений")
    if (found := done.stdout.strip()) != "0":
        raise StepError(f"значения в выводе, истории или журнале хода: {found}")
