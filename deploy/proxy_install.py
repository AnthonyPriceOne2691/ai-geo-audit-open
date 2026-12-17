"""Прокси хоста для скрипта выката — `proxy install` и `proxy rollback`: проверки машины до
записи (общие имена nginx, сервер по умолчанию, сертификат, файл паролей, `nginx -t`), копия
прежнего состояния, запись своих файлов и ссылки, `nginx -t` и перезагрузка с возвратом прежнего
при сбое, сверка чужих сайтов с замером до записи — откат при сдвиге, и он сверяется с тем же
замером. Только стандартная библиотека.

nginx машины общий: сбой нашего файла роняет перезагрузку всем, наш блок без имени стал бы
сервером по умолчанию. Поэтому каждый шаг, меняющий машину, идёт после проверки и с готовым
возвратом. Имена чужих сайтов в вывод не попадают — только число.
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from proxy_site import Places, Runner, password_problems, put
from worker_copies import RefusedError

#: Приставка общих имён nginx (зоны, форматы журналов, кэши) — одна на машину.
PREFIX = "ai_geo_audit_"
NGINX_TIMEOUT = 60.0
#: Вывод `nginx -T`: файл начинается строкой «# configuration file <путь>:».
FILE_RE = re.compile(r"^# configuration file (.+):$", re.MULTILINE)
LISTEN_RE = re.compile(r"^\s*listen\s+([^;]+);", re.MULTILINE)
NAME_RE = re.compile(r"^\s*server_name\s+([^;]+);", re.MULTILINE)
#: Имя сайта для сверки кодов — обычное имя с точкой: без `_`, масок и выражений.
SITE_RE = re.compile(r"(?i)[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+")
#: Общие имена уровня http в нашем файле.
SHARED_RE = re.compile(
    r"\bzone=([\w-]+)|\blog_format\s+([\w-]+)|\bshared:([\w-]+)|\bkeys_zone=([\w-]+)"
)
#: Строки предупреждений и ошибок `nginx -t`. Время и номер процесса в сравнение не идут: они есть,
#: когда журнал ошибок nginx — сам поток ошибок, и каждый раз новые.
NOTICE_RE = re.compile(r"(\[(?:warn|emerg|alert|crit|error)\] )(?:\d+#\d+: )?(.*)")
#: У чужих сайтов в `listen` есть `http2`, у нашего нет: nginx предупреждает о том файле, что стоит
#: дальше, хоть о нашем (проба 2026-12-15, nginx 1.27.5). Первое — сокет, о котором речь.
MIXED_RE = re.compile(r"\[warn\] protocol options redefined for (\S+) in ")
#: Прочие протоколы `listen`: разница с нашим — отказ, хотя бы рядом был и `http2`.
PROTOCOLS = frozenset({"ssl", "proxy_protocol", "quic"})
#: Сокеты, где сервер по умолчанию машины нужен всегда — и файлу одного обычного порта: второй порт
#: понадобится после выпуска сертификата.
SOCKETS = ("0.0.0.0:443", "0.0.0.0:80")
#: Прежнее состояние в каталоге хода: копии файла сайта и сниппета; метка — ссылки не было.
FIRST, SITE_COPY, SNIPPET_COPY = "proxy-first", "proxy-site.conf", "proxy-snippet.conf"
#: Метка хода: стоит от записи до удачной сверки чужих сайтов, у отката — до перезагрузки.
#: Осталась — файлы и работающий nginx могут расходиться, а соседей никто не проверил: следующий
#: ход сначала возвращает прежнее и загружает его.
PENDING = "proxy-pending"
#: Пауза после перезагрузки до сверки чужих сайтов: прежние рабочие процессы nginx ещё отвечают
#: (вывод по описанию сигнала HUP; проба — на стенде).
SETTLE = 2.0


@dataclass(frozen=True)
class Nginx:
    """Команды nginx машины; стенд оракула подставляет свои."""

    dump: tuple[str, ...] = ("nginx", "-T")
    test: tuple[str, ...] = ("nginx", "-t")
    reload: tuple[str, ...] = ("systemctl", "reload", "nginx")


def pause() -> None:
    time.sleep(SETTLE)


@dataclass
class Job:
    """С чем работают `proxy install` и `proxy rollback`: свои пути, исполнитель, каталог копии,
    проба кода чужого сайта по имени и ответа на чужое имя, строка хода; владелец — root. Группа
    nginx для файла паролей — вызовом: её читают из конфига машины, а его сперва надо вылечить от
    оборванного хода."""

    places: Places
    runner: Runner
    backup: Path
    probe: Callable[[str], int]
    stranger: Callable[[], object]
    say: Callable[[str], None]
    uid: int
    gid: Callable[[], int]
    nginx: Nginx = field(default_factory=Nginx)
    settle: Callable[[], None] = pause


@dataclass(frozen=True)
class Sight:
    """Чужое на машине в один момент: ответ на чужое имя и код каждого чужого сайта."""

    alien: object
    codes: Mapping[str, int]


def sections(text: str) -> dict[str, str]:
    """Вывод `nginx -T` по файлам: путь → текст."""
    marks = list(FILE_RE.finditer(text))
    ends = [mark.start() for mark in marks[1:]] + [len(text)]
    return {mark[1]: text[mark.end() : end] for mark, end in zip(marks, ends, strict=True)}


def mine(places: Places) -> set[str]:
    return {str(places.enabled), str(places.site), str(places.snippet)}


def foreign_files(job: Job) -> dict[str, str]:
    """Чужие файлы nginx машины — вывод `nginx -T` без своих."""
    done = job.runner.run(job.nginx.dump, timeout=NGINX_TIMEOUT)
    if done.code:
        raise RefusedError(f"nginx -T: код {done.code} — конфиг машины не читается")
    return {path: text for path, text in sections(done.out).items() if path not in mine(job.places)}


def shared_problems(foreign: Mapping[str, str], conf: str) -> list[str]:
    """Общие имена: нашей приставки нет в чужих файлах, у нас нет общих имён без неё."""
    theirs = sum(PREFIX in text for text in foreign.values())
    problems = [f"в чужих файлах nginx — имена {PREFIX}: {theirs}"] * bool(theirs)
    names = {name for match in SHARED_RE.finditer(conf) for name in match.groups() if name}
    bare = sorted(name for name in names if not name.startswith(PREFIX))
    return problems + [f"общее имя без приставки {PREFIX}: {name}" for name in bare]


def socket_of(address: str) -> str:
    """Сокет строки `listen`: порт без адреса и `*` — любой адрес IPv4, адрес без порта — порт 80.
    IPv6 — свой сокет: сервер по умолчанию IPv4 за него не отвечает."""
    if address.isdigit():
        return f"0.0.0.0:{address}"
    host, _, port = address.rpartition(":")
    if not port.isdigit():
        host, port = address, "80"
    return f"{'0.0.0.0' if host == '*' else host}:{port}"


def listens(text: str) -> list[tuple[str, set[str]]]:
    """Строки `listen` файла nginx: сокет и слова после адреса."""
    rows = [match[1].split() for match in LISTEN_RE.finditer(text)]
    return [(socket_of(words[0]), set(words[1:])) for words in rows]


def sockets(text: str, *, default: bool = False) -> set[str]:
    """Сокеты файла nginx; `default` — только с явным сервером по умолчанию."""
    return {
        socket
        for socket, words in listens(text)
        if not default or {"default_server", "default"} & words
    }


def mixed_http2(conf: str, foreign: Mapping[str, str]) -> set[str]:
    """Наши сокеты, где у чужих сайтов в `listen` есть `http2`, а прочие протоколы — как у нас:
    только о них «protocol options redefined» — не отказ."""
    ours = {socket: words & PROTOCOLS for socket, words in listens(conf)}
    theirs = [row for text in foreign.values() for row in listens(text) if row[0] in ours]
    other = {socket for socket, words in theirs if words & PROTOCOLS != ours[socket]}
    return {socket for socket, words in theirs if "http2" in words} - other


def other_sites(foreign: Mapping[str, str]) -> list[str]:
    """Имена чужих сайтов для сверки кодов."""
    names = {
        word for text in foreign.values() for m in NAME_RE.finditer(text) for word in m[1].split()
    }
    return sorted(name for name in names if SITE_RE.fullmatch(name))


def read(path: Path) -> str | None:
    if path.is_symlink():
        raise RefusedError(f"{path} — ссылка: скрипт по ссылкам не ходит")
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def plain(conf: str) -> bool:
    """Файл одного обычного порта — его ставит только `cert`, до выпуска сертификата."""
    return "ssl_certificate" not in conf


def checks(job: Job, site: str, conf: str, foreign: Mapping[str, str]) -> None:
    """Проверки до записи: общие имена, сервер по умолчанию, сертификат — если файл на него
    ссылается (файл одного обычного порта ставит `cert` до выпуска), файл паролей, место ссылки.
    Каждая — отказ до любой команды, меняющей машину."""
    if problems := shared_problems(foreign, conf):
        raise RefusedError("; ".join(problems))
    served = {one for text in foreign.values() for one in sockets(text, default=True)}
    needed = [*SOCKETS, *sorted(sockets(conf) - set(SOCKETS))]
    if missing := [one for one in needed if one not in served]:
        raise RefusedError(
            f"нет сервера по умолчанию: {', '.join(missing)} — наш блок стал бы им; правка "
            "общего файла — словом владельца"
        )
    live = job.places.letsencrypt / "live" / site / "fullchain.pem"
    if not plain(conf) and not live.is_file():
        raise RefusedError("сертификата на имя сайта нет — сначала `cert`")
    if problems := password_problems(job.places, job.runner, uid=job.uid, gid=job.gid()):
        raise RefusedError("файл паролей: " + "; ".join(problems))
    link = job.places.enabled
    taken = link.exists() or link.is_symlink()
    ours = link.is_symlink() and os.readlink(link) == str(job.places.site)
    if taken and not ours:
        raise RefusedError("на месте ссылки прокси — не наша ссылка: файл не тронут")


def same(job: Job, conf: str, snippet: str) -> bool:
    places = job.places
    linked = places.enabled.is_symlink()
    return linked and read(places.site) == conf and read(places.snippet) == snippet


def notices(text: str) -> set[str]:
    return {found[1] + found[2] for found in NOTICE_RE.finditer(text)}


def look(job: Job, names: Iterable[str]) -> Sight:
    return Sight(job.stranger(), {name: job.probe(name) for name in names})


def shifted(before: Sight, after: Sight) -> str:
    """Что ответило иначе — числом, без имён; пусто — всё прежнее."""
    problems = ["на чужое имя машина ответила иначе"] * (before.alien != after.alien)
    if moved := sum(before.codes[name] != after.codes[name] for name in before.codes):
        problems.append(f"чужие сайты ответили иначе: {moved} из {len(before.codes)}")
    return "; ".join(problems)


def tally(sight: Sight) -> str:
    """Итог сверки. Сайт, что молчит и до, и после, ей не виден — таких называет числом."""
    silent = sum(not code for code in sight.codes.values())
    rest = f"; молчат на порту TLS: {silent} — их сверка не видит" if silent else ""
    return f"чужих сайтов: {len(sight.codes)}, коды те же{rest}"


def drop(path: Path) -> None:
    """Свой файл снят; ссылка на его месте — отказ: по ссылкам скрипт не ходит."""
    if path.is_symlink():
        raise RefusedError(f"{path} — ссылка: скрипт по ссылкам не ходит")
    path.unlink(missing_ok=True)


def unlink(link: Path) -> None:
    """Своя ссылка в `sites-enabled` снята; на её месте не ссылка — не трогаем."""
    if link.is_symlink():
        link.unlink()


def keep(job: Job) -> None:
    """Копия прежнего состояния до записи: файл сайта и сниппет, если были; метка — ссылки не
    было."""
    places, backup = job.places, job.backup
    for source, name in ((places.site, SITE_COPY), (places.snippet, SNIPPET_COPY)):
        text = read(source)
        if text is None:
            drop(backup / name)
        else:
            put(backup / name, text.encode(), mode=0o600, uid=job.uid, gid=-1)
    if places.enabled.is_symlink():
        drop(backup / FIRST)
    else:
        put(backup / FIRST, b"", mode=0o600, uid=job.uid, gid=-1)


def lay(job: Job, conf: str, snippet: str) -> None:
    places = job.places
    put(places.site, conf.encode(), mode=0o644, uid=job.uid, gid=-1)
    put(places.snippet, snippet.encode(), mode=0o644, uid=job.uid, gid=-1)
    if not places.enabled.is_symlink():
        os.symlink(places.site, places.enabled)


def restore(job: Job) -> None:
    """Прежнее состояние из копии: файлы — копиями или сняты, ссылка — снята, если её не было.
    Снимается она первой: ссылка в никуда не дала бы nginx машины подняться."""
    places, backup = job.places, job.backup
    first = (backup / FIRST).exists()
    if first:
        unlink(places.enabled)
    for target, name in ((places.site, SITE_COPY), (places.snippet, SNIPPET_COPY)):
        text = read(backup / name)
        if text is None:
            drop(target)
        else:
            put(target, text.encode(), mode=0o644, uid=job.uid, gid=-1)
    if not first and not places.enabled.is_symlink():
        os.symlink(places.site, places.enabled)


def clear(job: Job) -> None:
    """Состояние до первой установки: ни ссылки, ни своих файлов."""
    unlink(job.places.enabled)
    drop(job.places.site)
    drop(job.places.snippet)


def nginx_test(job: Job) -> tuple[int, set[str]]:
    done = job.runner.run(job.nginx.test, timeout=NGINX_TIMEOUT)
    return done.code, notices(done.err)


def reload(job: Job) -> bool:
    return not job.runner.run(job.nginx.reload, timeout=NGINX_TIMEOUT).code


def undone(job: Job, undo: Callable[[Job], None]) -> None:
    """Прежнее состояние — `undo` — на место и в работающий nginx, затем пауза до замера. Метка
    хода стоит, пока оно не загружено."""
    put(job.backup / PENDING, b"", mode=0o600, uid=job.uid, gid=-1)
    undo(job)
    if nginx_test(job)[0]:
        raise RefusedError("после отката nginx -t не прошёл — перезагрузки нет")
    if not reload(job):
        raise RefusedError("перезагрузка после отката не прошла")
    drop(job.backup / PENDING)
    job.settle()


def resume(job: Job) -> None:
    """Прошлый ход оборван до удачной сверки — прежнее состояние из копии на место и в nginx: до
    `nginx -T` — недописанное его не сломает, и до замера чужих сайтов — иначе он снят с файла,
    который никто не проверил."""
    if (job.backup / PENDING).exists():
        undone(job, restore)
        job.say("прошлая установка оборвана — прежнее состояние возвращено")


def swap(job: Job, conf: str, snippet: str, before: set[str], forgiven: set[str]) -> None:
    """Запись, `nginx -t`, перезагрузка. Отказ, обрыв или молчащая команда — прежнее на место.
    Метка снята только отказом до перезагрузки: после неё что поднял nginx — неизвестно.
    Предупреждение о `http2` чужих сайтов на сокете из `forgiven` — не отказ: строка без пути и
    имён."""
    put(job.backup / PENDING, b"", mode=0o600, uid=job.uid, gid=-1)
    try:
        lay(job, conf, snippet)
        code, after = nginx_test(job)
        new = after - before
        mixed = {line for line in new if (m := MIXED_RE.match(line)) and m[1] in forgiven}
        untouched = bool(code or new - mixed)
        loaded = not untouched and reload(job)
    except BaseException:
        restore(job)
        raise
    if loaded:
        if mixed:
            job.say(
                "nginx предупредил: protocol options redefined — у чужих сайтов в listen есть "
                "http2, у нашего нет; установке это не мешает"
            )
        return
    restore(job)
    nginx_test(job)
    if untouched:
        drop(job.backup / PENDING)
        raise RefusedError("проверка конфига не прошла — ничего не перезагружено")
    raise RefusedError("перезагрузка не прошла — прежний файл на месте")


def install(job: Job, site: str, conf: str, snippet: str) -> None:
    """`proxy install`: оборванный прошлый ход — сначала прежнее состояние; проверки до записи; тот
    же файл — без изменений; `nginx -t` до записи; замер чужих сайтов; копия прежнего; запись;
    `nginx -t` — сбой или новое предупреждение: прежнее на место; перезагрузка — сбой: прежнее на
    место; чужие сайты сдвинулись — откат, и он сверяется с замером до записи."""
    resume(job)
    foreign = foreign_files(job)
    checks(job, site, conf, foreign)
    if same(job, conf, snippet):
        job.say("файл прокси без изменений — перезагрузки нет")
        return
    code, notes = nginx_test(job)
    if code:
        raise RefusedError("конфиг машины уже сломан — не трогаем")
    before = look(job, other_sites(foreign))
    job.say(f"проверки до записи — ок; чужих сайтов: {len(before.codes)}")
    keep(job)
    swap(job, conf, snippet, notes, mixed_http2(conf, foreign))
    job.settle()
    after = look(job, before.codes)
    if why := shifted(before, after):
        try:
            left = back(job, restore, before)
        except RefusedError as failure:
            raise RefusedError(
                f"{why}; откат не загружен: {failure}; наш блок ещё может отвечать, повтор — "
                "`proxy rollback`"
            ) from None
        end = f"; откат сделан, но прежнее не вернулось: {left}" if left else " — откат сделан"
        raise RefusedError(why + end)
    drop(job.backup / PENDING)
    job.say(f"прокси установлен; {tally(after)}")


def rollback(job: Job) -> None:
    """`proxy rollback` — одним шагом; оборванный прошлый ход — сначала прежнее состояние: с
    недописанным файлом конфиг машины не прочесть. Прежний файл — одного обычного порта: его
    поставил `cert`, часть первой установки, и откат снимает всё своё — без порта TLS он вёл бы в
    никуда. Замер — свой, до отката: со дня установки чужие сайты могли смениться."""
    resume(job)
    copy = read(job.backup / SITE_COPY)
    if copy is None and not (job.backup / FIRST).exists():
        raise RefusedError("копии прежнего файла прокси нет — откатывать нечего")
    before = look(job, other_sites(foreign_files(job)))
    if why := back(job, clear if copy is not None and plain(copy) else restore, before):
        raise RefusedError(f"прокси откатан; против замера до отката: {why}")


def back(job: Job, undo: Callable[[Job], None], before: Sight) -> str:
    """Шаги отката и сверка чужих сайтов с замером `before`: что ответило иначе или пусто."""
    undone(job, undo)
    after = look(job, before.codes)
    if why := shifted(before, after):
        return why
    job.say(f"прокси откатан; {tally(after)}")
    return ""
