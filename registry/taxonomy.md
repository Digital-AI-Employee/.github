# Digital/AI Employee organisation taxonomy

This document is the canonical specification of the classification scheme for repositories in the Digital-AI-Employee organisation: families, lifecycle vocabulary, canonical-status vocabulary, classification rules, the split rule and the defaults for new repositories.

It mirrors the portfolio taxonomy of the upstream OpenDEA estate, so that navigation is uniform across both organisations.

## 1. Families

Repositories are classified by architectural and organizational role, not by technology, implementation language or naming convention.

| Family | Purpose |
|---|---|
| Foundation | Authoritative architectural, conceptual, semantic and metamodel foundations |
| Concepts | Conceptual and exploratory models representing domains, patterns and emerging areas |
| Catalogs | Reference catalogs instantiated from or aligned with the canonical model |
| Assessment | Assessment models, assessment mechanisms, measurement and evidence assets |
| Tooling | Software supporting modeling, validation, generation, transformation, visualization or consumption |
| Applications | Demonstrations and practical realizations of the architecture |
| Governance | Governance, lifecycle, contribution, standards and organizational control assets |
| Archive | Superseded, deprecated or retired repositories retained for historical or compatibility purposes |

## 2. Classification rules

1. Every repository has exactly one primary family.
2. Every repository has a lifecycle status, an architectural role and a description.
3. Optional metadata: domain, entity, class alias, canonical status, dependencies, related repositories, documentation, featured flag.
4. Classification is independent of GitHub popularity, stars or activity ranking.
5. Classification ambiguities are recorded in this document rather than silently resolved.
6. Archive is separated from active presentation; archived repositories carry `family: archive` and `status: archived`.

## 3. Lifecycle vocabulary

| Status | Meaning |
|---|---|
| Proposed | Approved in principle; implementation not started |
| Experimental | Pre-release or exploratory; interfaces may change without notice |
| Active | Publicly maintained and evolving |
| Stable | Versioned 1.0 or later; compatibility commitments apply |
| Deprecated | Superseded; consumers should migrate |
| Archived | Read-only; retained for historical or compatibility purposes |

## 4. Canonical-status vocabulary

| Value | Meaning |
|---|---|
| Canonical | The authoritative home for its subject matter |
| Supporting | Operational or organizational support for the organisation |
| Reference | Exploratory or reference material; not normative |
| Experimental | Pre-release; classification provisional |
| Historical | Superseded; retained for reference |

Canonical status is never inferred solely from repository age or popularity.

## 5. Registry record

Minimum record (required): `name`, `family`, `status`, `role`, `canonical`, `visibility`, `description`.

Extensible fields: `entity`, `layer`, `class_alias`, `domain`, `depends_on`, `related`, `documentation`, `website`, `featured`, `deprecated_by`, `supersedes`.

The machine-readable records live in [repositories.yaml](repositories.yaml). GitHub remains the authority for the existence of a repository; the registry is the authority for its classification. The portfolio contains 15 discipline-content repositories and one organisation control-plane repository (`.github`). The control-plane repository is classified here but is not a discipline-content release candidate; its readiness is assessed separately in `releases.yaml`.

## 6. Split rule

A new repository is created only when an asset needs an independent release cadence or has an external consumer. Topic alone is never a reason to split. Until one of those two conditions holds, the asset stays inside the repository that owns it.

## 7. Defaults for new repositories

- Public visibility.
- CC BY 4.0 for content; code carries an explicit licence in its own repository.
- Validation CI from the first commit.
- A registry record added in the same change that creates the repository.

## 8. Authority boundaries

- `digital-employee` is the sole normative home for the Digital Employee definition, specification, core model and CR-DE/ADR-DE change control.
- `digital-employee-governance` owns institution-level governance frameworks, policies, accountability and oversight. It does not take ownership of CR-DE or ADR-DE.
- `digital-employee-standards` owns standards-development policy and process, publication classes, public review, approval procedures, release coordination and maintenance. It does not become a competing home for the Digital Employee specification or core model.
- `.github` is the organisation control plane for shared policies, workflows, repository classification and release coordination. It is not a normative authority for discipline concepts.

## 9. Non-goals

This taxonomy does not rename, move, archive or change ownership of repositories, does not alter repository content, and does not establish semantic authority for repository artifacts.
