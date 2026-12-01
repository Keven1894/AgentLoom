"""Configuration for the skill registry: where things live, and which conventions apply.

Every deployment keeps its own layout. Nothing here is specific to one instance;
an instance states its layout in ``.agentloom/skills.json`` (all keys optional)::

    {
      "skills_dir": "agents/skills",
      "folder_is": "role",
      "graphs": {"builder": "agents/knowledge-graphs/builder-skills-graph.json",
                 "domain":  "agents/knowledge-graphs/domain-skills-graph.json"},
      "pointer_dirs": [".cursor/skills", ".claude/skills"]
    }
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_PATH = Path(".agentloom") / "skills.json"


@dataclass
class SkillsConfig:
    root: Path
    skills_dir: str = "agents/skills"
    # "category": a file's folder must equal metadata.category (agents/skills/<category>/<slug>.md)
    # "role":     a file's folder must equal the graph role of its node (agents/skills/<role>/<slug>.md)
    folder_is: str = "role"
    graphs: dict[str, str] = field(default_factory=lambda: {
        "builder": "agents/knowledge-graphs/builder-skills-graph.json",
        "domain": "agents/knowledge-graphs/domain-skills-graph.json",
    })
    graph_array_key: str = "skills"
    # Regex per role that metadata.id must match. "{role}" is replaced by the role name.
    id_pattern: str = r"^skill:{role}:[a-z0-9]+(?:-[a-z0-9]+)*$"
    # Host folders that receive generated pointer files (<dir>/<name>/SKILL.md) for
    # skills whose metadata.host_activation is true. Empty = no pointers.
    pointer_dirs: list[str] = field(default_factory=list)
    max_pointer_lines: int = 25
    allowed_status: tuple[str, ...] = ("production", "development", "draft", "retired")
    allowed_audience: tuple[str, ...] = ("builder", "domain", "both")
    allowed_node_types: tuple[str, ...] = ("skill", "capability", "agent", "category", "root")
    skip_files: tuple[str, ...] = ("index.md", "README.md")

    def _apply_manifest_defaults(self) -> None:
        """Take skills.dir / folder_is and the skills-graph files from .agentloom/instance.json.

        ``.agentloom/skills.json`` (applied afterwards) still overrides any of them.
        """
        from agentloom.instance import kg_dir_for, kg_files_for, load_manifest

        manifest = load_manifest(self.root)
        if manifest is None:
            return
        skills = manifest.get("skills") or {}
        self.skills_dir = skills.get("dir", self.skills_dir)
        self.folder_is = skills.get("folder_is", self.folder_is)
        kg_dir = kg_dir_for(self.root, manifest)
        files = kg_files_for(manifest)
        graphs = {}
        for role in ("builder", "domain"):
            fname = files.get(f"{role}-skills")
            if fname:
                graphs[role] = (kg_dir / fname).relative_to(self.root).as_posix()
        self.graphs = graphs

    @classmethod
    def load(cls, root: Path | str) -> "SkillsConfig":
        root = Path(root).resolve()
        cfg = cls(root=root)
        cfg._apply_manifest_defaults()
        path = root / CONFIG_PATH
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            for key, value in data.items():
                if key.startswith("_"):
                    continue
                if not hasattr(cfg, key) or key == "root":
                    raise ValueError(f"{CONFIG_PATH}: unknown key {key!r}")
                default = getattr(cfg, key)
                setattr(cfg, key, tuple(value) if isinstance(default, tuple) else value)
        if cfg.folder_is not in ("role", "category"):
            raise ValueError(f"{CONFIG_PATH}: folder_is must be 'role' or 'category'")
        return cfg

    def id_regex(self, role: str) -> str:
        return self.id_pattern.replace("{role}", role)
