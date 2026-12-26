"""``agentloom exchange``: send a skill up, take upstream changes in.

    agentloom exchange push NAME [--upstream PATH] [--full]     prepare a bundle of .agentloom/exchange.json
    agentloom exchange publish RUN                              open the pull request, after the person's yes
    agentloom exchange pull [--co-agenticos-version vX.Y.Z] [--add SKILL] [--add-pack PACK] [--without-models]
    agentloom exchange apply RUN                                write an approved pull on a new branch

The person reads the run's ``summary.md``; ``agentloom-workflow approve RUN --by NAME`` records the yes.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path


def add_parser(sub, root_help: str) -> None:
    top = sub.add_parser("exchange", help="send a skill up to co-agenticOS, take upstream changes in",
                         description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cmds = top.add_subparsers(dest="exchange_command", required=True)
    p = cmds.add_parser("push", help="prepare one bundle for a pull request")
    p.add_argument("name")
    p.add_argument("--upstream", help="a co-agenticOS checkout (default: a fresh copy of main)")
    p.add_argument("--full", action="store_true", help="review everything again")
    p.set_defaults(func=cmd_push)
    p = cmds.add_parser("publish", help="open the pull request of an approved push")
    p.add_argument("run")
    p.add_argument("--gh", default="gh", help="path of the GitHub command line")
    p.set_defaults(func=cmd_publish)
    p = cmds.add_parser("pull", help="try what is new upstream in a temporary copy")
    p.add_argument("--co-agenticos", help="a co-agenticOS checkout")
    p.add_argument("--co-agenticos-version", metavar="vX.Y.Z")
    p.add_argument("--trust-new-pack-release", action="store_true")
    p.add_argument("--add", action="append", default=[], metavar="SKILL")
    p.add_argument("--add-pack", action="append", default=[], metavar="PACK")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--without-models", action="store_true", help="no review by a model; the person reads the changes")
    p.set_defaults(func=cmd_pull)
    p = cmds.add_parser("apply", help="write an approved pull on a new branch")
    p.add_argument("run")
    p.set_defaults(func=cmd_apply)
    for p in cmds.choices.values():
        p.add_argument("--root", help=root_help)


def _guarded(action) -> int:
    from agentloom.exchange.config import ExchangeError

    try:
        from agentloom_runtime.workflow import ApprovalMissing, Blocked, BudgetExceeded, CallFailed, ConfigError
    except ImportError:
        print("[agentloom exchange] needs agentloom-runtime 0.12 or later: pip install \"agentloom[exchange]\"", file=sys.stderr)
        return 2
    try:
        return action()
    except (ExchangeError, ApprovalMissing, Blocked, BudgetExceeded, CallFailed, ConfigError) as exc:
        print(f"[agentloom exchange] stopped: {exc}", file=sys.stderr)
        return 1


def _report(result) -> int:
    print(f"[agentloom exchange] {result.run_id}: {result.status}, ${result.usd:.2f}")
    for line in result.open:
        print(f"  open: {line}")
    if result.summary:
        print(f"  the person reads: {result.summary}")
        print(f"  after their yes : agentloom-workflow approve {result.run_id} --by <name>")
    return 0 if result.status in ("ready", "nothing") else 1


def _root(args) -> Path:
    from agentloom.cli import _root as root

    return root(args)


def cmd_push(args) -> int:
    def action() -> int:
        from agentloom.exchange.config import load
        from agentloom.exchange.publish import fetch_upstream
        from agentloom.exchange.push import push

        root = _root(args)
        load(root).bundle(args.name)  # refuse before anything is downloaded
        with tempfile.TemporaryDirectory(prefix="agentloom-upstream-") as raw:
            tree = Path(args.upstream).resolve() if args.upstream else fetch_upstream(load(root).upstream, Path(raw) / "co")
            return _report(push(root, args.name, tree, full=args.full))

    return _guarded(action)


def cmd_publish(args) -> int:
    def action() -> int:
        from agentloom.exchange.publish import publish

        print(publish(_root(args), args.run, gh=args.gh))
        return 0

    return _guarded(action)


def cmd_pull(args) -> int:
    def action() -> int:
        from agentloom.exchange.pull import pull

        return _report(pull(_root(args), use_models=not args.without_models, co_agenticos=args.co_agenticos,
                            to_version=args.co_agenticos_version, trust_new=args.trust_new_pack_release,
                            add=tuple(args.add), add_packs=tuple(args.add_pack), offline=args.offline))

    return _guarded(action)


def cmd_apply(args) -> int:
    def action() -> int:
        from agentloom.exchange.publish import apply

        print(f"on the new branch {apply(_root(args), args.run)}; merge it the way you merge your own work")
        return 0

    return _guarded(action)
