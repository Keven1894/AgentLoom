"""How to cite the AgentLoom ecosystem: the software an instance actually uses.

``agentloom cite`` and the workbench's Copy Citation button both call :func:`for_instance`, so
the two always print the same thing.

What is cited
    * AgentLoom, at the installed version.
    * agentloom-runtime, at the installed version (else the version the manifest records).
    * co-agenticOS, at the release of each installed domain pack.

Which DOI
    Each release has its own DOI on Zenodo. :data:`VERSION_DOIS` lists the ones that exist. A release
    cannot contain its own DOI (Zenodo assigns it after the release is archived), so the newest
    version is usually missing until the next release adds it. For a version not in the table the
    citation uses the concept DOI, which always resolves to the latest version, and says so in
    ``notes``. The table is checked against Zenodo by ``tests/test_cite.py`` (offline: shape and
    agreement with ``CITATION.cff``) and by the release checklist (online).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from importlib import metadata
from typing import Any, Optional

from agentloom import __version__

AUTHOR_BIBTEX = "Guan, Boyuan (Keven)"
AUTHOR_APA = "Guan, B. (Keven)."
AUTHOR_INTEXT = "Guan"
FORMATS = ("bibtex", "apa", "methods")


@dataclass(frozen=True)
class Software:
    key: str          # distribution / source name
    name: str         # short name used in sentences
    title: str        # the title on Zenodo and in CITATION.cff
    concept_doi: str  # all versions; resolves to the latest
    slug: str         # BibTeX key part


SOFTWARE: dict[str, Software] = {
    "agentloom": Software(
        "agentloom", "AgentLoom", "AgentLoom: Executable Governance Framework for Builder Agents",
        "10.5281/zenodo.17561540", "agentloom"),
    "agentloom-runtime": Software(
        "agentloom-runtime", "AgentLoom Runtime",
        "AgentLoom Runtime: Production Library for Governed Agent Memory and Retrieval",
        "10.5281/zenodo.24698894", "agentloom_runtime"),
    "co-agenticOS": Software(
        "co-agenticOS", "co-agenticOS", "co-agenticOS: The Culture of AI-Involved Software Engineering",
        "10.5281/zenodo.24815413", "co_agenticos"),
}

#: component -> version -> (version DOI, year). From Zenodo; never lists a withdrawn release
#: (see WITHDRAWN). ``scripts/verify_cite_table.py`` compares it with Zenodo.
VERSION_DOIS: dict[str, dict[str, tuple[str, str]]] = {
    "agentloom": {
        "3.0.0": ("10.5281/zenodo.20650518", "2026"),
        "3.1.0": ("10.5281/zenodo.24698059", "2026"),
        "3.2.0": ("10.5281/zenodo.24733478", "2026"),
        "3.3.0": ("10.5281/zenodo.24743155", "2026"),
        "3.4.0": ("10.5281/zenodo.24798221", "2026"),
        "3.5.0": ("10.5281/zenodo.24815410", "2026"),
        "3.5.1": ("10.5281/zenodo.24817611", "2026"),
        "3.5.2": ("10.5281/zenodo.24843716", "2026"),
        "3.5.3": ("10.5281/zenodo.24847422", "2026"),
        "3.6.0": ("10.5281/zenodo.24848494", "2026"),
        "3.7.0": ("10.5281/zenodo.24853417", "2026"),
        "3.8.0": ("10.5281/zenodo.24888858", "2026"),
        "3.9.0": ("10.5281/zenodo.24920775", "2026"),
        "3.9.1": ("10.5281/zenodo.25116604", "2026"),
        "3.10.0": ("10.5281/zenodo.25464863", "2026"),
        "3.11.0": ("10.5281/zenodo.25651766", "2026"),
        "3.11.1": ("10.5281/zenodo.25677801", "2026"),
    },
    "agentloom-runtime": {
        "0.2.0": ("10.5281/zenodo.24698895", "2026"),
        "0.3.0": ("10.5281/zenodo.24733280", "2026"),
        "0.4.0": ("10.5281/zenodo.24742521", "2026"),
        "0.5.0": ("10.5281/zenodo.24769070", "2026"),
        "0.6.0": ("10.5281/zenodo.24794205", "2026"),
        "0.6.2": ("10.5281/zenodo.24842195", "2026"),
        "0.7.0": ("10.5281/zenodo.24846565", "2026"),
        "0.7.1": ("10.5281/zenodo.24846592", "2026"),
        "0.8.0": ("10.5281/zenodo.24918805", "2026"),
        "0.8.1": ("10.5281/zenodo.25114691", "2026"),
        "0.9.0": ("10.5281/zenodo.25187526", "2026"),
        "0.10.0": ("10.5281/zenodo.25224727", "2026"),
        "0.10.1": ("10.5281/zenodo.25365138", "2026"),
        "0.11.0": ("10.5281/zenodo.25622692", "2026"),
        "0.11.1": ("10.5281/zenodo.25627297", "2026"),
        "0.12.0": ("10.5281/zenodo.25651644", "2026"),
    },
    "co-agenticOS": {
        "1.2.0": ("10.5281/zenodo.24815414", "2026"),
        "1.3.0": ("10.5281/zenodo.25677420", "2026"),
        "1.4.0": ("10.5281/zenodo.25678943", "2026"),
    },
}

#: Releases that exist on Zenodo but were withdrawn; they are left out of the table on purpose
#: (agentloom-runtime v0.6.1 was tagged on unmerged code and replaced by v0.6.2).
WITHDRAWN: dict[str, frozenset[str]] = {"agentloom-runtime": frozenset({"0.6.1"})}

#: The year to print for a version that has no entry (the concept record's current year).
FALLBACK_YEAR = "2026"


@dataclass(frozen=True)
class Citation:
    software: Software
    version: str
    year: str
    doi: str
    exact: bool                     # True when ``doi`` is this version's own DOI
    packs: tuple[str, ...] = ()     # co-agenticOS only: the installed packs from this release

    @property
    def url(self) -> str:
        return f"https://doi.org/{self.doi}"

    @property
    def intext(self) -> str:
        return f"{AUTHOR_INTEXT}, {self.year}; {self.url}"


def _norm(version: str) -> str:
    return version.strip().lstrip("vV")


def _installed(dist: str) -> Optional[str]:
    try:
        return metadata.version(dist)
    except metadata.PackageNotFoundError:
        return None


def citation_for(key: str, version: str, packs: tuple[str, ...] = ()) -> Citation:
    software, version = SOFTWARE[key], _norm(version)
    known = VERSION_DOIS.get(key, {}).get(version)
    if known:
        return Citation(software, version, known[1], known[0], True, packs)
    return Citation(software, version, FALLBACK_YEAR, software.concept_doi, False, packs)


def collect(manifest: Optional[dict[str, Any]], *, agentloom_version: str,
            runtime_version: Optional[str]) -> list[Citation]:
    """The citations for one instance: AgentLoom, the runtime if present, co-agenticOS per release."""
    manifest = manifest or {}
    out = [citation_for("agentloom", agentloom_version)]
    runtime = runtime_version or (manifest.get("framework") or {}).get("agentloom_runtime")
    if runtime:
        out.append(citation_for("agentloom-runtime", runtime))
    by_release: dict[str, list[str]] = {}
    for pack in manifest.get("packs") or []:
        if pack.get("source") == "co-agenticOS" and pack.get("version"):
            by_release.setdefault(_norm(pack["version"]), []).append(str(pack.get("id", "")))
    for version in sorted(by_release):
        out.append(citation_for("co-agenticOS", version, tuple(p for p in by_release[version] if p)))
    return out


def for_instance(manifest: Optional[dict[str, Any]]) -> list[Citation]:
    """:func:`collect` with this machine's installed versions."""
    return collect(manifest, agentloom_version=__version__, runtime_version=_installed("agentloom-runtime"))


# --- rendering ----------------------------------------------------------------------------

def _bibtex_key(c: Citation) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", f"guan_{c.software.slug}_{c.version}").strip("_")


def bibtex(citations: list[Citation]) -> str:
    entries = []
    for c in citations:
        fields = [
            ("author", AUTHOR_BIBTEX),
            ("title", "{" + c.software.title + "}"),
            ("year", c.year),
            ("version", c.version),
            ("publisher", "Zenodo"),
            ("doi", c.doi),
            ("url", c.url),
        ]
        if not c.exact:
            fields.append(("note", f"No DOI is recorded yet for version {c.version}; this is the concept DOI, "
                                   "which resolves to the latest version"))
        body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields)
        entries.append(f"@software{{{_bibtex_key(c)},\n{body}\n}}")
    return "\n\n".join(entries)


def apa(citations: list[Citation]) -> str:
    return "\n\n".join(
        f"{AUTHOR_APA} ({c.year}). {c.software.title} (Version {c.version}) [Computer software]. Zenodo. {c.url}"
        for c in citations)


def _join(parts: list[str]) -> str:
    if len(parts) <= 2:
        return " and ".join(parts)
    return ", ".join(parts[:-1]) + ", and " + parts[-1]


def methods(citations: list[Citation]) -> str:
    """One sentence for a Methods section."""
    parts = []
    for c in citations:
        what = f"{c.software.name} v{c.version} ({c.intext})"
        if c.software.key == "agentloom":
            parts.append(f"{what} for governed agent workflows")
        elif c.software.key == "agentloom-runtime":
            parts.append(f"{what} for session memory")
        else:
            packs = f"the co-agenticOS {_join(list(c.packs))} domain pack{'s' if len(c.packs) > 1 else ''}" \
                if c.packs else "co-agenticOS"
            parts.append(f"{packs} v{c.version} ({c.intext}) for domain governance")
    return f"This work used {_join(parts)}."


def notes(citations: list[Citation]) -> list[str]:
    """What the reader should know about the result (printed apart from it, so it can be pasted as is)."""
    return [
        f"No DOI is recorded yet for {c.software.name} {c.version}, so the concept DOI "
        f"({c.software.concept_doi}) is used. It resolves to the latest version; once this version is "
        "archived on Zenodo, cite its own DOI."
        for c in citations if not c.exact
    ]


def render(citations: list[Citation], fmt: str) -> str:
    if fmt not in FORMATS:
        raise ValueError(f"unknown citation format {fmt!r}; choose from {', '.join(FORMATS)}")
    return {"bibtex": bibtex, "apa": apa, "methods": methods}[fmt](citations)


def as_dict(citations: list[Citation]) -> dict[str, Any]:
    """Everything the workbench shows: each format, the components and the notes."""
    return {
        "formats": {fmt: render(citations, fmt) for fmt in FORMATS},
        "components": [{"name": c.software.name, "version": c.version, "doi": c.doi,
                        "exact": c.exact} for c in citations],
        "notes": notes(citations),
    }
