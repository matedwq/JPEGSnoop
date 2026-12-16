# P7 current codec adapter admission for the full R5 gate

Historical record of the first, one-path adapter admission. The current PNG
revision requires the separately reviewed [current codec route](P7_CURRENT_CODEC_REVISION.md).
That route replaces the unreleased helper and does not extend this earlier
preflight result to the new decoder or final product.

Status: controller identity preflight passed; fresh component execution and
cross-architecture qualification remain pending. No C++ implementation,
compiler flag, oracle, expected pixel, threshold, or measurement count changes
in this correction.

## Concrete integration blocker

The final integration at `05f171316276fafac784b9cc577abcc7f0d9aa34` includes
the reviewed CRC-table/single-raster-digest change in `Validation.cpp`. The
mandatory R5 codec phase calls `P52TiffPages.py` and `P53NativePsd.py`. Both
drivers verify a frozen 106-file P5.1 manifest before building, after executing,
and during replay. Those manifests correctly retain the historical adapter
hash. They therefore reject the revised adapter before current-source tests
can execute. Their existing reports also require `frozen_P51_changed=False`.

Updating the historical JSON hashes or reporting that all 106 files remain
unchanged would misstate the evidence. The new path is explicit and separate
from that historical default.

## Exact permitted source transition

`tests/NativeCodecAdapterRevision.py` reuses the already reviewed one-file
mapping in `tests/NativeApplicationIntegration.py`. That existing helper and
the production adapter are unchanged by this integration correction.

| Identity | SHA256 |
|---|---|
| Historical `source/native_codecs/Validation.cpp` | `f42144ad39f5dc387ea67e210dfdfa6cbd5edc056e0ab618f2d0657098bb95ce` |
| Current `source/native_codecs/Validation.cpp` | `f97295eae6dbcf1b38a023e7ee1dc62756399a986a2732ec456843fb6b1a5cc1` |
| Existing ownership identity helper | `720dc7d354b16e1e0c453ef4cef558247dfd30ebf4efafd7770bc20a99a2d314` |
| Unchanged `tests/P52Baseline.json` | `3eaddb36b0dbc61b4e109d168c75e587b264c1f3555bcdda1e9115ac2e639cb3` |
| Unchanged `tests/P53Baseline.json` | `3eaddb36b0dbc61b4e109d168c75e587b264c1f3555bcdda1e9115ac2e639cb3` |

Without `--current-adapter-revision`, both drivers keep the original strict
106-file comparison and historical status names. The revised adapter is
rejected by that default. With the explicit flag, the baseline must still
contain the historical commit and old hash, the actual adapter must have the
one declared new hash, and the other 105 files must still match individually.
No additional source path is admitted.

The same explicit option is required for `run`, `replay`, and `compare`; it
cannot be inferred from a report. The current R5 codec phase supplies it for
P52/P53, and the R5 cross replay supplies the matching explicit argument. P51
continues its unchanged current-source runner and upstream provenance checks.

## Honest report and replay binding

The current route records `frozen_P51_changed=True` and a
`current_adapter_revision` object containing the exact historical/current
hash pair, source path, historical pin, actual Git revision, and hashes of
both policy source files. Reports from the current route cannot be accepted
by the historical default; old reports cannot be admitted as current ones.

| Gate | Current-route status |
|---|---|
| P52 execution | `PASS_TIFF_PAGES_CURRENT_ADAPTER_REVISION` |
| P52 parity replay | `PASS_EXACT_TIFF_PAGES_PARITY_CURRENT_ADAPTER_REVISION` |
| P53 execution | `PASS_PSD_FOUNDATION_CURRENT_ADAPTER_REVISION` |
| P53 parity replay | `PASS_EXACT_PSD_PARITY_CURRENT_ADAPTER_REVISION` |

These statuses can be emitted only after the existing component execution
and raw-artifact replay checks succeed. All original unit, truncation,
independent-pixel, external-oracle, archive, binary, command, and source checks
remain in place. P51 and P52 compile the actual current foundation adapter.
P53's compilation units remain unchanged; its complete frozen foundation
baseline is the part that now truthfully discloses this one revised file.

R5 execution, collection, and cross replay bind the new records explicitly.
The original same-source and same-architecture checks remain. This is a
current-source qualification route, not reuse or renaming of an old P5 pass.
The overall R5 verdict still requires every mandatory module gate.

## Focused local controller verification

No component was compiled or executed for this controller preflight. The
existing C++ vectors were not edited or expanded. The local check exercised
the real P52/P53 source admission functions and report-policy validator:

- Both current-source explicit admissions succeeded.
- Both historical defaults still accepted the exact historical bytes supplied
  through a read-only test substitution, and rejected the actual current
  adapter without the explicit flag.
- Both current modes rejected historical bytes, an unknown candidate hash,
  an altered second pinned file (`tests/P51Fixtures.h`), and an altered
  historical baseline digest.
- The report guard rejected changed current/historical hashes, a changed
  path, changed policy-source identity, changed source revision, a false
  `frozen_P51_changed` claim, and mismatched explicit/default modes.
- All baseline JSON, C++ files, and the existing ownership helper remained
  byte-identical to the parent. Each frozen manifest has exactly one known
  mismatch in the working source, with its other 105 entries unchanged.

Result: **25 controls passed**: six positive checks and 19 expected rejections.
The result is `PASS_SCOPED_ADAPTER_IDENTITY_PREFLIGHT`, with
`runtime_or_codec_qualification=false`. Python AST parsing and
`git diff --check` also passed.

Retained local evidence:
`/workspace/scratch/56959bc25e5a/current-codec-revision-evidence/preflight.py`
and `report.json`. The report SHA256 is
`fb77cdd7ac091ccb047e5b15f31ba82e8e54d866f6e71866c45cd20ffc5f9297`.
Test substitutions changed returned read values only; no source or oracle
file was temporarily rewritten.

The fresh R5 component and cross-architecture runs are still required on the
final committed source. No Windows/CI run or full-suite expansion was started
as part of this scoped controller correction.
