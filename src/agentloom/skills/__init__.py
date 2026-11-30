"""Skill contract as code.

A *skill* is a procedure an agent follows, written as one Markdown file with
Agent Skills frontmatter. Executable code is a *capability* a skill may call.
The file is the source; graph nodes and host pointer files are generated from
it and checked for drift.

    agentloom-skills validate          # exit 1 on any invariant violation
    agentloom-skills sync --check      # exit 1 if nodes or pointers are stale
    agentloom-skills sync              # write node contract fields and pointers

Paths and conventions come from ``.agentloom/skills.json`` (all keys optional);
see :mod:`agentloom.skills.config`.
"""

from agentloom.skills.config import SkillsConfig
from agentloom.skills.contract import SkillFile, read_skill_file
from agentloom.skills.registry import Registry

__all__ = ["SkillsConfig", "SkillFile", "read_skill_file", "Registry"]
