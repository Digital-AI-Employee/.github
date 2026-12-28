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

Every repository runs validation CI from its first commit. The canonical repository runs the `validate` and `conformance` jobs on every pull request and on pushes to `main`.

## Labels

The label scheme is defined in [`registry/labels.md`](registry/labels.md) and applied consistently across repositories.

## Licensing

Content is published under CC BY 4.0 unless a repository states otherwise. Code carries an explicit licence in its own repository.
