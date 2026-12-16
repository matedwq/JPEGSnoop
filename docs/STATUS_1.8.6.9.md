# 1.8.6.9 qualification status

Updated 2026-12-17 (Asia/Yekaterinburg). This file is the current development checkpoint. The long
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
| P3 independent application/forensic/recovery core | Fourth-run behavior, recovery and JPEG PASS; mixed timing BLOCKED | [Fourth final run 49881042943](https://github.com/matedwq/JPEGSnoop/actions/runs/49881042943) passes behavior/CLI, both recovery routes, active Stop and all eight primary plus four prescribed JPEG confirmations on both architectures. Mixed w1 passes; mandatory mixed w4 confirmation fails duration eligibility on both architectures and repeat control on AMD64. A separately reviewed prospective measurement design remains unqualified until its own fresh full run. |
| P4.1 first four dialogs | PASS on AMD64 and ARM64 | [Run 49717546089](https://github.com/matedwq/JPEGSnoop/actions/runs/49717546089): About, JPEG export, TIFF export and video range. |
| P4.1 additional five dialogs | PASS on AMD64 and ARM64 | [Run 49717546015](https://github.com/matedwq/JPEGSnoop/actions/runs/49717546015): settings, offsets, decode detail, MCU lookup and database management. |
| P4.1 remaining six dialogs | PASS on AMD64 and ARM64 | [Run 49719955306](https://github.com/matedwq/JPEGSnoop/actions/runs/49719955306): 73 cases, 247 complete original/native capture pairs per architecture, exact control/model and accessibility evidence. |
| P4.2 native image view | PASS on AMD64 and ARM64 | [Run 49713980292](https://github.com/matedwq/JPEGSnoop/actions/runs/49713980292): nine fixtures, 118 exact records per architecture, physical scrolling and independent replay. |
| P4.3 complete frame, clipboard, Find/Replace and physical docking | Current terminal-paragraph source PASS on AMD64 and ARM64 | [Run 49782747792](https://github.com/matedwq/JPEGSnoop/actions/runs/49782747792) passed original A/A, original/native and Linux replay: 49 states, 52 primary plus six held-preparation and twelve pre-button-down complete desktop pairs, 512 window and 81 dialog contracts. All 1,044 raw records passed independent replay. The [frozen evidence](P43_FINAL_FRAME_EVIDENCE.json) binds all 16 current production files. Previous failed run 49778248416 remains FAIL; its exact XOR-outline differences and the fixed pointer/presentation protocol are retained in the RTF ledger. Ordinary saved RTF and all final-product UI actions remain separate gates. |
| P4.4 complete native EXE build admission | PASS on AMD64 and ARM64 | [Run 49727135755](https://github.com/matedwq/JPEGSnoop/actions/runs/49727135755): original resource payloads and native dependencies checked. Admission alone does not qualify full runtime behavior. |
| P4.4 complete GUI actions | PASS within original nine-scenario scope on both architectures | [Run 49729247024](https://github.com/matedwq/JPEGSnoop/actions/runs/49729247024): nine scenarios, 108 exact full RGB/control pairs per architecture and independent Linux replay passed after the documented owner-enable controller correction. The expanded modified-document, modeless-owner, recent-file and active-drop cohort is integrated into the exact ordinary final EXE gate: 18 modes, eight phases; runtime qualification pending. |
| P5 native pixel-validation service | Fourth-run P51/P52 PASS; PSD derivation binding corrected in a focused test | The fourth run reaches the unchanged PSD adaptation source assertion and fails all three R5 lanes. The decoder itself remains unchanged; its driver must use the admitted original DEFLATE snapshot. The corrected existing PSD suite passes [Linux UBSan run 49885316023](https://github.com/matedwq/JPEGSnoop/actions/runs/49885316023). Full current-codec portable/Windows/cross qualification is still required for the composed candidate. Qualified fallbacks remain. |
| P6 fresh product PGO and link census | Fourth-run fresh profiles and independent replay PASS on both architectures | AMD64 selects its 2,448,896-byte LTCG reference because PGO misses its performance criterion. ARM64 meets both PGO adoption criteria and selects its 2,358,784-byte freshly trained product. The bounded startup observer completes this run. These exact selections were used by the final ordinary-product jobs; profile success does not qualify Stable. |
| P7 final full qualification | Fourth complete attempt FAIL; fifth protocol prepared for fresh qualification | Both Windows 49-case functional matrices pass. Linux input replay fails on one differently compressed negative PNG; the corrected generator has passed all 98 input and 98 field comparisons against both retained Windows corpora. Ordinary UI fails on AMD64 retained-output hard-link reconstruction and an ARM64 active-drop-stop observation. Full visual qualification and mixed performance remain blocked. See [the fourth-run ledger](P7_FOURTH_FINAL_RUN.md). |
| P8 clean source and Stable publication | Fourth-run clean package prepared; publication pending | CI prepares 222 exact files at 6a1120d8450ddd5f404ed5cfab4a6072c38a32d2, including the original DEFLATE snapshot and patch. The inner ZIP is 1,497,613 bytes, SHA256 ab2ff4db4035c17b518d146ec080830b641fb7d393166445831aaba40bd8ea19. It is not runtime qualified, and no local CRC audit is claimed while the workspace is unavailable. The owner package is skipped; main and Stable remain 1.8.6.8. |

## Current correction sequence

The latest complete attempt is [run 49881042943](P7_FOURTH_FINAL_RUN.md):
**FAILURE** at source `6a1120d8450ddd5f404ed5cfab4a6072c38a32d2`,
attempt 1. It finished at 01:04:23 on 17 December 2026 in Asia/Yekaterinburg
(20:04:23 UTC on 16 December). Both automatic UI replay and the owner package
were skipped. No 1.8.6.9 Stable tag or release exists.

The accepted corrections are being assembled for a fresh complete candidate:

1. **PSD provenance.** The unchanged decoder-only PSD adaptation derives from
   the exact original DEFLATE snapshot. The current driver now selects that
   admitted snapshot, preserving its original derivation/hash/patch checks.
   The existing PSD suite and replay passed a focused Linux UBSan run.
2. **Functional input construction.** One negative PNG in three video cases
   was encoded differently on Windows and Linux, with identical filtered
   scanlines and pixels. Current P7 construction now pins the exact original
   Windows bytes. [Focused run 49892736101](https://github.com/matedwq/JPEGSnoop/actions/runs/49892736101)
   passes all 98 input and 98 fixture-field comparisons against both retained
   Windows corpora. The historical generator, all 49 cases and strict replay
   predicates remain unchanged. This is fixture-only evidence.
3. **UI retained-output reconstruction.** AMD64 reached the filesystem
   hard-link limit while reconstructing 2,048 expected JPEG names from one
   verified blob. The correction must retain every name and byte check.
   The minimal anchor fallback passed the actual Windows filesystem check
   [49897561285](https://github.com/matedwq/JPEGSnoop/actions/runs/49897561285):
   the old function reproduced 1142, the corrected function validated all
   512 logs / 2,048 JPEGs with two fresh copies, and an unrelated collision
   still propagated. This qualifies only test-output reconstruction.
4. **ARM64 active-drop-stop observation.** The exact retained ARM log was inspected in
   [49897133393](https://github.com/matedwq/JPEGSnoop/actions/runs/49897133393).
   The original MFC role observed caret interval `0xffffffff -> 530` during
   live capture 22; the writer is unproved. Its raw failure is retained.
   The later fixed R/P experiment
   [49906407170](https://github.com/matedwq/JPEGSnoop/actions/runs/49906407170)
   also remains FAIL. Its P setting used the wrong persistent name,
   CaretBlinkTime; the documented target is CursorBlinkRate. The read-only
   [inspection 49910090693](https://github.com/matedwq/JPEGSnoop/actions/runs/49910090693)
   confirms actual x64 interval resets and a separate ARM64 initial-Open
   layout mismatch (14,027 pixels); ARM64 P did not run. The prospective fifth
   protocol corrects the one-value owner, extends the existing fixed Shell
   preparation to both Batch-drop modes, and checks the full eight-phase
   lifetime and all actual getter records. See the
   [caret/Shell evidence and protocol](P7_CARET_ENVIRONMENT_EVIDENCE.md).
   Portable guards precede every Windows product job; actual runtime and full
   RGB qualification remain pending.
5. **Prospective mixed measurement design.** The fixed-48 attempt remains
   failed: both reference medians are below 8 seconds; AMD64 repeat spread also
   fails. Root separately reviewed a new fixed-96 design using only reference
   durations. Eight scored blocks, both 1.05 limits, the 8-second floor,
   unchanged primary slowdown requirements, exact inputs and complete raw
   retention remain mandatory. The old failures are preserved.
   The fixed96 implementation `0b5b8412` passed all 33 portable guards in
   [run 49896787763](https://github.com/matedwq/JPEGSnoop/actions/runs/49896787763),
   including both stale-48 negatives; actual product/timing executions were zero.
   Its first actual measurements remain required in the next full candidate.

A changed test or source file does not inherit a historical full PASS. The
next complete run must build/profile its own selected EXEs from its exact
clean tree, execute both architectures, and independently replay all gate
evidence. Only its completed automatic qualification may produce the owner
DPI package.

## Earlier scoped evidence

The [third-run ledger](P7_THIRD_FINAL_RUN.md) and [second-run ledger](P7_SECOND_FINAL_RUN.md)
retain previous failures and
their corrections. The [source status at the fourth input commit](https://github.com/matedwq/JPEGSnoop/blob/6a1120d8450ddd5f404ed5cfab4a6072c38a32d2/docs/STATUS_1.8.6.9.md)
retains the longer historical scoped-result table.

Earlier ordinary UI, exact saved RTF, Shell controls and seven AMD64 icon
differences remain recorded in [the fresh editing ledger](P7_FRESH_EDITING_CHECK.md).
Current ordinary UI must pass its own literal full-RGB and complete control
comparisons. The later hosted caret diagnostic is documented above as FAIL;
its retained products and partial observations cannot supply final qualification.
The corrected owner and full-cohort integration require their first fresh
same-source execution.

Codec optimization and earlier timing results remain in
[P7_CODEC_VALIDATION_COST.md](P7_CODEC_VALIDATION_COST.md),
[P7_PNG_CRC_TABLE.md](P7_PNG_CRC_TABLE.md),
[P7_CURRENT_CODEC_REVISION.md](P7_CURRENT_CODEC_REVISION.md) and
[P7_DEFLATE_STORED_BLOCK.md](P7_DEFLATE_STORED_BLOCK.md).
The source/run/EXE ownership contract remains in
[P7_FINAL_OWNERSHIP_BINDING.md](P7_FINAL_OWNERSHIP_BINDING.md).
Those historical results cannot replace a missing current gate.

## Exact visual evidence

All 15 qualified dialogs retain complete RGB samples and raw control observations.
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
