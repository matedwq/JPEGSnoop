# ARM64 cue history diagnostic

Status: **prospective source draft, not run**. This is a separate diagnostic of retained ordinary executables. It cannot qualify a release, replace the fifth full run, or convert any historical failure into a pass.

## Question and evidence boundary

The fifth full run, 49914406714 at source 0f83ffd4680fe9a2d3a77abad282a4c228295698, retained an ARM64 full RGB difference in the second fixed Open of batch-drop-complete. The inspected pair had the same fifty controls; sixteen differing pixels represented visible accelerator underlines in the original and hidden underlines in the native image. This describes the observed pixels. It does not identify the message, caller, previous input event, or application behavior that produced them.

The completed x64 Shell boundary observation used a different, shorter input history. Its four roles returned the same passive cue states, and its current source RPC left the sampled surfaces unchanged. Those observations do not establish the ARM64 state after the actual preceding ordinary phases. This diagnostic therefore preserves that full ARM64 history. It does not recreate a convenient standalone Open pair.

Only the two batch-drop-complete preparations receive new passive queries. The observer reads the main frame and the existing Open dialog, filename label and Open button. It does not send WM_CHANGEUISTATE or WM_UPDATEUISTATE, navigate, generate a key or mouse event, establish a new common input precondition, retry a capture, or select a frame based on the returned cue bits.

## Two explicit sources

The diagnostic checkout is a direct five-file child of 0f83. All 877 existing tracked files remain byte-for-byte unchanged; the new tree has 882 files. The five additions are:

- tests/P7ArmCueDiagnostic.py
- tests/P7ArmCuePreflight.py
- tests/arm_cue_history/plan.json
- .github/workflows/arm-cue-history-diagnostic.yml
- docs/P7_ARM_CUE_HISTORY_DIAGNOSTIC.md

A second checkout, _arm_source, is genuinely at 0f83ffd4680fe9a2d3a77abad282a4c228295698, tree 24ecbe4562467533f2b4671c4c00a2a0949f6533. The wrapper imports the unchanged ordinary, Shell, caret, P44 and resource helpers from that checkout. Its real Git HEAD satisfies the existing build provenance assertion; neither HEAD nor any original assertion is substituted.

The new run_phases function is copied literally from that ordinary helper. Resolving this module's __file__ selects the separate diagnostic child entrypoint while preserving the original arguments, phase order, held runner handle, wait, drain and restoration paths. The child receives the source checkout through JPEGSNOOP_ARM_CUE_SUPPORT_ROOT. Its support files and diagnostic files are checked against their actual Git blobs before the route and again afterward. The direct parent is read from raw git cat-file output so a shallow controller checkout cannot hide it.

The diagnostic products are not rebuilt. Four retained ARM64 PE images are copied from the one pinned original artifact and checked before use and after the route:

| Retained member | Bytes | SHA256 |
| --- | ---: | --- |
| build/original/product/JPEGsnoop.exe | 5,402,624 | 6d3494dc97fb68e76dc0ba616c8c98e2b01360ee94b7a1e993bbb233633d8c4a |
| build/native/JPEGsnoop.exe | 2,534,912 | 0693363ae098b44f40fdac02e50d3e5c99ae3b46625e93249f757fb96953c170 |
| build/NativeUiDesktopRunner.exe | 308,224 | f83e7ab6dee16363f0896234a92f21f4a91cc6a167667c563fd36472a33d0e21 |
| build/P44FileDropSource.exe | 224,768 | 65ce37bdf0caa7d703460f42de0e36dadf181b738e89ad2b5f9015212381cb58 |

The original application remains the retained a3b71686340c479512bf4e1a47ba5fc873fcc6d7 oracle with only its recorded 1.8.6.9 version declarations. The native application is the actual fifth ARM64 LTCG selection. Their full build.json, selection, original source manifest, version-only patch record and version-only source tar remain intact. The original tar is compared with the actual frozen Git source and the exact two permitted version changes. Native non-version resources and both version resources retain their existing checks. The four PE machine fields must be ARM64 (0xaa64).

Producer binding is fixed to run 49914406714, attempt 1, ordinary_ui job 153847960431, source 0f83 and original failed conclusion. Artifact 17058283315, final-ui-ARM64, is 665,599,684 bytes with SHA256 28342aa736428cfeccc7cfd18b7a84808a63b0de0f0f05937ac5ec5e5c8f2b3e. Its complete central inventory has 4,117 members and 6,718,201,561 declared expanded bytes. The new reader verifies the whole ZIP SHA256, safe complete central inventory, and full CRC/SHA256 for each selected metadata, source and PE stream. It does not claim that every unselected member's CRC was checked.

## Full prior input history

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

Existing activation_attempts, foreground scene records and printed Foreground activation JSON lines are retained. The original activation function may use its already recorded caption click fallback. This diagnostic adds no activation call or input to equalize the roles. Relevant modeless chords and physical-drop records are projected into bounded stdout with their complete original report/log identities; omitted large control arrays remain in the original artifact.

The output keeps the original basename _final_ui. Existing fixtures are regenerated by the unchanged source and checked by their original input hashes and validators. The producer upload deliberately omitted workspace input files, so they are not described as copied historical physical files. The actual absolute output path is recorded; a matching basename does not prove equality with a former runner's absolute path or host.

## Passive schedule and bounds

Each target preparation keeps its existing two fixed Open/Cancel cycles and four full capture states:

1. frame-before
2. open-1-initial
3. open-2-initial
4. frame-after

The added reads bracket each existing capture call, before and after. The capture itself, its three complete samples, readiness samples, paint settle, state assertions and sequence counter are unchanged. Each role therefore has eight packets; both roles have sixteen.

A frame-state packet queries only the frame. An Open-state packet queries the frame, the actual owned Open dialog, its single visible Static control 1090 and its single visible Button control 1. Across the fixed two-role schedule this is 40 WM_QUERYUISTATE calls and 16 SPI_GETKEYBOARDCUES calls. Identity and bounded child-enumeration getters are also retained as attribution metadata; these counts refer specifically to the two cue APIs.

WM_QUERYUISTATE uses message 0x0129, zero WPARAM/LPARAM, and SendMessageTimeoutW with flags 2. Each timeout is derived from the remaining original preparation deadline. Transport success is separate from a valid zero message result. The raw result, known bits and any unknown bits are retained; no bit value selects a sample or waives an image difference. SPI_GETKEYBOARDCUES uses action 0x100a with zero flags and retains both the API success and the BOOL result, including a legitimate FALSE value.

Owned PID/thread/HWND identity is read before and after the calls. Dialog ownership, class, control ID, visibility and unique target selection are checked without consulting pixels. Child metadata is bounded at 128 entries. Errors are written into the sidecar and fail the diagnostic; no read is retried. Timestamp fields and raw HWNDs are Python integers/values from the actual producer; any later JavaScript presentation is not an independent low-bit proof of 64-bit FILETIME values.

The source-owned 60-second preparation deadline, 600-second desktop phase and 630-second outer wait remain unchanged. There is no new wait loop or extension. The existing ARM ordinary job cap is 100 minutes. The original fifth job took approximately 42 minutes including build/upload, but this is historical context, not a duration guarantee.

The existing correct CursorBlinkRate owner remains inside the existing full Shell owner for the whole cohort. Its setup, whole-phase getter assertions, actual held-handle drain, raw preference restoration and failure behavior are unchanged. The new passive code adds no preference setter.

## Outcomes and independent diagnostic replay

After all eight phases complete, the exact original ordinary comparator runs once natively, before sealing. Its actual PASS or FAIL, exception and written comparison/Shell-verification receipts are preserved. A normal collection can therefore report observed passive data while that original comparator still reports FAIL. The failure is not normalized or waived and never becomes a release pass.

Linux runs a separate diagnostic replay. It checks both real source checkouts, producer/source/build bindings, all four retained PE identities, the complete uploaded seal, raw Shell and caret restoration, all actual phase drain proofs, complete target raw triples/PNGs/scenes/readiness, the target batch output validator and all sixteen passive packets. It reads the stored ordinary comparison outcome. It does not rerun the full ordinary comparator or its file-writing verification functions and does not claim a complete ordinary qualification replay.

All target whole RGB differences remain exact. No crop, mask, tolerance or pixel exclusion is used. Cross-role controls and full RGB count/bounding box/coordinate-and-colour hash are reported descriptively. The retained comparator is responsible for its own strict image verdict; query values do not replace it. A partial route, API error or failed evidence check remains a diagnostic failure, with whatever raw sidecars and cleanup receipts actually exist.

## Evidence and output caps

The diagnostic evidence seal permits at most 12,000 regular files, 12 GiB total and 128 MiB per file. The original workspace, original source/object build directories and the single old producer ZIP are excluded from the upload. No current raw capture, mode report, phase log or owned cleanup receipt is intentionally excluded. Every uploaded file is inventoried and hashed; unknown paths, symlinks outside the output, duplicate names or cap violations fail.

Selected producer streams are separately capped at 64 MiB per file and 256 MiB altogether. The original producer ZIP remains identified by its exact size/SHA, is downloaded once, and is not uploaded again. Its signed download URL and request Authorization header are not emitted.

Completed stdout is capped at 4 MiB, with 2 MiB per compact packet. It includes all available full passive sidecars, target activation/foreground context, existing prior input-history projections, each phase outcome, the caret owner receipt and the retained ordinary comparison. It also contains the full second-Open RGB difference count and bounding box. At most 256 differing pixel tuples are printed; a larger list is explicitly identified as omitted with its identity and complete raw input identities. The full raw surfaces remain in the sealed evidence. Exceeding a cap fails rather than silently truncating a packet.

The native independent diagnostic report is saved before upload. Linux saves its own report outside the sealed root before comparing facts with that native report, so a failure cannot discard the independent evidence. Both the retained old qualification failures and any new diagnostic failure remain visible.

## Portable prerequisite and commands

A small portable preflight checks the exact two checkouts and literal orchestration, fixed route/count/PE/limit plan, zero-result transport semantics, ownership/thread/deadline/error rejection, unambiguous targets and the new capture callback's ordering and error propagation. The callback fixture is synthetic; it does not construct the Win32 probe or claim runtime behavior. The preflight blocks external processes and dynamic libraries during its pure checks after its initial source Git reads. It starts no product and calls no registry or GUI API.

The workflow uses Python 3.13 and Pillow 11.3.0 in all jobs:

    python -B tests/P7ArmCuePreflight.py --source-root _arm_source --report _arm_cue_preflight.json
    python -B tests/P7ArmCueDiagnostic.py --native --source-root _arm_source --out _final_ui
    python -B tests/P7ArmCueDiagnostic.py --verify _final_ui --source-root _arm_source --report _arm_cue_replay.json

The portable job precedes the ARM job. The Linux job runs after a completed native success or failure and retains its separate report/log. Workflow stdout is uploaded separately from the sealed _final_ui evidence. No compiler step, manual dispatch, adaptive extension or rerun is part of this plan.

This document records preparation only. Source approval, publication and actual collected results are separate events. No run result or release readiness is asserted here.
