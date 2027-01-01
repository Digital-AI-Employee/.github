#!/usr/bin/env python3
"""Organisation-wide completeness gate for the Digital-AI-Employee organisation.

This is the enforcement arm of the organisation's release policy. It evaluates
every repository the organisation actually holds against the seven
completeness criteria and exits non-zero if any repository fails any
criterion, if the organisation's licence posture is not met, or if the
registry has drifted from the live organisation.

The population is the LIVE organisation, read through the GitHub API, not a
declared list. A repository that exists but is undeclared is a finding; a
repository that is declared but has been deleted is a finding. The registry
and the release plan are cross-checked against the live organisation in both
directions, so the two files cannot drift from reality unnoticed.

The rules themselves live in `org_conformance.py`, which is the same module
every repository's CI runs through the shared reusable validation workflow.
There is one implementation of the rules, so a repository cannot pass its own
CI while failing this gate, or the reverse.

The gate reports three things, kept apart on purpose:
  * the seven completeness criteria, which are the release gate;
  * the organisation's licence posture, which is a compliance requirement
    and not an eighth completeness criterion;
  * a content census, so that a green verdict cannot be read as "the
    organisation holds published content in every repository".

Usage:
    python3 scripts/check_org_completeness.py
    python3 scripts/check_org_completeness.py --json
    python3 scripts/check_org_completeness.py --repos-root ../    # content from clones
    python3 scripts/check_org_completeness.py --offline           # no API calls

Inputs (relative to this repository's root):
    registry/releases.yaml             the organisation's release plan
    registry/repositories.yaml          the classification registry
    registry/upstream-catalogues.yaml   pinned upstream catalogue identities

Exit codes:
    0   every repository satisfies every criterion, the licence posture holds,
        and the registry is in sync with the live organisation
    1   at least one criterion, the licence posture, or the registry drift fails
    2   the gate could not be evaluated (missing or malformed input)
"""

from __future__ import annotations

import argparse
import json
import os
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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from org_conformance import (  # noqa: E402
    ApiView,
    CRITERIA,
    LocalRepoView,
    census,
    check_licence_posture,
    content_files,
    evaluate_repository,
)

ORG = os.environ.get("ORG", "Digital-AI-Employee")
API = "https://api.github.com"


def load_yaml(path: Path):
    if not path.is_file():
        sys.stderr.write(f"required input is missing: {path}\n")
        raise SystemExit(2)
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        sys.stderr.write(f"{path}: parse failure: {exc}\n")
        raise SystemExit(2)


def gh(method: str, path: str, token: str | None = None, body=None):
    url = path if path.startswith("http") else f"{API}{path}"
    req = urllib.request.Request(url, method=method)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, data=data, timeout=60) as resp:
            return json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        raise RuntimeError(f"{method} {url} -> {exc.code}: {detail}") from exc


def list_org_repos(token: str | None) -> list[dict]:
    """The repositories the organisation actually holds."""
    repos, page = [], 1
    while True:
        batch = gh(
            "GET",
            f"/orgs/{urllib.parse.quote(ORG)}/repos?per_page=100&page={page}",
            token,
        )
        if not batch:
            return repos
        repos.extend(batch)
        page += 1


def cross_check(live: list[dict], registry: dict, releases: dict) -> list[str]:
    """Compare the live organisation against the registry and the release plan.

    The comparison runs in both directions. A live repository the registry
    does not know about is a finding, because the organisation holds
    something its own governance does not classify. A registry entry with no
    live repository is a finding, because the organisation claims something
    it does not hold.
    """
    findings: list[str] = []
    live_by = {r["name"]: r for r in live}
    registry_by = {r["name"]: r for r in registry.get("repositories") or []}
    releases_by = {r["name"]: r for r in releases.get("repositories") or []}

    # Degraded-visibility detection. A token that cannot see private
    # repositories would otherwise report them as deleted, which is a
    # finding about the token and not about the organisation.
    invisible = sorted(
        name for name, record in registry_by.items()
        if record.get("visibility") == "private" and name not in live_by
    )
    if invisible:
        findings.append(
            f"{len(invisible)} private registry record(s) are not visible to the "
            "listing token; their existence is not checked"
        )

    for name in sorted(set(live_by) - set(registry_by)):
        findings.append(f"'{name}' exists in the organisation but is missing from registry/repositories.yaml")
    for name in sorted(set(registry_by) - set(live_by)):
        if name in invisible:
            continue
        findings.append(f"'{name}' is in registry/repositories.yaml but does not exist in the organisation")
    for name in sorted(set(live_by) - set(releases_by)):
        findings.append(f"'{name}' exists in the organisation but is missing from registry/releases.yaml")
    for name in sorted(set(releases_by) - set(live_by)):
        findings.append(f"'{name}' is in registry/releases.yaml but does not exist in the organisation")
    for name in sorted(set(registry_by) - set(releases_by)):
        findings.append(f"'{name}' is classified in the registry but has no release plan entry")
    for name in sorted(set(releases_by) - set(registry_by)):
        findings.append(f"'{name}' has a release plan entry but no registry classification")

    for name in sorted(set(live_by) & set(registry_by)):
        record, repo = registry_by[name], live_by[name]
        visibility = "private" if repo.get("private") else "public"
        if record.get("visibility") != visibility:
            findings.append(
                f"'{name}' visibility drift: registry={record.get('visibility')} "
                f"organisation={visibility}"
            )
        if (record.get("status") == "archived") != bool(repo.get("archived")):
            findings.append(
                f"'{name}' archived drift: registry status={record.get('status')} "
                f"organisation archived={repo.get('archived')}"
            )
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit JSON instead of a table")
    parser.add_argument(
        "--registry-root",
        default=None,
        help=(
            "directory holding the registry files. Defaults to this repository's "
            "registry/ directory."
        ),
    )
    parser.add_argument(
        "--repos-root",
        default=None,
        help=(
            "directory holding one subdirectory per repository. Repository "
            "content is read from these clones instead of through the API."
        ),
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="make no API calls; evaluate the release plan's repositories only",
    )
    parser.add_argument(
        "--drift-only",
        action="store_true",
        help=(
            "check only that the registry and the release plan match the live "
            "organisation, and exit on drift alone. This is the check a change "
            "to this repository can be held to: the registry is this "
            "repository's own file, so its agreement with the organisation is "
            "this repository's responsibility. The completeness of every "
            "repository is a property of the organisation rather than of any "
            "one change, and is the release gate."
        ),
    )
    parser.add_argument("--org", default=ORG, help="the GitHub organisation to evaluate")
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

    token = os.environ.get("ORG_REPOS_TOKEN") or os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    repos_root = Path(args.repos_root).resolve() if args.repos_root else None

    drift: list[str] = []
    live: list[dict] = []
    population_source = "release plan (offline)"

    if args.offline:
        population_source = "registry/releases.yaml (offline, no live verification)"
    else:
        if not token:
            sys.stderr.write(
                "ERROR: a token is required to read the live organisation. Set ORG_REPOS_TOKEN, "
                "GH_TOKEN or GITHUB_TOKEN, or pass --offline.\n"
            )
            return 2
        try:
            live = list_org_repos(token)
        except RuntimeError as exc:
            sys.stderr.write(f"ERROR: could not read the live organisation: {exc}\n")
            return 2
        population_source = f"live organisation {args.org} ({len(live)} repositories)"
        drift = cross_check(live, registry, releases)
        names = {r["name"] for r in live}
        declared = [entry for entry in declared if entry["name"] in names]

    if args.drift_only:
        # The drift check alone. It answers one question: does the registry
        # agree with the organisation? That is the question a change to this
        # repository can be held to.
        if args.json:
            print(json.dumps({
                "population_source": population_source,
                "repositories_total": len(live) if live else len(declared),
                "drift": drift,
                "drift_free": not drift,
            }, indent=2))
        else:
            print(f"population: {population_source}")
            if drift:
                print()
                print("Registry drift against the live organisation:")
                for finding in drift:
                    print(f"  - {finding}")
                print()
                print(f"FAILED: {len(drift)} drift finding(s)")
                return 1
            print("OK: the registry and the release plan match the live organisation")
        return 0 if not drift else 1

    rows = []
    for entry in declared:
        name = entry["name"]
        repo_dir = repos_root / name if repos_root else None
        if repo_dir and repo_dir.is_dir():
            view = LocalRepoView(repo_dir)
        else:
            live_repo = next((r for r in live if r["name"] == name), None)
            if live_repo is None:
                continue
            view = ApiView(args.org, name, live_repo.get("default_branch") or "main", token)

        results = evaluate_repository(name, view, registry, upstream)
        licence_ok, licence_detail = check_licence_posture(view)
        repo_census = census(view)
        published = repo_census["records"] + len(content_files(view))
        failed = [r for r in results if not r["ok"]]

        rows.append({
            "repository": name,
            "ok": not failed,
            "failed_criteria": [r["criterion"] for r in failed],
            "results": results,
            "licence_posture": {"ok": licence_ok, "detail": licence_detail},
            "census": {
                **repo_census,
                "published_files": published,
                "holds_published_content": published > 0,
            },
        })

    passed = sum(1 for r in rows if r["ok"])
    licence_passed = sum(1 for r in rows if r["licence_posture"]["ok"])
    met = passed == len(rows)
    posture_met = licence_passed == len(rows)
    with_content = sum(1 for r in rows if r["census"]["holds_published_content"])

    if args.json:
        print(json.dumps({
            "gate_met": met,
            "licence_posture_met": posture_met,
            "population_source": population_source,
            "repositories_total": len(rows),
            "repositories_passing": passed,
            "repositories_with_published_content": with_content,
            "criteria": list(CRITERIA),
            "drift": drift,
            "repositories": rows,
        }, indent=2))
    else:
        header = (f"{'REPOSITORY':<44} {'R':<3} {'S':<3} {'CI':<3} {'CR':<3} "
                  f"{'POS':<4} {'VAL':<4} {'REF':<4} {'LIC':<4} RESULT")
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
                f"{'ok' if row['licence_posture']['ok'] else 'MISS':<4} "
                f"{'ok' if row['ok'] else 'FAIL'}"
            )
        print()
        print(f"population: {population_source}")
        print(f"{passed} of {len(rows)} repositories satisfy all {len(CRITERIA)} criteria.")
        print(f"licence posture: {licence_passed} of {len(rows)} repositories conform.")
        print(f"completeness gate: {'MET' if met else 'NOT MET'}")
        print(
            f"content census: {with_content} of {len(rows)} repositories hold "
            "published content."
        )
        if with_content < len(rows):
            print(
                "  A green completeness verdict does not mean published content "
                "exists in every repository."
            )
        if drift:
            print()
            print("Registry drift against the live organisation:")
            for finding in drift:
                print(f"  - {finding}")
        if not met or not posture_met:
            print()
            print("Failing criteria by repository:")
            for row in rows:
                if row["ok"] and row["licence_posture"]["ok"]:
                    continue
                parts = list(row["failed_criteria"])
                if not row["licence_posture"]["ok"]:
                    parts.append("licence posture")
                print(f"  {row['repository']}: {', '.join(parts)}")
                for r in row["results"]:
                    if not r["ok"] and r["detail"]:
                        print(f"      {r['criterion']}: {r['detail']}")
                if not row["licence_posture"]["ok"] and row["licence_posture"]["detail"]:
                    print(f"      licence posture: {row['licence_posture']['detail']}")

    return 0 if (met and posture_met and not drift) else 1


if __name__ == "__main__":
    raise SystemExit(main())
