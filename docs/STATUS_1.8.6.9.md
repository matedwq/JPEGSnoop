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
| P3 independent application/forensic/recovery core | Fifth-run behavior/recovery PASS; JPEG repeat controls BLOCKED | [Fifth final run 49914406714](https://github.com/matedwq/JPEGSnoop/actions/runs/49914406714) passes behavior/CLI, both recovery routes and active Stop on both architectures. All 24 existing JPEG slowdown checks pass, but AMD64 primary w4/96 and ARM64 longer w4/24 fail repeat control. Mixed primary w1/w4 passes on both architectures; the mandatory fixed-96 confirmation is skipped. |
| P4.1 first four dialogs | PASS on AMD64 and ARM64 | [Run 49717546089](https://github.com/matedwq/JPEGSnoop/actions/runs/49717546089): About, JPEG export, TIFF export and video range. |
| P4.1 additional five dialogs | PASS on AMD64 and ARM64 | [Run 49717546015](https://github.com/matedwq/JPEGSnoop/actions/runs/49717546015): settings, offsets, decode detail, MCU lookup and database management. |
| P4.1 remaining six dialogs | PASS on AMD64 and ARM64 | [Run 49719955306](https://github.com/matedwq/JPEGSnoop/actions/runs/49719955306): 73 cases, 247 complete original/native capture pairs per architecture, exact control/model and accessibility evidence. |
| P4.2 native image view | PASS on AMD64 and ARM64 | [Run 49713980292](https://github.com/matedwq/JPEGSnoop/actions/runs/49713980292): nine fixtures, 118 exact records per architecture, physical scrolling and independent replay. |
| P4.3 complete frame, clipboard, Find/Replace and physical docking | Current terminal-paragraph source PASS on AMD64 and ARM64 | [Run 49782747792](https://github.com/matedwq/JPEGSnoop/actions/runs/49782747792) passed original A/A, original/native and Linux replay: 49 states, 52 primary plus six held-preparation and twelve pre-button-down complete desktop pairs, 512 window and 81 dialog contracts. All 1,044 raw records passed independent replay. The [frozen evidence](P43_FINAL_FRAME_EVIDENCE.json) binds all 16 current production files. Previous failed run 49778248416 remains FAIL; its exact XOR-outline differences and the fixed pointer/presentation protocol are retained in the RTF ledger. Ordinary saved RTF and all final-product UI actions remain separate gates. |
| P4.4 complete native EXE build admission | PASS on AMD64 and ARM64 | [Run 49727135755](https://github.com/matedwq/JPEGSnoop/actions/runs/49727135755): original resource payloads and native dependencies checked. Admission alone does not qualify full runtime behavior. |
| P4.4 complete GUI actions | Historical nine-scenario scope PASS; current expanded ordinary gate FAIL | [Run 49729247024](https://github.com/matedwq/JPEGSnoop/actions/runs/49729247024) passed its nine scenarios, 108 exact full RGB/control pairs per architecture and independent replay. The current ordinary gate contains 18 modes in eight phases. The fifth run fails strict second-Open preparation equality on both architectures; the later full caret-cohort and main A/B comparisons are not reached. |
| P5 native pixel-validation service | Fifth-run portable, AMD64, ARM64 and independent cross replay PASS | The corrected PSD source binding is exercised in the complete current R5 paths. P51/P52/P53, actual runtime, signature/DICOM tables, bounds and collection all pass in [run 49914406714](https://github.com/matedwq/JPEGSnoop/actions/runs/49914406714). Qualified static WebP/WIC fallbacks remain. This component result does not supply a missing ownership or ordinary-product UI gate. |
| P6 fresh product PGO and link census | Fifth-run fresh profiles and exact selection replay PASS on both architectures | Both architectures select their fresh LTCG/reference products because PGO misses the performance adoption criterion. AMD64: 2,448,896 bytes, SHA256 a26c42cae6258791c604065c7f9dcf2db0e26f609ae14a7c278edb33e487eaaf. ARM64: 2,534,912 bytes, SHA256 0693363ae098b44f40fdac02e50d3e5c99ae3b46625e93249f757fb96953c170. These exact selections were used by the ordinary jobs; the previous ARM64 PGO selection is historical. |
| P7 final full qualification | Fifth complete attempt FAIL: 13 successful, five failed and three skipped jobs | Both current Windows 49-case matrices and their independent cross replay pass. JPEG repeat-control failures block ownership completion. Strict ordinary UI finds 32 one-level AMD64 icon pixels and 16 ARM64 mnemonic-underline pixels. UI replay and the owner package are skipped. See [the fifth-run ledger](P7_FIFTH_FINAL_RUN.md). |
| P8 clean source and Stable publication | Fifth-run clean package prepared; publication pending | CI prepares 222 exact clean files at 0f83ffd4680fe9a2d3a77abad282a4c228295698, including the original DEFLATE snapshot and patch. The inner ZIP remains 1,497,613 bytes, SHA256 ab2ff4db4035c17b518d146ec080830b641fb7d393166445831aaba40bd8ea19. It is not runtime qualified. No automatically qualified owner package was emitted; main and Latest Stable remain 1.8.6.8. |

## Current correction sequence

The latest complete attempt is [run 49914406714](P7_FIFTH_FINAL_RUN.md):
**FAILURE** at source `0f83ffd4680fe9a2d3a77abad282a4c228295698`,
attempt 1. It finished at 03:53:49 on 17 December 2026 in Asia/Yekaterinburg
(22:53:49 UTC on 16 December). Its 21 jobs ended with 13 success, five failure
and three skipped. No 1.8.6.9 Stable tag or release exists, and the owner
package job was skipped. The owner-check script and instructions already
exist as source files.

The previous PSD derivation-source assertion and deterministic negative-PNG
fixture correction now pass their complete current R5/functional paths.
The retained-output hard-link reconstruction no longer stops the ordinary
UI job. The current CursorBlinkRate owner retains actual INFINITE readings
throughout all inspected fifth-run initial, preparation, scene and phase
records and restores the original raw value and runtime interval.

Two investigations remain open:

1. **JPEG repeat-control stability.** AMD64 primary repair0-w4-96-input has
   candidate repeat spread 1.0660796348; ARM64 mandatory longer
   repair0-w4-24-input has reference spread 1.0544190754. Both exceed the
   unchanged 1.05 limit. A bounded read-only inspector
   [49925838904](https://github.com/matedwq/JPEGSnoop/actions/runs/49925838904)
   reconstructs all 1,728 retained calls and confirms the same failures
   inside process wall timing. Both are multi-pair failures; removing a
   sample or changing the timing boundary is unsupported. Product logs
   contain rounded worker thread-CPU fields, but separate whole-process CPU
   and system timelines are absent. No scheduling or I/O cause is asserted.
   The source-reviewed V3 proposal fixes five mandatory case counts at
   4/16/4/16/4, using reference-only durations. It preserves primary slowdown
   vetoes, all samples and both 5% thresholds. At this checkpoint V3 is
   **PREPARED_NOT_ADOPTED_NOT_RUN**; the earlier uniform five-by-four draft
   also remains unadopted and unrun. Actual portable guards and new timing
   evidence are still required. The fixed-96 mixed confirmation remains
   unmeasured because its dependent fifth-run job was skipped.

2. **Strict ordinary UI.** The fifth-run read-only inspector
   [49928180087](https://github.com/matedwq/JPEGSnoop/actions/runs/49928180087)
   binds the actual complete failing images. AMD64 edit-open has 32 icon
   pixels differing by at most one level; ARM64 batch-drop-complete has
   16 mnemonic-underline pixels. Each retained triple is stable and the
   control contracts are equal. Subsequent bounded diagnostics now localize
   the folder variation to the borrowed color DIB before owned-icon
   extraction, and directly record the ARM64 dialog cue-state difference.
   Both are findings, not ordinary-product PASS results.
   The AMD64 retained data has B1=B2=A2 and a differing first original A1.
   The borrowed 16-by-16 image reproduces every one of the fifth run's 256
   folder pixels at both endpoints using the unchanged source-over
   expression. The other 14 JPEG-icon pixels remain unassociated.
   The ARM64 complete eight-phase route reproduces exactly the original
   16-pixel failure: original dialog/label/Open-button UI state is 0,
   native state is 3, while both frames are 0 and the system cue preference
   is false. Prior physical keyboard and mouse histories differ.
   The controlled original-only prefix observation now shows the transition
   before native execution, followed by exact equality of all four main roles.
   A fixed original prefix and a shared real-mouse input precondition are being
   integrated into the final fixture. Neither supplies release qualification.
   No mask, relaxed RGB threshold, removed sample or unchanged rerun is
   introduced.

The strict Shell preparation comparison fails before the ordinary verifier's
full caret-cohort and main A/B comparisons. The successful getter observations
therefore are not a retrospective full UI PASS. The source-boundary observer
remains a diagnostic with private never-release EXEs; it cannot qualify
the selected ordinary product or automatically reproduce ARM64 input history.

A changed test or source file does not inherit a historical full PASS. The
next complete run must build/profile its own selected EXEs from its exact
clean tree, execute both architectures and independently replay all gate
evidence. Only completed automatic qualification may produce the owner
DPI package.

## Earlier scoped evidence

The [fourth-run ledger](P7_FOURTH_FINAL_RUN.md),
[third-run ledger](P7_THIRD_FINAL_RUN.md) and
[second-run ledger](P7_SECOND_FINAL_RUN.md) retain previous failures and
their corrections. The [source status at the fourth input commit](https://github.com/matedwq/JPEGSnoop/blob/6a1120d8450ddd5f404ed5cfab4a6072c38a32d2/docs/STATUS_1.8.6.9.md)
retains the longer historical scoped-result table.

Earlier ordinary UI, exact saved RTF, Shell controls and seven AMD64 icon
differences remain recorded in [the fresh editing ledger](P7_FRESH_EDITING_CHECK.md).
Current ordinary UI must pass its own literal full-RGB and complete control
comparisons. The later hosted caret diagnostic is documented above as FAIL;
its retained products and partial observations cannot supply final qualification.
The corrected owner now has actual fifth-run INFINITE observations, while
the strict expanded ordinary UI qualification remains incomplete.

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

## Completed diagnostic follow-ups

### ARM64 passive cue history

Commit `40b181f8823d1285bc987917027c73a9803a271b`,
[run 49945692155](https://github.com/matedwq/JPEGSnoop/actions/runs/49945692155),
completed all three diagnostic jobs. All 38 actual portable controls passed
(8 positive, 30 rejection cases), and the original eight phases completed
with their four exactly retained fifth-run PEs used only as diagnostic inputs.
The ordinary comparator remains **FAIL** at
`batch-drop-complete/open-2-initial`: exactly 16 RGB pixels on two underline
rows, with equal full control metadata.

All 40 passive WM_QUERYUISTATE calls succeeded. Both frames are 0;
the original dialog, filename label and Open button are 0, while all three
native windows are 3 (HIDEFOCUS | HIDEACCEL). These values remain unchanged
before and after both Opens. All 16 SPI_GETKEYBOARDCUES calls succeed and
return false. Native and Linux independently reconstructed ten complete
evidence packets with identical bytes. Source/PE identity, eight joined
phases, Shell restoration and restoration of CursorBlinkRate to 530 ms
are retained. This identifies the visible cue-state difference, not the
initialization event that caused it.

No caption-click activation fallback occurred in any of the 86 retained
activation records. Both modeless-owner roles previously received physical
Ctrl+N/Ctrl+O. The original target role performs its physical Batch drop
after its preparation and before the native target process starts; the
native preparation therefore follows a different physical-input history.
Absolute timestamps for earlier activation calls are not available.
A fixed, checked, shared caption click before both preparations is a
prospective input control, not an adopted correction.

The independent completed audit is Git blob
`7f556bbcac68b8cdd0b3fb6f94a597520b583e24`. Raw native/Linux logs are
`c79b85ea3a70a99e21a9de9e61b243826b41b357` and
`6816da188cdc262cbbc3e9bbf119af9a7f676584`. Their ordinary FAIL is retained.

### AMD64 borrowed DIB and exact retained analysis

Commit `d26d6bb8d16bb2ec6d5cb09a343c682278b90324`,
[run 49945961907](https://github.com/matedwq/JPEGSnoop/actions/runs/49945961907),
remains **FAILURE** in both Windows and Linux. Its 131 portable controls
passed and all four fixed application observations completed. Both original
replayers stopped at `deadline - started == 180`, before pair verification.

A separate read-only inspector at
`9673a93e8a3cbc70b85955583be7b0133a80aad7`,
[run 49949491815](https://github.com/matedwq/JPEGSnoop/actions/runs/49949491815),
completed successfully. It validates whole archive identities, all member
CRCs, source/PE bindings, the four unchanged pure role validators and all
six pairs. It performs no product execution, desktop capture or original
full-replay invocation with fabricated context.

The actual retained start is 851.0317475, deadline 1031.0317475000002,
and finish 915.6039886. The producer relation `deadline == start + 180`
is exactly true; the inverse subtraction is 180.0000000000001.
The phase finished after 64.57224109999993 seconds, inside its original
bound. A future verifier can use the exact producer relation plus finite
float and within-deadline checks without extending the deadline. This
does not relabel either historical failed job.

All eight borrowed snapshots are available, 1,024 bytes each. Every role's
before/after bytes are equal. B1, B2 and A2 are identical in all five full
RGB states, controls and source/owned/render bytes. A1 differs from the
later original A2 at 18 borrowed RGB pixels (32 channels, maximum one);
its Open layout also differs. All 1,040 GetPixel points match BitBlt, and
the observer changes zero complete desktop pixels or control contracts.

For all 256 pixels and three color channels, the later borrowed image
matches the exact rounding expression
`floor((floor(255*C/Q)*Q+127)/255)` applied to the first image
(with zero when Q is zero). This is an arithmetic correspondence, not
proof of which operation wrote those bytes. Applying it again would change
16 pixels, although the observed B1/B2/A2 remain equal.

Using the fixed toolbar-derived origin [202,140], every pixel of both
fifth-run folder images is exactly `C + 255 - Q` from the corresponding
borrowed image. The complete 256-pixel correspondence has no fitted color
offset and no modified image. The root proof is
`81bd6080c76b0573ca2fdf8ff472c6927df300e6`.
The separate 14 JPEG-file-icon pixels remain outside the source association.
The underlying cache writer and any cross-process preparation effect are
not established.

### Completed original-only prefix observation

Commit `f3b1dc25ba66c20c6031bff7efbb97284c879de4`,
[run 49954421184](https://github.com/matedwq/JPEGSnoop/actions/runs/49954421184),
completed both Windows and Linux jobs. All **168 actual portable controls**
passed. The fixed sequence is A0(original, no source RPC), A1(original),
B1(native), B2(native), A2(original), with one unchanged 180-second deadline.
The phase finished in 75.1357713 seconds. A0 joined with exit zero before A1;
its source directory contains only the attachment receipt.

All 72 full RGB and 72 BGRX samples are retained. The ten role pairs cover
40 common-state comparisons; the six main pairs also retain their fifth
post-observer state. A0 differs from every main role in both Open states
at 178,977 pixels and in complete controls, while surrounding frames match.
The A0/A1 transition is already between two original processes, before any
native product or source-observer RPC.

All four main roles match in every full RGB/control state, owned icon,
mask and render representation. All eight borrowed snapshots match the
previous later representation (SHA256
552d1aa273cba8887df2e8ead30dbe344852210e0f3f3b9770ac042484b70bcc).
The inherited main-cohort label is therefore
`INCONCLUSIVE_NO_VARIATION_NO_RETRY`; the separate complete A0 matrix
retains the observed first-process transition. No label is rewritten.

Root independently decodes the complete original A0 PNG, checks every PNG
chunk CRC and the zlib checksum, and reproduces its complete P7 raw-record
SHA256 `960a56c13e76df3b5579ea34ffc868e99cc8e90e4915e4f5023c6a9a48a0cbbb`.
All 256 folder pixels at the previously fixed origin [202,140] exactly match
the earlier first representation and the fifth run's original folder image.
The whole 768-byte RGB region is SHA256
`831dde2e88400a833e5ac500f165bdd9f88f29d9cebb0b86cc434e82705440e3`.
This strengthens the original-only history observation; it does not identify
a cache writer. The proof is Git blob
`18ac1b6de3b781b15ab9170b24771097fef7a4ca`.

All 23 bounded packets from each completed log pass exact byte-length and
SHA256 checks. Their raw payload strings match except for the explicitly
separate output-report identity field. The full native and Linux report
files have different byte identities; the workflow's complete Python value
comparison passed. Root does not claim independent whole-report byte equality.
No product rerun or additional artifact reader was needed.

### Current fixture integration

The fixed mouse preparation is source reviewed for all twelve existing
original/native Shell roles. The first diagnostic attempt,
[49957072000](https://github.com/matedwq/JPEGSnoop/actions/runs/49957072000),
failed in a portable negative control before any product ran: it incorrectly
required a nonempty exception message. Its completed failure is preserved.
The corrected predicate accepts an empty message only when an exception was
actually caught; the FAIL status, traceback and cleanup checks remain required.

The corrected source at `80a3052a3fe78f26feffbcf6e61107f1fdbcccaf`,
[run 49958015791](https://github.com/matedwq/JPEGSnoop/actions/runs/49958015791),
completed all 103 portable controls (51 Shell and 52 diagnostic adapter
controls), but the native and Linux diagnostic jobs remain **FAILURE**.
The first desktop's twelve ordinary startup observations completed, then the
unchanged original A/A guard rejected `shell-control-a` versus
`shell-control-b/control-load-initial` complete RGB. Seven subsequent phases
were not started. All twelve new caption-preparation slots and both target
cue files are absent: actual new gesture calls are zero, and mouse efficacy
has not been observed. No ordinary final comparator result is present.

The native owner records normal runner exit zero, no forced descendants,
restored Default desktop, exact raw/runtime CursorBlinkRate restoration to
530 ms and no cleanup errors. All nine failure packets are byte-identical
between native and Linux. The Linux failure branch validates binding/seal
and retains the native failure; it does not complete PE/target or ordinary
qualification replay. The packet container is Git blob
`87882b2e59c17ff29c564605a746ef409f00354a`.
The 30,016,219-byte native artifact is `17072958852`, SHA256
`00a4ab24006531cf4a6ffb1c1b5adf23469e936b69679561658f93e1143b0916`.
This result supplies no fresh product qualification.

The separate read-only inspector at `c7daf70d10e37913b3d759fb4030cd475f5e465c`,
[run 49961414236](https://github.com/matedwq/JPEGSnoop/actions/runs/49961414236),
completed successfully. The entire original archive (615 members, 1,147,974,524
expanded bytes), all CRC/SHA identities and the producer seal passed. All 80
state triples and 192 readiness captures are retained and individually stable;
432 complete raw captures were validated. All 36 inherited control contracts
match, but 19 of the 36 mandatory full-RGB comparisons differ. The original
startup failure is preserved.

The first original A/A pair differs at 14,009 pixels inside the unchanged
Shell file-view window: the two thumbnails and labels occupy different vertical
positions. All 50 control records are literally equal. Root independently
decoded both complete PNGs, reconstructed both full raw hashes and reproduced
the complete changed-pixel JSONL (1,365,219 bytes, SHA256
bacdd24cffc46bd994e9ed7e3142fde194484e61c2ea9d0eceda699a2bb4d03e).
A different original Open state also differs in the navigation pane; all eight
native B/B states differ at 18 folder-icon pixels by at most one channel level.
Both control-b implementations match in all ten states. The recorded sequence
does not establish a permanently warm cache or identify the underlying writer.

Source review establishes that these startup roles were outside per-role
COMMON restoration: canonical.json is created only after verify_startup.
The prospective fixed startup baseline has completed source review as described
below. Its amended fixture has not yet executed at this source-freeze checkpoint;
fresh complete-candidate runtime evidence remains pending.
The completed inspector audit is Git blob
`776787d4505a8463603e9cff1a38b6fe44e675a0`; the independent root PNG proof is
`fa34601c378052a7a36bedd21060ef0d972a333b`.

The ordinary final fixture has completed source review with four fixed
original-only preparations, one inside each of the four actual desktops
containing the existing twelve Shell Role preparations. Other phases also
display CommonDialogs; the count is specifically these twelve Role contexts.
The prefixes precede the first qualified original and require normal held-handle
join plus exact profile/CommonDialog restoration. The existing eight phases,
eighteen primary modes, thirty-six qualified observations and all old strict
comparisons remain.

A separate startup coordinator traces the four existing cold/preparation
processes and records their actual normal held-handle joins. It then freezes
one startup registry seed. Each of the four existing hot processes restores
that same ComDlg32 seed, checks the two read-only folder-view roots, and
performs the existing mouse plus two-Open preparation before its original
qualified states. It adds no application launch. A preparation, binding,
cleanup or evidence-write error prevents all subsequent startup admissions.

All original 36 startup comparisons still run before the new fixture replay
and before acceptance of the final canonical baseline. The new replay also
requires four within-process Open1/Open2 equalities and all six second-Open
pairs across the four hot processes. Exactness refers separately to recorded
registry inputs and complete unmasked RGB; no complete internal Shell-cache
state is claimed.

Planned application starts are **42**, including the four original prefixes,
versus the previous 38. The phase/runner budgets remain **600/630 seconds**;
each preparation keeps its existing **60-second** budget. There are twenty
dedicated caption clicks across twelve old roles, four hot startup roles and
four prefixes. Sixteen within-process Open comparisons are now mandatory.
The startup extension adds eight fixed Open/Cancel cycles and 48 full primary
RGB samples, plus all actual readiness records.

The exact prospective protocol is documented in
[P7_FINAL_SHELL_PREPARATION.md](P7_FINAL_SHELL_PREPARATION.md). The Shell portable
suite has **125 planned controls**: fifty-one previously executed controls,
thirty-five source-reviewed prefix controls and thirty-nine source-reviewed
startup controls. The new seventy-four controls have not executed at this
source checkpoint. The startup extension includes nine actual
coordinator/context/wrapper tests with synthetic registry and held-handle
boundaries, with product creation explicitly prohibited.

Independent source review is retained in Git blob
`4cbb270dda838df2e90300d589ad83862c82bae6`. No runtime pass is inferred from
source review. The complete fresh qualification must pass on both architectures
before the owner package can be produced. The owner will perform the already
agreed 125/150/200 percent Windows checks on the qualified selected executable.
