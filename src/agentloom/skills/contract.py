"""The skill file contract: Agent Skills frontmatter on a Markdown procedure."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.S)
KEBAB_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
TITLE_PREFIX_RE = re.compile(r"^(?:skill\s*[:\-]\s*)", re.I)

REQUIRED_FRONTMATTER = ("name", "description")
REQUIRED_METADATA = ("id", "category", "status", "audience")
MAX_NAME = 64           # Agent Skills specification
MAX_DESCRIPTION = 1024  # Agent Skills specification


def split_frontmatter(text: str) -> tuple[dict | None, str]:
    """Return (frontmatter dict or None, body without the frontmatter block)."""
    m = FRONTMATTER_RE.match(text)
    if not m:
        return None, text
    try:
        data = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        return None, text
    if not isinstance(data, dict):
        return None, text
    return data, text[m.end():]


def dump_frontmatter(fm: dict) -> str:
    body = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True, width=1000,
                          default_flow_style=False).rstrip("\n")
    return f"---\n{body}\n---\n"


@dataclass
class SkillFile:
    path: str                 # repository-relative, POSIX separators
    frontmatter: dict | None
    body: str

    @property
    def name(self) -> str | None:
        v = (self.frontmatter or {}).get("name")
        return str(v) if v is not None else None

    @property
    def description(self) -> str | None:
        v = (self.frontmatter or {}).get("description")
        return str(v).strip() if v is not None else None

    @property
    def meta(self) -> dict:
        m = (self.frontmatter or {}).get("metadata") or {}
        return m if isinstance(m, dict) else {}

    @property
    def id(self) -> str | None:
        v = self.meta.get("id")
        return str(v) if v is not None else None

    @property
    def folder(self) -> str:
        return Path(self.path).parent.name

    @property
    def host_activation(self) -> bool:
        return str(self.meta.get("host_activation", "")).lower() in ("true", "1", "yes")

    @property
    def title(self) -> str:
        for line in self.body.splitlines():
            if line.startswith("# "):
                return TITLE_PREFIX_RE.sub("", line[2:].strip())
        return Path(self.path).stem

    def contract_errors(self, allowed_status, allowed_audience) -> list[str]:
        """Problems with this file's own frontmatter (S1, S2 in the validator)."""
        fm = self.frontmatter
        if fm is None:
            return ["no YAML frontmatter"]
        errs = [f"frontmatter missing '{k}'" for k in REQUIRED_FRONTMATTER if not fm.get(k)]
        errs += [f"frontmatter missing 'metadata.{k}'" for k in REQUIRED_METADATA if not self.meta.get(k)]
        if self.name:
            if not KEBAB_RE.match(self.name):
                errs.append(f"name {self.name!r} is not kebab-case")
            if len(self.name) > MAX_NAME:
                errs.append(f"name longer than {MAX_NAME} characters")
        if self.description and len(self.description) > MAX_DESCRIPTION:
            errs.append(f"description longer than {MAX_DESCRIPTION} characters")
        status = self.meta.get("status")
        if status and status not in allowed_status:
            errs.append(f"metadata.status {status!r} not in {sorted(allowed_status)}")
        audience = self.meta.get("audience")
        if audience and audience not in allowed_audience:
            errs.append(f"metadata.audience {audience!r} not in {sorted(allowed_audience)}")
        return errs


def read_skill_file(path: Path, root: Path) -> SkillFile:
    text = path.read_text(encoding="utf-8")
    fm, body = split_frontmatter(text)
    return SkillFile(path=path.relative_to(root).as_posix(), frontmatter=fm, body=body)
