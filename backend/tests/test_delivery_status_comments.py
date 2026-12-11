"""HTML-комментарии и блоки кода в STATUS (адаптация `delivery_base`, `_limits`, `_runtime`,
`_check`, `_journals` из `scripts/` — кандидат в канон): `max_…=N` или строка поля в них — ни
override, ни waiver, ни порог `max_runtime_paths`, ни значение поля. Как в разметке: `<!--` в коде —
не комментарий, код в строке остаётся; незакрытые `<!--` или блок кода прячут текст до конца —
ошибка гейта с номером строки. Функции гейта зовутся отдельным процессом: предел — `breaker_limits`
и суд `breaker_verdicts` по подставному диффу (10 файлов, net 2000, класс M); порог —
`breaker_value`; срок архива — `check_overdue_observation`; слово §3.1b — `check_journals`."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import envguard
import pytest

SCRIPTS = envguard.ROOT / "scripts"
#: Тела вызовов для `answer`: ввод — `x`, ответ — `out`.
LIMITS_CALL = (
    "from delivery_limits import breaker_limits, breaker_verdicts; errors = []; "
    "limits = breaker_limits(x, errors); parsed = errors[:]; "
    "breaker_verdicts(10, 2000, 'M', limits, errors, []); "
    "out = [limits['max_loc_diff'], parsed, any('net loc_diff 2000' in e for e in errors)]"
)
RUNTIME_CALL = "import delivery_runtime as r; out = r.breaker_value(x, 'max_runtime_paths')"
OBSERVE_CALL = (
    "from pathlib import Path; import delivery_check as c; c.ARCHIVE = Path(x[0]); out = []; "
    "c.check_overdue_observation([x[1]], out)"
)
JOURNALS_CALL = (
    "from pathlib import Path; import delivery_base as b, delivery_journals as j; h = Path(x[1]); "
    "f = {n: h / f'{n}.md' for n in ('spec', 'plan', 'tasks', 'verify', 'eval_smoke')}; "
    "[p.touch() for p in f.values()]; args = type('Args', (), {'__getattr__': lambda *_: None})(); "
    "ctx = b.ActiveCtx(phase='verify', klass='S', implement_like=set(), home=h, **f); out = []; "
    "j.check_journals(x[0], args, out, [], ctx); out = any('§3.1b' in e for e in out)"
)


def answer(call: str, payload: object) -> Any:
    """`out` вызова `call` в отдельном процессе; `x` — `payload` через JSON только из ASCII,
    байткод в `scripts/` не пишется (`-B`)."""
    code = f"import json, sys; sys.path.insert(0, sys.argv[1]); x = json.load(sys.stdin); {call}"
    done = subprocess.run(
        [sys.executable, "-I", "-B", "-c", f"{code}; print(json.dumps(out))", str(SCRIPTS)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


def heads(errors: list[str]) -> list[str]:
    """Начала ошибок гейта — до первого « — »."""
    return [e.split(" — ")[0] for e in errors]


FIELD = "- **circuit_breakers:** max_loc_diff=1700 max_files_touched=50\n"
#: Значение поля в коде строки: код в строке остаётся.
CODE_FIELD = "- **circuit_breakers:** `max_loc_diff=1700`\n"
#: Прежняя строка поля: закомментированная или в блоке кода, предел поля 1700 не поднимает.
OLD = "- **circuit_breakers:** max_loc_diff=2500"
WAIVERS = "- **waivers:** none\n"
#: Образец waiver (с reason= и by=human:) в комментарии под полем waivers.
sample = (WAIVERS + "  <!-- образец: {} reason=… by=human:… -->\n").format
SIGNED = "- **waivers:** max_loc_diff=2600 reason=перенос by=human:x\n"
UNSIGNED = "- **waivers:** max_loc_diff=2600\n"
#: [предел max_loc_diff, начала ошибок разбора, net 2000 пойман]: предел поля, ошибок нет.
KEPT = [1700, [], True]
#: Начала ошибок гейта; номер строки незакрытого дописывает случай.
UNCLOSED = "STATUS: незакрытый `<!--` на строке"
WAIVER = "waiver max_loc_diff=2600 без reason= и by=human: (§3.4)"
LIMIT_CASES = [
    pytest.param(FIELD, KEPT, id="field-only"),
    pytest.param(CODE_FIELD, KEPT, id="field-value-in-code-span"),
    # Разметка — по порядку текста: кавычка внутри комментария не открывает код до поля ниже.
    pytest.param("<!-- ` -->\n" + CODE_FIELD, KEPT, id="backtick-inside-comment-above-field"),
    pytest.param(FIELD + f"<!-- {OLD} -->\n", KEPT, id="comment-after-field-with-field-word"),
    pytest.param(FIELD + f"<!--\n{OLD}\n-->\n", KEPT, id="multiline-comment-after-field"),
    pytest.param(FIELD + sample("max_loc_diff=2600"), KEPT, id="waiver-sample-comment-after-field"),
    pytest.param(f"<!-- {OLD} -->\n" + FIELD, KEPT, id="comment-with-field-word-before-field"),
    pytest.param(
        FIELD + "<!-- max_loc_diff=2500 -->\n", KEPT, id="comment-without-field-word-after-field"
    ),
    pytest.param(FIELD + f"```text\n{OLD}\n```\n", KEPT, id="fenced-sample-after-field"),
    # Незакрытый `<!--` прячет всё ниже: ошибка с его строкой; поле под ним скрыто — предел 800.
    pytest.param(
        FIELD + f"<!--\n{OLD}\n", [1700, [f"{UNCLOSED} 2"], True], id="unclosed-comment-after-field"
    ),
    pytest.param(
        "<!--\n" + FIELD, [800, [f"{UNCLOSED} 1"], True], id="unclosed-comment-hides-field"
    ),
    # Вне комментария — как прежде: подписанный waiver поднимает предел, без подписи — ошибка.
    pytest.param(FIELD + SIGNED, [2600, [], False], id="signed-waiver-outside-comment"),
    pytest.param(FIELD + UNSIGNED, [1700, [WAIVER], True], id="unsigned-waiver-outside-comment"),
]


@pytest.mark.parametrize(("status", "verdict"), LIMIT_CASES)
def test_comment_is_neither_override_nor_waiver(status: str, verdict: list[object]) -> None:
    """`max_…=N` в комментарии и блоке кода предел не поднимает и ложной ошибки разбора не даёт."""
    limit, parsed, caught = answer(LIMITS_CALL, status)
    assert [limit, heads(parsed), caught] == verdict


#: Строка поля с порогом 3.
PATHS = "- **circuit_breakers:** max_runtime_paths=3"
CAP_CASES = [
    pytest.param(WAIVERS, 1, id="no-cap"),
    pytest.param(WAIVERS + f"<!-- {PATHS} -->\n", 1, id="comment-with-field-word"),
    pytest.param(sample("max_runtime_paths=3"), 1, id="waiver-sample-comment"),
    pytest.param(WAIVERS + f"<!--\n{PATHS}\n", 1, id="unclosed-comment"),
    pytest.param(f"{PATHS}\n", 3, id="field-outside-comment"),
]


@pytest.mark.parametrize(("status", "cap"), CAP_CASES)
def test_comment_does_not_raise_runtime_paths_cap(status: str, cap: int) -> None:
    """Порог `max_runtime_paths` из комментария не берётся; строка поля вне комментария — да."""
    assert answer(RUNTIME_CALL, status) == cap


SLUG = "2020-01-01-probe"
#: Настоящий срок наблюдения истёк, `observed.md` нет: верный вердикт — просрочка.
REAL_UNTIL = "- **observe_until:** 2020-01-01 — неделя после слияния\n"
#: Будущий срок в разметке выше настоящего: прочти его гейт — просрочки не будет.
STALE = "- **observe_until:** 2099-12-31"
#: Обычный комментарий ниже срока: закрыл бы ложный `<!--` выше — срок пропал бы молча.
NEXT = "<!-- обычный -->\n"
OVERDUE = f"наблюдение просрочено: {SLUG}"
ARCHIVED = f"delivery/archive/{SLUG}: "
UNCLOSED_FENCE = "STATUS: незакрытый блок кода на строке"
#: Разметка выше и ниже настоящего срока и начало единственной ошибки гейта.
ARCHIVE_CASES = [
    pytest.param("", "", OVERDUE, id="real-line-only"),
    pytest.param(f"<!--\n{STALE}\n-->\n", "", OVERDUE, id="multiline-comment-above-real-line"),
    pytest.param(f"<!-- {STALE} -->\n", "", OVERDUE, id="single-line-comment-above-real-line"),
    # Незакрытые `<!--` и блок кода прячут срок: ошибка с номером строки (1 — заголовок).
    pytest.param(
        f"<!--\n{STALE}\n", "", f"{ARCHIVED}{UNCLOSED} 2", id="unclosed-comment-above-real-line"
    ),
    pytest.param("```\n", "", f"{ARCHIVED}{UNCLOSED_FENCE} 2", id="unclosed-fence-hides-field"),
    # `<!--` в коде и в блоке кода — не комментарий; поле в блоке кода — не поле.
    pytest.param("- **note:** знак `<!--`\n", NEXT, OVERDUE, id="code-span-comment-start"),
    pytest.param(
        f"```text\n{STALE}\n<!--\n```\n", NEXT, OVERDUE, id="fenced-block-field-and-comment-start"
    ),
    # `<!-->` — целый комментарий (CommonMark), а не начало до `-->` ниже.
    pytest.param("<!-->\n", NEXT, OVERDUE, id="short-whole-comment-above-real-line"),
]


@pytest.mark.parametrize(("above", "below", "expected"), ARCHIVE_CASES)
def test_archive_status_comment_does_not_hide_observation(
    tmp_path: Path, above: str, below: str, expected: str
) -> None:
    """Сквозной путь §13.1 по архиву во временном каталоге: разметка выше настоящего срока не
    подменяет его и не прячет молча."""
    (tmp_path / SLUG).mkdir()
    status = f"# STATUS\n{above}{REAL_UNTIL}{below}"
    (tmp_path / SLUG / "STATUS.md").write_text(status, encoding="utf-8")
    assert heads(answer(OBSERVE_CALL, [str(tmp_path), SLUG])) == [expected]


WORD_CASES = [
    pytest.param("<!-- характеризационные тесты — потом -->\n", True, id="word-in-comment"),
    pytest.param("- характеризационные тесты: tests/test_x.py\n", False, id="word-in-text"),
]


@pytest.mark.parametrize(("note", "caught"), WORD_CASES)
def test_refactor_word_in_comment_is_not_characterization(
    tmp_path: Path, note: str, caught: bool
) -> None:
    """§3.1b: при kind=refactor и behavior-oracles: weak слово «характеризац…» в комментарии ошибку
    не снимает, в тексте STATUS — снимает."""
    status = "- **kind:** refactor\n- **behavior-oracles:** weak\n" + note
    assert answer(JOURNALS_CALL, [status, str(tmp_path)]) is caught
