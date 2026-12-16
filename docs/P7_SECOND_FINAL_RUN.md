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

## Fixed PGO counter-width / path matrix

The first scoped matrix
[49842764840](https://github.com/matedwq/JPEGSnoop/actions/runs/49842764840),
support source `f2f9ebe73e292826e8706e8c41683a9211ccde7f`, failed while compiling
its sampler: C4456, promoted by the unchanged `/W4 /WX`, found an inner loop
identifier shadowing the role index. All four product links had completed,
but no product or sampler process was launched. Its original artifact and
FAILED result are retained. The correction renamed only the six inner-loop
identifier tokens and added the failure ledger.

The corrected fixed matrix
[49845907404](https://github.com/matedwq/JPEGSnoop/actions/runs/49845907404),
support source `bc6a4f966e66da68e69562c986a71256b483bdb4` / tree
`e020b6ebbebd36dd57eafb1c5f8aabe68e423307`, launched all four declared variants
of the same private product source `94077311ba485d235407f681093cbe6f2c3679c4`.
The common compiler inputs and literal executed linker receipts were verified.
Every link retained EXACT and TRACKEH; only COUNTER32/COUNTER64 and PATH/NOPATH
varied. Every role used the same retained 129-input ordinary Batch route with
one worker and the original maximum 60-second observation.

| Variant | Process lifetime, seconds | Process CPU, seconds | Complete sample slots | Last observed Batch input count |
| --- | ---: | ---: | ---: | --- |
| COUNTER32 / PATH | 59.0488288 | 58.75000 | 59 | 0/129 |
| COUNTER64 / PATH | 60.0004784 | 59.65625 | 60 | 0/129 |
| COUNTER32 / NOPATH | 60.0003143 | 60.31250 | 60 | 0/129 |
| COUNTER64 / NOPATH | 60.0005258 | 60.25000 | 60 | 0/129 |

The run remains **FAILED / DIAGNOSTIC_ERROR**. In the first role, the first
module-snapshot call returned Win32 24; the sampler retained that error, later
recorded 59 complete slots, and exited with code 2. The controller consequently
ended that role at about 59 seconds. The other three roles reached their fixed
60-second limit. No completion notice was observed in any role. All four
retained identical partial output: the first input's 316-byte JPEG-stage report
fragment and four JPEG exports. This does not constitute one completed Batch
input or a successful training run.

Independent exact-source Linux replay using Capstone 5.0.7 verifies all 871
source bindings, four EXEs, 717 complete live-code region reads and 1,418 thread
contexts. All sampled region bytes equal their sealed static code. All twelve
function descriptors contain QWORD increments, including the requested
COUNTER32 variants. All four target/sampler/watchdog joins, zero-descendant
desktop cleanup and profile/source/input restoration are proved.

All four actually loaded the same selected onecore `pgort140.dll`, 51,200 bytes,
version 14.52.37029.0, SHA-256
`cadf6d5518a6353ec3cdb538daaba2325c11e53e632e9ebf2a930d8efd52c9d3`.
The same toolset also contained a different desktop DLL, 48,952 bytes, SHA-256
`6086970f8634a2327fe56a07c5e3fc0a0c9c607c5b9da661a127d90288f9fc35`.
The ordinary P6 helper copies its first candidate from an unsorted toolset/PATH
enumeration and removes that copy afterward; it did not retain the selected
path/hash or loaded-module identity in the historical 900-second run. The
matrix's DLL must therefore not be silently identified with that old runtime.

There are zero observed instruction-start contexts and 159 ambiguous post-PC
contexts. Register-derived post addresses have `mod8=4`; five would cross a
64-byte line for an eight-byte operation. **No executed split-lock event is
proved.** A post-PC does not establish execution of the preceding instruction,
and the experiment reads no counter memory. These observations do not identify
a Windows, compiler or hardware cause of the original timeout.

Artifact `17023267059` has 294,766,006 bytes, SHA-256
`308ccfe5912e4b2192b8794040c874a5353bfbf1ee2d4b166769dd1b2f713cf2`;
all 2,528 member CRCs and safe unique paths were verified. The independent
audit is 61,285 bytes, SHA-256
`56ec58f774e0118262f5d6cc7b2373281a21e038cd9b7e382b284eab62a640ff`.
The full Linux replay JSON equals the retained CI JSON by value while preserving
`observed_experiment_status=DIAGNOSTIC_ERROR`.

The next fixed diagnostic separates desktop/onecore runtime selection
from EXACT/NOEXACT instrumentation in a fixed four-cell comparison. It uses
two relinks after one common compile, identical EXE bytes inside each runtime
pair, explicit actual DLL identities and the same observation limits. NOEXACT
is a documented profiling option, but these diagnostic profiles are not adopted.
No product/profile policy or functional, holdout, timing or release gate is
changed by preparing that experiment.

That diagnostic ran once as
[49856046416](https://github.com/matedwq/JPEGSnoop/actions/runs/49856046416)
at source `027e0677388064e0edee75cc1795eb67a12eef44`. Its job finished with
`DIAGNOSTIC_ERROR`; the exact-source replay failure is retained below.
The retained artifact `17026669404` is 735,654,044 bytes, SHA-256
`12afa49b5e01d677651f0c42f2253484ab673f3a24a40923824b8d7d3663ecd5`.
Two connector download attempts failed without returning a download URL.
This retrieval failure is not identified as the cause of the diagnostic error.

A separate read-only transfer
[49860538709](https://github.com/matedwq/JPEGSnoop/actions/runs/49860538709)
uses source `d0d3406aa3266a34fc1184e34aa0e075f9e29b1e` to validate the original
API identities, complete archive hash and every member CRC, then retain diagnostic
metadata and split the same archive into three byte-preserving parts. It
executes no product, build or diagnostic replay and cannot grant qualification.
The original failed run is not retried. The transfer succeeded, and the complete
original archive was reconstructed locally with the same hash and all 4,960
member CRCs verified.

### Completed runtime/atomicity observations

All four planned roles were observed. Both EXACT roles reached the fixed
60-second bound with the last retained Batch title at 20/129 and 21 reports
plus 84 exports; the current file's report is not counted as an additional
completed input. NOEXACT/desktop and NOEXACT/onecore reached ordinary completion
at 6.6277615 and 6.5549867 seconds from launch, exited normally with code 0,
and each produced 129 reports plus 512 exports. Both complete output sets are
byte-for-byte identical to retained current-OFF/source940 on the same input
fixture and ordinary one-worker route: 98,301,623 output bytes per role, with
the same actual 1.8.6.9 version resources. The OFF EXE is the retained current
LTCG product, not the published 1.8.6.8 original.

The complete diagnostic still fails its strict replay at line 1084 because
EXACT/onecore records exit FILETIME zero despite marking it valid after
`Popen.wait()`. A possible asynchronous termination/wait race is not proved by
the retained API results. No zero-time exception is introduced. The unchanged
Linux replay reproduces the failure, and the original report remains unchanged.
Later owned-desktop cleanup proves zero descendants for all four roles; this
does not repair the earlier invalid exit-time capture.

The supplementary raw audit verifies all 402 live-code regions, 800 contexts,
134 module snapshot calls with no snapshot/thread errors, both linked EXEs,
all four actual loaded DLL bindings and the ordinary source/input/cleanup
evidence. There are zero instruction-start matches and 100 ambiguous post-PC
matches; neither counter identity nor execution of a preceding instruction is
proved. The audit is 456,114 bytes, SHA-256
`9a9365d7bbacc47a218630528edb37bdeecd850d94ae880a85029d8a52824576`.

The [prospective AMD64 profile policy](P6_AMD64_PROFILE_POLICY.md) changes only
the next AMD64 INSTRUMENT link to NOEXACT/COUNTER32; ARM64 retains EXACT. It
explicitly records the possibility of lost parallel probe increments. No
diagnostic PGC/PGD is adopted. All fresh training, holdout, timing, size and
final-product gates remain mandatory. The policy has passed source review and
portable checks locally; its fresh Windows experiment has not yet run.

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

## Subsequent bounded Shell observation

The separate source-observer diagnostic in
[run 49851835176](https://github.com/matedwq/JPEGSnoop/actions/runs/49851835176)
used support commit `1d62a594e0ed654b77782cc65ff87414d5ee536c`, based on the
composed candidate tree `362b74d620929ba02bd72b8046c298c1a6889268`.
Both observer EXEs compiled. Four fixed processes launched; A1 failed during
the first Open metadata hierarchy read at a child HWND/PID ownership assertion.
The failed child's exact API results were not retained, so a transient-window
explanation remains unproved. B1, B2 and A2 completed all five declared states.
The full diagnostic remains FAIL; its observer EXEs cannot qualify the product.

The Windows artifact is 12,170,311 bytes, SHA-256
`d2fb93c4d0231e72f904e8859f7a5008715344d277f6b9d3242cef53d6a5a44a`.
Independent inspection checked all 188 ZIP entries, 186 sealed files, private
source additions and builds, 48 RGB plus 48 BGRX records and all four process
joins. The completed captures retain exact controls and unchanged post-request
scenes. B1/B2 and B1/A2 differ at 14 JPEG-icon pixels in each Open, with maximum
channel difference 1; B2/A2 match. The three completed toolbar regions match.
No matching subset replaces the failed fixed cohort.

All three source requests stop at `button_rect_failed` before image extraction.
Their packets do not identify the failed button. The old fixed screen points
are also outside the actual toolbar: all 780 GetPixel values match the screen,
but none is folder-icon readback. FPU metadata matches before/after all three
requests and supplies no cause. Zero descendants and the original desktop,
registry/profile, default data-directory, cursor and caret state were restored.
The full partial-evidence audit has SHA-256
`94f5d21530aace745567aeca603a0e519e1a0a128e41d1f2c6756e7d3f615e70`.

A support-only correction at
`32021cc01021dd36e43094c40dea609dffa3d86c` adds bounded metadata readiness,
fixed offsets from the actual toolbar rectangle, and retained button results
while respecting the documented unavailable geometry of hidden buttons.
Its one portable preflight passes all 63 checks (16 positive and 47 expected
rejections), without invoking Windows or the product. The fixed Windows
observation completed as
[49860392646](https://github.com/matedwq/JPEGSnoop/actions/runs/49860392646).
It does not change production rendering, the full-RGB comparison, fixed launch
count or phase budget. The earlier strict ordinary UI failure remains open.

That fixed run also remains FAIL. Both observer EXEs compiled; all eight
metadata readiness journals reached three complete equal observations. All
four second-Open triples then failed literal full-RGB equality: sample 0 to 1
changes exactly 15 white-to-black pixels in a vertical line at the left edge
of focused empty Edit1148, while sample 1 equals sample 2. This is consistent
with caret appearance; direct caret geometry/visibility was not retained.
No source RPC, GetPixel, FPU or owned-icon observation was reached. All 36 RGB
and 36 BGRX records, 24 metadata probes, four owned exits and full outer cleanup
were verified. The exact-source replay preserves the failure.

The Windows ZIP is 11,830,697 bytes, SHA-256
`4395f32242cec1075786d4b407e6888a60be1fa4f0552b114e943f319d342177`;
all 162 entries and 160 sealed files verify. The independent summary has
SHA-256 `3c63048611fb1310e1eeb2e23a463c08364678e61d3e4cc821777149473db2c0`.
The source review identifies a concrete omitted environment step: unlike the
ordinary P44 pair controller, this diagnostic phase saved/restored the caret
interval without establishing the infinite interval before product launch.
A minimal support-only correction will restore that existing phase policy
with actual prelaunch and post-join readbacks. Captures and equality stay exact;
this preparation change is not claimed to resolve the separate Shell-icon
variation before it is observed.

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

## Next complete same-source candidate

The next complete attempt composes three reviewed corrections to the three
blockers of run 49807169918: the actual Windows-qualified DICOM key table,
the mandatory longer mixed-workload confirmation with unchanged primary
slowdown limits, and the architecture-specific P6 increment policy described
above. This is a changed candidate; neither the old failed full run nor an
unchanged failed diagnostic is retried.

The complete workflow must produce its own clean source, fresh profiles and
actual selected EXEs, execute R5 and ownership in the same run, and then execute
the full functional and strict ordinary UI matrices on those selected EXEs.
The separate Shell diagnostic can continue in parallel because it changes
only private observer/test support. Its earlier failures remain unresolved;
no diagnostic outcome supplies or overrides an ordinary product UI result.
No owner package is admitted until all mandatory automatic chains pass.
