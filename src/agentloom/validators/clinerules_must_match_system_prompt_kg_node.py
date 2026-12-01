"""clinerules-must-match-system-prompt-kg-node — Tier A validator.

Behavior MD: agents/behaviors/builder/behavior-clinerules-must-match-canonical-prompt.md

Checks: every host rule file listed in ``.agentloom/hostrules.json`` is exactly what
``agentloom-hostrules`` would generate from its source. In this repository that is
``.clinerules/01-builder-agent-prompt.md``, projected from the ``PROMPT`` section of
the canonical system-prompt KG node; in an instance it is also the per-editor copies
of its bootstrap.

Drift would let one host (for example Cline) run on a different prompt or bootstrap
than the others, and the framework's host-agnostic claim would no longer hold.

Exit 0 when every file matches, or when there is nothing to check (no manifest), or
when agentloom-runtime (which owns the projection) is not installed: that case says
so. CI installs it through the ``[dev]`` extra. Exit 1 on drift, with a diff. Exit 2
when the manifest itself cannot be used.
"""

from __future__ import annotations

import difflib
import sys

from agentloom import REPO_ROOT as WORKSPACE

MANIFEST = WORKSPACE / ".agentloom" / "hostrules.json"


def main() -> int:
    if not MANIFEST.exists():
        print("[INFO] no .agentloom/hostrules.json in this instance - nothing to check.")
        return 0
    try:
        from agentloom_runtime.hostrules import emit
    except ImportError:
        print("[SKIP] agentloom-runtime is not installed, so host rule files cannot be checked "
              "(pip install agentloom[runtime]; the [dev] extra includes it).")
        return 0
    try:
        manifest = emit.load_manifest(MANIFEST, root=WORKSPACE)
        entries = emit.status(manifest)
    except (OSError, ValueError) as exc:
        print(f"[ERROR] {MANIFEST.relative_to(WORKSPACE)}: {exc}")
        return 2

    stale = [e for e in entries if not e.current]
    if not stale:
        print(f"[OK] {len(entries)} host rule file(s) match their source.")
        return 0
    for entry in stale:
        print(f"[VIOLATION] {entry.target.path} is {entry.state} "
              f"(source: {manifest.source_for(entry.target)})")
        path = WORKSPACE / entry.target.path
        current = path.read_text(encoding="utf-8").splitlines(keepends=True) if entry.exists else []
        sys.stdout.writelines(difflib.unified_diff(
            current, emit.render(manifest, entry.target).splitlines(keepends=True),
            fromfile=f"{entry.target.path} (on disk)", tofile=f"{entry.target.path} (generated)"))
    print("\nTo fix: agentloom-hostrules sync")
    return 1


if __name__ == "__main__":
    sys.exit(main())
