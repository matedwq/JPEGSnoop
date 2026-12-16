# Fresh native product profile

This experiment belongs to the complete native Windows application. The old
MFC product's profile cannot qualify a different executable or its changed
object files. The default build remains Release LTCG until a fresh profile is
qualified for the final source tree.

## What is measured

`tests/P6NativeProductPgo.py` builds the ordinary GUI in three link modes:

1. `OFF`: the reference Release LTCG executable.
2. `INSTRUMENT`: `/LTCG /GENPROFILE:EXACT` and a new absolute PGD filename.
3. `USE`: `/LTCG /USEPROFILE` with that explicitly merged training database.

The compile-command manifest and every object, archive, PCH and resource input
must be identical across these links. The test retains actual link commands,
response files, maps, selected-library logs and source hashes. It checks the
native architecture, exact original resources, system imports, static runtime
and absence of MFC/ATL map entries. Map symbol ranges are estimates, not exact
library contribution sizes. Retained WebP and Windows decoding fallbacks are
reported as dependencies and are not claimed to have been removed.

Training runs the unmodified instrumented EXE on an owned Windows desktop. It
uses the actual Batch dialog, worker supervisor, codec dispatch, log view,
completion notice and normal shutdown. The executable has no added observer,
test entry point, callback or test environment switch. The controller uses
public window/control messages, normal window activation and read-only process metrics. Profile files
must come from successful ordinary exits. Exact PGC copies are retained before
an explicit merge; only those merged files are removed to prevent implicit
double counting. A PGOMGR summary uses a separate PGD copy.

The controller verifies that Start closes the actual setup dialog and produces
the worker-count and start log records. It restores a minimized frame and
activates the real Batch dialog before BM_CLICK; Microsoft documents that
BM_CLICK may fail in an inactive dialog. Instrumented training retains periodic
CPU, memory, window and foreground observations. Failure also retains the live
window/control tree, public log, profile snapshot, and post-join partial output
inventory/report bytes. Ordinary OFF/USE products retain the 300-second
completion and 420-second owned-desktop bounds. A failed or killed process
never supplies a successful training profile.

### Instrumentation budget correction (2026-12-16)

Runs 49720889109 and 49724606787 retain their failed x64 feasibility results.
The second run proves real setup closure at 0.0155 seconds and worker start at
0.0170 seconds, followed by continuous progress to 68/129 input files at the
300-second deadline. CPU reached 298.03125 seconds, peak sampled private memory
6,516,736 bytes, with 276 exported files and 69 completed per-input reports;
inputs and the database were unchanged. This was active EXACT instrumentation,
not an unobserved Start click or a stalled application. Full training projects
to approximately 570 seconds at the measured rate.

The new fixed INSTRUMENT-training bounds are 900 seconds for Batch completion
and 1,020 seconds for the owned desktop. The full input corpus, all worker
modes including 128, exact output checks and normal process exit remain
mandatory. The scope is only profile collection. Ordinary OFF/USE held-out
runs and all performance runs remain at 300/420 seconds and retain the 5%
regression/control thresholds. The timeout failures are not relabelled PASS.

Run 49727054494 then exposed the separate desktop controller's original
600-second argument cap before either observer could start. Its failure is
retained as infrastructure evidence. Only the separately compiled PGO desktop
controller now defines `JPEGSNOOP_PROFILE_COLLECTION_DESKTOP`, admitting the
fixed 1,020-second training bound. Every ordinary UI controller build keeps its
600-second maximum, and PGO OFF/USE invocations still request only 420 seconds.

CMake's Windows linker wrapper requires the `VERBOSE` environment variable to
retain successful linker output. Every link runs with `VERBOSE=1`; the USE link
must contain MSVC's affirmative count of functions optimized with profile data.
A successful link exit or the presence of `/USEPROFILE` alone is insufficient.

## Functional and performance gates

Training and held-out fixtures have distinct committed seeds and disjoint
positive payload hashes. Both sets include complete JPEG, PNG, WebP, TIFF,
GIF, BMP, PSD and PSB objects, including two embedded copies per source.
JPEG exercises the preserved forensic and modern recovery paths. Tests use
1, 4 and 128 requested workers, with automatic repair both off and on.

The held-out reference and optimized applications run at the same disposable
input, output, log and database paths. Every complete input stream must be
recovered at least twice. Output names, multiplicity, lengths, hashes and
per-input report bytes must match exactly. Public recovery counters match;
clock fields are parsed separately by the existing explicit summary parser.
Source files and database bytes must remain unchanged. All user-profile and
desktop changes must be restored, with no child process left running.

The fixed timing plan uses eight balanced ABBA/BAAB blocks, plus one recorded
warm-up block. Each observation sums two complete GUI Batch runs. All raw
observations are retained. No outliers, failed measurements or unfavorable
blocks are discarded. Measurements include actual Batch completion latency,
process CPU time and peak private memory; output hashing happens after Batch
completion. The existing 5% slowdown and same-binary control thresholds apply.
No timing claim is made from the feasibility run.

The optimized EXE must satisfy both the fixed cumulative size budget and a
10% limit relative to the immediate LTCG reference. Any size growth requires a
repeatable measured runtime benefit. If PGO offers no qualified benefit, keep
the reference LTCG executable. A noisy timing control remains a review result,
not a passed performance gate.

`--feasibility` tests the build/profile/normal-exit/held-out chain before the
final source tree is ready. Its explicit result is `PASS_FEASIBILITY`, with
performance and final-source qualification still pending. The current CI
workflow uses this scoped mode. Remove the flag only for the final fixed
performance experiment. Both modes keep `release_ready: false`: P7 complete
qualification and P8 packaging remain separate release requirements.

## Reproduction

Use the matching AMD64 or ARM64 MSVC developer environment on a disposable
GitHub-hosted Windows worker with an interactive session and no existing
JPEGsnoop profile. From the repository root:

```powershell
python -m pip install Pillow==11.3.0
python tests/P6NativeProductPgo.py --preflight
python tests/P6NativeProductPgo.py --out _p6_product --arch x64 --feasibility
```

The output directory must be new. Use `ARM64` on a native ARM64 worker.
The full fixed experiment uses the same command without `--feasibility`.
An independent Linux job replays retained observations, report bytes, input
identities, profile evidence, desktop cleanup and timing calculations.

Windows CI qualifies actual 96 DPI only. Owner checks at 120, 144 and 192 DPI
remain separate and must not be inferred from a changed DPI-awareness flag.

Microsoft's primary references:

- [Profile-guided optimizations](https://learn.microsoft.com/en-us/cpp/build/profile-guided-optimizations)
- [/GENPROFILE and /FASTGENPROFILE](https://learn.microsoft.com/en-us/cpp/build/reference/genprofile-fastgenprofile-generate-profiling-instrumented-build)
- [/USEPROFILE](https://learn.microsoft.com/en-us/cpp/build/reference/useprofile)
- [BM_CLICK activation requirement](https://learn.microsoft.com/en-us/windows/win32/controls/bm-click)
- [CMake VisualStudioLink/RunCommand source](https://github.com/Kitware/CMake/blob/master/Source/cmcmd.cxx)

## Bounded startup observation correction

[Run 49728502010](https://github.com/matedwq/JPEGSnoop/actions/runs/49728502010)
completed ARM64 training and the profile-use link, then its first uninstrumented
held-out process hit a controller race 16 ms after setup closed. The RichEdit
view was temporarily hidden during its first redraw. At 22 ms the preserved
failure evidence already contained the exact worker header and normal active
Batch state. The old run remains failed.

Only the existing 30-second start poll now waits for a single visible, nonempty
analysis view. Multiple views, message errors, missing startup header at the
deadline and every final log still fail. No timing interval or completion
limit changes. Memory checks also retain the OS peak pagefile counter, so
short allocations between the 10 ms samples remain bounded.

## Counter-width qualification

The preserved x64 64-bit-counter attempt in run 49728502010 reached only
two completed inputs in 900 seconds (894.55 seconds CPU), with normal active
progress and unchanged source/database bytes. Increasing training time again
is not the next experiment. The successful ARM64 profile from run 49724606787
reported `Max Probe Counter: 0x00000000094FC384 (3.64%)` and explicitly
recommended `COUNTER32` for training performance.

The next instrumented link therefore uses `/GENPROFILE:EXACT,COUNTER32` on both
architectures. Thread-safe interlocked counting, PATH/TRACKEH defaults, all four
complete training modes, seeds, memory bounds, the 900-second training limit
and all ordinary product gates remain. The instrumented EXE is retained for
inspection. The merged maximum counter must retain at least 50% headroom and
no counter-overflow diagnostic may occur. This is instrumentation only;
reference/optimized links have no profiler runtime. It makes no speed claim
for the delivered product until held-out comparison and balanced timing pass.

Microsoft's primary option reference defines these independent counter-width
and thread-safety options:
https://learn.microsoft.com/en-us/cpp/build/reference/genprofile-fastgenprofile-generate-profiling-instrumented-build
