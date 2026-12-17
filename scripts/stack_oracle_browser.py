"""Образ службы browser в прогоне оракула, своим модулем.

Сборка и тесты (Ч4.7а3; A1912, A1913): образ собирается из копии прогона с профилем seccomp клона
джобы, на нём же идут тесты Chromium — с ограничениями, с какими служба живёт в бою. Зовёт
публикация (`stack_oracle_publish.py`) до первой отправки: в реестр уходит ровно тот образ, что
прошёл тесты. На запросе на слияние то же делает джоба `tests`, равенство держит тест.

Живой подъём (Ч4.7а2, К7): образ для стека, суд контейнера службы у первого и второго `up` и
передача поднятого стека стенду (`stack_stand.py`) — зовёт `stack_oracle_up.py`. Красное —
`StepError` или строки причин для приговора шага; значений в них нет (A183).
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from stack_oracle_compose import StepError, tag

if TYPE_CHECKING:
    from stack_oracle import Run

#: Контейнер службы с ключом поколения создаёт сервер сбросом на каждом `up` (К8) — у второго `up`
#: её Id новый, а не прежний, как у прочих.
BROWSER = "ai-geo-audit-browser-1"
#: Передача стека стенду в `RUNNER_TEMP`: метки образов и тома машины до шага — уборку после
#: стенда ведёт `stack_stand.py` функцией `teardown` шага.
HANDOFF = "live-up.json"
#: Профиль seccomp службы (К6) собирает шаг джобы до оракула: файл вне git, в копию прогона
#: `git archive` его не кладёт, а без него образ browser не собирается.
PROFILE = "deploy/browser/seccomp.json"
SECCOMP = Path(__file__).resolve().parents[1] / PROFILE
#: Ограничения контейнера тестов — как у службы в бою; профиль seccomp — путём копии прогона.
FLAGS = (
    *("--network", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true"),
    *("--read-only", "--tmpfs", "/tmp:rw,size=512m", "--shm-size", "512m"),  # noqa: S108 — tmpfs контейнера
    *("--pids-limit", "512", "--init"),
)
#: Тесты Chromium: без базы, с плагином итога A106 — пропуск теста красит прогон.
COMMAND = (
    *("python", "-m", "pytest", "-p", "no:cacheprovider", "--noconftest"),
    *("-p", "run_summary", "-m", "chromium", "tests/test_render_service.py"),
)
#: Строк вывода красных тестов — в причину.
TAIL = 6


def browser_image(run: Run) -> str:
    """Образ browser прогона — из его копии с профилем seccomp клона; профиля нет — красное до
    сборки. Образ — в уборке прогона."""
    if not SECCOMP.is_file():
        why = "профиль собирает шаг джобы «Профиль seccomp службы browser (К6)» до оракула"
        raise StepError(f"нет {PROFILE} клона — {why}")
    shutil.copyfile(SECCOMP, run.copy / PROFILE)
    image = tag(run, "browser")
    run.docker.images.append(image)
    dockerfile = str(run.copy / "deploy" / "browser" / "Dockerfile")
    run.docker("build", "--file", dockerfile, "--tag", image, str(run.copy), limit="build")
    return image


def checked_browser(run: Run) -> str:
    """A1913: образ browser и тесты Chromium на нём же: образ тестов — поверх него, только пакеты
    тестов и сами тесты. Красные тесты — красное с кодом и концом вывода."""
    image, tests = browser_image(run), tag(run, "browser-test")
    container = f"{run.name}-browser-test"
    run.docker.images.append(tests)
    run.docker.containers.append(container)
    dockerfile = str(run.copy / "backend" / "tests" / "browser" / "Dockerfile")
    over = ("--build-arg", f"BROWSER_IMAGE={image}")
    run.docker("build", "--file", dockerfile, *over, "--tag", tests, str(run.copy), limit="build")
    head = ("run", "--rm", "--name", container)
    seccomp = ("--security-opt", f"seccomp={run.copy / PROFILE}")
    done = run.docker.result(*head, *seccomp, *FLAGS, tests, *COMMAND, limit="chromium")
    if done.returncode:
        said = (done.stdout + done.stderr).decode("utf-8", "replace").strip().splitlines()
        why = f"код {done.returncode}: {' | '.join(said[-TAIL:])}"
        raise StepError(f"образ browser: тесты Chromium — {why}")
    return image


def unhealthy(state: dict[str, tuple[str, str, str]]) -> list[str]:
    """Первый `up`: служба здорова; контейнера нет — тоже не здорова."""
    return [] if state.get(BROWSER, ("", "", ""))[1] == "healthy" else ["browser не здоров"]


def same(
    state: dict[str, tuple[str, str, str]], before: dict[str, tuple[str, str, str]]
) -> list[str]:
    """Второй `up`: Id службы новый; контейнера нет — об этом говорит сверка имён шага."""
    if BROWSER in state and state[BROWSER][0] == before[BROWSER][0]:
        return [f"{BROWSER}: Id прежний — у каждого up ключ поколения новый"]
    return []


def hand_off(images: dict[str, str], start: set[str]) -> None:
    """Передача стенду — метки образов и тома машины до шага, файлом в `RUNNER_TEMP`; писать
    некуда — красное, и шаг уберёт стек сам."""
    place = os.environ.get("RUNNER_TEMP")
    if not place:
        raise StepError("передача стенду: нет RUNNER_TEMP")
    text = json.dumps({"images": images, "start": sorted(start)}, ensure_ascii=False)
    Path(place, HANDOFF).write_text(text, encoding="utf-8")


def keep_labels(run: Run, images: dict[str, str]) -> None:
    """Метки образов нужны сбросу службы на стенде: из уборки оракула — вон, их снимет стенд."""
    for label in images.values():
        run.docker.images.remove(label)
