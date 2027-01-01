# Contributing

This organisation develops the Digital Employee concept as an authoritative body of work. Contributions are expected to respect that intent.

## Where to contribute

- Specification, model, catalog, templates, research programme and decision records: [`digital-employee`](https://github.com/Digital-AI-Employee/digital-employee).
- Organisation-level governance assets in this repository: raise the request as an issue in the canonical repository, because issues are disabled here.

## Change control

- Normative changes to the specification or the model require a change request (`CR-DE-*`) in the canonical repository before implementation.
- Architectural decisions are recorded as `ADR-DE-*` in the canonical repository.
- Every repository is classified in [`registry/repositories.yaml`](registry/repositories.yaml); a change that adds or retires a repository updates the registry in the same change.

## Validation

Every repository runs validation CI from its first commit, by calling the organisation's shared reusable validation workflow. That workflow runs the repository's own validators, if it has any, and then checks the repository against the organisation's conformance rules from the organisation's own copy of the checker. The canonical repository runs the `validate`, `organisation` and `conformance` jobs on every pull request and on pushes to `main`.

## Labels

The label scheme is defined in [`registry/labels.md`](registry/labels.md) and applied consistently across repositories.

## Licensing

Content is published under Apache-2.0, with a NOTICE file in the organisation's house form. Software is published under MIT: a subtree that carries source code carries its own licence in that subtree.
