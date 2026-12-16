# Explicit current codec revision qualification

## Scope and identities

The current qualification route admits reviewed source identities for fresh
execution. Its admission record says `CURRENT_SOURCE_TESTS_REQUIRED`; that
record is not a component, application, performance or release PASS.

The historical foundation commit remains
`ee002543e5672a1790c9c090aea155ae9cc8d294`. The upstream SHA-256 Git commit remains
`a7a1686ba4ae2ded83943b6e7d5843cebe4f386cd328723a7e88f4b6e6199437`.

There are exactly three changes to the 61 historical foundation paths:

| Path under `source/native_codecs/` | Historical SHA-256 | Current SHA-256 |
| --- | --- | --- |
| `Validation.cpp` | `f42144ad39f5dc387ea67e210dfdfa6cbd5edc056e0ab618f2d0657098bb95ce` | `f97295eae6dbcf1b38a023e7ee1dc62756399a986a2732ec456843fb6b1a5cc1` |
| `upstream/png.cpp` | `d3588aa36735522e5fb5d4fc1151762a7867810159336be405888dcf9c36f865` | `9a4427ff5b68c5bfaa385ae29d52638b6bd477e374c2db611e14271c21c7acba` |
| `PROVENANCE.json` | `2151c3578086e47ee44d4873a8a1bd579ef55c70061f0172c1b9b02dd690eb59` | `d8aa91b6284caa0dbb30dcba311fdccf4c967b405cf4fc27677f6fc475e15989` |

`NativeApplicationIntegration.imported_identity()` requires these exact three
changes, the remaining 58 unchanged files, and both unchanged eight-file TIFF
and PSD extensions. It also verifies the new PNG snapshot and patch. There is
no new module dependency in this standalone application ownership check.

The PNG decoder change is confined to an equivalent IEEE CRC32 lookup table.
The previously admitted `Validation.cpp` revision is unchanged. APNG, other
codecs, decoding contracts, caps, fallback policy, build flags and performance
thresholds are unchanged. The actual source delta, fixed local experiment and
production archive checks are recorded in `P7_PNG_CRC_TABLE.md`.

## Current manifest and retained history

Only the PNG manifest row changes `local_sha256`, `patch` and
`original_snapshot`. Its upstream commit, source path, 7160-byte original,
SHA-256 and Git blob SHA-256 remain exact. All other 87 rows remain unchanged.
The current PNG source has 7424 bytes.

The new `patches/originals/png.cpp` is the exact original. The new
`patches/png-crc-table.patch` has 774 bytes and SHA-256
`c5dc77addcd59e770605e5fec1acd0dc8099f37e980cea4733c0a3f459de1df3`.
Current admission reconstructs that unified diff from the two exact source
files and checks it literally. It separately reconstructs the unchanged
historical `arm64-portability.patch` for `build_architecture.hpp` and
`jpeg_idct.cpp`; it does not merge or reinterpret those two old changes.

The independent R5 replay checkout is shallow. Current admission therefore
reconstructs the historical manifest by undoing only the three declared PNG-row
fields and requires its serialized bytes to have the exact old manifest hash.
It does not require a historical Git object or a network fetch during replay.
The local preflight's additional historical-default positive control uses
`git archive` of the retained foundation commit; normal current execution and
replay require only the current checkout and its actual HEAD.

There are still 88 manifest rows, 51 selected source/header files, 27 production
C++ files and 34 upstream suites. Of the selected 51 files, the current tree
contains 48 byte-identical upstream files and three explicitly patched files.
The frozen `source/native_codecs/README.md` is the historical P5.1 record: its
49 byte-identical files and two portability changes describe that historical
revision. Its bytes remain in the baseline. It is not copied to the clean
product source package.

Both 106-path baseline JSON files remain byte-identical with SHA-256
`3eaddb36b0dbc61b4e109d168c75e587b264c1f3555bcdda1e9115ac2e639cb3`.
The current codec mode allows exactly five recorded transitions against them:
the three source/metadata files above and the two qualification drivers
`P51NativeCodecs.py` and `P51FoundationEvidence.py`. The other 101 historical
digests are still required literally. The two current driver SHA-256 values
are fixed in `NativeCodecRevision.py` after their changes are frozen; they do
not depend on that helper's own hash, so there is no circular identity.

## Explicit execution and replay

The unreleased one-path `NativeCodecAdapterRevision.py` helper is replaced by
`NativeCodecRevision.py`. Its schema-2 record binds the exact source/metadata
changes, the two exact driver changes, unchanged baseline, all five provenance
support files, policy source hashes and the actual Git HEAD. Unknown changed
paths, changed support, stale commits and old one-path records are rejected.

P51, P52 and P53 default paths remain historical and reject the revised tree.
The revised source requires `--current-codec-revision` in execution and replay.
Current component/evidence/parity statuses carry `_CURRENT_CODEC_REVISION`.
The historical status names are not used to qualify the revised PNG bytes.
P51 reports the two historical portability-patched files and one local PNG
patch separately, with total `patched_upstream_files=3`.

All original suites, expected cases, CRC-negative cases, truncated prefixes,
pixel contracts, external oracles and scalar/automatic behavior checks remain
unchanged. No C++ test vector or corpus is edited. `NativeR5ModuleQualification`
passes explicit current mode to all three components, including P51 evidence
collection and independent cross-architecture replay. It requires all three
current revision records and exact current parity statuses, not a status prefix.
The same source commit and before/after policy identities remain mandatory.

The focused admission check can be run with:

```text
python tests/NativeCodecRevisionPreflight.py --out <fresh-guard-report.json>
```

It executes the actual three component provenance entry points and confirms
that the default paths, unknown PNG/APNG/manifest/driver/support bytes, altered
baseline, missing/stale revision records and missing opt-in are rejected.
Negative controls replace individual file reads in memory; source files are
never modified. It claims admission checks only.

The existing complete component route on a portable x64 host can be run with:

```text
python tests/NativeR5ModuleQualification.py codecs --arch x64 --sanitize --out <fresh-output-directory>
```

This runs the unchanged P51/P52/P53 suites and their existing evidence/replay
checks against the committed current sources. A portable result is not a
Windows x64/ARM64 or full R5 result. Those architectures and the independent
cross replay must pass on the final composed source commit. Actual application
ownership/recovery/Stop, timing, fresh P6 selection and the complete ordinary
P7 candidate qualification remain separate gates; historical results are not
substitutes for the revised product.

## Clean source package

`P8CleanSource.NOTICES` adds exactly these five provenance support paths:

```text
source/native_codecs/patches/arm64-portability.patch
source/native_codecs/patches/originals/build_architecture.hpp
source/native_codecs/patches/originals/jpeg_idct.cpp
source/native_codecs/patches/png-crc-table.patch
source/native_codecs/patches/originals/png.cpp
```

Together with the current manifest, they supply the original/patch context of
the delivered source. The compiler/header closure and source paths are
unchanged. The former 215-file closure therefore gains five provenance support
files if its other inputs remain identical. No coded file-count threshold is
introduced: every actual manifest entry and packaged byte is still verified.
P8 retains `PREPARED_NOT_QUALIFIED` and `release_ready=false`; P6/P7 same-commit
and exact-candidate requirements remain unchanged.

No Windows CI or release publication is performed by this local preparation.
The commit and retained reports for each actual execution must be reported
separately from this source-admission design.

## Actual local execution at `fe8487a`

The following results belong to source commit
`fe8487a436b421e00ab752a81fb1c62f7706c8e7`, tree
`9bec4bc16bf685597301c622d79149624f7f4e08`. This documentation update does not
change a helper, policy hash, production source, vector or threshold.

The admission preflight passed the three current component provenance checks,
the actual historical P51 default positive control, and all 19 negative
controls. Its retained report SHA-256 is
`5df2c2e7e6667f33c91142c6ecb528e6d5985b4e6325bb7066c70f551c191f5e`.
Every observed source/policy byte remained unchanged.

One fresh invocation of the existing portable R5 `codecs --arch x64 --sanitize`
route completed with `PASS_INDEPENDENT_CODECS` under non-recovering UBSan:

| Component | Actual unchanged cases executed | Result |
| --- | --- | --- |
| P51 | 34 upstream suites, 36 adapter cases, 1770 truncated prefixes, eight large JPEG rasters; actual AVX2 executed | `PASS_FOUNDATION_CURRENT_CODEC_REVISION` |
| P52 | Six upstream suites, 48 contract cases, 8393 independent pixels, 3106 truncated prefixes | `PASS_TIFF_PAGES_CURRENT_CODEC_REVISION` |
| P53 | Two upstream suites, 82 contract cases, 41 oracle files | `PASS_PSD_FOUNDATION_CURRENT_CODEC_REVISION` |

The source/commit/revision checks passed before and after the run. All component
reports, original suite logs, binaries and archives were retained. There was
no change to the corpus or build flags and no retry for a better result.

Independent evidence replay then ran from a separate depth-one clone of that
exact commit. The clone reported `is-shallow-repository=true`, and the historical
foundation Git object was absent. All three current provenance checks and the
actual P51 evidence/P52 raw replay/P53 raw replay passed. The P51 evidence file
remained byte-identical after collection. Nine additional checks on the actual
component reports rejected missing opt-in, missing current revision and wrong
source commit for each of P51, P52 and P53.

The retained summary is `portable-summary-fe8487a.json`, 8290 bytes, SHA-256
`ea3632e277887cb7682ec75da37d545bc74f53681650fd968c644d8c369a522d`.
Its status is `PASS_PORTABLE_CURRENT_CODEC_COMPONENTS_AND_SHALLOW_REPLAY`.
The companion shallow-provenance report SHA-256 is
`a23dd7c8e218047a91627264414eccd74104465003e4d58daae94fbe266b4afd`.
These reports and complete component output directories are retained together
in the `current-codec-evidence` workspace evidence directory.

Windows x64/ARM64 execution, cross-architecture replay and full product/release
qualification are explicitly `NOT_RUN` by this local check; `release_ready`
remains false. These portable results do not qualify a later composed commit.
