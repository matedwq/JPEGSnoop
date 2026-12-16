# Actual product three-way qualification

This gate launches the real published 1.8.6.6 and 1.8.6.8 EXEs and the ordinary
native candidate. It does not substitute a rebuilt Batch harness for a release
binary, inject an observer into the product, or enable a hidden test entry.
Published reference sizes and SHA-256 values are fixed in the test. Every run
retains the exact candidate identity and uses its normal UI and process exit.

## Scope and current checkpoint

The first push runs only the shared known-object smoke case on all three
products and both architectures. Its explicit verdict is `PASS_SMOKE`, not
full P7 qualification. The fixed complete matrix is enabled by the workflow's
`full` input after source integration. Both modes keep `release_ready: false`.

The complete plan has 49 cases per product: 147 ordinary process runs, plus
nine fresh-process standalone repair repetitions. Input generators and truth
oracles from the historical qualification remain unchanged.

| Cohort | Cases per product | Independent checks |
| --- | ---: | --- |
| Shared original-byte corpus | 3 | Seven families, Unicode subdirectories, cache boundary, duplicates, both JPEG engines; workers 1/2/4 |
| Deep extraction audit | 12 | 375 clean/damaged/negative inputs and 88 known objects, repair off/on as in the original R5 matrix; workers 1/2/4 |
| Extended JPEG | 6 | All 264 complete, damaged, partial and bounded inputs; repair off/on; workers 1/2/4 |
| JPEG repair | 9 | Automatic off/on and standalone, exact repaired hashes and decoded pixels; workers 1/2/4; repeat preserves every prior file |
| Extended media | 12 | Animation, RAW, HEIF/AVIF containers and JPEG 2000; exact source ranges and independent supported pixel/frame decoding; workers 1/2/4 |
| Worker ceiling | 4 | 160 inputs, two occurrences through both JPEG engines, exactly 640 exports; workers 1/32/64/128 |
| Video | 3 | 25 logical streams, embedded duplicate aliases, automatic repair selection and 4 KiB splitting; complete source/part bytes |

Video container extraction is not claimed as a new native video decoder.
RAW/HEIF structural truth is not claimed as sensor/HEVC/AV1 pixel decoding.
Native codec conformance, malformed-input allocation limits, large sparse
inputs, signature/DICOM tables, active Stop, full UI and final performance have
their own mandatory qualification gates. They are not replaced by this test.

## Driver and evidence

The external controller creates a disposable profile and database only when
no user profile exists. It disables online update/submission, restores the
actual main frame if minimized, activates the real Batch dialog, fills and
verifies the real controls, and proves that Start closed setup and emitted the
worker header. Every case requires the completion notice, exact requested and
started worker counts, normal process exit, unchanged inputs/database and
restored desktop/profile. Completion remains bounded at 300 seconds and the
owned desktop at 420 seconds. Peak sampled private/pagefile use is bounded at
768 MiB. Diagnostic elapsed/CPU observations are not a performance verdict.

All products use the same input/output/database paths. The gate retains raw
main logs, each per-input report, export names and byte inventories, journal
bytes, source identity, control values, process/desktop facts, and failures.
Retained source/output/report payloads are stored once by SHA-256; deduplication
does not discard an output path, multiplicity, alias or observation.

Original images must be exact contiguous source spans. Repaired JPEGs receive
an independent decode check; the dedicated repair corpus also fixes the
expected pixels and bytes. Video equality uses the already-qualified logical
stream/part/alias rule: concurrent deduplication can choose a different physical
owner filename. The complete raw owner map and journal are retained. Other
image and repair filenames stay exact comparison fields. Journal row order is
compared as typed records, with source ranges and referenced output bytes
checked independently. No pixel mask or filename tolerance is introduced.

Candidate inventories must match 1.8.6.8 exactly. Candidate compact reports
must match every 1.8.6.8 report name and byte, without version/time stripping.
The primary 1.8.6.6 contract preserves every supported original and recovery,
with only the previously documented CR3 and DHT corrections specified below.
Raw historical differences remain in the report alongside their dispositions.
The same product must give identical inventories across worker counts.
Linux independently replays the retained bytes, fixed corpus/options, all
cases and worker comparisons. The 1.8.6.8 and candidate inventories must also
match across architectures; only the already different published 1.8.6.6
sources receive the explicit historical DHT disposition.

Final P7 and Stable remain pending until all separate gates refer to the exact
release candidate. Owner checks at 125%, 150% and 200% Windows scale remain
`PENDING_OWNER`; CI here observes actual 96 DPI only. The owner's 1,137- and
14,587-image corpora are unavailable and are not claimed as tested.

## Initial controller correction

[Run 49727903805](https://github.com/matedwq/JPEGSnoop/actions/runs/49727903805)
passed the real 1.8.6.6 and candidate smoke on both architectures. The 1.8.6.8
process never launched: replacing a path suffix reduced both dotted version
names to the same `1.8.6.desktop.jsonl` evidence path. The desktop runner
correctly rejected the second exclusive create. Complete failed artifacts are
retained; this is not a successful three-way comparison.

Evidence sidecars now append to the entire version name. The local preflight
requires all nine role/sidecar combinations to be distinct. The same fixed
smoke is repeated before the full matrix; no product gate or timeout changed.

## Full-run historical contracts and product diagnostics

[Run 49750524877](https://github.com/matedwq/JPEGSnoop/actions/runs/49750524877)
remains **FAIL**. All 147 primary product invocations ran on each architecture.
The controller incorrectly required an empty product stderr for intentionally
damaged JPEGs, and the comparison required the old published x64 1.8.6.6 to
produce fixes that it does not contain. These are prospective qualification
corrections; the failed run is not relabelled as a passing final gate.

The dual-reference policy in `NATIVE_MODERNIZATION_1.8.6.9.md` already requires
preserving the qualified 1.8.6.8 fixes while retaining the supported recovery
of 1.8.6.6. The archived source references are deliberately architecture
specific: x64 1.8.6.6 is `1ff444ebd59c8b6cb2e00d54da660bd05002bec5`, while
ARM64 1.8.6.6 is `49943ad2e939e07ef3d8dee9a01ab5e3c2bc9c79`. The latter
[native release run 44714036763](https://github.com/matedwq/JPEGSnoop/actions/runs/44714036763)
passed. The frozen 1.8.6.8 source `941dc68b7c2b74b283e867c8e57e04f6bca5258a`
contains that DHT fix on both architectures.

`tests/P7HistoricalContracts.py` binds the following dispositions to complete
fixture-manifest identities. Preflight regenerates those manifests from the
unchanged historical generators using pinned Pillow 11.3.0.

- **CR3:** the existing R3.1/R3.2 disposition from
  `BOUNDARY_AND_PERFORMANCE_R31.md` and `DeepExtractionAudit.py` applies only
  to five exact old spans in `raw_start_input.bin`, `raw_sector_input.dat` and
  `raw_block_input.raw`. It preserves the observed old `.partial.cr3` names,
  offsets, lengths and hashes in the ledger, and requires the exact corrected
  4,152-byte objects and names. All other source spans remain equal. The
  original native qualification is
  [run 48540589117](https://github.com/matedwq/JPEGSnoop/actions/runs/48540589117).
- **DHT:** commit `49943ad2e939e07ef3d8dee9a01ab5e3c2bc9c79` explicitly writes
  the standard Huffman tables even when an installed WIC decoder supplies
  them implicitly. Only pre-fix x64 1.8.6.6 lacks these particular outputs.
  Expected additions are independently reconstructed from each complete
  baseline source span by inserting the frozen 420-byte DHT segment before
  SOS. Its SHA-256 is
  `61c9136fec639109467111f35241456fa84980e115cecae6273ae323b0d320bc`.
  Every proof retains the input identity, exact parent span/name, expected
  output name/hash and independently decoded pixels. No existing recovery
  may disappear or change. The fixed expectations add 50 DHT recoveries in
  deep repair, 50 in extended repair, two in automatic dedicated repair and
  one in standalone dedicated repair. Other inputs and modes have no such
  disposition.

The old x64 standalone contract therefore has two supported repairs and two
additional identical payloads on its fresh-process repetition. ARM64 1.8.6.6,
1.8.6.8 and the candidate require three and three. All nine repetitions remain
mandatory. The first failed x64 run stopped before its three 1.8.6.6
repetitions, so retained primary-output diagnostics cannot qualify those
unobserved actions.

Product stdout/stderr are separate handles passed directly to the ordinary
EXE's `Popen`; the Python controller and later Pillow oracle do not write to
them. Their complete raw bytes remain evidence. Product stdout must stay
empty. Product stderr must also stay empty except for the exact, pinned
deep-damaged repair and extended repair cohorts. Those two cohorts require
these literal records with exact multiplicities:

| Product stderr record | Deep damaged, repair on | Extended, repair on |
| --- | ---: | ---: |
| `Corrupt JPEG data: premature end of data segment` | 28 | 26 |
| `Unsupported marker type 0xf7` | 18 | 18 |
| `Huffman table 0x0f was not defined` | 50 | 50 |
| `Empty JPEG image (DNL not supported)` | 2 | 2 |
| `Corrupt JPEG data: bad Huffman code` | 2 | 0 |

Unknown text, a changed count, malformed line endings, an altered fixture or
diagnostics outside those cohorts fail. All three products must have the same
record multiset; one-worker runs additionally require identical raw bytes and
order. Concurrent worker order remains visible in the retained raw files.
The exact comparisons, diagnostics, historical dispositions and repetition
counts are recomputed by independent replay; report flags alone cannot pass.
No production code, timeout, memory limit, corpus size or worker case changes.

## Save-question lifetime in the first full ordinary UI run

The ordinary UI jobs in run 49750524877 also remain **FAIL**. Each architecture
retained 22 observation reports from `startup-shell`, `document-batch` and
`dirty-new-open`: 18 completed observations and four failures. The five later
phases did not execute, and no full `comparison.json` was produced. Completed
observations alone are not a full pixel-equivalence qualification.

The eight failed observations (`edit-new` and `edit-open`, original/native,
AMD64/ARM64) all stopped while waiting for the protected-source message after
answering Yes to Save changes. `WM_GETTEXT` returned error 1400. The last
captured Save-question HWND was absent from every subsequent failure-window
inventory. Some inventories already contained the successor dialog with its
exact protected-source text and OK control; others caught its creation or the
gap between dialogs. The original traceback did not retain the invalid child
HWND, so that child is not retrospectively identified. All 44 reports retained
successful profile/default-directory restoration, and both failed phase
desktops retained zero owned descendants and successful desktop cleanup.

The complete metadata was recovered without executing either product in
[inspection run 49762756388](https://github.com/matedwq/JPEGSnoop/actions/runs/49762756388).
The extractor verified the original artifact IDs, byte counts and SHA-256
before opening either ZIP, then retained every JSON, JSONL, log, text and UTF-8
entry without filtering by scenario or result. Its small inspection artifacts
are `16981074407` (AMD64, 259 metadata files) and `16980773387` (ARM64, 212).
Their complete selected-file hash ledgers were checked after download.

The controller action correction is confined to `Editing.question`: after
posting the answer, use a bounded 30-second wait for that exact HWND to cease
being a window, retaining its answer and final readback. A legitimate
Close/No process exit remains allowed. It does not wait for the shared dialog
caption to disappear, catch error 1400, omit the protected-source message, or
change any text, button, pixel, action or process-cleanup comparison. Replay
requires the fixed question names and answers, destroyed-window readbacks and
the same HWND in every retained ordinary capture of each question. A scoped
controller check precedes a fresh complete ordinary-product qualification;
neither the failed run nor metadata extraction counts as that qualification.
