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

Candidate inventories must match both references. Candidate compact reports
must match every 1.8.6.8 report name and byte, without version/time stripping.
The same product must give identical inventories across worker counts.
Differences remain failed evidence pending an explicit, justified review;
historical defects are not silently whitelisted. Linux independently replays
the retained bytes, fixed corpus/options, all cases and worker comparisons,
then requires identical logical output inventories across AMD64 and ARM64.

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
