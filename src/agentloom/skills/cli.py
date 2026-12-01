"""agentloom-skills — validate the skill registry and generate nodes and pointers.

    agentloom-skills validate [--root DIR] [--json]
    agentloom-skills sync [--check] [--root DIR]

Exit codes: 0 clean; 1 violations or drift; 2 configuration error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from agentloom.skills import sync as skill_sync
from agentloom.skills import validate as skill_validate
from agentloom.skills.config import SkillsConfig
from agentloom.skills.registry import Registry


def _registry(root: str | None) -> Registry:
    if root:
        base = Path(root)
    else:
        from agentloom import REPO_ROOT
        base = REPO_ROOT
    return Registry.load(SkillsConfig.load(base))


def main(argv: list[str] | None = None) -> int:
    from agentloom.instance import warn_if_checking_elsewhere

    warn_if_checking_elsewhere()
    ap = argparse.ArgumentParser(prog="agentloom-skills", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check the registry invariants S1-S8")
    v.add_argument("--root")
    v.add_argument("--json", action="store_true")
    s = sub.add_parser("sync", help="write node contract fields and pointer files")
    s.add_argument("--root")
    s.add_argument("--check", action="store_true", help="report drift, write nothing; exit 1 on drift")
    args = ap.parse_args(argv)

    try:
        reg = _registry(args.root)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"[CONFIG] {exc}", file=sys.stderr)
        return 2

    if args.cmd == "validate":
        f = skill_validate.check(reg)
        if args.json:
            print(json.dumps({"files": len(reg.files),
                              "errors": [{"invariant": i, "message": m} for i, m in f.errors]}, indent=2))
        else:
            for inv, msg in f.errors:
                print(f"  [{inv}] {msg}")
            print(f"\nChecked {len(reg.files)} skill file(s), {len(reg.nodes())} graph entr(ies); "
                  f"{len(f.errors)} violation(s).")
        return 1 if f.errors else 0

    pl = skill_sync.plan(reg)
    for line in pl.lines(reg.config.root):
        print(("  [DRIFT] " if args.check else "  ") + line)
    for p in pl.skipped:
        print(f"  [SKIP] {p}: no usable frontmatter contract (see `agentloom-skills validate`)")
    if args.check:
        print("\nNo drift." if pl.empty else "\nDrift found; run `agentloom-skills sync`.")
        return 0 if pl.empty else 1
    skill_sync.apply(reg, pl)
    print("\nNothing to do." if pl.empty else "\nSynced.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
