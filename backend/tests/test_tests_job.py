"""Контракт джобы `tests` (A106–A110): служба базы, покрытие с привязкой, игнор; набор — доли
`tests-shard`, `tests` — их сумма (A1887, A1888, A1894); мутации — доли
`mutation-shard` и джоба суммы `mutation` (A289), порчи TS — записями `ts` тех же долей и своей
суммой в той же джобе (A386, A890).

Файл — метка `until` у объявлений гейтов покрытия изменённого и мутаций: с его появлением оба
гейта обязаны стоять в джобе (`scripts/lint/not-applicable.json`, решение 2026-11-19).
"""

from __future__ import annotations

import json
import re
from typing import Any

import envguard
import pytest
import redistools
import yaml

ROOT = envguard.ROOT
QUALITY = ROOT / ".github" / "workflows" / "quality.yml"
#: Дайджест службы базы — решение 2026-11-20 в decisions.md (сверка «рук», правило 14 суток).
POSTGRES = (
    "postgres:16-alpine@sha256:aa6cb33cf4c19c765cefcf48d96176258800870a9a1e930ad126200f9d825139"
)
IGNORED = (".coverage.*", "coverage.json", "coverage.json.head", "mutants/")
#: Redis тестов в CI — как Redis стенда: строка образа стека, пароль стенда, петля 6462.
REDIS_READY = '--health-cmd "redis-cli -h 127.0.0.1 -e ping"'


def stack_redis_image() -> str:
    """Строка образа redis стека «линия@дайджест» — её же берут стенд и служба CI (A100)."""
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    return str(compose["services"]["redis"]["image"])


def step(job: dict[str, Any], name: str) -> dict[str, Any]:
    found = [s for s in job.get("steps", []) if str(s.get("name", "")).startswith(name)]
    return found[0] if found else {}


def uses(job: dict[str, Any], action: str, index: int = 0) -> dict[str, Any]:
    """Шаг действия `action` по порядку в джобе: 0 — Python, 1 — TS."""
    found = [s for s in job.get("steps", []) if action in str(s.get("uses"))]
    return found[index] if len(found) > index else {}


#: Доли набора (A1888): число — в матрице, в доводе доли и у суммы.
SHARDS = [1, 2, 3, 4, 5]
SHARD_STEP = "Тесты с покрытием (доля)"
SUM_STEP = "Тесты с покрытием (сумма долей)"
HEAD_LINE = "git rev-parse HEAD > coverage.json.head"
SHARD_RUN = """\
out=../reports/tests/shards
mkdir -p "$out"
python3 ../scripts/tests_shards.py files "$SHARD/5" --args ../reports/tests/files.args
uv run --no-sync pytest -m "not chromium and not stand" --cov --cov-report= \\
  --tests-report="$out/report-$SHARD.json" @../reports/tests/files.args
mv .coverage "$out/coverage-$SHARD"
git rev-parse HEAD > "$out/head-$SHARD"
"""
SUM_RUN = f"""\
uv run --no-sync pytest -m "not chromium and not stand" --collect-only -q \\
  --tests-report=../reports/tests/full.json
python3 ../scripts/tests_shards.py sum --full ../reports/tests/full.json \\
  --shards ../reports/tests/shards --count 5 --result "$RESULT" --head "$(git rev-parse HEAD)"
uv run --no-sync coverage combine --keep ../reports/tests/shards/coverage-*
uv run --no-sync coverage json -o coverage.json
{HEAD_LINE}
"""


#: Ключи шагов, которые судят: сверх них — условие, право упасть молча (L91) или свой `shell`, у
#: которого нет `-e`, и красная команда шаг не останавливает.
RUN_KEYS = {"name", "working-directory", "env", "run"}


#: Тесты `chromium` (Ч4.7а1): набор их снимает, эти шаги джобы `tests` — единственное их место.
#: Тело каждого — целиком: с `--collect-only`, `-k` или «| cat» шаг зелёный, а тесты не шли.
CHROMIUM_RUNS = {
    "Профиль seccomp службы browser (К6)": (
        'bash deploy/browser/seccomp.sh "$RUNNER_TEMP/seccomp-source.json"'
    ),
    "Образ службы browser и образ тестов chromium": """\
docker build -t ai-geo-audit-browser:ci -f deploy/browser/Dockerfile .
docker build -t ai-geo-audit-browser-test:ci --build-arg BROWSER_IMAGE=ai-geo-audit-browser:ci \\
  -f backend/tests/browser/Dockerfile .
""",
    "Тесты chromium (A1434, A1435)": """\
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges:true \\
  --security-opt seccomp=deploy/browser/seccomp.json --read-only \\
  --tmpfs /tmp:rw,size=512m --shm-size 512m --pids-limit 512 --init \\
  ai-geo-audit-browser-test:ci python -m pytest -p no:cacheprovider --noconftest \\
  -p run_summary -m chromium tests/test_render_service.py
""",
}


def own_shell(workflow: dict[Any, Any], job: dict[str, Any]) -> bool:
    """Оболочка шагов задана сверху — `defaults` файла или джобы."""
    return "defaults" in workflow or "defaults" in job


def suite_shard_problems(workflow: dict[Any, Any]) -> list[str]:
    """A1888: набор — пять долей на push и на запросе, службы — как у `tests`; доля гонит свои файлы
    с покрытием, отчёт и данные — артефактом только после зелёного шага."""
    jobs = workflow.get("jobs", {})
    shard, total = jobs.get("tests-shard", {}), jobs.get("tests", {})
    strategy, gate = shard.get("strategy", {}), step(shard, SHARD_STEP)
    upload = uses(shard, "upload-artifact")
    kept = upload.get("with", {})
    limit = shard.get("timeout-minutes")
    checks = [
        ("if" not in shard, "доли набора: условие — не на каждом push и запросе"),
        (limit == 20, f"доли набора: таймаут {limit!r}, ждём 20"),
        (strategy.get("matrix") == {"shard": SHARDS}, "доли набора: долей не 5"),
        (strategy.get("fail-fast") is False, "доли набора: fail-fast снимет соседей"),
        (
            bool(shard.get("services")) and shard.get("services") == total.get("services"),
            "доли набора: службы базы и Redis не как у tests",
        ),
        (gate.get("run") == SHARD_RUN, "доли набора: команда доли не целиком"),
        (gate.get("env") == {"SHARD": "${{ matrix.shard }}"}, "доли набора: номер не из матрицы"),
        (gate.get("working-directory") == "backend", "доли набора: каталог не backend"),
        (set(gate) == RUN_KEYS, f"доли набора: ключи шага {sorted(gate)}"),
        (not own_shell(workflow, shard), "доли набора: своя оболочка в defaults"),
        ("if" not in upload, "доли набора: артефакт не только у зелёной доли"),
        (kept.get("name") == "tests-shard-${{ matrix.shard }}", "доли набора: имя артефакта"),
        (kept.get("path") == "reports/tests/shards/", "доли набора: путь артефакта"),
        (kept.get("if-no-files-found") == "error", "доли набора: пустой артефакт не отказ"),
    ]
    return [message for ok, message in checks if not ok]


def suite_sum_problems(workflow: dict[Any, Any]) -> list[str]:
    """A1887, A1894: `tests` — сумма долей при любом их исходе, на push и на запросе; исход долей
    судит сценарий, покрытие сводится до «Diff coverage»."""
    job = workflow.get("jobs", {}).get("tests", {})
    fetch, gate = uses(job, "download-artifact"), step(job, SUM_STEP)
    got = fetch.get("with", {})
    names = [str(s.get("name", s.get("uses", ""))) for s in job.get("steps", [])]
    order = [n for n in names if n.startswith(("actions/download", SUM_STEP, "Diff coverage"))]
    checks = [
        (job.get("needs") == "tests-shard", "сумма набора: needs не на доли"),
        (job.get("if") == "always()", "сумма набора: без `if: always()` упавшая доля её пропустит"),
        ("name" not in job, "сумма набора: имя обязательной проверки не tests"),
        (got.get("pattern") == "tests-shard-*", "сумма набора: не все артефакты долей"),
        (got.get("path") == "reports/tests/shards/", "сумма набора: путь артефактов"),
        (got.get("merge-multiple") is True, "сумма набора: артефакты не в одном каталоге"),
        (fetch.get("continue-on-error") is True, "сумма набора: скачивание без continue-on-error"),
        (gate.get("run") == SUM_RUN, "сумма набора: команда суммы не целиком"),
        (
            gate.get("env") == {"RESULT": "${{ needs.tests-shard.result }}"},
            "сумма набора: исход долей не из needs",
        ),
        (gate.get("working-directory") == "backend", "сумма набора: каталог не backend"),
        (set(gate) == RUN_KEYS, f"сумма набора: ключи шага {sorted(gate)}"),
        (not own_shell(workflow, job), "сумма набора: своя оболочка в defaults"),
        (
            set(step(job, "Diff coverage")) == {"name", "env", "run"},
            "покрытие изменённого: у шага условие, своя оболочка или право упасть молча",
        ),
        (len(order) == 3 and order[1] == SUM_STEP, f"сумма набора: порядок шагов {order}"),
    ]
    return [message for ok, message in checks if not ok]


def chromium_problems(workflow: dict[Any, Any]) -> list[str]:
    """Шаги chromium — в `tests`, после суммы долей, по одному и по порядку; тело каждого — целиком,
    и ни один не глотает красное. Файлы с меткой `chromium` сверяет `test_ci_marks.py`."""
    job = workflow.get("jobs", {}).get("tests", {})
    names = [str(s.get("name", "")) for s in job.get("steps", [])]
    order, wanted = [n for n in names if n in (SUM_STEP, *CHROMIUM_RUNS)], [*CHROMIUM_RUNS]
    problems = [f"chromium: нет шага «{name}»" for name in wanted if name not in names]
    if not problems and order != [SUM_STEP, *wanted]:
        problems.append(f"chromium: шаги не после суммы долей — {order}")
    for found in (step(job, name) for name in wanted if name in names):
        if set(found) != {"name", "run"}:
            problems.append(f"chromium: шаг «{found['name']}» глотает красное — {sorted(found)}")
        if found.get("run") != CHROMIUM_RUNS[found["name"]]:
            problems.append(f"chromium: тело шага «{found['name']}» не целиком")
    return problems


def job_contract_problems(workflow: dict[Any, Any]) -> list[str]:
    """Нарушения контракта джобы `tests` словами: правило и место."""
    job = workflow.get("jobs", {}).get("tests")
    if not job:
        return ["джобы tests нет"]
    service = job.get("services", {}).get("postgres", {})
    redis = job.get("services", {}).get("redis", {})
    run = str(step(job, SUM_STEP).get("run", ""))
    diff = step(job, "Diff coverage").get("env", {})
    checks = [
        (job.get("timeout-minutes") == 10, f"таймаут {job.get('timeout-minutes')!r}, ждём 10"),
        (
            "uv lock --check" in str(step(job, "Замок свежий").get("run", "")),
            "замок: свежесть не сверяется (`uv sync --frozen` её не видит)",
        ),
        (service.get("image") == POSTGRES, f"служба базы: образ {service.get('image')!r}"),
        (service.get("ports") == ["127.0.0.1:5462:5432"], "служба базы: порт не на петле 5462"),
        (
            "pg_isready -h 127.0.0.1" in str(service.get("options", "")),
            "служба базы: готовность не по TCP",
        ),
        (redis.get("image") == stack_redis_image(), f"служба Redis: образ {redis.get('image')!r}"),
        (redis.get("ports") == ["127.0.0.1:6462:6379"], "служба Redis: порт не на петле 6462"),
        (
            redis.get("command") == f"redis-server --requirepass {redistools.PASSWORD}",
            "служба Redis: пароль стенда не в command",
        ),
        (
            (redis.get("env") or {}).get("REDISCLI_AUTH") == redistools.PASSWORD,
            "служба Redis: готовность без пароля в REDISCLI_AUTH",
        ),
        (
            REDIS_READY in str(redis.get("options", "")),
            "служба Redis: готовность не `redis-cli -e ping` целиком — без -e ответ-ошибка даёт"
            " код 0 (L60)",
        ),
        (bool(step(job, "Diff base")), "нет шага Diff base"),
        (run.splitlines()[-1:] == [HEAD_LINE], "покрытие: отчёт не привязан"),
        (
            diff.get("LINT_PY_SRC") == "backend",
            f"покрытие изменённого: LINT_PY_SRC={diff.get('LINT_PY_SRC')!r}",
        ),
        (
            diff.get("LINT_COV_FILE") == "backend/coverage.json",
            "покрытие изменённого: не отчёт джобы",
        ),
        (diff.get("MIN_PCT") == "70", f"покрытие изменённого: цель {diff.get('MIN_PCT')!r}"),
        (not step(job, "Mutation testing"), "мутации: шаг остался в tests, а не в долях (A289)"),
    ]
    return (
        [message for ok, message in checks if not ok]
        + suite_shard_problems(workflow)
        + suite_sum_problems(workflow)
        + chromium_problems(workflow)
        + stats_shard_problems(workflow)
        + mutation_jobs_problems(workflow)
        + ts_shard_problems(workflow)
        + ts_sum_problems(workflow)
    )


#: Обязательные проверки main после хода 3 — слово владельца 2026-11-23T11:29Z (A116, A289) —
#: и доли, сведённые суммой; других джоб нет.
JOBS = {
    "gates",
    "delivery",
    "tests",
    "tests-shard",
    "stats-shard",
    "mutation-shard",
    "mutation",
    "stack",
    "image-scan",
    "frontend",
}


#: Доли порч ждут статистику, но упавшая её часть долей не снимает: доля Python назовёт номер части.
SPLIT_STEP = "Порчи Python поделены без потерь"
SPLIT_RUN = "python3 scripts/mutation_stats.py sum --dir reports/mutation/shards --count 12"
SHARD_IF = "${{ !cancelled() && github.event_name == 'pull_request' }}"


def mutation_jobs_problems(workflow: dict[Any, Any]) -> list[str]:
    """A289: порчи — matrix из 12 долей параллельно с `tests`, порог — джоба суммы при любом исходе
    долей; счёт доли — артефактом; служба базы долей — как у `tests`."""
    jobs = workflow.get("jobs", {})
    shard, total = jobs.get("mutation-shard", {}), jobs.get("mutation", {})
    gate = step(shard, "Mutation testing (доля)").get("env", {})
    # Полное имя: префикс «(сумма» нашёл бы и сумму TS.
    summed = step(total, "Mutation testing (сумма долей)").get("env", {})
    upload, download = uses(shard, "upload-artifact"), uses(total, "download-artifact")
    checks = [
        (set(jobs) == JOBS, f"джобы {sorted(jobs)}, ждём {sorted(JOBS)}"),
        (
            shard.get("if") == SHARD_IF,
            "доли: не только на запросе или красная статистика их снимет",
        ),
        (
            shard.get("strategy", {}).get("matrix", {}).get("shard") == list(range(1, 13)),
            "долей не 12",
        ),
        (shard.get("strategy", {}).get("fail-fast") is False, "доли: fail-fast снимет соседей"),
        (gate.get("MUTATION_SHARD") == "${{ matrix.shard }}/12", "доли: MUTATION_SHARD не k/12"),
        (gate.get("BUDGET_SEC") == "3000", "доли: бюджет не 3000 с"),
        (gate.get("MUTATION_RECHECK_SEC") == "480", "доли: самопроверка не 480 с"),
        (
            shard.get("timeout-minutes") == 60,
            f"доли: таймаут {shard.get('timeout-minutes')!r}, ждём 60",
        ),
        ("MIN_KILLED" not in gate, "доли: порог у доли — доля только считает, судит сумма"),
        (gate.get("MUTATION_WORKERS") == "4", "доли: воркеров не 4"),
        (gate.get("LINT_PY_SRC") == "backend/src", "доли: область не backend/src"),
        (
            shard.get("services") == jobs.get("tests", {}).get("services"),
            "доли: службы базы и Redis не как у tests",
        ),
        (
            upload.get("with", {}).get("name") == "mutation-shard-${{ matrix.shard }}",
            "доли: имя счёта",
        ),
        (upload.get("with", {}).get("path") == "reports/mutation/shards/", "доли: путь счёта"),
        (total.get("needs") == "mutation-shard", "сумма: needs не на доли"),
        ("always()" in str(total.get("if")), "сумма: без `if: always()` упавшая доля её пропустит"),
        ("pull_request" in str(total.get("if")), "сумма: не только на запросе"),
        (
            download.get("with", {}).get("pattern") == "mutation-shard-*",
            "сумма: не все счета долей",
        ),
        (
            download.get("with", {}).get("merge-multiple") is True,
            "сумма: счета не в одном каталоге",
        ),
        (summed.get("MUTATION_SUM") == "12", "сумма: не 12"),
        (summed.get("MIN_KILLED") == "60", "сумма: порог не 60 % — он судит здесь (A109)"),
        (set(summed) == {"MUTATION_SUM", "MIN_KILLED"}, f"сумма: лишнее в env {sorted(summed)}"),
        (
            step(total, SPLIT_STEP) == {"name": SPLIT_STEP, "run": SPLIT_RUN},
            "сумма: деление порч не сверено — потерянную порчу порог не увидит",
        ),
        (
            [s.get("name") for s in total.get("steps", [])][2:4]
            == [SPLIT_STEP, "Mutation testing (сумма долей)"],
            "сумма: сверка деления не перед порогом",
        ),
    ]
    return [message for ok, message in checks if not ok]


STATS_STEP, STATS_DIR = "Статистика порч (часть)", "reports/mutation/stats"
STATS_RUN = """\
mkdir -p ../reports/mutation/stats
python3 ../scripts/tests_shards.py files "$SHARD/5" --args ../reports/mutation/files.args
.venv/bin/python ../scripts/mutation_stats.py collect "$SHARD/5" \\
  --tests ../reports/mutation/files.args --out ../reports/mutation/stats
"""
CHANGED_RUN = 'python3 scripts/mutation_stats.py changed --base "$BASE" >> "$GITHUB_OUTPUT"'
HAS_PYTHON = "steps.code.outputs.python == 'true'"


def stats_shard_problems(workflow: dict[Any, Any]) -> list[str]:
    """A1920, A1925: статистика порч Python — пять частей на запросе, службы — как у `tests`; без
    кода Python джоба выходит до установки; доли порч ждут части, берут все и отдают гейту."""
    jobs = workflow.get("jobs", {})
    part, shard = jobs.get("stats-shard", {}), jobs.get("mutation-shard", {})
    strategy, gate = part.get("strategy", {}), step(part, STATS_STEP)
    asked, kept = step(part, "Есть ли код Python"), uses(part, "upload-artifact").get("with", {})
    fetch = uses(shard, "download-artifact")
    got, limit = fetch.get("with", {}), part.get("timeout-minutes")
    after = [s.get("if") for s in part.get("steps", [])[2:]]
    judged = step(shard, "Mutation testing (доля)").get("env", {})
    checks = [
        (
            part.get("if") == "github.event_name == 'pull_request'",
            "статистика: не только на запросе",
        ),
        (limit == 20, f"статистика: таймаут {limit!r}, ждём 20"),
        (strategy.get("matrix") == {"shard": SHARDS}, "статистика: частей не 5"),
        (strategy.get("fail-fast") is False, "статистика: fail-fast снимет соседей"),
        (
            bool(part.get("services")) and part.get("services") == jobs["tests"].get("services"),
            "статистика: службы базы и Redis не как у tests",
        ),
        (asked.get("run") == CHANGED_RUN, "статистика: код Python ищет не сценарий"),
        (asked.get("id") == "code", "статистика: ответ о коде Python без id"),
        (
            len(after) == 4 and set(after) == {HAS_PYTHON},
            f"статистика: без кода Python шаги идут {after}",
        ),
        (gate.get("run") == STATS_RUN, "статистика: команда части не целиком"),
        (gate.get("env") == {"SHARD": "${{ matrix.shard }}"}, "статистика: номер не из матрицы"),
        (gate.get("working-directory") == "backend", "статистика: каталог не backend"),
        (set(gate) == RUN_KEYS | {"if"}, f"статистика: ключи шага {sorted(gate)}"),
        (not own_shell(workflow, part), "статистика: своя оболочка в defaults"),
        (kept.get("name") == "stats-shard-${{ matrix.shard }}", "статистика: имя артефакта"),
        (kept.get("path") == f"{STATS_DIR}/", "статистика: путь артефакта"),
        (kept.get("if-no-files-found") == "error", "статистика: пустой артефакт не отказ"),
        (shard.get("needs") == "stats-shard", "доли: статистику не ждут"),
        (got.get("pattern") == "stats-shard-*", "доли: не все части статистики"),
        (got.get("path") == f"{STATS_DIR}/", "доли: путь частей"),
        (got.get("merge-multiple") is True, "доли: части не в одном каталоге"),
        (
            fetch.get("continue-on-error") is True,
            "доли: скачивание частей без continue-on-error — причину назвал бы не гейт",
        ),
        (judged.get("MUTATION_STATS") == STATS_DIR, "доли: гейт не знает о готовой статистике"),
    ]
    return [message for ok, message in checks if not ok]


#: Имя записи долей: у Python — прежнее (по нему искали записи замеров), у TS — своё.
SHARD_NAME = (
    "${{ matrix.kind == 'ts' && format('mutation-ts-shard ({0})', matrix.shard)"
    " || format('mutation-shard ({0})', matrix.shard) }}"
)
PY, TS = "matrix.kind == 'py'", "matrix.kind == 'ts'"
TS_DIR = "reports/mutation/ts-shards"
#: env доли TS ключ в ключ: TS-половина гейта (A386), доля k/4, своя самопроверка и счёт (A890).
TS_SHARD_ENV = {
    "BASE": "origin/${{ github.base_ref }}",
    "LINT_PY_SRC": "нет-такого-каталога",
    "MUTATION_SHARD": "${{ matrix.shard }}/4",
    "MUTATION_WORKERS": "4",
    "BUDGET_SEC": "1800",
    "MUTATION_RECHECK_SEC": "1200",
    "MUTATION_COUNTS_DIR": TS_DIR,
}


def ts_shard_problems(workflow: dict[Any, Any]) -> list[str]:
    """A386, A890: порчи TS — четыре записи `ts` матрицы долей рядом с Python; шаги — по виду
    записи; доля TS считает в своём каталоге и не судит."""
    shard = workflow.get("jobs", {}).get("mutation-shard", {})
    matrix = shard.get("strategy", {}).get("matrix", {})
    gate = step(shard, "Mutation testing (доля TS)")
    env, upload = gate.get("env", {}), uses(shard, "upload-artifact", 1).get("with", {})
    kinds = [s.get("if") for s in shard.get("steps", [])[1:]]
    checks = [
        (matrix.get("kind") == ["py"], "доли TS: вид не у основы — include дописался бы к Python"),
        (
            matrix.get("include") == [{"kind": "ts", "shard": k} for k in (1, 2, 3, 4)],
            "доли TS: записей не 4",
        ),
        (shard.get("name") == SHARD_NAME, "доли: имя доли Python не прежнее или у TS не своё"),
        (gate.get("if") == TS, "доли TS: шаг порч не по виду"),
        (kinds == [PY] * 5 + [TS] * 4, f"доли: условия вида у шагов {kinds}"),
        ("MIN_KILLED" not in env, "доли TS: порог у доли — доля только считает, судит сумма TS"),
        (env.get("BUDGET_SEC") == "1800", "доли TS: бюджет не 1800 с"),
        (not (ROOT / str(env.get("LINT_PY_SRC"))).exists(), "доли TS: судят Python"),
        (env.get("MUTATION_COUNTS_DIR") == TS_DIR, "доли TS: счёт в каталоге Python"),
        (env.get("MUTATION_RECHECK_SEC") == "1200", "доли TS: самопроверка не 1200 с"),
        (env == TS_SHARD_ENV, f"доли TS: env {sorted(env)}"),
        (upload.get("name") == "mutation-ts-shard-${{ matrix.shard }}", "доли TS: имя счёта"),
        (upload.get("path") == f"{TS_DIR}/", "доли TS: путь счёта"),
    ]
    return [message for ok, message in checks if not ok]


def ts_sum_problems(workflow: dict[Any, Any]) -> list[str]:
    """A890: сумма TS — шаги джобы `mutation` после суммы Python, при любом исходе, кроме отмены;
    порог 60 % — по счёту четырёх долей TS; во `frontend` шага порч нет."""
    jobs = workflow.get("jobs", {})
    total = jobs.get("mutation", {})
    fetch = uses(total, "download-artifact", 1)
    summed = step(total, "Mutation testing (сумма долей TS)")
    env, got = summed.get("env", {}), fetch.get("with", {})
    front = [
        s
        for s in jobs.get("frontend", {}).get("steps", [])
        if "check_mutation_gate.sh" in str(s.get("run"))
    ]
    checks = [
        (got.get("pattern") == "mutation-ts-shard-*", "сумма TS: не все счета долей TS"),
        (got.get("path") == f"{TS_DIR}/", "сумма TS: счета не в каталоге TS"),
        (got.get("merge-multiple") is True, "сумма TS: счета не в одном каталоге"),
        (fetch.get("continue-on-error") is True, "сумма TS: скачивание без continue-on-error"),
        (fetch.get("if") == "${{ !cancelled() }}", "сумма TS: скачивание без `!cancelled()`"),
        (
            summed.get("if") == "${{ !cancelled() }}",
            "сумма TS: без `!cancelled()` — красная сумма Python её снимет",
        ),
        (env.get("MUTATION_SUM") == "4", "сумма TS: не 4"),
        (env.get("MIN_KILLED") == "60", "сумма TS: порог не 60 %"),
        (env.get("MUTATION_COUNTS_DIR") == TS_DIR, "сумма TS: каталог не TS"),
        (
            set(env) == {"MUTATION_SUM", "MIN_KILLED", "MUTATION_COUNTS_DIR"},
            f"сумма TS: лишнее в env {sorted(env)}",
        ),
        (front == [], "frontend: шаг порч остался — порчи TS судят доли"),
    ]
    return [message for ok, message in checks if not ok]


def test_a106_a107_a108_a109_tests_job_keeps_the_contract() -> None:
    """A99, A106–A109: таймаут по спеке, свежесть замка, службы базы и Redis по дайджесту, набор с
    покрытием и привязкой, покрытие изменённого по отчёту джобы; мутации — 12 долей, только запрос,
    в бюджете и сумма при любом исходе долей (A289); порчи TS — записями долей с суммой TS, не во
    `frontend` (A386, A890)."""
    assert job_contract_problems(yaml.safe_load(QUALITY.read_text(encoding="utf-8"))) == []


def test_a110_reports_and_mutants_are_ignored() -> None:
    """A110: отчёты покрытия и каталог мутантов — в игноре."""
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert [name for name in IGNORED if name not in lines] == []


def test_slice3_gates_are_wired_not_declared() -> None:
    """A108, A109: объявления n/a покрытия изменённого и мутаций сняты — оба гейта в джобе tests."""
    declared = json.loads((ROOT / "scripts" / "lint" / "not-applicable.json").read_text("utf-8"))
    assert {"check_diff_coverage.sh", "check_mutation_gate.sh"} & declared.keys() == set()


def test_a106_conftest_wires_the_run_summary() -> None:
    """A106: строку итога и красный пропуск подключает conftest — на машине и в CI одно правило."""
    conftest = (ROOT / "backend" / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert "from run_summary import" in conftest


COPIES = [
    ("A108-report-not-bound", r"\n\s*git rev-parse HEAD > coverage\.json\.head", "", "не привязан"),
    (
        "A109-mutation-always",
        r"if: \$\{\{ !cancelled\(\) && github\.event_name == 'pull_request' \}\}\n    runs-on",
        "if: always()\n    runs-on",
        "доли: не только на запросе",
    ),
    ("A108-diff-area", r"LINT_PY_SRC: backend\n", "LINT_PY_SRC: backend/src\n", "LINT_PY_SRC"),
    (
        "A99-sum-timeout-40",
        r"timeout-minutes: 10\n(?= {4}services:)",
        "timeout-minutes: 40\n",
        "ждём 10",
    ),
    (
        "A1888-shard-timeout-45",
        r"timeout-minutes: 20\n(?= {4}strategy:)",
        "timeout-minutes: 45\n",
        "ждём 20",
    ),
    ("A1888-four-shards", r"shard: \[1, 2, 3, 4, 5\]", "shard: [1, 2, 3, 4]", "долей не 5"),
    ("A1888-shard-of-4", r"\$SHARD/5", "$SHARD/4", "команда доли"),
    (
        "A1888-fail-fast",
        r"fail-fast: false(?=[^\n]*\n {6}matrix:\n {8}shard: \[1, 2, 3, 4, 5\])",
        "fail-fast: true",
        "доли набора: fail-fast",
    ),
    (
        "A1888-only-pull-request",
        r"\n {2}tests-shard:\n",
        "\n  tests-shard:\n    if: github.event_name == 'pull_request'\n",
        "не на каждом push",
    ),
    (
        "A1888-shard-or-true",
        r"@\.\./reports/tests/files\.args",
        "@../reports/tests/files.args || true",
        "команда доли",
    ),
    (
        "A1888-artifact-name",
        r"name: tests-shard-\$\{\{ matrix\.shard \}\}",
        "name: tests-shard",
        "имя артефакта",
    ),
    ("A1887-sum-no-needs", r" {4}needs: tests-shard\n", "", "сумма набора: needs"),
    (
        "A1887-sum-after-green",
        r" {4}if: always\(\)\n(?= {4}runs-on)",
        "",
        "упавшая доля её пропустит",
    ),
    (
        "A1887-sum-renamed",
        r"\n {2}tests:\n",
        "\n  tests:\n    name: tests (сумма)\n",
        "имя обязательной",
    ),
    (
        "A1887-result-constant",
        r"RESULT: \$\{\{ needs\.tests-shard\.result \}\}",
        "RESULT: success",
        "исход долей",
    ),
    ("A1887-one-artifact", r"pattern: tests-shard-\*", "pattern: tests-shard-1", "все артефакты"),
    ("A1887-count-4", r"--count 5", "--count 4", "команда суммы"),
    (
        "chromium-lost",
        r"\n {6}- name: Тесты chromium \(A1434, A1435\)\n {8}run: \|\n(?: {10}[^\n]*\n)+",
        "\n",
        "chromium: нет шага «Тесты chromium",
    ),
    (
        "chromium-profile-lost",
        r"\n {6}- name: Профиль seccomp службы browser \(К6\)\n {8}run: .*(?=\n {6}- name: Образ)",
        "",
        "chromium: нет шага «Профиль seccomp",
    ),
    (
        "chromium-before-sum",
        r"(?=\n {6}# Ни одной зелёной доли)",
        "\n      - name: Тесты chromium (A1434, A1435)\n        run: docker run browser-test\n",
        "chromium: шаги не после суммы долей",
    ),
    (
        "chromium-or-true",
        r"-m chromium tests/test_render_service\.py",
        "-m chromium tests/test_render_service.py || true",
        "chromium: тело шага «Тесты chromium (A1434, A1435)» не целиком",
    ),
    (
        "chromium-collect-only",
        r"-m chromium tests/test_render_service\.py",
        "-m chromium --collect-only tests/test_render_service.py",
        "chromium: тело шага «Тесты chromium (A1434, A1435)» не целиком",
    ),
    (
        "chromium-one-test",
        r"-m chromium tests/test_render_service\.py",
        "-m chromium -k a1434 tests/test_render_service.py",
        "chromium: тело шага «Тесты chromium (A1434, A1435)» не целиком",
    ),
    (
        "chromium-pipe",
        r"-m chromium tests/test_render_service\.py",
        "-m chromium tests/test_render_service.py | cat",
        "chromium: тело шага «Тесты chromium (A1434, A1435)» не целиком",
    ),
    (
        "chromium-with-network",
        r"docker run --rm --network none --cap-drop ALL",
        "docker run --rm --cap-drop ALL",
        "chromium: тело шага «Тесты chromium (A1434, A1435)» не целиком",
    ),
    (
        "chromium-image-of-another-base",
        r" --build-arg BROWSER_IMAGE=ai-geo-audit-browser:ci",
        "",
        "chromium: тело шага «Образ службы browser и образ тестов chromium» не целиком",
    ),
    (
        "chromium-may-fail",
        r"(?<=- name: Тесты chromium \(A1434, A1435\)\n)",
        "        continue-on-error: true\n",
        "chromium: шаг «Тесты chromium (A1434, A1435)» глотает красное",
    ),
    (
        "chromium-in-the-shard",
        r'pytest -m "not chromium and not stand" --cov --cov-report=',
        "pytest --cov --cov-report=",
        "команда доли",
    ),
    (
        "chromium-in-the-full-list",
        r'pytest -m "not chromium and not stand" --collect-only',
        "pytest --collect-only",
        "команда суммы",
    ),
    (
        "A1887-sum-shell-without-e",
        r"(?<=- name: Тесты с покрытием \(сумма долей\)\n)",
        "        shell: bash {0}\n",
        "сумма набора: ключи шага",
    ),
    (
        "A1888-shard-may-fail",
        r"(?<=- name: Тесты с покрытием \(доля\)\n)",
        "        continue-on-error: true\n",
        "доли набора: ключи шага",
    ),
    (
        "A1887-shell-from-defaults",
        r"\njobs:\n",
        "\ndefaults:\n  run:\n    shell: bash {0}\n\njobs:\n",
        "своя оболочка в defaults",
    ),
    (
        "A1894-diff-coverage-may-fail",
        r"(?<=- name: Diff coverage\n)",
        "        continue-on-error: true\n",
        "покрытие изменённого: у шага",
    ),
    ("A1894-no-combine", r"\n[^\n]*coverage combine[^\n]*", "", "команда суммы"),
    ("A289-shard-timeout-30", r"timeout-minutes: 60\n", "timeout-minutes: 30\n", "ждём 60"),
    (
        "A289-budget-1200",
        r'BUDGET_SEC: "3000"(?=\n {10}MUTATION_STATS)',
        'BUDGET_SEC: "1200"',
        "бюджет не 3000 с",
    ),
    ("lock-not-checked", r"run: uv lock --check\n", "run: uv lock\n", "замок"),
    ("A281-workers-1", r'MUTATION_WORKERS: "4"', 'MUTATION_WORKERS: "1"', "воркеров не 4"),
    ("A289-sum-not-always", r"if: always\(\) && ", "if: ", "без `if: always()`"),
    ("A289-sum-no-needs", r" {4}needs: mutation-shard\n", "", "needs не на доли"),
    (
        "A289-eight-shards",
        r"shard: \[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12\]",
        "shard: [1, 2, 3, 4, 5, 6, 7, 8]",
        "долей не 12",
    ),
    (
        "A289-fail-fast",
        r"fail-fast: false(?= +# упавшая доля не снимает соседей: сумма)",
        "fail-fast: true",
        "доли: fail-fast",
    ),
    ("A289-shard-of-8", r"\{\{ matrix\.shard \}\}/12", "{{ matrix.shard }}/8", "не k/12"),
    ("A289-sum-of-8", r'MUTATION_SUM: "12"', 'MUTATION_SUM: "8"', "сумма: не 12"),
    ("A289-sum-threshold-50", r'MIN_KILLED: "60"', 'MIN_KILLED: "50"', "сумма: порог не 60 %"),
    (
        "A289-threshold-on-shard",
        r'(?=          BUDGET_SEC: "3000"\n {10}MUTATION_STATS)',
        '          MIN_KILLED: "60"\n',
        "порог у доли",
    ),
    ("A289-one-count", r"pattern: mutation-shard-\*", "pattern: mutation-shard-1", "все счета"),
    (
        "A289-db-by-tag",
        r"\(A289\)\.\n      postgres:\n        image: postgres:16-alpine@sha256:[0-9a-f]{64}",
        "(A289).\n      postgres:\n        image: postgres:16-alpine",
        "не как у tests",
    ),
    (
        "A289-redis-by-tag",
        r"\(A289\)\.\n      redis:\n        image: redis:7\.4-alpine@sha256:[0-9a-f]{64}",
        "(A289).\n      redis:\n        image: redis:7.4-alpine",
        "не как у tests",
    ),
    (
        "A100-redis-by-tag",
        r"redis:7\.4-alpine@sha256:[0-9a-f]{64}",
        "redis:7.4-alpine",
        "Redis: образ",
    ),
    (
        "redis-no-password",
        r"command: redis-server --requirepass \S+",
        "command: redis-server",
        "command",
    ),
    (
        "redis-ready-without-e",
        r"redis-cli -h 127\.0\.0\.1 -e ping",
        "redis-cli -h 127.0.0.1 ping",
        "-e",
    ),
    ("redis-ready-or-true", r'-e ping"', '-e ping || true"', "-e ping"),
    ("redis-ready-no-auth", r"\n {10}REDISCLI_AUTH: \S+", "", "REDISCLI_AUTH"),
    (
        "A289-step-back-in-tests",
        r"(?=\n  # Набор — на пяти машинах)",
        "\n      - name: Mutation testing (changed files, budgeted)\n"
        "        run: bash scripts/lint/check_mutation_gate.sh\n",
        "шаг остался в tests",
    ),
    (
        "A100-service-by-tag",
        r"postgres:16-alpine@sha256:[0-9a-f]{64}",
        "postgres:16-alpine",
        "образ",
    ),
    # Статистика порч Python (A1920, A1925): якорь — строка одной этой джобы.
    (
        "A1925-stats-on-push",
        r"if: github\.event_name == 'pull_request'(?=\n {4}runs-on: \S+\n {4}timeout-minutes: 20)",
        "if: always()",
        "статистика: не только на запросе",
    ),
    (
        "A1920-stats-four-parts",
        r"# упавшая часть не снимает.*\n {6}matrix:\n {8}shard: \[1, 2, 3, 4, 5\]",
        "\n      matrix:\n        shard: [1, 2, 3, 4]",
        "статистика: частей не 5",
    ),
    (
        "A1920-stats-fail-fast",
        r"fail-fast: false(?= +# упавшая часть не снимает соседей)",
        "fail-fast: true",
        "статистика: fail-fast",
    ),
    (
        "A1925-stats-install-always",
        r"- name: Инструменты из замка\n {8}if: steps\.code\.outputs\.python == 'true'\n",
        "- name: Инструменты из замка\n",
        "статистика: без кода Python",
    ),
    (
        "A1925-stats-own-question",
        r"run: python3 scripts/mutation_stats\.py changed --base",
        "run: python3 scripts/mutation_stats.py changed --root . --base",
        "статистика: код Python ищет не сценарий",
    ),
    (
        "A1920-stats-or-true",
        r"(?<=--out \.\./reports/mutation/stats)\n",
        " || true\n",
        "статистика: команда части",
    ),
    (
        "A1921-stats-empty-upload",
        r"path: reports/mutation/stats/\n {10}if-no-files-found: error",
        "path: reports/mutation/stats/\n          if-no-files-found: warn",
        "статистика: пустой артефакт",
    ),
    ("A1921-shards-do-not-wait", r" {4}needs: stats-shard\n", "", "доли: статистику не ждут"),
    ("A1921-one-part", r"pattern: stats-shard-\*", "pattern: stats-shard-1", "доли: не все части"),
    (
        "A1924-gate-without-stats",
        r"\n {10}MUTATION_STATS: reports/mutation/stats",
        "",
        "доли: гейт не знает",
    ),
    ("A1927-sum-of-8", r"shards --count 12", "shards --count 8", "деление порч"),
    (
        "A1927-split-may-fail",
        r"- name: Порчи Python поделены без потерь\n",
        "- name: Порчи Python поделены без потерь\n        continue-on-error: true\n",
        "сумма: деление порч",
    ),
    # Порчи TS (A386, A890): якорь — строка, единственная в тексте, или две строки целиком (L198).
    ("A890-kind-not-on-base", r"\n {8}kind: \[py\]", "", "доли TS: вид не у основы"),
    ("A890-three-ts", r"\n {10}- kind: ts\n {12}shard: 4", "", "доли TS: записей не 4"),
    (
        "A890-ts-gate-skipped",
        r"- name: Mutation testing \(доля TS\)\n {8}if: matrix\.kind == 'ts'",
        "- name: Mutation testing (доля TS)\n        if: matrix.kind == 'tss'",
        "доли TS: шаг порч не по виду",
    ),
    (
        "A890-ts-count-name",
        r"name: mutation-ts-shard-\$\{\{ matrix\.shard \}\}",
        "name: mutation-shard-${{ matrix.shard }}",
        "доли TS: имя счёта",
    ),
    (
        "A890-threshold-on-ts",
        r'(?=          BUDGET_SEC: "1800"\n {10}# Самопроверка)',
        '          MIN_KILLED: "60"\n',
        "доли TS: порог у доли",
    ),
    (
        "A386-ts-budget",
        r'BUDGET_SEC: "1800"(?=\n {10}# Самопроверка)',
        'BUDGET_SEC: "300"',
        "доли TS: бюджет не 1800 с",
    ),
    (
        "A386-ts-judges-python",
        r"LINT_PY_SRC: нет-такого-каталога",
        "LINT_PY_SRC: backend/src",
        "доли TS: судят Python",
    ),
    (
        "A890-ts-counts-in-python",
        r'MUTATION_RECHECK_SEC: "1200"\n {10}MUTATION_COUNTS_DIR: reports/mutation/ts-shards',
        'MUTATION_RECHECK_SEC: "1200"\n          MUTATION_COUNTS_DIR: reports/mutation/shards',
        "доли TS: счёт в каталоге Python",
    ),
    (
        "A890-ts-one-count",
        r"pattern: mutation-ts-shard-\*",
        "pattern: mutation-ts-shard-1",
        "сумма TS: не все счета",
    ),
    (
        "A890-ts-sum-after-green",
        r"- name: Mutation testing \(сумма долей TS\)\n {8}if: \$\{\{ !cancelled\(\) \}\}",
        "- name: Mutation testing (сумма долей TS)",
        "сумма TS: без `!cancelled()`",
    ),
    (
        "A890-ts-fetch-after-green",
        r"\n {8}if: \$\{\{ !cancelled\(\) \}\}\n {8}continue-on-error: true",
        "\n        continue-on-error: true",
        "сумма TS: скачивание без `!cancelled()`",
    ),
    (
        "A890-ts-sum-threshold",
        r'MIN_KILLED: "60"\n {10}MUTATION_COUNTS_DIR: reports/mutation/ts-shards',
        'MIN_KILLED: "50"\n          MUTATION_COUNTS_DIR: reports/mutation/ts-shards',
        "сумма TS: порог не 60 %",
    ),
    (
        "A890-ts-back-in-frontend",
        r"run: npm run check\n",
        "run: npm run check\n      - name: Mutation testing (TS)\n"
        "        run: bash scripts/lint/check_mutation_gate.sh\n",
        "frontend: шаг порч остался",
    ),
    (
        "A890-python-name",
        r"'mutation-shard \(\{0\}\)'",
        "'mutation-shard (py, {0})'",
        "имя доли Python",
    ),
    (
        "A890-ts-sum-reads-python",
        r'MIN_KILLED: "60"\n {10}MUTATION_COUNTS_DIR: reports/mutation/ts-shards',
        'MIN_KILLED: "60"',
        "сумма TS: каталог не TS",
    ),
    (
        "A890-ts-sum-python-dir",
        r'MIN_KILLED: "60"\n {10}MUTATION_COUNTS_DIR: reports/mutation/ts-shards',
        'MIN_KILLED: "60"\n          MUTATION_COUNTS_DIR: reports/mutation/shards',
        "сумма TS: каталог не TS",
    ),
    (
        "A890-ts-recheck-120",
        r'MUTATION_RECHECK_SEC: "1200"(?=\n {10}MUTATION_COUNTS_DIR: reports/mutation/ts-shards)',
        'MUTATION_RECHECK_SEC: "120"',
        "доли TS: самопроверка не 1200 с",
    ),
    (
        "A289-recheck-120",
        r'MUTATION_RECHECK_SEC: "480"(?=\n {10}BUDGET_SEC: "3000")',
        'MUTATION_RECHECK_SEC: "120"',
        "доли: самопроверка не 480 с",
    ),
]


@pytest.mark.parametrize(("case", "old", "new", "named"), COPIES, ids=[c[0] for c in COPIES])
def test_tests_job_copies_are_red_and_named(case: str, old: str, new: str, named: str) -> None:
    """A100, A108, A109, A281, A289, A386, A890, копии: порча джобы tests, долей или суммы, Python
    или TS — красный, названо правило."""
    text = QUALITY.read_text(encoding="utf-8")
    spoiled, count = re.subn(old, lambda _: new, text, count=1)
    assert count == 1, f"{case}: в quality.yml нет места порчи {old!r}"
    assert named in "\n".join(job_contract_problems(yaml.safe_load(spoiled)))
