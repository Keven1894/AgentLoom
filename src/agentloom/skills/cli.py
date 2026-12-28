"""agentloom-skills — validate the skill registry, generate nodes and pointers, and share skills.

    agentloom-skills validate [--root DIR] [--json]
    agentloom-skills sync [--check] [--root DIR]

Sharing one skill between instances (C1; docs/guides/skill-sharing.md):

    agentloom-skills quiz check SKILL_ID                         (sharing side)
    agentloom-skills export SKILL_ID --version X.Y.Z --out DIR [--link-base URL]
    agentloom-skills install PACKAGE_DIR --accepted-by "NAME"    (receiving side)
    agentloom-skills quiz questions SKILL_ID
    agentloom-skills receipt SKILL_ID --answers FILE --answered-by "AGENT"
    agentloom-skills uninstall SKILL_ID
    agentloom-skills ledger record RECEIPT_FILE                  (sharing side)
    agentloom-skills ledger list [--stale] [--json]

Exit codes: 0 clean; 1 violations, drift, a failed quiz or a refused package; 2 configuration error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from agentloom.skills import packages as pkg
from agentloom.skills import sync as skill_sync
from agentloom.skills import validate as skill_validate
from agentloom.skills.config import SkillsConfig
from agentloom.skills.registry import Registry


def _base(root: str | None) -> Path:
    if root:
        return Path(root).resolve()
    from agentloom import REPO_ROOT
    return Path(REPO_ROOT)


def _registry(root: str | None) -> Registry:
    return Registry.load(SkillsConfig.load(_base(root)))


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="agentloom-skills", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    root_opt = argparse.ArgumentParser(add_help=False)
    root_opt.add_argument("--root", help="instance root (default: as the tools resolve it)")

    v = sub.add_parser("validate", parents=[root_opt], help="check the registry invariants S1-S8")
    v.add_argument("--json", action="store_true")
    s = sub.add_parser("sync", parents=[root_opt], help="write node contract fields and pointer files")
    s.add_argument("--check", action="store_true", help="report drift, write nothing; exit 1 on drift")

    e = sub.add_parser("export", parents=[root_opt], help="write a shareable package of one skill")
    e.add_argument("skill_id")
    e.add_argument("--version", required=True, help="the package version, X.Y.Z")
    e.add_argument("--out", required=True, help="directory to write <name>/ into")
    e.add_argument("--link-base", help="public URL of this repository's tree; relative links are rewritten to it")
    e.add_argument("--force", action="store_true", help="overwrite a non-empty output folder")

    i = sub.add_parser("install", parents=[root_opt], help="install a package (a named person accepts it)")
    i.add_argument("package_dir")
    i.add_argument("--accepted-by", required=True, help="the person who accepts the install")
    i.add_argument("--force", action="store_true", help="reinstall the same version, or overwrite a local edit")

    u = sub.add_parser("uninstall", parents=[root_opt], help="remove a skill installed from a package")
    u.add_argument("skill_id")
    u.add_argument("--force", action="store_true", help="remove it even if it was edited here")

    q = sub.add_parser("quiz", help="the single-skill quiz")
    qsub = q.add_subparsers(dest="quiz_cmd", required=True)
    qc = qsub.add_parser("check", parents=[root_opt], help="check the author's quiz for a skill (sharing side)")
    qc.add_argument("skill_id")
    qq = qsub.add_parser("questions", parents=[root_opt], help="print an installed skill's questions (receiving side)")
    qq.add_argument("skill_id")

    r = sub.add_parser("receipt", parents=[root_opt], help="grade the quiz answers and write the receipt")
    r.add_argument("skill_id")
    r.add_argument("--answers", required=True, help="a JSON list, or numbered answers (1. ... 2. ...)")
    r.add_argument("--answered-by", required=True, help="the agent that answered, through its own retrieval")

    lg = sub.add_parser("ledger", help="the sharing instance's distribution ledger")
    lsub = lg.add_subparsers(dest="ledger_cmd", required=True)
    lr = lsub.add_parser("record", parents=[root_opt], help="record a receipt sent back by a recipient")
    lr.add_argument("receipt_file")
    ll = lsub.add_parser("list", parents=[root_opt], help="shares, one row per skill and recipient")
    ll.add_argument("--stale", action="store_true", help="only recipients holding an older version")
    ll.add_argument("--json", action="store_true")
    return ap


def main(argv: list[str] | None = None) -> int:
    from agentloom.console import use_utf8

    use_utf8()
    from agentloom.instance import warn_if_checking_elsewhere

    warn_if_checking_elsewhere()
    args = _parser().parse_args(argv)
    try:
        if args.cmd in ("validate", "sync"):
            return _registry_cmd(args)
        return _package_cmd(args)
    except (ValueError, json.JSONDecodeError) as exc:
        refused = isinstance(exc, pkg.PackageError)
        print(("[REFUSED] " if refused else "[CONFIG] ") + str(exc), file=sys.stderr)
        return 1 if refused else 2


def _registry_cmd(args) -> int:
    reg = _registry(args.root)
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


def _package_cmd(args) -> int:
    root = _base(args.root)
    if args.cmd == "export":
        res = pkg.export(root, args.skill_id, args.version, Path(args.out), link_base=args.link_base, force=args.force)
        print(f"Exported {args.skill_id} {args.version} to {res.directory}")
        if res.dropped_metadata:
            print(f"  metadata not shared (instance-specific): {', '.join(res.dropped_metadata)}")
        print(f"  recorded in {pkg.LEDGER_PATH.as_posix()}; send the folder, then record the receipt that comes back")
        return 0
    if args.cmd == "install":
        res = pkg.install(root, Path(args.package_dir), accepted_by=args.accepted_by, force=args.force)
        if res.action == "conflict":
            print(f"[CONFLICT] {res.path}: {res.note}")
            return 1
        p = res.package
        print(f"{res.action.capitalize()} {p['id']} {p['version']} from {p['source']['instance']} at {res.path}")
        for line in res.sync:
            print(f"  sync: {line}")
        print(f"  next: the agent answers `agentloom-skills quiz questions {p['id']}` through its own retrieval, "
              f"then `agentloom-skills receipt {p['id']} --answers FILE --answered-by AGENT`")
        return 0
    if args.cmd == "uninstall":
        path, _ = pkg.uninstall(root, args.skill_id, force=args.force)
        print(f"Uninstalled {args.skill_id}; receipt for the sharer: {path.relative_to(root).as_posix()}")
        return 0
    if args.cmd == "quiz":
        if args.quiz_cmd == "questions":
            for n, q in enumerate(pkg.questions(root, args.skill_id), 1):
                print(f"{n}. {q}")
            return 0
        reg = _registry(args.root)
        sf = next((f for f in reg.files if f.id == args.skill_id), None)
        if sf is None:
            raise pkg.PackageError(f"no skill with metadata.id {args.skill_id!r}")
        path = pkg.quiz_path(root, sf.name or "")
        if not path.is_file():
            raise pkg.PackageError(f"no quiz at {path.relative_to(root).as_posix()}")
        problems = pkg.check_quiz(json.loads(path.read_text(encoding="utf-8")),
                                  (sf.description or "") + "\n" + sf.body)
        for p in problems:
            print(f"  [QUIZ] {p}")
        print("\nQuiz ok." if not problems else f"\n{len(problems)} problem(s).")
        return 1 if problems else 0
    if args.cmd == "receipt":
        text = Path(args.answers).read_text(encoding="utf-8")
        path, data = pkg.receipt(root, args.skill_id, text, answered_by=args.answered_by)
        for n, r in enumerate(data["results"], 1):
            print(f"  {n}. {'pass' if r['passed'] else 'FAIL'} ({r['facts_found']}/{r['facts_required']} facts) {r['question']}")
        print(f"\nQuiz {'PASSED' if data['passed'] else 'FAILED'} (attempt {data['attempt']}). "
              f"Receipt: {path.relative_to(root).as_posix()}; send it to {data['source']}.")
        if not data["passed"]:
            print("  Diagnose each failure: not retrievable, retrieved but misread, or the skill text is unclear.")
        return 0 if data["passed"] else 1
    if args.cmd == "ledger":
        if args.ledger_cmd == "record":
            row = pkg.ledger_record(root, json.loads(Path(args.receipt_file).read_text(encoding="utf-8")))
            state = "complete" if pkg.share_complete(row) else f"not complete (quiz {row.get('quiz')})"
            print(f"Recorded {row['id']} {row['version']} -> {row['recipient']}: {state}")
            return 0
        rows = pkg.ledger_rows(root, stale=args.stale)
        if args.json:
            print(json.dumps(rows, indent=2))
            return 0
        for r in rows:
            flags = [f for f, on in (("complete", r["complete"]), ("STALE", r["stale"]),
                                     ("uninstalled", r["uninstalled"])) if on]
            print(f"  {r['id']} {r['version']} -> {r['recipient']} (accepted by {r.get('accepted_by') or '?'}; "
                  f"quiz {r.get('quiz') or '?'}) {' '.join(flags)}")
        print(f"\n{len(rows)} share(s)." if rows else "No shares recorded.")
        return 0
    raise AssertionError(args.cmd)


if __name__ == "__main__":
    sys.exit(main())
