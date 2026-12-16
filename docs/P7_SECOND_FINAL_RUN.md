# Second complete final qualification attempt

Updated 2026-12-16. [Run 49807169918](https://github.com/matedwq/JPEGSnoop/actions/runs/49807169918),
attempt 1, completed with **failure** at source
`94077311ba485d235407f681093cbe6f2c3679c4`, tree
`eddefe7c833a24730cadf940bc1eb373d1c6f21b`. The verdict is retained.
The published Stable release and `main` remain 1.8.6.8. No owner candidate was
produced by this run.

## Completed gates

| Gate | Result | Meaning |
| --- | --- | --- |
| Clean source preparation | PASS | All 220 selected source/build/license/provenance files and the inner source ZIP were independently checked. This is source identity, not runtime qualification. |
| R5 portable and ARM64 | PASS | Exact tables, production runtime modules, current codec revision, bounded mutations and independent oracles passed. |
| R5 AMD64 | FAIL | Exact DICOM rows and lookups pass; the unchanged DICOM timing ratio is 1.0511039878949568, above 1.05. The signature timing ratio is 0.7706510554 and passes. |
| R5 cross replay | FAIL | Seventeen of eighteen checks pass. The mandatory all-module gate correctly preserves the AMD64 DICOM timing failure. |
| Application ownership portable and AMD64 | PASS | Current-source binding, behavior, CLI, both recovery routes, Stop, JPEG and mixed timing pass. |
| Application ownership ARM64 | FAIL | Behavior, CLI, recovery, Stop, all final JPEG cases and one-worker mixed timing pass. Four-worker mixed same-binary controls fail. |
| Ownership semantic cross replay | PASS | All four comparisons match across architectures. This does not override a native timing failure. |
| Mandatory ownership collector | BLOCKED | It correctly rejects the ARM64 mixed control review. The new same-run source/binary/report chain is intact. |
| Product profile ARM64 | PASS experiment | The complete experiment and independent raw replay select LTCG because PGO eligibility is not met. This is not a final-qualified product. |
| Product profile AMD64 | FAIL | The first instrumented JPEG training invocation reaches the unchanged 900-second completion deadline. |
| Ordinary selected-product UI and functional matrix | SKIPPED | The profile matrix failed, so no new 18-mode UI or 49-case ordinary functional qualification is claimed. |
| Owner package | SKIPPED | Required automated gates have not all passed. |

The clean archive contains 1,482,146 bytes, SHA-256
`db57eb96c4597e7d4335f2db3c5d5a5d92a0f5d7b062debe6b12184049d935a9`.
Its source manifest is 166,924 bytes, SHA-256
`8d3ba5c50d37e4500ef9e60e45691edcb85d9afa44bdf3d7755726100093cb70`.

The selected ARM64 LTCG EXE is 2,534,400 bytes, SHA-256
`1dd4e9215f658d65a084ea9f71bccb6b4269c4f3496c31c19734af6d14c3b419`.
Independent PE/resource/link-map inspection confirms all 127 resource payloads,
the intended architecture/version, system-aware manifest, static runtime and
absence of MFC/ATL. It remains `SELECTED_PENDING_FINAL_QUALIFICATION`.

## ARM64 mixed control result

| Mode | Median candidate/reference | Median block ratio | Reference repeat spread | Candidate repeat spread | Original verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| AMD64 one worker | 0.980118 | 0.985536 | 1.032540 | 1.011394 | PASS |
| AMD64 four workers | 0.926137 | 0.940265 | 1.035831 | 1.019472 | PASS |
| ARM64 one worker | 0.961063 | 0.961381 | 1.008776 | 1.005640 | PASS |
| ARM64 four workers | 0.978301 | 0.954421 | 1.109297 | 1.063043 | REVIEW_CONTROL_BIAS |

The 1.05 slowdown and repeat-control limits are unchanged. All 288 mixed and
864 JPEG invocations per architecture were retained and independently replayed.
The four-worker ARM64 control deviation is not one isolated observation:
seven of eight reference blocks and six of eight candidate blocks exceed 5%.
Four-process observation sums range from 0.694690 to 0.957209 seconds for the
reference and from 0.678902 to 0.842271 seconds for the candidate.

Variation also occurs in the product's rounded Batch wall measurements; the
median external wrapper overhead is almost identical, approximately 5.88 ms.
The retained data therefore do not support an explanation limited to Python
launch overhead. They also do not establish a specific product, I/O or
scheduler defect. The parent `process_seconds` interval starts after `Popen`
returns and is not a kernel process CPU measurement. Worker CPU and stage
times are rounded to 0.01 seconds. Native bounded-busy fallback counts vary
legitimately, but the frozen reference is also unstable.

## AMD64 profile failure and bounded diagnosis

The current instrumented process consumes 893.546875 CPU seconds over
900.074 wall seconds. The setup dialog closes, the worker starts and the
application remains active at `Stage: Video | 002-jpeg.bin`, with Batch
progress 2/129. Twelve partial exports are retained. The controller terminates
the owned process after the deadline; this is not evidence of an application
self-crash. Inputs, database and restored profile state remain exact.

The current instrumented EXE is 3,609,088 bytes, SHA-256
`11e815d1162f8b21f1b29d0ba6044cdf7facba9191ca9f226e1d5e3441817a36`.
The current ordinary LTCG reference is 2,448,896 bytes, SHA-256
`996aa965af029544f8834fe71f23385c1744bb53a3aa4e9efb485083fefe4465`.
All 130 training files, including the ignored empty file, match the successful
current ARM64 corpus byte for byte.

The retained successful historical instrumented AMD64 EXE from run
49750524877 is 3,607,040 bytes, SHA-256
`ec45dcde9d6b33e3d6b0d4a5ed9046d387da9530348995d6cd3dd5d6966ebf38`.
Its first JPEG training run completed in 426.650 wall seconds. The historical
and current VideoRecovery source is unchanged. Their instrumented `CarveFile`
ranges have the same 2,001-instruction structure and 12,299-byte size, with
relocated data/probe references. Both actual link commands request
`/GENPROFILE:EXACT,COUNTER32`. Static QWORD probe instructions occur in both
EXEs; that observation alone does not explain their differing behavior.

The historical successful run did not retain its loaded profiler DLL or
counter base. The later bounded experiment described below does not recover
those missing historical facts. Neither the 900-second training budget nor
the ordinary product timeouts are changed.

### Retained-EXE profiler experiment

The first two diagnostic runs, 49821286773 and 49823061179, failed in the
controller before useful worker sampling. The first rejected an initially
empty RichEdit log. The second read a transient setup window after Start.
Both failures and every partial record remain retained; neither established
a product or profiler defect.

[Run 49829255712](https://github.com/matedwq/JPEGSnoop/actions/runs/49829255712),
commit `89c45c8689b9b0f9f4f5890bdb85c48801425552`, corrects only the scoped
diagnostic's window lifecycle handling. It observes each of the same three
retained EXEs once, with the fixed 60-second budget and original 129 active
JPEG inputs. All original production files, fixtures and qualification gates
remain unchanged.

Both instrumented EXEs remain active for the full budget, with four partial
exports and one report each. The final sampled worker CPU times are 58.40625
and 58.53125 seconds. The ordinary LTCG EXE reports all 129 inputs complete
after 2.1676372 seconds, produces 512 exports and 129 reports, then closes
normally. This experiment is descriptive, not a balanced product benchmark.

All 123 sampled VideoRecovery code ranges match the retained static bytes.
The actual profiler DLL is 51,200 bytes, version 14.52.37029.0, SHA-256
`cadf6d5518a6353ec3cdb538daaba2325c11e53e632e9ebf2a930d8efd52c9d3`.
The frozen exact-probe predicate finds no sample at a probe's first byte;
its alignment fields therefore remain null. Supplemental analysis identifies
20 current VideoRecovery contexts immediately after a verified QWORD probe,
with the retained R12 register four bytes off an eight-byte boundary. Those
20 derived operands do not cross a 64-byte boundary. No hardware bus-lock
event or Windows handling policy was measured, and the dynamic profiler
entry stub was outside the permitted memory-read scope. This does not prove
that misalignment caused the slowdown.

The full artifact is 514,106,129 bytes, SHA-256
`f41be7e4d276f5287f5f15c1d74a2692fd84e9f540f7dc1bb5f7e1e0086e0b4d`;
all 1,656 member CRCs pass. Independent replay verifies source, EXE, raw
sampling and process cleanup. Its verdict is `DIAGNOSTIC_ONLY`, acceptance
`UNRESOLVED`, with no profile adoption or release qualification.

## DICOM source experiment

One isolated source variant replaces repeated large-row key loads during
binary search with 3,730 immutable sorted 32-bit keys. The added table is
14,920 read-only bytes; lookup bounds, output indices, rows, text and UID
semantics are unchanged. The local experiment below did not justify adoption;
the later fixed Windows experiment supplies the separate decision recorded
after it.

The fixed local GCC experiment preserves a failed configure attempt caused
by unavailable Ninja. Its second preparation changes only the CMake generator
to Unix Makefiles. Both actual separate-translation-unit Release builds have
no LTO. Full DICOM wire output and all 7,988 independently derived queries
match exactly, including unchanged output indices for missing keys.

The one fixed 288-process cohort performed 107,424,000 lookups. Its median
candidate/reference ratio is 0.8602874827 and balanced block ratio is
0.8744369271. However, repeat-control spreads are 1.0576816610 and
1.0706719592. The retained verdict is
`INCONCLUSIVE_LOCAL_CONTROL_SPREAD`; this does not establish a qualified
performance benefit. No measurements were discarded or repeated. The old
Windows R5 failure remains unchanged.

### Prospective Windows DICOM evaluation

The separate support-only branch `R5_Dicom_Keys_Target_Evaluation` freezes
the same three-file source variant, the unchanged timed R5 caller and a
separate untimed query executable linked to the same actual forensic archive.
Each architecture has the same declared 6 untimed, 17 original-parity and
7,200 balanced process invocations. Original parity and both 5% controls
remain mandatory. No candidate timing had been observed when this plan was
fixed.

[Run 49831797618](https://github.com/matedwq/JPEGSnoop/actions/runs/49831797618),
commit `185d30c22db976b1b0565c119bc9cbc7f556ee11`, fails the build-binding
check on both architectures before any product or timing invocation. The
retained compiler commands have identical flags. CMake encodes the source
drive as `D_` inside the `/Fo` object filename, leaving the literal role
directory A or B outside the controller's absolute-path normalization rule.
The original failure remains a failure. A correction is limited to binding
and comparing that actual object-output path; it does not change the product,
compiler policy, timed caller, sample count or thresholds.

### Completed Windows result and adoption for the next candidate

[Corrected run 49838403742](https://github.com/matedwq/JPEGSnoop/actions/runs/49838403742)
passes native AMD64, native ARM64 and Linux replay. The controller correction
validates the source/target-owned encoded object path and compares declared
and executed compiler policies separately. No product or timing parameter
changes between the first and corrected Windows attempts.

Independent replay verifies all 7,223 calls per architecture, exact 3,730-tag
and 38-UID wire output, and all 7,988 query answers. The balanced B/A medians
are 0.4515381314 on AMD64 and 0.5234715360 on ARM64. Both 5% slowdown/control
gates and the predeclared positive-benefit criteria pass. The exact three-file
variant is now adopted locally for the next composed candidate. Its complete
source, binary, artifact and measurement bindings are recorded in
[the DICOM correction ledger](P7_DICOM_SORTED_KEYS.md).

This scoped result does not qualify the entire final EXE. Run 49807169918 and
the first Windows controller attempt keep their original FAIL results.

## ARM64 mixed diagnostic after the full run

[Run 49825575322](https://github.com/matedwq/JPEGSnoop/actions/runs/49825575322)
uses the retained exact reference and candidate EXEs once under a fixed
96-file diagnostic protocol. All 144 processes finish normally. Independent
replay verifies all 124,416 extracted-file records, 13,824 public logs,
576 raw process FILETIME values and before/after source and EXE identities.
This is diagnostic verification, not final qualification.

The candidate/reference wall ratio is 0.9875378346 and the balanced block
ratio is 0.9824621148. Reference and candidate repeat spreads are
1.0210888154 and 1.0622661942, so the original diagnostic timing result stays
`REVIEW_CONTROL_BIAS`. Longer wall intervals also appear in actual child
creation-to-exit measurements. The slowest pairs do not consume more total
CPU, and fallback counts do not show a consistent relationship with those
delays. No decoder or concurrency change follows from these observations.

A prospective mandatory long confirmation is now integrated locally using the original
24-file process workload and 48 complete processes per observation. Its
size is selected from reference-only latency. It is mandatory once on both
architectures, keeps all individual records and both 1.05 limits, and must
never override a primary slowdown failure. Historical primary and diagnostic
results remain unchanged. The new collection state cannot itself be used as
a qualification. This protocol is not yet a completed measurement; its
[implementation and fixed plan](P7_MIXED_LONG_CONFIRMATION.md) await the next
composed candidate run.

## Evidence identities and next boundary

The independently retained R5 summary is 30,665 bytes, SHA-256
`8ff87051f882ba94031ffee040a42d6166c3392f9bea6cbddc7f8db4562da0b3`.
The ownership summary is 69,128 bytes, SHA-256
`3fc2e2846fb1c835253f935d32c6cd102567112beaca04ef7bdb1e68b8bdb12b`.
All downloaded artifacts were checked against API size/SHA/run/head identity
and every ZIP member CRC. The summaries reference retained raw records and
independent replay results; they are not replacements for missing gates.

The remaining scoped Shell-rendering failure from run 49789225678 is still
open. This run did not execute the full UI matrix and cannot close it.
No masks, pixel tolerances, favorable sample selection, old EXE substitution
or semantic-only override is introduced.

The owner has confirmed they will check actual Windows 125%, 150% and 200%
scaling after receiving a concrete candidate that passes the automated gates.
No further machine-availability confirmation is needed. Those checks remain
pending. The unavailable 1,137- and 14,587-image owner corpora have no new
claimed results.
