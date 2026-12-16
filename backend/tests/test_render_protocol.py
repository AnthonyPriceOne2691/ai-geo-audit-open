"""Узкий протокол службы браузера (A1432): кадр — длина и JSON, байты DOM и снимка — своими
кадрами с длиной; схема каждого кадра — до разбора следующего; первый кадр — с малым пределом
длины, до разбора JSON; ответ на вызов — HMAC-SHA256 вызова на ключе поколения, самого ключа в
кадрах нет; версии разные — названы обе. Протокол — чистый код кадров без сети: байты — в
разборщик своей стороны, наружу — сообщения или обрыв сессии с причиной словами; обрыв
окончателен.

Сверх примера — без номера: сообщения обеих сторон доходят такими, какими отправлены; поток по
байту — те же сообщения; кадр ровно в предел — целый; причины обрыва — разные слова; отказ службы —
код из закрытого списка, слова к нему даёт worker; пределы — ключи настроек без умолчаний в коде,
читаются в момент вызова."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import struct
import zlib
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass

import pytest
from hang_guard import WATCH, no_hang
from pydantic import ValidationError

from ai_geo_audit import config
from ai_geo_audit.render import config as render_config
from ai_geo_audit.render import protocol

#: Пределы теста: тело первого кадра — до 256 байт, прочих — до 4 КиБ, сообщений на отрисовку — 8.
LIMITS = protocol.Limits(first=256, frame=4096, messages=8)
SERVICE, WORKER = protocol.Side.SERVICE, protocol.Side.WORKER
URL = "https://site.example/"
VIEW = protocol.View(width=4, height=3)
DOM = b"<html><head></head><body><h1>a</h1></body></html>"
#: Ключи пределов протокола и условные значения теста — заведомо не настоящие.
LIMIT_KEYS = {
    "RENDER_FIRST_FRAME_MAX_BYTES": 384,
    "RENDER_FRAME_MAX_BYTES": 70_001,
    "RENDER_MESSAGES_MAX": 13,
}
#: Поле настроек worker по ключу предела.
LIMIT_FIELDS = {
    "RENDER_FIRST_FRAME_MAX_BYTES": "first_frame_max_bytes",
    "RENDER_FRAME_MAX_BYTES": "frame_max_bytes",
    "RENDER_MESSAGES_MAX": "messages_max",
}


@pytest.fixture(autouse=True)
def watched() -> Iterator[None]:
    """Каждый тест — под сторожем `WATCH` с: разборщик, что не отдаёт `None`, падает своей
    причиной, а не висит."""
    with no_hang(WATCH):
        yield


def png(width: int, height: int) -> bytes:
    """Годный PNG: IHDR, IDAT с чёрными строками RGB, IEND."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = struct.pack(">I", zlib.crc32(kind + body))
        return struct.pack(">I", len(body)) + kind + body + crc

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    rows = b"".join(b"\x00" + bytes(width * 3) for _ in range(height))
    image = chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + image


def hello(version: int = protocol.VERSION) -> protocol.Hello:
    """«Вход» worker: версия и свежий вызов."""
    return protocol.Hello(version=version, challenge=secrets.token_bytes(protocol.CHALLENGE_BYTES))


def render(markup: str = "<h1>a</h1>") -> protocol.Render:
    """«Отрисуй» разметки по адресу `site.example` в виде теста."""
    return protocol.Render(url=URL, markup=markup, view=VIEW)


def proof() -> protocol.Proof:
    """Ответ службы на случайный вызов случайным ключом."""
    return protocol.prove(secrets.token_bytes(16), secrets.token_bytes(protocol.CHALLENGE_BYTES))


def result() -> protocol.Result:
    """Итог «отрисована»: DOM и снимок окна вида."""
    screen = png(VIEW.width, VIEW.height)
    return protocol.Result(
        outcome=protocol.Outcome.RENDERED, reason=None, marks=(), dom=DOM, screen=screen
    )


def frame(body: bytes) -> bytes:
    """Кадр из тела как есть: заголовок длины протокола и тело."""
    return protocol.HEADER.pack(len(body)) + body


def bodies(data: bytes) -> list[bytes]:
    """Тела кадров потока по порядку."""
    found: list[bytes] = []
    at = 0
    while at < len(data):
        (size,) = protocol.HEADER.unpack_from(data, at)
        at += protocol.HEADER.size
        found.append(data[at : at + size])
        at += size
    return found


def as_json(message: protocol.Message) -> dict[str, object]:
    """JSON кадра сообщения словарём; у итога — его первый кадр."""
    value = json.loads(bodies(protocol.encode(message))[0])
    assert isinstance(value, dict)
    return value


def framed(value: object, *, size: int | None = None) -> bytes:
    """Кадр JSON значения; `size` — длина тела: JSON тот же, добит пробелами."""
    body = json.dumps(value).encode()
    assert size is None or len(body) <= size
    return frame(body if size is None else body.ljust(size))


def replaced(value: object, old: object, new: object) -> object:
    """Значение с `new` на месте каждого `old` на любой глубине: порча поля без его имени."""
    if isinstance(value, dict):
        return {name: replaced(item, old, new) for name, item in value.items()}
    if isinstance(value, list):
        return [replaced(item, old, new) for item in value]
    return new if value == old else value


def spoiled_result(spoil: Callable[[dict[str, object]], object]) -> bytes:
    """Итог, чей кадр JSON испорчен `spoil`; кадры байтов DOM и снимка — как были."""
    head, *blobs = bodies(protocol.encode(result()))
    return framed(spoil(json.loads(head))) + b"".join(frame(blob) for blob in blobs)


def taken(decoder: protocol.Decoder) -> list[protocol.Message]:
    """Все целые сообщения разборщика по порядку; обрыв — `ProtocolError` наружу."""
    got: list[protocol.Message] = []
    while (message := decoder.take()) is not None:
        got.append(message)
    return got


def decoded(side: protocol.Side, data: bytes) -> list[protocol.Message]:
    """Сообщения потока `data` у стороны `side`, затем конец потока."""
    decoder = protocol.Decoder(side, LIMITS)
    decoder.feed(data)
    got = taken(decoder)
    decoder.eof()
    return got


def versions(worker: int, service: int) -> str:
    """Причина обрыва при разных версиях — словами спеки."""
    return f"версии протокола у worker и службы разные: {worker} и {service}"


@dataclass(frozen=True, slots=True)
class Broken:
    """Случай A1432: сторона разбора, порча и начало причины. `opened` — перед порчей годное
    начало стороны («вход» или ответ на вызов); `tail` — после порчи годный кадр: он не
    разбирается."""

    side: protocol.Side
    spoil: Callable[[], bytes]
    reason: str
    opened: bool = True
    tail: bool = True


def with_extra(head: dict[str, object]) -> dict[str, object]:
    """Кадр JSON с полем сверх схемы."""
    return {**head, "extra": 1}


def off_list(head: dict[str, object]) -> object:
    """Кадр итога с исходом не из закрытого списка."""
    return replaced(head, protocol.Outcome.RENDERED.value, "drawn")


#: A1432: порчи по порядку примера и сверх него — по стороне разбора.
BROKEN = {
    "frame-over-limit": Broken(
        SERVICE, lambda: protocol.HEADER.pack(LIMITS.frame + 1), protocol.FRAME_TOO_LONG
    ),
    "extra-field": Broken(
        SERVICE,
        lambda: framed(with_extra(as_json(protocol.Session(audit_id=7)))),
        protocol.OFF_SCHEMA,
    ),
    "address-not-a-string": Broken(
        SERVICE, lambda: framed(replaced(as_json(render()), URL, 5)), protocol.OFF_SCHEMA
    ),
    "not-json": Broken(SERVICE, lambda: frame(b'{"\xff'), protocol.OFF_SCHEMA),
    "service-message-at-the-service": Broken(
        SERVICE, lambda: protocol.encode(proof()), protocol.OFF_SCHEMA
    ),
    "result-over-limit": Broken(
        WORKER, lambda: protocol.HEADER.pack(LIMITS.frame + 1), protocol.FRAME_TOO_LONG
    ),
    "result-extra-field": Broken(WORKER, lambda: spoiled_result(with_extra), protocol.OFF_SCHEMA),
    "outcome-off-the-list": Broken(WORKER, lambda: spoiled_result(off_list), protocol.OFF_SCHEMA),
    "no-proof-but-a-result": Broken(
        WORKER, lambda: protocol.encode(result()), protocol.NO_PROOF, opened=False
    ),
    "no-proof-and-the-end": Broken(
        WORKER, lambda: b"", protocol.NO_PROOF, opened=False, tail=False
    ),
}


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_nan_and_infinity_in_a_body_are_not_json(constant: str) -> None:
    """NaN и бесконечность — не числа JSON: тело с ними — обрыв «не JSON», а не разбор поля."""
    decoder = protocol.Decoder(SERVICE, LIMITS)
    body = f'{{"type": "session", "audit_id": {constant}}}'.encode()
    opening = hello()
    decoder.feed(protocol.encode(opening) + frame(body))
    assert decoder.take() == opening
    with pytest.raises(protocol.ProtocolError) as ended:
        decoder.take()
    assert str(ended.value).startswith(protocol.OFF_SCHEMA)
    assert "не JSON в UTF-8" in str(ended.value)


@pytest.mark.parametrize("case", list(BROKEN))
def test_a1432_a_broken_frame_ends_the_session(case: str) -> None:
    """A1432: кадр больше предела; JSON не по схеме — лишнее поле, адрес не строкой, не JSON,
    сообщение не своей стороны, исход не из закрытого списка; ответа на вызов нет — первым пришёл
    итог или поток кончился. У каждого — обрыв сессии с причиной словами; годный кадр после порчи
    не разбирается: обрыв окончателен, следующий `take` — та же причина; сообщение до порчи
    отдано."""
    broken = BROKEN[case]
    opening = hello() if broken.side is SERVICE else proof()
    closing = protocol.End() if broken.side is SERVICE else result()
    begin = protocol.encode(opening) if broken.opened else b""
    tail = protocol.encode(closing) if broken.tail else b""
    decoder = protocol.Decoder(broken.side, LIMITS)
    decoder.feed(begin + broken.spoil() + tail)
    got: list[protocol.Message] = []
    with pytest.raises(protocol.ProtocolError) as ended:
        while (message := decoder.take()) is not None:
            got.append(message)
        decoder.eof()
    assert str(ended.value).startswith(broken.reason)
    assert re.search("[а-яё]{3}", str(ended.value))
    assert got == ([opening] if broken.opened else [])
    with pytest.raises(protocol.ProtocolError) as again:
        decoder.take()
    assert str(again.value) == str(ended.value)


@pytest.mark.parametrize("side", [SERVICE, WORKER], ids=["service", "worker"])
@pytest.mark.parametrize("spoil", ["header-only", "json-padded", "not-json"])
def test_a1432_the_first_frame_is_cut_before_json(side: protocol.Side, spoil: str) -> None:
    """A1432: первый кадр длиннее малого предела — обрыв по заголовку длины, до разбора JSON: на
    одном заголовке, когда тела ещё нет; годный первый кадр, добитый пробелами до предела плюс
    байт, и не JSON той же длины — причина та же, длина, а не схема."""
    over = LIMITS.first + 1
    [head] = bodies(protocol.encode(hello() if side is SERVICE else proof()))
    data = {
        "header-only": protocol.HEADER.pack(over),
        "json-padded": frame(head.ljust(over)),
        "not-json": frame(b"\xff" * over),
    }[spoil]
    decoder = protocol.Decoder(side, LIMITS)
    decoder.feed(data)
    with pytest.raises(protocol.ProtocolError) as cut:
        decoder.take()
    assert str(cut.value).startswith(protocol.FIRST_TOO_LONG)


def key_forms(key: bytes) -> list[bytes]:
    """Ключ в записях, которыми его можно положить в кадр: байты, hex, base64 обоих алфавитов."""
    forms = [key, key.hex().encode(), key.hex().upper().encode()]
    for coded in (base64.b64encode(key), base64.urlsafe_b64encode(key)):
        forms += [coded, coded.rstrip(b"=")]
    return forms


def test_a1432_the_key_is_never_in_a_frame() -> None:
    """A1432: ответ на вызов — HMAC-SHA256 вызова на ключе поколения: разбор у worker даёт ровно
    его; ключа в кадре службы нет ни байтами, ни hex, ни base64 — на 64 случайных парах ключа и
    вызова."""
    for _ in range(64):
        key = secrets.token_bytes(16)
        challenge = secrets.token_bytes(protocol.CHALLENGE_BYTES)
        data = protocol.encode(protocol.prove(key, challenge))
        assert [form for form in key_forms(key) if form in data] == []
        [answer] = decoded(WORKER, data)
        assert isinstance(answer, protocol.Proof)
        expected = hmac.new(key, challenge, hashlib.sha256).digest()
        assert hmac.compare_digest(answer.mac, expected)


@pytest.mark.parametrize("step", [1, 9])
def test_a1432_other_protocol_versions_are_named(step: int) -> None:
    """A1432: «вход» с другой версией — обрыв у службы словами «версии протокола у worker и службы
    разные: X и Y», X — версия worker, Y — службы; отказ службы со своей версией — у worker те же
    слова, его версия первой."""
    other = protocol.VERSION + step
    with pytest.raises(protocol.ProtocolError) as at_service:
        decoded(SERVICE, protocol.encode(hello(other)))
    assert str(at_service.value) == versions(other, protocol.VERSION)
    refusal = protocol.Refusal(code=protocol.RefusalCode.VERSION, version=other)
    with pytest.raises(protocol.ProtocolError) as at_worker:
        decoded(WORKER, protocol.encode(refusal))
    assert str(at_worker.value) == versions(protocol.VERSION, other)


def test_only_the_first_frame_has_the_small_limit() -> None:
    """Первый кадр ровно в малый предел — целый; следующий длиннее малого предела — целый до
    предела кадра включительно; на байт длиннее — обрыв «кадр длиннее предела»."""
    first, long = hello(), render("x" * (LIMITS.first * 2))
    whole = framed(as_json(first), size=LIMITS.first) + framed(as_json(long), size=LIMITS.frame)
    assert decoded(SERVICE, whole) == [first, long]
    decoder = protocol.Decoder(SERVICE, LIMITS)
    decoder.feed(whole + framed(as_json(long), size=LIMITS.frame + 1))
    with pytest.raises(protocol.ProtocolError) as cut:
        taken(decoder)
    assert str(cut.value).startswith(protocol.FRAME_TOO_LONG)


def test_break_reasons_are_distinct_words() -> None:
    """Причины обрыва — слова, разные, и ни одна не начало другой: начало причины называет
    порчу."""
    reasons = [protocol.FIRST_TOO_LONG, protocol.FRAME_TOO_LONG, protocol.OFF_SCHEMA]
    reasons.append(protocol.NO_PROOF)
    assert all(re.search("[а-яё]{3}", reason) for reason in reasons)
    clashes = [
        (one, other)
        for at, one in enumerate(reasons)
        for to, other in enumerate(reasons)
        if at != to and other.startswith(one)
    ]
    assert clashes == []


def test_messages_come_back_as_they_were_sent() -> None:
    """Сообщения worker разбирает служба, сообщения службы — worker: значения те же, байты DOM и
    снимка — побайтно; кадры подряд одним куском — все сообщения по порядку."""
    from_worker: list[protocol.Message] = [
        hello(),
        protocol.Session(audit_id=7),
        render(),
        protocol.End(),
    ]
    assert decoded(SERVICE, b"".join(map(protocol.encode, from_worker))) == from_worker
    from_service: list[protocol.Message] = [proof(), result(), result()]
    assert decoded(WORKER, b"".join(map(protocol.encode, from_service))) == from_service


def test_a_stream_byte_by_byte_gives_the_same_messages() -> None:
    """Поток по байту — те же сообщения: до последнего байта итога его нет, `take` — `None`."""
    sent: list[protocol.Message] = [proof(), result()]
    data = b"".join(map(protocol.encode, sent))
    decoder = protocol.Decoder(WORKER, LIMITS)
    got: list[protocol.Message] = []
    for at in range(len(data) - 1):
        decoder.feed(data[at : at + 1])
        got += taken(decoder)
    assert got == sent[:1]
    decoder.feed(data[-1:])
    assert taken(decoder) == sent[1:]


def test_service_refusals_are_codes_named_by_the_worker() -> None:
    """Отказ службы — код из закрытого списка, слова к нему даёт worker: «служба уже отработала
    сессию» — и первым кадром, и после ответа на вызов; код вне списка — обрыв по схеме."""
    spent = protocol.Refusal(code=protocol.RefusalCode.SPENT)
    for start in (b"", protocol.encode(proof())):
        with pytest.raises(protocol.ProtocolError, match=r"^служба уже отработала сессию$"):
            decoded(WORKER, start + protocol.encode(spent))
    other = replaced(as_json(spent), protocol.RefusalCode.SPENT.value, "любой")
    with pytest.raises(protocol.ProtocolError) as off:
        decoded(WORKER, framed(other))
    assert str(off.value).startswith(protocol.OFF_SCHEMA)


def use_limits(monkeypatch: pytest.MonkeyPatch, values: Mapping[str, int]) -> None:
    """Ключи пределов `values` — в окружении, прочие не заданы; объект настроек собран заново:
    код читает `config.render` в момент вызова."""
    for name in LIMIT_KEYS:
        monkeypatch.delenv(name, raising=False)
    for name, value in values.items():
        monkeypatch.setenv(name, str(value))
    monkeypatch.setattr(config, "render", config.RenderSettings())


def test_limits_are_read_from_their_keys_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Пределы протокола — ключи настроек: их видят `env_names()` и сверка образца окружения;
    значения — те, что заданы, в момент вызова."""
    assert set(LIMIT_KEYS) <= set(config.env_names())
    use_limits(monkeypatch, LIMIT_KEYS)
    assert protocol.limits() == protocol.Limits(first=384, frame=70_001, messages=13)


@pytest.mark.parametrize("key", sorted(LIMIT_KEYS))
def test_an_unset_limit_is_refused_by_its_name(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    """Умолчаний в коде нет: незаданный ключ предела — отказ при чтении с именем ключа, без
    значений."""
    use_limits(monkeypatch, {name: value for name, value in LIMIT_KEYS.items() if name != key})
    with pytest.raises(config.NotSetError, match=re.escape(f"не задан `{key}`")):
        protocol.limits()


FLOOR = "предел первого кадра — от 128 байт и не больше предела кадра, а не"


@pytest.mark.parametrize(
    ("first", "frame", "messages", "words"),
    [
        (127, 4096, 8, f"{FLOOR} 127 при 4096"),
        (4097, 4096, 8, f"{FLOOR} 4097 при 4096"),
        (256, 4096, 1, "сообщений на отрисовку — от 2, а не 1"),
    ],
)
def test_limits_below_the_floor_are_refused_with_words(
    first: int, frame: int, messages: int, words: str
) -> None:
    """Пределы вне пола протокола — отказ словами с обоими числами."""
    with pytest.raises(ValueError, match=f"^{re.escape(words)}$"):
        protocol.Limits(first=first, frame=frame, messages=messages)


def test_limits_at_the_floor_are_good() -> None:
    """Границы годны: малый предел ровно в пол и ровно в предел кадра, сообщений — ровно пол."""
    floor = protocol.Limits(first=128, frame=128, messages=2)
    assert (floor.first, floor.frame, floor.messages) == (128, 128, 2)


def broken_after(
    side: protocol.Side, *chunks: bytes, limits: protocol.Limits = LIMITS
) -> tuple[list[protocol.Message], str]:
    """Сообщения потока до обрыва и причина обрыва целиком; обрыва нет — тест падает."""
    decoder = protocol.Decoder(side, limits)
    decoder.feed(b"".join(chunks))
    got: list[protocol.Message] = []
    with pytest.raises(protocol.ProtocolError) as ended:
        while (message := decoder.take()) is not None:
            got.append(message)
        decoder.eof()
    return got, str(ended.value)


HELLO, PROOF = hello(), proof()
AT_SERVICE, AT_WORKER = protocol.encode(HELLO), protocol.encode(PROOF)
RESULT = protocol.encode(result())
#: Порча: сторона, байты после годного начала (`None` — без него) и причина обрыва целиком.
WORDS = {
    "repeated-field": (SERVICE, frame(b'{"type":"end","type":"end"}'), "не JSON в UTF-8"),
    "not-utf-8": (SERVICE, frame(b'{"type":"\xff"}'), "не JSON в UTF-8"),
    "not-an-object": (SERVICE, framed([1]), "не объект JSON"),
    "no-type": (SERVICE, framed({"audit_id": 7}), "нет строки «type»"),
    "type-is-a-number": (SERVICE, framed({"type": 5}), "нет строки «type»"),
    "unknown-type": (SERVICE, framed({"type": "x"}), "сообщение не той стороны или неизвестное"),
    "second-hello": (SERVICE, protocol.encode(hello()), "вход — только первым кадром"),
    "second-proof": (WORKER, protocol.encode(proof()), "вход — только первым кадром"),
}


@pytest.mark.parametrize("case", list(WORDS))
def test_an_off_schema_frame_is_named_by_its_own_words(case: str) -> None:
    """Кадр не по схеме после годного начала — причина целиком: начало `OFF_SCHEMA` и что не так."""
    side, spoiled, why = WORDS[case]
    opening, begin = (HELLO, AT_SERVICE) if side is SERVICE else (PROOF, AT_WORKER)
    assert broken_after(side, begin, spoiled) == ([opening], f"кадр не по схеме: {why}")


def test_the_first_frame_must_be_the_entry() -> None:
    """Первым кадром служба ждёт «вход», worker — ответ на вызов или отказ: иное — обрыв своими
    словами; поток без ответа на вызов — у worker тоже обрыв, у службы — ровный конец."""
    session = protocol.encode(protocol.Session(audit_id=7))
    assert broken_after(SERVICE, session) == ([], "кадр не по схеме: первым кадром ждали «вход»")
    no_proof = "ответа на вызов нет"
    assert broken_after(WORKER, RESULT) == ([], f"{no_proof}: первым пришёл не ответ на вызов")
    assert broken_after(WORKER, b"") == ([], f"{no_proof}: служба закрыла соединение")
    assert decoded(SERVICE, b"") == []


def test_too_long_frames_are_named_with_both_numbers() -> None:
    """Кадр длиннее предела — причина с длиной и пределом: у первого кадра — малый предел, у
    прочих — предел кадра."""
    first = protocol.HEADER.pack(257)
    assert broken_after(SERVICE, first) == (
        [],
        "первый кадр длиннее малого предела: 257 байт при пределе 256",
    )
    next_one = protocol.HEADER.pack(4097)
    assert broken_after(SERVICE, AT_SERVICE, next_one) == (
        [HELLO],
        "кадр длиннее предела: 4097 байт при пределе 4096",
    )


@pytest.mark.parametrize("cut", ["header", "body", "result-head", "result-dom"])
def test_a_stream_cut_inside_a_message_is_a_break(cut: str) -> None:
    """Поток кончился посреди сообщения — в заголовке длины, в теле, после JSON итога, после DOM —
    обрыв теми же словами; он окончателен: второй `eof` и `take` — та же причина."""
    head, dom, _ = bodies(RESULT)
    rest = {
        "header": b"\x00",
        "body": RESULT[: len(head)],
        "result-head": frame(head),
        "result-dom": frame(head) + frame(dom),
    }[cut]
    decoder = protocol.Decoder(WORKER, LIMITS)
    decoder.feed(AT_WORKER + rest)
    assert taken(decoder) == [PROOF]
    for ending in (decoder.eof, decoder.eof, decoder.take):
        with pytest.raises(protocol.ProtocolError) as ended:
            ending()
        assert str(ended.value) == "поток кончился посреди кадра: кадр не дочитан"


def test_nothing_is_kept_after_a_break() -> None:
    """Обрыв окончателен и по памяти: накопленное снято, байты после него не копятся."""
    decoder = protocol.Decoder(WORKER, LIMITS)
    head, dom, _ = bodies(RESULT)
    decoder.feed(AT_WORKER + frame(head) + frame(dom) + protocol.HEADER.pack(LIMITS.frame + 1))
    with pytest.raises(protocol.ProtocolError):
        taken(decoder)
    decoder.feed(b"x" * 64)
    assert (bytes(decoder._buffer), decoder._blobs) == (b"", [])


def test_messages_per_render_are_counted_from_the_entry_to_the_render() -> None:
    """Счёт сообщений на отрисовку: вход — вне счёта, предел включительно, «отрисуй» у службы и
    итог у worker начинают счёт заново; сверх предела — обрыв с его числом."""
    limits = protocol.Limits(first=256, frame=4096, messages=2)
    session, page = protocol.Session(audit_id=7), render()
    said, drawn = protocol.encode(session), protocol.encode(page)
    words = "сообщений на отрисовку больше предела: предел 2"
    assert broken_after(SERVICE, AT_SERVICE, said * 3, limits=limits) == (
        [HELLO, session, session],
        words,
    )
    again = AT_SERVICE + said + drawn + said * 3
    assert broken_after(SERVICE, again, limits=limits) == (
        [HELLO, session, page, session, session],
        words,
    )
    decoder = protocol.Decoder(WORKER, limits)
    decoder.feed(AT_WORKER + RESULT * 5)
    assert taken(decoder) == [PROOF, *[result()] * 5]


def test_a_frame_is_compact_json_in_utf_8_after_its_length() -> None:
    """Кадр — длина тела сетевым порядком и компактный JSON в UTF-8: кириллица — как есть, без
    пробелов между полями; у итога за JSON — кадры DOM и снимка."""
    body = (
        '{"type":"render","url":"https://site.example/","markup":"<p>я</p>",'
        '"view":{"width":4,"height":3}}'
    ).encode()
    assert protocol.encode(render("<p>я</p>")) == struct.pack(">I", len(body)) + body
    whole = result()
    head, dom, screen = bodies(protocol.encode(whole))
    assert head == b'{"type":"result","outcome":"rendered","reason":null,"marks":[]}'
    assert (dom, screen) == (whole.dom, whole.screen)


#: Записи ключа предела: годные и негодные у службы (`render.config`) — знак, `_`, пробелы по краям,
#: не ASCII-цифры, дробь, степень, ноль.
WRITTEN = ["1", "384", "0012", "+5", "-1", "0", "5_000", " 5", "5 ", "٥", "５", "5.0", "1e3"]


@pytest.mark.parametrize("raw", WRITTEN)
@pytest.mark.parametrize("key", sorted(LIMIT_KEYS))
def test_worker_and_service_take_the_same_limit_strings(
    monkeypatch: pytest.MonkeyPatch, key: str, raw: str
) -> None:
    """Мелочь 3 r4: запись ключа предела worker берёт тогда и только тогда, когда её берёт служба:
    одна строка `.env` не роняет старт службы при живом worker и наоборот; значение — то же."""
    service_takes = render_config.limit_problem(raw) is None
    monkeypatch.setenv(key, raw)
    try:
        taken = getattr(config.RenderSettings(), LIMIT_FIELDS[key])
    except ValidationError:
        taken = None
    assert (taken is not None, taken) == (service_takes, int(raw) if service_takes else None)
