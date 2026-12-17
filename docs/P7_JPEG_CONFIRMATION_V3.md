# Prospective JPEG confirmation V3

## Status and scope

**SOURCE_REVIEWED_PROSPECTIVE_NOT_RUN.** The measurement design and all six
source/workflow changes have completed source review. The complete composed
candidate still requires its own tree review and runtime qualification.
No V3 product, benchmark or portable-preflight execution is claimed by this
document before the new workflow records it.

The base is fifth full candidate
`0f83ffd4680fe9a2d3a77abad282a4c228295698`, tree
`24ecbe4562467533f2b4671c4c00a2a0949f6533`. Full run
[49914406714](https://github.com/matedwq/JPEGSnoop/actions/runs/49914406714)
remains **FAIL**. Its primary and confirmation verdicts, source bindings and
retained artifacts are not changed. The earlier proposed five-case plan with
four processes for every case remains **DRAFT_NOT_ADOPTED_NOT_RUN**; it is not
the V3 plan below. Historical four-case reports are not V3 evidence.

This proposal changes only the prospective JPEG confirmation counts, their
report/collector binding, targeted portable admission checks and documentation.
It changes no product code, compiler flags, JPEG fixture bytes, process command,
memory limit, per-process timeout, output comparison or timing boundary.
Stable 1.8.6.8 is not replaced or qualified by this proposal.

## Retained observations

The fifth run used all eight primary JPEG series and four mandatory
four-process confirmations. These are the two native control failures:

| Architecture and series | Reference median, seconds per observation | Candidate median | Candidate/reference | Reference spread | Candidate spread |
| --- | ---: | ---: | ---: | ---: | ---: |
| x64 primary, repair off, 4 workers, 96 inputs | 0.5359227000 | 0.5315380000 | 0.9918184096 | 1.0178054900 | 1.0660796348 |
| ARM64 existing confirmation, repair off, 4 workers, 24 inputs | 0.5145403500 | 0.4707669500 | 0.9149271772 | 1.0544190754 | 1.0215402712 |

Both retained failures are `REVIEW_CONTROL_BIAS`, with the slowdown gate
passing. The x64 case had no prescribed confirmation in that source. On ARM64
all eight primary series passed, but the existing four-worker/24-input
confirmation did not; a primary PASS does not excuse a failed mandatory
confirmation. These observations do not establish a product slowdown or a host,
scheduler, I/O or cache cause.

Read-only inspector
[49925838904](https://github.com/matedwq/JPEGSnoop/actions/runs/49925838904),
job `153876307333`, completed successfully. Its complete log is 416,026 bytes,
SHA-256
`f49523aafc4d5eac460a4463564d4d9f625bf850793e6d8743929382d3a43d13`.
The inspector verified both pinned native ZIPs, their complete member CRC/SHA
inventory, actual source/EXE/report bindings, and independently recomputed all
original JPEG series. It executed no product, benchmark or qualification replay.
Three retained detailed packets contain 216 actual process invocations; their
row sums and control arithmetic were also independently recalculated.

The original x64 native artifact is `17053638649`, 70,909,520 bytes,
SHA-256
`8099243f831c1588376c376d5a1ad3069b7d4b468369dccdb51b9172079935fc`.
The ARM64 artifact is `17054244425`, 70,869,534 bytes, SHA-256
`ea49d6d1e8b4d84fa27ebb217526ae672e51f6e538591d2a0889b5e4891d08f7`.
The inspector's successful data verification does not promote either native
timing result to PASS.

Moving the timer boundary is not supported as a correction. Inside the already
retained nested process-wall interval, the failed x64 candidate spread is
1.0671629495, with five of eight repeat pairs above 1.05. The failed ARM64
reference spread is 1.0577132834, with four of eight pairs above 1.05.
Median outer-minus-inner remainder is about 4.08 ms per x64 candidate call and
8.60 ms per ARM64 reference call. Removing that remainder would leave both
failures. The nested `process_seconds` field is elapsed wall time, not CPU.

The ARM64 long reference's four failing repeat pairs are in blocks 4 through 7.
In block 7 one observation contains four calls of approximately
0.14688, 0.14845, 0.14668 and 0.14401 seconds; its repeat contains approximately
0.12974, 0.12562, 0.13209 and 0.13209 seconds. This is not a single isolated
outlier. The shorter primary of the same case passed earlier. Neither fact
proves that increasing repetition will necessarily stabilize a later cohort.

Existing summaries already retain coarse Batch wall time, summed worker thread
CPU and inclusive worker/legacy stage timings, rounded to 0.01 seconds.
In the exact base `source/native_app/Batch.cpp`, worker CPU is the sum of
per-file `GetThreadTimes` user-plus-kernel deltas; it is not whole-process
`GetProcessTimes` CPU. Stage timers are inclusive elapsed intervals summed
across workers, so stage totals can exceed Batch wall time. Whole-process OS
CPU, absolute per-call timestamps and page-fault telemetry are absent from the
timing records. V3 adds no telemetry and makes no causal claim from the coarse
existing measurements.

## Fixed prospective plan

All eight historical primary cases remain unchanged: repair off with 1, 4 and
16 workers at 24 and 96 inputs, plus repair on with 4 workers at both sizes.
Each primary observation remains one complete process.

All five repair-off confirmations below are collected once in the same fresh
source cohort on **both** native architectures, regardless of primary status.
The count map is frozen before collection and identical on both architectures.

| Confirmation case | Complete processes per observation | Nominal x64 reference aggregate, seconds | Nominal ARM64 reference aggregate, seconds |
| --- | ---: | ---: | ---: |
| `repair0-w1-24-input` | 4 | 1.2575 | 1.1391 |
| `repair0-w4-24-input` | 16 | 2.4948 | 1.9126 |
| `repair0-w4-96-input` | 4 | 2.1437 | 1.5112 |
| `repair0-w16-24-input` | 16 | 2.5740 | 2.0395 |
| `repair0-w16-96-input` | 4 | 2.1968 | 1.5504 |

The nominal durations are the fifth run's **reference-only primary median**
multiplied by the proposed fixed count. They are planning estimates, not
measured V3 durations or eligibility requirements. Using the existing later
four-process reference series instead gives approximately 2.06 seconds for each
ARM64 16-process short-case projection. No candidate ratio or future PASS
determines these counts.

Both fast 24-input multiworker cases receive the larger count, including the
16-worker case that did not fail. The slower one-worker short case and the two
96-input cases retain four processes. This places the five projected aggregates
in roughly the same duration range without multiplying every case by 16.
There is **no new JPEG duration floor**, no assumed independent-noise model and
no square-root-of-count precision or PASS guarantee.

A complete-process observation sums the same individual invocation intervals
used before. Each process still starts, performs the full Batch, and exits
normally through CRT shutdown. Exact output verification, input rehashing and
destination cleanup remain between invocations and outside those intervals.
Consequently an observation with about two seconds of summed timing can span
substantially more wall time in the job. It is not two seconds of uninterrupted
processing. Correlated drift may persist across a larger observation; the
unchanged controls must decide that from the fresh data.

Every series retains one BAAB warmup block followed by eight alternating
ABBA/BAAB scored blocks, with four observations per block. Counts per
architecture are therefore:

- Primary: `8 * 36 = 288` complete processes.
- Confirmations: `(4 + 16 + 4 + 16 + 4) * 36 = 1,584`.
- Total: **1,872**, comprising **208 warmup** and **1,664 scored** processes.
- There are 468 observation rows: 52 warmup and 416 scored.
- The two architectures together require 3,744 complete processes.

There is no adaptive extension, retry after a REVIEW, discarded sample,
selection of a passing subset or reuse of an old confirmation.

## Unchanged acceptance and strict admission

The existing `analyze()` and `qualify()` algorithms remain literal. Both
same-binary spread and candidate slowdown limits remain 1.05. Median and
median-block slowdown calculations, eight scored blocks, warmup retention,
complete outputs and original raw verdicts are unchanged.

A primary slowdown remains a veto even when the primary status is
`REVIEW_CONTROL_BIAS` and the long series passes. A missing or non-PASS
confirmation blocks its case even when the primary passed. A primary control
REVIEW may receive the existing `PASS_LONGER_CONFIRMATION` decision only after
the prescribed fresh confirmation passes and the original slowdown gate passes.
The original primary REVIEW is retained in full.

`confirmation_plan` declares revision `JPEG_CONFIRMATION_V3`, the exact
five-case list and the per-case `complete_processes_per_observation` map.
`NativeApplicationQualification.jpeg_qualification()` requires this record,
uses the case-specific count, and passes it to the unchanged raw reanalyzer.
Each warmup and scored row must contain that many invocations with exact
duration sums and output-count checks. Historical scalar-four plans, the
deferred uniform-five-by-four draft, missing/extra map keys, wrong counts and
four-call records labelled as sixteen cannot qualify under V3.

The existing timing `--preflight` now also invokes bounded synthetic tests of
the real JPEG collector: valid complete evidence, permitted control-only primary
REVIEW, primary slowdown vetoes, missing mandatory confirmation despite primary
PASS, long control/slowdown failures, stale plans, incorrect per-case counts and
incomplete warmup or scored invocation data. These tests execute no product.
At preparation time they are **NOT RUN**. The existing import chain requires
Pillow; the prospective prerequisite workflow pins Pillow 11.3.0 rather than
claiming a stdlib-only preflight.

The ordinary source/binary/ownership binding remains required before timing.
The collector, Linux replay and final qualification join must see the same
fresh source, run, attempt, architecture, EXEs, corpus and V3 plan. The extra
confirmation adds two cross-architecture corpus/output checks, giving 26;
cross comparison still does not manufacture a timing PASS. Existing
`UNQUALIFIED_NATIVE_RESULTS` semantics remain specific to the separate mixed
confirmation. A JPEG REVIEW still blocks the native seal. No producer BLOCKED
record becomes admissible.

## Complete job budget

The cost of output verification and cleanup matters more than the nominal
aggregate alone. The retained console timestamps occur after observation
validation, with transport/save overhead; their gaps are approximate job-cost
information, not per-process timestamps or CPU attribution.

A reference-only illustration uses about 0.8 seconds of untimed work per
24-input call, about 1.03 seconds per x64 96-input call and about 3.13 seconds per
ARM64 96-input call. The latter two estimates come from retained log-gap and
reference-duration differences. Extrapolating these costs across cases is an
explicit planning assumption.

| Budget item | x64 | ARM64 |
| --- | ---: | ---: |
| Illustrative V3 captured invocation time | 10.47 min | 7.99 min |
| Illustrative V3 untimed verification/cleanup/log cost | 26.65 min | 41.63 min |
| Illustrative JPEG step total | 37.12 min | 49.61 min |
| Fifth actual logged non-JPEG job duration | 13.88 min | 13.34 min |
| Illustrative whole native job | 51.00 min | 62.95 min |

The actual fifth JPEG step boundaries were about 14.25 minutes on x64 and
28.14 minutes on ARM64; the model is not an exact reconstruction of all prior
case costs. In particular, the x64 short-case 0.8-second overhead is a planning
assumption. The illustration is not a measured V3 duration or a guaranteed
upper bound.

A separately reviewed workflow proposal increases only the native ownership
job hard cap from 45 to 90 minutes. That gives approximate headroom of
39 minutes on x64 and 27 minutes on ARM64 under this model. The existing
300-second per-process timeout remains unchanged. The separate mixed
confirmation job's 45-minute cap and 1,800-second admission bound are not
changed. There is no pre-existing overall 1,800-second JPEG deadline to relax.
Timeout, incomplete evidence or any control failure must still block
qualification; the budget is not extended dynamically after observing results.

## Remaining review and qualification

The reviewed composition contains the timing runner, JPEG collector, existing
native-runtime README, this ledger, the native ownership workflow and the
final-candidate workflow. It includes the prerequisite portable command and
Pillow pin plus the 90-minute native ownership cap. Product/codec allowlists and historical
provenance are not broadened. Dynamic all-tracked-source bindings must include
the new runner, collector, README, ledger and composed workflow; future clean
source packages and their hashes must be regenerated from that exact source.

The new portable checks must pass before Windows jobs. A single fresh
same-source qualification on both architectures must then collect the entire
prescribed cohort and pass the existing strict replay/final join. Source review,
the previous read-only reader, nominal-duration arithmetic and portable guards
are not substitutes for those measurements. No V3 performance result or Stable
qualification is asserted here.
