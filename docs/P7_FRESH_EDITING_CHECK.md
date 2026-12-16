# Fresh ordinary editing check

## Purpose

The fixed first-final EXEs used by scoped runs 49765182720 and 49771138078
contain the now-localized terminal-paragraph RTF difference. They cannot
demonstrate a production correction. The new scoped check builds the actual
ordinary native GUI from its own exact source commit with the existing Release
LTCG configuration and `JPEGSNOOP_PGO_MODE=OFF`. It does not inject an observer,
replace a selected final EXE, collect a PGO profile or qualify a release.

The production correction restores the original Rich Edit append selection
range in `MainFrame.cpp`; see [the retained RTF diagnosis](P7_RTF_LOG_PARAGRAPH.md).
Component qualification and ordinary saved-file equality remain distinct
requirements. P4.3 run 49778248416 remains FAIL, including its original-repeat
and held-toolbar pixel differences. Raw analysis retained those XOR-outline
differences. The subsequent fixed pre-button-down protocol in
[run 49782747792](https://github.com/matedwq/JPEGSnoop/actions/runs/49782747792)
passed both architectures and Linux replay: 49 states and 70 complete pairs
per comparison, including twelve new pre-button-down controls. That component
result does not substitute for the fresh ordinary saved-file checks here.

## Fixed scope

Exactly three existing ordinary UI phases run, in this order:

1. `startup-shell`: the six original license and Shell preparation/control modes.
2. `dirty-new-open`: the existing `edit-new` and `edit-open` modes.
3. `dirty-close-save`: the existing `edit-close` and `edit-save-as` modes.

This retains all ten modes, 100 strict full-desktop/control state pairs,
the existing 16 diagnostic Shell preparation pairs, and all question-HWND
lifetime and exact saved-file checks. The fixed Shell fixture work adds
separate preparation evidence; it does not reclassify existing editing states.
There is no new mask, image crop, pixel tolerance or RTF normalization.
The underlying full entry point retains all eighteen modes and eight phases.

The ordinary original oracle remains the frozen commit
`a3b71686340c479512bf4e1a47ba5fc873fcc6d7` with only the audited version
declarations aligned to 1.8.6.9. Both observed programs are ordinary EXEs.

## Provenance and outcome

The wrapper retains hashes of all tracked production/build/resource inputs,
the fresh build and restore logs, binary architecture/resource/import admission,
the exact EXE and fresh desktop runner, and the ordinary original-source archive.
The independent Linux replay verifies those identities and every unchanged
ordinary UI comparison for the declared subset.

`scoped-selection.json` uses `SCOPED_FRESH_PRODUCT_NOT_FINAL`, never the final
selector's status. `scoped-result.json` and `scoped-replay.json` use
`SCOPED_FRESH_ORDINARY_PRODUCT_CHECK` with `release_ready=false` and
`final_qualification=false`. A successful scoped run cannot satisfy
`P7FinalCandidate.chosen()` or the eighteen-mode final UI gate.

The exact `P7_Fresh_Editing_Check` branch is excluded from the unrelated
ownership and R5 push triggers. Their primary branches and the mandatory
same-source final module workflow are unchanged. The final source manifest,
fresh profile experiment, full functional matrix, full UI and owner DPI gates
remain necessary before publication.

No fresh Windows execution result is claimed by this preparation document.
