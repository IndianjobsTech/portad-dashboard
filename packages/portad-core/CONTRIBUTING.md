# Contributing to PortaD

Thanks for contributing. PortaD includes a core/CLI repository and a separate dashboard repository. Check the repository README and organization operating model before starting.

## Before coding
1. Find or open an issue; agree on acceptance criteria before substantial work.
2. Confirm the repository/component, priority, size, dependencies, and owner.
3. For first-time contributors, pair with a named mentor on unfamiliar or high-risk areas.
4. Never use production exports, credentials, access tokens, or real personal data in fixtures or logs.

## Development workflow
1. Create a focused branch: `feat/123-short-description`, `fix/123-short-description`, or `docs/123-short-description`.
2. Keep changes small and scoped to one issue.
3. Add/update tests with the change. For migration paths, consider malformed input, duplicates, interruption, retries, partial failure, and reconciliation.
4. Run the repository's documented lint, test, and build commands. Report commands that could not be run; never represent unrun checks as passing.
5. Update docs, examples, compatibility notes, and runbooks where behavior changes.
6. Open a PR using the template and link the issue. Request the appropriate reviewer/mentor.
7. Respond to review feedback and keep the PR current. Merge only after required checks and approvals pass.

## Review principles
- Correctness and data integrity before speed or feature count.
- Errors must be actionable and safe; avoid logging secrets or full sensitive payloads.
- Backward compatibility and failure recovery must be explicit for package/API changes.
- CI passing is necessary but not sufficient; reviewers assess design, tests, risks, and maintainability.
- Explain review feedback constructively, especially for new contributors.

## Commit and PR scope
Prefer one logical change per PR. Do not combine unrelated formatting, dependency upgrades, or refactors with behavior changes. Dependency changes require a rationale, compatibility review, and lockfile updates.

## Questions and support
Use repository issues for actionable bugs/tasks. Use Discussions for open-ended design questions only if enabled for the repository. Security reports must follow `SECURITY.md`, not a public issue.
