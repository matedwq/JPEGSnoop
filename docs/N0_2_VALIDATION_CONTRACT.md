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


## N0.2a first run analysis — 50283924567

Portable and ARM64 actual validation harnesses PASS: 44 file cases each,
four positive and 22 negative common evidence controls, exact same-lane
baseline JSONL bytes and independent checks. AMD64 did not reach configure,
compile or tests: the restore script printed "Restored original static x64
libwebp.lib; no network required." and then the workflow falsely failed on a
stale PowerShell $LASTEXITCODE. The x64 fast path is .NET gzip only and does
not launch a native process, so the exit code belongs to an earlier action.
The script itself throws on restore errors and verifies the decompressed
archive size. Fix the workflow to verify the actual required library files
and their known sizes, not stale process state. This is test infrastructure,
not product or codec failure. Original failed run is retained.

The parallel full native-application integration run 50283924256 is separately
recorded: portable and both native ownership builds passed; 128-worker and
primary mixed comparisons passed. ARM64 long mixed confirmation passed.
AMD64 mixed confirmation had candidate/reference median ratio 0.900597
(slowdown gate PASS) but same-candidate median repeat spread 1.063215,
above the fixed 1.05 control gate. No timing threshold is relaxed, no samples
are discarded and the blocked cross-architecture result is not a PASS.
This is an unresolved repeatability control, not evidence of an observed
product slowdown. Preserve the complete raw cohort and address through a
predeclared future timing-control stage, independently from N0.2a.

N0.2a remains TESTING until fresh AMD64 compile, exact 44-case JSONL replay,
and three-lane independent replay all PASS.
