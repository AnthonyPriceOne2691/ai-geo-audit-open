# Образ службы browser (Ч4.7а1): Chromium без окна и узкий протокол службы. Контекст — корень
# репозитория, белый список — Dockerfile.dockerignore рядом (нужен BuildKit). В образе — только код
# службы (`ai_geo_audit/render`) и пакеты группы `browser` замка: кода базы, адресов и секретов нет.
# Базы — те же линии и дайджесты, что у образа сервиса.

FROM ghcr.io/astral-sh/uv:0.11.26@sha256:3d868e555f8f1dbc324afa005066cd11e1053fc4743b9808ca8025283e65efa5 AS uv

# Установка: Playwright той версии, что в замке (группа `browser`), без проекта и его зависимостей.
FROM python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b AS install
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /build
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    uv sync --locked --no-dev --only-group browser --no-install-project

# Итог: chromium — пакет Debian trixie-security путём к исполняемому файлу, не сборка Playwright,
# текущей версии при сборке (слово владельца 2026-12-14): в индексе trixie-security одна версия, и
# закреп ломал бы сборку с каждым выпуском Debian. Поставленную версию сборка печатает в журнал —
# строка PR оттуда. Шрифты кириллицы и латиницы — с версиями. Процессы — от uid 10002 (не uid
# worker), группа 10001 — общая с worker: сокет службы 0660.
# Исправления базы — те же пакеты и версии, что образ backend ставит поверх той же базы (находки
# скана CI с исправлением Debian, причины — в его файле): без них скан красный по browser. Равенство
# держит тест; строки уходят вместе со строкой backend при смене дайджеста базы.
FROM python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b AS browser
RUN apt-get update \
    && apt-get install --yes --no-install-recommends chromium \
        fonts-dejavu-core=2.37-8 fonts-liberation=1:2.1.5-3 \
        zlib1g=1:1.3.dfsg+really1.3.1-1+deb13u1 libzstd1=1.5.7+dfsg-1+deb13u1 \
        libssl3t64=3.5.10-1~deb13u1 openssl=3.5.10-1~deb13u1 \
        openssl-provider-legacy=3.5.10-1~deb13u1 \
        libc6=2.41-12+deb13u6 libc-bin=2.41-12+deb13u6 \
        passwd=1:4.17.5-0+deb13u1 login.defs=1:4.17.5-0+deb13u1 \
    && dpkg-query -W chromium \
    && rm -rf /var/lib/apt/lists/*
RUN groupadd --gid 10001 app \
    && useradd --uid 10002 --gid 10001 --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin render
COPY --from=install /opt/venv /opt/venv
WORKDIR /app
COPY backend/src/ai_geo_audit/__init__.py ./ai_geo_audit/__init__.py
COPY backend/src/ai_geo_audit/render ./ai_geo_audit/render
# Профиль seccomp службы — собранный `deploy/seccomp_browser.py` до сборки образа (К6): файла нет —
# сборка красная. Выкат достаёт его из образа и сверяет отпечаток.
COPY deploy/browser/seccomp.json /opt/render/seccomp.json
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/app \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    RENDER_CHROMIUM_PATH=/usr/bin/chromium
USER 10002
CMD ["python", "-m", "ai_geo_audit.render.service"]
