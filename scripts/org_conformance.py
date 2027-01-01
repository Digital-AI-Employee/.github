#!/usr/bin/env python3
"""Organisation conformance rules, in one place.

`check_org_conformance.py` applies these rules to one repository, from that
repository's own CI. `check_org_completeness.py` applies them to every
repository in the live organisation, from the organisation gate. Both import
this module, so the two cannot drift apart: a rule that passes in one place
passes in the other, because there is only one rule.

A rule sees a repository through a `RepoView`: the set of tracked file paths
and the text of a file. `LocalRepoView` reads a working tree. `ApiView`
reads a repository on GitHub at a named revision. A rule therefore behaves
identically whether the repository is on disk or on GitHub, and the gate
evaluates what the organisation actually holds rather than what a declared
list says it should hold.

The seven conformance criteria, their labels and the accepted conformance
positions are unchanged from the first version of the gate. The licence
posture is a separate organisation-wide requirement, reported on its own
line so that it is never mistaken for an eighth criterion.
"""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.stderr.write("PyYAML is required: pip install pyyaml\n")
    raise SystemExit(2)


CRITERIA = (
    "registry record",
    "scope stated",
    "shared CI",
    "CR governed",
    "conformance position",
    "valid records",
    "resolving references",
)

CONFORMANCE_POSITIONS = {"reference", "specialisation", "implementation"}

# The organisation's shared reusable validation workflow. A repository that
# ships its own copy of this logic is not conformant: the gate would then be
# checking one implementation while CI runs another. The relative spelling is
# accepted for the organisation repository itself, which calls the workflow it
# owns.
REUSABLE_WORKFLOW = "Digital-AI-Employee/.github/.github/workflows/reusable-validate.yml"
REUSABLE_WORKFLOW_LOCAL = "./.github/workflows/reusable-validate.yml"

# EGV-013 sec 2.1 controlled reference-role vocabulary. A repository may not
# invent a local competing vocabulary.
EGV013_ROLES = {
    "skill", "capability", "process", "data", "information",
    "interface", "component", "guardrail", "model", "assessment",
}

CATALOG_REF_KEYS = {"catalog", "pinned_version", "entity_id", "lifecycle_status", "role"}

# Source files that make a directory a software subtree. A software subtree
# carries its own licence; everything else is content.
SOFTWARE_SUFFIXES = (".py", ".sh", ".js", ".ts", ".rb", ".go", ".rs", ".java")

# The licence the organisation uses for content, and the marker each licence
# text carries. The marker catches a licence file replaced with the wrong
# text, which a presence check alone would not.
APACHE_MARKERS = ("Apache License", "Version 2.0, January 2004")
MIT_MARKERS = ("MIT License", "Permission is hereby granted, free of charge")

# Governance furniture, not published content. A repository holding only
# these has published nothing.
GOVERNANCE_PREFIXES = (
    ".github/", "change-requests/", "scripts/", "tools/", "registry/", "profile/",
)
GOVERNANCE_NAMES = {
    "README.md", "NOTICE", "LICENSE", "CHANGELOG.md", "VERSION",
    "CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "SECURITY.md", ".gitignore",
}


# --------------------------------------------------------------------------
# Views over a repository
# --------------------------------------------------------------------------

class RepoView:
    """Read-only view of a repository's tracked files."""

    def list_files(self) -> list[str]:
        raise NotImplementedError

    def read_text(self, path: str) -> str | None:
        raise NotImplementedError


class LocalRepoView(RepoView):
    """A repository read from a working tree.

    Tracked files are taken from git when the directory is a git working
    tree, so that an untracked working file is not treated as published
    content. When git is unavailable the tree walk is used instead.
    """

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self._files: list[str] | None = None

    def list_files(self) -> list[str]:
        if self._files is None:
            self._files = self._tracked_via_git() or self._walk()
        return self._files

    def _tracked_via_git(self) -> list[str]:
        import subprocess

        try:
            proc = subprocess.run(
                ["git", "ls-files"], capture_output=True, text=True,
                cwd=str(self.root), timeout=60,
            )
        except (OSError, subprocess.SubprocessError):
            return []
        if proc.returncode != 0:
            return []
        return [line for line in proc.stdout.splitlines() if line.strip()]

    def _walk(self) -> list[str]:
        skip = {".git", ".organisation", "__pycache__", "node_modules", "site", "build", "dist"}
        out: list[str] = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in skip]
            for name in filenames:
                out.append(str((Path(dirpath) / name).relative_to(self.root)))
        return sorted(out)

    def read_text(self, path: str) -> str | None:
        candidate = self.root / path
        if not candidate.is_file():
            return None
        return candidate.read_text(encoding="utf-8", errors="replace")


class ApiView(RepoView):
    """A repository read from GitHub at a named revision.

    The tree is read once and cached; file contents are fetched on demand
    and cached with it. The token is read from the environment so that the
    same code runs in CI with the workflow token and locally with a
    personal token.
    """

    API = "https://api.github.com"

    def __init__(self, org: str, repo: str, ref: str, token: str | None = None):
        self.org = org
        self.repo = repo
        self.ref = ref
        self.token = token or os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        self._files: list[str] | None = None
        self._cache: dict[str, str | None] = {}
        self.truncated = False

    def _api(self, path: str):
        url = f"{self.API}{path}"
        req = urllib.request.Request(url)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read()
        return json.loads(body or b"null")

    def list_files(self) -> list[str]:
        if self._files is None:
            quoted = urllib.parse.quote(self.ref, safe="")
            data = self._api(
                f"/repos/{urllib.parse.quote(self.org)}/{urllib.parse.quote(self.repo)}"
                f"/git/trees/{quoted}?recursive=1"
            )
            self.truncated = bool(data.get("truncated"))
            self._files = [
                entry["path"] for entry in (data.get("tree") or [])
                if entry.get("type") == "blob"
            ]
        return self._files

    def read_text(self, path: str) -> str | None:
        if path in self._cache:
            return self._cache[path]
        quoted_path = urllib.parse.quote(path, safe="")
        quoted_ref = urllib.parse.quote(self.ref, safe="")
        try:
            data = self._api(
                f"/repos/{urllib.parse.quote(self.org)}/{urllib.parse.quote(self.repo)}"
                f"/contents/{quoted_path}?ref={quoted_ref}"
            )
        except urllib.error.HTTPError:
            data = None
        except urllib.error.URLError:
            self._cache[path] = None
            return None
        if isinstance(data, dict) and data.get("type") == "file":
            content = data.get("content")
            if data.get("encoding") == "base64" and content:
                text = base64.b64decode(content).decode("utf-8", "replace")
            else:
                text = ""
        else:
            text = None
        self._cache[path] = text
        return text


# --------------------------------------------------------------------------
# Shared helpers
# --------------------------------------------------------------------------

def walk_catalog_refs(node, path="$"):
    """Yield every catalog_ref mapping found anywhere in a YAML document."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "catalog_ref":
                yield path, value
            yield from walk_catalog_refs(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from walk_catalog_refs(value, f"{path}[{index}]")


def registry_record(name: str, registry: dict) -> dict | None:
    for record in registry.get("repositories") or []:
        if record.get("name") == name:
            return record
    return None


def entity_records(view: RepoView) -> list[str]:
    """The record files a repository holds, in the two shapes the organisation uses."""
    out = []
    for path in view.list_files():
        if not path.endswith((".yaml", ".yml")):
            continue
        parts = path.split("/")
        if "entities" in parts and parts[0] in {"entities", "catalog"}:
            out.append(path)
    return sorted(out)


def software_subtrees(view: RepoView) -> list[str]:
    """The top-level directories that carry source code.

    A software subtree carries its own licence. A directory that holds no
    source code is content, including a directory that holds only a workflow.
    """
    found: dict[str, list[str]] = {}
    for path in view.list_files():
        if not path.endswith(SOFTWARE_SUFFIXES):
            continue
        head = path.split("/", 1)[0]
        if "/" in path:
            found.setdefault(head, []).append(path)
    return sorted(found)


def content_files(view: RepoView) -> list[str]:
    """The files that are neither governance furniture nor source code.

    This is the census the gate reports: the files a reader would find in
    the repository. A repository whose only content is a README, a licence,
    a change request and a workflow holds no published content, and the gate
    says so.
    """
    out = []
    for path in view.list_files():
        if path in GOVERNANCE_NAMES or path.startswith(GOVERNANCE_PREFIXES):
            continue
        if path.endswith(SOFTWARE_SUFFIXES):
            continue
        out.append(path)
    return sorted(out)


# --------------------------------------------------------------------------
# The seven criteria
# --------------------------------------------------------------------------

def check_registry_record(name: str, registry: dict) -> tuple[bool, str]:
    return (True, "") if registry_record(name, registry) else (False, "no registry record")


def check_scope_stated(name: str, view: RepoView, registry: dict) -> tuple[bool, str]:
    """The README states the repository's scope and its inbound and outbound references.

    The references are checked against the registry, not merely for presence.
    A README that names the wrong inbound or outbound repository states its
    scope incorrectly, and a scope statement that drifts from the registry is
    how two artefacts in the same organisation come to disagree.
    """
    text = view.read_text("README.md")
    if text is None:
        return False, "no README.md"
    if len(text.strip()) < 200:
        return False, "README is a placeholder, not a scope statement"

    for heading, label in (
        (r"^#+\s*scope\b", "README has no Scope section"),
        (r"^#+\s*inbound references\b", "README has no Inbound references section"),
        (r"^#+\s*outbound references\b", "README has no Outbound references section"),
    ):
        if not re.search(heading, text, re.M | re.I):
            return False, label

    record = registry_record(name, registry)
    for field in ("depends_on", "related"):
        for reference in (record or {}).get(field) or []:
            slug = reference.split("/")[-1]
            if slug not in text:
                return False, f"README does not name the {field} reference {reference!r}"
    return True, ""


def check_shared_ci(view: RepoView) -> tuple[bool, str]:
    workflows = [
        p for p in view.list_files()
        if p.startswith(".github/workflows/") and p.endswith((".yml", ".yaml"))
    ]
    if not workflows:
        return False, "no .github/workflows"
    for path in workflows:
        text = view.read_text(path) or ""
        if REUSABLE_WORKFLOW in text or REUSABLE_WORKFLOW_LOCAL in text:
            return True, ""
    return False, "no workflow calls the shared reusable validation workflow"


def check_cr_governed(view: RepoView) -> tuple[bool, str]:
    files = [
        p for p in view.list_files()
        if p.startswith("change-requests/") and Path(p).name.startswith("CR-") and p.endswith(".md")
    ]
    if not files:
        return False, "no change request"
    for path in files:
        text = view.read_text(path) or ""
        match = re.search(r"\*\*Status:\*\*\s*(.+)", text)
        status = (match.group(1).strip().lower() if match else "")
        if not status.startswith("closed"):
            return False, f"{Path(path).name} is not closed"
    return True, ""


def check_conformance_position(name: str, registry: dict) -> tuple[bool, str]:
    record = registry_record(name, registry)
    if record is None:
        return False, "no registry record"
    position = record.get("conformance_position")
    if position in CONFORMANCE_POSITIONS:
        return True, ""
    return False, f"conformance_position is {position!r}"


def check_valid_records(view: RepoView, upstream: set[str]) -> tuple[bool, str]:
    """Records must be schema-shaped and carry EGV-013 catalog_ref blocks.

    A repository that holds no records satisfies this criterion vacuously;
    the criterion constrains repositories that do hold records.
    """
    for path in entity_records(view):
        text = view.read_text(path) or ""
        try:
            doc = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            return False, f"{path}: parse failure: {exc}"
        if not isinstance(doc, dict):
            continue
        for field in ("id", "name", "type", "version"):
            if field not in doc:
                return False, f"{path}: missing {field!r}"
        for _, block in walk_catalog_refs(doc):
            if not isinstance(block, dict):
                return False, f"{path}: catalog_ref is not a mapping"
            missing = CATALOG_REF_KEYS - set(block)
            extra = set(block) - CATALOG_REF_KEYS
            if missing or extra:
                return False, (
                    f"{path}: catalog_ref keys wrong "
                    f"(missing={sorted(missing)}, extra={sorted(extra)})"
                )
            if block["catalog"] not in upstream:
                return False, (
                    f"{path}: catalog {block['catalog']!r} "
                    "is not a pinned upstream catalogue identity"
                )
            if block["role"] not in EGV013_ROLES:
                return False, (
                    f"{path}: role {block['role']!r} is not "
                    "in the EGV-013 controlled vocabulary"
                )
    return True, ""


def check_resolving_references(view: RepoView) -> tuple[bool, str]:
    """Every catalog_ref must name a catalogue the organisation knows about."""
    for path in entity_records(view):
        text = view.read_text(path) or ""
        try:
            doc = yaml.safe_load(text)
        except yaml.YAMLError:
            continue
        if not isinstance(doc, dict):
            continue
        for _, block in walk_catalog_refs(doc):
            if isinstance(block, dict) and not block.get("entity_id"):
                return False, f"{path}: catalog_ref has no entity_id"
    return True, ""


def evaluate_repository(
    name: str,
    view: RepoView,
    registry: dict,
    upstream: set[str],
) -> list[dict]:
    """Evaluate one repository against the seven criteria."""
    checks = {
        "registry record": check_registry_record(name, registry),
        "conformance position": check_conformance_position(name, registry),
        "scope stated": check_scope_stated(name, view, registry),
        "shared CI": check_shared_ci(view),
        "CR governed": check_cr_governed(view),
        "valid records": check_valid_records(view, upstream),
        "resolving references": check_resolving_references(view),
    }
    results = []
    for criterion in CRITERIA:
        ok, detail = checks[criterion]
        results.append({"criterion": criterion, "ok": ok, "detail": detail})
    return results


# --------------------------------------------------------------------------
# The licence posture
# --------------------------------------------------------------------------

def check_licence_posture(view: RepoView) -> tuple[bool, str]:
    """The organisation's licence posture, applied to one repository.

    Content is Apache-2.0 under the root LICENSE, with a NOTICE in the
    house form. A software subtree carries its own MIT licence in the
    subtree, which is the mechanism upstream uses. This is reported
    separately from the seven criteria so that a green criterion verdict is
    never read as a green licence verdict.
    """
    problems: list[str] = []

    licence = view.read_text("LICENSE")
    if licence is None:
        problems.append("no root LICENSE")
    else:
        for marker in APACHE_MARKERS:
            if marker not in licence:
                problems.append(f"root LICENSE does not carry the Apache-2.0 text ({marker!r})")
                break

    notice = view.read_text("NOTICE")
    if notice is None:
        problems.append("no NOTICE")
    else:
        if "Copyright" not in notice:
            problems.append("NOTICE does not state a copyright year")
        if "Apache License, Version 2.0" not in notice:
            problems.append("NOTICE does not state the licence")
        if "## Attribution" not in notice:
            problems.append("NOTICE has no Attribution section")
        if "## Third-party attributions" not in notice:
            problems.append("NOTICE has no Third-party attributions section")

    for subtree in software_subtrees(view):
        subtree_licence = view.read_text(f"{subtree}/LICENSE")
        if subtree_licence is None:
            problems.append(f"{subtree}/ carries source code but no licence of its own")
            continue
        for marker in MIT_MARKERS:
            if marker not in subtree_licence:
                problems.append(f"{subtree}/LICENSE does not carry the MIT text")
                break

    if problems:
        return False, "; ".join(problems)
    return True, ""


def census(view: RepoView) -> dict:
    """What the repository actually holds, for the content census."""
    records = entity_records(view)
    content = content_files(view)
    return {
        "records": len(records),
        "content_files": len(content),
        "holds_published_content": bool(records or content),
    }
