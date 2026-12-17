# Native application ownership integration

This build combines the qualified P3 forensic/configuration libraries and P5
codec foundations with native application owners. It is a migration component,
not a replacement for the stable executable or a release qualification claim.
The original product source files and historical test expectations are retained.

## What is connected

`JpegsnoopNativeRuntime` owns analysis input lifetime, the original JPEG report and
image decoder, single/all JPEG extraction, decoded TIFF export, signature storage,
the original command-line parser/runner, directory enumeration, and the complete
modern GUI Batch supervisor. The frontend supplies windows, dialogs, log rendering,
and callbacks; no native owner includes MFC/ATL or depends on process-global app,
log, configuration, or worker pointers.

The Batch migration is derived from `JPEGsnoopDoc.cpp` on P3.5, not from the smaller
standalone `native_core::RunFile` example. It retains both JPEG routes, every
existing PNG/APNG, WebP, TIFF/DNG, camera RAW, HEIF/AVIF, extra-image and video route,
repair decisions, journals, adaptive-index fallback, large-file JPEG views, worker
limits, active-stage notices, and joining on Stop. A start latch replaces suspended
MFC workers, allowing the same Windows processor-group assignment before work.

The older `-b`/`-br` command-line operation deliberately remains its own historical
flow: JPEG filtering unless `-ext_all`, one legacy analysis per input, per-input
text logs, and optional legacy JPEG extraction. It is not silently redirected to
the different modern GUI Batch defaults or format selection.

P5.1, P5.2 and P5.3 sources, provenance and tests are exact imports from their
qualified branches. They build in one aggregate without edits to their historical
build files. The actual Batch now uses complete bounded P5 pixel checks through
`app::ImageValidation`; every partial/unavailable/failed or busy result retains
the original verifier, and all recovery/repair decisions remain unchanged. See
[ImageValidation.md](ImageValidation.md) for admission, coverage, exact product
evidence and deliberate diagnostic differences. WIC, restored static libwebp, and
the original HEIF fallback remain available. Missing libwebp archives stop Windows
configuration explicitly.

## Frontend ownership

Create `Configuration` with `WindowsConfigurationServices()`, load preferences,
capture the first-run flag, and complete the original EULA step. Apply
`NormalizeStartupConfiguration`, store preferences, then parse the command line.
Construct `SignatureStore` from `strDbDir` and load the `SignatureDatabase` before
creating a `Document`. The database remains immutable during Batch.

`Document` borrows configuration and signatures and owns its file, window, report,
scan decoder and marker decoder. `Image()`, `Decoder()`, `Window()` and `Log()`
provide the existing frontend data, while `DecodeHost` carries status, diagnostic,
debug, and submission callbacks. The P4.2 snapshot accessor is adopted by the
frontend consolidation separately; its qualified forensic header is not changed
here.

`RunBatch` is synchronous. A frontend may call it on a background supervisor;
that supervisor counts as worker one. `BatchObserver::progress` may be called by
multiple workers and must not throw. Copy the notice into the frontend's queue.
Do not destroy callback state, mutate signatures, or close the owning window
until the call has returned and all children have joined.

Native Document entry points and every Batch worker retain a thread-local COM
apartment reference before any preserved codec cache is created. This includes
compatible STA ownership on the GUI/CLI thread. Codec factories are therefore
released before the last native apartment reference during ordinary thread/CRT
shutdown; completion does not use `ExitProcess` to bypass destruction.

`SignatureStore` preserves the qualified original DB serialization and upgrade
ordering. Complete encodings replace the destination atomically. Invalid header
startup behavior retains the old file in `.bak` before creating defaults; other
malformed/unsupported core results remain explicit failures. `SaveLegacyReport`
retains the Windows CRT/ANSI conversion path and rejects an output alias of its
input even in Release.

## Build and qualification

Windows x64 / ARM64, in the corresponding native developer environment:

```powershell
./Restore_WebP.ps1 -Platform x64
cmake -G Ninja -S source/native_runtime -B _native_app/build -DCMAKE_BUILD_TYPE=Release
cmake --build _native_app/build --parallel 3
python tests/NativeApplicationIntegration.py --build _native_app/build --out _native_app/evidence --arch x64
```

Use `ARM64` for both architecture arguments on a native ARM64 host. The gate
checks machine type, absence of MFC/ATL/dynamic CRT imports, exact imported codec
identity, complete typed reports/rasters, candidate order/export bytes, catalogue
behavior, command-line boundary cases and filesystem DB bytes. Native Windows
additionally compares the actual new Batch with an independently built frozen
MFC product, including exact output paths/counts/source bytes, repair, repeated
JPEG 2000, large sparse files with both JPEG routes, and remaining-worker stages.
The command-line comparison observes the complete original parser state, console
messages, log bytes, and exports at identical input/output paths; each check is
reported independently so an unrelated Batch failure cannot hide CLI results.
File-error qualification also compares every 16-bit Win32 error code with the
frozen `CFileException` cause mapper and all 15 message resources on named,
unnamed, and truncated long paths. Native owners retain these original messages
without an MFC runtime or resource dependency.

Ordinary-return regression covers existing STA, existing MTA, and uninitialized
caller threads after a real mixed-codec success followed by success, pre-stopped
Batch, or an actual output I/O failure. All nine processes must exit normally;
this regression is separate from the broader active Stop stress requirement.

After the behavioral gate passes, `NativeApplicationTiming.py` checks the exact
qualified binary hashes and executes all eight historical JPEG timing modes:
24/96 inputs, repair off with 1/4/16 workers, and repair on with four workers.
Eight alternating ABBA/BAAB blocks measure both binaries twice per block after
warmup. The historical 5% same-binary spread and candidate slowdown thresholds
are retained, and all recovered bytes/counts/paths are checked on every run.
The native candidate's normal CRT shutdown is included in the measurement.
Cross-architecture comparison checks corpus/output identity; it does not combine
machine timings into a synthetic performance verdict.
The historical confirmation policy used four complete processes for each of
four repair-off cases, following run 49716550543. Fifth full run 49914406714
remains failed: x64 primary four-worker/96-input controls and ARM64 existing
four-worker/24-input confirmation controls exceeded 5%. The later uniform
five-case/four-process draft is deferred, not adopted or executed.

Prospective JPEG confirmation V3 is prepared with this fixed plan on both
architectures:

| Repair-off case | Complete processes per observation |
| --- | ---: |
| 1 worker, 24 inputs | 4 |
| 4 workers, 24 inputs | 16 |
| 4 workers, 96 inputs | 4 |
| 16 workers, 24 inputs | 16 |
| 16 workers, 96 inputs | 4 |

All five confirmations are mandatory even if their primary measurements pass.
Each retains one warmup and eight scored ABBA/BAAB blocks, every complete process
and every output check. Together with the eight unchanged primary series this
is 1,872 processes per architecture: 208 warmup and 1,664 scored. Both fast
24-input multiworker cases receive the larger count; the counts are fixed before
the next collection and are not selected from candidate performance. No new
duration floor or statistical independence is assumed. A primary slowdown
cannot be overridden, and a missing or non-PASS confirmation still blocks
qualification. The collector requires the V3 revision, exact per-case count
map, and corresponding invocation counts in warmup and scored records; an old
uniform-four report cannot be relabelled as V3.

The 5% thresholds, process boundaries, raw verdicts, and exact input/output
checks are unchanged. V3 has not yet run; future evidence must bind the new
source, policy and both native architectures. See
[JPEG confirmation V3](../../docs/P7_JPEG_CONFIRMATION_V3.md) for the retained
failures, reference-only sizing and complete job-budget limitations.
The separate mixed-family repair-on control exercises actual newly adopted native
pixel decoding and fallback, including complete/partial PSD and TIFF documents;
it keeps all original/candidate logs and exact outputs and cannot be substituted
by the historical JPEG-only measurements.

The full recovery follow-up checks missing-DHT/EOI repair at 1/2/4 workers,
standalone repair reruns, exact independent RGB truth, all stored video fixtures,
multipart reconstruction/no-overwrite failures, large TIFF/RAW/HEIF bounded
traversal, and actual stage delivery. Active Stop uses the original 512-input
corpus at one and 128 workers, both repair modes, followed by a fresh complete
replay and exact stopped-output subset checks. These run before timing so a
behavioral failure cannot be hidden behind a performance result.

Portable builds execute real portable owners and serializers, but do not execute
or claim Windows Batch qualification. `RunBatch` returns `platform_unavailable`
outside Windows so OS decode dependencies cannot disappear behind a false pass.

An ownership gate passing is not sufficient for Stable. The integrated executable
still requires the full frontend comparison, balanced reference performance,
complete stage/Stop stress and packaged release checks. The existing
P3 TIFF encoder's 512 MiB output bound remains explicit; the wider product profile
must be checked before a final unqualified compatibility statement.

### Retained CLI version failure and prospective correction

Run [49763644698](https://github.com/matedwq/JPEGSnoop/actions/runs/49763644698)
at `465cdbe205af5295933c15f18132eb94ac66aa56` remains failed on both architectures.
All 34 CLI cases and their 68 raw state records per architecture were inspected.
The eight failed execution cases were `help`, `single`, `offset-search`,
`offset-position`, `all`, `batch`, `recursive-all`, and `unicode`. Help differed
only at raw-state byte 148 (`1.8.6.8` versus `1.8.6.9`); nine text outputs differed
only at byte 18 of their version header. The other seven output pairs, including
all four extracted JPEGs, were byte-identical. All parser states and other
execution-state fields matched. Later recovery, Stop and timing steps were
skipped; this diagnosis does not qualify those steps.

The prospective correction changes only the frozen CLI observer build's single
`VERSION_STR` declaration to the validated four-part native version. The helper
first verifies the entire original header against the frozen commit, retains
the raw before/applied headers and records their identities, and restores the
original header in `finally`, including failed builds. It checks the already
copied primary `LegacyForensic.exe` and the native header before and after; both
must remain unchanged. `reference-version.json` records build/restoration status.
The complete CLI state and output comparisons remain literal equality, with no
output normalization or product change. Fresh Windows qualification is pending.

The skipped tail continues to use the unchanged primary 1.8.6.8 oracle. Its
modern per-input JPEG reports use the fixed `JPEGsnoop Modern 64-bit JPEG recovery`
header and do not contain `VERSION_STR`; mixed-family log equality, recovery,
Stop, export-byte checks and existing timing thresholds remain unchanged.
