"""AgentLoom — executable governance framework for builder agents.

Python code lives under ``src/agentloom/``. Data and content (knowledge graphs,
docs, ``.clinerules``) live at the repository root.

``REPO_ROOT`` and ``KG_DIR`` come from ``agentloom.instance``:

1. ``$AGENTLOOM_REPO_ROOT`` if set;
2. the nearest ``.agentloom/instance.json`` above the current directory (the
   instance manifest, also read by ``agentloom_runtime.kg.paths``);
3. walk up from this file to the nearest ``agents/knowledge-graphs`` (a checkout
   of AgentLoom itself; the behaviour before the manifest).

Graph file names: ``agentloom.instance.kg_path(<logical name>)``.
"""

from __future__ import annotations

__version__ = "3.10.0"

from agentloom.instance import KG_DIR, REPO_ROOT  # noqa: E402
DOCS_DIR = REPO_ROOT / "docs"
CLINERULES_DIR = REPO_ROOT / ".clinerules"

__all__ = ["REPO_ROOT", "KG_DIR", "DOCS_DIR", "CLINERULES_DIR", "__version__"]
