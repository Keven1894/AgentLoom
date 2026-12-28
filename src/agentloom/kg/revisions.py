"""Deterministic, governed knowledge-graph revision proposals (E1 / E2).

Builds and verifies minimal controlled-field revisions for existing KG nodes from
authorized Git source repositories without calling external models, contacting the
network, executing source scripts, or modifying canonical graphs during preview.

Key invariants:
- Read-only extraction from a verified Git ref (``git show <trusted_ref>:<path>``)
  restricted to explicitly declared ``allowed_paths`` and ``allowed_fields``.
- Forbidden/privileged fields (``id``, ``share``, ``visibility``, ``permissions``,
  ``allowed_paths``, ``enforcement``) cannot be mutated by automated revisions.
- Deterministic, device-independent ``evidence_fingerprint`` guarantees at most one
  active candidate per authorized evidence payload across devices.
- Rejected fingerprints are recorded in ``<kg_dir>/proposals/revision_ledger.json``
  so repeated notifications or unrelated commits do not re-alert, while genuinely
  new evidence still produces a fresh candidate.
- Pre-acceptance verification checks target ``baseline_hash``, live source evidence
  blobs/values, cross-source field conflicts (never last-writer-wins), referenced
  document existence, and full graph validators — rolling back canonical KG files
  byte-for-byte on any failure.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

from agentloom.instance import kg_dir_for, kg_files_for, load_manifest

PROPOSAL_KIND_REVISION = "revision"
LEDGER_FILENAME = "revision_ledger.json"
VALID_FORMATS = frozenset({"json", "toml", "frontmatter", "key_value"})
FORBIDDEN_FIELD_SEGMENTS = frozenset({
    "id",
    "share",
    "shared",
    "visibility",
    "permissions",
    "allowed_paths",
    "outbound",
    "enforcement",
})
_UNSET = object()


class RevisionError(Exception):
    """Typed failure during revision extraction, staging, review, or acceptance."""

    def __init__(self, code: str, message: str, details: Optional[dict[str, Any]] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


@dataclass(frozen=True)
class FieldRule:
    """Pure-data rule mapping one field inside an allowed source file to a KG node field."""

    source_path: str
    format: str  # json | toml | frontmatter | key_value
    source_key: str
    target_field: str


@dataclass(frozen=True)
class SourceBinding:
    """Authorized source-to-target revision scope for a single KG node."""

    source_id: str
    repo_path: Path
    trusted_ref: str
    allowed_paths: tuple[str, ...]
    target_node_id: str
    domain: str
    allowed_fields: tuple[str, ...]
    extractors: tuple[FieldRule, ...]
    policy_version: str = "1"

    def validate(self) -> None:
        if not self.source_id.strip():
            raise RevisionError("invalid_binding", "source_id must not be empty")
        if not self.trusted_ref.strip():
            raise RevisionError("invalid_binding", "trusted_ref must not be empty")
        if not self.target_node_id.strip():
            raise RevisionError("invalid_binding", "target_node_id must not be empty")
        if not self.allowed_paths:
            raise RevisionError("invalid_binding", "allowed_paths must not be empty")
        if not self.allowed_fields:
            raise RevisionError("invalid_binding", "allowed_fields must not be empty")
        if not self.extractors:
            raise RevisionError("invalid_binding", "extractors must not be empty")

        norm_allowed_paths = set()
        for rel in self.allowed_paths:
            _validate_rel_path(rel)
            norm_allowed_paths.add(rel)

        norm_allowed_fields = set()
        for fld in self.allowed_fields:
            _validate_target_field(fld)
            norm_allowed_fields.add(fld)

        for rule in self.extractors:
            if rule.format not in VALID_FORMATS:
                raise RevisionError("invalid_binding", f"unsupported extractor format: {rule.format!r}")
            if rule.source_path not in norm_allowed_paths:
                raise RevisionError(
                    "path_not_allowed",
                    f"extractor source_path {rule.source_path!r} is outside allowed_paths",
                )
            if rule.target_field not in norm_allowed_fields:
                raise RevisionError(
                    "field_not_allowed",
                    f"extractor target_field {rule.target_field!r} is outside allowed_fields",
                )
            if not rule.source_key.strip():
                raise RevisionError("invalid_binding", "extractor source_key must not be empty")


@dataclass(frozen=True)
class EvidenceItem:
    source_id: str
    trusted_ref: str
    source_commit: str
    source_path: str
    source_blob_sha256: str
    source_key: str
    target_field: str
    extracted_value: Any


@dataclass(frozen=True)
class FieldDiff:
    field: str
    old_value: Any
    new_value: Any


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def node_baseline_hash(node: dict[str, Any]) -> str:
    """Deterministic SHA-256 of a canonical KG node payload."""
    return _sha256_bytes(_canonical_json(node).encode("utf-8"))


def _validate_rel_path(rel: str) -> None:
    if not rel or rel.startswith("/") or rel.startswith("\\"):
        raise RevisionError("path_not_allowed", f"path must be relative: {rel!r}")
    parts = Path(rel).parts
    if not parts or any(p in ("..", "") for p in parts):
        raise RevisionError("path_not_allowed", f"path traversal is not allowed: {rel!r}")


def _validate_target_field(field_path: str) -> None:
    if not field_path or not field_path.strip():
        raise RevisionError("field_not_allowed", "target field must not be empty")
    segments = [s.strip() for s in field_path.split(".")]
    if any(not s for s in segments):
        raise RevisionError("field_not_allowed", f"malformed target field path: {field_path!r}")
    for seg in segments:
        if seg.lower() in FORBIDDEN_FIELD_SEGMENTS:
            raise RevisionError(
                "forbidden_field",
                f"controlled revisions cannot modify privileged or identity field {field_path!r}",
            )


def _get_dotted(mapping: Any, dotted: str) -> Any:
    cur = mapping
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return _UNSET
        cur = cur[part]
    return cur


def _set_dotted(mapping: dict[str, Any], dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    cur = mapping
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[part] = nxt
        cur = nxt
    cur[parts[-1]] = value


def _git_readonly(repo_path: Path, args: Sequence[str]) -> bytes:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(repo_path),
            capture_output=True,
            timeout=15,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"},
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RevisionError("source_unreadable", f"git read failed for {repo_path}: {exc}") from exc
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RevisionError("source_unreadable", f"git {' '.join(args)} failed: {err}")
    return proc.stdout


def _resolve_trusted_commit(repo_path: Path, trusted_ref: str) -> str:
    sha = _git_readonly(repo_path, ["rev-parse", "--verify", f"{trusted_ref}^{{commit}}"]).decode("utf-8").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise RevisionError("source_unreadable", f"unexpected commit hash for {trusted_ref!r}: {sha!r}")
    return sha


def _read_trusted_blob(repo_path: Path, commit_sha: str, rel_path: str) -> bytes:
    _validate_rel_path(rel_path)
    return _git_readonly(repo_path, ["show", f"{commit_sha}:{rel_path}"])


def _parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise RevisionError("extract_failed", "missing YAML-style frontmatter delimiter")
    out: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        if ":" in line:
            k, _, v = line.partition(":")
            out[k.strip()] = v.strip().strip('"').strip("'")
    raise RevisionError("extract_failed", "unterminated frontmatter block")


def _parse_key_value(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if ":" in s:
            k, _, v = s.partition(":")
            out[k.strip()] = v.strip().strip('"').strip("'")
        elif "=" in s:
            k, _, v = s.partition("=")
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def extract_field_value(raw_bytes: bytes, fmt: str, source_key: str) -> Any:
    """Deterministically extract a value from allowed file bytes (no code execution)."""
    text = raw_bytes.decode("utf-8")
    if fmt == "json":
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise RevisionError("extract_failed", f"invalid JSON: {exc}") from exc
        val = _get_dotted(data, source_key)
    elif fmt == "toml":
        try:
            data = tomllib.loads(text)
        except ValueError as exc:
            raise RevisionError("extract_failed", f"invalid TOML: {exc}") from exc
        val = _get_dotted(data, source_key)
    elif fmt == "frontmatter":
        data = _parse_frontmatter(text)
        val = data.get(source_key, _UNSET)
    elif fmt == "key_value":
        data = _parse_key_value(text)
        val = data.get(source_key, _UNSET)
    else:
        raise RevisionError("extract_failed", f"unsupported format: {fmt!r}")

    if val is _UNSET:
        raise RevisionError("extract_failed", f"key {source_key!r} not found")
    return val


def target_graph_for_node_id(instance_root: Path, node_id: str) -> tuple[Path, str]:
    """Resolve ``(target_file, array_key)`` for ``<type>:<role>:<slug>`` under ``instance_root``."""
    parts = (node_id or "").split(":")
    if len(parts) < 3:
        raise RevisionError("invalid_target_id", f"node id {node_id!r} not in <type>:<role>:<slug> form")
    ntype, role = parts[0], parts[1]
    if role not in ("builder", "domain"):
        raise RevisionError("invalid_target_id", f"unknown role {role!r}")
    kinds = {
        "knowledge": ("knowledge", "nodes"),
        "skill": ("skills", "skills"),
        "behavior": ("behaviors", "behaviors"),
    }
    if ntype not in kinds:
        raise RevisionError("invalid_target_id", f"unknown node type {ntype!r}")
    kind, array_key = kinds[ntype]
    manifest = load_manifest(instance_root)
    kg_dir = kg_dir_for(instance_root, manifest)
    files = kg_files_for(manifest)
    fname = files.get(f"{role}-{kind}")
    if not fname:
        raise RevisionError("missing_graph", f"instance has no {role}-{kind} graph")
    return kg_dir / fname, array_key


def proposals_dir_for(instance_root: Path) -> Path:
    manifest = load_manifest(instance_root)
    return kg_dir_for(instance_root, manifest) / "proposals"


def load_target_node(instance_root: Path, node_id: str) -> tuple[Path, str, dict[str, Any]]:
    """Load the existing target KG node. Raises ``RevisionError`` if missing."""
    target_file, array_key = target_graph_for_node_id(instance_root, node_id)
    if not target_file.is_file():
        raise RevisionError("missing_graph", f"target graph not found: {target_file}")
    kg = json.loads(target_file.read_text(encoding="utf-8"))
    for item in kg.get(array_key) or []:
        if item.get("id") == node_id:
            return target_file, array_key, item
    raise RevisionError("target_not_found", f"target node {node_id!r} does not exist in {target_file.name}")


def compute_evidence_fingerprint(
    *,
    source_id: str,
    trusted_ref: str,
    target_node_id: str,
    policy_version: str,
    diffs: Sequence[dict[str, Any]],
    evidence: Sequence[dict[str, Any]],
) -> str:
    """Device-independent, commit-independent fingerprint over controlled evidence & diff."""
    normalized_evidence = sorted(
        (
            {
                "source_path": e["source_path"],
                "source_blob_sha256": e["source_blob_sha256"],
                "source_key": e["source_key"],
                "target_field": e["target_field"],
                "extracted_value": e["extracted_value"],
            }
            for e in evidence
        ),
        key=lambda x: (x["source_path"], x["source_key"], x["target_field"]),
    )
    normalized_diffs = sorted(diffs, key=lambda d: d["field"])
    material = {
        "source_id": source_id,
        "trusted_ref": trusted_ref,
        "target_node_id": target_node_id,
        "policy_version": policy_version,
        "diffs": normalized_diffs,
        "evidence": normalized_evidence,
    }
    return _sha256_bytes(_canonical_json(material).encode("utf-8"))


def preview_revision(instance_root: Path, binding: SourceBinding) -> dict[str, Any]:
    """Read-only offline preview of a controlled-field revision (zero writes, zero LLM)."""
    binding.validate()
    target_file, array_key, target_node = load_target_node(instance_root, binding.target_node_id)
    commit_sha = _resolve_trusted_commit(binding.repo_path, binding.trusted_ref)
    baseline = node_baseline_hash(target_node)

    blob_cache: dict[str, bytes] = {}
    evidence_items: list[dict[str, Any]] = []
    diffs: list[dict[str, Any]] = []

    for rule in binding.extractors:
        if rule.source_path not in blob_cache:
            blob_cache[rule.source_path] = _read_trusted_blob(binding.repo_path, commit_sha, rule.source_path)
        raw = blob_cache[rule.source_path]
        val = extract_field_value(raw, rule.format, rule.source_key)
        ev = EvidenceItem(
            source_id=binding.source_id,
            trusted_ref=binding.trusted_ref,
            source_commit=commit_sha,
            source_path=rule.source_path,
            source_blob_sha256=_sha256_bytes(raw),
            source_key=rule.source_key,
            target_field=rule.target_field,
            extracted_value=val,
        )
        evidence_items.append(asdict(ev))

        old_val = _get_dotted(target_node, rule.target_field)
        old_plain = None if old_val is _UNSET else old_val
        if old_plain != val:
            diffs.append(asdict(FieldDiff(field=rule.target_field, old_value=old_plain, new_value=val)))

    if not diffs:
        return {
            "status": "no_change",
            "target_node_id": binding.target_node_id,
            "target_graph": target_file.name,
            "array_key": array_key,
            "domain": binding.domain,
            "source_id": binding.source_id,
            "trusted_ref": binding.trusted_ref,
            "source_commit": commit_sha,
            "baseline_hash": baseline,
            "evidence": evidence_items,
            "diffs": [],
            "candidate": None,
        }

    fingerprint = compute_evidence_fingerprint(
        source_id=binding.source_id,
        trusted_ref=binding.trusted_ref,
        target_node_id=binding.target_node_id,
        policy_version=binding.policy_version,
        diffs=diffs,
        evidence=evidence_items,
    )
    candidate = {
        "proposal_kind": PROPOSAL_KIND_REVISION,
        "id": binding.target_node_id,
        "type": PROPOSAL_KIND_REVISION,
        "target_node_id": binding.target_node_id,
        "domain": binding.domain,
        "source_id": binding.source_id,
        "trusted_ref": binding.trusted_ref,
        "source_commit": commit_sha,
        "policy_version": binding.policy_version,
        "baseline_hash": baseline,
        "evidence_fingerprint": fingerprint,
        "allowed_fields": list(binding.allowed_fields),
        "diffs": diffs,
        "evidence": evidence_items,
    }
    return {
        "status": "change_detected",
        "target_node_id": binding.target_node_id,
        "target_graph": target_file.name,
        "array_key": array_key,
        "domain": binding.domain,
        "source_id": binding.source_id,
        "trusted_ref": binding.trusted_ref,
        "source_commit": commit_sha,
        "baseline_hash": baseline,
        "evidence_fingerprint": fingerprint,
        "evidence": evidence_items,
        "diffs": diffs,
        "candidate": candidate,
    }


def _ledger_path(instance_root: Path) -> Path:
    return proposals_dir_for(instance_root) / LEDGER_FILENAME


def _load_ledger(instance_root: Path) -> dict[str, Any]:
    path = _ledger_path(instance_root)
    if not path.is_file():
        return {"rejected": {}, "accepted": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("rejected", {})
    data.setdefault("accepted", {})
    return data


def _save_ledger(instance_root: Path, ledger: dict[str, Any]) -> None:
    path = _ledger_path(instance_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ledger, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def list_pending_revisions(instance_root: Path) -> list[tuple[Path, dict[str, Any]]]:
    """Return ``(path, payload)`` for every pending revision JSON in ``proposals/``."""
    folder = proposals_dir_for(instance_root)
    if not folder.is_dir():
        return []
    out: list[tuple[Path, dict[str, Any]]] = []
    for jf in sorted(folder.glob("*.json")):
        if jf.name == LEDGER_FILENAME:
            continue
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("proposal_kind") == PROPOSAL_KIND_REVISION:
            out.append((jf, data))
    return out


def find_cross_source_conflicts(
    instance_root: Path,
    candidate: dict[str, Any],
    *,
    exclude_filename: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Detect conflicting controlled-field diffs from other pending sources targeting the same node."""
    target_id = candidate["target_node_id"]
    my_diffs = {d["field"]: d["new_value"] for d in candidate.get("diffs") or []}
    conflicts: list[dict[str, Any]] = []
    for path, other in list_pending_revisions(instance_root):
        if exclude_filename and path.name == exclude_filename:
            continue
        if other.get("target_node_id") != target_id:
            continue
        if other.get("evidence_fingerprint") == candidate.get("evidence_fingerprint"):
            continue
        for od in other.get("diffs") or []:
            fld = od["field"]
            if fld in my_diffs and my_diffs[fld] != od["new_value"]:
                conflicts.append({
                    "field": fld,
                    "this_source": candidate.get("source_id"),
                    "this_value": my_diffs[fld],
                    "other_proposal": path.name,
                    "other_source": other.get("source_id"),
                    "other_value": od["new_value"],
                    "other_fingerprint": other.get("evidence_fingerprint"),
                })
    return conflicts


def _revision_slug(candidate: dict[str, Any]) -> str:
    raw = f"rev-{candidate['target_node_id'].split(':')[-1]}-{candidate['source_id']}-{candidate['evidence_fingerprint'][:8]}"
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", raw).strip("-").lower()


def _build_revision_log(candidate: dict[str, Any], author: str, reviewer_notes: str, conflicts: list[dict[str, Any]]) -> str:
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    conflict_section = (
        "\n".join(
            f"- Field `{c['field']}`: `{c['this_source']}` proposes `{c['this_value']!r}` "
            f"vs `{c['other_source']}` (`{c['other_proposal']}`) proposes `{c['other_value']!r}`"
            for c in conflicts
        )
        if conflicts
        else "_(none)_"
    )
    return f"""# UPDATE_LOG: Revision Proposal — {candidate['target_node_id']}

**Date**: {date_str}
**Author**: {author}
**Domain**: {candidate['domain']}
**Source**: {candidate['source_id']} @ `{candidate['source_commit'][:12]}` (`{candidate['trusted_ref']}`)
**Baseline hash**: `{candidate['baseline_hash']}`
**Evidence fingerprint**: `{candidate['evidence_fingerprint']}`

---

## Minimal controlled-field diff

```json
{json.dumps(candidate['diffs'], indent=2, ensure_ascii=False)}
```

## Source evidence

```json
{json.dumps(candidate['evidence'], indent=2, ensure_ascii=False)}
```

## Cross-source conflicts

{conflict_section}

## Reviewer notes

{reviewer_notes or '_(none)_'}
"""


def stage_revision(
    instance_root: Path,
    binding: SourceBinding,
    *,
    author: str = "revision-detector",
    reviewer_notes: str = "",
) -> dict[str, Any]:
    """Stage a revision candidate into ``<kg_dir>/proposals/`` with dedup, reject suppression, and conflict checks."""
    preview = preview_revision(instance_root, binding)
    if preview["status"] == "no_change":
        return {"status": "no_change", "proposal": None, "conflicts": []}

    candidate = preview["candidate"]
    fp = candidate["evidence_fingerprint"]

    ledger = _load_ledger(instance_root)
    if fp in ledger["rejected"]:
        return {
            "status": "suppressed_rejected",
            "proposal": None,
            "evidence_fingerprint": fp,
            "rejected_record": ledger["rejected"][fp],
            "conflicts": [],
        }

    for existing_path, existing in list_pending_revisions(instance_root):
        if existing.get("evidence_fingerprint") == fp:
            return {
                "status": "deduplicated",
                "proposal": existing_path.name,
                "evidence_fingerprint": fp,
                "verified_commit": candidate["source_commit"],
                "conflicts": find_cross_source_conflicts(instance_root, existing, exclude_filename=existing_path.name),
            }

    conflicts = find_cross_source_conflicts(instance_root, candidate)
    folder = proposals_dir_for(instance_root)
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    slug = _revision_slug(candidate)
    json_path = folder / f"{now.strftime('%Y%m%d-%H%M%S')}-{slug}.json"
    counter = 1
    while json_path.exists():
        json_path = folder / f"{now.strftime('%Y%m%d-%H%M%S')}-{slug}-{counter}.json"
        counter += 1
    log_path = folder / f"UPDATE_LOG_{now.strftime('%Y%m%d')}_proposal_{slug}.md"

    json_path.write_text(json.dumps(candidate, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    log_path.write_text(_build_revision_log(candidate, author, reviewer_notes, conflicts), encoding="utf-8")

    return {
        "status": "staged_with_conflict" if conflicts else "staged",
        "proposal": json_path.name,
        "update_log": log_path.name,
        "evidence_fingerprint": fp,
        "conflicts": conflicts,
    }


def _verify_source_evidence_live(candidate: dict[str, Any], binding: SourceBinding) -> tuple[bool, Optional[str], str]:
    """Re-verify candidate evidence against the live trusted ref.

    An unrelated commit (where allowed paths' blob hashes and extracted values
    stay identical) remains valid; a change to evidence blobs or extracted values
    invalidates the candidate.
    """
    binding.validate()
    commit_sha = _resolve_trusted_commit(binding.repo_path, binding.trusted_ref)
    rule_by_key = {(r.source_path, r.source_key, r.target_field): r for r in binding.extractors}
    blob_cache: dict[str, bytes] = {}

    for ev in candidate.get("evidence") or []:
        key = (ev["source_path"], ev["source_key"], ev["target_field"])
        rule = rule_by_key.get(key)
        if rule is None:
            return False, f"source evidence rule no longer authorized: {key}", commit_sha
        if rule.source_path not in blob_cache:
            try:
                blob_cache[rule.source_path] = _read_trusted_blob(binding.repo_path, commit_sha, rule.source_path)
            except RevisionError as exc:
                return False, f"source path unreadable at {commit_sha[:12]}: {exc.message}", commit_sha
        raw = blob_cache[rule.source_path]
        live_sha = _sha256_bytes(raw)
        if live_sha != ev["source_blob_sha256"]:
            return False, f"source blob changed for {rule.source_path}", commit_sha
        live_val = extract_field_value(raw, rule.format, rule.source_key)
        if live_val != ev["extracted_value"]:
            return False, f"extracted value changed for {rule.source_key}", commit_sha
    return True, None, commit_sha


def _check_referenced_doc(instance_root: Path, node: dict[str, Any]) -> Optional[str]:
    """If the target node references a document path, verify it exists inside instance_root."""
    doc_rel = None
    if isinstance(node.get("data"), dict) and node["data"].get("path"):
        doc_rel = node["data"]["path"]
    elif node.get("path"):
        doc_rel = node["path"]
    if not doc_rel or not isinstance(doc_rel, str):
        return None
    root_resolved = instance_root.resolve()
    try:
        candidate = (root_resolved / doc_rel).resolve()
        candidate.relative_to(root_resolved)
    except ValueError:
        return f"referenced document path escapes instance root: {doc_rel!r}"
    if not candidate.is_file():
        return f"referenced document does not exist: {doc_rel!r}"
    return None


def review_revision(
    instance_root: Path,
    proposal_name: str,
    *,
    bindings: Optional[dict[str, SourceBinding]] = None,
    verify_referenced_docs: bool = True,
) -> dict[str, Any]:
    """Read-only pre-acceptance audit of a staged revision proposal."""
    proposal_path = proposals_dir_for(instance_root) / proposal_name
    if not proposal_path.is_file():
        raise RevisionError("proposal_not_found", f"proposal not found: {proposal_name}")
    candidate = json.loads(proposal_path.read_text(encoding="utf-8"))
    if candidate.get("proposal_kind") != PROPOSAL_KIND_REVISION:
        raise RevisionError("not_a_revision", f"{proposal_name} is not a revision proposal")

    problems: list[dict[str, Any]] = []
    diffs = candidate.get("diffs") or []
    allowed_fields = set(candidate.get("allowed_fields") or [])
    for d in diffs:
        try:
            _validate_target_field(d["field"])
        except RevisionError as exc:
            problems.append({"code": exc.code, "detail": exc.message})
        if allowed_fields and d["field"] not in allowed_fields:
            problems.append({"code": "field_not_allowed", "detail": f"field {d['field']!r} not in allowed_fields"})

    target_file, array_key, target_node = load_target_node(instance_root, candidate["target_node_id"])
    current_baseline = node_baseline_hash(target_node)
    if current_baseline != candidate.get("baseline_hash"):
        problems.append({
            "code": "stale_target_baseline",
            "detail": f"target node changed (expected {candidate.get('baseline_hash')[:12]}, got {current_baseline[:12]})",
        })

    verified_commit = candidate.get("source_commit")
    if bindings is not None:
        binding = bindings.get(candidate.get("source_id", ""))
        if binding is None:
            problems.append({
                "code": "source_binding_missing",
                "detail": f"no authorized binding supplied for source_id {candidate.get('source_id')!r}",
            })
        else:
            ok, reason, verified_commit = _verify_source_evidence_live(candidate, binding)
            if not ok:
                problems.append({"code": "stale_source_evidence", "detail": reason or "source evidence changed"})

    conflicts = find_cross_source_conflicts(instance_root, candidate, exclude_filename=proposal_name)
    if conflicts:
        problems.append({
            "code": "cross_source_conflict",
            "detail": f"{len(conflicts)} conflicting controlled field(s) across pending sources",
            "conflicts": conflicts,
        })

    updated_node = copy.deepcopy(target_node)
    for d in diffs:
        _set_dotted(updated_node, d["field"], d["new_value"])

    if verify_referenced_docs:
        doc_err = _check_referenced_doc(instance_root, updated_node)
        if doc_err:
            problems.append({"code": "referenced_doc_invalid", "detail": doc_err})

    return {
        "ok": len(problems) == 0,
        "proposal": proposal_name,
        "target_node_id": candidate["target_node_id"],
        "target_graph": target_file.name,
        "array_key": array_key,
        "baseline_hash": current_baseline,
        "verified_commit": verified_commit,
        "conflicts": conflicts,
        "problems": problems,
        "candidate": candidate,
        "updated_node": updated_node,
    }


def reject_revision(
    instance_root: Path,
    proposal_name: str,
    *,
    reason: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Reject a revision proposal, recording its fingerprint so identical notifications do not re-alert."""
    folder = proposals_dir_for(instance_root)
    proposal_path = folder / proposal_name
    if not proposal_path.is_file():
        raise RevisionError("proposal_not_found", f"proposal not found: {proposal_name}")
    candidate = json.loads(proposal_path.read_text(encoding="utf-8"))
    if candidate.get("proposal_kind") != PROPOSAL_KIND_REVISION:
        raise RevisionError("not_a_revision", f"{proposal_name} is not a revision proposal")

    fp = candidate["evidence_fingerprint"]
    now = datetime.now(timezone.utc)
    slug = _revision_slug(candidate)
    reject_log = folder / f"UPDATE_LOG_{now.strftime('%Y%m%d')}_reject_{slug}.md"

    if dry_run:
        return {"status": "dry_run_reject", "proposal": proposal_name, "evidence_fingerprint": fp}

    ledger = _load_ledger(instance_root)
    ledger["rejected"][fp] = {
        "target_node_id": candidate["target_node_id"],
        "source_id": candidate["source_id"],
        "reason": reason,
        "rejected_at": now.isoformat(),
        "proposal": proposal_name,
    }
    _save_ledger(instance_root, ledger)
    proposal_path.unlink()
    reject_log.write_text(
        f"# UPDATE_LOG: Revision Rejected — {candidate['target_node_id']}\n\n"
        f"**Date**: {now.strftime('%Y-%m-%d')}\n"
        f"**Proposal**: `{proposal_name}`\n"
        f"**Evidence fingerprint**: `{fp}`\n\n"
        f"## Reason\n\n{reason}\n",
        encoding="utf-8",
    )
    return {
        "status": "rejected",
        "proposal": proposal_name,
        "evidence_fingerprint": fp,
        "reject_log": reject_log.name,
    }


def _default_run_validators(instance_root: Path) -> tuple[bool, str]:
    scripts_kg = Path(__file__).resolve().parent
    scripts_validators = scripts_kg.parent / "validators"
    env = {**os.environ, "AGENTLOOM_REPO_ROOT": str(instance_root.resolve())}
    out_lines: list[str] = []
    for label, cmd in [
        ("KG validators", [sys.executable, str(scripts_kg / "validate_all.py")]),
        ("Behavior validators", [sys.executable, str(scripts_validators / "run_all.py")]),
    ]:
        out_lines.append(f"--- {label} ---")
        result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", env=env, cwd=str(instance_root))
        out_lines.append(result.stdout[-800:] if result.stdout else "(no stdout)")
        if result.returncode != 0:
            out_lines.append(f"[FAIL] {label} exit={result.returncode}")
            if result.stderr:
                out_lines.append(result.stderr[-400:])
            return False, "\n".join(out_lines)
    return True, "\n".join(out_lines)


def accept_revision(
    instance_root: Path,
    proposal_name: str,
    *,
    bindings: Optional[dict[str, SourceBinding]] = None,
    dry_run: bool = False,
    resolve_conflict: bool = False,
    verify_referenced_docs: bool = True,
    run_validators_fn: Optional[Callable[[Path], tuple[bool, str]]] = None,
) -> dict[str, Any]:
    """Verify, atomically apply, and validate a governed KG revision proposal.

    On any pre-check or validator failure, the canonical KG file is restored
    byte-for-byte from backup and the proposal JSON is kept intact.
    """
    audit = review_revision(
        instance_root,
        proposal_name,
        bindings=bindings,
        verify_referenced_docs=verify_referenced_docs,
    )
    problems = [
        p for p in audit["problems"]
        if not (resolve_conflict and p["code"] == "cross_source_conflict")
    ]
    if problems:
        raise RevisionError(
            problems[0]["code"],
            "; ".join(f"{p['code']}: {p['detail']}" for p in problems),
            {"problems": problems, "conflicts": audit["conflicts"]},
        )

    if dry_run:
        return {"status": "dry_run_accept", **audit}

    target_file, array_key = target_graph_for_node_id(instance_root, audit["target_node_id"])
    backup = target_file.with_suffix(target_file.suffix + ".bak_accept")
    shutil.copy2(target_file, backup)
    try:
        kg = json.loads(target_file.read_text(encoding="utf-8"))
        items = kg.get(array_key) or []
        replaced = False
        for idx, item in enumerate(items):
            if item.get("id") == audit["target_node_id"]:
                if node_baseline_hash(item) != audit["candidate"]["baseline_hash"]:
                    raise RevisionError("stale_target_baseline", "target node changed concurrently")
                items[idx] = audit["updated_node"]
                replaced = True
                break
        if not replaced:
            raise RevisionError("target_not_found", f"target node {audit['target_node_id']!r} disappeared")
        kg.setdefault("metadata", {})["last_updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        target_file.write_text(json.dumps(kg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        validator = run_validators_fn or _default_run_validators
        ok, log = validator(instance_root)
        if not ok:
            raise RevisionError("validation_failed", "graph validators rejected the revision", {"log": log})
    except Exception:
        shutil.copy2(backup, target_file)
        if backup.exists():
            backup.unlink()
        raise

    if backup.exists():
        backup.unlink()

    proposal_path = proposals_dir_for(instance_root) / proposal_name
    fp = audit["candidate"]["evidence_fingerprint"]
    ledger = _load_ledger(instance_root)
    try:
        target_rel = target_file.resolve().relative_to(instance_root.resolve()).as_posix()
    except ValueError:
        target_rel = target_file.name
    ledger["accepted"][fp] = {
        "target_node_id": audit["target_node_id"],
        "target_graph": target_rel,
        "domain": audit["candidate"].get("domain"),
        "source_id": audit["candidate"]["source_id"],
        "verified_commit": audit["verified_commit"],
        "diffs": list(audit["candidate"].get("diffs") or []),
        "state": "accepted_pending_release",
        "published_release": None,
        "published_commit": None,
        "accepted_at": datetime.now(timezone.utc).isoformat(),
        "proposal": proposal_name,
    }
    _save_ledger(instance_root, ledger)
    proposal_path.unlink()

    return {
        "status": "accepted",
        "state": "accepted_pending_release",
        "proposal": proposal_name,
        "target_node_id": audit["target_node_id"],
        "target_graph": target_file.name,
        "evidence_fingerprint": fp,
        "verified_commit": audit["verified_commit"],
    }


# --- E3: reviewed release-policy bridge and readback proof of activation ------------------


def prepare_release_policy_update(
    instance_root: Path,
    policy: dict[str, Any],
    target_node_id: str,
    *,
    confirm_skill_or_behavior: bool = False,
) -> dict[str, Any]:
    """Compute a minimal ``approved_source_hashes`` update for one reviewed KG graph file.

    Never widens ``approved_source_hashes`` with new paths, never alters
    ``embedding_approved_paths``, ``permission_scope``, or ``approved_deletions``,
    and requires separate confirmation for ``skill:*`` or ``behavior:*`` targets.
    """
    if target_node_id.startswith(("skill:", "behavior:")) and not confirm_skill_or_behavior:
        raise RevisionError(
            "privileged_node_requires_confirmation",
            f"revising {target_node_id!r} changes skill/behavior governance and requires separate confirmation",
        )

    target_file, _ = target_graph_for_node_id(instance_root, target_node_id)
    if not target_file.is_file():
        raise RevisionError("missing_graph", f"target graph not found: {target_file}")
    try:
        rel_path = target_file.resolve().relative_to(instance_root.resolve()).as_posix()
    except ValueError as exc:
        raise RevisionError("path_not_allowed", f"target graph is outside instance root: {target_file}") from exc

    approved = dict(policy.get("approved_source_hashes") or {})
    if rel_path not in approved:
        raise RevisionError(
            "new_path_requires_confirmation",
            f"{rel_path!r} is not in policy.approved_source_hashes; adding a new source path requires separate confirmation",
        )

    old_hash = approved[rel_path]
    new_hash = _sha256_bytes(target_file.read_bytes())
    updated_policy = copy.deepcopy(policy)
    updated_policy["approved_source_hashes"][rel_path] = new_hash
    return {
        "updated_policy": updated_policy,
        "changed_path": rel_path,
        "old_sha256": old_hash,
        "new_sha256": new_hash,
        "embedding_scope_unchanged": True,
        "permission_scope_unchanged": True,
        "deletions_unchanged": True,
    }


def _find_node_in_release_graphs(graph_rows: Sequence[Any], target_node_id: str) -> Optional[dict[str, Any]]:
    for row in graph_rows:
        payload = getattr(row, "payload", None)
        if not isinstance(payload, dict):
            continue
        for key in ("nodes", "skills", "behaviors", "documents"):
            items = payload.get(key)
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict) and item.get("id") == target_node_id:
                    return item
    return None


def _check_entry_against_release(
    entry: dict[str, Any],
    release_store: Any,
    instance_id: str,
) -> dict[str, Any]:
    """Read-only readback check of one accepted ledger entry against an activated B2 release."""
    read = release_store.pin(instance_id)
    state = read.state
    if state.active_release is None:
        return {
            "completed": False,
            "state": "accepted_pending_release",
            "blocking_reason": "no_active_release",
            "active_release": None,
            "published_commit": None,
            "mismatches": [],
        }

    manifest = read.manifest()
    if manifest is None:
        return {
            "completed": False,
            "state": "blocked",
            "blocking_reason": "release_scope_revoked",
            "active_release": state.active_release,
            "published_commit": state.last_checked_commit,
            "mismatches": [],
        }

    graph_rows = read.rows("graph")
    readback_node = _find_node_in_release_graphs(graph_rows, entry["target_node_id"])
    if readback_node is None:
        return {
            "completed": False,
            "state": "accepted_pending_release",
            "blocking_reason": "target_missing_in_active_release",
            "active_release": state.active_release,
            "published_commit": manifest.get("source_commit") or state.last_checked_commit,
            "mismatches": [],
        }

    mismatches: list[dict[str, Any]] = []
    for diff in entry.get("diffs") or []:
        actual = _get_dotted(readback_node, diff["field"])
        actual_plain = None if actual is _UNSET else actual
        if actual_plain != diff["new_value"]:
            mismatches.append({
                "field": diff["field"],
                "expected": diff["new_value"],
                "actual": actual_plain,
            })

    published_commit = manifest.get("source_commit") or state.last_checked_commit
    if mismatches:
        return {
            "completed": False,
            "state": "accepted_pending_release",
            "blocking_reason": "readback_mismatch",
            "active_release": state.active_release,
            "published_commit": published_commit,
            "mismatches": mismatches,
        }

    return {
        "completed": True,
        "state": "completed",
        "blocking_reason": None,
        "active_release": state.active_release,
        "published_commit": published_commit,
        "readback_node_hash": node_baseline_hash(readback_node),
        "mismatches": [],
    }


def verify_revision_published(
    instance_root: Path,
    evidence_fingerprint: str,
    release_store: Any,
    instance_id: str,
    *,
    mark_completed: bool = True,
) -> dict[str, Any]:
    """Verify an accepted revision is live in the activated B2 release via manifest + graph readback.

    Only marks the ledger entry ``completed`` when both an active non-revoked release
    manifest exists and the readback graph row proves every revised controlled field
    matches. Never opens a new embedding write path.
    """
    ledger = _load_ledger(instance_root)
    entry = ledger["accepted"].get(evidence_fingerprint)
    if entry is None:
        raise RevisionError("accepted_revision_not_found", f"no accepted revision for {evidence_fingerprint!r}")

    check = _check_entry_against_release(entry, release_store, instance_id)
    if check["completed"] and mark_completed:
        entry = dict(entry)
        entry["state"] = "completed"
        entry["published_release"] = check["active_release"]
        entry["published_commit"] = check["published_commit"]
        entry["readback_node_hash"] = check["readback_node_hash"]
        entry["readback_verified_at"] = datetime.now(timezone.utc).isoformat()
        ledger["accepted"][evidence_fingerprint] = entry
        _save_ledger(instance_root, ledger)

    return {
        "evidence_fingerprint": evidence_fingerprint,
        "target_node_id": entry["target_node_id"],
        **check,
    }


# --- E4: three-layer read-only status (device / trusted source / published release) -------


def _summarize_device_report(session_overview: Optional[dict[str, Any]], *, cropped: bool) -> dict[str, Any]:
    if session_overview is None:
        return {
            "state": "unknown",
            "note": "No session report was queried; offline or unreported device state is unknown (not assumed clean).",
        }
    if not session_overview.get("available"):
        kind = session_overview.get("kind") or "unavailable"
        return {
            "state": "dormant" if kind == "dormant" else "unavailable",
            "reason": session_overview.get("reason"),
            "note": "Session store was not read.",
        }
    resume = session_overview.get("resume") or {}
    cp = resume.get("checkpoint") if isinstance(resume, dict) else None
    sess = resume.get("session") if isinstance(resume, dict) else None
    ident = session_overview.get("identity") or {}
    lane = ident.get("lane")
    if cropped and isinstance(lane, str) and lane.startswith("dev/"):
        lane = "device-lane"
    return {
        "state": "reported" if sess else "no_session",
        "agent_id": ident.get("agent_id"),
        "workspace_key": ident.get("workspace_key"),
        "lane": lane,
        "mode": (session_overview.get("mode") or {}).get("mode"),
        "session_id": sess.get("session_id") if isinstance(sess, dict) else None,
        "last_checkpoint_at": cp.get("created_at") if isinstance(cp, dict) else None,
        "vcs_branch": cp.get("vcs_branch") if isinstance(cp, dict) else None,
        "vcs_head": cp.get("vcs_head") if isinstance(cp, dict) else None,
        "open_plan_path": cp.get("open_plan_path") if isinstance(cp, dict) else None,
        "cropped": cropped,
    }


def memory_status_report(
    instance_root: Path,
    *,
    bindings: Optional[Sequence[SourceBinding]] = None,
    release_store: Any = None,
    instance_id: Optional[str] = None,
    session_overview: Optional[dict[str, Any]] = None,
    cropped: bool = True,
) -> dict[str, Any]:
    """Read-only status separating device last report, trusted sources, and published release.

    Never writes to the ledger, canonical graphs, session store, or release store.
    """
    device_report = _summarize_device_report(session_overview, cropped=cropped)
    blocking: list[dict[str, Any]] = []

    if device_report.get("state") == "dormant":
        blocking.append({"code": "session_mode_dormant", "detail": device_report.get("reason") or "session mode is dormant"})

    pending_entries = list_pending_revisions(instance_root)
    pending_list: list[dict[str, Any]] = []
    conflict_count = 0
    for path, cand in pending_entries:
        conflicts = find_cross_source_conflicts(instance_root, cand, exclude_filename=path.name)
        has_conflict = bool(conflicts)
        if has_conflict:
            conflict_count += 1
        pending_list.append({
            "proposal": path.name,
            "target_node_id": cand.get("target_node_id"),
            "domain": cand.get("domain"),
            "source_id": cand.get("source_id"),
            "trusted_ref": cand.get("trusted_ref"),
            "source_commit": cand.get("source_commit"),
            "evidence_fingerprint": cand.get("evidence_fingerprint"),
            "has_conflict": has_conflict,
            "conflicts": conflicts,
        })

    if pending_list:
        blocking.append({
            "code": "pending_human_review",
            "detail": f"{len(pending_list)} pending revision proposal(s) awaiting review",
        })
    if conflict_count:
        blocking.append({
            "code": "cross_source_conflict",
            "detail": f"{conflict_count} pending revision proposal(s) have cross-source field conflicts",
        })

    ledger = _load_ledger(instance_root)
    accepted_entries = [
        {"evidence_fingerprint": fp, **rec}
        for fp, rec in sorted(ledger["accepted"].items())
    ]

    source_checks: list[dict[str, Any]] = []
    for binding in bindings or ():
        try:
            prev = preview_revision(instance_root, binding)
            source_checks.append({
                "source_id": binding.source_id,
                "domain": binding.domain,
                "target_node_id": binding.target_node_id,
                "trusted_ref": binding.trusted_ref,
                "live_commit": prev["source_commit"],
                "status": "in_sync" if prev["status"] == "no_change" else "change_detected",
                "diff_count": len(prev["diffs"]),
            })
        except RevisionError as exc:
            source_checks.append({
                "source_id": binding.source_id,
                "domain": binding.domain,
                "target_node_id": binding.target_node_id,
                "trusted_ref": binding.trusted_ref,
                "live_commit": None,
                "status": "unreadable",
                "error": exc.message,
            })
            blocking.append({
                "code": "source_unreadable",
                "detail": f"{binding.source_id}: {exc.message}",
            })

    trusted_sources = {
        "pending_count": len(pending_list),
        "conflict_count": conflict_count,
        "accepted_count": len(accepted_entries),
        "rejected_count": len(ledger["rejected"]),
        "pending": pending_list,
        "accepted": accepted_entries,
        "source_checks": source_checks,
    }

    if release_store is None or not instance_id:
        published_release: dict[str, Any] = {
            "state": "unconfigured",
            "active_release": None,
            "previous_release": None,
            "generation": 0,
            "last_checked_commit": None,
            "verified_revisions": [],
            "pending_publish_revisions": [
                e["evidence_fingerprint"]
                for e in accepted_entries
                if e.get("state") != "completed"
            ],
        }
    else:
        read = release_store.pin(instance_id)
        st = read.state
        manifest = read.manifest() if st.active_release is not None else None
        if st.active_release is None:
            rel_state = "none"
            blocking.append({"code": "no_active_release", "detail": f"no active release for instance {instance_id!r}"})
        elif manifest is None:
            rel_state = "revoked"
            blocking.append({"code": "release_scope_revoked", "detail": f"active release {st.active_release!r} scope is revoked"})
        else:
            rel_state = "active"

        verified_revs: list[dict[str, Any]] = []
        pending_pub_revs: list[dict[str, Any]] = []
        for entry in accepted_entries:
            chk = _check_entry_against_release(entry, release_store, instance_id)
            summary = {
                "evidence_fingerprint": entry["evidence_fingerprint"],
                "target_node_id": entry["target_node_id"],
                "domain": entry.get("domain"),
                "state": chk["state"],
                "blocking_reason": chk["blocking_reason"],
            }
            if chk["completed"]:
                verified_revs.append(summary)
            else:
                pending_pub_revs.append(summary)

        if pending_pub_revs and rel_state == "active":
            blocking.append({
                "code": "accepted_not_yet_published",
                "detail": f"{len(pending_pub_revs)} accepted revision(s) not yet verified in active release {st.active_release}",
            })

        published_release = {
            "state": rel_state,
            "active_release": st.active_release,
            "previous_release": st.previous_release,
            "generation": st.generation,
            "last_checked_commit": (manifest or {}).get("source_commit") or st.last_checked_commit,
            "verified_revisions": verified_revs,
            "pending_publish_revisions": pending_pub_revs,
        }

    return {
        "device_last_report": device_report,
        "trusted_sources": trusted_sources,
        "published_release": published_release,
        "blocking_reasons": blocking,
    }


def load_binding_file(path: Path) -> SourceBinding:
    data = json.loads(path.read_text(encoding="utf-8"))
    rules = tuple(
        FieldRule(
            source_path=r["source_path"],
            format=r["format"],
            source_key=r["source_key"],
            target_field=r["target_field"],
        )
        for r in data["extractors"]
    )
    return SourceBinding(
        source_id=data["source_id"],
        repo_path=Path(data["repo_path"]).expanduser().resolve(),
        trusted_ref=data["trusted_ref"],
        allowed_paths=tuple(data["allowed_paths"]),
        target_node_id=data["target_node_id"],
        domain=data["domain"],
        allowed_fields=tuple(data["allowed_fields"]),
        extractors=rules,
        policy_version=str(data.get("policy_version", "1")),
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    from agentloom.console import use_utf8

    use_utf8()
    p = argparse.ArgumentParser(description="Deterministic governed KG revision proposals (offline)")
    p.add_argument("--root", type=Path, default=Path.cwd(), help="Instance root directory")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_prev = sub.add_parser("preview", help="Offline read-only diff preview from a binding JSON")
    p_prev.add_argument("--binding", type=Path, required=True)

    p_stage = sub.add_parser("propose", help="Stage a deduplicated revision proposal")
    p_stage.add_argument("--binding", type=Path, required=True)
    p_stage.add_argument("--author", default="revision-detector")
    p_stage.add_argument("--reviewer-notes", default="")

    p_rev = sub.add_parser("review", help="Verify a staged revision proposal without writing")
    p_rev.add_argument("--proposal", required=True)
    p_rev.add_argument("--binding", type=Path, action="append", default=[])

    p_acc = sub.add_parser("accept", help="Accept and validate a staged revision proposal")
    p_acc.add_argument("--proposal", required=True)
    p_acc.add_argument("--binding", type=Path, action="append", default=[])
    p_acc.add_argument("--dry-run", action="store_true")
    p_acc.add_argument("--resolve-conflict", action="store_true")

    p_rej = sub.add_parser("reject", help="Reject a staged revision proposal and suppress duplicate alerts")
    p_rej.add_argument("--proposal", required=True)
    p_rej.add_argument("--reason", required=True)
    p_rej.add_argument("--dry-run", action="store_true")

    p_st = sub.add_parser("status", help="Show separated device, trusted-source, and release status (read-only)")
    p_st.add_argument("--binding", type=Path, action="append", default=[])

    args = p.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.cmd == "preview":
            result = preview_revision(root, load_binding_file(args.binding))
        elif args.cmd == "propose":
            result = stage_revision(
                root,
                load_binding_file(args.binding),
                author=args.author,
                reviewer_notes=args.reviewer_notes,
            )
        elif args.cmd == "review":
            bindings = {b.source_id: b for b in (load_binding_file(x) for x in args.binding)} if args.binding else None
            result = review_revision(root, args.proposal, bindings=bindings)
        elif args.cmd == "accept":
            bindings = {b.source_id: b for b in (load_binding_file(x) for x in args.binding)} if args.binding else None
            result = accept_revision(
                root,
                args.proposal,
                bindings=bindings,
                dry_run=args.dry_run,
                resolve_conflict=args.resolve_conflict,
            )
        elif args.cmd == "status":
            binding_objs = [load_binding_file(x) for x in args.binding]
            result = memory_status_report(root, bindings=binding_objs)
        else:
            result = reject_revision(root, args.proposal, reason=args.reason, dry_run=args.dry_run)
    except RevisionError as exc:
        print(json.dumps({"ok": False, "code": exc.code, "error": exc.message, "details": exc.details}, indent=2))
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
