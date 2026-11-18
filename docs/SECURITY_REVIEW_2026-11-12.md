# PortaD Security Review Report

**Review date:** 2026-11-12  
**Repository:** PortaD  
**Review type:** Static security review and remediation follow-up

## 1. Executive Summary

The review identified two medium-severity security issues:

1. **Notion attachment download SSRF:** Arbitrary attachment URLs and redirects could cause the Notion client to request internal or otherwise non-public services.
2. **Huly attachment path traversal:** A package-provided attachment filename could resolve outside the package attachments directory during import.

Both findings were addressed through code changes and regression tests.

The remediation introduces host restrictions, DNS address checks, redirect validation, attachment path containment checks, and symlink rejection.

Some residual hardening concerns remain, particularly around DNS resolution and filesystem race conditions. These limitations are documented below. The fixes should therefore be considered mitigations with additional hardening opportunities, rather than proof that every possible attack path has been eliminated.

## 2. Findings

| # | Severity | Component | Original vulnerable lines | Finding |
|---|---|---|---|---|
| 1 | MEDIUM | Notion client | `client.py:191-194` (pre-remediation) | Unrestricted attachment URL fetching and redirects could enable SSRF. |
| 2 | MEDIUM | Huly adapter | `adapter.py:586-587` (pre-remediation) | Attachment filename fallback could permit path traversal. |

### 2.1 Notion attachment download — SSRF

**Original evidence (pre-remediation)**

`NotionClient.download` previously requested the supplied attachment URL with automatic redirect following.

Relevant data flow:

- Attachment URLs originate from Notion block content (`blocks.py:119-125`).
- Attachment URLs can also originate from Notion properties (`properties.py:172-177`).
- The Notion adapter invokes the downloader (`adapter.py:611`).
- The downloaded response body is written into the export package.

**Risk**

If a collaborator can influence attachment content that a user exports, they may be able to cause the client to request internal or otherwise non-public services.

**Remediation implemented**

The download implementation now:

- Requires HTTPS.
- Restricts downloads to explicitly approved media hostnames.
- Rejects URL credentials and unsupported ports.
- Checks DNS results and rejects non-public IP addresses.
- Disables automatic redirect following.
- Validates every redirect destination before making the next request.
- Limits the number of redirects.
- Does not explicitly attach the Notion API bearer token to media download requests.

**Residual hardening concern**

DNS validation and the subsequent HTTP connection use separate hostname-resolution operations. The implementation checks the result of `socket.getaddrinfo`, but HTTPX independently resolves the hostname when establishing its connection.

This leaves a potential DNS time-of-check/time-of-use gap. The current implementation provides useful defense-in-depth but does not guarantee that the actual connection uses the exact IP address that was checked.

Further hardening could bind the validated address to the actual connection while preserving correct TLS hostname verification.

### 2.2 Huly attachment fallback — path traversal

**Original evidence (pre-remediation)**

The original fallback joined a package-provided filename to the package attachments directory without enforcing resolved-path containment.

Relevant data flow:

- The attachment filename is obtained during Huly import (`adapter.py:281`).
- The selected attachment is copied into the generated workspace (`adapter.py:426`).
- The original fallback was located around `adapter.py:586-587`.

**Risk**

A crafted filename such as `../../sensitive.txt` could resolve outside the attachments directory.

If the ID-based payload was absent and a user imported the crafted package, the importer could read and copy a file accessible to that user.

**Remediation implemented**

The updated `_find_binary` implementation:

- Rejects a missing or symlinked attachments directory.
- Resolves the attachments directory and checks its expected location.
- Searches attachment IDs without interpreting them as glob patterns.
- Rejects symlinked candidate files.
- Requires candidate files to resolve directly inside the attachments directory.
- Rejects fallback filenames containing path separators or path components.
- Returns no attachment when the candidate fails the containment checks.

**Residual hardening concern**

Path validation and the later file-copy operation are separate filesystem operations.

A concurrent filesystem change could theoretically replace an entry after validation but before `shutil.copyfile` reads it. This is a potential time-of-check/time-of-use race.

The current implementation reduces the risk but does not make attachment lookup and copying atomic.

## 3. Review Coverage

The review covered:

1. Security package and unit tests.
2. Notion authentication and export:
   - Client
   - Adapter
   - Blocks
   - Properties
3. Huly import and reading:
   - Adapter
   - Reader
4. Package and filesystem safety:
   - Package
   - Checksums
   - Loader
5. Checkpoint and recovery code and tests.
6. API, CLI, reporting, and SDK directories.
7. Relevant tests, dependency manifests, and CI workflow.

No additional findings were reported in the credential-redaction implementation, Huly reader and YAML parsing, package writing, checksum handling, checkpoint/recovery, API, CLI, reporting, SDK, dependency manifests, or CI workflow within the reviewed scope.

This does not establish that those components are free of all security issues.


## 4. Remediation Test Coverage

### Notion tests

The regression tests cover:

- Successful download from an approved media hostname.
- Rejection of an untrusted hostname.
- Rejection of a hostname resolving to a private IP.
- Rejection of HTTP URLs.
- Rejection of unsupported ports and URLs containing credentials.
- Rejection of redirects to loopback HTTP and untrusted HTTPS destinations.
- Rejection of excessive redirects.

Additional recommended tests:

- Mixed public and private DNS results.
- Successful redirects between approved media hosts.
- Missing redirect locations.

### Huly tests

The regression tests cover:

- Rejection of `../secret.txt` as a fallback filename.
- Rejection of an attachment ID containing traversal components.
- Normal attachment import and content preservation.
- Rejection of symlinked attachments directories and symlinked attachment files, where supported.

Two symlink-related tests were skipped on the Windows environment because symbolic-link creation privileges were unavailable.

Additional recommended tests:

- Symlinks pointing outside the attachments directory, including platform-specific behavior where practical.
- Race-resistant handling of filesystem changes between validation and copying.


## 5. Methodology and Limitations

The initial review was static and covered the repository working tree. It was not a formal comparison against a clean patch on the official `main` branch.

No live Notion or Huly services were exercised.

The regression tests use mocked HTTP transport and DNS responses. They verify the implemented validation logic but do not establish the behavior of every real network or filesystem configuration.

Findings describe risks under the stated attacker preconditions. Runtime configuration, operating-system behavior, and additional controls may affect exploitability.

The review is not a formal penetration test or an independent security certification.


## 6. Remediation and Validation Results

### Implemented changes

| Finding | Remediation | Review status |
|---|---|---|
| Notion SSRF | Approved media hosts, DNS checks, redirect validation | Implemented; further DNS connection hardening recommended |
| Huly path traversal | Filename validation, path containment, symlink rejection | Implemented; further filesystem race hardening recommended |

### Final validation results

The following results were recorded during the original remediation work and are retained as historical validation evidence.

| Validation | Result |
|---|---|
| Notion client tests | 19 passed |
| Huly import tests | 7 passed, 2 skipped |
| Full unit suite | 189 passed, 2 skipped |
| Ruff (`uv run ruff check .`) | Passed |
| Mypy (`uv run mypy`) | Passed; no issues in 46 source files |
| Git diff check (`git diff --check`) | Passed |

The two skipped Huly tests cover symbolic-link scenarios that could not execute because the Windows environment did not have symbolic-link creation privileges.

The full unit suite reported one third-party Starlette deprecation warning related to `httpx` and `starlette.testclient`.

These results are historical validation evidence from the original remediation work. They do not represent independent maintainer or security-review approval.

### Fresh validation — 2026-11-18

The following checks were rerun against the current security remediation branch:

**Branch:** `security/harden-notion-huly-imports`

**Implementation commit:** `8d2c331`

**Documentation commit:** `f0db36d`

| Validation | Command | Result |
|---|---|---|
| Notion client tests | `uv run pytest tests/unit/test_notion_client.py` | 19 passed |
| Huly import tests | `uv run pytest tests/unit/test_huly_import.py` | 7 passed, 2 skipped |
| Full unit suite | `uv run pytest tests/unit` | 189 passed, 2 skipped |
| Ruff | `uv run ruff check .` | Passed |
| Mypy | `uv run mypy` | Passed; no issues in 46 source files |
| Git diff check | `git diff --check` | Passed |

The two skipped tests cover symbolic-link scenarios that could not execute because the Windows environment did not have symbolic-link creation privileges.

The full unit suite reported one third-party Starlette deprecation warning related to `httpx` and `starlette.testclient`. Mypy also emitted an informational note about an untyped function in `src/portad/cli/main.py:196`; no type-checking errors were reported.

These results confirm the checks passed on the current branch on 2026-11-18. They do not establish independent security approval or eliminate the documented DNS and filesystem race conditions.



## 7. Remaining Actions

1. Consider stronger DNS-to-connection binding for Notion downloads to reduce the DNS time-of-check/time-of-use risk.
2. Consider race-resistant filesystem handling for Huly attachment copying.
3. Evaluate the remaining recommended Notion regression tests:
   - Mixed public and private DNS results.
   - Successful redirects between approved media hosts.
   - Missing redirect locations.
4. Obtain an independent maintainer or security reviewer assessment of the findings and implemented mitigations.
5. Assign owners and review dates for accepted residual risks.
6. Confirm the Issue #6 acceptance criteria and record formal sign-off or explicit NO-GO blockers.

The security implementation is recorded in commit `8d2c331`. The final security review documentation is recorded in commit `f0db36d`.

Both commits are present on `origin/security/harden-notion-huly-imports`. The local branch and remote tracking branch were verified at the same commit (`f0db36d`) on 2026-11-18.


## 8. Issue #6 Acceptance Assessment

The review and initial remediation work provide evidence toward the Core Issue #6 security objectives.

However, the following acceptance conditions still require confirmation:

- Complete threat-model documentation and review of residual risks.
- Regression coverage for the additional security cases.
- Confirmation that no known secret leakage exists in the tested paths.
- Confirmation that high- and critical-severity credential or untrusted-input issues are addressed before pilot.
- Security reviewer sign-off or explicit NO-GO blockers, with owners and revisit dates.

**Current assessment:** The two identified medium-severity findings have received code-level mitigations. Issue #6 should not yet be declared fully accepted or closed solely on the basis of these changes.
