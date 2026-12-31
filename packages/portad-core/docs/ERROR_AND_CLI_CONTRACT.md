# PortaD Error and CLI Contract

**Status:** Draft for maintainer review
**Related work:** Core issue #5

## 1. Purpose and boundary

This document records current SDK exception and CLI behavior. It does not amend the v0.1 package specification.

The package specification's §14 failure record is package-level metadata, including `code`, `provider`, `operation`, `object_id`, `source_id`, `retryable`, `message`, `attempt` and `max_attempts`. It is not the current Python SDK exception schema and is not a CLI exit-code definition. The architecture review's richer adapter error shape is a proposal, not the current SDK exception contract.

Keep three namespaces distinct:
- package failure-record codes and fields;
- Python SDK/provider exception types and codes;
- process exit codes returned by CLI commands.

## 2. Current SDK exception hierarchy

| Exception | Code | Guide's intended use |
|---|---|---|
| `AdapterError` | `ADAPTER_ERROR` | General adapter failure |
| `AdapterConfigError` | `ADAPTER_CONFIG` | Missing token, invalid path or option |
| `AdapterNotFoundError` | `ADAPTER_NOT_FOUND` | Unknown provider; also `KeyError` compatible |
| `DuplicateAdapterError` | `ADAPTER_DUPLICATE` | Duplicate registration |
| `UnsupportedOperation` | `ADAPTER_UNSUPPORTED` | Unsupported feature or direction |
| `AdapterExportError` | `ADAPTER_EXPORT` | Source failure while writing package |
| `AdapterImportError` | `ADAPTER_IMPORT` | Target failure while consuming package |

The current base exception stores `provider` and `message`, exposes a class-level `code`, and formats the message through `str(error)`. The supplied SDK implementation does not add operation, object ID, source ID, retryability, attempt or max-attempt fields.

## 3. Provider and subsystem error boundaries

The SDK taxonomy is not the only exception family used by the CLI. Supplied source inspection identifies provider-specific exceptions, including `NotionError` and `NotionAuthError`, as well as package, mapping and storage-related errors handled by particular commands.

The current observed boundaries include:
- SDK-wide adapter exceptions (`AdapterError` and subclasses);
- provider-specific exceptions (for example, Notion client/authentication errors);
- package/validation/storage exceptions;
- mapping/report/command-specific exceptions;
- CLI-level exit outcomes.

Do not assume every provider exception is wrapped in `AdapterError`, or that every command catches every family uniformly. The exact inheritance and wrapping behavior should be checked against the relevant provider modules before defining a public cross-provider exception hierarchy.

## 4. Error safety and redaction

Adapter messages and logs should not expose tokens, credentials, authorization headers or private content. The package specification requires safe failure messages; the architecture review proposes centralized redaction.

The supplied SDK exception class alone does not establish a complete redaction guarantee. Existing redaction tests elsewhere in the repository should not be treated as proof that every adapter/CLI error path is sanitized.

Maintainers should decide which layer owns redaction, how unknown provider codes are preserved, and where retryability/context fields belong. Tests should cover both the exception message and the actual user-visible CLI output for sensitive values.

## 5. Current CLI exit behavior

| Constant | Value | Observed meaning |
|---|---:|---|
| `EXIT_OK` | `0` | Success |
| `EXIT_ERROR` | `1` | Handled command failure |
| `EXIT_NOT_IMPLEMENTED` | `2` | Stub/not-implemented path |

The CLI also treats broken non-interactive stdout pipes (`EPIPE`/`EINVAL`) as successful termination. Tests exercise success/failure codes across several commands. `diff --exit-code` returns `1` when differences exist and `0` when there are none.

**Important ambiguity:** exit code `1` is used both for handled command failures and for the `diff --exit-code` outcome when differences are found. A caller cannot distinguish these two outcomes from the process exit code alone. This is observed behavior, not a recommendation or a guarantee that it must remain so.

This is not yet a complete, centrally enforced exit-code specification.

## 6. Observed handling gaps

Source inspection supplied for review identified different exception scopes:
- Export catches `NotionError` and `AdapterError`.
- `_adapter_or_exit` has special handling for `NotionAuthError`; generic adapter errors are not shown as uniformly normalized there.
- Import constructs the target adapter before its local `try` block.
- Verify also constructs the adapter outside its local `try` block.
- Other commands handle package, mapping and report errors in command-specific ways.

These are review findings, not proof that every path crashes. In particular, an adapter construction failure may be handled by an outer Typer/application boundary, or may escape a command-local handler; the supplied source summary does not establish the exact result for every invocation. Focused tests should determine the observable exit code and output.

## 7. Recommended test coverage

Before declaring a stable CLI contract, add focused tests for the following boundaries:

| Scenario | What the test should establish |
|---|---|
| Unknown source/target provider | Exit code and clear provider error |
| Adapter constructor raises | Whether failure is normalized and which exit code is returned |
| Adapter configuration invalid | Safe actionable message; no traceback/secret leakage |
| Adapter operation raises SDK error | Stable exit behavior and output |
| Provider-specific exception | Whether it is wrapped, translated or handled separately |
| Export/import execution failure | Checkpoint/output preservation and exit behavior |
| Validation/transform failure | Correct error category and exit behavior |
| Verify/report failure | No unhandled or misleading success result |
| Unsupported operation | Consistent handling of `UnsupportedOperation` |
| Not-implemented command | Exit code `2` |
| `diff --exit-code` with differences | Exit code `1`, distinguished in documentation from an execution failure |
| Broken non-interactive pipe | Expected successful termination |
| Secret redaction | Sensitive values absent from user-visible output |

The constructor cases deserve particular attention for import and verify because construction currently occurs outside the local `try` blocks identified in the supplied source inspection. Tests should cover both an unknown provider and a registered adapter whose constructor itself raises.

Assert exit code and useful output; do not infer the result solely from the placement of a `try` block.

## 8. Conservative current behavior

The observed behavior can be summarized as:
1. successful commands return `0`;
2. ordinary handled failures return `1`;
3. explicit not-implemented paths return `2`;
4. `diff --exit-code` returns `1` for differences and `0` otherwise;
5. broken non-interactive stdout pipes terminate successfully;
6. retryability must not be inferred from the CLI exit code;
7. CLI exit codes, SDK exception codes and package failure codes are distinct namespaces;
8. exit code `1` currently conflates handled failures with the diff-found outcome.

Do not interpret this as a guarantee that every exception path is consistently normalized.

## 9. Open maintainer decisions

- Should `2` remain the not-implemented exit code?
- Should `diff --exit-code` continue sharing `1` with handled command failures, or should the outcomes become distinguishable?
- Should adapter construction and execution errors be normalized centrally?
- Should provider-specific exceptions be wrapped in a common SDK error while preserving their original cause/code?
- Should CLI errors support structured JSON?
- How should retryability be exposed?
- Which layer guarantees secret redaction?
- How should package failure records relate to SDK exceptions without conflating them?

## 10. Non-goals

This draft does not redefine spec §14, add fields absent from the current SDK exception, promise all paths are caught, prescribe automatic retries, or change CLI implementation.
