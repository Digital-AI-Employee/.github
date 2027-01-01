# CR-ORG-001 - Extend the completeness gate to the live organisation

**Status:** closed by implementation, 2027-01-01
**Owner:** Emmanuel A. Otchere
**Author:** Emmanuel A. Otchere
**Target:** `scripts/check_org_completeness.py`, `scripts/org_conformance.py`,
`scripts/check_org_conformance.py`, `.github/workflows/reusable-validate.yml`,
`.github/workflows/org-completeness.yml`, `registry/releases.yaml`,
`registry/taxonomy.md`, `CONTRIBUTING.md`, `profile/README.md`, `LICENSE`,
`NOTICE`, `scripts/LICENSE`, `README.md`, `change-requests/CR-ORG-001.md`

## 1. Objective

Make the completeness gate read the organisation that exists rather than the
list the organisation says it has, and give the fifteen content repositories
a validation path they can actually take.

## 2. Why

The first version of the gate took its population from
`registry/releases.yaml` and its criteria from a local mirror. That has two
defects, and both of them hide failure:

1. a repository that exists in the organisation but is absent from the
   release plan is invisible to the gate, because the gate never looks;
2. a repository that is in the release plan but has been deleted from the
   organisation is still evaluated, because the gate looks at the declared
   list rather than at the organisation.

A gate that cannot see a repository cannot report on it. The gate has to
read the live organisation through the GitHub API, cross-check that population
against the registry and the release plan in both directions, and read each
repository's real content.

## 3. What was built

| | |
|---|---|
| `scripts/org_conformance.py` | The conformance rules, in one module, against a `RepoView` so that a rule behaves identically on disk and on GitHub |
| `scripts/check_org_conformance.py` | The rules applied to one repository; what every repository's CI runs |
| `scripts/check_org_completeness.py` | The rules applied to the whole organisation; the release gate |
| `reusable-validate.yml` | The shared workflow, extended to check the calling repository against the organisation's rules from the organisation's own copy of the checker |
| `org-completeness.yml` | The organisation's two organisation-wide checks, following the upstream portfolio-check pattern |
| `registry/releases.yaml` | The `.github` repository's own release-plan entry, so the population is the sixteen repositories the organisation actually holds |

## 4. The decisions

1. **One implementation of the rules.** The rules live in
   `org_conformance.py`, which both the gate and every repository's CI
   import. A repository cannot pass its own CI while failing the gate, or
   the reverse, because there is only one rule to pass or fail.
2. **The population is the live organisation.** Read through the GitHub API,
   cross-checked in both directions against the registry and the release
   plan. A repository that exists but is undeclared is a finding; a
   repository that is declared but deleted is a finding.
3. **The licence posture is reported, not smuggled in.** It is an
   organisation-wide compliance requirement, not an eighth completeness
   criterion, and it is reported on its own line so that a green criterion
   verdict is never read as a green licence verdict.
4. **The content census is reported separately.** The gate says how many
   repositories hold published content, so that a green completeness verdict
   cannot be read as "the organisation holds content in every repository".
5. **The organisation checks itself with the same rules.** The `.github`
   repository is in the population and is evaluated like any other.
6. **Drift is a per-change check; completeness is the release gate.** The
   registry is this repository's own file, so its agreement with the live
   organisation is this repository's responsibility, and a change here is held
   to it. The completeness of every repository is a property of the
   organisation rather than of any one change. Failing an unrelated change
   because a sibling repository has not yet been brought into conformance would
   be a false signal, so the completeness gate runs on a schedule and on
   demand, and the drift check runs on every change. The upstream portfolio
   check separates its own concerns the same way, and this follows it.

## 5. Impact

Governance only. The seven criteria, their labels and the accepted
conformance positions are unchanged. The gate now fails on more
repositories, because it can now see them.
