"""Установка и откат блока прокси хоста (6б; A205, вторая строка; A208) без root и без nginx:
модуль `deploy/proxy_install.py` на временном каталоге, подставная машина отвечает за `nginx -T`,
`nginx -t`, перезагрузку и `htpasswd -vb`, проба чужих сайтов — словарь кодов. Порядок шагов,
отказ до записи, возврат прежнего файла при сбое проверки или перезагрузки, откат при сдвиге
кодов чужих сайтов — числом, без имён; `proxy rollback` — одним шагом."""

from __future__ import annotations

import importlib
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from deploy_fakes import Refused

SITE = "ai-geo-audit.example.test"
BCRYPT = "$2y$05$" + "a" * 53
CERT_LINE = "    ssl_certificate /etc/letsencrypt/live/ai-geo-audit.example.test/fullchain.pem;\n"
#: Свой файл с общим именем своей приставки: после установки он в выводе `nginx -T`, но не чужой.
CONF = (
    "limit_req_zone $binary_remote_addr zone=ai_geo_audit_site:10m rate=10r/s;\n"
    "server {\n    listen 80;\n    listen 443 ssl;\n    server_name ai-geo-audit.example.test;\n"
    + CERT_LINE
    + "}\n"
)
SNIPPET = 'add_header X-Robots-Tag "noindex, nofollow" always;\n'
#: Чужие файлы nginx машины: сервер по умолчанию на обоих портах и два сайта с именами.
DEFAULT = (
    "server {\n    listen 80 default_server;\n    listen 443 ssl default_server;\n"
    "    server_name _;\n    ssl_reject_handshake on;\n}\n"
)
OTHER = "server {\n    listen 443 ssl;\n    server_name a.other.test b.other.test *.wild.test;\n}\n"
NAMES = ["a.other.test", "b.other.test"]
#: Отметка паузы после перезагрузки в порядке проб чужих сайтов.
PAUSE = "пауза"
#: Ответ машины на чужое имя: сертификат сервера по умолчанию и коды обоих портов.
STRANGER = ("серт машины", 444, 444)
OK_TEST = "nginx: the configuration file /etc/nginx/nginx.conf syntax is ok\n"
RELOAD = ("systemctl", "reload", "nginx")


def proxy() -> ModuleType:
    """Модуль установки — из папки скрипта выката; нет модуля — падает тест, а не сбор."""
    return importlib.import_module("proxy_install")


@dataclass
class Ran:
    code: int = 0
    out: str = ""
    err: str = ""


@dataclass
class Machine:
    """Подставная машина: `nginx -T` — чужие файлы и наш, если записан; `nginx -t` — ответы по
    очереди, иначе ок; перезагрузка — `reload_code`, удачная загружает файл сайта в `loaded`;
    `htpasswd -vb` — пустой пароль не подходит. Наш файл с `unreadable` ломает и `nginx -T`."""

    places: Any
    foreign: dict[str, str] = field(default_factory=lambda: {"default": DEFAULT, "other": OTHER})
    tests: list[Ran] = field(default_factory=list)
    reload_code: int = 0
    unreadable: str = ""
    loaded: str | None = None
    calls: list[tuple[str, ...]] = field(default_factory=list)

    def run(self, argv: list[str] | tuple[str, ...], **_kw: object) -> Ran:
        argv = tuple(argv)
        self.calls.append(argv[:2] if argv[0] == "htpasswd" else argv)
        if argv == ("nginx", "-T"):
            files = dict(self.foreign)
            if self.places.enabled.is_symlink():
                files[str(self.places.enabled)] = self.places.site.read_text(encoding="utf-8")
                if self.unreadable and self.unreadable in files[str(self.places.enabled)]:
                    return Ran(1, "", "nginx: [emerg] unknown directive\n")
            text = "".join(
                f"# configuration file {path}:\n{body}\n" for path, body in files.items()
            )
            return Ran(0, text, OK_TEST)
        if argv == ("nginx", "-t"):
            return self.tests.pop(0) if self.tests else Ran(0, "", OK_TEST)
        if argv == ("systemctl", "reload", "nginx"):
            if not self.reload_code:
                ours = self.places.enabled.is_symlink()
                self.loaded = self.places.site.read_text(encoding="utf-8") if ours else None
            return Ran(self.reload_code)
        if argv[:2] == ("htpasswd", "-vb"):
            return Ran(3)
        raise AssertionError(f"неизвестная команда {argv}")


@dataclass
class Sites:
    """Проба чужих сайтов: коды по имени; `shift` — коды, пока nginx работает с нашим портом TLS.
    Видно это только после паузы за перезагрузкой: до неё отвечают прежние рабочие процессы.
    `stuck` — сдвиг, которого откат не снимает."""

    codes: dict[str, int] = field(default_factory=lambda: dict.fromkeys(NAMES, 444))
    shift: dict[str, int] = field(default_factory=dict)
    stuck: bool = False
    broken: bool = False
    asked: list[str] = field(default_factory=list)

    def settle(self, loaded: str | None) -> None:
        self.asked.append(PAUSE)
        self.broken = "ssl_certificate" in (loaded or "") or (self.stuck and self.broken)

    def __call__(self, name: str) -> int:
        self.asked.append(name)
        return (self.codes | self.shift if self.broken else self.codes)[name]


@pytest.fixture
def places(tmp_path: Path) -> Any:
    for folder in ("available", "enabled", "snippets", "nginx", "etc", "le/live/" + SITE):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "le" / "live" / SITE / "fullchain.pem").write_text("сертификат\n", encoding="utf-8")
    found = importlib.import_module("proxy_site").Places(
        site=tmp_path / "available" / "ai-geo-audit",
        enabled=tmp_path / "enabled" / "ai-geo-audit",
        snippet=tmp_path / "snippets" / "ai-geo-audit-headers.conf",
        passwords=tmp_path / "nginx" / "ai-geo-audit.htpasswd",
        plain=tmp_path / "etc" / "site-password",
        letsencrypt=tmp_path / "le",
    )
    found.passwords.write_text(f"ai-geo-audit:{BCRYPT}\n", encoding="utf-8")
    found.passwords.chmod(0o640)
    return found


@dataclass
class Setup:
    places: Any
    machine: Machine
    sites: Any
    said: list[str]
    backup: Path
    strangers: list[Any] = field(default_factory=list)

    def stranger(self) -> Any:
        """Ответы на чужое имя — по очереди; очередь пуста — прежний."""
        self.sites.asked.append("чужое имя")
        return self.strangers.pop(0) if self.strangers else STRANGER

    def job(self) -> Any:
        return proxy().Job(
            places=self.places,
            runner=self.machine,
            backup=self.backup,
            probe=self.sites,
            stranger=self.stranger,
            say=self.said.append,
            uid=os.getuid(),
            gid=os.getgid,
            settle=lambda: self.sites.settle(self.machine.loaded),
        )

    def install(self, conf: str = CONF) -> None:
        proxy().install(self.job(), SITE, conf, SNIPPET)


@pytest.fixture
def setup(places: Any, tmp_path: Path) -> Setup:
    backup = tmp_path / "deploy"
    backup.mkdir()
    return Setup(places, Machine(places), Sites(), [], backup)


INSTALL = [
    ("nginx", "-T"),
    ("htpasswd", "-vb"),
    ("nginx", "-t"),
    ("nginx", "-t"),
    ("systemctl", "reload", "nginx"),
]


def test_a208_install_runs_the_steps_in_order(setup: Setup) -> None:
    """A208, первая строка: `nginx -T` — общие имена и сервер по умолчанию, сертификат, файл
    паролей, `nginx -t` до записи, коды чужих сайтов, копия прежнего (первая установка — метка),
    запись файла, сниппета и ссылки, `nginx -t`, перезагрузка, коды чужих сайтов те же. В выводе —
    число чужих сайтов, без имён."""
    setup.install()
    assert setup.machine.calls == INSTALL
    assert setup.sites.asked == ["чужое имя", *NAMES, PAUSE, "чужое имя", *NAMES]
    places = setup.places
    assert places.site.read_text(encoding="utf-8") == CONF
    assert places.snippet.read_text(encoding="utf-8") == SNIPPET
    assert os.readlink(places.enabled) == str(places.site)
    assert [stat.S_IMODE(p.stat().st_mode) for p in (places.site, places.snippet)] == [0o644] * 2
    assert (setup.backup / "proxy-first").is_file()
    assert not (setup.backup / "proxy-pending").exists()
    assert setup.said[-1] == "прокси установлен; чужих сайтов: 2, коды те же"
    assert not [line for line in setup.said for name in NAMES if name in line]


def test_a208_same_file_is_left_without_reload(setup: Setup) -> None:
    """A208, первая строка: собранный файл равен установленному — «без изменений»; ни `nginx -t`,
    ни перезагрузки, ни записи."""
    setup.install()
    setup.machine.calls.clear()
    before = setup.places.site.stat().st_mtime_ns
    setup.install()
    assert setup.machine.calls == [("nginx", "-T"), ("htpasswd", "-vb")]
    assert setup.said[-1] == "файл прокси без изменений — перезагрузки нет"
    assert setup.places.site.stat().st_mtime_ns == before


def test_a208_second_install_keeps_a_copy_of_the_previous_file(setup: Setup) -> None:
    """A208, первая строка: новый файл поверх прежнего — прежний и его сниппет в копии, метки
    первой установки нет."""
    setup.install()
    setup.install(CONF + "# новая строка\n")
    assert (setup.backup / "proxy-site.conf").read_text(encoding="utf-8") == CONF
    assert (setup.backup / "proxy-snippet.conf").read_text(encoding="utf-8") == SNIPPET
    assert not (setup.backup / "proxy-first").exists()


ZONE = "limit_req_zone $a zone=ai_geo_audit_x:1m rate=1r/s;\n"
REFUSED = [
    (
        "нет сервера по умолчанию",
        {"other": OTHER},
        "нет сервера по умолчанию: 0.0.0.0:443, 0.0.0.0:80",
    ),
    (
        "по умолчанию только на IPv6",
        {"x": DEFAULT.replace("listen ", "listen [::]:")},
        "нет сервера по умолчанию: 0.0.0.0:443, 0.0.0.0:80",
    ),
    (
        "по умолчанию только на своём адресе",
        {"x": DEFAULT.replace("listen 443", "listen 203.0.113.5:443")},
        "нет сервера по умолчанию: 0.0.0.0:443",
    ),
    (
        "чужой файл с нашим именем",
        {"x": DEFAULT + ZONE},
        "в чужих файлах nginx — имена ai_geo_audit_: 1",
    ),
]


@pytest.mark.parametrize(("case", "foreign", "why"), REFUSED, ids=[r[0] for r in REFUSED])
def test_a205_a208_machine_refusals_come_before_any_write(
    setup: Setup, case: str, foreign: dict[str, str], why: str
) -> None:
    """A205, вторая строка: сервера по умолчанию на машине нет — отказ до записи: наш блок стал
    бы им. A208: в чужих файлах есть имена с нашей приставкой — отказ до записи."""
    setup.machine.foreign = foreign
    with pytest.raises(Refused, match=why):
        setup.install()
    assert setup.machine.calls == [("nginx", "-T")], case
    assert not setup.places.site.exists() and not setup.places.enabled.is_symlink()


def test_a205_our_ipv6_port_needs_its_own_default_server(setup: Setup) -> None:
    """A205: наш файл слушает и IPv6, а сервер по умолчанию машины — только IPv4: на IPv6 мы стали
    бы им — отказ до записи. Сервер по умолчанию есть и там — ставим."""
    conf = CONF.replace("    listen 443 ssl;\n", "    listen 443 ssl;\n    listen [::]:443 ssl;\n")
    with pytest.raises(Refused, match=r"нет сервера по умолчанию: \[::\]:443 — наш блок"):
        setup.install(conf)
    assert not setup.places.site.exists()
    setup.machine.foreign["v6"] = "server {\n    listen [::]:443 ssl default_server;\n}\n"
    setup.install(conf)
    assert setup.places.site.exists()


@pytest.mark.parametrize(
    ("listen", "other"),
    [
        ("443 ssl default_server", "*:443 ssl default_server"),
        ("443 ssl default_server", "0.0.0.0:443 ssl default_server"),
        ("443 ssl default_server", "443 ssl default"),
        ("80 default_server", "0.0.0.0 default_server"),
    ],
)
def test_a205_default_server_is_written_in_several_ways(
    setup: Setup, listen: str, other: str
) -> None:
    """A205: `443`, `*:443` и `0.0.0.0:443` — один сокет; адрес без порта — порт 80; `default` —
    прежнее слово nginx для `default_server`."""
    assert DEFAULT.count(f"listen {listen};") == 1
    setup.machine.foreign["default"] = DEFAULT.replace(f"listen {listen};", f"listen {other};")
    setup.install()
    assert setup.places.site.exists()


def test_a205_answer_to_an_unknown_name_must_stay_the_same(setup: Setup) -> None:
    """A205, вторая строка: на чужое имя после установки ответил не прежний сервер по умолчанию —
    откат, код ≠ 0; чего именно ответ, в выводе нет."""
    setup.strangers = [STRANGER, ("наш серт", 401, 301)]
    with pytest.raises(Refused, match="на чужое имя машина ответила иначе — откат сделан"):
        setup.install()
    assert not setup.places.site.exists() and not setup.places.enabled.is_symlink()
    assert setup.machine.calls[-1] == ("systemctl", "reload", "nginx")


def test_a205_answer_to_an_unknown_name_is_judged_after_the_rollback_too(setup: Setup) -> None:
    """A205: ответ на чужое имя не прежний и после отката — отказ так и говорит."""
    setup.strangers = [STRANGER, ("наш серт", 401, 301), ("наш серт", 401, 301)]
    why = (
        "^на чужое имя машина ответила иначе; откат сделан, но прежнее не вернулось: на чужое имя "
        "машина ответила иначе$"
    )
    with pytest.raises(Refused, match=why):
        setup.install()


def test_a208_silent_sites_are_counted(setup: Setup) -> None:
    """Чужой сайт молчит на порту TLS и до, и после — код 0 оба раза: сверка его не видит, и строка
    называет, сколько таких."""
    setup.sites.codes = {NAMES[0]: 200, NAMES[1]: 0}
    silent = "коды те же; молчат на порту TLS: 1 — их сверка не видит"
    setup.install()
    assert setup.said[-1] == f"прокси установлен; чужих сайтов: 2, {silent}"
    proxy().rollback(setup.job())
    assert setup.said[-1] == f"прокси откатан; чужих сайтов: 2, {silent}"


def test_a208_our_shared_name_without_prefix_is_refused(setup: Setup) -> None:
    """A208: у нас общее имя nginx без приставки `ai_geo_audit_` — отказ до записи с именем."""
    conf = CONF + "limit_req_zone $binary_remote_addr zone=site:10m rate=10r/s;\n"
    with pytest.raises(Refused, match="общее имя без приставки ai_geo_audit_: site"):
        setup.install(conf)
    assert not setup.places.site.exists()


def test_a208_no_certificate_and_bad_passwords_are_refused_before_writing(setup: Setup) -> None:
    """A208: сертификата на имя сайта нет — «сначала `cert`»; файл паролей негоден — отказ с
    изъяном; в обоих случаях — до `nginx -t` и записи."""
    cert = setup.places.letsencrypt / "live" / SITE / "fullchain.pem"
    cert.unlink()
    with pytest.raises(Refused, match="сертификата на имя сайта нет — сначала `cert`"):
        setup.install()
    cert.write_text("сертификат\n", encoding="utf-8")
    setup.places.passwords.chmod(0o644)
    with pytest.raises(Refused, match="файл паролей: права файла паролей 644 — нужны 640"):
        setup.install()
    assert ("nginx", "-t") not in setup.machine.calls
    assert not setup.places.site.exists()


def test_a208_file_without_tls_needs_no_certificate(setup: Setup) -> None:
    """A208: сертификат нужен, только если файл на него ссылается: файл одного обычного порта —
    его ставит `cert` до выпуска — идёт без сертификата."""
    (setup.places.letsencrypt / "live" / SITE / "fullchain.pem").unlink()
    setup.install(CONF.replace(CERT_LINE, ""))
    assert setup.said[-1] == "прокси установлен; чужих сайтов: 2, коды те же"


def test_a208_broken_machine_config_is_left_untouched(setup: Setup) -> None:
    """A208: `nginx -t` до записи не прошёл — «конфиг машины уже сломан — не трогаем»; записи и
    перезагрузки нет."""
    setup.machine.tests = [Ran(1, "", "nginx: [emerg] unknown directive\n")]
    with pytest.raises(Refused, match="конфиг машины уже сломан — не трогаем"):
        setup.install()
    assert not setup.places.site.exists()
    assert ("systemctl", "reload", "nginx") not in setup.machine.calls


AFTER = [
    ("код не 0", Ran(1, "", "nginx: [emerg] invalid parameter\n")),
    ("предупреждение о нашем файле", Ran(0, "", "nginx: [warn] x in {enabled}:3\n" + OK_TEST)),
    (
        "conflicting server name",
        Ran(0, "", 'nginx: [warn] conflicting server name "a" on 0.0.0.0:443\n'),
    ),
]


@pytest.mark.parametrize("first", [True, False], ids=["первая установка", "поверх прежнего"])
@pytest.mark.parametrize(("case", "answer"), AFTER, ids=[a[0] for a in AFTER])
def test_a208_failed_config_test_restores_the_old_file_without_reload(
    setup: Setup, case: str, answer: Ran, first: bool
) -> None:
    """A208, вторая строка: `nginx -t` после записи не прошёл или предупреждает о новом — прежний
    файл возвращён, при первой установке наш убран со ссылкой; повторный `nginx -t`; перезагрузки
    нет; отказ «проверка конфига не прошла — ничего не перезагружено»."""
    if not first:
        setup.install()
        setup.machine.calls.clear()
    err = answer.err.replace("{enabled}", str(setup.places.enabled))
    setup.machine.tests = [Ran(0, "", OK_TEST), Ran(answer.code, "", err)]
    with pytest.raises(Refused, match="проверка конфига не прошла — ничего не перезагружено"):
        setup.install(CONF + "# новое\n")
    assert setup.machine.calls[-3:] == [("nginx", "-t")] * 3, case
    assert ("systemctl", "reload", "nginx") not in setup.machine.calls
    if first:
        assert not setup.places.site.exists() and not setup.places.enabled.is_symlink()
        assert not setup.places.snippet.exists()
    else:
        assert setup.places.site.read_text(encoding="utf-8") == CONF
    assert not (setup.backup / "proxy-pending").exists(), "отказ до перезагрузки — ход закончен"


MIXED = "nginx: [warn] protocol options redefined for 0.0.0.0:443 in {file}:3\n"
CONFLICT = 'nginx: [warn] conflicting server name "a" on 0.0.0.0:443\n'
HTTP2 = "listen 443 ssl http2;"


@pytest.mark.parametrize("file", ["{enabled}", "/etc/nginx/sites-enabled/a.other.test"])
def test_a208_http2_of_other_sites_is_said_and_does_not_stop_the_install(
    setup: Setup, file: str
) -> None:
    """A208, вторая строка: у чужих сайтов в `listen` есть `http2`, у нашего нет — nginx
    предупреждает «protocol options redefined» о том файле, что стоит дальше, хоть о нашем (проба
    2026-12-15T14:37Z, nginx 1.27.5). Это не отказ: строка в выводе, без пути и имён."""
    setup.machine.foreign["other"] = OTHER.replace("listen 443 ssl;", HTTP2)
    err = MIXED.format(file=file).replace("{enabled}", str(setup.places.enabled))
    setup.machine.tests = [Ran(0, "", OK_TEST), Ran(0, "", err + OK_TEST)]
    setup.install()
    said = [line for line in setup.said if "protocol options redefined" in line]
    assert said == [
        "nginx предупредил: protocol options redefined — у чужих сайтов в listen есть http2, у "
        "нашего нет; установке это не мешает"
    ]
    assert setup.said[-1] == "прокси установлен; чужих сайтов: 2, коды те же"


@pytest.mark.parametrize(
    ("listen", "socket", "more"),
    [
        (HTTP2, "0.0.0.0:443", CONFLICT),
        ("listen 443 ssl;", "0.0.0.0:443", ""),
        ("listen 443 ssl;\n    http2 on;", "0.0.0.0:443", ""),
        ("listen 443 ssl;\n    listen 8443 ssl http2;", "0.0.0.0:443", ""),
        (HTTP2, "0.0.0.0:8443", ""),
        ("listen 443 ssl http2 proxy_protocol;", "0.0.0.0:443", ""),
        (f"{HTTP2}\n    listen *:443 http2;", "0.0.0.0:443", ""),
        (f"{HTTP2}\n    listen 443 ssl quic;", "0.0.0.0:443", ""),
    ],
    ids=[
        "рядом другое предупреждение",
        "http2 у чужих сайтов нет",
        "http2 — директивой, а не в listen",
        "http2 — на другом порту",
        "предупреждение — о другом порте",
        "proxy_protocol не как у нас",
        "ssl не как у нас",
        "quic не как у нас",
    ],
)
def test_a208_only_http2_of_our_port_is_forgiven(
    setup: Setup, listen: str, socket: str, more: str
) -> None:
    """A208, вторая строка: «protocol options redefined» прощается, только когда у чужих сайтов на
    том же порту в `listen` есть `http2`, а `ssl`, `proxy_protocol` и `quic` — как у нас. Иначе, или
    рядом новое предупреждение о другом, — отказ, как прежде."""
    setup.machine.foreign["other"] = OTHER.replace("listen 443 ssl;", listen)
    err = MIXED.format(file="x").replace("0.0.0.0:443", socket) + more
    setup.machine.tests = [Ran(0, "", OK_TEST), Ran(0, "", err)]
    with pytest.raises(Refused, match="проверка конфига не прошла — ничего не перезагружено"):
        setup.install()
    assert not setup.places.site.exists()
    assert not [line for line in setup.said if "protocol options redefined" in line]


def test_a208_old_warning_with_time_and_pid_is_not_a_new_one(setup: Setup) -> None:
    """Журнал ошибок nginx — сам поток ошибок: у прежнего предупреждения каждый раз новые время и
    номер процесса. Оно было и до записи — не отказ, и строки о `http2` в выводе нет."""
    old = '2026/12/15 14:37:{s} [warn] {s}#{s}: the "listen ... http2" directive is deprecated\n'
    setup.machine.tests = [Ran(0, "", old.format(s=s)) for s in (32, 33)]
    setup.install()
    assert not [line for line in setup.said if "предупредил" in line]
    assert setup.said[-1] == "прокси установлен; чужих сайтов: 2, коды те же"


def test_a208_failed_reload_restores_the_old_file(setup: Setup) -> None:
    """A208, третья строка: `nginx -t` прошёл, перезагрузка упала — прежний файл на место,
    `nginx -t`, новой перезагрузки нет; отказ «перезагрузка не прошла — прежний файл на месте»."""
    setup.install()
    setup.machine.calls.clear()
    setup.machine.reload_code = 1
    with pytest.raises(Refused, match="перезагрузка не прошла — прежний файл на месте"):
        setup.install(CONF + "# новое\n")
    assert setup.machine.calls[-2:] == [("systemctl", "reload", "nginx"), ("nginx", "-t")]
    assert setup.places.site.read_text(encoding="utf-8") == CONF
    assert (setup.backup / "proxy-pending").exists(), "что подняла машина, неизвестно"


def test_a208_other_sites_changed_rolls_back_by_count(setup: Setup) -> None:
    """A208, четвёртая строка: коды чужих сайтов после перезагрузки разошлись с замером до —
    откат тем же шагом, что `proxy rollback`, отказ с числом, имён в выводе нет. Сменился код не
    первого сайта: сверяется каждый. После отката коды — как до установки: с ними он и сверен."""
    setup.sites.shift = {NAMES[-1]: 200}
    with pytest.raises(Refused, match="чужие сайты ответили иначе: 1 из 2 — откат сделан") as red:
        setup.install()
    assert not [name for name in NAMES if name in str(red.value) or name in " ".join(setup.said)]
    assert not setup.places.enabled.is_symlink() and not setup.places.site.exists()
    assert setup.machine.calls.count(("systemctl", "reload", "nginx")) == 2
    assert setup.said[-1] == "прокси откатан; чужих сайтов: 2, коды те же"


def test_a208_rollback_that_did_not_help_is_said_aloud(setup: Setup) -> None:
    """A208, четвёртая строка: откат сверяется с замером до установки, а не с уже сдвинутыми
    кодами: соседи не вернулись — «коды те же» нет, отказ называет, сколько их."""
    setup.sites.shift, setup.sites.stuck = {NAMES[-1]: 502}, True
    why = (
        "^чужие сайты ответили иначе: 1 из 2; откат сделан, но прежнее не вернулось: чужие сайты "
        "ответили иначе: 1 из 2$"
    )
    with pytest.raises(Refused, match=why):
        setup.install()
    assert not [line for line in setup.said if "коды те же" in line]
    assert not setup.places.enabled.is_symlink() and not setup.places.site.exists()


@pytest.mark.parametrize(
    ("at", "number", "error", "why"),
    [
        (("nginx", "-t"), 3, None, "после отката nginx -t не прошёл — перезагрузки нет"),
        (RELOAD, 2, Refused("не уложилась в 60 с"), "не уложилась в 60 с"),
    ],
    ids=["nginx -t", "перезагрузка"],
)
def test_a208_rollback_that_did_not_load_keeps_the_first_reason(
    setup: Setup, at: tuple[str, ...], number: int, error: BaseException | None, why: str
) -> None:
    """A208, четвёртая строка: чужие сайты сдвинулись, а откат до nginx не дошёл. Отказ говорит и
    то, и другое — иначе человек не знает, что они отвечают иначе, а наш блок ещё работает."""
    setup.sites.shift = {NAMES[0]: 502}
    if error:
        broken(setup, at, number, error)
    else:
        setup.machine.tests = [Ran(), Ran(), Ran(1, "", "nginx: [emerg] x\n")]
    full = (
        f"^чужие сайты ответили иначе: 1 из 2; откат не загружен: {why}; наш блок ещё может "
        "отвечать, повтор — `proxy rollback`$"
    )
    with pytest.raises(Refused, match=full):
        setup.install()
    assert (setup.backup / "proxy-pending").exists()
    assert not setup.places.enabled.is_symlink() and not setup.places.site.exists()


def test_a208_rollback_by_hand_names_the_change_against_its_own_start(setup: Setup) -> None:
    """A208, пятая строка: ручной откат сверяет чужие сайты с замером до него. Сосед, которого ломал
    наш блок, вернулся — это тоже «иначе»: строка говорит, с чем сравнили и что откат сделан."""
    setup.install()
    setup.sites.shift, setup.sites.broken = {NAMES[0]: 502}, True
    why = "^прокси откатан; против замера до отката: чужие сайты ответили иначе: 1 из 2$"
    with pytest.raises(Refused, match=why):
        proxy().rollback(setup.job())
    assert not setup.places.enabled.is_symlink() and not setup.places.site.exists()


@pytest.mark.parametrize("first", [True, False], ids=["первая установка", "поверх прежнего"])
def test_a208_rollback_is_one_step(setup: Setup, first: bool) -> None:
    """A208, пятая строка: `proxy rollback` — прежний файл из копии, при первой установке —
    снятие ссылки и своих файлов; `nginx -t`; перезагрузка; коды чужих сайтов те же."""
    setup.install()
    if not first:
        setup.install(CONF + "# новое\n")
    setup.machine.calls.clear()
    setup.sites.asked.clear()
    proxy().rollback(setup.job())
    assert setup.sites.asked == ["чужое имя", *NAMES, PAUSE, "чужое имя", *NAMES]
    assert setup.machine.calls == [
        ("nginx", "-T"),
        ("nginx", "-t"),
        ("systemctl", "reload", "nginx"),
    ]
    if first:
        assert not setup.places.enabled.is_symlink() and not setup.places.site.exists()
    else:
        assert setup.places.site.read_text(encoding="utf-8") == CONF
    assert setup.said[-1] == "прокси откатан; чужих сайтов: 2, коды те же"


def test_a208_rollback_without_a_copy_is_refused(setup: Setup) -> None:
    """A208, пятая строка: копии нет — установки не было: отказ, команд nginx нет."""
    with pytest.raises(Refused, match="копии прежнего файла прокси нет — откатывать нечего"):
        proxy().rollback(setup.job())
    assert setup.machine.calls == []


def test_a208_foreign_file_at_our_link_is_refused(setup: Setup) -> None:
    """A208: на месте нашей ссылки — чужой обычный файл: отказ до записи, файл цел."""
    setup.places.enabled.write_text("чужое\n", encoding="utf-8")
    with pytest.raises(Refused, match="на месте ссылки прокси — не наша ссылка"):
        setup.install()
    assert setup.places.enabled.read_text(encoding="utf-8") == "чужое\n"


def broken(setup: Setup, at: tuple[str, ...], number: int, error: BaseException) -> None:
    """Машина, где команда `at` в `number`-й раз с этого места не отвечает, а бросает `error`."""
    run, left = setup.machine.run, [number]

    def failing(argv: list[str] | tuple[str, ...], **kw: object) -> Ran:
        if tuple(argv) == at:
            left[0] -= 1
            if left[0] == 0:
                setup.machine.calls.append(at)
                raise error
        return run(argv, **kw)

    setup.machine.run = failing  # type: ignore[method-assign]


@pytest.mark.parametrize("first", [True, False], ids=["первая установка", "поверх прежнего"])
@pytest.mark.parametrize(
    ("at", "number"), [(("nginx", "-t"), 2), (RELOAD, 1)], ids=["nginx -t", "перезагрузка"]
)
def test_a208_silent_command_after_the_write_restores_the_old_file(
    setup: Setup, at: tuple[str, ...], number: int, first: bool
) -> None:
    """A208, вторая и третья строки: команда после записи не уложилась в предел — исполнитель
    бросает отказ, а не код: прежнее состояние на место, отказ — с причиной исполнителя."""
    if not first:
        setup.install()
    broken(setup, at, number, Refused("не уложилась в 60 с"))
    with pytest.raises(Refused, match="не уложилась в 60 с"):
        setup.install(CONF + "# новое\n")
    if first:
        assert not setup.places.site.exists() and not setup.places.enabled.is_symlink()
    else:
        assert setup.places.site.read_text(encoding="utf-8") == CONF


@pytest.mark.parametrize("first", [True, False], ids=["первая установка", "поверх прежнего"])
def test_a208_cut_install_goes_again_and_keeps_the_true_copy(
    setup: Setup, first: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Обрыв между записью и перезагрузкой (процесс снят): файл уже новый, а nginx работает с
    прежним. Следующий `proxy install` не говорит «без изменений», а проходит заново: прежнее — на
    место и в nginx, затем новое; копия — состояние до обрыва, и `proxy rollback` возвращает его.
    Прежнее состояние возвращено до `nginx -T`: недописанный файл ломает и его."""
    if not first:
        setup.install()
    new, run = CONF + "# новое\n", setup.machine.run
    setup.machine.unreadable = "# новое"
    broken(setup, RELOAD, 1, KeyboardInterrupt())
    with monkeypatch.context() as cut, pytest.raises(KeyboardInterrupt):
        cut.setattr(proxy(), "restore", lambda _job: None)
        setup.install(new)
    assert setup.places.site.read_text(encoding="utf-8") == new
    setup.machine.run = run  # type: ignore[method-assign]
    setup.machine.calls.clear()
    setup.install(new)
    setup.machine.unreadable = ""
    assert setup.machine.calls[:2] == [("nginx", "-t"), RELOAD]
    assert setup.machine.calls.count(RELOAD) == 2
    assert "прошлая установка оборвана — прежнее состояние возвращено" in setup.said
    assert setup.said[-1] == "прокси установлен; чужих сайтов: 2, коды те же"
    proxy().rollback(setup.job())
    if first:
        assert not setup.places.site.exists() and not setup.places.enabled.is_symlink()
    else:
        assert setup.places.site.read_text(encoding="utf-8") == CONF


@pytest.mark.parametrize("stuck", [False, True], ids=["сосед цел", "сосед сломан нашим файлом"])
def test_a208_cut_check_of_other_sites_is_done_by_the_next_install(
    setup: Setup, monkeypatch: pytest.MonkeyPatch, stuck: bool
) -> None:
    """Процесс снят после перезагрузки, до сверки чужих сайтов: новый файл загружен, а никто не
    видел, что с соседями. Повтор не говорит «без изменений»: прежнее — на место и в nginx, замер —
    с него, установка заново; сосед сломан нашим файлом — откат."""
    setup.sites.shift = {NAMES[0]: 502} if stuck else {}
    with monkeypatch.context() as cut, pytest.raises(KeyboardInterrupt):
        cut.setattr(setup.sites, "settle", lambda _loaded: (_ for _ in ()).throw(KeyboardInterrupt))
        setup.install()
    assert (setup.backup / "proxy-pending").exists()
    setup.machine.calls.clear()
    if stuck:
        with pytest.raises(Refused, match=r"^чужие сайты ответили иначе: 1 из 2 — откат сделан$"):
            setup.install()
        assert not setup.places.site.exists() and setup.machine.loaded is None
    else:
        setup.install()
        assert setup.said[-1] == "прокси установлен; чужих сайтов: 2, коды те же"
        assert setup.machine.loaded == CONF
    assert setup.machine.calls[:2] == [("nginx", "-t"), RELOAD]
    assert not (setup.backup / "proxy-pending").exists()


@pytest.mark.parametrize(
    ("tests", "code", "why"),
    [
        ([Ran(1, "", "nginx: [emerg] x\n")], 0, "nginx -t не прошёл — перезагрузки нет"),
        ([], 1, "перезагрузка после отката не прошла"),
    ],
    ids=["nginx -t", "перезагрузка"],
)
def test_a208_cut_mark_stays_until_a_reload(
    setup: Setup, monkeypatch: pytest.MonkeyPatch, tests: list[Ran], code: int, why: str
) -> None:
    """После обрыва неизвестно, какой файл подняла машина. Следующий ход не смог вернуть прежнее в
    nginx — отказ до записи и метка на месте: установка прежнего файла не говорит «без изменений»,
    пока он не загружен."""
    setup.install()
    run = setup.machine.run
    broken(setup, RELOAD, 1, KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        setup.install(CONF + "# новое\n")
    monkeypatch.setattr(setup.machine, "run", run)
    setup.machine.tests, setup.machine.reload_code = tests, code
    with pytest.raises(Refused, match=why):
        setup.install(CONF + "# новое\n")
    assert (setup.backup / "proxy-pending").exists()
    assert setup.places.site.read_text(encoding="utf-8") == CONF
    setup.machine.reload_code = 0
    setup.machine.calls.clear()
    setup.install()
    assert setup.machine.calls.count(RELOAD) == 1
    setup.install()
    assert setup.machine.calls.count(RELOAD) == 1
    assert setup.said[-1] == "файл прокси без изменений — перезагрузки нет"


def test_a208_cut_return_never_leaves_a_link_to_nothing(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Возврат прежнего при первой установке снимает сперва ссылку, потом файл: обрыв между ними не
    оставляет в общем nginx ссылку в никуда — с ней он не поднялся бы ни у кого."""
    setup.install()
    real = proxy().drop

    def cut(path: Path) -> None:
        real(path)
        if path == setup.places.site:
            raise KeyboardInterrupt

    with monkeypatch.context() as kill, pytest.raises(KeyboardInterrupt):
        kill.setattr(proxy(), "drop", cut)
        proxy().rollback(setup.job())
    assert not setup.places.site.exists() and not setup.places.enabled.is_symlink()
    assert (setup.backup / "proxy-pending").exists()


def test_a208_cut_rollback_is_finished_by_the_next_install(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Откат оборван между возвратом файла и перезагрузкой: файл прежний, а nginx работает с новым.
    Установка прежнего файла перезагружает, а не говорит «без изменений»."""
    setup.install()
    setup.install(CONF + "# новое\n")
    run = setup.machine.run
    broken(setup, RELOAD, 1, KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        proxy().rollback(setup.job())
    monkeypatch.setattr(setup.machine, "run", run)
    setup.machine.calls.clear()
    setup.install()
    assert setup.machine.calls.count(RELOAD) == 1
