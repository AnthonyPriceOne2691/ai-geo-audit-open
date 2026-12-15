"""Вход процесса службы browser в процессе теста (К3–К5): настройки из окружения, журнал строками
JSON, `main` и UID пира обеих ОС. В бою и в тестах службы-процесса этот код идёт в подпроцессе —
здесь он судится напрямую, без Chromium и базы."""

from __future__ import annotations

import json
import logging
import os
import socket
import struct
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from ai_geo_audit.render import config, journal, peer, protocol, service

KEY = "0f" * 16
SHORT = "c0ffee" * 5  # 15 байт hex: на байт короче ключа
GOOD = {
    config.KEY_ENV: KEY,
    config.SOCKET_ENV: "/run/render/render.sock",
    config.WORKER_UID_ENV: "10001",
    "RENDER_FIRST_FRAME_MAX_BYTES": "512",
    "RENDER_FRAME_MAX_BYTES": "65536",
    "RENDER_MESSAGES_MAX": "64",
}


def env(**changes: str | None) -> dict[str, str]:
    """Годное окружение с правками: `None` — ключа нет."""
    found = dict(GOOD)
    for name, value in changes.items():
        if value is None:
            found.pop(name, None)
        else:
            found[name] = value
    return found


def test_good_settings_are_read_and_the_key_leaves_the_environment() -> None:
    """Годные ключи — настройки службы: ключ байтами, путь сокета, UID worker, пределы; ключ
    поколения снят с окружения, прочие ключи на месте; в `repr` ключа нет."""
    environ = env(OTHER="x")
    settings = config.read(environ)
    assert settings == config.ServiceSettings(
        key=bytes.fromhex(KEY),
        socket=Path("/run/render/render.sock"),
        worker_uid=10001,
        limits=protocol.Limits(first=512, frame=65536, messages=64),
    )
    assert config.KEY_ENV not in environ
    assert environ == {name: value for name, value in env(OTHER="x").items() if "KEY" not in name}
    assert KEY not in repr(settings)
    assert "key=" not in repr(settings)


def test_the_process_environment_is_read_when_none_is_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Без словаря — окружение процесса; ключ поколения уходит и из него."""
    for name, value in GOOD.items():
        monkeypatch.setenv(name, value)
    assert config.read().worker_uid == 10001
    assert config.KEY_ENV not in os.environ


def test_missing_settings_are_all_named_at_once() -> None:
    """Ключей нет — отказ называет все шесть разом, по порядку, словами «не задан»."""
    with pytest.raises(config.SettingsError) as refusal:
        config.read({})
    assert str(refusal.value) == (
        "служба браузера не стартует: "
        f"{config.KEY_ENV} — не задан: ключ поколения задаёт сервер в окружении нового контейнера; "
        f"{config.SOCKET_ENV} — не задан; {config.WORKER_UID_ENV} — не задан; "
        "RENDER_FIRST_FRAME_MAX_BYTES — не задан; RENDER_FRAME_MAX_BYTES — не задан; "
        "RENDER_MESSAGES_MAX — не задан"
    )


BAD = [
    (config.KEY_ENV, SHORT, "не 16 байт hex (32 знака 0–9, a–f)"),
    (config.KEY_ENV, "zz" * 16, "не 16 байт hex (32 знака 0–9, a–f)"),
    (config.SOCKET_ENV, "run/render.sock", "путь не от корня"),
    (config.WORKER_UID_ENV, "-1", "не целое от 0"),
    (config.WORKER_UID_ENV, "1x", "не целое от 0"),
    ("RENDER_FIRST_FRAME_MAX_BYTES", "0", "не целое больше нуля"),
    ("RENDER_FRAME_MAX_BYTES", "-5", "не целое больше нуля"),
    ("RENDER_MESSAGES_MAX", "x1", "не целое больше нуля"),
]


@pytest.mark.parametrize(("name", "value", "why"), BAD, ids=[f"{n}={v}" for n, v, _ in BAD])
def test_a_bad_setting_is_named_with_its_reason_and_without_its_value(
    name: str, value: str, why: str
) -> None:
    """Негодная запись — отказ с именем ключа и причиной, без значения: ключ поколения — секрет."""
    with pytest.raises(config.SettingsError) as refusal:
        config.read(env(**{name: value}))
    assert str(refusal.value) == f"служба браузера не стартует: {name} — {why}"
    assert value not in str(refusal.value).removeprefix("служба браузера не стартует: ")


def test_the_upper_case_hex_key_is_good_and_zero_uid_is_good() -> None:
    """Ключ hex в верхнем регистре годен; UID 0 — целое от 0."""
    settings = config.read(env(**{config.KEY_ENV: KEY.upper(), config.WORKER_UID_ENV: "0"}))
    assert (settings.key, settings.worker_uid) == (bytes.fromhex(KEY), 0)


def test_limits_the_protocol_refuses_are_a_settings_refusal() -> None:
    """Пределы по отдельности годны, а вместе нет — отказ настроек с причиной протокола."""
    with pytest.raises(config.SettingsError) as refusal:
        config.read(env(RENDER_FIRST_FRAME_MAX_BYTES="70000"))
    assert str(refusal.value).startswith("служба браузера не стартует: ")
    assert "70000" in str(refusal.value)
    assert refusal.value.__cause__ is None
    assert refusal.value.__suppress_context__


def test_a_positive_limit_below_the_protocol_floor_is_refused_by_the_protocol() -> None:
    """Предел 1 — целое больше нуля: разбор его пускает, отказывает протокол своими словами."""
    with pytest.raises(config.SettingsError) as refusal:
        config.read(env(RENDER_MESSAGES_MAX="1"))
    assert "не целое больше нуля" not in str(refusal.value)
    assert "сообщений на отрисовку" in str(refusal.value)


def test_the_chromium_path_comes_from_its_key_and_empty_is_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Исполняемый файл Chromium — из своего ключа; пусто или нет ключа — `None`."""
    monkeypatch.setenv(config.CHROMIUM_ENV, "/usr/bin/chromium")
    assert config.chromium_path() == "/usr/bin/chromium"
    monkeypatch.setenv(config.CHROMIUM_ENV, "")
    assert config.chromium_path() is None
    monkeypatch.delenv(config.CHROMIUM_ENV)
    assert config.chromium_path() is None


def record(**extra: object) -> logging.LogRecord:
    """Запись журнала службы в 2026-12-14T10:20:30.045Z с полями `extra`."""
    name = "ai_geo_audit.render.service"
    found = logging.LogRecord(name, logging.WARNING, "f", 1, "м %s", ("а",), None)
    found.created, found.msecs = 1_797_243_630.045, 45.0
    found.__dict__.update(extra)
    return found


def test_a_journal_line_is_json_with_utc_time_level_logger_message_and_extra() -> None:
    """Строка журнала — JSON: время UTC до мс, уровень, журнал, сообщение с подстановкой, поля
    `extra`; не-JSON значение — строкой; кириллица — как есть."""
    line = journal.Lines().format(record(error="Failure", where=Path("/x")))
    assert json.loads(line) == {
        "ts": "2026-12-14T10:20:30.045+0000",
        "level": "WARNING",
        "logger": "ai_geo_audit.render.service",
        "message": "м а",
        "error": "Failure",
        "where": "/x",
    }
    assert "м а" in line


def test_a_journal_line_carries_the_traceback() -> None:
    """Запись с исключением — поле `exc` с трассировкой."""
    try:
        raise RuntimeError("сбой")
    except RuntimeError:
        found = record()
        found.exc_info = sys.exc_info()
    fields = json.loads(journal.Lines().format(found))
    assert fields["exc"].startswith("Traceback")
    assert "RuntimeError: сбой" in fields["exc"]
    assert "exc" not in json.loads(journal.Lines().format(record()))


@pytest.fixture
def root_logger() -> Iterator[logging.Logger]:
    """Корневой журнал вернётся к прежним обработчикам и уровню."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    try:
        yield root
    finally:
        root.handlers[:] = handlers
        root.setLevel(level)


def test_the_journal_setup_is_one_json_handler_to_stderr_at_info(
    root_logger: logging.Logger,
) -> None:
    """Журнал процесса: один обработчик — поток ошибок строками JSON, уровень INFO."""
    root_logger.addHandler(logging.NullHandler())
    journal.setup()
    [handler] = root_logger.handlers
    assert isinstance(handler, logging.StreamHandler)
    assert handler.stream is sys.stderr
    assert isinstance(handler.formatter, journal.Lines)
    assert root_logger.level == logging.INFO


def test_main_refuses_bad_settings_with_words_and_no_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Негодные настройки — выход с причиной словами, без трассировки, служба не поднята; журнал
    настроен до чтения."""
    calls: list[str] = []
    monkeypatch.setattr(journal, "setup", lambda: calls.append("journal"))

    def refused() -> config.ServiceSettings:
        calls.append("read")
        raise config.SettingsError("служба браузера не стартует: X — не задан")

    async def served(*args: object, **kwargs: object) -> None:
        calls.append("serve")

    monkeypatch.setattr(service, "read", refused)
    monkeypatch.setattr(service, "serve", served)
    with pytest.raises(SystemExit) as stop:
        service.main()
    assert stop.value.code == "служба браузера не стартует: X — не задан"
    assert stop.value.__cause__ is None
    assert stop.value.__suppress_context__
    assert calls == ["journal", "read"]


def test_main_serves_with_the_settings_it_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """Годные настройки — служба на их сокете, ключе, UID worker и пределах."""
    settings = config.read(env())
    seen: list[tuple[tuple[object, ...], dict[str, object]]] = []
    monkeypatch.setattr(journal, "setup", lambda: None)
    monkeypatch.setattr(service, "read", lambda: settings)

    async def served(*args: object, **kwargs: object) -> None:
        seen.append((args, kwargs))

    monkeypatch.setattr(service, "serve", served)
    service.main()
    assert seen == [
        (
            (settings.socket,),
            {"key": settings.key, "worker_uid": 10001, "limits": settings.limits},
        )
    ]


class FakeSocket:
    """Сокет пира: `getsockopt` отдаёт заданные байты и пишет свои аргументы."""

    def __init__(self, raw: bytes) -> None:
        self.raw = raw
        self.asked: list[tuple[int, int, int]] = []

    def getsockopt(self, level: int, option: int, size: int) -> bytes:
        self.asked.append((level, option, size))
        return self.raw


def uid_of(reader: Any, raw: bytes) -> tuple[int, list[tuple[int, int, int]]]:
    sock = FakeSocket(raw)
    return reader(sock), sock.asked


def test_the_linux_peer_uid_is_the_ucred_uid() -> None:
    """Linux: `SO_PEERCRED` уровня сокета, `struct ucred` — UID вторым полем."""
    uid, asked = uid_of(peer._linux, struct.pack("=iII", 41, 10002, 10001))
    assert uid == 10002
    assert asked == [(socket.SOL_SOCKET, getattr(socket, "SO_PEERCRED", 17), 12)]


def test_the_darwin_peer_uid_is_the_xucred_uid_of_version_zero() -> None:
    """macOS: `LOCAL_PEERCRED` уровня `SOL_LOCAL`, `struct xucred` 76 байт — версия 0 и UID; другая
    версия — отказ словами."""
    raw = struct.pack("=II", 0, 501) + bytes(68)
    uid, asked = uid_of(peer._darwin, raw)
    assert (uid, asked) == (501, [(0, 1, 76)])
    with pytest.raises(OSError, match="xucred версии 3, а ждали 0"):
        uid_of(peer._darwin, struct.pack("=II", 3, 501) + bytes(68))


def test_another_os_has_no_peer_uid(monkeypatch: pytest.MonkeyPatch) -> None:
    """ОС без своего способа — отказ словами с её именем; Linux и macOS — свои чтения."""
    monkeypatch.setattr(sys, "platform", "plan9")
    with pytest.raises(OSError, match="«plan9» не читается: только Linux и macOS"):
        peer.peer_uid(FakeSocket(b""))  # type: ignore[arg-type]
    assert dict(peer._READERS) == {"linux": peer._linux, "darwin": peer._darwin}


def test_a_whole_second_has_three_zero_digits_of_milliseconds() -> None:
    """Время записи — всегда три знака мс: у целой секунды — нули, а не пусто."""
    found = record()
    found.created, found.msecs = 1_797_243_630.0, 0.0
    assert json.loads(journal.Lines().format(found))["ts"] == "2026-12-14T10:20:30.000+0000"


def test_a_journal_line_keeps_only_the_extra_fields() -> None:
    """Свои поля записи `logging` в строку не идут — и после того, как другой форматтер дописал
    `message` и `asctime`."""
    found = record(error="x")
    logging.Formatter("%(asctime)s %(message)s").format(found)
    assert set(json.loads(journal.Lines().format(found))) == {
        "ts",
        "level",
        "logger",
        "message",
        "error",
    }
