"""Load skill files and skills graphs together, so invariants can be checked across both."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from agentloom.skills.config import SkillsConfig
from agentloom.skills.contract import SkillFile, read_skill_file


@dataclass
class GraphFile:
    role: str
    path: Path
    data: dict

    def entries(self, key: str) -> list[dict]:
        items = self.data.get(key)
        return items if isinstance(items, list) else []


@dataclass
class Registry:
    config: SkillsConfig
    files: list[SkillFile] = field(default_factory=list)
    graphs: list[GraphFile] = field(default_factory=list)
    missing_graphs: list[str] = field(default_factory=list)

    @classmethod
    def load(cls, config: SkillsConfig) -> "Registry":
        reg = cls(config=config)
        root = config.root
        skills_dir = root / config.skills_dir
        if skills_dir.is_dir():
            for p in sorted(skills_dir.rglob("*.md")):
                if p.name in config.skip_files:
                    continue
                reg.files.append(read_skill_file(p, root))
        for role, rel_path in config.graphs.items():
            gp = root / rel_path
            if gp.is_file():
                reg.graphs.append(GraphFile(role=role, path=gp, data=json.loads(gp.read_text(encoding="utf-8"))))
            else:
                reg.missing_graphs.append(rel_path)
        return reg

    # ---- lookups ---------------------------------------------------------

    def nodes(self) -> list[tuple[GraphFile, dict]]:
        key = self.config.graph_array_key
        return [(g, n) for g in self.graphs for n in g.entries(key) if isinstance(n, dict)]

    def nodes_by_id(self) -> dict[str, list[tuple[GraphFile, dict]]]:
        out: dict[str, list[tuple[GraphFile, dict]]] = {}
        for g, n in self.nodes():
            out.setdefault(str(n.get("id")), []).append((g, n))
        return out

    def role_of_id(self, skill_id: str | None) -> str | None:
        if not skill_id:
            return None
        for role in self.config.graphs:
            if re.match(self.config.id_regex(role), skill_id):
                return role
        return None

    def graph_for_role(self, role: str) -> GraphFile | None:
        return next((g for g in self.graphs if g.role == role), None)
