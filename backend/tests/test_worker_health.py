"""Здоровье воркера (Ч3.2а, A506; Ч3.2б, A512): в процессе — разбор регистрации с подставленными
часами, проверка своим клиентом по имени из файла имени (A512 (1)–(3)) и вход команды (порчи
судятся только ими, L175); подпроцессом — `python -m ai_geo_audit.worker.health` против Redis теста,
свободного порта и молчащего сервера и под долгой задачей воркера обвязки; страж — на боевых числах
сервиса. Файл имени — свой у каждого теста: умолчание в `/tmp` машины общее.
"""

from __future__ import annotations

import contextlib
import datetime
import socket
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import masterkeys
import pytest
import redis_fakes
import redistools
import worker_jobs
import workertools
from redis import Redis
from rq.utils import now, utcformat
from rq.worker_registration import WORKERS_BY_QUEUE_KEY

from ai_geo_audit import config
from ai_geo_audit.queue import copies
from ai_geo_audit.queue.contract import QUEUE_NAME, audit_queue
from ai_geo_audit.worker import health, service

pytestmark = pytest.mark.usefixtures("hang_dump")

NOT_REGISTERED = "воркер не зарегистрирован в очереди audits"
STALE = "признак жизни воркера старше 120 с"
NO_QUEUE = "очередь не ответила"
HOST = socket.gethostname()
AT = datetime.datetime(2026, 12, 4, 12, 0, tzinfo=datetime.UTC)


@pytest.fixture
def client() -> Redis:
    """Клиент базы Redis сессии, база пустая."""
    db = redistools.session_db()
    redistools.flush(db)
    return redistools.client(db)


def ago(seconds: float, at: datetime.datetime = AT) -> datetime.datetime:
    """Момент за `seconds` с до `at`."""
    return at - datetime.timedelta(seconds=seconds)


def registration(host: str, beat: datetime.datetime | bytes) -> dict[bytes, bytes]:
    """Регистрация, как её отдаёт Redis: имя хоста и признак жизни в формате rq или сырыми
    байтами."""
    raw = beat if isinstance(beat, bytes) else utcformat(beat).encode()
    return {b"hostname": host.encode(), b"last_heartbeat": raw}


def plant(client: Redis, name: str, host: str, age: float) -> None:
    """Регистрация воркера в Redis теста, как её пишет rq: ключ воркера и реестр очереди; признак
    жизни — `age` с назад."""
    key = f"rq:worker:{name}"
    beat = utcformat(ago(age, now()))
    client.hset(key, mapping={"hostname": host, "last_heartbeat": beat, "queues": QUEUE_NAME})
    client.sadd(WORKERS_BY_QUEUE_KEY % QUEUE_NAME, key)


def named(tmp_path: Path, name: str = "свой") -> Path:
    """Файл имени воркера этой жизни в папке теста, как его пишет вход воркера до `work()`."""
    path = tmp_path / "rq-worker-name"
    path.write_text(name, encoding="utf-8")
    return path


def framed(call: Callable[[], object], limit: float) -> tuple[object, float]:
    """Вызов в потоке-демоне с рамкой: итог и время; не кончился за `limit` с — отказ теста."""
    found: list[object] = []
    started = time.monotonic()
    caller = threading.Thread(target=lambda: found.append(call()), daemon=True)
    caller.start()
    caller.join(limit)
    took = time.monotonic() - started
    assert found, f"вызов не кончился за {limit} с"
    return found[0], took


@contextlib.contextmanager
def dripping(every: float) -> Iterator[redis_fakes.FakeRedis]:
    """Подставной «Redis» по капле: рукопожатие проходит, реестр пуст, но каждой команде — ответ
    через `every` с. Каждый ответ укладывается в предел сокета, а сумма растёт с числом команд
    (L83)."""
    replies = {name: redis_fakes.FROZEN + reply for name, reply in redis_fakes.FULL.items()}
    replies[b"SISMEMBER"] = redis_fakes.FROZEN + b":0\r\n"
    stop = threading.Event()
    with redis_fakes.running(replies=replies) as fake:

        def thaw() -> None:
            while not stop.wait(every):
                fake.thaw()

        threading.Thread(target=thaw, daemon=True).start()
        try:
            yield fake
        finally:
            stop.set()


def test_a506_fresh_registration_is_healthy() -> None:
    """A506 (1) в процессе: регистрация с признаком жизни 10 с назад — здоров."""
    assert health.verdict(registration(HOST, ago(10)), AT) is None


def test_a506_no_registration_or_death_is_not_registered() -> None:
    """A506 (2) в процессе: регистрации нет (срок ключа истёк) — «воркер не зарегистрирован в
    очереди audits»; ключ со смертью (`death` пишет rq на выходе воркера) — тоже, и при свежем
    признаке жизни."""
    assert health.verdict({}, AT) == NOT_REGISTERED
    dead = registration(HOST, ago(10)) | {b"death": utcformat(ago(5)).encode()}
    assert health.verdict(dead, AT) == NOT_REGISTERED


def test_a506_heartbeat_older_than_the_threshold_is_stale() -> None:
    """A506 (3) в процессе: признак жизни 121 с назад — «признак жизни воркера старше 120 с»; ровно
    120 с — ещё здоров; поля нет или оно не разбирается — тоже «старше»."""
    assert health.verdict(registration(HOST, ago(121)), AT) == STALE
    assert health.verdict(registration(HOST, ago(120)), AT) is None
    broken = [{b"hostname": HOST.encode()}, registration(HOST, b"\xff"), registration(HOST, b"x")]
    for one in broken:
        assert health.verdict(one, AT) == STALE


def test_a512_registration_of_this_life_is_healthy(tmp_path: Path, client: Redis) -> None:
    """A512 (1) в процессе: в реестре очереди — регистрация этой жизни копии (имя из файла имени),
    признак жизни 10 с назад — здоров."""
    plant(client, "новое", HOST, 10)
    assert health.check(redistools.current_url(), named(tmp_path, "новое")) is None


def test_a512_only_the_previous_life_is_not_registered(tmp_path: Path, client: Redis) -> None:
    """A512 (2) в процессе: только регистрация прежней жизни копии — тот же hostname, свежая, ключ
    без `death` (SIGKILL) — «воркер не зарегистрирован в очереди audits»: до новой регистрации копия
    нездорова (L331)."""
    plant(client, "прежнее", HOST, 10)
    assert health.check(redistools.current_url(), named(tmp_path, "новое")) == NOT_REGISTERED


def test_a512_both_lives_are_healthy(tmp_path: Path, client: Redis) -> None:
    """A512 (3) в процессе: в реестре обе регистрации — прежней жизни и этой — здоров."""
    plant(client, "прежнее", HOST, 10)
    plant(client, "новое", HOST, 10)
    assert health.check(redistools.current_url(), named(tmp_path, "новое")) is None


def test_a512_key_outside_the_audits_registry_is_not_registered(
    tmp_path: Path, client: Redis
) -> None:
    """A512 в процессе: ключ воркера с именем из файла есть и свежий, но в реестре воркеров очереди
    audits его нет (воркер другой очереди) — «воркер не зарегистрирован в очереди audits»."""
    key, beat = "rq:worker:новое", utcformat(now())
    client.hset(key, mapping={"hostname": HOST, "last_heartbeat": beat, "queues": "другая"})
    client.sadd(WORKERS_BY_QUEUE_KEY % "другая", key)
    assert health.check(redistools.current_url(), named(tmp_path, "новое")) == NOT_REGISTERED


def test_a512_without_the_name_file_the_queue_is_not_asked(tmp_path: Path) -> None:
    """A512, разовый контейнер, в процессе: файла имени нет — «воркер не зарегистрирован в очереди
    audits» без запроса к очереди: на свободном порту ответ тот же, а не «очередь не ответила»."""
    closed = redis_fakes.url(redis_fakes.closed_port())
    assert health.check(closed, tmp_path / "rq-worker-name") == NOT_REGISTERED


def test_name_file_that_cannot_be_read_gives_no_name(tmp_path: Path) -> None:
    """Файл имени есть, но не читается — на его месте каталог: имени нет, как и без файла, — так
    обещает докстринг `read_name`. Исключение вместо этого команда здоровья отдала бы трассировкой,
    а не строкой причины: ловить надо `OSError`, а не только `FileNotFoundError`."""
    name_file = tmp_path / "rq-worker-name"
    name_file.mkdir()
    assert health.read_name(name_file) is None


def test_a506_check_says_the_queue_did_not_answer(tmp_path: Path) -> None:
    """A506 (4) в процессе: свободный порт и адрес, который клиент не разбирает, — «очередь не
    ответила», без исключения."""
    name_file = named(tmp_path)
    assert health.check(redis_fakes.url(redis_fakes.closed_port()), name_file) == NO_QUEUE
    assert health.check("ftp://127.0.0.1/0", name_file) == NO_QUEUE


def test_a506_check_cuts_a_silent_queue_by_the_total_term(tmp_path: Path) -> None:
    """A506 (5) в процессе: «Redis» принимает и молчит — «очередь не ответила» по общему сроку
    5 с от вызова: не раньше срока и не позже 6 с. Молчание с начала обрывает и предел сокета
    redis-py (5 с по умолчанию); срок от вызова судит капля — следующий тест."""
    name_file = named(tmp_path)
    with redis_fakes.running(silent=True) as fake:
        found, took = framed(lambda: health.check(fake.url, name_file), 10)
    assert found == NO_QUEUE
    assert health.HEALTH_SECONDS == 5
    assert health.HEALTH_SECONDS - 0.5 <= took <= 6, f"{took:.1f} с"


def test_a506_check_cuts_a_dripping_queue_by_the_total_term(tmp_path: Path) -> None:
    """A506 (5) в процессе, капля (L83, L148): «Redis» отвечает каждой команде через 3 с — каждый
    ответ в пределе сокета, а рукопожатие с чтением реестра дольше срока. «Очередь не ответила» —
    не раньше 5 с и не позже 6 с от вызова; поток запроса, что ещё ждёт, — демон: выходу команды
    он не мешает."""
    name_file = named(tmp_path)
    with dripping(3) as fake:
        before = set(threading.enumerate())
        started = time.monotonic()
        found = health.check(fake.url, name_file)
        took = time.monotonic() - started
        waiting = [t for t in threading.enumerate() if t not in before and t.is_alive()]
    assert found == NO_QUEUE
    assert health.HEALTH_SECONDS - 0.5 <= took <= 6, f"{took:.1f} с"
    assert waiting, "поток запроса уже кончился — капля не дотянула до срока"
    assert all(t.daemon for t in waiting), waiting


def test_a506_command_checks_the_config_queue_and_name_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A506 в процессе: команда зовёт проверку с адресом очереди и файлом имени из конфига (A512);
    здоров — выхода нет, иначе выход с одной строкой причины."""
    seen: list[tuple[str, Path]] = []
    answers: list[str | None] = [None, NO_QUEUE]

    def answer(url: str, name_file: Path) -> str | None:
        seen.append((url, name_file))
        return answers.pop(0)

    monkeypatch.setattr(health, "check", answer)
    health.main()
    with pytest.raises(SystemExit) as refused:
        health.main()
    assert refused.value.code == NO_QUEUE
    assert seen == [(config.storage.redis_url.get_secret_value(), config.worker.name_file)] * 2


def test_a506_live_numbers_keep_the_heartbeat_within_half_the_threshold(client: Redis) -> None:
    """A506 (7): боевые числа сервиса — признак жизни в простое (ожидание задачи rq —
    `WORKER_TTL_SECONDS` − 15, `rq/worker/base.py:442–443`) и под задачей
    (`job_monitoring_interval`) — не реже раза в 60 с, половины порога свежести 120 с (т[М]1)."""
    worker = service.build(client)
    assert health.FRESHNESS_SECONDS == 120
    half = health.FRESHNESS_SECONDS / 2
    assert (worker.dequeue_timeout <= half, worker.job_monitoring_interval <= half) == (True, True)


# --- подпроцессом ---------------------------------------------------------------------------


def health_run(env: dict[str, str], logs: Path, limit: float = 10) -> tuple[int | None, float, str]:
    """Команда здоровья подпроцессом в своём сеансе: код (None — не кончилась за `limit` с), время
    от запуска до выхода, весь вывод. Снятие — здесь же."""
    started = time.monotonic()
    process = workertools.start(env, logs, workertools.HEALTH)
    try:
        code: int | None = process.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        code = None
    took = time.monotonic() - started
    workertools.stop(process)
    return code, took, workertools.output(logs)


def clean(text: str, *secrets: str) -> bool:
    """В выводе нет трассировки и ни одной из строк `secrets` — адреса, порта, пароля."""
    return "Traceback" not in text and not any(secret in text for secret in secrets)


def test_a506_command_answers_by_the_registration_of_this_life(
    tmp_path: Path, master_file: masterkeys.MasterFile, client: Redis
) -> None:
    """A506 (1)–(3): регистраций нет, затем только чужая с тем же hostname — код 1, одна строка
    «воркер не зарегистрирован в очереди audits»; признак жизни своей (имя из файла имени) 121 с
    назад — код 1, «признак жизни воркера старше 120 с»; 10 с назад — код 0, вывода нет. Ни
    трассировки, ни адреса, ни пароля."""
    env = workertools.worker_env(redistools.current_url(), str(master_file.path), named(tmp_path))
    runs = [health_run(env, tmp_path / "none")]
    plant(client, "чужой", HOST, 10)
    runs.append(health_run(env, tmp_path / "other"))
    plant(client, "свой", HOST, 121)
    runs.append(health_run(env, tmp_path / "stale"))
    plant(client, "свой", HOST, 10)
    runs.append(health_run(env, tmp_path / "fresh"))
    found = [(code, text.strip()) for code, _took, text in runs]
    assert found == [(1, NOT_REGISTERED), (1, NOT_REGISTERED), (1, STALE), (0, "")]
    assert all(clean(text, "127.0.0.1", redistools.PASSWORD) for *_, text in runs)


def test_a506_command_on_a_closed_port_and_a_silent_queue(
    tmp_path: Path, master_file: masterkeys.MasterFile
) -> None:
    """A506 (4)–(5): свободный порт — код 1, одна строка «очередь не ответила»; «Redis» молчит
    после соединения — та же строка не позже 6 с от запуска (общий срок 5 с). Ни трассировки, ни
    адреса, ни порта, ни пароля. Срок — у команды без трассировщика покрытия, как в бою."""
    port, name_file = redis_fakes.closed_port(), named(tmp_path)
    closed_env = workertools.worker_env(redis_fakes.url(port), str(master_file.path), name_file)
    closed = health_run(closed_env, tmp_path / "closed")
    with redis_fakes.running(silent=True) as fake:
        silent_env = workertools.untraced(
            workertools.worker_env(fake.url, str(master_file.path), name_file)
        )
        silent = health_run(silent_env, tmp_path / "silent")
    for (code, _took, text), number in ((closed, port), (silent, fake.port)):
        assert (code, text.strip()) == (1, NO_QUEUE), text[-1500:]
        assert clean(text, "127.0.0.1", str(number), redis_fakes.PASSWORD)
    assert silent[1] <= 6, f"{silent[1]:.1f} с"


def test_a506_heartbeat_stays_fresh_under_a_long_task(
    tmp_path: Path, master_file: masterkeys.MasterFile, client: Redis
) -> None:
    """A506 (6): воркер обвязки с `worker_ttl` 5 с и признаком жизни под задачей раз в 2 с
    исполняет пробную задачу 3 шага по 4 с; команда здоровья — раз в 3 с по ходу задачи, имя — из
    файла, что записал вход воркера: каждая проба — код 0, регистрация не пропадает, признак жизни
    не старше 2 с и запаса 2 с."""
    name_file = tmp_path / "rq-worker-name"
    env = workertools.worker_env(redistools.current_url(), str(master_file.path), name_file)
    short = {worker_jobs.WORKER_TTL: "5", worker_jobs.MONITORING: "2"}
    logs = tmp_path / "worker"
    process = workertools.start(env | short, logs, workertools.HARNESS)
    probes: list[tuple[int | None, int, float]] = []
    try:
        assert workertools.wait_registered(client, process, 10), workertools.output(logs)[-1500:]
        job = audit_queue(client).enqueue(worker_jobs.steps, "a506-6", 3, 4.0)
        begun = time.monotonic() + 10
        while time.monotonic() < begun and not client.hget(worker_jobs.pids_key("a506-6"), job.id):
            time.sleep(0.02)
        start = time.monotonic()
        for n in (1, 2, 3):
            time.sleep(max(0.0, start + 3 * n - time.monotonic()))
            code, _took, _text = health_run(env, tmp_path / f"probe-{n}")
            found = workertools.registrations(client)
            beats = [b for b in map(copies.heartbeat, found) if b is not None]
            age = (now() - max(beats)).total_seconds() if beats else float("inf")
            probes.append((code, len(found), age))
    finally:
        workertools.stop(process)
    said = workertools.messages(logs)[-20:]
    assert [(code, count) for code, count, _age in probes] == [(0, 1)] * 3, (probes, said)
    assert max(age for *_, age in probes) <= 4, probes


def test_a512_command_without_the_name_file_is_not_registered(
    tmp_path: Path, master_file: masterkeys.MasterFile, client: Redis
) -> None:
    """A512, разовый контейнер: свежая регистрация с hostname этого хоста (признак жизни 10 с
    назад), а файла имени этой жизни нет — команда здоровья подпроцессом: код 1, одна строка
    «воркер не зарегистрирован в очереди audits»; регистрация того же hostname — не довод (L331)."""
    name_file = tmp_path / "rq-worker-name"
    env = workertools.worker_env(redistools.current_url(), str(master_file.path), name_file)
    plant(client, "прежний", HOST, 10)
    code, _took, text = health_run(env, tmp_path / "one")
    assert (code, text.strip()) == (1, NOT_REGISTERED), text[-1500:]
    assert not name_file.exists()
