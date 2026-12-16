# FIXED96_V2: adopted design, runtime qualification pending

Decision date: 17 December 2026, Asia/Yekaterinburg (UTC+05).
The corresponding UTC date is 16 December 2026.

Status: DESIGN_ADOPTED / IMPLEMENTATION_PREPARED / RUNTIME_NOT_RUN.

Root explicitly accepted FIXED96_V2 as a new prospective measurement design
after reading the complete [proposal](P7_MIXED_LONG_V2_PROPOSAL.md). This decision
authorizes preparation and review of the narrow implementation and focused
synthetic guards. It does not authorize a product measurement, CI publication,
branch/ref change or release. The fifth full candidate still needs its separate
same-source qualification after the unrelated source, fixture and UI work.

## Historical records remain unchanged

The [original fixed-48 ledger](P7_MIXED_LONG_CONFIRMATION.md) describes the
historical policy executed from source
`6a1120d8450ddd5f404ed5cfab4a6072c38a32d2`. Its original stop rule correctly
blocked further work; the fourth FAIL did not itself authorize another cohort.

The proposal is preserved byte-for-byte at its original document commit
`a183f1690e2e19120cba6454764e3dfde914c406`. Its PROPOSAL_ONLY / UNIMPLEMENTED
heading records the state when that document was written. This new ledger
records the later explicit design decision; it does not rewrite that history.

Full run [49881042943](https://github.com/matedwq/JPEGSnoop/actions/runs/49881042943),
attempt 1, remains FAILURE. The fixed-48 results remain:

| Architecture | Reference median seconds | Minimum | Candidate repeat spread | Long decision |
| --- | ---: | ---: | ---: | --- |
| x64 | 7.444925350000091 | 8 | 1.0658575576713685 | BLOCKED: duration and control |
| ARM64 | 5.97458590000025 | 8 | 1.0189825663797878 | BLOCKED: duration |

All 16 scored reference observations of each architecture were shorter than
8 seconds. Both reference repeat controls passed. The source review also
established a change from unconditional sleep to process-handle wait after the
original sizing evidence was collected. These facts support reviewing a new
calibration. They do not establish the cause of the unresolved x64 candidate
variance or prove that doubling will eliminate it.

No old timing is adjusted, no fixed-48 report is promoted, and no old block is
combined with a future observation. The proposal contains the full retained
numbers, source/log/ZIP identities and explicit limits of the offline audit.

## One fixed future schedule

FIXED96_V2 uses 96 complete ordinary-return processes per observation on BOTH
native architectures. The count was chosen once using only the current
fixed-48 reference medians:

- x64 projected reference duration: 14.889850700000182 seconds.
- ARM64 projected reference duration: 11.9491718000005 seconds.

These are estimates, not measured v2 durations or guaranteed margins. Candidate
ratios and controls are not used to choose the count. No count/host/ordering
search is permitted.

The exact schedule is one BAAB warmup block followed by eight alternating
ABBA/BAAB scored blocks. This gives 384 warmup processes, 3072 scored processes
and 3456 total processes per architecture, 6912 across both. There are still
32 scored observations, not additional statistical blocks.

The exact 24 inputs, all nine profiles, workers 4, all formats, auto-repair on,
repair-existing off, original invocation and both timers remain unchanged.
Each complete process still must yield the same 216 byte-exact exports and
24 public logs, with status, native counters and source/output identity checks.

The reference median must still reach 8 seconds. Both slowdown statistics and
direction-independent repeat spreads still have the 1.05 bound. Primary w1
must PASS; a primary w4 slowdown can never be overridden. Long analysis and
duration must both qualify separately on each architecture before the existing
cross/final join can grant a positive result.

The 1800-second phase budget, original 300-second process timeout, 768 MiB bound
and 45-minute job remain unchanged. All work is required even if 8 seconds is
reached earlier. An in-flight process retains its original timeout. A timeout,
ineligible duration, further REVIEW or other failure ends this declared
attempt; it does not authorize another longer cohort, replacement sample or
selected retry.

## Exact narrow implementation

Only four original runner lines change: its explanatory count, REPEATS,
TOTAL_PROCESSES and the two serialized warmup/measured counts on one line.
Schedule construction, analyze_report, qualify, source/EXE/fixture bindings,
all timer/capture/cleanup code and all thresholds remain byte-identical.

The serialized policy already includes all counts and the complete schedule.
Literal policy equality and immutable source/method hashes distinguish v2
without widening any report schema, pending status or prior-run acceptance.

| Prepared file | Bytes | SHA256 | Git blob |
| --- | ---: | --- | --- |
| tests/NativeApplicationMixedConfirmation.py | 20933 | 48df963f8cb2279f3a53b2ba440f7da3905219a2e94989e84345d3e15fee881b | 8d576cdac03b9c56bbd14e1f024f1901f917390b |
| tests/NativeApplicationMixedConfirmationGuards.py | 11935 | 7e7171f44ea6fe6e3c99ff8bfded725878276cb70c654cd75a3329aca9aa2273 | a3c3d6d7d34911c8949f479a6154e50b9589c1be |

The unchanged analyzer SHA256 is
`a5bb0bebce1371fad1842b979a7d662861d8f6e7002b8c737bba86049d343ddd`.
The unchanged process-memory/handle-wait helper SHA256 is
`311cec373a856023569c9153610cdb8eb88fbf820341aa149c20d79f191e32d8`.
The preserved historical primary fixture/timing driver Git blob is
`2779342df2816dfa5ea906a9969763b437072f01`; its 24-input / four-process primary
policy is unchanged.

The guard factory now builds the complete 3456-call synthetic shape. Existing
negatives are retained. Two new negatives construct a complete old 1728-call
report with passing synthetic analysis and sufficient duration, then require
rejection of (1) its literal fixed-48 policy and (2) its 48-call observations
mislabelled with current v2 metadata. This tests policy identity and actual
invocation-count enforcement separately.

Synthetic codec counter values partial=48 and fallbacks=48 stay unchanged:
they describe one process, not the new repetition count.

## Validation and publication boundaries

Preparation performed exact inverse-delta checks and Git-blob/full-text
readback. No Python guard, product, compiler, replay or timing process has yet
been executed for this implementation. The expected portable guard report has
33 checks, product_executions=0 and timing_measurements=0; that is an expectation
to be verified, not a reported PASS.

A separately reviewed guard-only workflow may check out this exact immutable
implementation commit and run the existing synthetic guard entry point. Its
receipt must distinguish the workflow controller SHA from the actual tested
Git HEAD and preserve file hashes, actual exits and the guard report. It must
not replace GITHUB_SHA or claim same-commit release qualification.

No existing workflow filters, C++, CMake options, product code or corpus changes
are part of this implementation. The historical proposal and fixed-48 ledger
remain intact. The guard-only controller must be published separately so its
push does not trigger inherited ownership/product workflows.

Portable guard success, if later observed, establishes only the scoped
synthetic contract. Actual Windows timings, duration eligibility, repeat
controls, all raw per-process checks and the complete same-source fifth-candidate
join remain mandatory and NOT_RUN. No current RELEASE/Stable qualification is
asserted.
