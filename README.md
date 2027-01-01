# Digital-AI-Employee organisation governance

This repository holds the organisation's governance assets: the repository
classification registry, the release plan and the completeness gate that
enforces it, the label scheme, the taxonomy that governs all three, and the
shared reusable validation workflow that every repository's CI calls.

## Scope

**In scope.** Organisation-level governance. How the organisation's sixteen
repositories are classified, what states they are in, what a release requires
before it may be cut, and the rules that every repository is validated
against.

**Out of scope.** The Digital Employee concept, its specification, its model
and its catalogue. Those live in `Digital-AI-Employee/digital-employee`, the
canonical repository, and are not restated or duplicated here.

**Out of scope.** The content of any content repository. Each repository holds
its own content. This repository holds the rules that govern them, and the
gate that checks they are obeyed.

## Inbound references

The fifteen content repositories this repository governs. Each is classified
in `registry/repositories.yaml` and gated by `scripts/check_org_completeness.py`.

- `Digital-AI-Employee/digital-employee` - the canonical concept repository
- `Digital-AI-Employee/digital-employee-reference-architecture` - the reference architecture
- `Digital-AI-Employee/digital-employee-organisational-model` - organisational concepts
- `Digital-AI-Employee/digital-employee-workforce-model` - workforce composition
- `Digital-AI-Employee/digital-employee-research` - the research programme
- `Digital-AI-Employee/digital-employee-role-catalog` - the role catalogue
- `Digital-AI-Employee/digital-employee-skill-catalog` - the skill catalogue
- `Digital-AI-Employee/digital-employee-pattern-catalog` - the pattern catalogue
- `Digital-AI-Employee/digital-employee-conformance` - conformance requirements
- `Digital-AI-Employee/digital-employee-maturity` - maturity models
- `Digital-AI-Employee/digital-employee-toolkit` - practical tooling
- `Digital-AI-Employee/digital-employee-reference-implementation` - the worked instance
- `Digital-AI-Employee/digital-employee-demonstrators` - experimental demonstrators
- `Digital-AI-Employee/digital-employee-governance` - institutional governance
- `Digital-AI-Employee/digital-employee-standards` - standards publication

## Outbound references

- `technehub-labs/.github` - the upstream organisation's governance repository,
  whose house pattern for the registry and the portfolio check this repository
  follows
- `technehub-labs/dea-governance` - the upstream governance tooling and policy
  machinery, and the source of the pinned upstream catalogue identities
- `technehub-labs/dea-metamodel` - the upstream metamodel the canonical
  repository conforms to

## The completeness gate

`scripts/check_org_completeness.py` is the release gate. It reads the live
organisation through the GitHub API rather than a declared list, cross-checks
that population against `registry/repositories.yaml` and
`registry/releases.yaml` in both directions, and evaluates every repository
it finds against the seven completeness criteria, the organisation's licence
posture, and a content census that is reported separately from the criteria.

The rules themselves live in `scripts/org_conformance.py`. The same module is
run by every repository's CI, through the shared reusable workflow
`.github/workflows/reusable-validate.yml`, and by the organisation gate. There
is one implementation of the rules, so a repository cannot pass its own CI
while failing the gate, or the reverse.

### Two checks, two different questions

`.github/workflows/org-completeness.yml` runs two organisation-wide checks,
and they are not the same check.

**Registry drift** is blocking, and runs on every change to the registry or
the gate. It asks one question: does the registry agree with the organisation?
The registry is this repository's own file, so its agreement with the
organisation is this repository's responsibility, and a change here is held
to it.

**Completeness** is the release gate, and runs on a schedule and on demand.
It asks whether every repository satisfies all seven criteria. That is a
property of the organisation rather than of any one change, so failing an
unrelated change because a sibling repository has not yet been brought into
conformance would be a false signal. The upstream organisation's portfolio
check separates its own concerns the same way.

## Governance

- **Validation.** `.github/workflows/validate.yml` calls the shared reusable
  validation workflow, which runs this repository's own validators and then
  checks this repository against the organisation's conformance rules.
- **Organisation gate.** `.github/workflows/org-completeness.yml` runs the
  completeness gate against the live organisation.
- **Change requests.** `change-requests/CR-*.md`.
- **Licence.** Content is Apache-2.0 with a NOTICE file in the organisation's
  house form. The subtree carrying the gate and the checker carries its own
  MIT licence.
