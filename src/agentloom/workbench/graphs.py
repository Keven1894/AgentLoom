"""Read an instance's knowledge graphs into one node/edge list.

Graph files differ between instances and between generations of the framework:

- nodes sit in ``nodes``, ``skills``, ``behaviors``, ``documents`` or another
  top-level array; any top-level array of objects with an ``id`` is a node array;
- a node keeps its fields at the top level or under ``data``;
- edges come from ``parent``, ``relationships.parent``/``children``, ``links``
  (``{label: [ids]}``), ``contains`` (``[ids]``) and top-level arrays of
  ``{from, to, type}`` or ``{source, target, label}``.

Graphs come from the instance manifest (``kg.files``), so a graph the manifest
declares absent is skipped and an extra graph it declares is read. Nothing here
writes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from agentloom.instance import kg_dir_for, kg_files_for

#: Top-level arrays that hold edges, never nodes.
EDGE_ARRAY_HINTS = ("from", "to", "source", "target")


@dataclass
class GraphFile:
    name: str
    file: Optional[str]
    path: Optional[Path]
    present: bool
    nodes: int = 0
    error: str = ""

    def as_dict(self, root: Path) -> dict[str, Any]:
        rel = None
        if self.path is not None:
            try:
                rel = self.path.relative_to(root).as_posix()
            except ValueError:
                rel = str(self.path)
        return {"name": self.name, "file": self.file, "path": rel, "declared": self.file is not None,
                "present": self.present, "nodes": self.nodes, "error": self.error}


@dataclass
class GraphData:
    graphs: list[GraphFile] = field(default_factory=list)
    nodes: list[dict[str, Any]] = field(default_factory=list)
    edges: list[dict[str, str]] = field(default_factory=list)
    duplicate_ids: list[str] = field(default_factory=list)


def _role_and_track(name: str) -> tuple[str, str]:
    role, _, track = name.partition("-")
    return (role, track) if track else ("other", name)


def _is_node_array(value: Any) -> bool:
    if not isinstance(value, list) or not value:
        return False
    objs = [v for v in value if isinstance(v, dict)]
    return bool(objs) and sum(1 for v in objs if "id" in v) >= len(objs) / 2


def _is_edge_array(value: Any) -> bool:
    if not isinstance(value, list) or not value:
        return False
    first = value[0]
    return isinstance(first, dict) and (("from" in first and "to" in first)
                                        or ("source" in first and "target" in first))


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value)
    return str(value)


def normalize_node(node: dict[str, Any], graph: str, array: str) -> dict[str, Any]:
    data = node.get("data") if isinstance(node.get("data"), dict) else {}
    pick = lambda *keys: next((src[k] for k in keys for src in (node, data) if src.get(k)), "")  # noqa: E731
    role, track = _role_and_track(graph)
    nid = str(node["id"])
    return {
        "id": nid,
        "label": _text(pick("name", "title")) or nid,
        "type": _text(node.get("type") or data.get("type")) or "?",
        "role": role,
        "track": track,
        "graph": graph,
        "array": array,
        "category": _text(pick("category")),
        "status": _text(pick("status", "pack_status")),
        "path": _text(pick("path")),
        "description": _text(pick("description", "summary")),
    }


def _node_edges(node: dict[str, Any]) -> list[tuple[str, str, str]]:
    nid = str(node["id"])
    out: list[tuple[str, str, str]] = []
    rel = node.get("relationships") if isinstance(node.get("relationships"), dict) else {}
    for parent in (node.get("parent"), rel.get("parent")):
        if isinstance(parent, str) and parent:
            out.append((parent, nid, "child"))
    for child in rel.get("children") or []:
        if isinstance(child, str):
            out.append((nid, child, "child"))
    for child in node.get("contains") or []:
        if isinstance(child, str):
            out.append((nid, child, "contains"))
    links = node.get("links") if isinstance(node.get("links"), dict) else {}
    for label, val in links.items():
        for tgt in (val if isinstance(val, list) else [val]):
            if isinstance(tgt, str) and tgt:
                out.append((nid, tgt, str(label)))
    return out


def _array_edges(items: list[Any]) -> list[tuple[str, str, str]]:
    out = []
    for e in items:
        if not isinstance(e, dict):
            continue
        src, tgt = e.get("from", e.get("source")), e.get("to", e.get("target"))
        if isinstance(src, str) and isinstance(tgt, str):
            out.append((src, tgt, str(e.get("type") or e.get("label") or "related")))
    return out


#: More parentless nodes than this means the graph has no single root to link.
MAX_PARENTLESS_ROOTS = 3


def _explicitly_parentless(item: dict[str, Any]) -> bool:
    rel = item.get("relationships")
    return ("parent" in item and item["parent"] is None) or (
        isinstance(rel, dict) and "parent" in rel and rel["parent"] is None)


def _graph_roots(type_roots: dict[str, list[str]], parentless: dict[str, list[str]]) -> dict[str, list[str]]:
    """Each graph's roots: its ``type: root`` nodes, else its nodes with ``parent: null``
    (only when there are few; otherwise the graph has no single root)."""
    out = dict(type_roots)
    for graph, ids in parentless.items():
        if graph not in out and len(ids) <= MAX_PARENTLESS_ROOTS:
            out[graph] = ids
    return out


def _master_edges(master: dict[str, Any], root_id: str,
                  roots_by_graph: dict[str, list[str]]) -> list[tuple[str, str, str]]:
    """Master root → each graph's root. A graph entry names its root (``rootNodeId``);
    older masters only name the graph, so the graph's own roots are used."""
    out = []
    for role in master.get("roles") or []:
        for graph in (role.get("graphs") if isinstance(role, dict) else None) or []:
            if not isinstance(graph, dict):
                continue
            targets = [graph["rootNodeId"]] if graph.get("rootNodeId") else roots_by_graph.get(str(graph.get("id")), [])
            out.extend((root_id, t, "contains") for t in targets)
    return out


def load_graphs(root: Path, manifest: Optional[dict[str, Any]]) -> GraphData:
    """Every graph the instance declares, merged. Edges to unknown ids are dropped."""
    kg_dir = kg_dir_for(root, manifest)
    result = GraphData()
    raw_edges: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    master: Optional[dict[str, Any]] = None
    type_roots: dict[str, list[str]] = {}
    parentless: dict[str, list[str]] = {}

    for name, fname in kg_files_for(manifest).items():
        path = kg_dir / fname if fname else None
        gf = GraphFile(name=name, file=fname, path=path, present=bool(path and path.is_file()))
        result.graphs.append(gf)
        if not gf.present:
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            gf.error = f"not readable JSON: {exc}"
            continue
        if not isinstance(doc, dict):
            gf.error = "top level is not an object"
            continue
        if name == "master":
            master = doc
            continue
        for key, value in doc.items():
            if _is_edge_array(value):
                raw_edges.extend(_array_edges(value))
            elif _is_node_array(value):
                for item in value:
                    if not isinstance(item, dict) or "id" not in item:
                        continue
                    node = normalize_node(item, name, key)
                    gf.nodes += 1
                    if node["id"] in seen:
                        result.duplicate_ids.append(node["id"])
                        continue
                    seen.add(node["id"])
                    result.nodes.append(node)
                    if node["type"] == "root":
                        type_roots.setdefault(name, []).append(node["id"])
                    elif _explicitly_parentless(item):
                        parentless.setdefault(name, []).append(node["id"])
                    raw_edges.extend(_node_edges(item))

    if master is not None:
        root_id = str(master.get("rootNodeId") or "master:root")
        if root_id not in seen:
            seen.add(root_id)
            result.nodes.append({
                "id": root_id, "label": _text(master.get("rootNodeLabel") or master.get("project")) or "Master",
                "type": "root", "role": "master", "track": "master", "graph": "master", "array": "",
                "category": "master", "status": "", "path": "", "description": _text(master.get("description")),
            })
        raw_edges.extend(_master_edges(master, root_id, _graph_roots(type_roots, parentless)))

    dedup: set[tuple[str, str, str]] = set()
    for src, tgt, label in raw_edges:
        key = (src, tgt, label)
        if src in seen and tgt in seen and src != tgt and key not in dedup:
            dedup.add(key)
            result.edges.append({"source": src, "target": tgt, "label": label})
    return result
