# P7 codec validation cost: bounded implementation and local evidence

Status: local behavior verified; Windows behavior and performance pending.
This record does not change any previous `FAIL`/`REVIEW`, select a release
executable, or make `release_ready` true.

## Change and source identities

The implementation was prepared from final integration commit
`44fa6c5738b75609c6008d49b11cf12f173e39a5`. Only two operations in the application's
own `source/native_codecs/Validation.cpp` change:

1. The preflight PNG/APNG CRC uses one compile-time 256-entry IEEE CRC32 table.
   The reflected polynomial remains `0xedb88320`, the initial and final XORs
   remain `0xffffffff`, and every previously checked byte and CRC is checked.
   The original upstream PNG/APNG decoders and their separate CRC checks remain
   unchanged. The table is 1,024 bytes, has static read-only storage, and needs
   no allocation or runtime initialization.
2. `still()` computes the identical raster digest once. Every call is on a new
   `Result`, before either digest has accumulated another image. After the
   unchanged `rectangle()` operation, `canvas_digest` takes that digest; the
   original composited-byte and frame increments and width/height assignments
   remain. Animated composition and poster handling do not use this shortcut.

No input/raster/work/admission limit, status, reason, diagnostic, coverage rule,
decode path, fallback policy, worker bound, build flag, or CMake file changes.
All upstream source and provenance files retain their historical bytes.

| File state | SHA256 |
|---|---|
| Historical `Validation.cpp`, 25,825 bytes | `f42144ad39f5dc387ea67e210dfdfa6cbd5edc056e0ab618f2d0657098bb95ce` |
| Revised `Validation.cpp`, 26,274 bytes | `f97295eae6dbcf1b38a023e7ee1dc62756399a986a2732ec456843fb6b1a5cc1` |
| Revised ownership identity helper | `720dc7d354b16e1e0c453ef4cef558247dfd30ebf4efafd7770bc20a99a2d314` |

The existing ownership helper initially required every foundation file to
equal commit `ee002543e5672a1790c9c090aea155ae9cc8d294`. It now admits only the
exact historical-to-revised SHA256 pair above for `Validation.cpp`. The three
`CODEC_PINS` and all other byte comparisons remain unchanged. Its retained
identity record explicitly says `CURRENT_SOURCE_TESTS_REQUIRED` and states
that the historical foundation qualification does not qualify this revision.
The runtime and Windows comparisons must execute on the revised source.

Local negative controls rejected both an unknown `Validation.cpp` hash and a
change to the second file `upstream/png.cpp`. They exercised the real
`imported_identity()` function using substituted read results; no production
file was altered to run those controls. The accepted identity checked 61
foundation files, eight TIFF-page files, and eight PSD files.

## Evidence motivating the bounded change

Ownership run [49768009688](https://github.com/matedwq/JPEGSnoop/actions/runs/49768009688)
remains a failed performance qualification. Its behavior, CLI, recovery, and
Stop results passed, but mixed-family and JPEG timing controls remained in
`REVIEW`; the x64 mixed one-worker observation also failed the slowdown test.
This change does not erase those observations or infer a new pass from them.

The separately authorized fixed diagnostic run
[49777383509](https://github.com/matedwq/JPEGSnoop/actions/runs/49777383509), source
`8430964fb7c5aa424173b67d6baf2afcd3f1ea73`, used exact retained executables and
nine retained payloads. Each architecture completed all 432 prescribed
processes. Its result remains `DIAGNOSTIC_ONLY`, acceptance `UNRESOLVED`, and
`release_ready=false`. The x64 PNG and WebP integrity stages motivated source
inspection; that diagnostic did not identify the cost of individual C++
operations or establish that these two changes explain the whole mixed gap.

Diagnostic artifact identities, independently checked for API size, SHA256,
all ZIP CRCs, raw process times, inputs, outputs, logs, and summary arithmetic:

| Architecture | Artifact ID | Bytes | SHA256 |
|---|---:|---:|---|
| x64 | 16987004433 | 171740923 | `5f55f37df1e81ae6fa127051d78096ef8332b74e10c6795bf9e1807c0c279381` |
| ARM64 | 16989255711 | 171853708 | `37e51cbf080b7c85d64d83b1cdd75fd2ce1b00920a3fe77f3f09224f397d5d74` |

Source inspection found two concrete costs: the application's CRC loop used
eight dependent bit steps per byte before the upstream decoder independently
checked the same PNG chunks, and `still()` hashed the same dimensions and BGRA
raster twice from the same initial FNV value. No decoder or validation step is
removed by this implementation.

## One prospective local four-variant experiment

Before production editing, one fixed local experiment compared the original,
CRC-only, digest-only, and combined bodies. All used the existing GCC 14.2.0
portable policy (`-O3 -DNDEBUG -std=c++20 -ffp-contract=off`, scalar codec
archive). There was no compiler-flag search, Windows execution, CI run,
outlier removal, or repeated run selected for its result.

The unchanged shared upstream archive SHA256 was
`29f7412f8c076d54ebb5623ae7cc06bf8368a83dd8953666cb4f063b8bda4faf`.
The measured retained PNG was 23,188 bytes, SHA256
`4e6547170eb0fd3e65082cafed1e0ec5d6855653bb2bba5346a8a04b1b20189e`;
WebP was 23,152 bytes, SHA256
`0075987c4cc2eb6d1d7d8b97221067c74240c1bbb8c0482b32f271cf7600a2ff`.
Both decode to 96 by 80 pixels. Python's independent CRC calculation checked
all three PNG chunk CRCs; each full preflight pass covers 23,156 bytes.

Each input had four measured blocks. Block `b` traversed the four cyclically
rotated variants and then that order in reverse. Every observation executed
1,000 complete `validate()` calls; each variant therefore had eight measured
observations per input. The separate warmup executed 100 calls per variant
and input. Every call compared all named `Result`/`Coverage` fields, including
all 192 diagnostic bytes, with the original result. The same result checks
and checksum work applied to every measured variant.

| Variant | PNG median microseconds/call | PNG ratio | WebP median microseconds/call | WebP ratio |
|---|---:|---:|---:|---:|
| Original | 637.5960965 | 1.000000000 | 328.3190235 | 1.000000000 |
| CRC table only | 524.9304700 | 0.823296242 | 347.8908430 | 1.059612201 |
| Still digest only | 583.4684165 | 0.915106632 | 301.1369300 | 0.917208290 |
| Combined | 476.8942135 | 0.747956608 | 306.7996210 | 0.934455816 |

The four combined/original block-pair ratios were
`0.7339834745, 0.7641351959, 0.7570105205, 0.7672932064` for PNG and
`0.8076003537, 0.9759689286, 0.9048558260, 0.9307138368` for WebP.
The CRC-only WebP ratio of `1.059612201` is retained even though that input
does not use CRC. It shows that the experiment also contains measurement or
code-layout variation; its cause was not separately established. These Linux
ratios are not Windows product results and are not acceptance thresholds.

All 48 fixture prechecks, 800 warmup calls, and 64,000 measured calls preserved
the complete result. The process returned zero with empty stderr. The twelve
fixtures were the nine retained profiles plus JPEG, APNG with a poster, and a
PNG whose IDAT byte was changed without updating its CRC. A partial or
unsupported fixture was compared as that result, not relabelled full decode.

Complete local files are retained in
`/workspace/scratch/56959bc25e5a/codec-local-diagnostic/`:

| File | SHA256 |
|---|---|
| `plan.json` | `69a60115fe3e638ff7989e0d59782bd30628487e21a0694558bbea2a4792a589` |
| `bench.cpp` | `b889a402aaaea8a606cb385942749b03e955203bcd90f64d05ada720eb4e3d30` |
| `codec_local_bench` | `49333f670e89cbcc5b21fb70ba604b08129170bfd2175180758a694439bddc34` |
| `raw.tsv` | `2188a19a21a64bbce59e1633d0a02533701fbfb2bbd862796cc3fba4b12e85a7` |
| `analysis.json` | `298f16fa070fd01465b4231c22c1a9fa6ae7aaa62e0034e137e048a1dddf0b1e` |

## Current-source portable verification

The committed candidate body is byte-identical to the combined experimental
body after removing only its test namespace. Fresh builds used the unchanged
project CMake entries, Release, and the existing scalar portable setting:

```sh
cmake -G "Unix Makefiles" -S source/native_codecs -B <evidence>/codecs/build \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
  -DJPEGSNOOP_CODEC_AVX2=OFF
cmake --build <evidence>/codecs/build --parallel 3
ctest --test-dir <evidence>/codecs/build -C Release --output-on-failure \
  --output-junit <evidence>/codecs/ctest.xml
cmake -G "Unix Makefiles" -S source/native_runtime -B <evidence>/runtime/build \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
  -DJPEGSNOOP_CODEC_AVX2=OFF
cmake --build <evidence>/runtime/build --parallel 3
python -B tests/NativeApplicationIntegration.py \
  --build <evidence>/runtime/build --out <evidence>/runtime/evidence
```

Results:

- All 35 existing codec CTest entries passed. The adapter contract retained
  its 36 cases and 1,770 truncated-prefix rejections.
- The complete portable ownership helper passed: exact logs, rasters,
  exports, catalogue, command parser, and signature serialization.
- The existing product validation service test passed all 44 file cases,
  independent pixels, whole-image coverage, exact fallback, immutable inputs,
  two owners, and 128-worker admission checks. Its aggregate counters were 46
  requests, 44 admissions, 29 complete, five partial, 11 unavailable, one
  failed, 17 fallbacks, and maximum native concurrency one.
- The actual newly built production archive, linked with the original
  validation under a distinct reference namespace, reproduced every field on
  the same twelve retained fixtures. Full reference and candidate JSON plus
  all diagnostic bytes were saved. This comparison was not another timing
  experiment.
- `nm -S` found exactly one `kCrc32Table` read-only object of size `0x400`.
- The exact-hash positive identity check and both negative controls passed;
  `git diff --check` passed.

The first configure commands requested unavailable Ninja and stopped before
compilation. Those configure failures remain in `codecs-ninja-unavailable/`
and `runtime-ninja-unavailable/`. The correction used the locally available
Unix Makefiles generator; no source, compiler policy, or test expectation was
changed to resolve that environment prerequisite.

Here `<evidence>` is
`/workspace/scratch/56959bc25e5a/codec-validation-cost-evidence/`. Retained records:

| File | SHA256 |
|---|---|
| `codecs/ctest.xml` | `31d1e54e7892e059f076c3c4649a229b39fc6820117b2f418ab43398e89c515c` |
| `codecs/adapter.json` | `ac55981d9670455f3bbd317c2a8ee4158cebe94d9fc70629175bd221e984416c` |
| `runtime/evidence/report.json` | `c96535b112282f1fda2fce3a303c8303a5191aea1e6eeb9fa8133eefeac63c45` |
| `runtime/evidence/validation/validation.jsonl` | `83d7017fae221231a6c03a9c8ebc12ea4e167835994763466f6eb4b3d2e705ce` |
| `identity-controls.json` | `5bbcee1254f48fc026851ddc40dfcccb8ff85a7e858eb41f61925390546df4e7` |
| `fixture-equality.json` | `42dde6caa483c6f6e0f5cce1d06796e22b6b9c0a8b268689913e6115dbee866a` |
| `fixture-equality.jsonl` | `bcecbefb50ebe3839ad704f17ab280f1c7b4b5fa8dc70968f8c76f8f94cafd32` |
| `crc-table-symbol.txt` | `84213ab11e92050760f8be25c9b3f11395b3009b6098eafc47d7dee3e4fdaeac` |

## Required Windows qualification

No Windows process or new CI workflow was run for this change before review.
The existing `.github/workflows/native-application-integration.yml` is the
appropriate ownership gate. A non-final branch push changing `Validation.cpp`
already matches its paths; no workflow or build-flag change is needed.

Its current-source checks remain `NativeApplicationIntegration.py`, including
`NativeApplicationCommandLine.py` and the product validation adapters, followed
by `NativeApplicationRecovery.py`, `NativeApplicationActiveStop.py`,
`NativeApplicationValidationTiming.py`, and `NativeApplicationTiming.py` on
x64 and ARM64, then the existing cross-architecture replay. The only test
source revision required by this implementation is the explicit identity
binding described above. The normal frozen-reference comparisons, raw logs,
output bytes and paths, sample counts, control checks, and thresholds remain
unchanged. A later final product pipeline must bind the new production source;
historical P3/P5 evidence is not renamed as a qualification of this revision.


## Windows result: 49783912589

[Run 49783912589](https://github.com/matedwq/JPEGSnoop/actions/runs/49783912589)
used source `8793f936bdf48853fa6a35659c04d26b8c18f158`, tree
`0cf59329a66c8343664b809450c52d9786eede9e`. Both architecture reports bind the
current `Validation.cpp` SHA256 above. The original run verdict remains **FAIL**.

Behavior, 34 CLI cases, all eight recovery checks, active Stop, 14-family product
validation and final JPEG timing passed on both architectures. Each retained
Stop replay contains 2,048 exports per role. The prescribed longer JPEG
confirmations passed where short same-binary controls required them; the short
control failures remain recorded. ARM64 and the cross-architecture jobs passed.

| Mixed case | Ratio of medians | Median block ratio | Reference/candidate control spreads | Verdict |
|---|---:|---:|---|---|
| x64, one worker | 1.0500427204 | 1.0521938290 | 1.0139418852 / 1.0175043927 | REVIEW_SLOWDOWN |
| x64, four workers | 0.9982744825 | 1.0069248881 | 1.0134181715 / 1.0248364957 | PASS |
| ARM64, one worker | 0.9546216437 | 0.9522078537 | 1.0106546255 / 1.0063218465 | PASS |
| ARM64, four workers | 0.9309633852 | 0.9273590606 | 1.0181253541 / 1.0368110816 | PASS |

The x64 one-worker controls pass; five of eight measured block ratios exceed
1.05. This remaining slowdown is not rounded down or waived. A descriptive
recalculation using the retained process-monitor elapsed values also exceeds
the unchanged threshold (median/block ratios 1.0503893991/1.0526564764); it does
not replace the prescribed wall metric or measure function-level CPU cost.

Independent replay checked all 288 mixed invocations, 6,912 public logs and
864 JPEG invocations on each architecture, along with input reconstruction,
status counters and recorded exact export manifests. Timed export bytes were
checked by the original controller and removed as prescribed; they are not
claimed as retained offline evidence. Cross replay preserves mixed native
statuses `["REVIEW", "PASS"]`; its own equality PASS does not close x64 timing.
All four ZIPs passed their complete CRC checks and size/SHA256 verification.

Complete retained evidence is in
`/workspace/scratch/56959bc25e5a/codec-windows-49783912589/`.
`independent-summary.json` SHA256:
`6df225d0000ac8707aa05d76ef4788765030b63413c4e6125285f0a1c97cd0a7`.
This component result does not qualify a final selected product or release.

## Rejected local hash-accumulator experiment

Disassembly of the measured x64 CLI and the portable production object showed
one digest store per raster byte. A single prescribed local A/B experiment
replaced that store with a local accumulator seeded from the same incoming
hash and one final store. It retained every byte, hash operation and result
field. All 24 fixture prechecks, 400 warmup comparisons and 64,000 measured
comparisons matched, including the complete 192-byte diagnostic field.

No performance benefit was demonstrated: the PNG candidate/reference median
ratio was 1.0087345934 and WebP was 1.0238411940; same-binary repeats also showed
material variation. All samples, including the slow ones, remain retained.
The experiment was diagnostic only, had no retries, and was **not adopted** in
production or sent to Windows CI.

Evidence directory:
`/workspace/scratch/56959bc25e5a/hash-accumulator-experiment/`.
`analysis.json` SHA256:
`5caaa8341f962ab05d548adffb8ee54e6922d8400815eaf631a3588a2fa92316`.
