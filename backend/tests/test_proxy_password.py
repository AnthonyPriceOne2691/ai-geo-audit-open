"""Пароль сайта прокси хоста (6б; A199, пятая и шестая строки) без root и без `htpasswd`: модуль
`deploy/proxy_site.py` на временном каталоге, подставной исполнитель отвечает за `htpasswd`.
Проверка файла паролей называет изъян без значений; `proxy password` пишет хеш и открытый текст
один раз, пароль идёт в `htpasswd` только через stdin; `proxy forget-password` снимает открытый
текст. Шаблон прокси собирается из двух подстановок, оставшаяся — отказ."""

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

#: Записи файла паролей — выдуманные хеши своего вида.
BCRYPT = "$2y$05$" + "a" * 53
#: Граница цены: 7 — годен, дороже — изъян.
BCRYPT7 = "$2y$07$" + "a" * 53
APR1 = "$apr1$abcdefgh$" + "b" * 22
DES = "abcdefghijklm"
NAME = "ai-geo-audit"


def site() -> ModuleType:
    """Модуль пароля и шаблона — из папки скрипта выката; нет модуля — падает тест, а не сбор."""
    return importlib.import_module("proxy_site")


@dataclass
class Ran:
    code: int = 0
    out: str = ""
    err: str = ""


@dataclass
class Runner:
    """Подставной `htpasswd`: `-niB` отвечает строкой bcrypt, `-vb` — кодом `empty_code`."""

    calls: list[tuple[str, ...]] = field(default_factory=list)
    stdins: list[bytes | None] = field(default_factory=list)
    empty_code: int = 3
    hashed: str = f"{NAME}:{BCRYPT}\n\n"
    make_code: int = 0

    def run(self, argv: list[str] | tuple[str, ...], **kw: object) -> Ran:
        self.calls.append(tuple(argv))
        stdin = kw.get("stdin")
        self.stdins.append(stdin if isinstance(stdin, bytes) else None)
        if tuple(argv[:2]) == ("htpasswd", "-vb"):
            return Ran(self.empty_code)
        return Ran(self.make_code, self.hashed if not self.make_code else "")


@pytest.fixture
def places(tmp_path: Path) -> Any:
    for folder in ("nginx", "etc"):
        (tmp_path / folder).mkdir()
    return site().Places(
        passwords=tmp_path / "nginx" / "ai-geo-audit.htpasswd",
        plain=tmp_path / "etc" / "site-password",
    )


def owners() -> dict[str, int]:
    """Владелец и группа в тесте — пользователь прогона: root машины тест не берёт."""
    return {"uid": os.getuid(), "gid": os.getgid()}


def lay(places: Any, text: str, mode: int = 0o640) -> Path:
    path: Path = places.passwords
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)
    return path


def test_a199_good_bcrypt_and_apr1_files_pass(places: Any) -> None:
    """A199, пятая строка: годны только bcrypt не дороже цены 7 и apr1 — с ними и правами 640
    изъянов нет; `htpasswd -vb` с пустым паролем зовётся на каждую запись и не подходит."""
    lay(places, f"{NAME}:{BCRYPT}\nsecond:{APR1}\nthird:{BCRYPT7}\n")
    runner = Runner()
    assert site().password_problems(places, runner, **owners()) == []
    path = str(places.passwords)
    assert runner.calls == [
        ("htpasswd", "-vb", path, NAME, ""),
        ("htpasswd", "-vb", path, "second", ""),
        ("htpasswd", "-vb", path, "third", ""),
    ]


ROW = f"{NAME}:{BCRYPT}\n"
BAD = [
    ("права 644", ROW, 0o644, {}, "права файла паролей 644 — нужны 640"),
    ("владелец не root", ROW, 0o640, {"uid": -1}, "владелец файла паролей — не root"),
    ("группа не nginx", ROW, 0o640, {"gid": -1}, "группа файла паролей — не группа nginx"),
    ("{PLAIN}", f"{NAME}:{{PLAIN}}открытый-пароль\n", 0o640, {}, "запись 1: открытый текст"),
    ("DES", f"{NAME}:{DES}\n", 0o640, {}, "запись 1: хеш DES"),
    ("{SHA}", f"{NAME}:{{SHA}}c2hhLWhhc2gtdmFsdWU=\n", 0o640, {}, "запись 1: {SHA}"),
    ("{SSHA}", f"{NAME}:{{SSHA}}c3NoYS1oYXNoLXZhbA==\n", 0o640, {}, "запись 1: {SHA}"),
    ("чужой вид", f"{NAME}:$6$salt$hashhash\n", 0o640, {}, "запись 1: вид хеша — не bcrypt"),
    ("цена 8", f"{NAME}:$2y$08${'a' * 53}\n", 0o640, {}, "запись 1: bcrypt дороже 7 — дорого"),
    ("цена 12", f"{NAME}:$2b$12${'a' * 53}\n", 0o640, {}, "запись 1: bcrypt дороже 7 — дорого"),
    ("пустой файл", "", 0o640, {}, "файл паролей пуст"),
    ("запись без хеша", f"{NAME}\n", 0o640, {}, "запись 1: нет «:»"),
]


@pytest.mark.parametrize(("case", "text", "mode", "who", "why"), BAD, ids=[b[0] for b in BAD])
def test_a199_bad_password_file_is_named_without_values(
    places: Any, case: str, text: str, mode: int, who: dict[str, int], why: str
) -> None:
    """A199, пятая строка: права 644, владелец не root, группа не nginx, `{PLAIN}`, DES, `{SHA}`,
    `{SSHA}`, другой вид хеша, bcrypt дороже цены 7, пустой файл, запись без «:» — изъян назван,
    значений записи в тексте нет."""
    lay(places, text, mode)
    found = site().password_problems(places, Runner(), **(owners() | who))
    assert any(why in problem for problem in found), found
    secrets = [part for line in text.splitlines() for part in line.split(":")[1:] if part]
    assert not [value for value in secrets if any(value in problem for problem in found)], case


def test_a199_missing_file_and_empty_password_are_named(places: Any) -> None:
    """A199, пятая строка: файла нет — «сначала `proxy password`»; пустой пароль проходит
    `htpasswd -vb` — изъян записи."""
    assert site().password_problems(places, Runner(), **owners()) == [
        "файла паролей нет — сначала `proxy password`"
    ]
    lay(places, ROW)
    found = site().password_problems(places, Runner(empty_code=0), **owners())
    assert found == ["запись 1: пустой пароль подходит"]


def test_a199_link_instead_of_password_file_is_refused(places: Any, tmp_path: Path) -> None:
    """A199, пятая строка: файл паролей — ссылка: изъян, по ссылке скрипт не ходит."""
    target = tmp_path / "other"
    target.write_text(f"{NAME}:{BCRYPT}\n", encoding="utf-8")
    places.passwords.symlink_to(target)
    assert site().password_problems(places, Runner(), **owners()) == [
        "файл паролей — не обычный файл"
    ]


def test_a199_proxy_password_creates_both_files_once(places: Any) -> None:
    """A199, шестая строка: пароль не короче 24 знаков; хеш — `htpasswd -niB -C 5` с паролем
    через stdin, в аргументах его нет; файл паролей — 640, владелец и группа заданы; открытый
    текст — 600; строка вывода — без значения. Второй запуск — отказ, файлы прежние."""
    runner = Runner()
    line = site().make_password(places, runner, **owners())
    assert line == "пароль сайта создан — перенести владельцу"
    plain = places.plain.read_text(encoding="utf-8").strip()
    assert len(plain) >= 24 and plain not in line
    assert runner.calls == [("htpasswd", "-niB", "-C", "5", NAME)]
    assert runner.stdins == [plain.encode()]
    assert all(plain not in part for call in runner.calls for part in call)
    hashed = places.passwords.read_text(encoding="utf-8")
    assert hashed == f"{NAME}:{BCRYPT}\n"
    modes = [stat.S_IMODE(p.stat().st_mode) for p in (places.passwords, places.plain)]
    assert modes == [0o640, 0o600]
    assert site().password_problems(places, runner, **owners()) == []
    with pytest.raises(Refused, match="пароль сайта уже есть — ничего не перезаписано"):
        site().make_password(places, Runner(), **owners())
    assert places.plain.read_text(encoding="utf-8").strip() == plain


def test_a199_no_service_folder_names_env_init(places: Any) -> None:
    """Каталога `/etc/ai-geo-audit` нет — его заводит `env-init`: отказ словами, файла паролей нет,
    а не падение на записи открытого текста."""
    places.plain.parent.rmdir()
    runner = Runner()
    with pytest.raises(Refused, match=r"каталога .*/etc нет — сначала env-init"):
        site().make_password(places, runner, **owners())
    assert runner.calls == [] and not places.passwords.exists()


def test_a199_only_plain_text_left_also_refuses_a_second_password(places: Any) -> None:
    """A199, шестая строка: остался только открытый текст — второй `proxy password` тоже отказ."""
    places.plain.write_text("старый\n", encoding="utf-8")
    with pytest.raises(Refused, match="пароль сайта уже есть"):
        site().make_password(places, Runner(), **owners())
    assert not places.passwords.exists()


def test_a199_replace_writes_a_new_password_and_hash(places: Any) -> None:
    """Сверх: замена пароля поверх прежнего — `replace`: хеш нового пароля, что ушёл в
    `htpasswd` через stdin, на месте прежнего — прежний пароль больше не входит; открытый текст —
    новый, 600; затем `forget-password`, как у первого: открытый текст снят, файл паролей на
    месте."""
    site().make_password(places, Runner(), **owners())
    before = places.plain.read_text(encoding="utf-8").strip()
    runner = Runner(hashed=f"{NAME}:{APR1}\n")
    line = site().make_password(places, runner, replace=True, **owners())
    after = places.plain.read_text(encoding="utf-8").strip()
    assert line == "пароль сайта создан — перенести владельцу" and after not in line
    assert after != before and runner.stdins == [after.encode()]
    assert places.passwords.read_text(encoding="utf-8") == f"{NAME}:{APR1}\n"
    assert BCRYPT not in places.passwords.read_text(encoding="utf-8")
    modes = [stat.S_IMODE(p.stat().st_mode) for p in (places.passwords, places.plain)]
    assert modes == [0o640, 0o600]
    assert site().forget_password(places) == "открытый текст пароля сайта снят"
    assert not places.plain.exists() and places.passwords.exists()


@pytest.mark.parametrize(
    ("case", "runner", "why"),
    [
        ("код не 0", Runner(make_code=1), "htpasswd: код 1 — пароль сайта не создан"),
        ("не bcrypt", Runner(hashed=f"{NAME}:{DES}\n"), "htpasswd дал не bcrypt и не apr1"),
        ("чужое имя", Runner(hashed=f"other:{BCRYPT}\n"), "htpasswd дал не bcrypt и не apr1"),
    ],
)
def test_a199_bad_htpasswd_answer_writes_nothing(
    places: Any, case: str, runner: Runner, why: str
) -> None:
    """A199, шестая строка: `htpasswd` ответил кодом не 0 или не той строкой — отказ, ни
    хеша, ни открытого текста."""
    with pytest.raises(Refused, match=why):
        site().make_password(places, runner, **owners())
    assert not places.plain.exists() and not places.passwords.exists(), case


def test_a199_forget_password_removes_only_the_plain_text(places: Any) -> None:
    """A199, шестая строка: `proxy forget-password` снимает открытый текст, файл паролей
    остаётся; второй раз — «открытого текста нет»."""
    site().make_password(places, Runner(), **owners())
    assert site().forget_password(places) == "открытый текст пароля сайта снят"
    assert not places.plain.exists() and places.passwords.exists()
    assert site().forget_password(places) == "открытого текста пароля сайта нет"


def test_template_is_built_from_two_placeholders_and_a_leftover_is_refused() -> None:
    """Шаблон прокси: `@SITE@` и `@WEB@` — подставлены; оставшаяся подстановка — отказ с её
    именем."""
    text = "server_name @SITE@;\nproxy_pass http://@WEB@;\n"
    built = site().build(text, "ai-geo-audit.example.test", "127.0.0.1:18080")
    assert built == "server_name ai-geo-audit.example.test;\nproxy_pass http://127.0.0.1:18080;\n"
    with pytest.raises(Refused, match="файл прокси: осталась подстановка @OTHER@"):
        site().build(text + "@OTHER@\n", "ai-geo-audit.example.test", "127.0.0.1:18080")
