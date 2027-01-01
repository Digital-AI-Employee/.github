#!/usr/bin/env python3
"""Negative tests for the organisation's conformance rules.

A gate that cannot fail is not a gate. This test builds a conforming
repository in a temporary directory, confirms that the rules accept it, and
then breaks one thing at a time and confirms that the rules reject it, and
reject only it.

Each case names the criterion the broken repository is expected to fail, so a
failure of the test is a failure of the specific rule it exercises rather
than of the harness.

Usage:
    python3 scripts/test_org_conformance.py
"""

from __future__ import annotations

import copy
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from org_conformance import (  # noqa: E402
    CRITERIA,
    LocalRepoView,
    check_licence_posture,
    evaluate_repository,
)

APACHE = """\
Apache License
                           Version 2.0, January 2004
                        http://www.apache.org/licenses/

   TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION
"""

NOTICE = """\
TechNeHub Labs - Digital-AI-Employee/example
Copyright 2026 TechNeHub Labs

Licensed under the Apache License, Version 2.0 (the "License");

---

## Attribution

This repository is part of the TechNeHub Labs Digital Enterprise Architecture
(DEA) open reference framework.

## Third-party attributions

None.
"""

README = """\
# Example

A repository that satisfies the organisation's conformance rules.

## Scope

**In scope.** Everything this repository is for.

## Inbound references

- `Digital-AI-Employee/digital-employee` - the canonical repository

## Outbound references

- `Digital-AI-Employee/other` - a sibling
"""

WORKFLOW = """\
name: validate

on:
  push:
    branches: [main]
  pull_request:

jobs:
  validate:
    uses: Digital-AI-Employee/.github/.github/workflows/reusable-validate.yml@main
"""

CR = """\
# CR-EXAMPLE-001 - Establish the shell

**Status:** closed by implementation, 2027-01-01
**Owner:** Emmanuel A. Otchere
"""

EXAMPLE_RECORD = {
    "name": "example",
    "family": "concepts",
    "status": "proposed",
    "role": "An example repository",
    "canonical": "canonical",
    "visibility": "public",
    "conformance_position": "reference",
    "description": "An example.",
    "depends_on": ["Digital-AI-Employee/digital-employee"],
}

OTHER_RECORD = {
    "name": "other",
    "family": "concepts",
    "status": "proposed",
    "role": "Another repository",
    "canonical": "canonical",
    "visibility": "public",
    "conformance_position": "reference",
    "description": "Another.",
}

UPSTREAM = {"urn:opendea:catalog:roles"}


def registry() -> dict:
    return {"repositories": [copy.deepcopy(EXAMPLE_RECORD), copy.deepcopy(OTHER_RECORD)]}


def build(root: Path) -> None:
    """Build a repository that satisfies every criterion."""
    (root / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
    (root / "change-requests").mkdir(parents=True, exist_ok=True)
    (root / "README.md").write_text(README, encoding="utf-8")
    (root / "LICENSE").write_text(APACHE, encoding="utf-8")
    (root / "NOTICE").write_text(NOTICE, encoding="utf-8")
    (root / ".github" / "workflows" / "validate.yml").write_text(WORKFLOW, encoding="utf-8")
    (root / "change-requests" / "CR-EXAMPLE-001.md").write_text(CR, encoding="utf-8")


def failing_criteria(root: Path, reg: dict) -> set[str]:
    results = evaluate_repository("example", LocalRepoView(root), reg, set(UPSTREAM))
    return {r["criterion"] for r in results if not r["ok"]}


# Each case breaks one thing. The tuple is the set of criteria the broken
# repository must fail, and the function that breaks it.
#
# The expectations are exact sets, not just membership. A case that breaks
# more than it says is as much a failure as a case that breaks less: a rule
# that fails for an unintended reason is a rule that is testing something
# other than what it claims to test.
#
# Removing the registry record legitimately fails two criteria, because the
# conformance position is read from that record and goes with it.

def break_scope(root: Path, reg: dict) -> None:
    (root / "README.md").write_text("# Example\n\nNo scope here.\n", encoding="utf-8")


def break_scope_references(root: Path, reg: dict) -> None:
    (root / "README.md").write_text(
        README.replace("`Digital-AI-Employee/digital-employee`", "the concept"),
        encoding="utf-8",
    )


def break_ci(root: Path, reg: dict) -> None:
    (root / ".github" / "workflows" / "validate.yml").unlink()


def break_cr(root: Path, reg: dict) -> None:
    (root / "change-requests" / "CR-EXAMPLE-001.md").write_text(
        "# CR-EXAMPLE-001\n\n**Status:** open\n", encoding="utf-8"
    )


def break_registry(root: Path, reg: dict) -> None:
    reg["repositories"] = [r for r in reg["repositories"] if r["name"] != "example"]


def break_position(root: Path, reg: dict) -> None:
    for record in reg["repositories"]:
        if record["name"] == "example":
            record["conformance_position"] = "invented"


CRITERION_CASES = (
    (frozenset({"scope stated"}), break_scope),
    (frozenset({"scope stated"}), break_scope_references),
    (frozenset({"shared CI"}), break_ci),
    (frozenset({"CR governed"}), break_cr),
    (frozenset({"registry record", "conformance position"}), break_registry),
    (frozenset({"conformance position"}), break_position),
)


def break_root_licence(root: Path) -> None:
    (root / "LICENSE").write_text("Creative Commons Attribution 4.0 International\n", encoding="utf-8")


def break_notice(root: Path) -> None:
    (root / "NOTICE").write_text(
        "TechNeHub Labs - Digital-AI-Employee/example\nCopyright 2026\n", encoding="utf-8"
    )


def break_software_licence(root: Path) -> None:
    (root / "scripts").mkdir(exist_ok=True)
    (root / "scripts" / "validate.py").write_text("print('x')\n", encoding="utf-8")


LICENCE_CASES = (
    ("root licence", break_root_licence),
    ("NOTICE form", break_notice),
    ("software subtree licence", break_software_licence),
)


def main() -> int:
    failures: list[str] = []

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        good = base / "good"
        build(good)

        # The baseline: a conforming repository passes every criterion and
        # the licence posture.
        failed = failing_criteria(good, registry())
        if failed:
            failures.append(f"the conforming repository failed: {sorted(failed)}")
        licence_ok, licence_detail = check_licence_posture(LocalRepoView(good))
        if not licence_ok:
            failures.append(
                f"the conforming repository failed the licence posture: {licence_detail}"
            )

        # Each broken variant fails exactly the criteria it breaks.
        for index, (expected, break_it) in enumerate(CRITERION_CASES):
            repo = base / f"case{index}"
            shutil.copytree(good, repo)
            reg = registry()
            break_it(repo, reg)
            failed = failing_criteria(repo, reg)
            if failed != set(expected):
                failures.append(
                    f"breaking {sorted(expected)} produced failures {sorted(failed)}"
                )

        # The licence posture fails on its own terms.
        for index, (name, break_it) in enumerate(LICENCE_CASES):
            repo = base / f"licence{index}"
            shutil.copytree(good, repo)
            break_it(repo)
            ok, _ = check_licence_posture(LocalRepoView(repo))
            if ok:
                failures.append(f"a broken {name} passed the licence posture")

    print(f"criteria: {len(CRITERIA)}")
    print(f"criterion cases: {len(CRITERION_CASES)}")
    print(f"licence cases: {len(LICENCE_CASES)}")
    if failures:
        print()
        for failure in failures:
            print(f"FAILED: {failure}")
        print(f"FAILED: {len(failures)} problem(s)")
        return 1
    print("OK: the conformance rules accept a conforming repository and reject every broken one")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
