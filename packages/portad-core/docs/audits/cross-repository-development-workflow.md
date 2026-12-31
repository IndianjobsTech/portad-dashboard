# PortaD - Cross-Repository Development Workflow Audit

Task: Issue #15 - Task 001: Establish Cross-Repository Development Workflow
Primary coordination issue: IndianjobsTech/PortaD#14
Dashboard coordination issue: IndianjobsTech/portad-dashboard#27
Repositories: IndianjobsTech/PortaD (Core/CLI) and IndianjobsTech/portad-dashboard (Dashboard)
Status: Consolidated audit draft - ready for maintainer review

---

## 1. Executive Summary

This audit reviews the development and collaboration workflow across the PortaD Core/CLI and Dashboard repositories.

The review covers repository structure, architecture, local development environments, Git practices, contribution guidelines, CI/CD workflows, testing, cross-repository dependencies, ownership, mentorship, documentation gaps, and risks.

The report separates completed audit work, historical evidence, and items requiring authorized maintainer verification. It does not claim that unverified GitHub settings have been configured or that identified technical issues have been fixed.

## 2. Scope and Objectives

### 2.1 Core/CLI repository

Repository: IndianjobsTech/PortaD

Reviewed:
- Repository structure and architecture.
- Python development environment and dependency management.
- CLI, API, adapter, validation, transformation, and reporting components.
- Git branching and contribution practices.
- CI/CD workflow and test configuration.

### 2.2 Dashboard repository

Repository: IndianjobsTech/portad-dashboard

Reviewed:
- Frontend and backend repository structure.
- Node.js, npm, and Python backend requirements.
- Frontend and backend architecture.
- API and authentication integration.
- Git branching and contribution practices.
- CI/CD workflow and test configuration.

### 2.3 Cross-repository review

Reviewed:
- Responsibilities of Core/CLI and Dashboard.
- Integration points and package dependencies.
- Shared development and pull request workflow.
- Ownership, reviewers, and fresher mentorship.
- Documentation gaps, risks, and recommendations.

## 3. Repository Overview

### 3.1 PortaD Core/CLI

Core is a local-first toolkit for exporting, validating, transforming, and migrating data between supported SaaS platforms.

Technologies and components reviewed:
- Python.
- uv dependency management.
- Command-line interface.
- FastAPI backend.
- Source and target adapters.
- Adapter SDK and registry.
- Validation and transformation.
- Storage and reporting.
- Automated tests.

The reviewed architecture includes Notion source and Huly target adapters.

### 3.2 PortaD Dashboard

Dashboard provides the web-based user experience for PortaD.

Frontend technologies:
- Next.js 16.
- React 19.
- TypeScript.
- Tailwind CSS 4.
- Firebase Authentication.
- Vitest.
- Playwright.

Backend technologies:
- Python.
- FastAPI.
- Firebase Admin SDK.
- Pydantic Settings.
- uv.
- Core package integration.

The repository contains both frontend and backend components. Documentation describing it as frontend-only should be updated.

## 4. Local Development Environment Audit

| Area                       |    Core/CLI        |     Dashboard |
|--------------------------- | ---                               |---|
| Languages                  | Python             | TypeScript, JavaScript, and Python backend |
| Dependency manager         | uv                 | npm and uv |
| Local runtime reviewed     | Python 3.12.10     | Node.js 22.24.0 |
| Backend Python requirement | Core documentation reviewed: Python 3.12 or later | Backend project configuration: Python 3.14 or later |
| Package configuration      | pyproject.toml | package.json and backend pyproject.toml |
| Lock files                 | uv.lock | package-lock.json |
| Testing tools              | pytest | Vitest, Playwright, and backend pytest definitions |
| Linting tools              | Ruff | ESLint and Ruff for backend |

Findings:
- Core dependency synchronization using uv sync completed successfully during the earlier local review.
- Core Ruff and mypy checks passed during the earlier local verification.
- Dashboard frontend uses Node.js 22 and npm.
- Dashboard backend declares Python 3.14 or later.
- The reviewed local Python environment contains Python 3.12.10.
- Dashboard backend dependency installation and complete backend test execution were not established during this audit.

## 5. Architecture and Cross-Repository Integration

The Core/CLI repository owns migration and provider integration functionality. The Dashboard provides the user interface and communicates with backend API endpoints.

Reviewed integration points:
1. Dashboard frontend-to-backend API communication.
2. Firebase authentication and token verification.
3. Backend adapter capability discovery.
4. Core adapter registry integration.
5. Provider metadata returned through the capabilities endpoint.
6. Compatibility information exposed through API functionality.
7. Migration workflow and package handling responsibilities.

The Dashboard backend imports all_adapters() from the Core package to retrieve adapter metadata.

Reviewed capabilities endpoint: /api/v1/capabilities

Responsibility boundary:
- Core owns migration logic, provider behavior, validation, and data integrity.
- Dashboard owns presentation, user workflows, and API integration.
- Dashboard should not promise Core functionality that has not been implemented or verified.

## 6. Git Branching and Pull Request Workflow

Contribution documentation in both repositories was reviewed.

Documented practices include:
- Create focused branches for individual tasks.
- Use descriptive branch names.
- Follow documented commit conventions.
- Link pull requests to relevant issues.
- Keep changes small and reviewable.
- Include tests and documentation updates where appropriate.
- Obtain appropriate review before merging.
- Do not commit credentials or sensitive configuration.
- Verify CI results before merge.

The exact branch protection rules and approval requirements enforced by GitHub remain subject to maintainer verification.

## 7. CI/CD and Testing Audit

### 7.1 Core/CLI

The inspected Core CI workflow includes:
- uv dependency synchronization.
- Ruff lint checks.
- mypy type checks.
- Playwright Chromium installation.
- pytest execution.

Earlier local verification recorded:
- 185 tests passed.
- Ruff check passed.
- mypy reported no issues in 46 source files.

These are historical local results. They do not establish the current remote CI result or prove that checks are required for merging.

### 7.2 Dashboard

The inspected Dashboard CI workflow includes:
- npm ci.
- Playwright Chromium installation.
- npm test.
- npm run lint.
- npm run build.
- npm run test:e2e.

The workflow definition was reviewed. A fresh complete execution of every check was not established during this audit.

### 7.3 Dashboard backend CI coverage

The inspected Dashboard CI workflow contains a frontend CI job. A separate backend test job was not found in that workflow.

Backend test definitions exist, but their execution through the inspected CI workflow has not been established.

### 7.4 Required status checks

The existence of CI workflow definitions does not prove that their checks are mandatory before merging. Required status checks and branch protection must be verified by an authorized maintainer in GitHub repository settings.

## 8. Technical Findings and Risks

| ID | Finding | Evidence and impact | Recommended follow-up |
|---|---|---|---|
| F-01 | Dashboard backend Python requirement mismatch | Backend requires Python 3.14 or later. Reviewed local environment has Python 3.12.10. | Align local setup guide and developer environment with the declared requirement. |
| F-02 | Dashboard backend syntax error | py_compile reported that multiple exception types must be parenthesized in security/dependencies.py. | Raise a separate backend fix task and obtain maintainer review. |
| F-03 | Dashboard backend CI coverage gap | No separate backend test job was found in the inspected Dashboard CI workflow. | Review adding backend verification to CI through an approved change. |
| F-04 | Outdated Dashboard contribution documentation | CONTRIBUTING.md describes the repository as frontend-only although a backend directory exists. | Update documentation to cover frontend and backend responsibilities. |
| F-05 | Engineering workflow documentation gap | Documented CI process does not fully reflect the inspected workflow. | Align engineering documentation with actual CI configuration. |
| F-06 | CODEOWNERS not found | No CODEOWNERS file was found in the reviewed local checkout. | Confirm ownership and valid GitHub handles before introducing CODEOWNERS. |
| F-07 | Windows filename case collision | Two tracked pull request template paths differ only by letter case. | Review the naming conflict and use a case-sensitive checkout for safe verification. |

No code fixes or repository configuration changes were made as part of this audit.

## 9. Ownership and RACI Responsibility Matrix

RACI definitions:
- R - Responsible: Performs the work.
- A - Accountable: Ultimately answerable for the result.
- C - Consulted: Provides input.
- I - Informed: Receives updates.

The following is a proposed role-based matrix. It is not an approved assignment of named people.

| Activity | Product owner | Technical lead | Developer | Reviewer | Security owner |
|---|---|---|---|---|---|
| Requirement approval | A | C | I | I | C |
| Architecture decisions | C | A | R | C | C |
| Development | I | A | R | C | I |
| Code review | I | A | C | R | C |
| Security verification | I | C | R | C | A |
| Release approval | A | R | I | C | C |

Ownership confirmations required:
- Named product owner.
- Named technical lead or release captain.
- Named security and privacy owner.
- Named quality owner.
- Backup owner.
- Dashboard and Core reviewers.
- Fresher mentor and reviewer assignments.

Do not associate individual names with these roles until the project owner confirms the assignments.

## 10. Documentation Review

Core/CLI documentation reviewed:
- README.
- CONTRIBUTING.md.
- CI workflow.
- Architecture and adapter documentation.
- Existing Core audit documentation.

Dashboard documentation reviewed:
- README.
- CONTRIBUTING.md.
- Engineering workflow.
- Organization operating model.
- Fresher mentoring guidance.
- Pull request template.
- CI workflow.
- Existing Dashboard baseline audit.

Documentation gaps identified:
1. Dashboard frontend-only description needs updating.
2. Dashboard engineering workflow needs CI documentation updates.
3. Backend Python 3.14 requirement should be clearly documented.
4. Backend CI and test responsibilities need clarification.
5. Ownership and reviewer assignments need confirmation.
6. Cross-repository release coordination needs explicit documentation.
7. CODEOWNERS requirements need confirmation.

## 11. Cross-Repository Coordination Review

Primary coordination issue: IndianjobsTech/PortaD#14 - Organization setup: configure cross-repository delivery controls.

Dashboard coordination issue: IndianjobsTech/portad-dashboard#27 - Adopt the shared PortaD organization delivery workflow.

Dashboard child issues:

| Issue | Description | Status from supplied issue information |
|---|---|---|
| #60 | Decide the project ownership model | Open |
| #62 | Standardize milestones and labels | Open |
| #63 | Add issues and pull requests from both repositories to one project | Open |
| #64 | Verify Dashboard branch protection, required checks, and security settings | Open |

The Dashboard parent issue references checklist item #61, while its linked child issues are #60, #62, #63, and #64. This tracking discrepancy requires reconciliation.

The PortaD Delivery project and sprint trackers are referenced in the coordination issues. Actual project ownership, native milestone configuration, and issue and pull request inclusion require verification.

Public repository visibility does not establish GitHub Organization ownership.

## 12. Security and Governance Audit

The following settings require authorized maintainer verification:
- Default branch protection.
- Required pull request approval.
- Required CI status checks.
- Force push restrictions.
- Branch deletion restrictions.
- Dependabot alerts.
- Secret scanning.
- Push protection.
- Dependency security updates.
- Private vulnerability reporting.
- Repository permissions.
- CODEOWNERS configuration.

Historical Dashboard evidence from the November 10 update in Issue #27:
- No configured rulesets were visible to the contributor.
- Recent CI runs were reported as successful.
- A SECURITY.md policy existed.
- The Report a vulnerability option was visible.
- Required status check enforcement was not confirmed.
- Additional maintainer-level verification was needed.
- No repository settings were changed.

The existence of SECURITY.md and a visible vulnerability reporting option does not independently prove that private vulnerability reporting is enabled.

Core and Dashboard security settings must be verified separately.

## 13. Recommendations

| Area | Recommendation |
|---|---|
| Backend environment | Align local setup documentation with the Python 3.14 requirement. |
| Backend syntax error | Raise a separate approved fix task. |
| Backend CI | Review adding backend verification to CI. |
| Documentation | Update contribution and engineering guides. |
| Ownership | Confirm named owners and backups. |
| Mentorship | Assign a reviewer and mentor to each active fresher task. |
| Branch protection | Obtain maintainer verification. |
| Security | Verify controls independently in both repositories. |
| GitHub Project | Confirm project ownership and configuration. |
| Milestones and labels | Verify consistency across both repositories. |
| Issue tracking | Reconcile the #61 checklist reference in Dashboard Issue #27. |

## 14. Deliverable Completion Summary

| Issue #15 deliverable | Audit result |
|---|---|
| Repository overview and architecture summary | Prepared |
| Local development setup review | Prepared |
| Git branching, commit, and PR workflow | Reviewed |
| CI/CD verification report | Workflow definitions reviewed; current execution evidence pending |
| Cross-repository dependency documentation | Prepared |
| Ownership and code review responsibility matrix | Proposed; named assignments pending |
| Risks and documentation gaps | Identified |
| Recommendations | Prepared |

## 15. Pending Maintainer Confirmations

1. Verify branch protection and required CI checks on both repositories.
2. Verify security settings independently for Core and Dashboard.
3. Confirm PortaD Delivery project ownership and configuration.
4. Verify native milestones and standardized labels.
5. Confirm that issues and pull requests from both repositories are included in the project.
6. Confirm named product, technical, security, quality, and release owners.
7. Confirm reviewer, backup, and fresher mentorship assignments.
8. Confirm CODEOWNERS requirements and valid GitHub handles.
9. Confirm the Dashboard backend CI coverage plan.
10. Reconcile the Dashboard Issue #27 checklist reference.

## 16. Final Audit Status

Completed within the audit scope:
- Core/CLI repository reviewed.
- Dashboard repository reviewed.
- Architecture and integration points documented.
- Local environments reviewed.
- Git and contribution guidelines reviewed.
- CI workflow definitions inspected.
- Testing strategy reviewed.
- Technical and documentation gaps identified.
- Risks and recommendations documented.
- Maintainer confirmation requirements consolidated.

Pending external verification:
- Authorized GitHub settings verification.
- Named ownership and mentorship confirmation.
- Final project and milestone configuration evidence.
- Maintainer review and acceptance.

## 17. Conclusion and Handover

The cross-repository development workflow audit has been consolidated into one report covering PortaD Core/CLI and Dashboard.

The report records the work completed, technical observations, development workflow, integration points, documentation gaps, risks, recommendations, and remaining maintainer confirmations.

The audit documentation is ready for maintainer review and can be shared with project leadership.

Proposed repository path:
docs/audits/cross-repository-development-workflow.md

Related issue: IndianjobsTech/PortaD#15

Final status: Audit documentation prepared - awaiting maintainer review and outstanding confirmations.
