# 1.8.6.9 qualification status

Updated 2026-12-16. This file is the current development checkpoint. The long
modernization roadmap retains earlier experiments, failures and decisions as
history. A passed component test is not a Stable release qualification.

The published release and `main` remain **1.8.6.8**, commit
`941dc68b7c2b74b283e867c8e57e04f6bca5258a`. No 1.8.6.9 release/tag is published.
The complete native development executable still carries the baseline version
while exact UI, resource and behavior comparisons are in progress.

## Current checkpoint

| Work | Status | Evidence and remaining scope |
| --- | --- | --- |
| P1 build/toolset/resource and optimization foundations | Previously qualified | Historical stage evidence remains in the modernization roadmap. The new complete EXE requires its own final profile and qualification. |
| P2 native registry, MD5, shell helpers and bitmap | Previously qualified | Preserve their tested contracts in the integrated application. |
| P3 independent application/forensic/recovery core | Integration testing | Real ownership, CLI, recovery, COM lifetime and Stop gates exist. The enlarged 128-worker PNG corpus exposed an x64 cache-read ordering difference in a diagnostic counter; the defined-order correction and actual original/native read traces are being qualified. |
| P4.1 first four dialogs | PASS on AMD64 and ARM64 | [Run 49717546089](https://github.com/matedwq/JPEGSnoop/actions/runs/49717546089): About, JPEG export, TIFF export and video range. |
| P4.1 additional five dialogs | PASS on AMD64 and ARM64 | [Run 49717546015](https://github.com/matedwq/JPEGSnoop/actions/runs/49717546015): settings, offsets, decode detail, MCU lookup and database management. |
| P4.1 remaining six dialogs | PASS on AMD64 and ARM64 | [Run 49719955306](https://github.com/matedwq/JPEGSnoop/actions/runs/49719955306): 73 cases, 247 complete original/native capture pairs per architecture, exact control/model and accessibility evidence. |
| P4.2 native image view | PASS on AMD64 and ARM64 | [Run 49713980292](https://github.com/matedwq/JPEGSnoop/actions/runs/49713980292): nine fixtures, 118 exact records per architecture, physical scrolling and independent replay. |
| P4.3 base main frame | PASS within base scope | [Run 49716600419](https://github.com/matedwq/JPEGSnoop/actions/runs/49716600419): 19 full pixel pairs and 190 control contracts per architecture. Expanded clipboard/search/Replace/floating and physical docking coverage remains in progress. |
| P4.4 complete native EXE build admission | PASS on AMD64 and ARM64 | [Run 49719743864](https://github.com/matedwq/JPEGSnoop/actions/runs/49719743864): original resource payloads and native dependencies checked. Admission alone does not qualify full runtime behavior. |
| P4.4 complete GUI actions | Testing | First-run profile, decline exit, document processing and actual JPEG/TIFF/report exports compare exactly. Shell-sensitive caption, lazy recent-menu and common-dialog behavior corrections are being integrated. Real tool/database/Batch/active Stop routes are added to the complete application observer. |
| P5 native pixel-validation service | Testing in real Batch | Full native decode is admitted only for the qualified bounded profiles. Partial, unsupported, oversized and busy cases use the preserved verifier. Product output/report equality, padded TIFF allocation bounds, 128 workers and mixed-family performance remain mandatory. |
| P6 fresh product PGO and link census | Feasibility testing | A separate instrumented ordinary EXE runs real GUI Batch actions. All objects and compile commands remain identical across reference/instrumented/profiled links. Final timing, source identity and dependency census are still pending. |
| P7 final full qualification | Pending | Fresh three-way 1.8.6.6 / 1.8.6.8 / candidate functional comparison, final regression/limits/performance and complete GUI evidence. |
| P8 clean source and Stable publication | Pending | Build the clean source set, qualify the exact final EXEs, archive development evidence and verify uploaded hashes before publishing. |

## Exact visual evidence

All 15 dialog cohorts retain complete RGB samples and raw control observations.
The comparison does not mask pixels or tolerate layout differences. The Shell
folder-picker cold-cache effect was independently reproduced with reversed
original/native process orders in
[run 49716701369](https://github.com/matedwq/JPEGSnoop/actions/runs/49716701369).
The dialog gates therefore retain the cold captures and require explicit exact
warm original A/A and original/native controls before their main comparisons.

The remaining-dialog evidence grew to approximately 2.33 GB uncompressed after
adding accessibility and Shell controls. Its former 2 GiB storage cap was
increased to 3 GiB; sample counts, individual image bounds, complete pixel
equality and all behavior checks were preserved. The subsequent full gate and
independent replay passed on both architectures.

## Owner checks and unavailable data

The owner will test the final candidate at Windows scale **125%, 150% and
200%**. These correspond to 120, 144 and 192 DPI and remain `PENDING_OWNER`.
The available Windows runners qualify actual 96 DPI only. A changed awareness
flag or registry setting is not counted as a real higher-DPI test.

The owner's 1,137- and 14,587-image corpora are not available in this workspace.
No new result is claimed for them. Deterministic and retained independent
corpora are checked separately with explicit input and output identities.

## Release decisions still required

The final candidate must preserve both recovery engines, accepted formats,
report bytes, offline behavior, user database and settings compatibility,
Unicode/64-bit limits and responsive cancellation. Necessary system APIs and
the qualified static WebP/WIC fallbacks remain until replacement coverage and
performance justify removal. Do not describe retained fallback formats as
fully implemented by the new native codecs.

Keep the 5% performance/control thresholds and the fixed cumulative size
budgets. Any growth also needs the immediate-reference 10% bound and a measured
runtime benefit. Rebuild the final product profile after relevant source
changes; do not reuse the old MFC product profile or promote a feasibility EXE.

The final release contains one EXE per architecture, with no PDB or test tools.
The clean source build, final artifact hashes and release qualification must
refer to the same candidate before `main`, the tag and Latest Stable move.
