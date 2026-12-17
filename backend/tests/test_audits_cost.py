"""Цена проверки ввода аудита (Ч3.9в1): запрос человека не останавливает сервис. Длинная метка и
длинный адрес страницы — отказ до дорогих шагов; проверки полей идут в потоке, а не в цикле событий.
Без базы и без порогов по часам: судится, какой шаг позван и где."""

from __future__ import annotations

import threading
import uuid
from typing import Any, cast

import pytest
from params_sample import ONE
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access.rights import Role
from ai_geo_audit.audits import address, create, launch, rules
from ai_geo_audit.audits.address import PageRefusal, page_path
from ai_geo_audit.audits.domain import AuditRefusedError, normalize_domain
from ai_geo_audit.audits.request_keys import Launch

#: Разные иероглифы: у кодека цена растёт вместе с числом разных знаков метки.
DISTINCT = "".join(chr(0x4E00 + step) for step in range(2000))
PAGE = "https://site.example/a#"


class Uncoded(str):
    """Метка после `nameprep`, которую в punycode не переводят."""

    __slots__ = ()

    def encode(self, *_: object) -> bytes:
        raise AssertionError("метку длиннее 63 знаков перевели в punycode")


@pytest.mark.parametrize("size", [64, 2000])
def test_a_long_label_is_refused_before_the_codec(
    size: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Метка длиннее 63 знаков отказана до punycode — у домена своими словами, у страницы «не
    разобрана»; `nameprep` её уже видел: он складывает знаки, и длину судят после него."""
    real = address.idna.nameprep
    monkeypatch.setattr(address.idna, "nameprep", lambda label: Uncoded(real(label)))
    host = DISTINCT[:size] + ".example"
    with pytest.raises(AuditRefusedError) as refused:
        normalize_domain(host)
    assert str(refused.value) == "метка длиннее 63 знаков — поправьте домен"
    assert page_path(f"https://{host}/", None) is PageRefusal.UNPARSED


def test_a_label_that_folds_to_its_limit_is_still_taken() -> None:
    """Длину метки судят после складывания: 2 × 40 знаков — 40 букв, а не «длиннее 63»."""
    folded = normalize_domain("é" * 40 + ".example")
    assert folded.canon == normalize_domain("é" * 40 + ".example").canon


def test_a_page_address_is_measured_before_it_is_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Адрес страницы целиком — до 4096 знаков: столько же с фрагментом ещё разбирается, на знак
    длиннее — «длиннее» без разбора. Управляющий знак назван раньше длины."""
    edge = PAGE + "f" * (4096 - len(PAGE))
    assert page_path(edge, "site.example") == "/a"

    def parsed(*_: object, **__: object) -> None:
        raise AssertionError("длинный адрес дошёл до разбора")

    monkeypatch.setattr(address, "parse", parsed)
    assert page_path(edge + "f", "site.example") is PageRefusal.TOO_LONG
    assert page_path(edge + "f\n", "site.example") is PageRefusal.CONTROL


class Idle:
    """Сессия без базы: запросов нет, транзакция чтений открыта до отката."""

    open = True

    def in_transaction(self) -> bool:
        return self.open

    async def rollback(self) -> None:
        self.open = False


async def test_the_fields_are_judged_off_the_event_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """Обе проверки полей — причины разом и само создание — идут в потоке и после отката чтений:
    пока они считают, сервис отвечает остальным, а соединение с базой свободно."""
    session = Idle()
    seen: list[tuple[str, bool, bool]] = []
    here = threading.get_ident()

    def noting(name: str, answer: Any) -> Any:
        def judged(*_: object) -> Any:
            seen.append((name, threading.get_ident() == here, session.open))
            if isinstance(answer, Exception):
                raise answer
            return answer

        return judged

    async def nothing(*_: object) -> None:
        return None

    async def version(*_: object) -> tuple[int, None]:
        return 1, None

    monkeypatch.setattr(create, "replayed", nothing)
    monkeypatch.setattr(rules, "pairs", nothing)
    monkeypatch.setattr(launch, "_active_version", version)
    monkeypatch.setattr(create, "_limits", lambda: ONE)
    monkeypatch.setattr(launch, "field_reasons", noting("причины", []))
    monkeypatch.setattr(create, "check_params", noting("создание", AuditRefusedError("слова")))
    request = Launch(1, "POST /api/audits", uuid.UUID(int=1), "a" * 64)
    with pytest.raises(launch.LaunchRefusedError, match="слова"):
        await launch.launch(cast("AsyncSession", session), {}, 1, Role.user, request)
    assert seen == [("причины", False, False), ("создание", False, False)]
