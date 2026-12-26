"""From the instance's nodes to a pack's files, block by block.

Each node is cut into *units*: its title, its description and the blocks of its page. The memory of a bundle maps the
hash of a unit to the text that was accepted for it, so code can rebuild every unit that did not change.
"""

from __future__ import annotations

import json
import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional

from agentloom.exchange.config import MEMORY_DIR, NODE_ID, Bundle, ExchangeConfig, ExchangeError
from agentloom.instance import load_manifest
from agentloom.lifecycle import _graph_nodes, _node_path
from agentloom.skills.contract import dump_frontmatter, split_frontmatter

FOLDERS = {"skill": "skills", "knowledge": "knowledge", "behavior": "behaviors"}
STATUS = {"draft": "seed", "development": "in use", "production": "established"}
_LINK = re.compile(r"(\]\()([^)\s]+)(\))")
_H1 = re.compile(r"\A\s*#\s+(.+?)\s*$", re.M)


def pack_path(node_id: str, pack: str) -> str:
    kind, _, name = node_id.split(":")
    tail = f"{name}/SKILL.md" if kind == "skill" else f"{name}.md"
    return f"domains/{pack}/{FOLDERS[kind]}/{tail}"


@dataclass(frozen=True)
class Unit:
    id: str      # "u1", as the models see it
    scope: str   # "<node id>#title" | "#description" | "#body"
    text: str
    gap: str = "\n\n"


@dataclass
class Document:
    node_id: str
    source_path: str
    target_path: str
    front: dict[str, Any]
    units: list[Unit]


@dataclass
class Memory:
    """What was accepted for one bundle. Kept in git; holds public text and hashes of the private one."""

    path: Path
    blocks: dict[str, Optional[str]] = field(default_factory=dict)
    checks: list[dict[str, str]] = field(default_factory=list)
    quiz: list[dict[str, Any]] = field(default_factory=list)
    published: dict[str, str] = field(default_factory=dict)  # pack path -> SHA-256 of the text that went up
    full_review: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, root: Path, name: str) -> "Memory":
        path = root / MEMORY_DIR / f"{name}.json"
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        return cls(path, **{k: v for k, v in data.items() if k != "schema_version"})

    def dump(self) -> str:
        from agentloom_runtime.workflow.memory import dumps

        return dumps({"schema_version": 1, "blocks": self.blocks, "checks": self.checks, "quiz": self.quiz,
                      "published": self.published, "full_review": self.full_review})


def _front(kind: str, name: str, node: Mapping[str, Any], meta: Mapping[str, Any], pack: str) -> dict[str, Any]:
    if kind == "skill":
        keep = {"pack": pack, "status": meta.get("pack_status") or STATUS.get(str(meta.get("status")), "seed"),
                "generality": meta.get("generality") or "mixed", "independence": meta.get("independence") or "B0",
                "portability": meta.get("portability") or "P0"}
        return {"name": name, "metadata": {**keep, **({"code": meta["code"]} if meta.get("code") else {})}}
    if kind == "behavior":
        related = [x for x in (node.get("links") or {}).get("related") or []]
        return {"name": name, "metadata": {"category": node.get("category") or pack, "priority": node.get("priority") or "medium",
                                           "related": related}}
    return {"name": name, "metadata": {"category": pack}}


def collect(root: Path, config: ExchangeConfig, bundle: Bundle, swap) -> list[Document]:
    """The bundle's documents. ``swap`` replaces private names; it runs on every text before anything else sees it."""
    from agentloom_runtime.workflow.memory import split_blocks

    nodes = _graph_nodes(root, load_manifest(root) or {})
    missing = [n for n in bundle.nodes if n not in nodes]
    if missing:
        raise ExchangeError(f"not in the graphs of this instance: {', '.join(missing)}")
    where = {n: _node_path(nodes[n]) for n in bundle.nodes}
    targets = {path: pack_path(n, bundle.pack) for n, path in where.items()}
    everything = {_node_path(node): nid for nid, node in nodes.items() if _node_path(node)}
    replace = sorted(bundle.replace.items(), key=lambda kv: -len(kv[0]))

    def clean(text: str) -> str:
        for old, new in replace:
            text = text.replace(old, new)
        return swap(text)

    count = 0
    documents = []
    for node_id in bundle.nodes:
        path = where[node_id]
        config.refuse_path(path)
        if not (root / path).is_file():
            raise ExchangeError(f"{node_id}: {path} does not exist")
        kind, _, name = node_id.split(":")
        node = nodes[node_id]
        front, body = split_frontmatter((root / path).read_text(encoding="utf-8"))
        target = targets[path]

        def link(m: re.Match) -> str:
            address = m.group(2)
            if re.match(r"^[a-z][a-z0-9+.-]*:", address) or address.startswith("#"):
                return m.group(0)
            file, _, anchor = address.partition("#")
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(path), file))
            goal = targets.get(resolved)
            if goal is None and resolved in everything and (root / resolved).is_file():
                goal = upstream_path(root, everything[resolved], resolved)
            return m.group(1) + (posixpath.relpath(goal, posixpath.dirname(target)) + (f"#{anchor}" if anchor else "")
                                 if goal else address) + m.group(3)

        body = _LINK.sub(link, body)
        found = _H1.match(body)
        title = found.group(1) if found else name.replace("-", " ").title()
        body = body[found.end():] if found else body
        description = (front or {}).get("description") or node.get("description") or (node.get("data") or {}).get("description")
        units = []
        for scope, text, gap in (("title", title, ""), ("description", str(description or ""), ""),
                                 *(("body", b.text, b.gap) for b in split_blocks(body.lstrip("\n")))):
            count += 1
            units.append(Unit(f"u{count}", f"{node_id}#{scope}", clean(text), gap))
        documents.append(Document(node_id, path, target, _front(kind, name, node, (front or {}).get("metadata") or {},
                                                                bundle.pack), units))
    return documents


def upstream_path(root: Path, node_id: str, path: str) -> Optional[str]:
    """Where a page that came from a pack lives upstream, so that a link to it stays a link."""
    record = ((load_manifest(root) or {}).get("managed_files") or {}).get(path) or {}
    generator = str(record.get("generator", ""))
    if not generator.startswith("pack:") or not NODE_ID.match(node_id):
        return None
    return pack_path(node_id, generator.removeprefix("pack:"))


def units_of(documents: list[Document]) -> dict[str, Unit]:
    return {u.id: u for d in documents for u in d.units}


def render(documents: list[Document], texts: Mapping[str, Optional[str]]) -> dict[str, str]:
    """Pack path -> text. ``texts``: unit id -> accepted text, ``None`` for a unit that is left out."""
    out = {}
    for d in documents:
        title, description = texts[d.units[0].id], texts[d.units[1].id]
        blocks = [(texts[u.id], u.gap) for u in d.units[2:] if texts[u.id]]
        front = {"name": d.front["name"], **({} if d.node_id.startswith("skill:") else {"title": title}),
                 "description": " ".join((description or "").split()), "metadata": d.front["metadata"]}
        body = "".join(text + (gap or "\n\n") for text, gap in blocks).rstrip("\n")
        out[d.target_path] = f"{dump_frontmatter(front)}\n# {title}\n\n{body}\n"
    return out
