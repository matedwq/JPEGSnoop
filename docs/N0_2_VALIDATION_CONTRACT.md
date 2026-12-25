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


## N0.2a closed — 50520732660

All four jobs PASS. Linux AMD64, Windows AMD64 and Windows ARM64 each
passed 44 historical file cases, four positive and 22 negative consistency
controls, and the original 46-request service statistics (29 complete,
5 partial, 11 unavailable, 1 failed, 17 fallbacks, maximum native concurrency 1).
Exact JSONL matches the same-lane Stable artifact: Linux 29136 bytes SHA256
83d7017fae221231a6c03a9c8ebc12ea4e167835994763466f6eb4b3d2e705ce;
Windows AMD64 and ARM64 29182 bytes SHA256
d84f4f91ce79ab696999a8a8f8d8fbf772e2c717b82532c30ce05838ee3adcb6.
The independent Linux replay passed. The separate 50283924256 mixed timing
control remains unresolved; this scoped PASS does not waive it.

## N0.2b1 — typed routes, TESTING

ValidationRoutes.h contains 18 explicit route identities and the preserved
verifier path, service versus direct-original dispatch classification, and
stable legacy family IDs (0..7). The actual Batch call sites now select
PNG/APNG, TIFF/DNG, WebP and the extra-image routes explicitly. The legacy
Validate and Verify API remains; the typed overload maps to precisely the
existing legacy admission family. DNG, JP2, J2K and JXL are excluded from
native decode as before, but no longer lose their individual identity in
the returned verification record. Unknown extra image names retain the
generic excluded route. JPEG, camera RAW and HEIC/HEIF/AVIF are classified
as direct original routes, not rerouted or counted as service executions.
SelectedVerifier describes the selected preserved call path, not a claim
that a particular OS codec was executed or that fallback covered every
frame. The original status string and reason remain unchanged. No new
public logs, no new decoding, no changes to resource limits, repairs or
carving. No new production per-family atomic counters.

Separate deterministic test-only routes.jsonl: 18 registry rows, the
existing 44 file observations linked to the exact old JSONL, and five
explicit service cases (four excluded routes with successful fallback
without native coverage, plus complete native APNG). Test-only statistics
are derived from the raw rows and independently replayed on Linux.
Three fresh native builds and same-lane exact baseline replay remain
mandatory. Cross-architecture typed route records must agree.
The ordinary Batch full integration workflow also triggers on this source
change and retains its strict output, behavior and performance gates.
N0.2b2 will bind actual per-format original verifier observations including
direct JPEG/RAW/HEIF and repair revalidation; N0.2c remains separate.
No final release qualification claim.


## N0.2b1 closed — 51614633643

All 4 typed route jobs passed, 18 registry rows + 44 historical file cases
+ five explicit service cases = 67 semantic records, exact cross replay.
Repeated N0.2a 51614633458 4/4 PASS. Full native application integration
51614633518 6/6 PASS, including all JPEG and mixed timing controls,
independent ownership qualification PASS_NATIVE_APPLICATION_QUALIFICATION.
Mixed w4 medians AMD64 18.39354405 -> 17.09221760 s (ratio .929250913);
ARM64 11.73890640 -> 11.17980035 s (ratio .952371539). Same-binary median
repeat spread AMD64 reference/candidate 1.015113606/1.017891589,
ARM64 1.021629567/1.036721571. All fixed gates passed. Earlier failed timing
remains recorded; no threshold or sample exclusion changed. These are
native application harness results, not a universal speed or final EXE claim.

## N0.2b2a — actual return-boundary evidence, TESTING

Add optional borrowed synchronous BatchObserver validationCall. Emit after
the actual existing primary service return or direct JPEG/RAW/HEIF verifier
return, and JPEG auto/standalone repair outcome. Native evidence is present
only for service calls, including excluded route results; direct-original
and repair outcome rows never claim native FULL_DECODE. JPEG and HEIF use
existing reported decoder/backend tokens, not independently inferred
runtime DLLs. Other original paths leave backend unreported. Repair outcome
is not a trace of internal revalidation calls. Callback defaults null;
no new production atomics, public output or eager decoder. Preserve
original status strings, timers and existing ValidationObserver/counters.
Test-only harness writes separate JSONL on explicit environment flag.

Compare the freshly built real Batch harness against the exact qualified
N0.2b1 harness from 51614633518, same paths, fixtures and repair-on settings;
also candidate Repair OFF must emit zero calls and preserve originals.
Nine groups incl historical JPEG repair, PNG/APNG, WebP, TIFF/DNG,
BMP/GIF, nine RAW families, HEIC/HEIF/AVIF, JP2/J2K, four retained PSD/PSB
fixtures. 27 launches per architecture. Verify output/report identities
and public semantic counters, source immutability, primary event
cardinality/path/route, fallback counts, original-verifier status and
JPEG repair outcomes. Retain raw bytes and independent Linux replay.
No installed optional codec forced; JXL and internal repair revalidation
remain N0.2b2b, as do broader standalone observer qualification and
per-codec backend proof. No product release or timing claim until gates pass.


## N0.2b2a closed — 51723234872

3/3 actual-call jobs, 4/4 route regression (51723234771), 6/6 native
ownership and timing qualification (51723234764): all PASS. 27 launches
per architecture, 32 primary events (14 service, 5 fallback, 18 direct
original), six JPEG repair outcomes with four repaired copies. JPEG
reported WIC_OK four and NOT_RUN two; HEIC/HEIF/AVIF reported WIC, not a
successful pixel proof. Exact outputs and public reports passed. Mixed
w4 median seconds AMD64 27.9767132 -> 26.6732628 (ratio .953409452),
ARM64 18.4683612 -> 17.45607595 (ratio .945188139). Candidate median
spread 1.025808103 and 1.018042321. All fixed gates passed.

## N0.2b2b — TESTING

Explicit optional modernrepair::Observer at seven repair API boundaries,
no ambient observer, allocation in callback dispatch, or additional
verification. Record actual return from JPEG standalone source integrity
(never when prior integrity is reused) and candidate integrity, PNG
default-image verification, WebP, TIFF/DNG, both RAW branches, HEIF and
extra image revalidation. Separate test-only JSONL, null by default,
borrowed synchronous data. PNG portable structural success is explicitly
STRUCTURE_ONLY. Backend only when the original verifier reports it.
Candidate paths may subsequently be published or deleted. No public log,
output, policy, repair or limit changes.

Fixed 11-group Windows trial against exact N0.2b2a harness from
51723234764: automatic and standalone JPEG, damaged PNG, WebP, TIFF/DNG,
NEF, HEIC, BMP/GIF and boxed structural JXL. Exact baseline output/report
and summary parity, original bytes, known repaired payload when
published, zero events Repair OFF, 4 standalone source checks and 15
candidate rechecks per architecture planned; 32 launches per architecture.
Independent Linux replay. Structural HEIC/JXL are not codec conformance.
Additional APNG/RAF and installed codec variants remain later gates.
Full ownership/timing regression remains mandatory. Main/release unchanged.


## N0.2b2b results — 51737874380

Scoped repair validation 3/3 PASS, route regression 51737874333 4/4
PASS, prior actual-call regression 51737874417 3/3 PASS. Each architecture
completed 32 launches, 11 fixture groups, 4 standalone source and 15
candidate checks; all output/report identities matched the pinned previous
harness. JPEG 4 auto and 3 standalone repairs; PNG/WebP/TIFF/DNG/NEF/HEIC/
BMP/GIF each one repaired copy. NEF status CODEC_UNAVAILABLE AMD64 vs
DECODE_OK ARM64; HEIC DECODE_FAILED on both, structural repair preserved.
JXL structural original preserved, no repair. No new codec coverage claim.

Full qualification 51737874328 BLOCKED: AMD64 reference-w128-repair0
requested Stop at reported 24/512 but completed 512/512 (strict subset
gate). Other reference Stop cases passed. All four AMD64 candidate and
all eight ARM64 Stop cases passed, full fresh replay both roles 2048
files each and exact parity. Failure is in frozen historical reference
observation, not a demonstrated candidate regression. Cause of late
completion not established. No test threshold/fixture/reference/Stop
driver change, no waiver, no discarded samples. Preserve failed run and
perform one fresh full qualification with the same Stop contract in
parallel with the next test-only stage; release remains blocked until
the complete fresh gate passes. Do not claim historical failure solved.

## N0.2c1 — TESTING, bounded input and deterministic mutation corpus

Opt-in test-only --resource-stress mode of actual NativeApplicationValidationTest;
production source unchanged and existing JSONL/corpus untouched. Nine
known complete seeds, each one valid, 32 truncations, 64 deterministic
single-bit mutations, eight trailing-byte cases = 945; add exact 8 MiB,
8 MiB+1 and missing input = 948 cases per lane. 64 range combinations
including uint64 max, exact EOF, rejected destination immutability and
successful byte reads. Require exact read counts, source immutability,
one fallback iff incomplete, status/counter conservation, no inconsistent
FULL_DECODE, resource rejection before read. Linux sparse >4 GiB read and
zero-read oversize validation. Windows AMD64/ARM64 fresh native builds;
Linux actual linked runtime instrumented with nonrecovering ASan+UBSan
(scalar), retain compile commands, linked sanitizer libraries and peak RSS.
Independent Linux replay reconstructs each mutation, checks raw evidence,
seed identity, limits and actual binary identities. Mutation statuses
are observations, not an oracle declaring every modified byte invalid.
This is a fixed mutation corpus, not exhaustive or coverage-guided fuzzing.
No Windows ASan claim or total process memory ceiling inferred.
New full ownership/timing qualification triggered by test source change;
no new product behavior or release change. Further N0.2c coverage and
final 1.8.6.9.1 ordinary product qualification remain pending.


## N0.2c1 closed — 51767460396

All four jobs passed. Linux actual runtime ASan/UBSan, Windows AMD64 and
ARM64 each passed 948 deterministic cases and 64 input range controls.
Identical counts each lane: 202 FULL_DECODE, 24 STRUCTURE_ONLY, 214
CODEC_UNAVAILABLE, 508 DECODE_FAILED, 746 fallback calls, 8,475,004 input
bytes read and maximum concurrent native decode 1. No sanitizer finding
in this fixed Linux corpus. Sparse >4GiB passed on Linux. Windows raw
evidence SHA256 identical. The existing replay compared seed identities
and per-lane invariants; N0.2c2 also requires per-record semantic equality
after excluding the Linux-only sparse row, without changing any outcomes.

Repeated contract and route regressions 51767460283 / 51767460286 4/4
each. Full ownership 51767460628: all native/portable jobs, including all
Active Stop and exact fresh replay, passed. ARM64 mixed confirmation passed
(11.2235748 -> 10.42171265 s, ratio .928555548). AMD64 long mixed w4
18.99495665 -> 17.95339310 s, ratio .945166311, slowdown PASS, candidate
median spread 1.050322919 > 1.05 by 0.000322919. Strict repeatability gate
BLOCKED, downstream cross blocked. No assertion of regression-free final
product, no rounding-based waiver or altered threshold. Previous Stop
failure remains historical evidence; its cause is not established.

## N0.2c2 — TESTING, coverage-guided fuzzing

Test-only Clang libFuzzer target links the actual ImageValidation runtime,
read-only input boundary, native PNG/APNG/BMP/GIF/WebP/TIFF/PSD/PSB codecs,
scalar build, ASan and nonrecovering UBSan. Fixed 8 routes, 8192 execution
units each, 65536 total, nine exact prior seeds, fixed seeds 186901..186908,
16 KiB input envelope, 10s individual timeout, 300s route wall bound,
1536 MiB fuzzer RSS limit, 128 MiB allocation limit. Every fuzz unit uses
an owned temporary input, real service and one sentinel original verifier,
checks source bytes, route and admission counters, fallback cardinality,
status conservation, complete coverage consistency. No external decoder
execution claimed by the sentinel. Preserve generated corpora, raw logs,
binary, instrumented compile commands, symbol evidence and any crash
artifacts. Independently replay original corpus and results. This is a
bounded coverage-guided trial, not exhaustive codec conformance, Windows
sanitizer proof or an application-wide memory ceiling.

No production source change. New full ownership/timing qualification
triggers via tests/NativeApplicationFuzz.cpp; same unmodified timing and
Stop gates. Release qualification remains blocked until the fresh complete
gate passes. Next after scoped fuzz success and outstanding full gate:
close N0.2 and build the exact ordinary 1.8.6.9.1 candidate, preserving
AMD64/ARM64 packaging and the final 1.8.7 target.


## N0.2c2 scoped closure — 51781567529

2/2 PASS, all 65536 execution units (8192 per route), no registered
sanitizer or contract failure, independent evidence replay. Prior 948
case stress records agree semantically across all three platforms.
Final generated corpus files by route PNG/APNG/BMP/GIF/WebP/TIFF/PSD/PSB:
44/46/41/55/88/119/37/43 (473 total). Retained artifact 17847521032,
SHA256 ee5462b446895aff8560fb982cc94b8618291dae1b3f553344197986b73df6b7.
Full integration 51781567401 still running at decision time. Scoped
N0.2c2 PASS; full N0.2 release gate not waived or marked passed.

## RC preparation — separate branch, preliminary only

Public textual version 1.8.6.9.1; fixed Windows numeric resource
1.8.6.901, mapping the 9.1 suffix as 9*100+1, leaving .902 etc. up to
.999 and reserving 1.8.7.0 for final 1.8.7. This mapping is a proposed
implementation decision, not a five-field numeric version or a change
to public release numbering. AMD64 and ARM64 in PE strings and package
filenames. About already uses AMD64/ARM64. Exact previous source closure
222 files plus three new headers; enforce all 21 existing source changes
(including two version files) and three new headers, preserve all other
Stable closure bytes, regenerate clean README only. Build both native
ordinary LTCG EXEs from the prepared 225-file source, inspect PE machine,
fixed and text version resources, normal/delayed imports, single-EXE
archives, replay. No publication; Main and historical assets unchanged.
Fresh actual compiler closure, PGO selection, ordinary functional and UI
qualification with explicit version-only comparison policy, complete
timing/Stop and owner acceptance remain mandatory. This preparation is
not final source closure qualification or selected release binaries.


## Preliminary RC build — 51783060187 PASS

4/4 jobs. Exact 225-file source, native LTCG AMD64 2451968 bytes
SHA256 00bee8a19d343e0dbddec4a7d0b6efd27639445ba19df4673713a8173401c2bd;
ARM64 2541568 bytes
SHA256 204d2cf41af9acdd2f4a430b312342dab67ceeb3b52fec338a0d2da248b12546.
13 normal imports each, zero delayed imports, text 1.8.6.9.1, fixed
1.8.6.901, exact ZIP replay. Not selected release binaries.

51783060061 blocked on both native lanes by the CLI observer's
four-component VERSION_STR regex before CLI comparison. Other seven
behavioral gates passed. Shared N02VersionPolicy handles the public
text/fixed PE mapping in the CLI and GUI oracle, preserves the exact
version-only alignment and all comparison thresholds, historical
four-part behavior, and AMD64 selection naming. No production changes.
Fresh RC workflow reuses the qualified P7 gates: 225-file source,
actual compiler closure, PGO/LTCG selection, 49-case functional and
ordinary UI, R5 and same-run native ownership including Stop/timing.
Do not duplicate native ownership on RC pushes; use reusable workflow.
Historical final aggregate is not invoked for new release; final
owner kit, DPI, direct Stable 1.8.6.9 comparison and publication
remain pending. No release readiness claim.


## RC qualification preparation correction — 51786800334

The second preliminary run 51786800301 passed all four jobs and retained
the exact same 225-file source ZIP SHA256
be5e0a4fce6a9efdbe1a2b7efa808bf872c2c3a2db9f7d305c7b080c60217113.
The final preparation passed the portable UI/Stop protocol guards and
explicit version policy, then failed before source packaging:
git ls-tree on the separately rooted published Stable commit returned
"fatal: not a tree object". Downstream final jobs were skipped, not
failed product tests. Stable tag v1.8.6.9 and Main independently verified
to point at 096c322f3175d8be074957f931da4e60eca3453f; tree
a1aabeb098b54f5fd6a9af9785d2a705f48ab370. Explicitly fetch the pinned
published tag into the local CI object store before both preparation
paths and verify the fetched commit and tree, producer/parent ancestry
and unchanged checked-out HEAD. No checkout of Stable or substitution
of mutable Main. Final preparation also requires exact source ZIP
identity against the successful preliminary build. Preserve all old
evidence and all previous acceptance gates. No production C++ changes,
no public release, Main unchanged. Fresh full RC qualification required.


## N0 final core qualification — 51781567401

All 6 jobs PASS at e2b2cbb558aeaf6e7a6defcccc5532e36246eb68.
Independent PASS_NATIVE_APPLICATION_QUALIFICATION, errors empty.
Mixed w4 long medians AMD64 18.2543300 -> 17.2270075 s
(ratio .943721709, candidate repeat spread 1.024045840);
ARM64 11.71525485 -> 10.99590860 s (ratio .938597473,
candidate repeat spread 1.024379269). Both fixed control and slowdown
gates passed. Full native ownership, Stop and timing now qualified
at the N0 parent, not yet at the versioned RC.

RC preliminary 51788414806 4/4 PASS, unchanged source ZIP.
RC qualification 51788414814 failed at ancestry proof after successfully
fetching the exact published Stable tag and checking its commit/tree:
"fatal: Not a valid commit name aefaaf0913e7ae0c322ed316d038287ba2112039".
The final workflow inherited default shallow checkout in prepare_clean;
the preliminary workflow already used fetch-depth: 0. Correct all four
remaining shallow checkouts in the RC workflow (prepare_clean,
ordinary_functional, ordinary_ui, replay_functional) so the complete
history is available for all source/ancestry and replay requirements.
Require non-shallow preparation explicitly. Keep pinned tag fetch,
exact ZIP SHA256 and all original test gates. No change to production
source, no threshold change, no release. Prior failed runs retained.


## RC exact ordinary qualification — 51798518529

18 PASS, 2 FAIL, 1 SKIP. Clean source, R5 (4/4), profile experiments and
selection (both architectures), independent profile replay, 49-case
ordinary functional matrix and cross replay, 18 GUI scenarios / 272
states per architecture and independent UI replay all passed.
Both profile experiments completed but performance_pass=false,
size_pass=true, decision RETAIN_LTCG_OR_REVIEW. The exact selected
products are LTCG, not newly rebuilt: AMD64 2452480 bytes
565b2f1f9f6519796990c2cf4b35a981325d6d94c4350c8cc232d2e65c0e34f7;
ARM64 2539008 bytes
12d281779a4a9ecf69ce922a450c5cdccd61ea0b450a54ca075408f6f4464b8e.
GUI at 96 DPI: AMD64 254 exact RGB, 14 previously allowed literal Shell
icon differences, ARM64 268 exact, four dynamic composites each.
No additional UI tolerance or static parity claim for dynamic foreground.

Native ownership AMD64 blocked by frozen reference-w128-repair0,
request 24/512, completed 512/512, identical historical failure pattern.
Candidate 24/512 ->136/512 PASS; all candidate Stop cases passed, full
fresh replay both roles 2048 exact files. Other native/portable jobs passed.
Timing confirmation skipped because strict Stop failed. This is not a
final qualification PASS. Do not repeat until a convenient PASS or
change the historical strict gate. Root cause of late Stop remains unproven.

## Exact selected RC vs published Stable — TESTING

Separate verification branch preserves original selected commit and
artifacts; source scope restricts changes to new test scripts, workflow
and documentation. Pin selected EXE hashes, original artifact digests,
producer identity and successful profile/functional/UI replay receipts.
Pin published Stable tag and actual released EXE hashes. Fresh two-role
49-case ordinary Batch runs (plus historical standalone repeat checks)
on AMD64 and ARM64, exact inventory including source offsets, output
and repair bytes, logical video journal aliases and per-input reports,
independent pixel truth and diagnostics, raw retained evidence replay.
Two representative ordinary GUI timing modes (jpeg-128, mixed-repair-4)
use the unchanged P6 balanced eight-block, two-repeat plan plus warmup
and strict 5% gates. Preserve all samples, report failure rather than
waive. This timing trial is not all possible workloads.

Separately run fixed 4 paired trials of the exact retained reference and
candidate AMD64 ownership harnesses at 128 workers / Repair OFF. Keep
original failing report, each raw Stop status, completed-file byte proof
and periodic diagnostic samples of output count and marker visibility.
Samples are not atomic and cannot establish cause on their own.
Historical strict Stop oracle remains unchanged; any all-complete
trial fails, even if all outputs match. This diagnostic is not a replacement
for a full same-source ownership and timing qualification. No release
or owner acceptance claim. Main and the exact selected EXEs remain unchanged.


## Direct Stable comparison — 51808412879

Functional 49/49 PASS each native architecture, exact retained output
inventories, reports, independent truth and diagnostic contract.
Stop diagnostic eight strict trials PASS (reference completed
155/147/249/297; candidate 166/95/128/107). Most samples could not
observe the marker before process exit; root cause not established.
The full original ownership gate remains blocked.

Direct ordinary timing AMD64: JPEG128 1.8311699 ->2.01868165 s
ratio 1.102399974, median block ratio 1.104447341; mixed4
.4148176 ->.4781899 s ratio 1.152771483, block ratio 1.151090989.
Both control gates PASS, slowdown gates FAIL. Actual measured regression
relative to published Stable, not merely a timing repeatability failure.
ARM64 JPEG128 ratio .998276238 PASS; mixed4 .992621375 slowdown PASS,
control FAIL (reference/candidate repeat spread 1.066904244/1.057863468).
All historical evidence retained. Do not publish either candidate.

## Performance isolation — TESTING

No production changes or EXE selection change. Separate branch, bind
exact published Stable, selected LTCG RC and previously built PGO RC
from pinned original profile artifacts, check profile report hash and
selection. PGO remains previously rejected; it is diagnostic only.
Re-run independent replay of all four prior direct comparison artifacts
at their original checkout, including blocked results; successful replay
does not change blocked timing verdict.

Fixed longer same-host experiment: 1024 JPEG inputs and 64 images in
each of eight mixed formats, plus previous negative/empty controls,
same P6 generator/holdout seed. Two workloads JPEG128 and mixed4 Repair
ON. Six palindromic blocks using every permutation of three roles,
two observations per binary per block, one fixed warmup block, 42
timed/warmup invocations plus three held-out checks per workload.
Require identical output and public report inventories for every
role and repeat, independently check retained observations. Strict 5%
median and block-ratio slowdown and same-binary repeatability gates,
minimum Stable median 8s for this longer experiment. A short duration
or control failure is explicit nonqualification, never rounded away.
Report both LTCG and PGO comparisons regardless of outcome, not select
a convenient winner. If PGO explains the slowdown, next step is a
fresh controlled training/qualification plan and full exact candidate
qualification; if not, investigate actual runtime hot paths. The long
diagnostic does not erase the earlier slowdown or replace required
complete ownership and owner acceptance. Main/release unchanged.


## Long diagnostic 51812396464 — BLOCKED, measurements retained

Two functional artifact replays passed; two native measurements
completed all fixed blocks but failed regenerating fixture identities
during replay; two short timing artifact replays failed at the same
fixture equality assertion; new independent replay skipped. The exact
cause of regenerated bytes differing is not established. Original
encoded timing inputs were not uploaded, so full input-byte replay
cannot be reconstructed by trusting the manifest alone.

AMD64 long JPEG128: Stable 3.17199445 s, LTCG 3.5569859 (+12.1372%),
PGO 3.20811825 (+1.1388%); controls PASS, PGO slowdown PASS.
Mixed4: 1.93429295 / 2.25943635 / 2.06270795 s; LTCG +16.8094%,
PGO +6.6389%, both comparisons control FAIL and slowdown FAIL.
ARM64 JPEG128: 2.41987865 / 2.4105724 / 2.15832535 s;
LTCG -0.3846%, PGO -10.8085%. Mixed4:
1.7216258 / 1.723134 / 1.602867 s; LTCG +0.0876%, PGO -6.8981%.
Both ARM64 control and slowdown gates PASS. All four workloads fail
the predeclared 8s minimum Stable single-observation median. These
are diagnostic measurements only. No re-selection or release claim.

## Frozen performance isolation — TESTING

Generate the previous sized corpus once on AMD64 and upload actual
input bytes plus fixture manifest. Both architectures consume the
same artifact; verify every source byte, length, prefix/gap, duplicated
payload and SHA256 against manifest before/after execution and during
independent replay. Do not regenerate compressed bytes to prove parity.
Keep all three original binary identities and prior fixed six-block
palindromic role order. New fixed observation cell is a sum of four
complete ordinary JPEG128 invocations or six mixed4 invocations.
This is accumulated measured Batch time, not a claim of a continuous
8-second single process. Minimum Stable median remains 8s per new
aggregate cell; original results remain ineligible under old rule.
5% slowdown, block-ratio and same-binary spread unchanged. 420
measured/warmup invocations and six holdout checks per architecture.
No adaptive retry or discard. Raw observations retained; shared
input bytes retained separately. Audit previous four timing artifacts
for recorded fixture structure, binary identity, exact observations,
reports, independent arithmetic and preserved verdict only; explicitly
do not claim historical input-byte replay. All earlier evidence
retained. PGO benefits are promising but not sufficient to replace
selected EXE until full controlled qualification. Production unchanged.
