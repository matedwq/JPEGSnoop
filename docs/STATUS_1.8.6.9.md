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
| P3 independent application/forensic/recovery core | Current behavior and recovery PASS; final timing qualification blocked | [Second final run 49807169918](https://github.com/matedwq/JPEGSnoop/actions/runs/49807169918) passes behavior/CLI, both recovery routes, active Stop and all final JPEG cases on both architectures. AMD64 mixed timing passes. ARM64 four-worker mixed repeat controls remain REVIEW_CONTROL_BIAS; semantic cross PASS cannot override that result. |
| P4.1 first four dialogs | PASS on AMD64 and ARM64 | [Run 49717546089](https://github.com/matedwq/JPEGSnoop/actions/runs/49717546089): About, JPEG export, TIFF export and video range. |
| P4.1 additional five dialogs | PASS on AMD64 and ARM64 | [Run 49717546015](https://github.com/matedwq/JPEGSnoop/actions/runs/49717546015): settings, offsets, decode detail, MCU lookup and database management. |
| P4.1 remaining six dialogs | PASS on AMD64 and ARM64 | [Run 49719955306](https://github.com/matedwq/JPEGSnoop/actions/runs/49719955306): 73 cases, 247 complete original/native capture pairs per architecture, exact control/model and accessibility evidence. |
| P4.2 native image view | PASS on AMD64 and ARM64 | [Run 49713980292](https://github.com/matedwq/JPEGSnoop/actions/runs/49713980292): nine fixtures, 118 exact records per architecture, physical scrolling and independent replay. |
| P4.3 complete frame, clipboard, Find/Replace and physical docking | Current terminal-paragraph source PASS on AMD64 and ARM64 | [Run 49782747792](https://github.com/matedwq/JPEGSnoop/actions/runs/49782747792) passed original A/A, original/native and Linux replay: 49 states, 52 primary plus six held-preparation and twelve pre-button-down complete desktop pairs, 512 window and 81 dialog contracts. All 1,044 raw records passed independent replay. The [frozen evidence](P43_FINAL_FRAME_EVIDENCE.json) binds all 16 current production files. Previous failed run 49778248416 remains FAIL; its exact XOR-outline differences and the fixed pointer/presentation protocol are retained in the RTF ledger. Ordinary saved RTF and all final-product UI actions remain separate gates. |
| P4.4 complete native EXE build admission | PASS on AMD64 and ARM64 | [Run 49727135755](https://github.com/matedwq/JPEGSnoop/actions/runs/49727135755): original resource payloads and native dependencies checked. Admission alone does not qualify full runtime behavior. |
| P4.4 complete GUI actions | PASS within original nine-scenario scope on both architectures | [Run 49729247024](https://github.com/matedwq/JPEGSnoop/actions/runs/49729247024): nine scenarios, 108 exact full RGB/control pairs per architecture and independent Linux replay passed after the documented owner-enable controller correction. The expanded modified-document, modeless-owner, recent-file and active-drop cohort is integrated into the exact ordinary final EXE gate: 18 modes, eight phases; runtime qualification pending. |
| P5 native pixel-validation service | Current codec components PASS; integrated performance qualification remains open | The second full run passes the current P51/P52/P53 routes on portable, AMD64 and ARM64 with independent raw replay, exact provenance and bounded mutation/allocation checks. Current-source native validation/recovery outputs also pass. ARM64 mixed control failure remains an integrated ownership blocker. Qualified fallback behavior is retained. |
| P6 fresh product PGO and link census | Current ARM64 experiment PASS; AMD64 training FAIL | [Second final run 49807169918](https://github.com/matedwq/JPEGSnoop/actions/runs/49807169918) selects ARM64 LTCG after a complete fresh experiment and independent replay. AMD64 stops at the unchanged 900-second first instrumented-training deadline; no current AMD64 selection is produced. [Bounded retained-EXE diagnostic 49829255712](https://github.com/matedwq/JPEGSnoop/actions/runs/49829255712) and independent replay retain both instrumented processes at the fixed 60-second limit; the ordinary EXE completes all 129 inputs. The result is DIAGNOSTIC_ONLY / UNRESOLVED. The corrected fixed counter-width/path matrix [49845907404](https://github.com/matedwq/JPEGSnoop/actions/runs/49845907404) remains FAIL after a retained first-slot module-snapshot error; all four instrumented variants leave Batch at 0/129 within their observation bounds. Independent replay verifies all raw code/context and cleanup evidence. The fixed runtime/atomicity diagnostic [49856046416](https://github.com/matedwq/JPEGSnoop/actions/runs/49856046416) remains FAIL because EXACT/onecore has an invalid zero exit FILETIME. Both NOEXACT roles nevertheless completed the fixed one-worker input set in about 6.6 seconds, with all 129 reports and 512 exports byte-equal to retained current LTCG. A [reviewed AMD64-only NOEXACT policy](P6_AMD64_PROFILE_POLICY.md) is integrated locally for the next fresh product experiment; ARM64 stays EXACT. No diagnostic profile is adopted and no fresh Windows P6 result is claimed. See [the complete run ledger](P7_SECOND_FINAL_RUN.md). |
| P7 final full qualification | Second complete attempt FAIL | [Run 49807169918](https://github.com/matedwq/JPEGSnoop/actions/runs/49807169918) is blocked by AMD64 DICOM timing, ARM64 mixed repeat controls and AMD64 instrumented training. The ordinary selected-EXE UI/functional jobs and owner package were skipped because the profile matrix failed. The earlier strict Shell rendering failure remains open; no missing gate is inferred from component PASS. |
| P8 clean source and Stable publication | Current clean source independently verified; publication blocked | The second full run prepared and independently verified 220 exact files at source 94077311ba485d235407f681093cbe6f2c3679c4. The 1,482,146-byte inner archive has SHA256 db57eb96c4597e7d4335f2db3c5d5a5d92a0f5d7b062debe6b12184049d935a9. It is not runtime qualified. Owner DPI remains pending; main, Stable tag and release stay at 1.8.6.8. |

## Current correction sequence

The latest complete result is [run 49807169918](P7_SECOND_FINAL_RUN.md).
Earlier rows below retain historical experiments and failed attempts; they do
not replace its current source and artifact qualification.

The subsequent scoped experiments are recorded in that same ledger. ARM64
diagnostic 49825575322 retains a candidate repeat-control REVIEW despite exact
outputs and complete raw replay. A prospective mandatory long confirmation
preserves the original 24-file process workload, both 5% limits and every
primary verdict; it cannot override a primary slowdown. Windows DICOM
evaluation 49831797618 stops on both architectures before any product or
timing call because the controller did not canonicalize CMake's encoded
object-output path. The corrected fixed run 49838403742 passes both Windows
architectures and Linux replay. Its exact sorted-key source variant is
[adopted locally for the next composed candidate](P7_DICOM_SORTED_KEYS.md),
with balanced lookup ratios 0.451538 on AMD64 and 0.523472 on ARM64 and passing
repeat controls. The mandatory mixed long confirmation and the reviewed AMD64
profile-policy correction are also integrated locally; neither has yet executed
as part of a new complete Windows qualification. The latest Shell diagnostic
49860392646 remains FAIL before any icon-source observation; its phase omitted
the prelaunch caret-interval setup used by the ordinary UI controller. A scoped
support correction is being prepared without changing captures or equality.
These experiments do not change the latest complete qualification result.

| Check | Recorded result and remaining requirement |
| --- | --- |
| R5 bounded signature lookup | [Run 49763644650](https://github.com/matedwq/JPEGSnoop/actions/runs/49763644650) passed both native architectures, portable checks and independent cross replay. All 3,347 signature rows, 6,694 lookups and 22 boundary vectors pass. Signature median candidate/reference ratios are 0.838283 on x64 and 0.707480 on ARM64; DICOM ratios are 0.999108 and 1.012568. The 5% thresholds are unchanged. This production source must also pass the final workflow at its exact final commit. |
| Published ordinary recovery | Retained candidate outputs and compact reports match published 1.8.6.8 in all 49 primary cases on each architecture. The old 1.8.6.6 CR3-span and x64 DHT-repair differences now have explicit frozen historical contracts. Replaying retained evidence supports the correction but does not convert the old failed run into a PASS. All mandatory primary and repeated launches must execute again in the final gate. |
| CLI oracle version | The first current-source ownership attempt differed only in its frozen .8 versus native .9 version text. The CLI-only oracle build now audits a temporary version-declaration alignment and restores the exact original header afterward. The primary frozen recovery/timing EXE remains unchanged. Both architectures passed the CLI comparison in run 49768009688; that run's timing qualification is still open. |
| Scoped ordinary UI controller | Both [run 49765182720](https://github.com/matedwq/JPEGSnoop/actions/runs/49765182720) and [corrected scoped run 49771138078](https://github.com/matedwq/JPEGSnoop/actions/runs/49771138078) remain FAIL. The corrected run observed all ten declared modes and passed question-HWND lifetime, unique Save As filename-field selection, A/A and B/B controls and cleanup. Both edit-new and edit-open are exact. Remaining strict differences are the final empty RTF paragraph and Shell state inherited between role processes, plus retained Shell rendering variation. The original/native saved RTF files differ only by the literal four-byte color command at zero-based offsets 1962–1965; the production correction has now passed the separate P4.3 component gate. [Fresh ordinary run 49785302837](https://github.com/matedwq/JPEGSnoop/actions/runs/49785302837) built both new ordinary EXEs and completed startup/Shell controls, then failed before editing captures: a nested preparation probe changed the shared ctypes function argument type. All four editing-role entries in the first editing phase failed on each architecture; dirty-close-save and RTF were not reached. The reviewed correction gives each external probe a private typed GetGUIThreadInfo function binding. [Corrected fresh run 49789225678](https://github.com/matedwq/JPEGSnoop/actions/runs/49789225678) reached all live phases at source 3509f013cc76a6f1a9396aacf2e09a8e91f0748f: ARM64 passed, x64 failed strict full-RGB equality of the second fixed Open preparation for edit-save-as. Independent replay confirms all 100 strict ARM64 pairs and all 1,176 raw records per architecture. x64 has 93 exact main pairs and seven system-file-dialog icon differences; all 100 control contracts and saved RTF match. The same exact 32-pixel difference is independently reproduced between two frozen-original records, but no supported non-pixel precondition or correction has been identified. The strict run remains FAIL; automatic cross replay was skipped. See [the complete fresh-result ledger](P7_FRESH_EDITING_CHECK.md). The earlier failed run remains FAIL. Scoped fixed EXEs are not final qualification. |
| Current-source timing | [Run 49768009688](https://github.com/matedwq/JPEGSnoop/actions/runs/49768009688) retains REVIEW on both architectures. All behavior, CLI, output/report equality, recovery and active Stop checks passed. x64 mixed one-worker candidate/reference median ratio is 1.131004, with same-binary control failures also present. ARM64 mixed one-worker passes at 0.971627; mixed four-worker and some JPEG cohorts remain unqualified because their controls fail. The single fixed [per-profile CPU diagnostic 49777383509](https://github.com/matedwq/JPEGSnoop/actions/runs/49777383509) completed all 432 prescribed processes on each architecture with exact retained binaries and payloads. It remains DIAGNOSTIC_ONLY and cannot replace the failed qualification. Its PNG/WebP observations prompted a bounded CRC-table and duplicate still-raster-hash correction. All 35 portable codec tests and the existing portable ownership helper passed. [Current-source Windows run 49783912589](https://github.com/matedwq/JPEGSnoop/actions/runs/49783912589) completed: behavior, CLI, recovery, active Stop and final JPEG timing pass on both architectures; ARM64 mixed timing and cross-architecture replay pass. The run remains FAIL because x64 mixed one-worker wall median/block ratios are 1.0500427204/1.0521938290 with passing controls. x64 four-worker mixed timing passes. Independent replay retained all 288 mixed invocations and 864 JPEG invocations per architecture. A separate fixed local hash-accumulator experiment showed no demonstrated benefit and was not adopted. See [the source and evidence ledger](P7_CODEC_VALIDATION_COST.md). |
| Current PNG decoder qualification | The [source and completed Windows ledger](P7_PNG_CRC_TABLE.md) retains all 35 portable codec tests and exact actual-library comparison on 12 fixtures. [Run 49798017801](https://github.com/matedwq/JPEGSnoop/actions/runs/49798017801) completed with behavior/CLI, recovery, Stop and final JPEG PASS on both architectures; semantic cross replay also passes. The run remains FAIL because mixed x64 one-worker has reference repeat spread 1.0534805292 and ARM64 four-worker has candidate spread 1.0536235886. All four slowdown criteria pass, but those control failures cannot be ignored. All 288 mixed and 864 JPEG invocations per architecture were independently replayed, with no rerun, discarded sample or threshold change. |
| Current codecs in full R5 | The [explicit current-codec route](P7_CURRENT_CODEC_REVISION.md) passed actual same-source portable, AMD64 and ARM64 P51/P52/P53 execution and independent replay in the second full run. All 106 baseline-path bindings and retained provenance policies remain enforced. The unrelated AMD64 DICOM timing failure correctly blocks overall R5 qualification. |
| Mandatory final ownership binding | The [same-run gate](P7_FINAL_OWNERSHIP_BINDING.md) executed in run 49807169918. All 860 tracked files, actual binaries and reports bind correctly before/after compilation and tests. Portable and AMD64 complete positive chains pass. ARM64 retains its original mixed four-worker control review, and the collector correctly remains BLOCKED despite all four semantic cross comparisons passing. |
| Exact final candidate | The second complete composed attempt has finished FAIL. Its exact source, artifacts, raw measurements and independent replays are recorded in [the second-run ledger](P7_SECOND_FINAL_RUN.md). No unchanged full retry, selected-product substitution or owner package is produced. Corrections must be justified before a new complete same-source qualification. |

The corrected scoped Shell sequence uses the unchanged full gate's original
A/A and native B/B controls. Its warm A/B and all editing comparisons remain
literal full RGB and complete control-state comparisons. Only actual common-Shell
surfaces within the existing `shell-cold` and `shell-preparation` modes keep
their explicitly recorded diagnostic classification. Their other windows and
all application semantics remain strict.
No failed run is relabelled, no timing threshold is relaxed, and no older EXE
is substituted for the eventual final selected product.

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
