# R4 — Real-world Extraction Regression

Status: requires original corpus paths. The labels 1137 and 14587 are historical collection identifiers, not assumed source-file counts. No synthetic substitute qualifies R4.

On the self-hosted AMD64 Windows runner, configure JPEGSNOOP_R4_ROOT_1137 and JPEGSNOOP_R4_ROOT_14587 as environment variables visible to the runner service, or repository Actions secrets with those names. Each must point to the original input directory, not previously extracted output. Optionally set JPEGSNOOP_R4_WORK_ROOT to a separate local volume/directory for temporary copies and retained private manifests. Default: RUNNER_TEMP/JPEGSnoop-R4. Do not point to overlapping trees. Rerun the R4 workflow after configuration.

The harness uses real MFC Batch, identical source copies and settings, all formats and automatic repair. Reference 1.8.6.6 runs with one worker; candidate 1.8.6.7 with one and four. Inputs are grouped into at most 16 files or 2 GiB per shard (an individual larger file is kept intact). Source files are read only. Verify SHA-256 before/after staging and testing. Compare output engine, source marker, size, SHA-256 and multiplicity, including recovered directories and video parts. Any added/lost output needs review; no automatic acceptance.

Only aggregate counts/status are uploaded. No media, private paths, filenames or per-file hashes are uploaded. Private detailed manifests and differing shards remain locally; successful temporary shards are removed to conserve disk space. For permanent evidence set the optional local work root. No full disk scanning or automatic search for user data.

Limitations: AMD64 real-world run only unless authorized corpus access exists on a native ARM64 host. Byte identity of outputs is differential evidence, not independent ground truth for every media object; R3 provides complementary synthetic provenance/range tests. No assumption that the number in a collection label equals number of input files.

2026-12-10: R4 now checks exact staged production candidate f5a9e2e2865e85ceb165f030fea8d543be4ed613, including the R3.2 CR3 boundary correction. A changed CR3 span must be reviewed, not silently treated as a regression or accepted. Prior preflight 48536770721 was BLOCKED; both original collection paths were unavailable.

## Release decision — 2026-12-10
The owner confirmed that the original field collections 1137 and 14587 are no longer available and explicitly authorized closing R4 and publishing 1.8.6.7. R4 is CLOSED — NOT EXECUTED (original data unavailable), not PASS. No substitute corpus is claimed as field evidence. All automated functional, extraction, performance and clean-build qualification gates passed. Publish only previously qualified binaries and the exact clean source commit f5a9e2e2865e85ceb165f030fea8d543be4ed613; retain the previous stable release and all research history. Archive branch preserves development lineage; release description is English and product-focused. No PDB distribution.
