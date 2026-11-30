"""Skill registry invariants.

S1  every skill file has frontmatter with name, description, metadata.{id, category, status, audience}
S2  name is kebab-case, at most 64 characters and unique; description at most 1024 characters;
    status and audience take allowed values
S3  the file's folder equals its graph role (folder_is = "role") or metadata.category ("category")
S4  metadata.id matches a role's id pattern and resolves to exactly one node, in that role's graph,
    whose path is this file
S5  every type=skill node has a path to an existing file; every declared capability path exists
S6  pointer files exist exactly for skills with metadata.host_activation, are generated text
    (canonical path, same description) and within the line limit
S7  every graph entry's type is allowed; no id is used by more than one node
S8  node contract fields (name, description, category, path, status, capabilities) match the file
    (``agentloom-skills sync --check`` is clean)
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from agentloom.skills import sync as skill_sync
from agentloom.skills.registry import Registry


@dataclass
class Findings:
    errors: list[tuple[str, str]] = field(default_factory=list)

    def err(self, inv: str, msg: str) -> None:
        self.errors.append((inv, msg))


def check(reg: Registry) -> Findings:
    cfg = reg.config
    f = Findings()
    for missing in reg.missing_graphs:
        f.err("S4", f"skills graph not found: {missing}")
    by_id = reg.nodes_by_id()

    names = Counter(sf.name for sf in reg.files if sf.name)
    for sf in reg.files:
        # S1, S2
        for e in sf.contract_errors(cfg.allowed_status, cfg.allowed_audience):
            f.err("S1" if "missing" in e or "frontmatter" in e else "S2", f"{sf.path}: {e}")
        if sf.name and names[sf.name] > 1:
            f.err("S2", f"{sf.path}: name {sf.name!r} used by {names[sf.name]} files")
        if sf.frontmatter is None or not sf.id:
            continue
        # S4 (role from id)
        role = reg.role_of_id(sf.id)
        if role is None:
            f.err("S4", f"{sf.path}: metadata.id {sf.id!r} matches no role pattern ({sorted(cfg.graphs)})")
            continue
        # S3
        expected_folder = role if cfg.folder_is == "role" else sf.meta.get("category")
        if expected_folder and sf.folder != expected_folder:
            f.err("S3", f"{sf.path}: folder {sf.folder!r} should be {expected_folder!r} ({cfg.folder_is})")
        # S4 (resolution)
        found = by_id.get(sf.id, [])
        if len(found) != 1:
            f.err("S4", f"{sf.path}: metadata.id {sf.id!r} resolves to {len(found)} node(s), expected 1")
            continue
        g, node = found[0]
        if g.role != role:
            f.err("S4", f"{sf.path}: node {sf.id} is in the {g.role} graph, expected {role}")
        if node.get("path") != sf.path:
            f.err("S4", f"{sf.path}: node {sf.id} points at {node.get('path')!r}")

    # S5, S7
    allowed = set(cfg.allowed_node_types)
    for sid, entries in by_id.items():
        if len(entries) > 1:
            f.err("S7", f"id {sid!r} used by {len(entries)} nodes")
    for g, node in reg.nodes():
        nid = node.get("id", "?")
        ntype = node.get("type")
        if ntype not in allowed:
            f.err("S7", f"{g.role} :: {nid}: type {ntype!r} not in {sorted(allowed)}")
        if ntype == "skill":
            p = node.get("path")
            if not isinstance(p, str) or not p.strip():
                f.err("S5", f"{g.role} :: {nid}: skill node has no path")
            elif not (cfg.root / p).is_file():
                f.err("S5", f"{g.role} :: {nid}: path {p!r} does not exist")
        for cap in node.get("capabilities") or []:
            if isinstance(cap, str) and not (cfg.root / cap).exists():
                f.err("S5", f"{g.role} :: {nid}: capability {cap!r} does not exist")

    # S6, S8 via the sync plan (one definition of "what it should be")
    pl = skill_sync.plan(reg)
    for target, text in pl.pointer_writes:
        rel = target.relative_to(cfg.root).as_posix()
        state = "missing" if not target.is_file() else "out of date"
        f.err("S6", f"pointer {rel} is {state}")
        if len(text.splitlines()) > cfg.max_pointer_lines:
            f.err("S6", f"pointer {rel} would exceed {cfg.max_pointer_lines} lines")
    for ptr in pl.pointer_removes:
        f.err("S6", f"pointer {ptr.relative_to(cfg.root).as_posix()} has no activated skill")
    for role, sid, fields in pl.node_updates:
        f.err("S8", f"{role} :: {sid}: node fields out of date: {sorted(fields)}")
    for role, node in pl.node_creates:
        f.err("S8", f"{role} :: {node['id']}: skill file has no node")
    return f
