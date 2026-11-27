# PortaD Resilience and Recovery Contract

**Status:** Draft for maintainer review
**Related work:** Core issue #5

## 1. Evidence levels

This document distinguishes tested behavior from architecture proposals and unresolved behavior. The architecture review proposes generators, checkpoints, exponential backoff, resumable operations and idempotency using `(source_id, portad_id, target_id)`. Those proposals are not automatically approved guarantees.

A test result establishes only the scenario and failure boundary it exercises. It does not establish universal behavior across all providers, operations or interruption points.

## 2. Checkpoints

`ADAPTER_GUIDE.md` documents checkpoints under `.portad/checkpoints/`, outside the package. It describes identity matching on direction, provider, output and, for imports, source package. The checkpoint implementation and tests exist in `tests/unit/test_checkpoint.py`.

Verify the exact persistence format and every identity-validation edge case against the current `CheckpointStore` implementation before treating them as a public compatibility promise. The guide's workflow description should not by itself be treated as proof that all adapters and all failure points implement identical checkpoint semantics.

## 3. Export resume

The supplied test demonstrates:
1. a Notion export downloads an attachment;
2. a simulated crash occurs before the package manifest is written;
3. the incomplete checkpoint is reopened/adopted;
4. export is rerun with resume;
5. the attachment is not downloaded again, is reported as reused, and the resulting package validates.

A separate test confirms a fresh export without resume downloads the expected files again.

**Status:** Implemented and tested for the exercised Notion attachment scenario. This does not prove every export phase, provider or interruption point is resumable.

## 4. Import resume and local artifact reuse

The supplied test demonstrates a Huly import resumed after an earlier run. The output file set remains unchanged, no `name (2)` duplicates appear, and the result reports reused files while the report is fresh.

A separate test confirms that a second import without resume does not reuse files and may create suffixed filenames.

**Status:** Implemented and tested for the exercised Huly local-file-reuse scenario.

This is a filesystem recovery behavior. It is not proof that a remote target has not already processed an operation before a network interruption, nor that replaying an import is safe after an ambiguous response. Local artifact reuse must not be described as remote target-side idempotency or exactly-once delivery.

## 5. Artifact integrity

The adapter guide instructs adapters to use the sink, adopt only checkpoint-associated artifacts, reread adopted files and recompute digests, validate the package, use atomic writes and sweep stale `.part` files before checksums.

These are documented workflow requirements. The supplied excerpts do not prove enforcement across all adapters and failure points. Any conformance claim should identify the adapter, artifact type and tested interruption boundary.

## 6. Retry policy and operation safety

The architecture review proposes exponential backoff. Related Notion client tests cover selected scenarios such as bounded retries, `Retry-After`, transient 503 recovery and fail-fast 401/403 behavior.

These tests establish provider-specific behavior for the exercised Notion client paths. They do not establish:
- a universal SDK retry policy;
- retry behavior for every provider;
- a common retryable error taxonomy;
- safe automatic retry of import/write operations;
- a shared maximum-attempt, jitter or backoff policy.

A retry decision must consider both the failure category and whether the operation is safe to repeat. Retrying a read request is not equivalent to retrying a write/import operation. A timeout after sending a write can leave the remote outcome unknown; blindly replaying it may duplicate effects.

Do not infer retryability from `AdapterError`; the current SDK exception does not expose a `retryable` field. Do not claim a universal exponential-backoff policy is implemented.

## 7. Idempotency

The architecture review proposes a mapping identity `(source_id, portad_id, target_id)`. The supplied import-resume test demonstrates local file reuse for Huly in one scenario. It does not establish remote target-side idempotency, exactly-once delivery, or safe replay after ambiguous network timeouts.

Use narrow descriptions such as **local artifact reuse during resume** for the demonstrated behavior. Describe remote idempotency only when a provider/operation-specific mechanism and tests establish it. Exactly-once delivery should not be claimed without a defined protocol for ambiguous outcomes and duplicate suppression.

## 8. Cancellation and partial failure

The supplied SDK progress callback reports phase, completed and total values. No cancellation token, cancellation exception or cancellation-result contract is established by the supplied SDK code/tests. A progress callback is not itself a cancellation mechanism.

The evidence also does not establish a complete partial-failure lifecycle. Maintainers need to decide:
- how cancellation is requested and observed;
- whether cancellation is cooperative and at which safe boundaries;
- whether checkpoints remain resumable after cancellation;
- whether partial output is retained, marked incomplete or cleaned up;
- how partial imports and per-object failures are reported;
- whether cleanup/rollback is possible and what it can safely reverse.

Do not claim cancellation, rollback or transactional import support until implementation and tests establish the relevant guarantees. A process interruption is not equivalent to a supported cancellation request.

## 9. Streaming and scale

The architecture review proposes generators and gives a 10,000-object resumability example. The current `PackageSink.write_jsonl` protocol accepts `list[Any]`.

No measured scale envelope is established by the supplied evidence. Scale claims require reproducible workload shape, object/attachment counts, total bytes, machine/runtime details, elapsed time, peak memory, provider throttling conditions and repeatable success criteria.

The 10,000-object example is illustrative proposal material, not a verified capacity limit or benchmark result.

## 10. Open maintainer decisions

- Which checkpoint identity fields are normative/versioned?
- Which adapters and stages officially support resume?
- What happens for stale or inconsistent checkpoints?
- What retry policy is shared versus provider-specific?
- Which operations are safe to retry, and how are ambiguous remote outcomes handled?
- What is the cancellation and partial-failure contract?
- Is remote target idempotency in scope, and what evidence is required?
- Is streaming required now?
- What measured workload defines the supported scale envelope?
