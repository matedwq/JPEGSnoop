# P6: fixed counter-width / PATH diagnostic

Status: **LOCAL CORRECTION PREPARED / FIRST RUN FAILED BEFORE OBSERVATION /
DIAGNOSTIC_ONLY / UNRESOLVED**.
`release_ready` and `profile_adoption` remain false for every outcome, including
early completion of all inputs. This support-only experiment does not replace
P6 training, select a product, merge profiles, change a performance threshold,
or extend a prior qualification.

## Retained reason for this experiment

The second complete final attempt, at product commit
`94077311ba485d235407f681093cbe6f2c3679c4`, run
[49807169918](https://github.com/matedwq/JPEGSnoop/actions/runs/49807169918),
failed x64 instrumented `jpeg-1` training after the existing 900-second limit.
It had processed two of 129 active inputs and spent approximately 893.55 CPU
seconds. The ARM64 profile completed on the same retained input bytes. No x64
selection was produced, and ordinary UI/functional jobs were skipped. That
failed release attempt remains failed.

The bounded retained-executable diagnostic
[49829255712](https://github.com/matedwq/JPEGSnoop/actions/runs/49829255712)
used one current `pgort140.dll` for the historical and current instrumented
executables. Both consumed approximately 60 CPU seconds and reached the fixed
60-second observation limit on the first input. The current ordinary LTCG EXE
completed the 129 active inputs in approximately 2.17 seconds. Its result is
diagnostic evidence, not a new performance gate.

The frozen sampler did not capture an instruction pointer at an exact known
Video probe start. Its original alignment fields remain null. A separate raw
audit found 20 current Video contexts at the instruction immediately following
a live-byte-confirmed locked QWORD increment. Their R12 values and derived
addresses were 4 modulo 8; none of those 20 addresses crossed a 64-byte line.
The supplemental calculation does not establish a split-lock cause. A sampled
post-instruction PC does not itself prove that the preceding instruction ran;
the historical HEIF case includes a concrete direct-branch bypass.

Both retained instrumented links explicitly requested `COUNTER32`, had no link
warning, and emitted QWORD increments in the observed Video region. The
historical runtime DLL was not retained. An earlier default-counter-width run
also exhibited the 900-second symptom, so simply returning to `COUNTER64` is
not a demonstrated correction.

Microsoft documents counter width, `EXACT`, and `PATH`/`NOPATH` as separate
options. This diagnostic keeps thread-safe `EXACT` and exception tracking in
all four links. See the primary
[/GENPROFILE option reference](https://learn.microsoft.com/en-us/cpp/build/reference/genprofile-fastgenprofile-generate-profiling-instrumented-build?view=msvc-170).

## Frozen plan and source boundary

The executable policy is in
[`P6ProfilerMatrixPlan.json`](../tests/P6ProfilerMatrixPlan.json). Support code
starts from `89c45c8689b9b0f9f4f5890bdb85c48801425552`, which contains the
observed window-lifecycle correction. All five older diagnostic files and their
replay remain byte-identical. The new plan admits exactly six added support
paths; it rejects changed production, old policy, or old diagnostic files.

Private product sources are extracted with `git archive` from exact commit
`94077311ba485d235407f681093cbe6f2c3679c4`, tree
`eddefe7c833a24730cadf940bc1eb373d1c6f21b`. Every archive member and every tracked
source byte is checked. The only generated file allowed inside that private
source tree is the original x64 WebP archive restored by unchanged
`Restore_WebP.ps1`. Its actual bytes join the common link-input inventory.

No product source or original CMake file is patched. An external CMake wrapper
adds one diagnostic link option to the real `JPEGsnoopNativeGUI` target while
the product's own PGO mode is `OFF`. Existing Release compiler options, IPO,
CRT, resource generator, codecs, and application ownership are preserved.

The fixed order is:

| Role | One added `/GENPROFILE` option before the unique PGD path |
|---|---|
| `counter32-path` | `EXACT,COUNTER32,PATH,TRACKEH` |
| `counter64-path` | `EXACT,COUNTER64,PATH,TRACKEH` |
| `counter32-nopath` | `EXACT,COUNTER32,NOPATH,TRACKEH` |
| `counter64-nopath` | `EXACT,COUNTER64,NOPATH,TRACKEH` |

One common object/resource/static-library build precedes the four relinks. The
common phase does not link or run the product. Before and after every relink,
the complete actual `.obj`, `.lib`, `.res`, `.pch`, external-library, and
compiler-command identities must match. Every EXE, map, PGD, actual link log,
response file, and compiler/dependency receipt is retained.

Both executed link transcript lines are checked: the Ninja command after its
validated `[completed/total]` prefix and the exact CMake `vs_link_exe` linker
argument display. The latter has only the explicitly modelled linker-path
quotes, the template space before `/out`, and CMake's manifest embedding suffix.
No flag or path is removed. Across roles, only the declared `GENPROFILE` option
and its unique PGD path may differ. Replay repeats these checks from the actual
logs and response bytes, rather than trusting a declared build status.

## Pre-launch code descriptors

All four links finish before any product process starts. The descriptor admits
only these three source/map-owned functions:

| Source | Exact decorated-symbol prefix | Maximum complete region |
|---|---|---:|
| `source/VideoRecovery.cpp` | `?CarveFile@modernvideo@@` | 32,768 bytes |
| `source/CameraRawRecovery.cpp` | `?CarveFile@modernraw@@` | 32,768 bytes |
| `source/HeifAvifRecovery.cpp` | `?CarveFile@modernheif@@` | 32,768 bytes |

Each region needs a unique matching linked object, an exact x64 `.pdata` entry,
an executable PE section, and a complete instruction decode. Ambiguous or
unknown ownership/bounds fail before execution; the region is never broadened.
Capstone 5.0.7 is pinned for static decoding. Its actual version/library/module
identities and the MSVC `dumpbin` output are retained. The descriptor preserves
every instruction, register read/write, and direct control-transfer target.
Only supported locked memory increments with explicit 64-bit register-relative
or RIP-relative operands become candidate probe descriptors. Unknown forms
fail closed rather than requesting broader live memory access.

A generated constexpr header binds all four EXE hashes, the three regions,
every probe boundary and exact bytes, and the descriptor JSON hash into the
sampler EXE. The header, sampler identity, binaries, runtime, link receipts,
source manifest, and fixture manifest are sealed before the first product
creation. The seal tick precedes each process launch tick. There is no build,
relink, or descriptor selection between observed roles.

## Fixed runtime observation

The exact current failed profile artifact supplies the corpus:

- Artifact `17006352495`, run `49807169918`, commit `94077311…`.
- ZIP size 119,868,379 bytes; SHA-256
  `e9f0bbc6627c00a969054d40ca80f21f8bdd3efa691a5089a2b44dc5bf087e06`.
- 369 members; API identity, safe unique paths, and every member CRC are checked.
- All 130 physical input files are retained verbatim; 129 are active. No encoder
  runs, fixture regeneration, selection, or extra malformed payload is used.

Each role uses one ordinary GUI process, actual Batch setup, worker count 1,
formats `*`, recursive traversal, and repair disabled. The process lifetime is
bounded by the existing independent 60-second watchdog starting immediately
before `Popen`. A completed process closes normally within the same budget.
There is one process per role, one declared order, no retries, and no additional
roles. Separate output/profile-data directories preserve every complete or
partial report, export, and raw profiler file.

The ordinary window/Batch lifecycle is copied from the observed retained
diagnostic, with only a sealed-descriptor lookup and the four fixed role indices
as adapters. An AST check enforces that boundary. The existing desktop runner,
ownership guards, three-window setup teardown barrier, dynamic destroyed-HWND
evidence, registry restoration, and target-before-sampler termination remain.
The GitHub download token is removed before builds, observer, sampler, or product.

The external sampler receives a duplicate of the actual `Popen` creation handle
with query/read/synchronize access and a separate synchronize-only stop handle.
It checks process identity, thread owner PID, creation FILETIME, and live thread
handle state. `alignas(CONTEXT)` supplies the native layout. Every successful
suspension is paired with a checked resume, including failures. No application
lock, allocation, JSON output, or throwing call is added while suspended.
An unproved resume requires the actual target to join before sampler termination.

The sampler has 60 predeclared slots at 1 Hz. The new sampler additionally
checks process/stop state and the slot/global deadline before each read phase
and each context capture, including a final time check immediately before
`SuspendThread`. An expired slot is retained as a partial/skipped observation;
it cannot become a catch-up sample. The raw start/end ticks and completion
markers are replayed. An operation already started can finish later, but no
late context start is accepted as an earlier slot.

Permitted live memory reads are only the three sealed code regions, up to 15
instruction bytes for each independently matched start/post PC, and eight bytes
at the map-owned `__PogoRuntimeVector[3]` image slot. The latter is recorded as
an entry-call target value and is never followed. There are no counter-data,
dynamic heap, stack, injection, or memory-write operations.

Known instruction starts and known post-instruction PCs have separate raw
fields. The required integer registers are retained. Replay derives an operand
address only when the read instruction bytes literally match the sealed decode;
it reports width/alignment/cross-line arithmetic without reading that address.
Post-PC records always retain the branch-entry caveat and never prove execution
of the preceding instruction. No timing or bus-lock cause follows merely from
an address being misaligned.

All four roles must actually load the same recorded current runtime identity.
Actual DLL path, SHA, byte count, numeric versions, toolchain paths/hashes,
OS, CPUID, process CPU time, raw RIPs, and cleanup are retained. The unavailable
historical runtime cannot be attributed retrospectively to a host/runtime cause.

## Interpretation and failure handling

Missing/changed sources, unknown code bounds, altered objects/flags, an absent
role, a different loaded runtime, or unproved cleanup produce diagnostic error.
Every partial artifact is uploaded. A later role can run only after the previous
owned desktop proves no remaining descendants and the original profile/input
state is restored. No failed observation is replaced or removed.

The standalone replay can verify retained identities and raw facts; it cannot
declare the four fresh binaries qualified. The final status remains
`DIAGNOSTIC_ONLY / UNRESOLVED`, including when a variant finishes early. The
comparison can locate a counter-width or path-policy association on this host,
but one process per role is not a throughput experiment. Any product/PGO policy
change would require a separate reviewed decision and the unchanged final
qualification gates.

Focused local checks are limited to plan/source/header identity, retained
EXE/map descriptor parsing, exact link-transcript guards, and raw replay guard
logic. The local correction below has not been compiled or executed. These focused
checks do not supply runtime observations or qualify any profile.


## First matrix run: sampler compile failure retained

The single published run
[49842764840](https://github.com/matedwq/JPEGSnoop/actions/runs/49842764840),
at support commit `f2f9ebe73e292826e8706e8c41683a9211ccde7f` / tree
`5e0a820cb4cf04583cf443765ef15a4da6133081`, failed while compiling the
support-only sampler. The unchanged `/W4 /WX` flags promoted warning C4456:
the region-loop local `index` at line 428 shadowed the role-selection local
`index` at line 379 of `P6ProfilerMatrixSampler.cpp`. C2220 is the consequent
warning-as-error diagnostic. There was no linker/runtime failure in a product
process: **no product or sampler process was launched**.

The four product relinks, maps, PGDs, static descriptors, and generated header
had completed before this failure. The artifact contains no `roles/`, no
`seal.json`, no `runtime.json`, and no sampler EXE; the report retains
`roles=[]` and `DIAGNOSTIC_ERROR`. Thus a whole runtime replay is unavailable,
not a pass. The failure does not establish a cause for the earlier 900-second
profile-collection slowdown.

Retained artifact `17018884878` has 284,443,294 bytes and SHA-256
`501a60a251cc37a6d1f26b3599788ba637a94a14b34ae7f98f7dda1f1de77c79`.
All 1,700 member CRCs were verified; the expanded inventory is 720,959,817 bytes.
The complete sampler build-error log is 389 bytes, SHA-256
`c09e1afd3b5736c72d474b65317b6bfc7885c43e7c2c132dc055e221e39c5196`.
The full failed job log and original ZIP are retained without altering their
verdict.

An independent build-only audit, using exact support source `f2f9ebe…` and the
private Capstone 5.0.7 installation, verified all 871 tracked support/source
identities, all 860 private product-source files, all 96 common link inputs
(274,995,967 bytes), literal executed linker/response receipts for all four
links, and all 12 static function descriptors. Source-before and source-after
are identical. The generated header matches its retained descriptor exactly.
The audit JSON is 10,037 bytes, SHA-256
`feb30051fa96dd37bd7186923357ef5b7a356d8ed14ef09eff89f768f5864b16`.

All four variants statically contain QWORD increments with R12-relative
operands in these three functions: 383 Video, 444 CameraRaw, and 184 HEIF probes
per variant. The NOPATH function bodies are shorter than their PATH counterparts.
These are static facts only; loaded-runtime identity, sampled registers,
alignment, throughput, and cleanup observations for this matrix are NOT RUN.

The local correction changes only the six uses of the inner loop's identifier
from `index` to `regionIndex`. It preserves `/WX`, the four link policies,
source/fixture bindings, all observation deadlines, code-read limits, cleanup,
and replay semantics. No rerun or runtime observation is implied by that
identifier-only correction. The failed first run remains part of the evidence.
