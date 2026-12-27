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

## Frozen diagnostic 51817382662 — complete, 2026-12-26 review

Commit `96dfbfe42aadb9d67331f27754fc84942ce2aa38`; all nine jobs passed:
one byte freeze, four historical arithmetic/observation audits, two native
measurements and two independent Linux replays. The historical audits still
declare `original_input_bytes_verified=false`; they do not repair or promote
the earlier blocked runs. The new corpus is genuinely retained and shared.
Its 520600-byte `fixtures.json` SHA256 is
`3da3c6576d32f2db8a66510ad8d6e32cb9a368dc4b8b3c3e0d77827039bc51c4`.

All 852 ordinary product invocations completed with the existing exact output
and report checks. Both architectures independently reproduced their results
from the original frozen input bytes. Every new aggregate cell duration and
same-binary repeatability control passed. Times below are sums of four JPEG
Batch operations or six mixed Batch operations, not a single long process.

| Architecture / workload | Stable median, s | LTCG median, s | PGO median, s | LTCG / Stable | PGO / Stable |
| --- | ---: | ---: | ---: | ---: | ---: |
| AMD64 JPEG128 | 12.66237915 | 14.15335695 | 12.79822635 | 1.117748630 | 1.010728410 |
| AMD64 mixed4 repair | 10.66392980 | 12.06313800 | 10.95074525 | 1.131209435 | 1.026895849 |
| ARM64 JPEG128 | 12.75576245 | 12.84548690 | 12.80277550 | 1.007034033 | 1.003685632 |
| ARM64 mixed4 repair | 12.57791235 | 12.53174045 | 12.82688720 | 0.996329128 | 1.019794608 |

AMD64 LTCG fails the unchanged 5% slowdown requirement on both workloads.
PGO passes both diagnostic comparisons on both architectures. This run does
not establish the earlier hypothesized ARM64 acceleration. Relative to LTCG,
the pinned PGO EXEs are 124416 bytes smaller on AMD64 (5.0731%) and 176640
bytes smaller on ARM64 (6.9570%); runtime admission still requires all four
workloads and a direct same-source comparison.

Evidence: [complete run](https://github.com/matedwq/JPEGSnoop/actions/runs/51817382662),
[AMD64 independent replay](https://github.com/matedwq/JPEGSnoop/actions/runs/51817382662/job/160222548942),
[ARM64 independent replay](https://github.com/matedwq/JPEGSnoop/actions/runs/51817382662/job/160222548894).
The historical selection remains LTCG and the historical profile decision
remains `RETAIN_LTCG_OR_REVIEW`. No old receipt is rewritten.

## Four-mode runtime admission and exact selected-product gates — protocol

Use the existing exact EXEs from producer
`d06e3a6039c9fdce2895457e8292f2cb11f2c98d`, not a rebuild or new profile.
The original fresh profile provenance is already retained; the new question
is runtime eligibility of those exact bytes under complete, reproducible
measurement. This explicitly replaces the earlier proposed additional
training step with qualification of the retained products. It does not
retroactively change the original experiment's verdict.

Reuse the actual frozen corpus artifact `17861226284` from run `51817382662`,
ZIP SHA256 `f16506aac27713ed087bceb595703ed61dc107dee6a734ee63ece046b8a6e9b4`.
Verify the artifact producer/digest, pinned manifest and all actual inputs.
No encoded-byte regeneration, adaptive retries, sample removal, threshold
changes or product changes. The four predeclared modes are `jpeg-1`,
`jpeg-128`, `jpeg-repair-4`, and `mixed-repair-4`. Every JPEG cell sums four
complete measured Batch operations; every mixed cell sums six. Retain the
six balanced palindromic permutations, one fixed warmup and three independent
held-out product checks per mode: 768 invocations per architecture, 1536 total.

For every mode, calculate LTCG/Stable, PGO/Stable and PGO/LTCG directly from
the original cell and block times. Require reference aggregate median >=8s,
both median and median-block ratio <=1.05, and same-binary median spread
<=1.05. Preserve exact output/report equality, 300-second per-operation
completion limit and the existing 768 MiB memory bound. Preserve the original
four-mode PGO size budget and smaller-or-at-least-5%-faster benefit rule;
PGO must additionally pass all four comparisons against published Stable.
LTCG is an eligible fallback only when all four Stable comparisons pass.

Retain the complete observations even if no product qualifies. Independent
Linux replay reconstructs every observation, pairing, bound and verdict.
The new runtime receipt separates producer commit from qualification commit,
retains original profile/selection identities and explicitly has
`release_ready=false`, `selection_changed=false`. A green evidence replay
alone is not runtime admission: an empty eligible list blocks selection.

Only after that independent replay may a new provisional selection receipt
choose an eligible exact EXE. The immutable original selection remains in
its historical artifact. The provisional receipt is explicitly bound to the
new qualification commit and unchanged production source, original producer,
new runtime evidence, original profile decision and exact EXE identity.
No EXE is relinked. The same workflow then runs the full 49-case direct
published-Stable functional comparison and ordinary UI at 96 DPI, followed
by independent evidence replays. Existing output/source-offset/repair truth,
standalone repeats, diagnostics, worker parity, 18 UI scenarios, 272 states,
268 complete static pairs, four dynamic composites and the already accepted
Shell icon policy remain unchanged. These tests must use the newly selected
bytes; old LTCG functional/UI passes cannot qualify a different PGO binary.

Successful runtime, functional and 96-DPI UI gates still do not authorize a
release: the historical full native ownership/Stop blocker, remaining full
release gates and owner 120/144/192-DPI checks remain explicit. Main, Stable
tag `v1.8.6.9`, release assets and production version are not changed here.

### Stop investigation: evidence gap, not an established product defect

The original strict `reference-w128-repair0` failure at request 24 / completed
512 remains open. The reference observer records `notice->current` delivered
through an asynchronous Windows message. It is not a current worker-pool
snapshot when Stop is actually set. Both historical and native workers check
the atomic Stop flag before and after obtaining their next work index; already
started work may finish. Existing evidence cannot distinguish late message
delivery, synchronous status logging delay or another cause. The earlier
external monitor also maps `PermissionError` to an empty status sample, so
absence of a marker in those samples does not locate the actual Stop event.

Further Stop evidence must use a separately named diagnostic observer with
queue age, dispatch/Stop/finished/join timing and nonblocking supervisor state
at Stop. Buffer the additional telemetry and write it after join. Retain the
original failed report and original executable identities; instrumented
observers are neither release candidates nor substitutes for the original
qualification. Do not repeat unchanged trials until they happen to pass, and
do not relax `completed < total` or infer a product fix without new evidence.

This stage adds four predeclared AMD64 diagnostic trials (reference,
candidate, candidate, reference) and a full exact replay for each observer.
The generated observer sources, separately named binaries, buffered raw
telemetry, exact export inventories, original failed receipts and per-input
reports are retained and independently replayed. Telemetry must also retain
late queue delivery after supervisor join; its diagnostic completion status
must not turn such a strict Stop failure into a pass. Observer launch ticks
are not identical workload-start boundaries across the two harnesses.

## 2026-12-26: completed runtime evidence and export-resource investigation

Run [51898830064](https://github.com/matedwq/JPEGSnoop/actions/runs/51898830064)
at `f699eb94926bea73873c94bffeaba0fbd0c8c8e1` finished with five successful
jobs, two failed jobs and four skipped jobs. The AMD64 measurement failed
during an actual Batch export, and its independent replay correctly rejected
the incomplete report. This is not a four-mode timing-threshold rejection.

### ARM64: retained PGO runtime admission, separate remaining product gates

All four ARM64 modes, same-binary controls, duration bounds and original
PGO size/benefit rules passed; the independent replay checked 768 observations.
The new provisional selection prefers the existing PGO EXE:
`b3c9e1be377b31a9874838ce504f8a2f0fa3201981c57b490eee3d6d0bb5f7c2`,
2,362,368 bytes, 6.9570% smaller than the retained ARM64 LTCG EXE.
The original producer's rejected experiment and LTCG selection remain intact.

| Mode | PGO / published Stable median time | Verdict |
| --- | ---: | --- |
| JPEG, 1 worker | 1.005144692 | PASS |
| JPEG, 128 workers | 0.995289338 | PASS |
| JPEG + repair, 4 workers | 0.998090612 | PASS |
| Mixed + repair, 4 workers | 1.019799760 | PASS |

These results do not establish a general ARM64 speed improvement. The prior
shared matrix dependency skipped ARM64's functional/UI jobs solely because
AMD64 failed. The separate continuation on
`RC_1_8_6_9_1_ARM64_Continuation`, commit
`3139552238dd22df55fc0a1bc7f83238e786c565`, run
[51932986627](https://github.com/matedwq/JPEGSnoop/actions/runs/51932986627),
checks out the original `f699...` policy revision for every gate and reuses
the exact selected EXE. It replays the actual runtime artifact and selection,
then independently runs and replays the full 49-case functional and 96-DPI UI
gates. It neither remeasures runtime nor rebuilds the candidate. Its receipt
distinguishes workflow commit from qualification commit and keeps release,
original Stop, owner DPI and cross-architecture gates explicit.

### AMD64: missing modern exports, exact low-level cause not retained

The only complete mode was `jpeg-1`: LTCG / Stable was 1.106131847
(median block ratio 1.113769089, controls passed), while PGO / Stable was
0.989861609 (median block ratio 0.994798241, PASS). No timing conclusion is
made for the incomplete modes.

The first PGO `jpeg-128` warmup, `b-1-p2-s0`, finished all 1,025 nonempty
inputs but reported one input error. The report for `031-jpeg.bin` contained
only its 78-byte header and `Modern JPEG: Cannot write recovered JPEG`
appeared in the Batch log. Both modern exports were absent; both legacy
exports were present and byte-exact. Each expected payload was 191,995 bytes,
SHA256 `fdd1c4f91ba1803c8b2fe418676ffe9dc626e547f02d1e3e7674118b95a9052d`.
The inventory had 4,094 JPEGs plus `recovery_issues.tsv`, no temporary file,
and preserved input/database bytes. The measured peak was 327,041,024 bytes,
within the unchanged 768 MiB bound. The original observation artifact
`17895320320` is retained with ZIP SHA256
`2b19f7dca892baec273b7a24d4a433ab0f796b250120d66b617aaea6270df343`.

`SafeExport::CopyRange` returned only a Boolean. Consequently the old evidence
does not identify whether creation, reading, writing, flushing, closing or
publication failed, and does not prove a specific historical errno.

Source review found an independently actionable resource bound: the modern
carver held two input `FILE*` streams and a report, then opened a fourth stream
for its temporary output. At 128 workers that permits 512 worker streams,
before standard/process streams. Microsoft's
[`_setmaxstdio` documentation](https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/setmaxstdio)
specifies a default ceiling of 512. Signature scanning and the previous legacy
operation close their per-input streams before the modern carver runs. This
is a real capacity defect; its relationship to the missing historical errno
remains a hypothesis, even after a controlled reproducer passes.

### New source and diagnostic scope

The next investigation changes exactly `source/JpegCarver.cpp` and
`source/SafeExport.h` in production. Scanning, parser cache refills and export
copying already seek explicitly, so one owned input stream serves all three
operations. Peak modern-carver demand becomes three streams per worker.
The worker limit and CRT limit stay unchanged. Normal output/report bytes,
candidate enumeration, corruption handling and atomic no-overwrite publication
remain the acceptance contract.

The optional export failure receipt captures the first failing operation,
CRT errno, associated Windows CRT/Win32 error, source offset and requested/actual
byte counts before cleanup can replace the error. EOF does not invent an OS
error. Both primary and bounded JPEG failure paths retain those facts in the
public error and recovery report; successful reports remain byte-exact.

The new standalone harness compiles against both the pinned original source
and changed source. On native Windows AMD64 and ARM64, with `/MT` and the
unchanged default CRT limit, it must show:

1. Original source with exactly three free streams fails its first export and
   preserves only the report header.
2. Corrected source with three free streams produces both exact JPEGs and the
   complete unchanged report.
3. Corrected source with two free streams still fails, and records
   `create_temp / EMFILE` in both its public error and report.

The same harness compares nine fixtures through full scan, exact index and
saturated index: 27 routes, 426 exports, exact filenames/reports, and a separate
128-thread synchronized run. Existing entropy-cache, bounded-export, atomic
publication, exact-reuse and read/allocation-failure regressions remain active.
Linux explicitly reports Windows CRT pressure as unavailable; it cannot pass
the required Windows capacity gate.

### Fresh diagnostic product: functional qualification only

`N02ExportInvestigation.py` and `n02-export-investigation.yml` bind the exact
new source, build commands, link inputs, static imports/resources and new LTCG
EXE. Existing observers/oracles are unchanged. The new product runs all 49
direct published-Stable scenarios, then four modes on the actual frozen input
artifact `17861226284`, whose manifest remains
`3da3c6576d32f2db8a66510ad8d6e32cb9a368dc4b8b3c3e0d77827039bc51c4`.
The fixed output-check plan contains one Stable/candidate pair for `jpeg-1`,
`jpeg-repair-4` and `mixed-repair-4`, and four alternating pairs for `jpeg-128`:
14 observations total. The existing 300-second completion, 768 MiB memory,
exact-worker, desktop-cleanup and successful-Batch requirements remain intact.

Retain actual exports as deduplicated blobs before the next observation clears
its owned output directory, including partial exports when an observation
fails. Linux independently checks those bytes, input identities, reports,
completion/worker logs, full 49-case truth and the fixed observation order.
Do not retry, drop observations, normalize failed operations into passes or
make speed claims from this short functional plan.

The new product is diagnostic LTCG at the existing version resource; it is
identified by its new source/EXE hashes. Old PGO/runtime admission cannot be
transferred to rebuilt bytes. A passing resource investigation still requires
fresh profiling/runtime admission, exact UI on the new binary, full remaining
release gates and cross-architecture qualification. Main, the Stable tag and
published release assets are unchanged by these workflows.

### Stop telemetry result remains separate

All four new instrumented strict Stop trials and both full replay operations
passed, followed by independent Linux replay. They do not erase the original
`reference-w128-repair0` failure. The retained original status has
`stopped=1`, `completed=1`, `success=0`, request progress 24 and final count 512;
Stop preceded finish/join by 2,297 ms. It was not a Stop after supervisor join.

New telemetry confirms that displayed progress can be stale: in reference
trial R03 the Stop associated with delivered progress 17 occurred after a
progress-48 message had already been posted. Four observed queue ages were
78, 0, 62 and 187 ms; no pre-Stop logging cost was measurable at the captured
millisecond resolution. These facts do not locate the original queue claim
state or prove its cause. The original full ownership/Stop gate remains open;
this export-resource change does not claim to fix it.

## Corrected source: fresh PGO and independent four-mode jobs

### Completed export-resource evidence

[Run 51934231238](https://github.com/matedwq/JPEGSnoop/actions/runs/51934231238),
attempt 1 at `c42c5efd4790ff64fdcee828ca3e43dbc62d27e1`, completed all four jobs.
The new AMD64 LTCG product is 2,457,600 bytes, SHA256
`dd89fb1b853d55141caf232809286a795203fe4841df82fdf37219f529a3c440`,
with text version `1.8.6.9.1`, static runtime, and the 127 preserved resource
templates. All 49 direct Stable cases, 62 worker comparisons and 14 fixed
frozen-corpus observations passed independent Linux replay. Both native
architectures reproduced the original four-stream limit, verified the fixed
three-stream route, and retained the expected `EMFILE` failure with only two
streams available. This is functional and resource evidence, not a four-mode
speed admission and not proof of the historical missing OS error.

The separate ownership run
[51934231135](https://github.com/matedwq/JPEGSnoop/actions/runs/51934231135)
remains unqualified. The AMD64 observer exited 93 while writing its diagnostic
status log during the worker-4, 96-input longer confirmation. Its code defines
93 as a failed status-log `fwrite`, `fputc` or `fflush`; it is not a product
SafeExport result. The runner subsequently reported that its `D:` device did
not exist and could not read action manifests or save-state files. These are
direct storage-failure observations; no disk-full error was recorded. The
relationship between the observer failure and the disappearing device is an
inference because the former did not retain its exact errno. Earlier successful
ownership/recovery/Stop logs and incomplete timing do not create a qualified
AMD64 receipt. ARM64 evidence was sealed, but the mixed confirmation and overall
ownership qualification did not complete.

### Source and profile boundary

`N02FreshRuntime.py` starts at the corrected source commit above. This stage
changes only orchestration, new qualification code and this contract; production
and the established measurement/controller/oracle sources remain exact. The
version stays `1.8.6.9.1`. New build/source/EXE/profile identities distinguish the
candidate; neither old retained PGO binary nor old profile data is eligible.

The clean source package uses the 222 published Stable paths plus the three
previously reviewed N0 headers, with current committed file bytes. A new manifest
and deterministic archive bind all 225 files to this commit. The five-part text
version and numeric Windows version `1,8,6,901` are checked explicitly. The
existing clean-tree verifier checks the archive and extracted source, then the
fresh native compiler/header evidence must fit that declared closure.

Each architecture executes one fresh `P6NativeProductPgo.pipeline` with
`feasibility=True`: actual OFF, instrumentation and USE links, unchanged compile
commands/input objects, all four training modes, fresh PGD/PGC evidence, the
real profile-use link and eight small holdout observations. Feasibility omits
the older short timing schedule; it is not PGO eligibility. The new driver
retains actual training/holdout input and export bytes, including failure
partials, and separately builds the unchanged ordinary desktop controller.
Linux independently checks the complete retained profile provenance before
runtime jobs may start. Training payloads must also be disjoint from the actual
large frozen input corpus.

### Fixed runtime policy, separate evidence lifetimes

The original frozen input artifact `17861226284`, its originating run and its
manifest identity remain pinned. No inputs are regenerated for final timing.
The four modes are `jpeg-1`, `jpeg-128`, `jpeg-repair-4`, and `mixed-repair-4`.
Each mode runs on a separate fresh native machine. Within that machine all
three roles are paired: published Stable, new same-source LTCG, and new
same-source PGO. Ratios use the original observations of that one paired job;
absolute elapsed times from different machines are never divided together.

Every mode retains its three functional baselines, the same six-role warmup,
and all six palindromic permutations. Each cell contains four process
observations for JPEG modes and six for mixed repair. This remains 171
observations per JPEG mode, 255 for mixed repair, and 768 per architecture.
The eight-second reference aggregate minimum, 1.05 speed/control bounds,
300-second per-process completion and 768 MiB memory limit are unchanged.
All filenames, export/report bytes, successful completion, worker counts,
source input identities and desktop cleanup remain required.

Actual exports are retained outside measured intervals as deduplicated blobs
before the owned work directory can be cleared. Mode receipts bind their
source commit, profile evidence, executable hashes, corpus and fixed plan.
Independent selection replays all four complete mode bundles; a missing or
mismatched profile, mode, observation or byte blob blocks selection. The
unchanged original same-source PGO size/benefit rule and direct Stable parity
must both pass. A provisional selected product still has
`release_ready=false`; it requires its own exact ordinary functional/UI,
cross-architecture, ownership and owner-DPI gates.

### Storage incident mitigation

Native profiling/runtime jobs and ownership jobs use independent full Git
copies on `C:`, checked out at the exact workflow SHA, without hardlinks,
alternates or linked worktrees. This reduces dependence of source, outputs and
measurement logs on the previously unavailable `D:` workspace. Runner action
manifests and runner file commands may still depend on `D:`; this does not
guarantee immunity to another runner-device failure.

Profile evidence is uploaded before long timing begins. Each runtime mode has
its own artifact. The ownership workflow additionally uploads a distinct,
explicitly non-qualifying checkpoint after behavior/recovery/Stop and mixed
primary evidence, before the long JPEG schedule. It cannot substitute for the
mandatory final ownership artifact. Read-only storage snapshots record drive
availability and free bytes without redefining an incomplete benchmark as a
pass. Cross-architecture downloads are attempted independently so one missing
lane does not suppress evidence that exists for the others; mandatory missing
artifacts remain failures. No old failed run or REVIEW result is overwritten,
and no adaptive retries or sample removal are introduced.

The historical Stop queue-state question and ARM64 Shell Home/Gallery highlight
difference remain separate unresolved investigations. Fresh PGO/runtime
qualification does not waive either. Main, Stable and published release assets
are unchanged by this diagnostic branch.

## Completed fresh runtime: diagnosis before another admission attempt

### What run 51944090409 established

[Fresh runtime run 51944090409](https://github.com/matedwq/JPEGSnoop/actions/runs/51944090409),
attempt 1 at `8ba09e9c6951db70f2061725c38dda0dabf25e48`, completed with failure.
Both native profile producers and both independent Linux profile replays passed.
Their original producer result remains `PASS_FEASIBILITY`: four instrumented
training observations and eight ordinary holdout observations per architecture
are not the large four-mode runtime qualification.

| Architecture | LTCG bytes | PGO bytes | PGO size change |
| --- | ---: | ---: | ---: |
| AMD64 | 2,457,600 | 2,330,624 | -126,976 bytes (-5.17%) |
| ARM64 | 2,545,152 | 2,366,976 | -178,176 bytes (-7.00%) |

The exact new binary SHA256 identities are:

| Architecture/product | SHA256 |
| --- | --- |
| AMD64 LTCG | `02e19c7adf698d32b3f37fed7fb009553d226958df32ed79b68cce04d0a9f8e2` |
| AMD64 PGO | `2a0484f0e4f5827f548c7480ccf41f927e49d7c73ad2067cd036e01b4d016765` |
| ARM64 LTCG | `154cce51b5de8794b773e2132cc8faaccc4141d066698dcd7e6f7e86faf44031` |
| ARM64 PGO | `74dc9188ea84bb85e0fe5f1a5ffa7214198db673a6b222708429cfc50e145a55` |

Only 426 of the required 768 observations per architecture belong to fully
completed modes with independent Linux replay. The following ratios give the
median ratio and median paired-block ratio, respectively; all comparisons
within a row use the same native job and the original fixed observations.

| Architecture/mode | Observations | LTCG/Stable | PGO/Stable | PGO/LTCG | Original result |
| --- | ---: | --- | --- | --- | --- |
| AMD64 jpeg-128 | 171 | 1.034922 / 1.036176 | 0.994706 / 0.996276 | 0.961141 / 0.964579 | PASS |
| AMD64 mixed-repair-4 | 255 | 1.010652 / 1.053988 | 1.038456 / 1.060585 | 1.027511 / 1.070588 | REVIEW_CONTROL_BIAS |
| ARM64 jpeg-repair-4 | 171 | 1.010832 / 1.005302 | 0.997421 / 0.998144 | 0.986733 / 0.988482 | PASS |
| ARM64 mixed-repair-4 | 255 | 1.001542 / 1.005510 | 0.996223 / 0.990512 | 0.994689 / 0.989516 | PASS |

AMD64 mixed repair has same-EXE control spreads of 1.102423, 1.097157 and
1.172888 for Stable, LTCG and PGO. All three exceed the unchanged 1.05 control
bound; the paired-block slowdown ratios also exceed 1.05. This does not isolate
a product regression from the unstable controls, and it does not admit any
product. Completing the missing modes cannot turn that saved REVIEW into PASS.

### Published Stable failed one ARM64 export

ARM64 jpeg-128 job 160603738766 failed on the first measured observation,
`timing/b0-p0-s0`, after 27 successful baseline/warmup observations. The failing
image was the unchanged published Stable ARM64 executable, 2,534,912 bytes,
SHA256 `60d078b38364e327c5a8f6c1db71a4136b110b1daa1ee6077c779583caf56bb4`.
Its report states `359-jpeg.bin: Modern JPEG: Cannot write recovered JPEG`.
All 1,025 nonempty inputs were processed; the modern path produced 2,046 of
2,048 expected JPEGs, while the legacy path produced all 2,048. The retained
partial output contains 4,095 files and 1,025 reports. Exactly these two JPEGs
are missing relative to that role's successful baseline:

* `JPG/00000383_359-jpeg.bin.carver.export.000001.jpg`
* `JPG/00000383_359-jpeg.bin.carver.export.000002.jpg`

Each expected missing payload is 191,920 bytes with SHA256
`6bfeb80dde73b7a13d270707432a7bb9134bcbfd5920508c237767bea0d05563`.
All other retained output identities match. The process completed in about
28.96 seconds, with 128 workers and 351,055,872 peak private bytes, below the
unchanged time and memory limits. Source/database identities, input profile
restoration, cleanup exit 0 and zero remaining owned processes were recorded.
The old Stable report does not preserve an OS error or errno. Its old
four-stream export path is consistent with the independently demonstrated
resource limitation; this occurrence itself does not prove `EMFILE`.

### Incomplete jobs and the actual wall budget

Three jobs stopped after approximately 100 minutes, matching their configured
job budget. Their logs show `KeyboardInterrupt` in the parent wait followed by
operation cancellation; no per-process 300-second or 768 MiB violation was
reported. The accessible records do not provide a separate server cancellation
reason, so the timing agreement supports a job-budget explanation without
claiming an unavailable annotation.

| Job/mode | Saved successful observations | Complete measured blocks | Interrupted next observation |
| --- | ---: | ---: | --- |
| 160603738783 / AMD64 jpeg-repair-4 | 162 | 5 of 6 | b5-p3-s3 |
| 160603738812 / AMD64 jpeg-1 | 120 | 3 of 6 | b3-p5-s1 |
| 160603738818 / ARM64 jpeg-1 | 120 | 3 of 6 | b3-p5-s1 |

These prefixes cannot be combined with another machine's samples or promoted
to full-mode evidence. Each interrupted next call retained some sidecars and
unattributed output but no final `observation.json`. The desktop receipt ends
before observer exit/input restoration; cleanup is therefore unproven. The old
mode report still says RUNNING because its `Exception` handler did not catch
`KeyboardInterrupt`; this is not a successful or reusable timing completion.

For AMD64 jpeg-1, 171 times the observed median product duration alone is about
117 minutes. Complete measured-block cadence was about 19.1-19.8 minutes per
24 calls, implying roughly 140-145 minutes for a whole mode before final
verification/upload. These estimates explain why a 100-minute outer budget
cannot cover the schedule; they are not replacement benchmark observations.

The ARM64 jpeg-128 artifact also exposes substantial work outside the product
timer. Its 27 successful calls span approximately 1,198 seconds by retained ZIP
timestamps, while product elapsed values sum to 749.25 seconds. The remaining
448.75 seconds (37.46%) include controller lifecycle, hashing, verification and
retention, and cannot be attributed solely to one operation. ZIP timestamps
have two-second granularity. Each call has 393,026,946 source bytes and
786,010,884 export bytes. Existing checks read/hash at least
`2 * source + 3 * exports = 3,144,086,544` logical bytes outside the product
timer. Logical reads may be served by cache; no physical disk-traffic claim is
made. There are 4,096 export names but only 1,024 distinct payloads, so verifying
each target blob once per retention invocation avoids redundant target reads
while still hashing every actual source output and preserving every filename.

### Ownership continuation

[Ownership run 51944090319](https://github.com/matedwq/JPEGSnoop/actions/runs/51944090319)
at the same source retained both pre-timing checkpoints and both final native
artifacts. The independent C: clones and early uploads preserved the available
evidence; this run contains no repeated disappearance of D:. Both architectures
passed their saved behavior/recovery checks, all 16 strict Stop trials and the
four fresh 2,048-export replays under the unchanged oracle. This does not erase
the separate historical Stop failure.

AMD64 completed all 2,160 JPEG timing processes. Three reference control
spreads remained REVIEW: worker 1/24 longer (1.064187), worker 1/96 primary
(1.051811), and worker 4/24 longer (1.058628); their slowdown checks passed.
ARM64 reached its approximately 120-minute outer budget during the final
longer case: the last sealed timing report contains 2,144 of 2,160 processes.
Console evidence for later work cannot replace the missing sealed observations.
An earlier ARM64 worker-4/24 repaired reference control was already REVIEW
(1.057804). Mandatory mixed confirmations were skipped after the lane failures,
and cross-architecture admission consequently failed. Longer timeouts alone
would not satisfy these control or confirmation gates.

## Prospective retained-product diagnostics

The `RC_1_8_6_9_1_Measurement_Diagnostics` stage starts from the exact producer
commit `8ba09e9c6951db70f2061725c38dda0dabf25e48`. It adds diagnostic drivers and
workflows plus this contract. Production, every existing workflow, measurement
controller and admission oracle remain byte-identical to that parent. Version,
Main and published release assets remain unchanged. No timing selection or
release eligibility is claimed by any new diagnostic receipt.

### Original producer and new measurement provenance

The original profile artifacts, their exact `fresh-profile.json` receipts and
their independent Linux approval bytes are pinned separately for each native
architecture. Every retained profile file is rehashed against the original
inventory. The producer's full tracked-source snapshot is checked against Git
blobs at its original commit, while the current diagnostic source has its own
strict allowlist. Stable identities, ordinary controller identity, PE machines
and version resources are checked again. Producer run 51944090409/attempt 1 is
never replaced by the new measurement run in a copied receipt. The new driver
does not invoke, bypass or edit the old same-run/same-source eligibility guard.
Artifact service metadata and actual decompressed file identities are both
bound; the new CI receipt explicitly does not claim to rehash original ZIP
transport bytes when Actions downloaded and extracted them.

### Paired C:/D: and retention cost observation

Each native job runs `jpeg-1` and `mixed-repair-4` on the immutable corpus, with
six conditions: C:/D: input/work placement crossed with Stable/LTCG/PGO.
Executables, controllers, code, reports and retained blobs remain on C:.
Each mode has six warmup observations followed by two fixed, opposite
palindromic blocks of twelve observations: 30 calls per mode, 60 per native
architecture. Both paths are exercised on the same machine. This diagnostic
schedule is not a shortened substitute for any of the four mandatory runtime
modes. D: absence is an observed failure, not permission to change the plan.

Product timing retains the existing controller, 300-second completion and
768 MiB memory limits. Additional wall clocks measure invocation, validation,
and both retention implementations outside the product interval. The old
retention and new invocation-local unique-blob retention use separate C:
stores and a fixed alternating order. Both must produce the same complete
filename/size/SHA map. The new helper reads every actual output, copies missing
payloads, and verifies every distinct target blob once per call. Its cache is
never shared across observations; a later changed or corrupt blob is rechecked.
Independent Linux replay rehashes retained bytes again. Changed cache effects
are precisely why these observations remain diagnostic.

The fixed schedule may continue after a contained product error only when the
original receipts prove restoration, successful cleanup and zero remaining
owned processes. The error stays in the report and does not count as a valid
speed sample. Missing or uncertain lifecycle evidence stops the job. Interrupted
and unattributed files are retained with explicit types; catching interruption
does not manufacture an observation or cleanup result.

### Full ordinary functional matrix for both retained products

Four separate native jobs exercise AMD64/ARM64 crossed with LTCG/PGO. Each
compares the exact retained product against published Stable using all 49
ordinary functional cases and 62 worker comparisons from the unchanged
qualified-candidate oracle. Actual input/output bytes, reports, repeated-call
behavior, restoration and cleanup remain mandatory. Pinned Pillow 11.3.0
preserves fixture identities. Each bundle is independently replayed on Linux;
a final four-way replay checks shared fixture identities and output equality.
These results establish only ordinary functional behavior for these exact
products. They do not choose a product, satisfy the performance policy or close
UI, owner-DPI, ownership or historical Stop investigations.

### Live Stop pool mechanism diagnostic

A separate generated-only experiment adds pool lifetime registration and
snapshots around the actual Stop store. A counter increments immediately after
the worker's existing second Stop check, recording accepted work; live `next`,
`finished` and total counters are read before and after Stop. Registration is
protected against pool destruction. Individual atomic reads are not described
as a simultaneous snapshot. No production source or original strict Stop
oracle changes.

Natural trials follow the fixed reference/candidate/candidate/reference plan.
A separately declared control holds the final accepted item, waits for all
512 items to have been admitted while work remains unfinished, then dispatches
the queued progress request, stores Stop and releases that hold. This can show
how delivered progress differs from the pool's actual admission state. The
control's final count of 512 must retain the original strict FAIL verdict; it
is evidence of a deliberately constructed negative case, never an ownership
PASS. Actual reports, outputs, generated diffs, event ordering and cleanup are
retained for independent replay. Neither a successful control nor later
natural passes establish the cause of the old run, which lacked live pool
state. The ARM64 Shell Home/Gallery issue remains a separate open gate.

## Completed retained-product diagnostics at 935b6a8

[Functional/storage run 51968605446](https://github.com/matedwq/JPEGSnoop/actions/runs/51968605446)
and [Stop pool run 51968605380](https://github.com/matedwq/JPEGSnoop/actions/runs/51968605380)
both completed successfully on attempt 1 at
`935b6a85c43d0bd74350500defd25af8c2f493b8`: fourteen functional/storage jobs and
five Stop jobs. Their scopes remain distinct. A successful diagnostic workflow
does not promote the older failed timing or Stop observations to admission.

### Full ordinary functional coverage is established for all four products

All four native functional matrices and their independent Linux replays passed,
as did the final four-way replay. Each matrix has 49 cases, 62 worker
comparisons and 104 actual ordinary GUI observations: 98 primary observations
plus six standalone repair repeats. The totals are 196 case comparisons,
248 worker comparisons and 416 ordinary observations. All preserved actual
inputs, outputs and reports satisfy the existing functional, repair and
completion oracles. Source/profile/default-directory restoration, input
desktop restoration, successful cleanup and zero remaining owned processes
were checked by the original verifiers. Output inventories agree across the
two products and two architectures. These remain the exact four 8ba-produced
EXE identities listed above; no candidate was rebuilt or selected.

The four native bundles, four Linux receipts and final cross receipt were also
downloaded and verified locally by ZIP size, SHA256 and CRC. A complete local
read-only replay with pinned Pillow 11.3.0 reproduced all five Linux receipts
exactly. The resulting functional coverage can be attributed to these precise
binary identities, but does not establish UI, performance, ownership or owner
DPI admission.

### Paired storage and retention diagnostics

Both architectures completed all 60 prescribed observations with no failed
observations or unattributed blobs. The independent Linux replay rehashed and
verified their complete retained evidence. Local analysis additionally matched
all 120 native log rows to the fixed schedule and the 24 independently replayed
summary groups. The approximately 700 MB native diagnostic ZIPs were not
available through the local artifact-download connector; this local analysis
therefore does not claim another complete byte replay of those large bundles.

The following are product-time medians in seconds, from four measured calls
per condition. C and D conditions for an architecture used the same native
machine and the same executable. They are descriptive diagnostic observations,
not the six-block runtime admission schedule.

| Architecture/mode | Stable C / D | LTCG C / D | PGO C / D |
| --- | --- | --- | --- |
| AMD64 jpeg-1 | 27.6634 / 6.6751 | 27.8311 / 7.3425 | 26.7521 / 6.6908 |
| AMD64 mixed-repair-4 | 6.8799 / 1.8430 | 6.9975 / 2.1902 | 6.9775 / 1.8025 |
| ARM64 jpeg-1 | 39.0141 / 12.6120 | 39.1742 / 12.6622 | 38.8269 / 12.3893 |
| ARM64 mixed-repair-4 | 7.8485 / 2.1621 | 7.7081 / 2.1480 | 7.7646 / 2.1798 |

The C/D median ratios range from 3.79-4.14 for AMD64 JPEG, 3.19-3.87 for AMD64
mixed repair, 3.09-3.13 for ARM64 JPEG and 3.56-3.63 for ARM64 mixed repair.
These observations support using D for prospective input/work placement while
keeping source, executables and evidence on C. They do not identify a particular
physical device, prove a general hardware speed ratio or guarantee that D will
remain available in a later job. The earlier D-device incident is preserved.

Unique-target retention also reduced the measured retention phase under both
fixed orders. Comparing sums of paired measured observations, old-first versus
unique-first orders gave these reductions:

| Architecture/mode | Old-first reduction | Unique-first reduction |
| --- | ---: | ---: |
| AMD64 jpeg-1 | 32.15% | 30.74% |
| AMD64 mixed-repair-4 | 22.08% | 20.06% |
| ARM64 jpeg-1 | 35.83% | 35.68% |
| ARM64 mixed-repair-4 | 25.51% | 25.05% |

This is a reduction in evidence-retention wall time, not a change to the
product's execution time or a physical-I/O measurement. Every output filename,
multiplicity and content hash remains checked. Blob verification is local to
one call; the next call rechecks actual files.

Faster placement does not automatically admit LTCG. On D, diagnostic AMD64
LTCG/Stable median ratios were 1.099982 for jpeg-1 and 1.188388 for mixed repair.
PGO/Stable was 1.002339 and 0.978026 respectively. These four-call summaries
suggest a possible product difference that the full unchanged policy must
evaluate. No favorable subset, placement ratio or diagnostic observation is
carried into qualification as a timing sample.

### Stop observations and their actual boundary

Both native Stop bundles and both independent Linux receipts were downloaded
and verified by ZIP size, SHA256 and CRC. Local execution of the unchanged
read-only replay reproduced both Linux receipts exactly. All four complete
2048-export/512-report inventories also agree across architectures and roles.

All eight natural trials passed the original strict Stop oracle. At the Stop
request, each had delivered progress 1/512, `next=129`, `finished=1` and
`admitted=129`; the same values were observed immediately after the Stop store.
The final accepted/completed count was 129, with 516 exports and 129 reports.
There were therefore 383 unaccepted inputs and 128 accepted, unfinished inputs
at the observed boundary. No later increase in the accepted count was observed.

All four declared queue-exhausted controls retained the expected strict FAIL.
They delivered progress 1/512 while the live pool had accepted all 512 inputs,
finished 384 and still had 128 active. The supervisor had not joined. Recorded
message ages were 6844/8968 ms for AMD64 reference/candidate and 15453/14812 ms
for ARM64 reference/candidate. After the original Stop store and release of the
declared hold, all 512 inputs completed with 2048 exports and 512 reports.

This constructed mechanism agrees with the existing production contract: Stop
prevents new inputs from starting and allows active inputs to finish safely.
It does not establish the missing pool state in the historical failure. There
is no observed basis here for changing production to interrupt an active input,
which would change preservation and repair semantics. Any future acceptance
test that requires `completed < total` must establish actual unaccepted work at
the Stop boundary; displayed progress alone does not establish that condition.
The original strict oracle and failed receipt remain unwaived, and instrumented
control evidence does not qualify the ordinary product.

## Prospective complete runtime and exact ordinary UI

`RC_1_8_6_9_1_Retained_Qualification` starts from exact parent 935b6a8 and changes
only `N02RetainedEvidence.py`, `N02RetainedRuntime.py`, `N02RetainedUi.py`, its new
workflow and this contract. All prior controllers, admission predicates,
production sources and existing workflows remain unchanged. The retained
products keep version `1.8.6.9.1`; Main and releases are not changed by this stage.

### Exact historical verification without changing its scope

The new common helper uses the two complete retained-asset bundles from run
51968605446. The workflow checks their exact artifact IDs, names, digest,
sizes, original run/attempt and commit through GitHub metadata before writing
the new transport metadata. The original profile producer remains commit 8ba,
run 51944090409 / attempt 1. The transport bundle's 935 source/run is a separate
identity, as is the new observation source/run.

The old asset verifier runs as a real subprocess inside a separate full
checkout of exact commit 935 and tree
`3c8a46ab631edd83566bda9082d272b830517a08`. The checkout has independent Git
objects, no alternates, no linked worktree or shared hardlinks, a clean tracked
and untracked state and exact immutable dependency bytes. Its existing scope
and full asset verifier execute without modification. The environment is not
rewritten to impersonate a previous workflow run. The returned original proof
is preserved alongside explicit checker identity and current-stage binding.
The current source independently has an exact five-file change allowlist from
935. Original ZIP transport bytes are not claimed to have been rehashed when
Actions downloaded/extracted them; actual profile file bytes are rehashed by
the unchanged verifier.

### New full four-mode measurements

Eight native jobs run all four modes separately for AMD64 and ARM64. Each uses
D for actual frozen inputs and owned work, with source, products, controller,
reports and retained blobs on an independent C checkout. All three roles are
paired on that job. The complete original schedule remains: three functional
baselines, the full fixed warmup, six palindromic permutations and the existing
four/six observations per cell. That is 171 observations for each JPEG mode,
255 for mixed repair and 768 per architecture. The frozen corpus, eight-second
reference aggregate, 1.05 control/speed bounds, 300-second process limit and
768 MiB private-memory limit remain unchanged. Repetitions never adapt to a
measured result; a short reference duration remains ineligible.

Retention now uses the independently checked invocation-local unique-target
helper. All raw per-input outputs/reports, completion, source/database identity
and desktop cleanup still pass the old oracle. The new placement and retention
are declared before this full schedule; no old C/D diagnostic rows, failed
controls or incomplete mode prefixes are substituted. A failed observation
stops its mode with the failure and partial bytes preserved. Uncertain cleanup
cannot create a valid observation. D disappearance remains a failure, while
the available C evidence is retained. The 240-minute outer job budget is a
collection budget, not a relaxed product completion limit.

Every mode receives independent Linux replay. Per-architecture aggregation
requires all four complete bundles and exact independent receipts with the
same new run, attempt, source, executable/profile identities and immutable
corpus. It applies the unchanged pairwise arithmetic and original PGO
size/benefit rule. The result can state runtime eligibility and exact eligible
hashes, but creates no selected EXE or release. It preserves the actual 8ba
`PASS_FEASIBILITY` provenance rather than importing an unrelated older LTCG
selection decision.

### Exact UI for both possible products

Four additional native jobs perform the existing ordinary UI gate for both
LTCG/PGO on both architectures, before either product is selected. The old
technical `candidate-selection.json` interface contains an explicitly
`RETAINED_UNSELECTED_UI_INPUT` identity receipt, with selection, runtime and
release claims false. The comparison reference is the established frozen MFC
application with only declared version strings/numeric resources aligned.
The candidate is the unchanged retained EXE; its producer identity is separate
from the current UI observation commit.

All 18 scenarios, eight cohorts, 272 states, 268 complete static pixel pairs,
four declared dynamic composites, raw capture triples and existing restoration
checks remain required. The existing narrow AMD64 Shell icon disposition is
unchanged. ARM64 keeps full RGB and strict Open repeatability, including the
previously observed Home/Gallery distinction if it recurs. No extra Open retry,
new mask or adaptive preparation is introduced.

Linux executes the unchanged comparator on a separate replay view so generated
JSON line endings cannot alter the original Windows receipt bytes. Original
capture/receipt inventories remain exact; recomputed derived JSON values must
match their original parsed contents. Failed native UI evidence can receive
only a partial file-identity replay, with `ui_qualified=false` and a failing
CLI result. Missing captures or semantic differences remain failures.

The owner 120/144/192-DPI gate remains pending. The existing owner script is
bound to the older qualified 1.8.6.9 package and cannot be presented as a ready
1.8.6.9.1 owner kit. Native ownership, the unwaived historical Stop result and
remaining release requirements stay separate from runtime/UI evidence.

## Retained UI follow-up after 0bf7cb9

Run [51978113504](https://github.com/matedwq/JPEGSnoop/actions/runs/51978113504)
finished with 25 of 27 jobs passing. All eight native timing jobs, their
independent replays and both aggregates passed. The owner excludes AMD64
LTCG from release consideration for 1.8.6.9.1 after its 11.86% to 20.33%
regression against Stable. Keep its historical measurements and its role in
the timing controls. The 5% regression limit and PGO benefit rules stand.

The ARM64 PGO pair stopped in the version-aligned MFC reference during
`original/shell-cold`, before the first `control-load-initial` readiness
image. The failure was in the child ownership assertion after enumeration.
The old assertion did not record the Win32 error, HWND, TID or returned PID.
The independent replay correctly rejected incomplete evidence. Neither this
failure nor the earlier Home/Gallery observation receives a waiver.

### Common dialog lifetime and evidence

The Shell can destroy a control between EnumChildWindows and the inspection
of its saved HWND. The controller now validates two consecutive ordered child
lists and checks the list once more after reading the state. Only before
the first RGB read of a readiness trace can a provisional tree be discarded.
A failed owner lookup requires all of the following to establish destruction.

* The child was previously checked against the same live process and dialog.
* GetWindowThreadProcessId returned zero with no PID and Win32 error 1400.
* IsWindow reports the handle gone before and after a fresh owned child
  enumeration that excludes the handle.

Foreign owners, lost dialogs, unknown errors, unverified handles and any
ownership failure from the first capture onward still fail the observation.
Record the ordered HWND lists, errors and capture sequence in the report.
The original 15-second bound includes the initial checks. Retain every RGB
read, the first stable triple, the separate capture triple and all fixed
Open and F5 operations. Never restart a scenario or select a later triple.

The Shell readiness workflow tests deterministic failure paths and destroys
a real Win32 child during state inspection on both architectures. It uses
the same 935b6a8 asset verifier and retained products for ARM64 PGO, ARM64
LTCG and AMD64 PGO. Each pair still requires the full 18 scenarios, eight
cohorts and 272 states at 96 DPI. Linux replays the unchanged pixel and
state comparisons and verifies the new traces against desktop evidence.
The AMD64 icon policy remains narrowly scoped. ARM64 has no RGB exception.
No performance measurement, binary selection, Stop waiver, owner DPI result
or release is created by this workflow.

### Bounded Batch fixture work after the first Shell observation

In [ARM64 PGO job 161008996141](https://github.com/matedwq/JPEGSnoop/actions/runs/52071994155/job/161008996141)
the first reference Open changed from 47 to 50 children. Five handles went
away and eight appeared. All four Shell modes for both roles completed.
A different failure then stopped the 600-second `document-batch` phase.
Both Stop records show 8 inputs before Stop and 11 completed out of 512.
The last saved native state was the reopened dialog. The deadline expired
before all final evidence was available. This remains an incomplete run.

The phase constructs the Stop fixture three times. Previously each call
hashed the same immutable two-JPEG buffer and JPEG payload separately for
every expected path. Compute the expected identities once per call and
copy them into independent entries. This avoids hashing 6,770,407,173
redundant in-memory bytes across the phase. There is no cache of file
observations. The original manifest and output checks, all 512 actual
paths, the strict Stop transition and the 60/600/630-second bounds remain
unchanged. Regression tests pin both serialized fixture dictionaries from
0bf7cb9, check all file reads on creation and reuse, and reject a same-size
substitution at one path. Each workflow revision retains its own results.

### Local calendar admission and unchanged absolute RGB rule

[Run 52075108724](https://github.com/matedwq/JPEGSnoop/actions/runs/52075108724)
completed the eight Windows phases of ARM64 PGO, including the bounded
Batch phase and all 36 reports. All 268 static RGB pairs were identical.
The only comparison difference was the `file-drop` post-exit profile.
The first 27 profiles recorded 20261226 and the last nine recorded
20261227. Local midnight fell between the reference and candidate launches.
Both applications initialize the absent `General/UpdateLastChk` to the local
calendar date at configuration load. The reference uses CTime and the
candidate uses localtime_s. The comparison correctly failed.

Reserve a 90-minute interval within one Windows local day before starting
the full collection. This covers eight 630-second outer phase budgets plus
six minutes. Near midnight wait before the first application launch only.
Keep the existing job and phase limits and fail if the observed start and
finish span days. Record local timestamps with UTC offsets. Require every
one of the 36 profiles to start with the date absent and finish with the
exact observed local date and REG_SZ type, both natively and on Linux.
The original profile comparison remains mandatory. No date seeding,
system time, timezone or profile normalization is used.

AMD64 PGO in the same run failed the second fixed Document preparation
Open. [Read-only archive inspection](https://github.com/matedwq/JPEGSnoop/actions/runs/52080281817)
recovered the original PNGs from archive 17963619144. The two application
roles used the same rectangle [158,135,783,615]. This is offset by (110,44)
from [48,91,673,571] in the preceding run. All 16 differing Document pairs,
including both preparation Opens, had matching controls. Ten pairs showed
32 differing pixels and six showed 18. The literal colors and relative
positions correspond to the known Shell glyphs, but the absolute desktop
coordinates differ. The existing V2 policy rejects these observations.
They remain failures, with an explicit negative test for both translated
templates. No window is moved to fit a template, and no matching rule or
ARM64 requirement changes.

## Native integration after the Stop pool diagnostics

The prospective integration run uses the ordinary frozen MFC and native Batch
workers. Only the two test receivers observe the Stop boundary. They pump
already queued Win32 messages, keep the receiver responsive at above-normal
thread priority until the first qualifying progress message and require a live
supervisor. The Stop flag is stored before any filesystem sampling. No worker
is paused, instrumented or interrupted. No file, worker or retry is added.

For this fresh 512-input JPEG fixture, each successful input publishes one
persistent report before the worker can take another input. The receiver
probes all 512 exact paths after the store and again after join. A report
absent in the first scan was absent at the store. Even if every worker still
has one unreported input, at least 512 minus the observed reports minus the
worker count were unaccepted. This lower bound must be positive. Publication
during the scan can only decrease it. Unknown lookup errors fail. The joined
bitset must match the complete stopped report inventory. All reports and both
engines' exports must match the corresponding fresh replay bytes on that
architecture. JPEG reports include the CPU scan mode. Cross-architecture
checks continue to compare the full input and export inventories.

The original strict Stop outcome, completion count, time, memory and join
requirements still apply. Every status log is bound to its lane and replayed.
The negative controls include an exhausted queue despite partial displayed
progress, an inconclusive boundary despite fewer than 512 final completions,
a missing report and a late request. The old failure remains a failure. Its
unrecorded pool state cannot be reconstructed from the historical log.

Following the paired storage results, the native producer places only its
mixed and JPEG timing workspaces on D in a fresh run/attempt/lane directory.
The independent checkout, binaries, retained mixed inputs, checkpoint and
reports remain on C. A missing device or mismatched path blocks collection.
The outer producer budget is 240 minutes to cover setup, I/O and retention.
All per-process limits, both 5% gates, V4's 2,160 complete JPEG processes,
288 primary and 3,456 confirmation mixed processes per architecture remain
unchanged. Both roles use identical fresh JPEG output paths. Each timed
invocation additionally binds every per-input JPEG report by size and SHA256,
including warmups. Small native records are published separately for audit.

### First native run and prospective JPEG timing V5

[Run 52094915366](https://github.com/matedwq/JPEGSnoop/actions/runs/52094915366)
at 81f4c9d remains **failed**. Both native records passed local ZIP digest and
CRC verification. Replaying all 16 Stop cases, the four complete replays
and the 26 JPEG corpus/export comparisons succeeded. Each 128-worker case
completed 129 of 512 files and retained 516 exports and 129 reports. The
post-store observations prove a minimum of 256 unaccepted inputs in each
case. The 512-of-512 historical observation still fails the original check.

Both architectures completed 2,160 JPEG processes each. ARM64 passed the V4
JPEG decision. On AMD64 the 4-worker/96-input candidate confirmation spread
was 1.057631 and the 16-worker/24-input reference confirmation spread was
1.060190. No JPEG median or paired slowdown exceeded 5%. Both mixed w4
primary controls require the mandatory long confirmation, which was blocked.
Local output parity grants no timing qualification.

The old confirmation loop ran all repetitions of one position before the
next. In the affected AMD64 16-worker series, multiple launches above 300 ms
occurred close together among roughly 90-100 ms launches. The native summaries
show the delay inside Batch, including export time. They do not identify a
particular device or system service. A contiguous group of repeated launches
could therefore sample different conditions from its paired group.

For the next complete run, V5 runs each repetition in balanced order across
all four positions within its block. The raw start and end timestamps must
reconstruct that order, including warmup. Each position sums only its own
complete invocations. The native timer, eight single-process primary series,
five mandatory confirmations, BAAB warmup, eight alternating ABBA/BAAB blocks,
5% slowdown and same-binary limits, and primary slowdown veto are unchanged.
There is no filtering, adaptive extension or reanalysis of old data as V5.
After each process, full input rehashing can proceed alongside export checks.
Both finish before the next launch. The log and output checks are unchanged.

The following counts use only the faster previous **reference** primary
median per mode, aiming for roughly 4-5 seconds of summed reference time.
They are fixed on both architectures before collection. Duration estimates
do not establish eligibility.

| Workers / inputs, repair off | Reference seconds AMD64 / ARM64 | V4 | V5 |
| --- | ---: | ---: | ---: |
| 1 / 24 | 0.204 / 0.277 | 4 | 24 |
| 4 / 24 | 0.099 / 0.106 | 16 | 48 |
| 4 / 96 | 0.315 / 0.340 | 12 | 16 |
| 16 / 24 | 0.101 / 0.108 | 16 | 48 |
| 16 / 96 | 0.333 / 0.345 | 4 | 16 |

Each architecture requires 640 warmup and 5,120 scored JPEG launches.
The 288 primary and 3,456 long mixed launches remain independently required.

### Single-process controls for cases without a confirmation

[Run 52104015020](https://github.com/matedwq/JPEGSnoop/actions/runs/52104015020)
at 299624a is blocked by AMD64. All five interleaved JPEG confirmations
passed. The single-worker, 96-input, repair-off primary had median and
paired candidate/reference ratios 1.008777 and 1.003521. Its candidate
same-binary spread of 1.054223 failed. Eight individual comparison pairs
per binary determine this direct gate. The same mode also encountered
control noise in run 51944090319. Neither result is waived.

V6 increases the number of scored ABBA/BAAB blocks from eight to 64 for
**every** JPEG case without a confirmation on both architectures. These
are repair off with one worker and 96 inputs, and repair on with four
workers and 24 or 96 inputs. Each position remains one full process.
The median absolute multiplicative spread is computed from all 64 raw
same-binary repeat ratios per role. There is no summation across processes
in these modes, no new path to a confirmation and no discarded ratio.
Each mode must pass its own spread, median and paired slowdown checks at
1.05. No assumption about independence of the samples is required.

The five other primary series and all mandatory V5 confirmation counts
and orders stay intact. Both architectures now require 640 warmup and
5,792 scored JPEG launches (6,432 total per architecture). The collector
also rejects truncated direct series, a mismatched block plan, stale V5
evidence, noisy direct controls and direct slowdowns. The mixed and Stop
contracts remain unchanged. The new run uses fresh evidence throughout.

## Final 1.8.6.9.1 candidate on AMD64 and ARM64

The final run on `RC_1_8_6_9_1_Final` uses
[`n02-retained-qualification.yml`](../.github/workflows/n02-retained-qualification.yml).
The source baseline is `69c52f5599dc21716bb677d1d55a3d644f0fcef4`. The accepted
UI controller and V6 ownership tests are pinned independently of the product.
The two PGO images from producer `8ba09e9c6951db70f2061725c38dda0dabf25e48`
must match the originally approved native profile files and Linux replay.
Recheck both builds against the complete 225-file corrected source closure.
The reproduced ZIP must match its original SHA-256
`373b7cfa8f7cdc8103bc1bc68e4ca5c14eff79356feac912f2221a6504180d8e`.
There is no re-link after testing.

| Windows target | SHA-256 of the only eligible EXE for this RC |
| --- | --- |
| AMD64 | `2a0484f0e4f5827f548c7480ccf41f927e49d7c73ad2067cd036e01b4d016765` |
| ARM64 | `74dc9188ea84bb85e0fe5f1a5ffa7214198db673a6b222708429cfc50e145a55` |

Require a single source revision, run and attempt for the new observations.

* Run native R5 and the complete native application integration, including
  active Stop at 128 workers, V6 JPEG timing and mandatory mixed confirmation.
* Replay the complete 49-case ordinary product matrices with both current
  builds against Stable 1.8.6.9, including exact public report bytes. Also
  compare PGO against published 1.8.6.6 and 1.8.6.8 with the historical
  dispositions limited to their original roles. Match the candidate output
  inventories between matrices and across architectures.
* Verify 18 ordinary UI scenarios and 272 states at 96 DPI for each build.
  Keep all Shell and Batch composite rules and the real child lifetime tests.
* Require the original four-mode eligibility decision for PGO independently
  on each native runner. Keep every observation and the 1.05 limit. Both
  LTCG controls remain in testing. AMD64 LTCG is excluded from release
  selection and there is no automatic substitution for either PGO binary.
* Only a successful join may create the two single-EXE ZIPs and owner kit.
  Replay the downloaded artifact byte for byte on Linux and check the
  delivered Windows metadata natively. Numeric 1.8.6.901 corresponds to
  public 1.8.6.9.1. The run has read-only repository permissions.

Both the successful automated decision and the delivered qualification
record leave `release_ready` false. [Owner review](OWNER_DPI_CHECK_RU.md)
requires actual 120, 144 and 192 DPI and separate visual results before
publication. All earlier failed or incomplete runs retain their outcomes.

### Full navigation tree and final live memory sample

[Run 52133867081](https://github.com/matedwq/JPEGSnoop/actions/runs/52133867081)
remains blocked. In AMD64 LTCG Batch Stop preparation the two fixed Opens
showed the same input path, filename focus and controls. All three frames
within each Open matched. Between Opens exactly 8,385 pixels differed in
the navigation tree at x=58..194, y=214..277. The Windows highlight moved
from Home to Gallery. None matched the narrow accepted icon variants.
[Raw evidence](https://github.com/matedwq/JPEGSnoop/actions/runs/52140365938)
preserves the original triples. The two PGO UI runs passed independently.

A [disposable Windows observation](https://github.com/matedwq/JPEGSnoop/actions/runs/52141252007)
showed that the full namespace tree puts both entries below the Desktop
root on AMD64. Set both Explorer options `NavPaneShowAllFolders` and
`NavPaneExpandToCurrentFolder` to 1 on the isolated hosted UI runner before
any phase. Use the same settings for the entire original and candidate
cohort. Read back their types and values before, during and after collection.
Restore the two prior values, including prior absence, even on failure.
Verify the receipt against each replay on Linux. The existing controls,
full desktop, first stable triples, separate capture triples, Open counts,
F5, focus and Shell comparison code are unchanged. No change to end-user
Explorer settings or to the delivered program is involved.

The same run lost a live memory observation during a short AMD64 JPEG
invocation. A child could exit between creation and the first parent poll.
Both test drivers now signal an inherited event on successful completion
of measured Batch work and wait for acknowledgment from the memory observer.
The observer keeps the original ten millisecond sampling interval, waking
also for exit and for the signal. It reads real Windows private and peak
counters while the process is alive before acknowledgment. The last sample
is mandatory for every timed JPEG and mixed invocation on both architectures.
The independent consumer checks its presence, positive counters and the
unchanged 768 MiB private/peak pagefile ceiling. An absent signal, failed
sample, early exit or budget violation blocks qualification. The original
wall timer includes the handshake. There are no excluded launches, retries
or substitutions. This protocol lives only in the two test harnesses.

### Observe the navigation items before the first pixel

[Run 52142220368](https://github.com/matedwq/JPEGSnoop/actions/runs/52142220368)
retains the AMD64 PGO failure in the second Batch Complete preparation Open.
The root stayed selected within each process. Showing the extra Desktop
root also introduced 36 additional different icon pixels beyond the existing
32-pixel disposition. The old result remains a failure. No new coordinates,
RGB variants or relative icon positions are accepted.

The final prospective environment uses the ordinary navigation pane with
`NavPaneShowAllFolders=0` and `NavPaneExpandToCurrentFolder=1`. It keeps
both Home and Gallery visible. Both options are read back and restored as
above. An [independent native observation](https://github.com/matedwq/JPEGSnoop/actions/runs/52148531203)
found a live tree HWND with only a hidden root, no visible items and no
selection before the populated tree appeared on both architectures.

Extend the existing HWND census inside the original 15-second deadline.
Read the item count, visible handles, caret and selected flags through
read-only tree messages. Require the first two identical populated readings
with a unique selected item at the caret. No particular row is requested.
Check the control hierarchy again after the census. Preserve every reading
and independently verify the first qualifying pair on Linux across all
324 readiness traces per product. The existing three readiness images and
the separate capture triple still follow. All comparison, retry, drawing,
input and cleanup rules retain the original code and bounds.

### Fixed per-runner Shell configuration and ordinary icon initialization

[Run 52148903618](https://github.com/matedwq/JPEGSnoop/actions/runs/52148903618)
established two independent failures on the original reference before the
PGO comparison. In the ARM64 startup control, both trees already had 11
visible rows during the first pair of stable readings. The selected index
was 0 on the first Open and 1 on the second. The 8,385 differing pixels
again belonged to Home and Gallery. Waiting for population alone does not
fix which top-level node Windows selects.

On AMD64, the [retained original controls](https://github.com/matedwq/JPEGSnoop/actions/runs/52152262404)
both selected index 1. The repeat captures differed at the exact 32 folder
and JPEG icon positions during Open and 18 during Save. Even these literal
differences remain failures in same-input reference comparisons. There is
no change to the scope of the owner's existing cross-product disposition.

Before any foreground phase, use the full navigation root on Windows 11
ARM64 as in the two successful ARM64 UI jobs of run 52142220368, and the
ordinary pane on Windows Server AMD64. Retain the structural readings and
the same expand setting on both. Original and candidate share the entire
configuration within each job. Initialize the Windows small system image
list with a temporary copy of the exact P44 folder and both JPEG fixtures.
Request each icon once with SHGetFileInfoW, check its list size and index,
and hold the Shell resources across the cohort. Release only owned icon
copies and restore the settings. This does not change or clear the system
cache, inject an icon or modify product windows. Image list initialization
is a prospective environment control. Only actual strict RGB comparisons
establish repeatability.

### Preserve the scroll anchor and remove automatic expansion

[Run 52152618327](https://github.com/matedwq/JPEGSnoop/actions/runs/52152618327)
failed the ARM64 LTCG Save census. All 146 readings had 16 tree items and
the same nonzero caret outside the eight-row suffix. TVGN_FIRSTVISIBLE
starts at the viewport. The old controller could not distinguish a selected
row above it from a caret without any selected row.

[Native dialog diagnostics](https://github.com/matedwq/JPEGSnoop/actions/runs/52155222006)
found both scrolling and loss of the selected flag. With auto-expansion
enabled, 15 of 16 ARM64 dialogs ended with a caret but no selected row,
even when including the preceding rows. With auto-expansion disabled,
16 of 16 had exactly one selected row at the caret. On fresh machines the
[second diagnostic](https://github.com/matedwq/JPEGSnoop/actions/runs/52156658189)
confirmed this in 20 Opens and 20 Saves on each architecture. These are
owned control readings, not ordinary product capture evidence. The ARM64
diagnostic desktop itself showed Windows setup.

Use the same fixed roots as before and disable automatic expansion before
either role on both hosted runners. Walk TVGN_PREVIOUSVISIBLE from the
viewport as well as TVGN_NEXTVISIBLE. Preserve the anchor, the complete
ordered list of expanded rows, and each selected item. Still require the
first stable pair with a single selected item at the caret. A missing
selection or changing viewport cannot qualify. Replay the observations
independently and retain the original deadlines and complete RGB checks.

The same failed run also has an AMD64 PGO same-input failure. The
[raw controls](https://github.com/matedwq/JPEGSnoop/actions/runs/52155809637)
reproduce the 32 Open and 18 Save icon positions. Holding Shell icons in
the controller alone did not ensure identical icons in the child processes.
In the fresh AMD64 probe with automatic expansion off the first process
showed one folder variant and all 39 subsequent processes showed the other.
This is a diagnostic observation only. The fixed cold and hot startup roles
and all their comparisons remain mandatory. No automatic retries, comparison
changes, icon substitutions or extra product launches are allowed.

### Fixed ordinary navigation root and ARM64 compact spacing

[Run 52157505638](https://github.com/matedwq/JPEGSnoop/actions/runs/52157505638)
showed the remaining effect of scrolling. In the original ARM64 PGO
preparation both selected rows were at index 10 of 14. The top row moved
from 4 to 0 between Opens and 10,545 pixels differed at x=58..204,
y=216..481. On ARM64 LTCG the native startup repeats also selected index
10 but had different top rows, 4 and 0. Both comparisons failed.

In the [ARM64 spacing diagnostic](https://github.com/matedwq/JPEGSnoop/actions/runs/52159237553)
24-pixel rows alone left two possible scroll positions with the full tree.
The ordinary tree with the same compact spacing and no automatic expansion
had top row 0 and selection 1 for all 12 Opens and 12 Saves. Use those
fixed Explorer settings on ARM64 for the entire cohort. Keep the ordinary
AMD64 pane without changing its spacing. Verify each configuration and
restore every value, including prior absence. Test all 27 initial ARM64
states and each individual setting drift. No node is forced, scrolled,
hidden by the controller or chosen from observations. The original full
desktop and same-input comparisons still decide every outcome.
