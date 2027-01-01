#!/usr/bin/env python3
"""Check one repository against the organisation's conformance rules.

This is the script every repository's CI runs, through the organisation's
shared reusable validation workflow. It applies the rules in
`org_conformance.py`, which is the same module the organisation gate uses.
There is therefore one implementation of the rules, and a repository cannot
pass its own CI while failing the organisation gate, or the reverse.

The registry is read from the organisation repository's own checkout, so the
registry that judges a repository is the organisation's registry and not a
copy that can drift.

Usage:
    python3 scripts/check_org_conformance.py \
        --repository <name> \
        --repo-root <path to the repository being checked> \
        --registry-root <path to the organisation registry>

Exit codes:
    0   the repository satisfies every criterion and the licence posture
    1   at least one criterion or the licence posture fails
    2   the check could not be evaluated (missing or malformed input)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.stderr.write("PyYAML is required: pip install pyyaml\n")
    raise SystemExit(2)

sys.path.insert(0, str(Path(__file__).resolve().parent))

from org_conformance import (  # noqa: E402
    LocalRepoView,
    census,
    check_licence_posture,
    evaluate_repository,
)


def load_yaml(path: Path):
    if not path.is_file():
        sys.stderr.write(f"required input is missing: {path}\n")
        raise SystemExit(2)
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        sys.stderr.write(f"{path}: parse failure: {exc}\n")
        raise SystemExit(2)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, help="the repository's name in the registry")
    parser.add_argument("--repo-root", required=True, help="the root of the repository being checked")
    parser.add_argument(
        "--registry-root",
        required=True,
        help="the directory holding the organisation registry files",
    )
    parser.add_argument("--json", action="store_true", help="emit JSON instead of a table")
    args = parser.parse_args()

    registry_root = Path(args.registry_root).resolve()
    registry = load_yaml(registry_root / "repositories.yaml")
    upstream_doc = load_yaml(registry_root / "upstream-catalogues.yaml")
    upstream = {c["urn"] for c in upstream_doc.get("catalogues") or []}

    view = LocalRepoView(Path(args.repo_root))
    results = evaluate_repository(args.repository, view, registry, upstream)
    licence_ok, licence_detail = check_licence_posture(view)
    repo_census = census(view)

    failed = [r for r in results if not r["ok"]]
    ok = not failed and licence_ok

    if args.json:
        print(json.dumps({
            "repository": args.repository,
            "ok": ok,
            "criteria": results,
            "licence_posture": {"ok": licence_ok, "detail": licence_detail},
            "census": repo_census,
        }, indent=2))
    else:
        for result in results:
            mark = "ok" if result["ok"] else "FAIL"
            detail = f"  {result['detail']}" if result["detail"] and not result["ok"] else ""
            print(f"{result['criterion']:<24} {mark}{detail}")
        mark = "ok" if licence_ok else "FAIL"
        detail = f"  {licence_detail}" if licence_detail and not licence_ok else ""
        print(f"{'licence posture':<24} {mark}{detail}")
        print(
            f"census: {repo_census['records']} record(s), "
            f"{repo_census['content_files']} content file(s)"
        )
        print(f"{args.repository}: {'conformant' if ok else 'NOT conformant'}")

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
