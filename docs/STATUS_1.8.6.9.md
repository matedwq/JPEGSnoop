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
| P3 independent application/forensic/recovery core | Previous qualification retained; current final-source integration pending | Current-source [run 49798017801](https://github.com/matedwq/JPEGSnoop/actions/runs/49798017801) passed behavior/CLI, both recovery routes, active Stop and final JPEG timing on both architectures. All four mixed slowdown criteria pass, but x64 one-worker and ARM64 four-worker repeat controls remain REVIEW_CONTROL_BIAS. The run stays FAIL. The earlier x64 slowdown in run 49783912589 remains historical evidence. Final published-EXE comparison and successful same-run ownership/timing are mandatory P7 gates. |
| P4.1 first four dialogs | PASS on AMD64 and ARM64 | [Run 49717546089](https://github.com/matedwq/JPEGSnoop/actions/runs/49717546089): About, JPEG export, TIFF export and video range. |
| P4.1 additional five dialogs | PASS on AMD64 and ARM64 | [Run 49717546015](https://github.com/matedwq/JPEGSnoop/actions/runs/49717546015): settings, offsets, decode detail, MCU lookup and database management. |
| P4.1 remaining six dialogs | PASS on AMD64 and ARM64 | [Run 49719955306](https://github.com/matedwq/JPEGSnoop/actions/runs/49719955306): 73 cases, 247 complete original/native capture pairs per architecture, exact control/model and accessibility evidence. |
| P4.2 native image view | PASS on AMD64 and ARM64 | [Run 49713980292](https://github.com/matedwq/JPEGSnoop/actions/runs/49713980292): nine fixtures, 118 exact records per architecture, physical scrolling and independent replay. |
| P4.3 complete frame, clipboard, Find/Replace and physical docking | Current terminal-paragraph source PASS on AMD64 and ARM64 | [Run 49782747792](https://github.com/matedwq/JPEGSnoop/actions/runs/49782747792) passed original A/A, original/native and Linux replay: 49 states, 52 primary plus six held-preparation and twelve pre-button-down complete desktop pairs, 512 window and 81 dialog contracts. All 1,044 raw records passed independent replay. The [frozen evidence](P43_FINAL_FRAME_EVIDENCE.json) binds all 16 current production files. Previous failed run 49778248416 remains FAIL; its exact XOR-outline differences and the fixed pointer/presentation protocol are retained in the RTF ledger. Ordinary saved RTF and all final-product UI actions remain separate gates. |
| P4.4 complete native EXE build admission | PASS on AMD64 and ARM64 | [Run 49727135755](https://github.com/matedwq/JPEGSnoop/actions/runs/49727135755): original resource payloads and native dependencies checked. Admission alone does not qualify full runtime behavior. |
| P4.4 complete GUI actions | PASS within original nine-scenario scope on both architectures | [Run 49729247024](https://github.com/matedwq/JPEGSnoop/actions/runs/49729247024): nine scenarios, 108 exact full RGB/control pairs per architecture and independent Linux replay passed after the documented owner-enable controller correction. The expanded modified-document, modeless-owner, recent-file and active-drop cohort is integrated into the exact ordinary final EXE gate: 18 modes, eight phases; runtime qualification pending. |
| P5 native pixel-validation service | Current portable components and Windows behavior passed; final qualification pending | Historical [core run 49722133918](https://github.com/matedwq/JPEGSnoop/actions/runs/49722133918) and [longer ARM64 timing 49727192482](https://github.com/matedwq/JPEGSnoop/actions/runs/49727192482) remain separate. The current equivalent PNG CRC table retains exact provenance. Fresh portable P51/P52/P53 and independent shallow replay passed. [Windows run 49798017801](https://github.com/matedwq/JPEGSnoop/actions/runs/49798017801) passed actual native validation, behavior, CLI, recovery, Stop and final JPEG timing, but mixed repeat-control failures block its qualification. Native full decode remains limited to admitted bounded profiles; other outcomes retain the verifier. |
| P6 fresh product PGO and link census | First exact clean-source experiment and selection replays PASS; new final profile pending | Both architectures in [the first final run 49750524877](https://github.com/matedwq/JPEGSnoop/actions/runs/49750524877) completed the full ordinary-product experiment and independent Linux selection replays. Both correctly selected LTCG because full PGO eligibility was not met. These EXEs are not final-qualified. The subsequent signature, terminal-paragraph and codec-validation production changes require a fresh same-source final profile; no old profile or selection is carried forward. Historical feasibility [run 49733410062](https://github.com/matedwq/JPEGSnoop/actions/runs/49733410062) remains separate. |
| P7 final full qualification | First full attempt FAIL; next complete composed attempt prepared | [The first final run 49750524877](https://github.com/matedwq/JPEGSnoop/actions/runs/49750524877) retained all 294 primary recovery observations but failed historical-reference contracts, the UI controller and ARM64 R5 timing. Its verdict stays unchanged. Reviewed production/controller/contract corrections now require a fresh 49-case matrix, selected-EXE 18-mode full-desktop UI, same-source R5 and ownership/timing, new profile and independent Linux replays. The known scoped Shell difference and latest mixed control failures remain open; the full gate cannot waive them. |
| P8 clean source and Stable publication | Current clean source prepared and independently verified; final builds and publication pending | Actual AMD64/ARM64 compiler and dependency evidence originally selected 215 required source/build/license files. Current preparation at d3a596def4f55a30b5189c318f5d1cdda05a4737 verifies 220 files: the same compiler closure plus five exact provenance support files. Its 1,482,146-byte source archive has SHA256 db57eb96c4597e7d4335f2db3c5d5a5d92a0f5d7b062debe6b12184049d935a9. The current source still needs fresh final builds and runtime qualification. The package remains PREPARED_NOT_QUALIFIED; owner DPI is pending and main, Stable tag and release are unchanged. |

## Current correction sequence

| Check | Recorded result and remaining requirement |
| --- | --- |
| R5 bounded signature lookup | [Run 49763644650](https://github.com/matedwq/JPEGSnoop/actions/runs/49763644650) passed both native architectures, portable checks and independent cross replay. All 3,347 signature rows, 6,694 lookups and 22 boundary vectors pass. Signature median candidate/reference ratios are 0.838283 on x64 and 0.707480 on ARM64; DICOM ratios are 0.999108 and 1.012568. The 5% thresholds are unchanged. This production source must also pass the final workflow at its exact final commit. |
| Published ordinary recovery | Retained candidate outputs and compact reports match published 1.8.6.8 in all 49 primary cases on each architecture. The old 1.8.6.6 CR3-span and x64 DHT-repair differences now have explicit frozen historical contracts. Replaying retained evidence supports the correction but does not convert the old failed run into a PASS. All mandatory primary and repeated launches must execute again in the final gate. |
| CLI oracle version | The first current-source ownership attempt differed only in its frozen .8 versus native .9 version text. The CLI-only oracle build now audits a temporary version-declaration alignment and restores the exact original header afterward. The primary frozen recovery/timing EXE remains unchanged. Both architectures passed the CLI comparison in run 49768009688; that run's timing qualification is still open. |
| Scoped ordinary UI controller | Both [run 49765182720](https://github.com/matedwq/JPEGSnoop/actions/runs/49765182720) and [corrected scoped run 49771138078](https://github.com/matedwq/JPEGSnoop/actions/runs/49771138078) remain FAIL. The corrected run observed all ten declared modes and passed question-HWND lifetime, unique Save As filename-field selection, A/A and B/B controls and cleanup. Both edit-new and edit-open are exact. Remaining strict differences are the final empty RTF paragraph and Shell state inherited between role processes, plus retained Shell rendering variation. The original/native saved RTF files differ only by the literal four-byte color command at zero-based offsets 1962–1965; the production correction has now passed the separate P4.3 component gate. [Fresh ordinary run 49785302837](https://github.com/matedwq/JPEGSnoop/actions/runs/49785302837) built both new ordinary EXEs and completed startup/Shell controls, then failed before editing captures: a nested preparation probe changed the shared ctypes function argument type. All four editing-role entries in the first editing phase failed on each architecture; dirty-close-save and RTF were not reached. The reviewed correction gives each external probe a private typed GetGUIThreadInfo function binding. [Corrected fresh run 49789225678](https://github.com/matedwq/JPEGSnoop/actions/runs/49789225678) reached all live phases at source 3509f013cc76a6f1a9396aacf2e09a8e91f0748f: ARM64 passed, x64 failed strict full-RGB equality of the second fixed Open preparation for edit-save-as. Independent replay confirms all 100 strict ARM64 pairs and all 1,176 raw records per architecture. x64 has 93 exact main pairs and seven system-file-dialog icon differences; all 100 control contracts and saved RTF match. The same exact 32-pixel difference is independently reproduced between two frozen-original records, but no supported non-pixel precondition or correction has been identified. The strict run remains FAIL; automatic cross replay was skipped. See [the complete fresh-result ledger](P7_FRESH_EDITING_CHECK.md). The earlier failed run remains FAIL. Scoped fixed EXEs are not final qualification. |
| Current-source timing | [Run 49768009688](https://github.com/matedwq/JPEGSnoop/actions/runs/49768009688) retains REVIEW on both architectures. All behavior, CLI, output/report equality, recovery and active Stop checks passed. x64 mixed one-worker candidate/reference median ratio is 1.131004, with same-binary control failures also present. ARM64 mixed one-worker passes at 0.971627; mixed four-worker and some JPEG cohorts remain unqualified because their controls fail. The single fixed [per-profile CPU diagnostic 49777383509](https://github.com/matedwq/JPEGSnoop/actions/runs/49777383509) completed all 432 prescribed processes on each architecture with exact retained binaries and payloads. It remains DIAGNOSTIC_ONLY and cannot replace the failed qualification. Its PNG/WebP observations prompted a bounded CRC-table and duplicate still-raster-hash correction. All 35 portable codec tests and the existing portable ownership helper passed. [Current-source Windows run 49783912589](https://github.com/matedwq/JPEGSnoop/actions/runs/49783912589) completed: behavior, CLI, recovery, active Stop and final JPEG timing pass on both architectures; ARM64 mixed timing and cross-architecture replay pass. The run remains FAIL because x64 mixed one-worker wall median/block ratios are 1.0500427204/1.0521938290 with passing controls. x64 four-worker mixed timing passes. Independent replay retained all 288 mixed invocations and 864 JPEG invocations per architecture. A separate fixed local hash-accumulator experiment showed no demonstrated benefit and was not adopted. See [the source and evidence ledger](P7_CODEC_VALIDATION_COST.md). |
| Current PNG decoder qualification | The [source and completed Windows ledger](P7_PNG_CRC_TABLE.md) retains all 35 portable codec tests and exact actual-library comparison on 12 fixtures. [Run 49798017801](https://github.com/matedwq/JPEGSnoop/actions/runs/49798017801) completed with behavior/CLI, recovery, Stop and final JPEG PASS on both architectures; semantic cross replay also passes. The run remains FAIL because mixed x64 one-worker has reference repeat spread 1.0534805292 and ARM64 four-worker has candidate spread 1.0536235886. All four slowdown criteria pass, but those control failures cannot be ignored. All 288 mixed and 864 JPEG invocations per architecture were independently replayed, with no rerun, discarded sample or threshold change. |
| Current codecs in full R5 | The reviewed and integrated [explicit current-codec route](P7_CURRENT_CODEC_REVISION.md) binds Validation.cpp, PNG and provenance plus two qualification-driver changes against the unchanged 106-path baseline. The other 101 historical digests and every vector/oracle stay exact. Fresh portable P51/P52/P53 with nonrecovering UBSan, raw replay from a separate depth-one checkout and focused rejection checks passed at fe8487a436b421e00ab752a81fb1c62f7706c8e7. Independent source review found no blocker. Fresh same-commit Windows/cross execution remains required; the earlier one-path ledger is historical only. |
| Mandatory final ownership binding | The [reviewed same-run gate](P7_FINAL_OWNERSHIP_BINDING.md) closes a missing final dependency: portable and both native ownership lanes, recovery, Stop and unchanged JPEG/mixed timing must all pass at the exact caller commit/run/attempt. Source is bound before compilation and after tests; the collector re-evaluates the original raw timing functions. Semantic cross PASS cannot override native REVIEW. All existing commands, counts, thresholds and timeouts remain unchanged. Twenty-two negative guards passed; the complete positive chain remains pending actual final CI. |
| Exact final candidate | One fresh full composed workflow is prepared. It must qualify the actual clean-source builds and their selected EXEs, current R5, current ownership, all 49 functional cases and all 18 UI modes before generating an owner package. Main, Stable tag, release and owner package remain unchanged. |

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
