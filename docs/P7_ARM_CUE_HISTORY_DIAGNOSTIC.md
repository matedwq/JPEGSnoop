# ARM64 cue history with a fixed mouse precondition

Status: **prospective source prepared, NOT RUN**. This revision adds a declared fixed mouse input to the complete ordinary route while reusing retained ARM64 executables. It cannot qualify a release, replace the fifth full run, or convert a historical failure into a pass. The earlier passive-only diagnostic has completed; its actual result below is separate from this unexecuted revision.

## Question and evidence boundary

The fifth full run, 49914406714 at source 0f83ffd4680fe9a2d3a77abad282a4c228295698, retained an ARM64 full RGB difference in the second fixed Open of batch-drop-complete. The inspected pair had the same fifty controls; sixteen differing pixels represented visible accelerator underlines in the original and hidden underlines in the native image. This describes the observed pixels. It does not identify the message, caller, previous input event, or application behavior that produced them.

The completed ARM64 passive-only diagnostic, run 49945692155 at 40b181f8823d1285bc987917027c73a9803a271b, subsequently retained all eight phases. Its native and Linux diagnostic checks completed. Both Opens returned WM_QUERYUISTATE 0 for the original dialog, filename label and Open button, and 3 for those native targets; both frames returned 0. All sixteen SPI_GETKEYBOARDCUES calls succeeded with value 0. The original ordinary comparator still failed on the same sixteen second-Open pixels. The full native and Linux packet strings were equal; the durable exact packet container is Git blob 3a47f15233bb53ce78541bc6341cebe1fddc9139, SHA256 53064b8313c13b6dd81895a942ff40f46cedbd795bad967aa16c763b35cb5a3b.

These facts establish a cue-state difference on the actual ARM route. They do not establish which prior input or message caused it. The shorter x64 observation does not resolve that ARM attribution. This prospective revision tests one shared, explicit input precondition without a cue setter or a pixel exception. It retains the complete route instead of substituting a standalone Open pair.

Only the two batch-drop-complete preparations receive passive queries, on the same fixed schedule as before. The separate input change is one checked physical caption-click gesture for each role in all six Shell modes: twelve additional gestures, comprising twenty-four additional mouse SendInput events from that helper. This count excludes all pre-existing activation fallbacks, dragging and other input in the route. No WM_CHANGEUISTATE, WM_UPDATEUISTATE, forced hidden-cue flag, additional Open, capture retry, wait or returned-bit selection is introduced.

## First portable attempt and the correction

The first mouse-precondition revision bb4cc8b23b7806ff03ea9bd2051a95e51d7afb78 ran once as 49957072000, attempt 1. Portable job 153982814806 failed at P7ShellEnvironmentPreflight.py:193 before the ARM wrapper preflight or any Windows application started. Native and Linux replay jobs were skipped. That run remains FAILURE; its planned 51 Shell checks did not finish and the 52 wrapper checks did not start.

The actual log identifies the assertion requiring a truthy error string. The source catches AssertionError as str(error), while some intended rejection paths use bare assertions and therefore yield an empty string. The corrected predicate is error is not None; the separate requirements for status FAIL and the retained operation_error traceback remain. The helper, synthetic cases, counts and runtime input policy are unchanged. The dependent source identities and exact publication-parent binding change explicitly; this is not an unchanged rerun or a reinterpretation of the failed result.

The full completed log was preserved before analysis as Git blob a3b0727f140d8f43dd495889aa754e03139c29a6, 52,782 bytes, SHA256 0b7a11c197baea4813b1a6eb4ee6e73d7554cce1f19a9ecf12123e425d01e35e. This corrected revision remains source-prepared and NOT RUN at the time this document is frozen.

## Current input source and retained product source

The corrected diagnostic checkout is an exact child of published bb4cc8b23b7806ff03ea9bd2051a95e51d7afb78, tree 0ae59e80ff8f468edb278b351b7242964d78117b. That first revision was a direct child of the retained baseline 0f83ffd4680fe9a2d3a77abad282a4c228295698, tree 24ecbe4562467533f2b4671c4c00a2a0949f6533. The new publication_parent field records the immediate parent; SOURCE and support_revision.parent/parent_tree continue to name the old immutable comparison baseline. Arbitrary descendants are not accepted. Of the baseline's 877 tracked files, 875 remain byte-for-byte unchanged and exactly two reviewed Shell support files change. Five diagnostic additions make the new tree 882 files. The five additions are:

- tests/P7ArmCueDiagnostic.py
- tests/P7ArmCuePreflight.py
- tests/arm_cue_history/plan.json
- .github/workflows/arm-cue-history-diagnostic.yml
- docs/P7_ARM_CUE_HISTORY_DIAGNOSTIC.md

Both the diagnostic checkout and the separate _arm_source checkout are genuinely at the same new diagnostic HEAD and tree. The wrapper imports the actual current support bytes from _arm_source. It independently reads a bounded archive of immutable old0f83 Git bytes for the historical build/source checks. No HEAD, GITHUB_SHA, old build receipt or source snapshot is fabricated.

The two existing-file revisions are fixed before execution:

| Current support file | Bytes | SHA256 |
| --- | ---: | --- |
| tests/P7ShellEnvironment.py | 54,484 | d7d9b5a9192798c594a333f471f6cc90f45925a4a9409c5a305b05b42155b123 |
| tests/P7ShellEnvironmentPreflight.py | 23,723 | 3ded480d5a04ae600c3ddde97d36c567cfc03ee23b7275b881ec46b543802323 |

The source binder requires precisely these before/after identities, every other old file unchanged, exactly the five additions, and byte equality between both actual current checkouts. Product sources, existing ordinary orchestration, caret ownership and the P44 capture/action helpers remain unchanged.

The run_phases function remains copied literally from the unchanged ordinary helper. Resolving this module's __file__ selects the diagnostic child entrypoint while preserving the original arguments, phase order, held runner handle, wait, drain and restoration paths. The child receives the current support checkout through JPEGSNOOP_ARM_CUE_SUPPORT_ROOT. All current support and diagnostic files are checked against actual Git blobs before the route and again afterward; old0f83 source is a separate retained-product binding. The direct parent is read from raw git cat-file output so a shallow checkout cannot hide it.

The diagnostic products are not rebuilt. Four retained ARM64 PE images are copied from the one pinned original artifact and checked before use and after the route:

| Retained member | Bytes | SHA256 |
| --- | ---: | --- |
| build/original/product/JPEGsnoop.exe | 5,402,624 | 6d3494dc97fb68e76dc0ba616c8c98e2b01360ee94b7a1e993bbb233633d8c4a |
| build/native/JPEGsnoop.exe | 2,534,912 | 0693363ae098b44f40fdac02e50d3e5c99ae3b46625e93249f757fb96953c170 |
| build/NativeUiDesktopRunner.exe | 308,224 | f83e7ab6dee16363f0896234a92f21f4a91cc6a167667c563fd36472a33d0e21 |
| build/P44FileDropSource.exe | 224,768 | 65ce37bdf0caa7d703460f42de0e36dadf181b738e89ad2b5f9015212381cb58 |

The original application remains the retained a3b71686340c479512bf4e1a47ba5fc873fcc6d7 oracle with only its recorded 1.8.6.9 version declarations. The native application is the actual fifth ARM64 LTCG selection. Their full build.json, selection, original source manifest, version-only patch record and version-only source tar remain intact. The original tar is compared with the actual frozen Git source and the exact two permitted version changes. Native non-version resources and both version resources retain their existing checks. The four PE machine fields must be ARM64 (0xaa64).

Producer binding is fixed to run 49914406714, attempt 1, ordinary_ui job 153847960431, source 0f83 and original failed conclusion. Artifact 17058283315, final-ui-ARM64, is 665,599,684 bytes with SHA256 28342aa736428cfeccc7cfd18b7a84808a63b0de0f0f05937ac5ec5e5c8f2b3e. Its complete central inventory has 4,117 members and 6,718,201,561 declared expanded bytes. The new reader verifies the whole ZIP SHA256, safe complete central inventory, and full CRC/SHA256 for each selected metadata, source and PE stream. It does not claim that every unselected member's CRC was checked.

## Complete route and the explicit new input

The fixed route preserves these eight phases in order:

| Phase | Existing modes |
| --- | --- |
| startup-shell | first-run-decline; first-run-accept; shell-cold; shell-preparation; shell-control-a; shell-control-b |
| document-batch | document; batch-complete; batch-stop |
| dirty-new-open | edit-new; edit-open |
| dirty-close-save | edit-close; edit-save-as |
| direct-drop-admission | file-drop; failed-open |
| dirty-modeless-owner | edit-modeless-owner |
| active-drop-complete | batch-drop-complete |
| active-drop-stop | batch-drop-stop |

There are 18 modes and 36 mode-role observations. The two existing accepted-profile relaunches add two application starts: 38 planned starts altogether. No phase is removed, reordered or replayed after a failure.

In particular, the modeless-owner physical Ctrl+N/O operations remain before active-drop-complete. Within active-drop-complete, the original process completes its existing preparation, batch and physical drag before the native process starts. The native process's observed second preparation Open is before its own physical drag. This source order is a possible explanatory input to later analysis, not evidence that a specific earlier input caused the underlines.

Existing activation_attempts, foreground scenes and printed Foreground activation JSON remain retained. The old activation function may still use its recorded caption-click fallback. The new mandatory precondition is distinct from that adaptive fallback: exactly one existing P122RuntimeBaseline.caption_click call for each of original/native in edit-new, edit-open, edit-close, edit-save-as, batch-drop-complete and batch-drop-stop. It occurs before frame-before and both fixed Opens in every such preparation, including the earlier editing phases.

The precondition requires an already foreground, owned frame, an actual caption hit-test, the expected geometry, and matching focus/foreground/window context before and after. It records the actual click and cursor state, uses the unchanged helper, and restores the cursor. A failed click or cleanup fallback is retained as failure, not counted as a completed precondition. It adds no activation call, focus setter, retry or new wait. Its own time is inside the existing sixty-second preparation budget.

This is a changed input fixture throughout those six modes, not a literal replay of the former input history. It can test whether the declared shared input leads to matching observed cue states and strict surfaces under this route. It cannot isolate a unique old writer or prove that a production defect exists or is absent. The original target role's drag still precedes native preparation, so all existing history and receipts remain relevant. Modeless chords, physical drops and all twelve new precondition receipts are retained with their source report identities.

The output keeps the original basename _final_ui. Existing fixtures are regenerated by the unchanged source and checked by their original input hashes and validators. The producer upload deliberately omitted workspace input files, so they are not described as copied historical physical files. The actual absolute output path is recorded; a matching basename does not prove equality with a former runner's absolute path or host.

## Passive schedule and bounds

Each target preparation keeps its existing two fixed Open/Cancel cycles and four full capture states:

1. frame-before
2. open-1-initial
3. open-2-initial
4. frame-after

The passive reads still bracket each existing capture call, before and after. The capture itself, its three complete samples, readiness samples, paint settle, state assertions and sequence counter are unchanged. Each target role has eight packets; both have sixteen. The replay requires its actual completed mouse precondition to precede the first passive packet and independently validates all twelve roles through the shared mouse-receipt verifier.

A frame-state packet queries only the frame. An Open-state packet queries the frame, the actual owned Open dialog, its single visible Static control 1090 and its single visible Button control 1. Across the fixed two-role schedule this is 40 WM_QUERYUISTATE calls and 16 SPI_GETKEYBOARDCUES calls. Identity and bounded child-enumeration getters are also retained as attribution metadata; these counts refer specifically to the two cue APIs.

WM_QUERYUISTATE uses message 0x0129, zero WPARAM/LPARAM, and SendMessageTimeoutW with flags 2. Each timeout is derived from the remaining original preparation deadline. Transport success is separate from a valid zero message result. The raw result, known bits and any unknown bits are retained; no bit value selects a sample or waives an image difference. SPI_GETKEYBOARDCUES uses action 0x100a with zero flags and retains both the API success and the BOOL result, including a legitimate FALSE value.

Owned PID/thread/HWND identity is read before and after the calls. Dialog ownership, class, control ID, visibility and unique target selection are checked without consulting pixels. Child metadata is bounded at 128 entries. Errors are written into the sidecar and fail the diagnostic; no read is retried. Timestamp fields and raw HWNDs are Python integers/values from the actual producer; any later JavaScript presentation is not an independent low-bit proof of 64-bit FILETIME values.

The source-owned 60-second preparation deadline, 600-second desktop phase and 630-second outer wait remain unchanged. There is no new wait loop or extension. The existing ARM ordinary job cap is 100 minutes. The original fifth job took approximately 42 minutes including build/upload, but this is historical context, not a duration guarantee.

The existing correct CursorBlinkRate owner remains inside the existing full Shell owner for the whole cohort. Its setup, whole-phase getter assertions, actual held-handle drain, raw preference restoration and failure behavior are unchanged. The new passive code adds no preference setter.

## Outcomes and independent diagnostic replay

After all eight phases complete, the unchanged ordinary.ui.compare body runs once natively, before sealing. The historical build receipt remains old0f83, so the existing whole verify_build function cannot truthfully assert that it was produced by the new support HEAD. This diagnostic uses one explicit local callback adapter rather than changing that receipt or the shared ordinary verifier.

The adapter first executes the retained-input verifier: exact old0f83 build/support/source declarations, selected image, original source tar and version-only changes, all four PE identities, version and native resource checks. It then retains the complete ordinary verify_build suffix from its phase loop through return: backend, desktop, raw flags, settle interval, initial preparations, scenes, surfaces, full Shell verification and caret cohort verification. The Shell verifier receives the actual ordinary module as its API object. The suffix is literal except for that explicit API-object reference and local namespace aliases.

Only ui.verify_build is replaced around the one comparator call, and its previous callback is restored in finally even when the comparator throws. An unexpected callback at entry blocks comparison. This adapter exists only in the diagnostic wrapper; ordinary source and the comparator body are unchanged. Both old product source and current helper HEAD/tree/revisions are recorded under CURRENT_INPUT_RETAINED_PE_DIAGNOSTIC_ONLY. The actual result, exception and written comparison/Shell-verification receipts remain visible. No old failure is normalized, and a new diagnostic comparison PASS would not be a release pass.

Linux runs a separate diagnostic replay. It checks both actual current checkouts and their exact two-file differences from old0f83, producer/source/build bindings, all four retained PE identities, the complete uploaded seal, raw Shell and caret restoration, all actual phase drain proofs, all twelve mouse precondition receipts, complete target raw triples/PNGs/scenes/readiness, the target batch output validator and all sixteen passive packets. It reads the stored ordinary comparison outcome; it does not rerun the ordinary comparator or its persistent receipt writers and does not claim full ordinary qualification. The unchanged output validator may create and remove its temporary validation views; original retained files and their identities remain unchanged.

All target whole RGB differences remain exact. No crop, mask, tolerance or pixel exclusion is used. Cross-role controls and full RGB count/bounding box/coordinate-and-colour hash are reported descriptively. The retained comparator is responsible for its own strict image verdict; query values do not replace it. A partial route, API error or failed evidence check remains a diagnostic failure, with whatever raw sidecars and cleanup receipts actually exist.

## Evidence and output caps

The diagnostic evidence seal permits at most 12,000 regular files, 12 GiB total and 128 MiB per file. The original workspace, original source/object build directories and the single old producer ZIP are excluded from the upload. No current raw capture, mode report, phase log or owned cleanup receipt is intentionally excluded. Every uploaded file is inventoried and hashed; unknown paths, symlinks outside the output, duplicate names or cap violations fail.

Selected producer streams are separately capped at 64 MiB per file and 256 MiB altogether. The original producer ZIP remains identified by its exact size/SHA, is downloaded once, and is not uploaded again. Its signed download URL and request Authorization header are not emitted.

Completed stdout remains capped at 4 MiB, with 2 MiB per compact packet. It includes all available full passive sidecars, all twelve fixed mouse precondition slots and their actual reports/receipts (missing or failed slots are explicit), target activation/foreground context, prior input-history projections, each phase outcome, the caret owner and the retained ordinary comparison. It also contains the full second-Open RGB difference count and bounding box. At most 256 differing pixel tuples are printed; a larger list is explicitly marked omitted with its identity and complete raw input identities. Full reports and surfaces remain sealed. Exceeding a cap fails rather than silently truncating a packet.

The native independent diagnostic report is saved before upload. Linux saves its own report outside the sealed root before comparing facts with that native report, so a failure cannot discard the independent evidence. Both the retained old qualification failures and any new diagnostic failure remain visible.

## Portable prerequisite and commands

The shared Shell preflight is planned to run first: its existing 35 cases remain and 16 focused synthetic cases cover the fixed mouse fixture, for 51 total. The diagnostic preflight retains all 38 former controls and adds 14 focused controls (five accepted cases and nine expected rejections), for 52 total: thirteen accepted and thirty-nine rejected. These numbers are source-planned; no execution of this revision is claimed here.

The inherited controls check actual source roots and literal orchestration, route/count/PE/limits, zero-result transport semantics, ownership/thread/deadline/error rejection, unique targets and capture callback ordering/error retention. The new controls call the actual current-source validator to reject an old or arbitrary Shell helper, unrelated baseline change, unequal checkouts, missing or extra addition. They also reject an incomplete mouse plan or the obsolete no-new-input claim. A source check compares the entire real ordinary suffix with the adapter. Synthetic callbacks exercise the actual ordinary_comparison wrapper, saved source-split receipt, restoration on success and exception (including a changed callback), and rejection of an unapproved prior callback.

These controls do not construct a Win32 probe, execute a PE or claim runtime efficacy. After initial read-only Git/source imports, an audit hook blocks external processes and dynamic libraries for the diagnostic's pure checks. The new comparison callback is explicitly synthetic; it does not execute the actual ordinary comparator or its product-related verification path.

The workflow uses Python 3.13 and Pillow 11.3.0 in all jobs:

    python -B _arm_source/tests/P7ShellEnvironmentPreflight.py --out _arm_mouse_shell_preflight
    python -B tests/P7ArmCuePreflight.py --source-root _arm_source --report _arm_cue_preflight.json
    python -B tests/P7ArmCueDiagnostic.py --native --source-root _arm_source --out _final_ui
    python -B tests/P7ArmCueDiagnostic.py --verify _final_ui --source-root _arm_source --report _arm_cue_replay.json

The portable job precedes the ARM job. Both checkouts use actual github.sha in all jobs; the support checkout has the old Git history required for immutable source comparison. The Linux job runs after a completed native success or failure and retains its separate report/log. Native and Linux caps remain 100 and 40 minutes. Workflow stdout is uploaded separately from sealed _final_ui evidence. No compiler step, manual dispatch, adaptive extension or rerun is part of this plan.

This document records the preparation of this changed-input revision only. Its source review, root publication and actual collected results remain separate events. The fifth full run's failure and the earlier passive-only diagnostic's retained ordinary RGB failure remain unchanged. No runtime efficacy, complete ordinary qualification, release readiness or Stable admission is asserted for this prospective revision.
