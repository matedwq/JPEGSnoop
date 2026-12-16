# 1.8.6.9 qualification status

Updated 2026-12-16. This file is the current development checkpoint. The long
modernization roadmap retains earlier experiments, failures and decisions as
history. A passed component test is not a Stable release qualification.

The published release and `main` remain **1.8.6.8**, commit
`941dc68b7c2b74b283e867c8e57e04f6bca5258a`. No 1.8.6.9 release/tag is published.
The final qualification branch now carries candidate version **1.8.6.9**.
This is a candidate identity, not a Stable designation. Earlier exact UI
evidence retains its baseline-version EXEs. The final ordinary UI oracle has
only the explicitly audited version declarations updated to match.

## Current checkpoint

| Work | Status | Evidence and remaining scope |
| --- | --- | --- |
| P1 build/toolset/resource and optimization foundations | Previously qualified | Historical stage evidence remains in the modernization roadmap. The new complete EXE requires its own final profile and qualification. |
| P2 native registry, MD5, shell helpers and bitmap | Previously qualified | Preserve their tested contracts in the integrated application. |
| P3 independent application/forensic/recovery core | PASS within native integration scope | Real ownership, CLI, both recovery engines, COM lifetime, 128-worker Stop and original/native read traces passed. The explicit cache probe order preserves each architecture’s original diagnostic counters. Final published-EXE comparison remains P7. |
| P4.1 first four dialogs | PASS on AMD64 and ARM64 | [Run 49717546089](https://github.com/matedwq/JPEGSnoop/actions/runs/49717546089): About, JPEG export, TIFF export and video range. |
| P4.1 additional five dialogs | PASS on AMD64 and ARM64 | [Run 49717546015](https://github.com/matedwq/JPEGSnoop/actions/runs/49717546015): settings, offsets, decode detail, MCU lookup and database management. |
| P4.1 remaining six dialogs | PASS on AMD64 and ARM64 | [Run 49719955306](https://github.com/matedwq/JPEGSnoop/actions/runs/49719955306): 73 cases, 247 complete original/native capture pairs per architecture, exact control/model and accessibility evidence. |
| P4.2 native image view | PASS on AMD64 and ARM64 | [Run 49713980292](https://github.com/matedwq/JPEGSnoop/actions/runs/49713980292): nine fixtures, 118 exact records per architecture, physical scrolling and independent replay. |
| P4.3 complete frame, clipboard, Find/Replace and physical docking | PASS on AMD64, ARM64 and independent Linux replay | [Run 49748262554](https://github.com/matedwq/JPEGSnoop/actions/runs/49748262554): original A/A and original/native comparisons each passed 49 states, 52 primary plus six preparatory complete desktop pairs, 512 window and 81 dialog contracts. All 972 raw records are retained. The 16 actual production source identities are bound in [the frozen evidence](P43_FINAL_FRAME_EVIDENCE.json). This remains an empty-preview frame component qualification at actual 96 DPI; the complete selected EXE is qualified separately in P7. |
| P4.4 complete native EXE build admission | PASS on AMD64 and ARM64 | [Run 49727135755](https://github.com/matedwq/JPEGSnoop/actions/runs/49727135755): original resource payloads and native dependencies checked. Admission alone does not qualify full runtime behavior. |
| P4.4 complete GUI actions | PASS within original nine-scenario scope on both architectures | [Run 49729247024](https://github.com/matedwq/JPEGSnoop/actions/runs/49729247024): nine scenarios, 108 exact full RGB/control pairs per architecture and independent Linux replay passed after the documented owner-enable controller correction. The expanded modified-document, modeless-owner, recent-file and active-drop cohort is integrated into the exact ordinary final EXE gate: 18 modes, eight phases; runtime qualification pending. |
| P5 native pixel-validation service | PASS on AMD64 and ARM64 within defined scope | [Core run 49722133918](https://github.com/matedwq/JPEGSnoop/actions/runs/49722133918) and [fixed longer ARM64 timing 49727192482](https://github.com/matedwq/JPEGSnoop/actions/runs/49727192482): complete output/report equality, 14 families, allocation bounds, 128 workers and both JPEG/mixed timing gates passed. Native full decode is used only for admitted bounded profiles; all other outcomes retain the verifier. Actual published-product comparison remains P7. |
| P6 fresh product PGO and link census | Feasibility PASS on both architectures and independent replay | [Run 49733410062](https://github.com/matedwq/JPEGSnoop/actions/runs/49733410062): thread-safe EXACT/COUNTER32 profiling covers 9,058/9,058 x64 functions and 9,041/9,043 ARM64 functions; all four held-out modes pass. Maximum counters are 156,222,252 / 156,222,340. All four x64 training modes completed within the unchanged 900-second bound. The final clean-source profile and fixed balanced timing remain mandatory before selecting PGO or LTCG. |
| P7 final full qualification | Three-way smoke PASS; full final gate prepared | [Run 49729256462](https://github.com/matedwq/JPEGSnoop/actions/runs/49729256462): actual published 1.8.6.6 / 1.8.6.8 / ordinary candidate smoke passed both architectures and independent replay. The earlier sidecar-name collision remains documented as a failed attempt. Final workflow requires the complete 49-case matrix, exact selected-EXE full-desktop UI, native R5 modules and separate Linux replays. |
| P8 clean source and Stable publication | Clean preparation implemented; publication pending | Actual AMD64/ARM64 compiler and dependency evidence selects 215 required source/build/license files. Final EXEs must be built from that exact prepared tree and pass all gates. The package remains PREPARED_NOT_QUALIFIED until then. Owner DPI remains pending; main, Stable tag and release are unchanged. |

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
