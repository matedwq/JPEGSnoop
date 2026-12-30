# 1.8.7 publication procedure

No public change is authorized by an in-progress run or the packaging controls.
The read-only review runs on the development branch. Its job checks the
source projection and lists all jobs in the original attempt. Until N6.2
finishes, a successful review establishes only the packaging preflight.
Changes to the qualifying commit require a new run and new input pins.

## Independent inspection

Use Linux, Git, Python 3.13 with Pillow 11.3.0 and the GitHub CLI with
Actions read access. Keep all paths below outside the source checkout.

    python -B tests/N7Preflight.py
    python -B tests/N7Fetch.py "$work/input" --kits
    python -B tests/N7Package.py "$work/input" "$work/review"

Require the pinned first attempt, its commit, repository, workflow and
all 64 successful jobs. The fetcher checks both owner kits and downloads
the RC, offline source and joined evidence with their archive digests.
Run records, receipts, package version resources, imports, both ordinary
PGO decisions, UI evidence and clean source bytes are checked again.
Runtime eligibility retains the 5% spread and regression thresholds.
AMD64 LTCG is only a control. No executable is rebuilt.

## Owner checks

Place both pairs of historical EXEs under their original filenames and
both unmodified Python 3.13.17 embedded ZIPs in a separate assets directory.
Reconstruct the two kits and compare every file against the actual Windows
artifacts, including the line endings of both generated text files.

    python -B tests/N7Kits.py "$work/input" "$work/assets" "$work/kits"

Send the unmodified kit for the owner's native architecture only after
the complete automated run succeeds. The [local instructions](../tests/owner/README.ru.md)
describe Start.cmd and DPI.cmd. Only the five JSON files from SHARE are
needed. Keep them outside Git and CI. The historical rehearsal, a partial
run and a screenshot cannot establish a match for this candidate.
Names have no bearing on [actual DPI](OWNER_DPI_CHECK_RU.md).

    python -B tests/N7Package.py "$work/input" "$work/approved" --protocols "$work/share/"*.json

The local gate checks both published references, the candidate digest,
the architecture, a collection of at least 500,000 files including the
separately counted empty files, every non-empty input report, equality
of each output category and all four visual confirmations. An owner
report is a local attestation. The source collection stays private.
Keep original protocols with the owner. Only the minimal decision and
public distribution identities belong in the publication record.

## Promotion

Require VERIFIED_READY_TO_PUBLISH and recheck every digest on the
publication host. Keep the development history and reviewed evidence
separate from main. The staged commit has the clean tree as its entire
content and the current 1.8.6.9 Stable commit as its only parent.
No command above updates a ref or creates a release.

After local acceptance, preserve only the approved plan in the development
archive. On the release host, re-fetch the original qualification inputs,
then run the independent reconstruction. The public author of the previous
Stable release and the UTC timestamp from the approval reproduce the same
unreferenced Git object without rewriting any older commit.

    python -B tests/N7Release.py reconstruct "$work/input" "$work/approved/proof/plan.json" "$work/publication"

For each phase save the GitHub release object as proof/draft.json or
proof/published.json and all six downloads in the corresponding draft or
published directory. For the latter phase also retain proof/latest.json.
Run the respective verification immediately after each download.

    python -B tests/N7Release.py draft "$work/publication"
    python -B tests/N7Release.py published "$work/publication"

These checks are local and cannot change GitHub state.

Refuse any change to the expected previous main, an existing v1.8.7 tag,
an existing release, a missing check or any drift in the six files.
Verify uploaded draft assets byte for byte before promotion. Preserve all
previous tags. Check the remote main and tag, final download hashes,
EXE-only ZIP contents, source tree, public release state and Latest pointer.
Archive the final evidence on the development side. Private input paths,
photos and raw owner protocols must stay out of these records.

## Recovery receipts

The 496-file production tree includes the bounded damaged-image reader.
Verify that the native recovery comparison and all three independent
offline results carry the same original 5,975-record digest and the
additional damaged-image receipt. The receipt binds both Stable byte
inventories, the 52 verified outputs, 28 damaged JPEG prefixes, three
damaged PNG/APNG copies, 100 diagnostic lines, four rejected PNG cases
and six JPEG boundary controls. Reclassifying a damaged copy or missing
an architecture blocks staging.

## Confirming memory use and cancellation

Replay the six independent admission traces from the normal and offline
builds. Check the current commit, run and architecture, and bind all eight
worker counts and the peak measurement to each SHA-256 using the original
platform line endings. Each trace must retain all 510 JPEG requests, the
thirteen rejection controls and all Stop and memory limits. Require all
seven bounded rasters, repeated verification across both paths on each
format and the larger raster that acquired the whole pool. Verify three
distinct test executables in each build.

## Isolated desktop records

Require the exact N6.2 test and workflow files, apart from the separate
N7 scripts and workflows. For both products on both platforms verify
the version 7 navigation policy, all eight phase records per cohort,
the actual desktop identities, four bound Shell folders, original JPEG
fixtures, system icons and restored host state. Recheck the navigation
rejection controls during the publication preflight. Standalone dialog
measurements remain outside the release evidence.

## Automated verification of commit 4fee5bb

The [first attempt](https://github.com/matedwq/JPEGSnoop/actions/runs/52822099558)
finished successfully. Verify the complete 64-job response, compare the
downloaded archives to their individual GitHub digests, and confirm the
production source tree is `2b0c24f8ec21dd0110c43780c6f3f8ab2de40c91`.
Retain the exact Windows candidate identity in every owner report.
The automated result still requires the separate local decision.
