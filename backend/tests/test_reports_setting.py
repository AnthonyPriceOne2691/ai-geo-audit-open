"""Стоп-лист из настройки (A1022): путь к файлу — в окружении worker, файл читается при каждой
сборке; негодный список — файл «не выпущен» и тревога, процесс при этом работает.

Этап — на настоящих фиксациях (`filetools`); чтение списка и строка старта — без базы."""

from __future__ import annotations

import logging
from codecs import BOM_UTF8
from pathlib import Path

import pytest
import reports_sample as sample
from filetools import Work, at_file_stage, file_steps, files, outbox, use_service, use_stoplist
from sqlalchemy.ext.asyncio import AsyncEngine
from test_checks_record import JOB_A
from test_reports_stage import STEP, alert

from ai_geo_audit import config
from ai_geo_audit.checks.stage import Ending
from ai_geo_audit.reports import setting
from ai_geo_audit.reports.stage import run_file
from ai_geo_audit.reports.stoplist import StopListError
from ai_geo_audit.worker import __main__ as entry

NOT_SET = "стоп-лист не задан"
#: Запись с разметкой, которой стоп-лист не знает, — второй строкой файла.
UNKNOWN = "zzканарейк\nzz[секрет]\n"
#: Вид настройки — содержимое файла (None — файла нет, путь не задан — пустая строка) и причина
#: для инженера; у экрана причина одна — `NOT_SET`.
CASES: dict[str, tuple[bytes | str | None, str]] = {
    "путь не задан": ("", f"{NOT_SET}: путь не задан"),
    "файла нет": (None, f"{NOT_SET}: файла нет"),
    "файл пуст": (b"", f"{NOT_SET}: записей нет"),
    "неизвестная разметка": (UNKNOWN.encode(), f"{NOT_SET}: строка 2 — неизвестная разметка"),
}
#: Сверх примеров: в файле одни пояснения; файл не в UTF-8; на месте файла — папка, её создаёт
#: докер, когда на машине файла нет; в файле одна метка порядка байтов.
MORE: dict[str, tuple[bytes | str | None, str]] = {
    "одни пояснения": (b"# list\n\n", f"{NOT_SET}: записей нет"),
    "не UTF-8": ("zzрф\n".encode("cp1251"), f"{NOT_SET}: файл не читается"),
    "папка": ("папка", f"{NOT_SET}: файл не читается"),
    "одна метка": (BOM_UTF8, f"{NOT_SET}: записей нет"),
}


def given(monkeypatch: pytest.MonkeyPatch, folder: Path, what: bytes | str | None) -> None:
    """Настройка стоп-листа по случаю из `CASES` и `MORE`."""
    path = folder / "given.txt"
    if isinstance(what, bytes):
        path.write_bytes(what)
    elif what == "папка":
        path.mkdir()
    use_stoplist(monkeypatch, "" if what == "" else path)


@pytest.mark.parametrize("case", CASES)
async def test_a1022_without_a_fit_stoplist_the_file_is_withheld(
    committed: AsyncEngine,
    redis_url: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    case: str,
) -> None:
    """A1022: путь не задан; файла нет; файл пуст; неизвестная разметка — `withheld` «стоп-лист не
    задан» и одна тревога, у разметки — с номером строки; самой строки нет ни в тревоге, ни в
    причине, ни в журнале."""
    use_service(monkeypatch, redis_url, tmp_path)
    what, why = CASES[case]
    given(monkeypatch, tmp_path, what)
    number = await at_file_stage(committed)
    ended = await run_file(Work(committed, number, JOB_A), stopping=lambda: False)
    [found] = await files()
    assert (ended, found["state"], found["reason"]) == (Ending.DONE, "withheld", NOT_SET)
    assert (await file_steps(), outbox()) == ([STEP], [alert(number, why)])
    assert f"аудит № {number}, версия 1 — {why}" in caplog.text
    assert "секрет" not in caplog.text


@pytest.mark.parametrize("case", CASES | MORE)
def test_a1022_the_startup_names_the_problem_and_the_worker_starts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture, case: str
) -> None:
    """A1022: на старте негодный список — строкой с причиной, воркер стартует; самой строки с
    разметкой нет. Случаи сверх примера — одни пояснения, не UTF-8, папка на месте файла, одна
    метка порядка байтов."""
    what, why = (CASES | MORE)[case]
    given(monkeypatch, tmp_path, what)
    assert started(monkeypatch, caplog) == [
        f"REPORT_STOPLIST_FILE: {why} — файлы отчётов не выйдут"
    ]
    assert "секрет" not in caplog.text


def test_a1022_a_fit_stoplist_gives_no_startup_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A1022: годный список — строки старта о нём нет."""
    given(monkeypatch, tmp_path, sample.STOPLIST.encode())
    assert started(monkeypatch, caplog) == []


def started(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> list[str]:
    """Вход воркера с подставными журналами, очередью и работой: строки предупреждений; воркер
    дошёл до работы."""
    ran: list[str] = []
    monkeypatch.setattr(entry, "setup_logging", lambda: None)
    monkeypatch.setattr(entry, "guard_process", lambda: None)
    monkeypatch.setattr(entry, "check_startup", ran.append)
    monkeypatch.setattr(entry.service, "check_queue", lambda url: None)
    monkeypatch.setattr(entry.service, "run", lambda url, name_file: ran.append("работа"))
    with caplog.at_level(logging.WARNING):
        entry.main()
    assert ran == ["worker", "работа"]
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def test_a1022_the_stoplist_is_read_at_every_build(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A1022: годный список читается при каждой сборке — правка файла видна без перезапуска."""
    path = tmp_path / "given.txt"
    given(monkeypatch, tmp_path, "zzдром\n".encode())
    first = setting.stoplist()
    path.write_text("zzрф\n", encoding="utf-8")
    second = setting.stoplist()
    assert [found.found("на zzдром") for found in (first, second)] == [True, False]
    assert [found.found("на zzрф") for found in (first, second)] == [False, True]
    path.unlink()
    with pytest.raises(StopListError):
        setting.stoplist()


def test_a_byte_order_mark_does_not_weaken_the_first_entry(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Сверх примеров: файл с меткой порядка байтов в начале — первая строка та же запись, что без
    метки: домен ищется в обоих видах."""
    zone = "zzрф"
    given(monkeypatch, tmp_path, BOM_UTF8 + f".{zone}\n".encode())
    found = setting.stoplist()
    shown = [f"https://zz.{form}/a" for form in (zone, zone.encode("idna").decode())]
    assert [found.found(text) for text in shown] == [True, True]


def test_a1022_the_path_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """A1022: путь — `REPORT_STOPLIST_FILE`; без него — не задан."""
    assert config.ReportSettings().stoplist_file == ""
    monkeypatch.setenv("REPORT_STOPLIST_FILE", "/run/report/stoplist.txt")
    assert config.ReportSettings().stoplist_file == "/run/report/stoplist.txt"
