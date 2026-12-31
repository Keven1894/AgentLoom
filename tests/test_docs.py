"""What the documentation says about versions and pages, checked against the code."""

from __future__ import annotations

import re
from pathlib import Path

import agentloom

ROOT = Path(__file__).resolve().parent.parent
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs" / "manual").glob("*.md")), *sorted((ROOT / "docs" / "guides").glob("*.md"))]


#: Kept for the record from before the manual; not maintained and not in the menu.
OLD = {"getting-started.md", "agentic-collaboration-guide.md", "cursor-quickstart-for-contributors.md"}


def _pinned_runtime() -> str:
    return re.search(r"agentloom-runtime @ \S+/tags/v([\d.]+)\.tar\.gz", (ROOT / "pyproject.toml").read_text(encoding="utf-8")).group(1)


def test_install_commands_name_the_current_releases():
    wrong = []
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        for repo, version in re.findall(r"Keven1894/(AgentLoom|agentloom-runtime)/archive/refs/tags/v([\d.]+)\.tar\.gz", text):
            if version != (agentloom.__version__ if repo == "AgentLoom" else _pinned_runtime()):
                wrong.append(f"{page.relative_to(ROOT)}: {repo} v{version}")
    assert wrong == []
    server = (ROOT / "docs/manual/09-run-a-team-server.md").read_text(encoding="utf-8")
    assert re.search(r"^V=([\d.]+)$", server, re.M).group(1) == _pinned_runtime()


def test_every_manual_page_and_guide_is_in_the_menu():
    menu = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    missing = [p.relative_to(ROOT / "docs").as_posix() for p in PAGES[1:]
               if p.relative_to(ROOT / "docs").as_posix() not in menu and p.name not in OLD]
    assert missing == []


def test_links_between_pages_have_a_target():
    broken = []
    for page in (p for p in PAGES if p.name not in OLD):
        text = re.sub(r"```.*?```|`[^`\n]*`", "", page.read_text(encoding="utf-8"), flags=re.S)  # examples are not links
        for target in re.findall(r"\]\((?!https?:|mailto:|#)([^)\s#]+)", text):
            if not (page.parent / target).exists():
                broken.append(f"{page.relative_to(ROOT)} -> {target}")
    assert broken == []
