# Тесты `chromium` (Ч4.7а1) — в контейнере поверх образа службы browser: тот же chromium Debian и
# Playwright замка, плюс pytest группы `browser-test` и сами тесты. Прогон — `--network none` и без
# базы (`--noconftest`), профиль seccomp службы, без прав — шаг джобы `tests` CI. В выкат образ не
# идёт, потому и лежит не в `deploy/`: страж скана (A126) судит образы выката.
ARG BROWSER_IMAGE=ai-geo-audit-browser:ci

FROM ghcr.io/astral-sh/uv:0.11.26@sha256:3d868e555f8f1dbc324afa005066cd11e1053fc4743b9808ca8025283e65efa5 AS uv

FROM ${BROWSER_IMAGE}
USER root
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /src/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    uv sync --locked --no-dev --only-group browser --only-group browser-test --no-install-project
COPY backend/tests/test_render_service.py backend/tests/hang_guard.py backend/tests/sandbox_flags.py \
    ./tests/
COPY scripts/lint/run_sentinels.py scripts/lint/sentinels_taps.py /src/scripts/lint/
# Итог A106 без conftest: плагин — в `/src/backend`, на пути импорта до сбора (`pythonpath` «.»);
# `-p run_summary` — и здесь, и в шаге CI: пропуск теста красит прогон.
COPY backend/tests/run_summary.py ./run_summary.py
USER 10002
CMD ["python", "-m", "pytest", "-p", "no:cacheprovider", "--noconftest", "-p", "run_summary", \
    "-m", "chromium", "tests/test_render_service.py"]
