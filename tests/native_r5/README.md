# Native R5 module qualification

`native-r5-module-qualification.yml` runs the active recovery module oracles on
the source tree being checked out. It does not replace the actual product GUI,
three-way release comparison, final PGO, or clean-source release gates.

## Independent phases

| Phase | Executed evidence | Required result |
| --- | --- | --- |
| `modules` | Original C++ reader, carver, bounds, export, repair and video tests; original direct/indexed recovery scripts; RAW/HEIF budgets; exact frozen seven-format exports | Every applicable runtime case passes, including `NoLossBaselineRegression` without allowances |
| `tables` | Actual native signature and DICOM implementations through a test-only wire adapter | All 3347 signature rows and 6694 searches; all 3730 DICOM tags and 38 UID rows; fixed exact wire digests; unchanged original Windows timing controls |
| `codecs` | Unmodified P51, P52 and P53 runners, independent expected pixels and external PSD oracles | Their original component results and replayable binary/source evidence all pass |
| `bounds` | Actual native codec libraries, deterministic input mutations, allocation failure and large declared dimensions | Bounded memory, no retained tracked allocations, no changed input, deterministic repeated results, no false full-coverage result, and pre-decode rejection of declared 30000 × 30000 rasters |

The workflow runs native MSVC x64 and ARM64, plus Linux x64 with nonrecovering
UBSan for the independent codec suites and bounded codec probe. The codec
foundation's x64 SIMD implementation is built separately and exercised where
required by its unchanged original gate. ARM64 executes its native scalar
implementation; it is not reported as an AVX2 pass.

The new CMake project links the actual production recovery archive. Historical
C++ test translation units retain C++17 and their active assertions even in a
Release build. A few explicit fault variants compile the same production files
with their original fault-injection macros. The frozen reference CLIs use only
source and headers from `a3b71686340c479512bf4e1a47ba5fc873fcc6d7`.

Windows table comparison uses the frozen `LegacyForensic.exe` retained by run
49722133918. Its ownership record must identify the same frozen source pin and
its SHA-256 must match. Missing reference evidence blocks qualification. The
Linux table result is expressly limited to exact wire and missing-key behavior;
it makes no Windows timing claim.

### First final-candidate table result and scoped build correction

Run [49750524877](https://github.com/matedwq/JPEGSnoop/actions/runs/49750524877),
commit `00829f544efcfe0f548caa05d953dc423b5b84b8`, retained an ARM64 DICOM timing
`REVIEW`: reference median `0.01233215` seconds, candidate `0.01361820` seconds,
ratio `1.1042843299830118`. All 3730 tags, 38 UID rows, exact wire bytes and
bounded missing-key checks passed. Signature timing passed at ratio
`0.7709986419329341`; runtime modules, independent codecs and bounds passed.
The combined ARM64 result remains `BLOCKED`, and cross-architecture replay
remains `FAIL`. The original samples and verdict are not replaced by a retry.

The actual compiler commands showed that the frozen reference entry and decoder
were built with `/GL`, and linked with `/LTCG`, using the same MSVC 14.52.37025.
The native forensic archive also used `/GL`, but the new timed adapter caller
did not. Automatic LTCG on a `/GL` archive does not make a non-`/GL` caller
eligible for cross-module optimization. The test-only `NativeR5TablesCli`
Release target now enables IPO, matching the actual product entry and retained
reference. No production source, lookup algorithm, timing oracle, iteration
count, sample selection or 1.05 threshold changes. The effect on timings must
be established by the next predefined qualification; the flags alone are not
a performance pass.

Windows table qualification retains and checks the actual verbose compiler
commands for the caller, DICOM decoder and signature database, plus the explicit
LTCG linker command, and binds them to the exact measured EXE. Cross-architecture
replay rechecks those commands and hashes from the retained artifact.

The predefined IPO correction ran in
[49753227416](https://github.com/matedwq/JPEGSnoop/actions/runs/49753227416),
commit `1aac27d716dc4d3a3dc6afdd079f1972773820a0`. Its actual caller/library `/GL`
and linker `/LTCG` commands passed independent replay. ARM64 passed every phase;
DICOM timing passed at `1.010484634867204`. On x64 DICOM passed at
`0.9111154991514478`, but signature wall time retained a new `REVIEW`:
reference median `0.03735865` seconds, candidate `0.04132010` seconds, ratio
`1.1060383605935893`. All exact table bytes and other phases passed. The x64
combined result remains `BLOCKED`, and cross-architecture replay remains
`FAIL`. Neither this result nor the earlier ARM64 failure is discarded.

One subsequent adapter alignment is defined before measurement. The timed
caller keeps IPO and gains the documented Release `/Gy /Gw` policy, with `/Os`
only on x64, as used by the actual forensic/runtime callers and frozen entry.
This does not claim that the GUI entry uses `/Os`. The Windows wire adapter
also uses the frozen `DumpSignatureDb` transport: `_wfopen_s`, `fwrite` and
`fclose`, including the same number/item sizes and empty-string writes, instead
of timing a separate C++ stream serializer. It still executes all 3347 rows
and 6694 real signature lookups and writes the identical UTF-16 wire. The
portable UTF-16 conversion remains unchanged. Actual compiler/link commands
must satisfy and replay the architecture policy. This is a single documented
adapter correction, without production changes, flag searches, new thresholds,
different sample counts or selection of successful retries.

### Timed-loop diagnostic after the fixed policy alignment

Run [49756074449](https://github.com/matedwq/JPEGSnoop/actions/runs/49756074449),
commit `67d9ceb6abe8a39205d9d5447f39ef25ae1537fb`, passed the actual Release-policy
binding and both exact wires. ARM64 passed every phase. On x64 signature timing
passed at `0.9252608385717845`, but DICOM retained `REVIEW` at
`1.128416829928165`: reference median `0.01179090` seconds, candidate
`0.01330505` seconds. Its combined result remains `BLOCKED` and cross replay
remains `FAIL`; all three original measurements remain retained.

The measured x64 binaries reveal a specific test-only difference. The native
timed loop calls `FindTag` at RVA `0x341d`, then unconditionally calls the generic
`require` helper at `0x3439` on every successful lookup. The helper's success
path adjusts its stack, checks the argument and returns. This adds 373000 helper
calls to the measured interval. The frozen loop calls `FindTag` at `0x69034`,
then branches directly to error return 147 if either original condition fails;
it makes no such helper call. The actual `FindTag` source bodies are identical,
and their disassembled instruction/register/branch sequences agree except for
base/table addresses. This proves additional adapter work; it does not attribute
the entire observed timing ratio to that work.

The raw evidence is bound to
[artifact 16979671350](https://github.com/matedwq/JPEGSnoop/actions/runs/49756074449/artifacts/16979671350)
(ZIP SHA-256 `a13b66fc1e66384d7f31efca480b0435eedaee7bff20da24ab00a8a4375388c7`).
It contains the measured candidate EXE
`db5a7585309cf3981b41b4ab114f076dd85da70d11837952d78ef7561daa963f`
and frozen reference EXE
`c06677b5f6ed5550f901c172a9cfb4ef6e531877a71a51ba792289042b9b55c7`.
The raw native loop bytes at RVA `[0x33f7, 0x3458)` are 97 bytes with SHA-256
`386bd4c2ba6fadf166dcdb06e4a79918410012adc6f301cfe13d3e322d93f079`;
the frozen loop at `[0x69017, 0x69061)` is 74 bytes with SHA-256
`cf4de71520cbae02cb48a17af5259105f4aa45e6b74c5f6fd2e93f3d5e6d6ebb`.
These hashes refer to original PE bytes, without masking or timing adjustments.

The next scoped correction makes only `DicomTime` return an integer, uses the
frozen direct failed-lookup/index check and return 147 inside its loop, and
propagates that result through `Execute`. Successful completion still returns
zero, and all output-write/close checks remain. It does not change the generic
`require` helper, production lookup, compiler flags, timer, 100 × 3730 calls,
checksum, sample selection or threshold. The corrected timing remains pending
the next predefined native measurement.

## Bounds scope

Sixteen independent positive seeds cover BMP, PNG/APNG, GIF, baseline and
progressive JPEG, classic TIFF and BigTIFF in both byte orders, static and
animated WebP, and four PSD/PSB compression/depth profiles. Seed `0x1869c0de`
selects 512 bounded mutations for each seed. All 8192 mutations are decoded
twice. Every observed allocation position of every positive seed is then failed
once. This is deterministic bounded mutation coverage, not exhaustive fuzzing
or a universal pixel oracle for arbitrary damaged files.

The probe records each complete input before execution in a length-prefixed
corpus and records every completed observation in JSONL. The Python owner
independently verifies every input digest, count and declared memory property.
The 64 MiB tracked-allocation ceiling is an emergency guard: hitting it fails
the test. It cannot turn a runaway allocation into a passing budget rejection.
The complete process also has a separate 512 MiB memory ceiling. The eight
large-dimension headers must be rejected before entropy/raster decoding; this
does not assert that every format reports the same rejection reason.

## Results and exclusions

`collect` requires every phase, frozen baseline, architecture and exact source
snapshot to agree. `cross` requires x64 Windows, ARM64 Windows and x64 Linux
results and compares exact table bytes, original export multiplicities, the
unchanged P5 component replays, and the stable mutation corpus and semantics.
Allocation-call counts are retained but may differ by architecture.

The 28 old MFC source-wiring scripts are reported as historical-only. Likewise,
`LegacyRecoveryRegression`, `CoreEnumerationRegression`,
`BatchBoundaryHelpersRegression` and `LegacyBoundedViewRegression` extract old
MFC bodies into shims and are not native application qualification. Their native
ownership, enumeration, exception, sparse-file and Stop counterparts belong to
the P3.6 actual-application and P4 actual-GUI gates. Old C++14 compatibility and
optional earlier-optimization benchmark modes are not evidence about the new
C++23 production executable. This workflow does not claim those old shims were
executed against native product code.

The independent P51/P52/P53 reports retain `product_integration: false`; actual
production dispatch/fallback qualification remains the separate P3.6/P5 gate.
Optional external HEIF codec availability and unavailable external user
datasets are not inferred from these module results. Final published-product
behavior, resource identity, PGO and distribution size remain separate gates.

Each phase writes its own report and raw logs. Independent phases still run if
another phase fails. Source and oracle bytes are checked before and after the
run. A failed or missing phase blocks the combined qualification.
