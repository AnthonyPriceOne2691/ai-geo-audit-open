"""Страж корня: из проверяемого коммита достижим ровно один корень, и он — корень основы.

Новый открытый репозиторий начат одним корнем без родителя. Ветка старой истории или слитая с
ней вернула бы старые коммиты, а выложенный коммит виден по хешу и после удаления ветки.
Сравнение — с корнем основы, не с константой: старого корня и имени репозитория в дереве нет.

    python3 -I scripts/root_guard.py --base <основа> [--head <коммит>] [--local-refs]

CI — шаг «Страж корня» сразу после «Diff base», основа — её `BASE`, проверяемый — HEAD: запрос
между несвязанными историями GitHub не откроет, и CI ловит смешанную историю. Хук pre-push —
основа `origin/main` этой папки, проверяемый — выкладываемая ветка по имени, и с `--local-refs`
все ветки, метки и ветки серверов папки: pre-commit отдаёт хуку одну ветку push, а ссылка с
чужой историей держит любой push, пока она в папке. Ссылки не на коммит пропускаются.
Только stdlib: шаг CI идёт до установки окружения.

Выход: 0 — корень один, как у основы; 1 — отказ с причиной; 2 — проверяемого коммита нет.
"""

from __future__ import annotations

import argparse
import subprocess
import sys

#: Причины отказа и совет — дословно: их ищут тесты и человек в журнале.
MIXED = "корней больше одного — история смешана"
FOREIGN = "корень не тот, что у основы — ветка из другой истории"
NO_BASE = "основы нет — сравнивать не с чем"
HINT = (
    "пока такие ссылки в папке, ни один push из неё не пройдёт:"
    " удалите их или выкладывайте из новой папки"
)


def roots(rev: str) -> list[str] | None:
    """Корни, достижимые из ревизии, по порядку; None — ревизия не ведёт к коммиту."""
    done = subprocess.run(  # noqa: S603 -- git без оболочки; ревизия — после --end-of-options
        ["git", "rev-list", "--max-parents=0", "--end-of-options", f"{rev}^{{commit}}", "--"],
        capture_output=True,
        text=True,
        check=False,
    )
    return sorted(done.stdout.split()) if done.returncode == 0 else None


def local_refs() -> list[str]:
    """Ветки, метки и ветки серверов папки. `refs/stash` — нет: `stash -u` кладёт коммит без
    родителя."""
    done = subprocess.run(
        ["git", "for-each-ref", "--format=%(refname)", "refs/heads", "refs/tags", "refs/remotes"],
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.split()


def verdict(base: list[str] | None, head: list[str]) -> str | None:
    """None — корень один, как у основы; иначе причина. Основа с двумя корнями — тоже отказ."""
    if base is None:
        return NO_BASE
    if len(head) > 1 or len(base) > 1:
        return MIXED
    return None if head == base else FOREIGN


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Страж корня: один корень, как у основы")
    parser.add_argument("--base", required=True, help="основа: BASE шага Diff base, origin/main")
    parser.add_argument("--head", default="HEAD", help="проверяемый коммит, по умолчанию HEAD")
    parser.add_argument("--local-refs", action="store_true", help="и все ссылки папки (pre-push)")
    args = parser.parse_args(argv)
    head = roots(args.head)
    if head is None:
        print(f"страж корня: проверяемого коммита нет — {args.head}", file=sys.stderr)
        return 2
    base = roots(args.base)
    # Негодную основу судить не с чем: отказ один, по проверяемому коммиту.
    local = local_refs() if args.local_refs and base is not None and len(base) == 1 else []
    judged = {args.head: head}
    for ref in local:
        if ref not in judged and (found := roots(ref)) is not None:
            judged[ref] = found
    reasons = {name: verdict(base, found) for name, found in judged.items()}
    bad = [name for name, reason in reasons.items() if reason is not None]
    if not bad:
        print(f"страж корня: корень один, как у основы {args.base}")
        return 0
    count = "нет" if base is None else str(len(base))
    for name in bad:
        print(f"страж корня: {reasons[name]}", file=sys.stderr)
        said = f"корней: у {name} — {len(judged[name])}, у основы {args.base} — {count}"
        print(f"  {said}", file=sys.stderr)
    if any(name in local for name in bad):
        print(f"  {HINT}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
