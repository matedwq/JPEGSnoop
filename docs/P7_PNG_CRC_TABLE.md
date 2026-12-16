# P7 PNG CRC table: source change and evidence

## Decision and scope

Status: **Windows behavior and JPEG gates passed; mixed timing control gates and final release qualification remain pending**. The complete Windows result below retains its original failed verdict.

This change replaces the eight bitwise CRC rounds per byte in the imported PNG decoder with a compile-time 256-entry IEEE CRC table. It retains the same `0xedb88320` polynomial, initial and final XORs, byte order, input range and CRC comparison. The additional table occupies 1,024 read-only bytes. Both the adapter's PNG CRC check and the imported decoder's PNG CRC check still execute. No acceptance rule, decode limit, fallback, digest, API or build flag changes.

The APNG implementation remains byte-identical and continues to decode its synthetic per-frame PNGs through the PNG decoder. Its own CRC implementation is unchanged. `Validation.cpp` remains at SHA256 `f97295eae6dbcf1b38a023e7ee1dc62756399a986a2732ec456843fb6b1a5cc1`. The separately investigated local hash-accumulator change demonstrated no gain and is **not adopted**.

The isolated implementation starts from commit `dac1f9ca8768c3f5b5e2dedeb15ab6f9cbfae50b`. It changes four source/provenance files and adds this ledger. Qualification-helper changes are separate: their explicit current-revision route must admit and actually test these exact bytes. Historical baselines and old PASS records do not qualify the new PNG implementation.

## Preserved Windows result

[Ownership run 49783912589](https://github.com/matedwq/JPEGSnoop/actions/runs/49783912589), source `8793f936bdf48853fa6a35659c04d26b8c18f158`, retains its original result. The x64 mixed-family, one-worker measurement is `REVIEW_SLOWDOWN`, with controls passing:

| Measurement | Candidate/reference median | Block median | Blocks above 1.05 |
|---|---:|---:|---:|
| External elapsed time | 1.0500427204 | 1.0521938290 | 5/8 |
| Process elapsed time | 1.0503894 | 1.05265648 | 5/8 |

The x64 four-worker mixed mode and final JPEG controls passed. ARM64 and cross-architecture jobs passed. Those results neither round the one-worker failure into a PASS nor establish a result for this new PNG revision.

The retained x64 artifact is `codec-windows-49783912589/x64/artifact.zip`, artifact ID `16994413818`, 68,731,929 bytes, SHA256 `2690ea1d74af1c49172c81510fdc13f639bbbef7a06abc4df5b8a2941ee902b9`. Its `build/NativeApplicationBatchCli.exe` is 2,157,568 bytes, SHA256 `812c824bdeccbbc4afb0b94d84b1af69e9ccdbd343a7f3a860c1a1d61721290e`. Artifact identity and all 9,192 ZIP member CRCs were verified before the source investigation.

## Exact provenance

The pinned upstream repository remains `https://github.com/matedwq/Classic-Photo-Viewer-UI`, commit `a7a1686ba4ae2ded83943b6e7d5843cebe4f386cd328723a7e88f4b6e6199437`. The original PNG Git blob identity remains `a34549827294f50bf7c8ecc1ac07552b071e33dce5ff61c0779ac99980c56ffd`; its original bytes are retained in the snapshot below. The patch uses exact `a/upstream/png.cpp` and `b/upstream/png.cpp` paths.

| File under `source/native_codecs/` | Bytes | SHA256 |
|---|---:|---|
| `upstream/png.cpp` | 7,424 | `9a4427ff5b68c5bfaa385ae29d52638b6bd477e374c2db611e14271c21c7acba` |
| `PROVENANCE.json` | 49,750 | `d8aa91b6284caa0dbb30dcba311fdccf4c967b405cf4fc27677f6fc475e15989` |
| `patches/originals/png.cpp` | 7,160 | `d3588aa36735522e5fb5d4fc1151762a7867810159336be405888dcf9c36f865` |
| `patches/png-crc-table.patch` | 774 | `c5dc77addcd59e770605e5fec1acd0dc8099f37e980cea4733c0a3f459de1df3` |

Only the PNG manifest row changes: `local_sha256`, `patch`, and the added `original_snapshot`. All other rows and top-level metadata remain identical to the historical manifest, SHA256 `2151c3578086e47ee44d4873a8a1bd579ef55c70061f0172c1b9b02dd690eb59`. The two existing portability adaptations and their shared patch file are unchanged. The APNG source remains SHA256 `d3e75bee5ea09a299df5032f61f44a59c5f955362a90028c2fdafefc9c84c397`.

## One prescribed local experiment

Before production adoption, one fixed local A/B experiment compared current `Validation.cpp` (`f97295...`) with the original PNG implementation against the same adapter with only this PNG CRC replacement. It used GCC 14.2, the same Release/scalar optimization and floating-point policy, and the same common codec archive. Symmetric test-only symbol names isolated each Validation/PNG/APNG group. Link inspection proved that the old archive's PNG/APNG/Validation implementations were not accidentally selected and that each APNG copy referenced its matching PNG copy.

The plan was fixed before execution: 100 warmup calls per variant/input; eight alternating ABBA/BAAB blocks per input; 1,000 complete validation calls per position. The two timed inputs were the retained 96-by-80 PNG and WebP. This produced 400 warmup calls and 64,000 measured calls. Every call compared all named `Result` and `Coverage` fields and all 192 diagnostic bytes. All comparisons passed. No observations were removed, no measurements were repeated and no adaptive extensions or acceptance thresholds were applied.

| Input | Original PNG implementation median, microseconds/call | CRC-table implementation median, microseconds/call | Candidate/reference |
|---|---:|---:|---:|
| PNG | 480.3018005 | 406.9196635 | 0.8472166106 |
| WebP, unchanged decode path | 325.9985175 | 312.9707730 | 0.9600374118 |

All eight PNG block ratios were retained: `0.8287845859`, `0.8482213946`, `0.8750721606`, `0.7378501274`, `0.8316893745`, `0.8648189954`, `0.7956766584`, `0.9039538646`. Their median was `0.8399553845`. The maximum symmetric within-block repeat ratios were PNG original `1.2443648003`, PNG candidate `1.0778754794`, WebP original `1.2486443951`, and WebP candidate `1.3146759728`.

The unchanged WebP path also moved and the repeat controls show variation. Its apparent gain is not attributed to PNG CRC. These Linux, in-memory results support trying this small implementation change in fresh qualification; they do not establish a Windows speedup, explain the whole mixed-family gap or replace the unchanged Windows controls. The experiment record remains `DIAGNOSTIC_ONLY`, `UNRESOLVED`, `release_ready=false`.

### CRC, link and complete-result controls

Before timing, the exact compiled CRC functions from the same PNG objects were checked against independent bitwise/zlib results: all 256 table entries, 8,704 state/byte updates, and 65,797 buffers. The buffer set contained empty input, every one-byte and two-byte input, `123456789`, and the three exact retained PNG chunk spans. Both compiled functions were called 131,594 times, with checksum `282591860692512`.

Direct decoding preserved all 30,720 BGRA bytes of the valid PNG. Both implementations rejected the CRC-corrupted PNG with the unchanged diagnostic. The candidate decoder's assembly contained the table lookup loop and one read-only 1,024-byte table; the baseline decoder had eight polynomial-immediate operations and the candidate had none. The adapter's own existing CRC remained unchanged.

The same 12 retained fixtures passed 24 complete-result preflight comparisons: PNG, WebP, complete TIFF graph, BMP, GIF, complete PSD, complete PSB, partial PSD, partial TIFF graph, JPEG, APNG and PNG with a bad CRC. The PNG fixture is 23,188 bytes, SHA256 `4e6547170eb0fd3e65082cafed1e0ec5d6855653bb2bba5346a8a04b1b20189e`; the WebP fixture is 23,152 bytes, SHA256 `0075987c4cc2eb6d1d7d8b97221067c74240c1bbb8c0482b32f271cf7600a2ff`.

### Preserved pre-execution harness failures

Three preparation failures were corrected before the first timed execution; the original plans, logs and relevant objects remain in the experiment directory:

1. `initial-build-failure/`: the harness incorrectly applied adapter-only `-Werror` to imported PNG code. Both variants were corrected to the actual production per-source warning policy: Validation and harness retain `-Werror`, imported PNG/APNG do not. Optimization, architecture and floating-point flags did not change.
2. `initial-link-failure/`: the two isolated APNG copies exposed the same `has_apng_control` helper symbol. A symmetric test-only rename resolved the collision without changing either APNG body.
3. `initial-control-build-failure/`: the CRC probe harness omitted the existing header declaring `pack::View`. Adding that include rebuilt only the control executable; the benchmark and six variant objects remained unchanged.

The initial plan SHA256 is `886eb615687e8a0341b0ee08a741311ae572a453d56589986a3bab4d95f067be`; the final pre-execution plan is `a4cf1f31f30d33f445423eb6f78d29295656ab1d94feafc4241259ccee1ce594`. None of these preparation corrections was a timing retry or a product change.

## Verification of the actual production source

After adopting the exact PNG bytes above, the existing codec CMake project was built in Release mode with `JPEGSNOOP_CODEC_AVX2=OFF` and `JPEGSNOOP_CODEC_TESTS=ON`. All **35 existing CTests passed**, with zero failures. Source flags remained unchanged.

A separate untimed comparison linked the actual newly built production archive against the already bound current-adapter/original-PNG baseline objects. All 12 retained fixtures again matched every named `Result`/`Coverage` field and all 192 diagnostic bytes. The archive's PNG member exactly matched the freshly built object. The actual production PNG object contained one read-only 1,024-byte CRC table; all 256 entries matched the independent oracle.

| Actual production evidence | Bytes | SHA256 |
|---|---:|---|
| `libJpegsnoopNativeCodecs.a` | 531,572 | `a33de37460b44907d695657f748e2ffcbc62c4d6f62483ef2b59ea5d87ea44ee` |
| `upstream/png.cpp.o` | 19,240 | `df4922d7149d61993e3c352ed0ec3449ad354de36614c5fb5ef6916a466f5a32` |
| `fixture-equality.json` | 4,728 | `8bac6a5176821fe3fb5f2de8b2c766c1263f47282f003833cf1cd652ec9ba6cd` |
| `fixture-equality.jsonl` | 24,786 | `bcecbefb50ebe3839ad704f17ab280f1c7b4b5fa8dc70968f8c76f8f94cafd32` |
| `codecs/ctest.xml` | 12,128 | `77b9b4b4548df901a995edbbc1cf171c2558e3eef5eba5df991a7b60245e763d` |

## Retained local records and next qualification

The workspace evidence root is `/workspace/scratch/56959bc25e5a/`. The complete local experiment is retained in `png-crc-table-experiment/`; the actual production build, logs and result comparison are in `png-crc-production-evidence/`.

| Experiment record | SHA256 |
|---|---|
| `plan.json` | `a4cf1f31f30d33f445423eb6f78d29295656ab1d94feafc4241259ccee1ce594` |
| `binding-proof.json` | `1495adae1f785aa74414d614f459ba8b024fd1ac387fbe7a371651d7136c9913` |
| `raw.tsv` | `7ade9446069527d6d6aa0984e6226b4fd0afa5d4acf60758276625c7b6ee4dfd` |
| `analysis.json` | `dfec9ae7853ff35859d1f785b9f83547994e0f69f1efa513eb775bd4a7454a2b` |
| `png_crc_table_bench` | `b607b1b0ac62bf212dc04c59c41b9e2586d4359dc6f2dcd7dc515ccd05e70cde` |
| `crc_controls` | `9cd28644ad5e8fd52cbcd0883ac72c21c89a51fe4eea42433898ee0e16f19481` |

The rejected accumulator experiment remains separately retained in `hash-accumulator-experiment/`: analysis SHA256 `5caaa8341f962ab05d548adffb8ee54e6922d8400815eaf631a3588a2fa92316`, raw SHA256 `b52a941058fc15cd0f8a477c92c8fddc0bb23865ba7adcb2a029322661d3fa14`. It is not part of the implementation or the CRC experiment baseline.

Fresh Windows ownership qualification must run the existing `.github/workflows/native-application-integration.yml` on the exact source with the separately reviewed explicit provenance admission. Its original behavior, recovery, cancellation, mixed-family and JPEG controls remain mandatory. Full final R5/P6/P7 qualification must likewise bind the new source. No Windows job, CI run, release selection or Stable claim was made by this local implementation step.

## Completed Windows run `49798017801`

[Run 49798017801](https://github.com/matedwq/JPEGSnoop/actions/runs/49798017801), attempt 1, tested remote commit `9b7e1fb1b89caae513a2b2d7f443f7a97689d066`, tree `57984e84cff74e9ab0831d01b4691417172be865`. Its local equal-tree commit is `e4640bb3dff2f2b14f126eaa96b2e10f1444a689`. It changed the four declared PNG/provenance files, this ledger and the separately reviewed ownership identity helper. The existing timing drivers, corpus generators, commands, observation counts and thresholds were unchanged.

Both architectures passed ownership/ordinary return, all 34 CLI cases with 68 literal raw states and 16 output pairs, the eight recovery groups, eight active-Stop cases and fresh 2048-file replays, and all 14 product validation profiles including 128 workers. The 44 typed validation contract cases, exact three foundation source changes, both PNG support files and all 77 foundation/TIFF/PSD source identities were independently checked. No complete-output or public-log difference was found in the tested corpus.

Each architecture retained all 288 mixed invocations, 6912 public logs and 864 JPEG invocations. Raw arithmetic and report/binary identities were independently replayed. Final JPEG qualification passed all eight cohorts on both architectures. Three original short x64 control reviews remain recorded and qualify only through their four already prescribed longer confirmations; no additional measurement was selected or repeated.

| Mixed mode | Median candidate/reference | Median block ratio | Reference repeat spread | Candidate repeat spread | Original verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| x64, one worker | 1.0155606699 | 1.0214679008 | 1.0534805292 | 1.0191644300 | REVIEW_CONTROL_BIAS |
| x64, four workers | 0.9498492311 | 0.9523900555 | 1.0295866927 | 1.0445252282 | PASS |
| ARM64, one worker | 0.9516452520 | 0.9561928840 | 1.0054923373 | 1.0115455748 | PASS |
| ARM64, four workers | 0.9320356873 | 0.9294361450 | 1.0404939394 | 1.0536235886 | REVIEW_CONTROL_BIAS |

All four slowdown criteria pass in this run, but the two repeat-control failures still block qualification. The descriptive process-duration analysis has the same control failures, so the external controller's overhead alone does not explain them. The x64 reference has five of eight symmetric repeat spreads above 1.05; its maximum is 1.3012075627. A signed median drift must not replace that direction-independent control.

The run remains **FAIL / NOT_QUALIFIED**. Its four semantic cross reports replay byte-exactly (24 JPEG, three Stop, 61 validation and four mixed checks), retaining both native mixed statuses as REVIEW. Semantic cross PASS does not qualify native timing. The earlier `49783912589` x64 slowdown remains unchanged; the two runs used different runner executions, so their timing difference is not a causal measurement of this PNG patch.

| Retained artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| x64, `17001166963` | 68,722,008 | `492905bf120f6c0d630875b9a1e86824b386781d72f2e07e89b39011a18501dd` |
| ARM64, `17002403527` | 68,692,551 | `c385cbaf300401c6c8ecb9bd964ed6568296c7204c3a05206ff1f8d2a6a09099` |
| Cross, `17003407725` | 1,607 | `41f7fcc5220f3f3e145394decc1d0ceff5ed964fc835b7e6f732acf3f1719946` |

All ZIP member CRCs passed: 9192 x64, 9189 ARM64 and four cross members. The candidate Batch CLI identities are x64 2,158,592 bytes, SHA-256 `b3d307fc6aa24f6b9de4db277cc3a63df5e7cfe07e91d4af9dd325f624f2e2e3`, and ARM64 2,213,888 bytes, SHA-256 `1a33ccd7f991e96bf9abc48decfe3d365f8910db490b0780eb7263819ac2c3d4`.

The complete retained audit is `png-windows-49798017801/independent-summary.json`, 52,221 bytes, SHA-256 `f1020c1914f620dc2f57b8248d20b13a029a1844540beb7fe72798eaf2e0c107`. The second independent x64 performance audit is 89,592 bytes, SHA-256 `91c04ad59b81f7e682a28169afc18cc261cb7657b68f9fb24981202c55e9eba9`. These checks executed no product locally and requested no rerun.

The next complete final attempt requires the [mandatory same-run ownership binding](P7_FINAL_OWNERSHIP_BINDING.md) together with the fresh profile, current R5, full 49-case functional matrix and 18-mode exact UI gate. Neither this failed run nor the known strict Shell UI difference is waived.
