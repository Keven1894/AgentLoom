"""``.agentloom/exchange.json``: what may go up, under which rules. The instance's own file.

    {
      "schema_version": 1,
      "allowed_classes": ["biz", "instance"],
      "never": ["docs/dossiers/*"],
      "private_terms": ".agentloom/private-terms.txt",
      "red_lines": ".agentloom/red-lines.md",
      "language": "en",
      "pull_checks": [["{python}", "-m", "pytest", "-q", "tests"]],
      "bundles": {
        "team-messaging": {"class": "instance", "pack": "general",
                           "nodes": ["skill:domain:team-messaging", "behavior:domain:complete-message-check"],
                           "replace": {"scripts/team_msg.py": "agentloom-team"}}
      }
    }
"""

from __future__ import annotations

import fnmatch
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

CONFIG_PATH = ".agentloom/exchange.json"
MEMORY_DIR = ".agentloom/exchange"
UPSTREAM_REPO = "Keven1894/co-agenticOS"
NODE_ID = re.compile(r"^(skill|knowledge|behavior):domain:([a-z0-9]+(?:-[a-z0-9]+)*)$")
_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class ExchangeError(ValueError):
    """The exchange cannot start or go on; the message says what to do."""


@dataclass(frozen=True)
class Bundle:
    name: str
    pack: str
    item_class: str
    nodes: tuple[str, ...]
    replace: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ExchangeConfig:
    allowed_classes: tuple[str, ...] = ()
    never: tuple[str, ...] = ()
    private_terms: str = ""
    red_lines: str = ""
    language: str = "en"
    pull_checks: tuple[tuple[str, ...], ...] = ()
    upstream: str = UPSTREAM_REPO
    bundles: Mapping[str, Bundle] = field(default_factory=dict)

    def bundle(self, name: str) -> Bundle:
        if name not in self.bundles:
            raise ExchangeError(f"no bundle {name!r} in {CONFIG_PATH} (there: {', '.join(self.bundles) or 'none'})")
        bundle = self.bundles[name]
        if bundle.item_class not in self.allowed_classes:
            raise ExchangeError(f"{name} is of the class {bundle.item_class!r}; only {', '.join(self.allowed_classes) or 'none'} "
                                "may leave this instance")
        return bundle

    def refuse_path(self, path: str) -> None:
        for pattern in self.never:
            if fnmatch.fnmatch(path, pattern):
                raise ExchangeError(f"{path} never leaves this instance ({CONFIG_PATH}: never {pattern})")


def parse(data: Mapping[str, Any]) -> ExchangeConfig:
    if data.get("schema_version") != 1:
        raise ExchangeError(f"{CONFIG_PATH}: schema_version must be 1")
    known = {"schema_version", "allowed_classes", "never", "private_terms", "red_lines", "language", "pull_checks",
             "upstream", "bundles"}
    unknown = sorted(k for k in data if k not in known and not k.startswith("_"))
    if unknown:
        raise ExchangeError(f"{CONFIG_PATH}: unknown {', '.join(unknown)}")
    if data.get("language", "en") not in ("en", "zh"):
        raise ExchangeError(f"{CONFIG_PATH}: language (of the summaries) must be en or zh")
    bundles = {}
    for name, raw in (data.get("bundles") or {}).items():
        nodes = tuple(raw.get("nodes") or ())
        bad = [n for n in nodes if not NODE_ID.match(n)]
        if not _NAME.match(name) or not _NAME.match(raw.get("pack") or "") or not raw.get("class") or not nodes or bad:
            raise ExchangeError(f"{CONFIG_PATH}: bundle {name} needs class, pack and nodes such as skill:domain:my-skill"
                                + (f" (not {', '.join(bad)})" if bad else ""))
        bundles[name] = Bundle(name, raw["pack"], raw["class"], nodes, dict(raw.get("replace") or {}))
    return ExchangeConfig(tuple(data.get("allowed_classes") or ()), tuple(data.get("never") or ()),
                          data.get("private_terms") or "", data.get("red_lines") or "", data.get("language", "en"),
                          tuple(tuple(c) for c in data.get("pull_checks") or ()), data.get("upstream") or UPSTREAM_REPO,
                          bundles)


def load(root: Path) -> ExchangeConfig:
    path = root / CONFIG_PATH
    if not path.is_file():
        return ExchangeConfig()
    try:
        return parse(json.loads(path.read_text(encoding="utf-8")))
    except json.JSONDecodeError as exc:
        raise ExchangeError(f"{CONFIG_PATH} is not valid JSON: {exc}") from None
