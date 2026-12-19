# PortaD Core Conformance Matrix — Issue #5

**Status:** Draft for maintainer review

## Status definitions

- **Implemented and tested:** Supplied tests demonstrate the behavior for the specific exercised scenario; this does not imply coverage of every provider, command path or failure mode.
- **Implemented; coverage limited:** Code exists, but evidence does not establish the full contract.
- **Documented, not enforced:** Guidance/docstrings exist, but runtime validation does not enforce the stated shape.
- **Proposed / not established:** Appears in a proposal or discussion, not demonstrated by supplied implementation/tests.
- **Maintainer decision:** A public policy remains unresolved.

## Matrix

| Area | Current evidence | Status | Gap / next action |
|---|---|---|---|
| Source/target SDK base classes | Base classes and sample adapters; CLI integration test | Implemented and tested | Confirm stable public signatures |
| Adapter metadata | name/version/direction/status/milestone; info tests | Implemented; coverage limited | Define validation for every metadata field |
| Provider slug/direction | SDK checks and invalid-name/direction tests | Implemented and tested | Confirm factory/plugin validation coverage |
| Capabilities | supports/limits, supports()/require() tests | Implemented and tested | Define capability names and limit units |
| Source inspect result | Guide examples | Documented, not enforced | Define required fields and types |
| Source export summary | helper and guide shape; sample summary assertion | Documented, not enforced | Add typed schema or validation |
| Target validation result | generic list; sample returns strings | Documented, not enforced | Define issue schema and severity |
| Target import summary | guide/sample material refers to output, files_written, projects, classes, warnings and reused_files | Documented, not enforced | Confirm canonical provider summary fields; define any shared required keys/types |
| Package sink | Runtime protocol and PackageWriter conformance test | Implemented and tested | Decide iterable/streaming support |
| Package conformance | sample package validates and manifest counts checked | Implemented and tested | Broaden fixtures and edge cases |
| Progress callback | three-argument callback; sample assertion | Implemented; coverage limited | Define unknown totals, callback failures, cancellation |
| Registry registration | get/create/list/duplicate/replacement tests | Implemented and tested | Clarify lifecycle/public guarantees |
| Plugin discovery | successful and broken plugin tests | Implemented; coverage limited | `replace=True`, suppressed diagnostics and no-retry-after-failed-initial-discovery behavior need policy |
| Legacy protocol compatibility | built-ins satisfy SDK and legacy protocols | Implemented and tested | Decide canonical typing surface |
| SDK error taxonomy | exception classes and codes | Implemented and tested | Define stability and contextual fields |
| Structured adapter failure fields | richer fields in package spec/review, not SDK exception | Proposed / not established | Keep package and SDK error models distinct |
| CLI exit constants | `EXIT_OK=0`, `EXIT_ERROR=1`, `EXIT_NOT_IMPLEMENTED=2`; selected assertions in `tests/unit/test_cli.py`; `diff --exit-code` behavior in `tests/unit/test_diff.py` | Implemented; coverage limited | Exit code 1 is used both for handled failures and differences found by `diff --exit-code`; decide whether these outcomes need distinct codes and add focused tests for uncovered failure boundaries |
| Central CLI error normalization | different command catch scopes in source | Implemented; coverage limited | Add focused tests and decide central handling |
| Export resume | interrupted export reuses attachment; package validates | Implemented and tested | Limit claim to tested scenario |
| Import resume | Huly resume reuses files without duplicate names | Implemented and tested | Do not generalize to remote idempotency |
| Provider-specific retry behavior | `tests/unit/test_notion_client.py` covers selected Notion HTTP retry scenarios | Implemented; coverage limited | Evidence is specific to the tested Notion client paths; it does not establish a universal adapter retry policy |
| Cancellation | no explicit SDK cancellation mechanism shown | Proposed / not established | Decide scope; do not claim support |
| Partial failure | no complete SDK lifecycle shown | Proposed / not established | Define observable states and cleanup |
| Local artifact reuse during resume | `tests/unit/test_checkpoint.py` exercises Notion export attachment reuse and Huly import file reuse | Implemented and tested for exercised scenarios | This demonstrates checkpoint-backed local artifact reuse only; it does not establish remote target idempotency, exactly-once delivery, or safe replay after ambiguous network failures |
| Streaming | sink JSONL accepts list; review proposes generators | Proposed / not established | Decide whether required now |
| Scale envelope | examples/limits proposed; no benchmark evidence supplied | Proposed / not established | Benchmark before claiming capacity |

## Evidence reviewed

- `src/portad/adapters/sdk/base.py`
- `src/portad/adapters/sdk/errors.py`
- `src/portad/adapters/sdk/registry.py`
- `src/portad/adapters/__init__.py`
- `src/portad/cli/main.py` source inspection summary
- `tests/unit/test_adapter_sdk.py`
- `tests/unit/test_checkpoint.py` resume excerpts
- `tests/unit/test_cli.py` selected exit-code assertions
- `tests/unit/test_diff.py` diff exit-code behavior
- `tests/unit/test_notion_client.py` selected Notion retry behavior
- `docs/ADAPTER_GUIDE.md`
- User-supplied excerpts from `docs/specification/portad-spec-v0.1.md` and `docs/PORTAD_REVIEW.md`

## Review caveats

1. This matrix reflects supplied evidence, not a fresh test run.
2. A test proves only its exercised scenario, not every provider or failure point.
3. The architecture review is a Review Draft, not automatically normative.
4. Package spec §14 failure metadata is distinct from SDK exception fields and CLI exit codes.
5. CLI exit-code tests cover selected paths only; they do not establish a complete command-wide exception mapping.
6. Resume tests establish local artifact reuse in the tested Notion/Huly scenarios, not remote exactly-once migration semantics.
7. No SDK code or security-branch changes are included.

## Maintainer review checklist

- [ ] Confirm SDK base classes as the intended public adapter API.
- [ ] Confirm result-summary schemas and validation policy.
- [ ] Confirm plugin collision and discovery diagnostics policy.
- [ ] Confirm error taxonomy and CLI exit-code policy.
- [ ] Confirm retry/retryability policy.
- [ ] Confirm supported resume scope and checkpoint identity.
- [ ] Confirm cancellation and partial-failure scope.
- [ ] Confirm idempotency guarantees and provider boundaries.
- [ ] Confirm streaming requirement and scale-measurement method.
- [ ] Record maintainer approval or requested changes.
