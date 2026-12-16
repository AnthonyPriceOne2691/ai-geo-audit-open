"""Образ службы browser в прогоне оракула (Ч4.7а3; A1912, A1913): сборка из копии прогона с
профилем seccomp клона джобы и тесты Chromium на этом же образе — с ограничениями, с какими служба
живёт в бою. Зовёт публикация (`stack_oracle_publish.py`) до первой отправки: в реестр уходит
ровно тот образ, что прошёл тесты. На запросе на слияние то же делает джоба `tests` — команда и
ограничения одни, их равенство держит тест. Красное — `StepError`.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from stack_oracle_compose import StepError, tag

if TYPE_CHECKING:
    from stack_oracle import Run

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
