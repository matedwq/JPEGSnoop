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

### Bounded signature comparison after the direct-loop correction

Run [49758636199](https://github.com/matedwq/JPEGSnoop/actions/runs/49758636199),
commit `855fbd7c0b08acd8843d40581d4368ed3f042d6e`, passed the actual Release-policy
binding and both exact wires. ARM64 passed every phase; its signature ratio was
`0.7640452859245181` and DICOM ratio `1.014429015760863`. On x64 the direct DICOM
loop passed at `1.0000663863686656`, with reference/candidate medians
`0.01581650` / `0.01581755` seconds. Its actual lookup loop contains only the
`FindTag` call, followed by the original direct failed-lookup/index branches
and checksum update. It has no per-lookup `require` call.

The same x64 run retained signature wall-time `REVIEW` at
`1.1471496685000173`: reference median `0.03281285` seconds, candidate
`0.03764125` seconds. The x64 result remains `BLOCKED` and cross replay remains
`FAIL`. Earlier failed measurements, their complete samples and their distinct
diagnoses remain retained. The current failure is not waived by the DICOM pass.

The measured x64 signature lookup has a concrete production difference. Its
four immutable-literal comparisons first scan the literal to NUL to construct
a `wstring_view`, then check its length and compare its contents. Calls at
RVAs `0x8c19`, `0x8ca6`, `0x8d1a`, and `0x8d63` reach the literal-length scan
at `0x17b90`. The frozen `CString` comparisons instead call the direct C-string
comparator at `0x288780`, which can return on the first unequal code unit.
This establishes extra literal-length scans in the real production lookup;
it does not attribute the entire observed wall-time gap to them.

The raw evidence belongs to
[artifact 16980487476](https://github.com/matedwq/JPEGSnoop/actions/runs/49758636199/artifacts/16980487476)
(54485904 bytes, ZIP SHA-256
`0795f124a093c00cf0eb9b434acbc2321e7859f7a23d00d7929dc5602303cfb2`).
The candidate EXE SHA-256 is
`ab00abc5ee57ff204f155ebd7c7778b77bf3af06678d582b9b8d8711088547f7`;
the frozen EXE remains
`c06677b5f6ed5550f901c172a9cfb4ef6e531877a71a51ba792289042b9b55c7`.
Native lookup bytes `[0x8b44, 0x8dc9)` are 645 bytes, SHA-256
`0e34a75e79485ffa123bf308aefe0f8e23497c3b9713b5ba4dff24a3a29d7df5`;
its length-scan leaf `[0x17b90, 0x17cd8)` is 328 bytes, SHA-256
`8c48eabce1451eb0f9c56983d6fabfc4217202d403824c32477fb709bf20dde4`.
Frozen lookup bytes `[0xac40, 0xae71)` are 561 bytes, SHA-256
`ade11a04737a9f970445064499e3f77282201f021f2133d17b6e708ab6f63f30`;
its direct comparator `[0x288780, 0x2887b6)` is 54 bytes, SHA-256
`630e605cb932ccacbe711aaeca44174794aab71eb8b5a97ecdcbbe45caefb734`.

The prospective correction changes only the four comparisons inside
`SignatureDatabase::SearchSignatureExactInternal`. It retains `CText`, cache
IDs, table layout and normal/rotated order. An explicit empty-input branch and
`wcsncmp` bounded by the trimmed input length, followed by an exact literal
terminator check, avoid the preliminary length scan without requiring a
terminator beyond an input view. The terminator is read only after successful
comparison of that many non-NUL input code units. No compiler policy, timing
oracle, sample count or threshold changes.

The existing table adapter gains a separate untimed 22-case boundary mode:
exact-size nonterminated allocations, shorter/longer mismatches, embedded NUL
and both null/non-null empty views in make/model/signature, plus an actual
database row with empty make/model. Qualification executes it after the
unchanged table timings; collection and cross replay require its complete
result and retained log hash. The immutable 3347-row/6694-lookup oracle remains
mandatory. The original `Provenance.json` records the historical port, and is
not rewritten to claim its old qualification covers this new production SHA.
The production file changes from SHA-256
`68feb477e0670fd78a01d34b8ad604d6378bf8dcc41eeb56ac4589400e54506d` to
`4b2a5b89499fe356e9d5215f94502b677d40e28263abbd7b98901baba282c750`.
Targeted portable execution preserved both wire digests. AddressSanitizer and
UBSan instrumented the actual signature database and adapter, passed all 22
boundary vectors and reproduced the complete signature wire with no diagnostic.
LeakSanitizer reported an unavailable ptrace environment; that failure was
retained separately, and no leak-check pass is claimed. Fresh Windows timing
and the final source-bound product gates remain pending.

### Qualified bounded signature lookup

[Run 49763644650](https://github.com/matedwq/JPEGSnoop/actions/runs/49763644650)
at `465cdbe205af5295933c15f18132eb94ac66aa56` passed all native R5 jobs and
independent cross replay for the new production SHA above. All four artifact
byte counts, SHA-256 digests and ZIP CRCs were checked, as were the phase-report
hashes, actual compiler/link commands, exact EXEs and source snapshots.

| Architecture | Check | Reference median, seconds | Candidate median, seconds | Candidate / reference |
| --- | --- | ---: | ---: | ---: |
| x64 | Signature | 0.03219395 | 0.02698765 | 0.8382832799 |
| x64 | DICOM | 0.01580105 | 0.01578695 | 0.9991076542 |
| ARM64 | Signature | 0.05174655 | 0.03660965 | 0.7074800156 |
| ARM64 | DICOM | 0.01233685 | 0.01249190 | 1.0125680380 |

Every median and ratio was independently recomputed from the six retained
observations. The threshold remains 1.05; no sample was removed. Both complete
table wires and all 22 boundary vectors passed on Windows x64, Windows ARM64
and Linux. Runtime modules passed 47/47, 45/45 and 47/47 respectively. The
independent codec and bounded mutation/allocation phases passed, and all 14
cross-architecture checks were true. Earlier failed runs remain failed.

Artifacts: x64 `16982047829`, ARM64 `16982995876`, portable `16982712153`, cross
`16983465279`. This qualifies the module change. It does not replace the
fresh final P6/P7 gates for the exact combined ordinary release candidate, or
the separate ownership/recovery/Stop checks.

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
