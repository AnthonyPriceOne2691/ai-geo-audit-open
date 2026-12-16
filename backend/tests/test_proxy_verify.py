"""`verify --proxy` на машине (6б; вторые строки A199–A206 и A210): откуда пробы берут журналы,
страницу, образец отказа и пароль. Модуль `deploy/proxy_verify.py` — против подставного прокси на
петле; журнал прокси — файл, журналы web и api — ответы `journalctl`, страница — ответ `docker
exec`. Суд самих проб держит `test_proxy_probes.py`."""

from __future__ import annotations

import importlib
import os
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
import test_deploy_verify as deploy_verify
import test_proxy_install as base
import test_proxy_probes as fake_proxy
from deploy_fakes import ROOT, tool

#: Запрос сотрудника до начала проб: его строка в журналах пробам не нужна.
EARLIER = "1.0 203.0.113.50 GET /api/health 429 0 0.001 " + "e" * 32


def verify() -> ModuleType:
    """Модуль сверки — из папки скрипта выката; нет модуля — падает тест, а не сбор."""
    return importlib.import_module("proxy_verify")


class Host:
    """Машина с установленным прокси: команды отвечают журналами подставного прокси. Файл журнала
    прокси дописывается тем, что подставной прокси записал к моменту чтения."""

    def __init__(self, tmp_path: Path, fake: fake_proxy.Stand) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.codes: dict[str, int] = {}
        self.fake, self.stand = fake.fake, fake
        self.page = fake_proxy.PAGE
        places = importlib.import_module("proxy_site").Places
        self.places = places(
            site=tmp_path / "site",
            enabled=tmp_path / "enabled",
            snippet=tmp_path / "snippet",
            passwords=tmp_path / "passwords",
            plain=tmp_path / "plain",
        )
        self.places.site.write_text("прокси\n", encoding="utf-8")
        self.places.enabled.symlink_to(self.places.site)
        self.places.passwords.write_text(f"ai-geo-audit:{base.BCRYPT}\n", encoding="utf-8")
        self.places.passwords.chmod(0o640)
        self.places.plain.write_text(f"{fake_proxy.PASSWORD}\n", encoding="utf-8")
        self.access = tmp_path / "access.log"
        self.access.write_text(f"{EARLIER}\n", encoding="utf-8")
        self.lags = 0

    def lag(self) -> None:
        """Пауза до чтения: к её концу журналы дописаны."""
        self.lags += 1
        with self.access.open("a", encoding="utf-8") as log:
            while self.fake.proxy:
                log.write(self.fake.proxy.pop(0) + "\n")

    def run(self, argv: tuple[str, ...], **_kw: Any) -> base.Ran:
        self.calls.append(tuple(argv))
        if argv[0] == "nginx":
            return base.Ran(0, "# configuration file /etc/nginx/nginx.conf:\nuser www-data;\n")
        if argv[0] == "htpasswd":
            return base.Ran(3)
        if argv[:2] == ("docker", "exec"):
            return base.Ran(self.codes.get("docker", 0), self.page.decode())
        assert argv[0] == "journalctl", argv
        tag = argv[argv.index("-t") + 1]
        lines = {"ai-geo-audit-web": self.fake.web, "ai-geo-audit-api": self.fake.api}[tag]
        return base.Ran(self.codes.get(tag, 0), "".join(f"{line}\n" for line in lines))

    def rows(self) -> list[Any]:
        commands = importlib.import_module("proxy_commands")
        work = commands.Work(
            kit=commands.Kit(places=self.places),
            runner=self,
            say=lambda _line: None,
            clone=ROOT,
            backup=self.access.parent,
            uid=os.getuid(),
            site=fake_proxy.SITE,
            port="18100",
        )
        probe = self.stand.probe
        eyes = verify().Eyes(
            target=lambda _site: probe.target,
            direct=lambda _site, _port: fake_proxy.direct,
            access=self.access,
            lag=self.lag,
            pace=probe.pace,
            shake=probe.shake,
            sleep=probe.sleep,
            now=probe.now,
        )
        found: list[Any] = verify().rows(work, eyes)
        return found

    def red(self) -> list[str]:
        return [row.text for row in self.rows() if row.state == "красное"]


@pytest.fixture
def host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    made: list[fake_proxy.Stand] = []
    grp = importlib.import_module("proxy_commands").grp
    monkeypatch.setattr(grp, "getgrnam", lambda _name: SimpleNamespace(gr_gid=os.getgid()))

    def make(*spoils: str) -> Host:
        made.append(fake_proxy.Stand(set(spoils)))
        return Host(tmp_path, made[-1])

    yield make
    for each in made:
        each.close()


def test_a199_to_a210_proxy_on_the_machine_is_all_ok(host: Any) -> None:
    """Всё взято с машины: файл паролей, страница живого web, образец из клона, журнал прокси —
    файлом с места начала проб, журналы web и api — по меткам сервисов и с начала проб."""
    machine = host()
    rows = machine.rows()
    assert [row.text for row in rows if row.state != "ок"] == []
    assert rows[0].text == "файл паролей годен"
    page = ("docker", "exec", "ai-geo-audit-web-1", "cat", "/usr/share/nginx/html/index.html")
    assert page in machine.calls
    reads = [call for call in machine.calls if call[0] == "journalctl"]
    assert {call[call.index("-t") + 1] for call in reads} == {
        "ai-geo-audit-web",
        "ai-geo-audit-api",
    }
    since = {call[call.index("--since") + 1] for call in reads}
    assert len(since) == 1 and since.pop().startswith("@")
    assert machine.lags >= len(reads)


def test_a199_to_a206_lines_before_the_probes_are_not_judged(host: Any) -> None:
    """Отказ сотруднику до проб дошёл до api: проба судит журнал прокси с места начала, и чужая
    строка её не краснит."""
    machine = host()
    machine.fake.log_api("e" * 32, "203.0.113.50", "/api/health")
    assert machine.red() == []


def test_a206_rotated_proxy_log_is_read_from_its_start(host: Any) -> None:
    """Журнал прокси сменён во время проб — новый файл короче места начала: читается целиком."""
    machine = host()
    machine.access.write_text(f"{EARLIER}\n" * 5000, encoding="utf-8")
    lag = machine.lag

    def rotated() -> None:
        if machine.access.stat().st_size > 100_000:
            machine.access.write_text("", encoding="utf-8")
        lag()

    machine.lag = rotated
    assert machine.red() == []


@pytest.mark.parametrize("tag", ["ai-geo-audit-web", "ai-geo-audit-api"])
def test_a199_unread_journal_is_a_refusal_not_silence(host: Any, tag: str) -> None:
    """Журнал web или api не прочитан — отказ с меткой и кодом: пустой журнал дал бы зелёное
    «до web не дошёл ни один»."""
    machine = host()
    machine.codes[tag] = 1
    with pytest.raises(tool.RefusedError, match=f"журнал {tag}: код 1"):
        machine.rows()


def test_a199_every_journal_is_read_after_a_pause(tmp_path: Path) -> None:
    """Строка журнала пишется после ответа: пауза — перед каждым чтением, а не одна на все."""
    order: list[str] = []

    def run(argv: tuple[str, ...], **_kw: Any) -> base.Ran:
        order.append(argv[2])
        return base.Ran(0, "строка\n")

    access = tmp_path / "access.log"
    access.write_text("", encoding="utf-8")
    runner = SimpleNamespace(run=run)
    journal = verify().Journal(runner, access, 0, "@1", lambda: order.append("пауза"))
    assert (journal.web(), journal.api(), journal.proxy()) == (["строка"], ["строка"], [])
    assert order == ["пауза", "ai-geo-audit-web", "пауза", "ai-geo-audit-api", "пауза"]


def test_a203_web_past_the_proxy_is_asked_at_its_own_port() -> None:
    """Ответ web для сверки заголовков — с порта web файла сервера на петле, без TLS и прокси."""
    web = fake_proxy.serve(fake_proxy.Plain, fake_proxy.Fake(set()))
    try:
        port = str(web.server_address[1])
        assert verify().past_proxy(fake_proxy.SITE, port)("/x").status == 301
    finally:
        web.shutdown()
        web.server_close()


def test_a199_page_not_read_is_a_refusal(host: Any) -> None:
    """Страница живого web не прочитана — отказ, а не сверка с пустым телом."""
    machine = host()
    machine.codes["docker"] = 1
    with pytest.raises(tool.RefusedError, match="страница web не прочитана: код 1"):
        machine.rows()


def test_a199_journal_web_that_sees_nothing_is_red(host: Any) -> None:
    """Журнал web молчит и о пропущенных запросах — «до web не дошло» судить нечем: красное."""
    assert any("журнал web не видит запросов прокси" in text for text in host("no-web-log").red())


def test_a208_proxy_not_installed_is_one_red_row(host: Any) -> None:
    """Прокси не установлен — одна красная строка, проб и команд нет."""
    machine = host()
    machine.places.enabled.unlink()
    assert machine.red() == ["не установлен — сначала `proxy install`"]
    assert machine.calls == []


def test_a199_dead_proxy_is_red_by_the_error_name(host: Any) -> None:
    """Порт прокси не отвечает — красное с именем ошибки, без адреса и имени сайта."""
    machine = host()
    machine.stand.close()
    texts = machine.red()
    assert texts == ["пробы оборвались: ConnectionRefusedError"]


def test_a199_bad_password_file_is_red_beside_the_probes(host: Any) -> None:
    """Файл паролей с чужими правами — своя красная строка, пробы идут дальше."""
    machine = host()
    machine.places.passwords.chmod(0o644)
    rows = machine.rows()
    assert rows[0].state == "красное" and "файл паролей" in rows[0].text
    assert len(rows) > 5 and [row for row in rows[1:] if row.state == "красное"] == []


@pytest.mark.parametrize(
    ("states", "code", "end"),
    [
        (("ок", "не проверено"), 0, "итог: ок"),
        (
            ("ок", "красное", "красное"),
            1,
            "итог: отказ — сверка красная: прокси — нужен `up` или разбор",
        ),
    ],
)
def test_a199_verify_flag_says_every_row_and_red_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, states: tuple[str, ...], code: int, end: str
) -> None:
    """`verify --proxy`: после девяти сверок — строка на каждую пробу; «не проверено» сверку не
    краснит, красные — одной темой в итоге. Без флага проб нет. Имя сайта и порт web — из файла
    сервера."""
    ctx = deploy_verify.fresh(tmp_path, monkeypatch)
    probes = importlib.import_module("proxy_probes")
    asked: list[Any] = []

    def rows(work: Any, eyes: Any) -> list[Any]:
        asked.append((work.site, work.port, eyes))
        return [probes.Row(state, f"проба {n}") for n, state in enumerate(states)]

    monkeypatch.setattr(verify(), "rows", rows)
    assert deploy_verify.verify(ctx)[0] == 0 and asked == []
    got, log = deploy_verify.verify(ctx, "--proxy")
    said = deploy_verify.rows(log)
    assert got == code
    assert [line for line in said if line.startswith("прокси: ")] == [
        f"прокси: {state} — проба {n}" for n, state in enumerate(states)
    ]
    assert said[-1] == end
    values = tool.read_env(ctx.files, ctx.paths.env_file).values
    assert asked == [(fake_proxy.SITE, values["WEB_PORT"], ctx.eyes)]
