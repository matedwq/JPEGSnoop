# N0.2a — Complete native validation evidence contract

Development milestone 1.8.6.9.1. N0.1a and N0.1b scoped PASS. All residual
codec-specific uncertainties remain in the roadmap. Final target 1.8.7.

## Change

The actual existing ImageValidation service already preserves four typed
statuses, single-decode admission, original verifier fallback and independent
frame evidence. Introduce a shared constexpr product-side completeness
predicate in source/native_app/ValidationEvidence.h. Use it at the single
common return boundary of Validate. Require FULL_DECODE and NONE reason,
actual decode attempt, nonzero dimensions/input/decoded and composited bytes,
known nonzero exact frame counts, consistent separate poster coverage, no
unexamined trailing bytes or untraversed image graph and equality of known
container extent to supplied bytes. Unknown TIFF extent is legitimate. PSD
identity still belongs to the existing explicit family. Do not invent full
metadata or decoder conformance from the predicate.

A contradictory FULL_DECODE becomes CODEC_UNAVAILABLE with existing reason
UPSTREAM_REJECTION_UNCLASSIFIED. Keep the returned observations and use the
original verifier once, never call it twice or treat a valid unsupported input
as corrupt. All existing legitimate statuses, size and work limits, native
concurrency, family/dimension checks, repair and extraction algorithms,
public status tokens, callbacks and logging are otherwise unchanged.
No new decoder integration or dependency removal. No version field changes.

## Test design

- Compile the actual runtime validation harness freshly on Linux AMD64,
  Windows AMD64 and native Windows ARM64, with unchanged baseline codec
  libraries and fixture builders. Four positive and 22 negative synthetic
  complete-evidence controls. Every real complete validation must also satisfy
  the new predicate.
- All previously qualified native validation cases, fallback cardinality,
  successful fallback without upgraded native coverage, source immutability,
  padded TIFF resource admission, two owners/128 workers and recovered
  admission must pass. The full original JSONL must be byte-for-byte identical
  to the same-lane retained 1.8.6.9 ownership evidence from run 50254542254.
- Pin baseline artifacts and their original before/after source and evidence
  identities; compare actual fresh JSONL against the original, not edited
  expectations. Independent Linux replay of fresh and retained bytes.
- No product performance or release qualification claim from these harness
  tests. Future stages N0.2b (typed backend/route contract, explicit excluded
  families, fallback provenance) and N0.2c (bounded I/O/work and negative
  corpus/sanitizers) still required before 1.8.6.9.1 milestone qualification.

Status: TESTING. Main and 1.8.6.9 Stable untouched.
