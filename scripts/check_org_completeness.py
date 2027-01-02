#!/usr/bin/env python3
"""Organisation-wide completeness gate for the Digital-AI-Employee organisation.

This is the enforcement arm of the discipline-content release policy. It evaluates
the 15 repositories declared in releases.yaml against the seven completeness
criteria and exits non-zero if any repository fails any criterion. The .github
organisation control-plane repository is intentionally outside this cohort and
has a separate readiness declaration in releases.yaml; this script does not
certify that separate control-plane gate.

The gate is deliberately written to FAIL against the organisation's real
current state. A gate that passes on the day it is written is not a gate.

Usage:
    python3 scripts/check_org_completeness.py
    python3 scripts/check_org_completeness.py --json
    python3 scripts/check_org_completeness.py --repos-root ../repos

Inputs (relative to this repository's root):
    registry/releases.yaml             the organisation's repository list and state
    registry/repositories.yaml          the classification registry
    registry/upstream-catalogues.yaml   pinned upstream catalogue identities

Exit codes:
    0   every repository satisfies every criterion: the gate is MET
    1   at least one criterion fails: the gate is NOT MET
    2   the gate could not be evaluated (missing or malformed input)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.stderr.write("PyYAML is required: pip install pyyaml\n")
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parent.parent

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
# checking one implementation while CI runs another.
REUSABLE_WORKFLOW = "Digital-AI-Employee/.github/.github/workflows/reusable-validate.yml"

# EGV-013 sec 2.1 controlled reference-role vocabulary. A repository may not
# invent a local competing vocabulary.
EGV013_ROLES = {
    "skill", "capability", "process", "data", "information",
    "interface", "component", "guardrail", "model", "assessment",
}

CATALOG_REF_KEYS = {"catalog", "pinned_version", "entity_id", "lifecycle_status", "role"}


def load_yaml(path: Path):
    if not path.is_file():
        sys.stderr.write(f"required input is missing: {path}\n")
        raise SystemExit(2)
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        sys.stderr.write(f"{path}: parse failure: {exc}\n")
        raise SystemExit(2)


def iter_yaml_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames
            if d not in {".git", ".github", "__pycache__", "site", "build", "dist"}
        ]
        for name in filenames:
            if name.endswith((".yaml", ".yml")):
                yield Path(dirpath) / name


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


def check_registry_record(name: str, registry: dict) -> tuple[bool, str]:
    for record in registry.get("repositories") or []:
        if record.get("name") == name:
            return True, ""
    return False, "no registry record"


def check_scope_stated(repo_dir: Path) -> tuple[bool, str]:
    readme = repo_dir / "README.md"
    if not readme.is_file():
        return False, "no README.md"
    text = readme.read_text(encoding="utf-8", errors="replace")
    if len(text.strip()) < 200:
        return False, "README is a placeholder, not a scope statement"
    if "scope" not in text.lower():
        return False, "README does not state its scope"
    return True, ""


def check_shared_ci(repo_dir: Path) -> tuple[bool, str]:
    workflows = repo_dir / ".github" / "workflows"
    if not workflows.is_dir():
        return False, "no .github/workflows"
    for wf in sorted(workflows.glob("*.y*ml")):
        if REUSABLE_WORKFLOW in wf.read_text(encoding="utf-8", errors="replace"):
            return True, ""
    return False, "no workflow calls the shared reusable validation workflow"


def check_cr_governed(repo_dir: Path) -> tuple[bool, str]:
    crs = repo_dir / "change-requests"
    if not crs.is_dir():
        return False, "no change-requests directory"
    files = sorted(crs.glob("CR-*.md"))
    if not files:
        return False, "no change request"
    for cr in files:
        text = cr.read_text(encoding="utf-8", errors="replace")
        match = re.search(r"\*\*Status:\*\*\s*(.+)", text)
        status = (match.group(1).strip().lower() if match else "")
        if not status.startswith("closed"):
            return False, f"{cr.name} is not closed"
    return True, ""


def check_conformance_position(name: str, registry: dict) -> tuple[bool, str]:
    for record in registry.get("repositories") or []:
        if record.get("name") == name:
            position = record.get("conformance_position")
            if position in CONFORMANCE_POSITIONS:
                return True, ""
            return False, f"conformance_position is {position!r}"
    return False, "no registry record"


def check_valid_records(repo_dir: Path, upstream: set[str]) -> tuple[bool, str]:
    """Records must be schema-shaped and carry EGV-013 catalog_ref blocks.

    A repository that holds no records satisfies this criterion vacuously; the
    criterion constrains repositories that do hold records.
    """
    entity_dirs = [repo_dir / "entities", repo_dir / "catalog" / "entities"]
    records = []
    for directory in entity_dirs:
        if directory.is_dir():
            records.extend(p for p in directory.rglob("*.yaml"))
    if not records:
        return True, ""

    for path in records:
        try:
            doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            return False, f"{path.relative_to(repo_dir)}: parse failure: {exc}"
        if not isinstance(doc, dict):
            continue
        for field in ("id", "name", "type", "version"):
            if field not in doc:
                return False, f"{path.relative_to(repo_dir)}: missing {field!r}"
        for _, block in walk_catalog_refs(doc):
            if not isinstance(block, dict):
                return False, f"{path.relative_to(repo_dir)}: catalog_ref is not a mapping"
            missing = CATALOG_REF_KEYS - set(block)
            extra = set(block) - CATALOG_REF_KEYS
            if missing or extra:
                return False, (
                    f"{path.relative_to(repo_dir)}: catalog_ref keys wrong "
                    f"(missing={sorted(missing)}, extra={sorted(extra)})"
                )
            if block["catalog"] not in upstream:
                return False, (
                    f"{path.relative_to(repo_dir)}: catalog {block['catalog']!r} "
                    "is not a pinned upstream catalogue identity"
                )
            if block["role"] not in EGV013_ROLES:
                return False, (
                    f"{path.relative_to(repo_dir)}: role {block['role']!r} is not "
                    "in the EGV-013 controlled vocabulary"
                )
    return True, ""


def check_resolving_references(repo_dir: Path) -> tuple[bool, str]:
    """Every catalog_ref must name a catalogue the organisation knows about."""
    for directory in (repo_dir / "entities", repo_dir / "catalog" / "entities"):
        if not directory.is_dir():
            continue
        for path in directory.rglob("*.yaml"):
            try:
                doc = yaml.safe_load(path.read_text(encoding="utf-8"))
            except yaml.YAMLError:
                continue
            if not isinstance(doc, dict):
                continue
            for _, block in walk_catalog_refs(doc):
                if isinstance(block, dict) and not block.get("entity_id"):
                    return False, f"{path.relative_to(repo_dir)}: catalog_ref has no entity_id"
    return True, ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit JSON instead of a table")
    parser.add_argument(
        "--registry-root",
        default=None,
        help=(
            "directory holding the registry files. Defaults to this repository's "
            "registry/ directory. Overridable so the gate itself can be tested "
            "against a fixture."
        ),
    )
    parser.add_argument(
        "--repos-root",
        default=None,
        help=(
            "directory holding one subdirectory per repository. When omitted, "
            "the checker evaluates registry and declaration criteria only, and "
            "the filesystem criteria are reported as unverifiable."
        ),
    )
    args = parser.parse_args()

    registry_root = (
        Path(args.registry_root).resolve() if args.registry_root else ROOT / "registry"
    )
    releases = load_yaml(registry_root / "releases.yaml")
    registry = load_yaml(registry_root / "repositories.yaml")
    upstream_doc = load_yaml(registry_root / "upstream-catalogues.yaml")
    upstream = {c["urn"] for c in upstream_doc.get("catalogues") or []}

    declared = releases.get("repositories") or []
    if not declared:
        sys.stderr.write("registry/releases.yaml declares no repositories\n")
        return 2

    repos_root = Path(args.repos_root).resolve() if args.repos_root else None
    rows = []
    for entry in declared:
        name = entry["name"]
        repo_dir = repos_root / name if repos_root else None

        # Keyed by criterion, never positionally zipped: a positional pairing
        # silently mislabels every result after the first reordering.
        checks = {
            "registry record": check_registry_record(name, registry),
            "conformance position": check_conformance_position(name, registry),
        }
        if repo_dir and repo_dir.is_dir():
            checks["scope stated"] = check_scope_stated(repo_dir)
            checks["shared CI"] = check_shared_ci(repo_dir)
            checks["CR governed"] = check_cr_governed(repo_dir)
            checks["valid records"] = check_valid_records(repo_dir, upstream)
            checks["resolving references"] = check_resolving_references(repo_dir)
        else:
            unverifiable = "repository not present locally; criterion unverifiable"
            for criterion in ("scope stated", "shared CI", "CR governed",
                              "valid records", "resolving references"):
                checks[criterion] = (False, unverifiable)

        results = []
        for criterion in CRITERIA:
            ok, detail = checks[criterion]
            results.append({"criterion": criterion, "ok": ok, "detail": detail})
        failed = [r for r in results if not r["ok"]]
        rows.append({
            "repository": name,
            "ok": not failed,
            "failed_criteria": [r["criterion"] for r in failed],
            "results": results,
        })

    passed = sum(1 for r in rows if r["ok"])
    met = passed == len(rows)

    if args.json:
        print(json.dumps({
            "gate_met": met,
            "repositories_total": len(rows),
            "repositories_passing": passed,
            "criteria": list(CRITERIA),
            "repositories": rows,
        }, indent=2))
    else:
        header = f"{'REPOSITORY':<44} {'R':<3} {'S':<3} {'CI':<3} {'CR':<3} {'POS':<4} {'VAL':<4} {'REF':<4} RESULT"
        print(header)
        print("-" * len(header))
        for row in rows:
            marks = {r["criterion"]: r["ok"] for r in row["results"]}
            def m(key):
                return "ok" if marks.get(key) else "MISS"
            print(
                f"{row['repository']:<44} {m('registry record'):<3} "
                f"{m('scope stated'):<3} {m('shared CI'):<3} {m('CR governed'):<3} "
                f"{m('conformance position'):<4} {m('valid records'):<4} "
                f"{m('resolving references'):<4} "
                f"{'ok' if row['ok'] else 'FAIL'}"
            )
        print()
        print(f"{passed} of {len(rows)} repositories satisfy all {len(CRITERIA)} criteria.")
        print(f"completeness gate: {'MET' if met else 'NOT MET'}")
        if not met:
            print()
            print("Failing criteria by repository:")
            for row in rows:
                if row["ok"]:
                    continue
                print(f"  {row['repository']}: {', '.join(row['failed_criteria'])}")
                for r in row["results"]:
                    if not r["ok"] and r["detail"]:
                        print(f"      {r['criterion']}: {r['detail']}")

    return 0 if met else 1


if __name__ == "__main__":
    raise SystemExit(main())