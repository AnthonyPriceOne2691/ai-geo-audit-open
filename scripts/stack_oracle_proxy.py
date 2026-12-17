"""Шаг живого подъёма «прокси хоста» (6б; вторые строки A199–A207, A210; A208; A209, `cert` при
живом сертификате): настоящие `deploy.py proxy …`, `cert` и `verify --proxy` от root против nginx
машины джобы `stack` и поднятого стека — до сервера.

Порядок — как в памятке: пароль, сертификат, установка, сверка; затем отказы 413, 502 и 504 по
образцам договора, замена пароля, откат и снова установка. nginx машины собирает и снимает
помощник `deploy_check_proxy.py`, запросы с паролем — он же: значения наружу не идут (A183).
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from stack_oracle_check import DEPLOY, OWNER, must, root, sudo
from stack_oracle_check import HELPER as VALUES
from stack_oracle_compose import StepError
from stack_oracle_observe import last_line

if TYPE_CHECKING:
    from stack_oracle import Run

HELPER = str(Path(__file__).resolve().parent / "deploy_check_proxy.py")
CONTRACT = Path(__file__).resolve().parents[1] / "contracts" / "api-refusals.json"
SITE = f"ai-geo-audit.{OWNER['SITE_DOMAIN']}"
ENV = {"PROXY_SITE": SITE}
#: Сертификат стенда — свой корень клиента проб: OpenSSL берёт файл из окружения.
CHAIN = {"SSL_CERT_FILE": f"/etc/letsencrypt/live/{SITE}/fullchain.pem"}
API, WEB = "ai-geo-audit-api-1", "ai-geo-audit-web-1"
HEALTH, HTML = "/api/health", "text/html"
PASSWORD = "пароль сайта создан — перенести владельцу"  # noqa: S105 — строка вывода, не пароль
INSTALLED = "прокси установлен; чужих сайтов: 2, коды те же"
#: У чужих сайтов стенда `http2`, у нашего блока его нет: предупреждение nginx — строкой.
MIXED = (
    "nginx предупредил: protocol options redefined — у чужих сайтов в listen есть http2, у нашего "
    "нет; установке это не мешает"
)
ROLLED = "прокси откатан; чужих сайтов: 2, коды те же"
GREEN, NO_TLS11 = "прокси: ок — ", "прокси: не проверено — TLS 1.1 не проверено"
#: Через сколько секунд закрыты незаконченные заголовки — конец строки о медленном клиенте.
HEADERS_RE = re.compile(r"заголовки — через ([0-9]+) с$")
#: Строк `verify --proxy`: файл паролей и десять проб.
ROWS = 11
#: Общие имена нашего файла — в `nginx -T` после отката их нет.
OURS = "ai_geo_audit_"
#: Предел тела — 1 МиБ: ровно столько проходит; путь, которого у сервиса нет.
LIMIT, NOWHERE = 1 << 20, "/api/x"
#: Ответ 504 web — через 30 с, прокси не раньше 35.
TIMED_OUT = (30.0, 31.0)
BACK = 60.0
#: Предел одной команды: у `verify --proxy` одни медленные клиенты и поток запросов — до минуты.
COMMAND = 600.0


def command(said: list[str], *argv: str, chain: bool = False) -> list[str]:
    """Команда скрипта выката от root: строки без времени; код не 0 — красное его строками и
    причиной: отказ скрипт пишет в поток ошибок."""
    done = sudo(DEPLOY, *argv, limit=COMMAND, env=CHAIN if chain else {})
    said.append(done.stdout + done.stderr)
    rows = [line.split(" ", 1)[-1] for line in done.stdout.splitlines()]
    if done.returncode:
        red = [row for row in rows if row.startswith("прокси: красное")]
        red.append(last_line(done.stdout, done.stderr))
        raise StepError(f"{' '.join(argv[:2])}: код {done.returncode}; {'; '.join(red)}")
    return rows


def need(label: str, rows: list[str], text: str) -> None:
    if text not in rows:
        raise StepError(f"{label}: нет «{text}»")


def shown(text: str, prior: dict[str, str]) -> str:
    """Красное стенда — для открытого журнала: пароль сайта прячет помощник стенда, значения файла
    сервера и прежнюю пару роли сервиса — помощник подъёма (A183)."""
    for helper, env in ((HELPER, ENV), (VALUES, prior)):
        done = sudo(helper, "mask", data=text, env=env)
        if done.returncode:
            return f"причина не показана: код {done.returncode}"
        text = done.stdout
    return text


def helped(label: str, *argv: str, data: str | None = None) -> str:
    """Режим помощника: его вывод; отказ — красное с причиной его словами."""
    done = sudo(HELPER, *argv, env=ENV, data=data)
    if done.returncode:
        why = done.stderr.strip().rpartition("отказ: ")[2] or f"код {done.returncode}"
        raise StepError(f"{label}: {why}")
    return str(done.stdout).strip()


def ask(method: str = "GET", path: str = HEALTH, size: int = 0, whose: str = "now") -> Any:
    """Запрос с паролем сайта через прокси — помощником."""
    return json.loads(helped(f"запрос {method} {path}", "ask", method, path, str(size), whose))


def back(label: str) -> None:
    """Стек снова отвечает через прокси — иначе следующая проба судила бы не то."""
    end = time.monotonic() + BACK
    while (status := ask()["status"]) != 200:
        if time.monotonic() > end:
            raise StepError(f"{label}: через {BACK:.0f} с после возврата — {status}")
        time.sleep(1)


def refusal(name: str, answer: dict[str, Any]) -> None:
    """Отказ прокси или web — образец договора с этим `id`: код, тип, тело; в кэш не идёт."""
    found = json.loads(CONTRACT.read_text(encoding="utf-8"))["proxy"]
    sample = next(item for item in found if item["id"] == name)
    try:
        body = json.loads(answer["body"])
    except ValueError:
        body = None
    got = (answer["status"], answer["type"], body)
    if got != (sample["status"], sample["headers"]["content-type"], sample["body"]):
        raise StepError(f"{name}: {answer['status']}, не образец договора")
    if "no-store" not in (answer["cache"] or ""):
        raise StepError(f"{name}: ответ без no-store")


def served(answer: dict[str, Any]) -> None:
    """Ответил сервис, а не прокси: номер запроса в ответе ставит только он."""
    status = answer["status"]
    if status == 413 or status >= 500 or not answer["rid"]:
        raise StepError(f"тело ровно 1 МиБ: {status}, не ответ сервиса")


def page(answer: dict[str, Any]) -> None:
    """Отказ на странице, а не на `/api`, — страница самого nginx, без версии."""
    kind, body = answer["type"] or "", answer["body"]
    mine = (answer["status"], answer["server"], kind.partition(";")[0]) == (502, "nginx", HTML)
    if not mine or "502 Bad Gateway" not in body or "nginx/" in body:
        raise StepError(f"страница отказа на /: {answer['status']}, не страница nginx без версии")


def refusals(run: Run) -> str:
    """A207: тело на байт больше предела и ровно в предел; web остановлен — отказ самого прокси, на
    `/api` — JSON, на странице — страница nginx; api на паузе — отказ web через 30 с, раньше предела
    прокси (A210). После каждой — стек снова отвечает."""
    refusal("proxy-too-large", ask("POST", NOWHERE, LIMIT + 1))
    served(ask("POST", NOWHERE, LIMIT))
    run.docker("stop", WEB, limit="docker")
    try:
        refusal("proxy-bad-gateway", ask())
        page(ask(path="/"))
    finally:
        run.docker("start", WEB, limit="docker")
    back("web")
    run.docker("pause", API, limit="docker")
    try:
        answer = ask()
    finally:
        run.docker("unpause", API, limit="docker")
    refusal("proxy-gateway-timeout", answer)
    if not TIMED_OUT[0] <= answer["took"] <= TIMED_OUT[1]:
        raise StepError(f"proxy-gateway-timeout: через {answer['took']:.0f} с, а не 30")
    back("api")
    return (
        "413, 502 и 504 по образцам договора, тело ровно 1 МиБ — ответ сервиса, 504 — через "
        f"{answer['took']:.0f} с"
    )


def replaced(said: list[str]) -> str:
    """Замена пароля: прежний не входит, новый — входит, без перезагрузки nginx."""
    helped("прежний пароль", "keep")
    need("proxy password --replace", command(said, "proxy", "password", "--replace"), PASSWORD)
    codes = [ask(whose=whose)["status"] for whose in ("prior", "now")]
    if codes != [401, 200]:
        raise StepError(f"замена пароля: прежний — {codes[0]}, новый — {codes[1]}")
    return "прежний пароль — 401, новый — 200"


def checked(said: list[str]) -> str:
    """`verify --proxy` — все строки «ок»; «не проверено» — только TLS 1.1 у клиента машины."""
    rows = command(said, "verify", "--proxy", "--rehearsal", chain=True)
    found = [row for row in rows if row.startswith("прокси: ")]
    skipped = [row for row in found if row.startswith(NO_TLS11)]
    wrong = [row for row in found if not row.startswith(GREEN) and row not in skipped]
    if wrong or len(found) != ROWS:
        raise StepError(f"verify --proxy: строк {len(found)} из {ROWS}; {'; '.join(wrong)}")
    spent = [took[1] for row in found if (took := HEADERS_RE.search(row))]
    if len(spent) != 1:
        raise StepError("verify --proxy: нет строки о сроке незаконченных заголовков")
    return (
        f"verify --proxy — {len(found) - len(skipped)} из {ROWS} ок"
        + (", TLS 1.1 клиент машины не умеет" if skipped else "")
        + f"; незаконченные заголовки закрыты через {spent[0]} с"
    )


def beside(when: str) -> None:
    """Чужое на машине, до установки и после: имени, которого нет, отвечает сервер машины, чужой
    сайт говорит на http2."""
    helped(f"чужое имя, {when}", "stranger")
    helped(f"http2 чужого сайта, {when}", "http2")


def installed(label: str, said: list[str]) -> None:
    """Установка прошла, и предупреждение nginx о `http2` её не остановило."""
    rows = command(said, "proxy", "install")
    need(label, rows, MIXED)
    need(label, rows, INSTALLED)


def lived(run: Run, said: list[str]) -> str:
    beside("до установки")
    need("proxy password", command(said, "proxy", "password"), PASSWORD)
    rows = command(said, "cert")
    if not any(row.startswith("сертификат есть, действует до ") for row in rows):
        raise StepError("cert: нет «сертификат есть, действует до …»")
    installed("proxy install", said)
    beside("после установки")
    done = [checked(said)]
    helped("строка запроса", "query")
    helped("вход без пароля по http2", "locked")
    done += ["строки запроса в журналах прокси нет", "без пароля и по http2 — 401"]
    done += [refusals(run), replaced(said)]
    need("proxy rollback", command(said, "proxy", "rollback"), ROLLED)
    config = root("nginx", "-T")
    must(config, "nginx -T")
    if OURS in config.stdout:
        raise StepError("proxy rollback: имена прокси остались в nginx -T")
    installed("повторный proxy install", said)
    back("повторная установка")
    return "; ".join([*done, "откат снял всё своё, повторная установка — 200"])


def proxied(run: Run, said: list[str], prior: dict[str, str]) -> str:
    """Стенд прокси целиком: вывод команд — в `said`, пароля сайта в нём, в журналах хода и
    nginx нет; уборка — и на красном, причина красного не теряется; маска — до уборки: она снимает
    и файлы пароля."""
    nginx = helped("стенд прокси", "stand")
    red = ""
    try:
        line = lived(run, said)
        found = helped("поиск пароля сайта", "leaks", data="\n".join(said))
        if found != "0":
            raise StepError(f"пароль сайта в выводе или журнале: {found}")
    except StepError as failure:
        red = shown(str(failure), prior)
        raise StepError(red) from None
    finally:
        # Проба: зелёный прокси остаётся стоять — его снимает блок «снять всё».
        done = sudo(HELPER, "clean") if red else root("true")
        if done.returncode:
            why = f"уборка стенда прокси: код {done.returncode}"
            raise StepError(f"{red}; {why}" if red else why)
    return (
        f"прокси: {nginx}; пароль, cert, install — чужих сайтов 2, коды те же; чужому имени до и "
        "после отвечает сервер машины, чужой сайт говорит на http2; предупреждение nginx о http2 — "
        f"строкой, установка прошла; {line}; пароля в выводе — 0"
    )
