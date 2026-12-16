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

## First fresh execution: retained controller failure

[Run 49785302837](https://github.com/matedwq/JPEGSnoop/actions/runs/49785302837)
executed commit `4ac4a73c7b4f850c8a2bd88f02e4ccb740a1e782` on both Windows
architectures. Both jobs remain **FAIL**; the dependent Linux replay was skipped.
The source tree is `b5d6b631085a6f72c613338712d589c867e22b6a`.

Both fresh ordinary products passed build admission. Their exact identities are:

| Architecture | Bytes | SHA256 |
|---|---:|---|
| x64 | 2,446,848 | `47382891bc83fac57406d552598a5ae4c31c14b1d0f3ff523b87576e66ce7925` |
| ARM64 | 2,532,864 | `e98d0a43cd2b59137afc85de44042b5ab25aa071162d91e322cb97e967ec61c2` |

The startup phase returned zero on both architectures. In `dirty-new-open`,
each of its four roles (`original/edit-new`, `native/edit-new`,
`original/edit-open`, `native/edit-open`) completed the fixed two Open/Cancel
preparation and retained its four preparation states. All four then failed at
the first main `frame-at-test-viewport` capture with the same exception:

```text
ctypes.ArgumentError: argument 2: TypeError: expected LP_GuiThreadInfo instance instead of pointer to GuiThreadInfo
```

Each main editing report has zero states. The error occurred before the actual
editing commands, not in an RGB comparison. `dirty-close-save` did not execute.
**The ordinary saved RTF correction was NOT_RUN in this execution**, and none
of the planned 100 strict pairs is promoted by this failure diagnosis.

The role cleanup records prove that each of these four application processes
per architecture exited. Both desktop runners retained zero remaining owned
processes, restored the original input desktop and reported zero cleanup errors.
The outer Shell owner retained `host_restored=true`. Failed reports and their
original status are unchanged.

| Complete retained artifact | ID | Bytes | SHA256 |
|---|---:|---:|---|
| x64 | 16994640743 | 40,209,614 | `ab527a8a08ec001f5bfa0e2e480a3575f076f1be1637cf825492a01ebef725fb` |
| ARM64 | 16993309891 | 45,224,758 | `823a8e45cd06041c0e4ac0e8d0b6340add0cae1178b3282c46c7538ddb9287d3` |

Both API sizes/digests and all 769 ZIP members per architecture passed CRC
verification. The complete ZIPs and selectively extracted phase/role reports
are retained under
`/workspace/scratch/56959bc25e5a/fresh-editing-evidence/49785302837/`.
The decisive records are `ui/observe-dirty-new-open.log`, the four
`ui/shell-environment/roles/*/*/role.json` files and their linked preparation
reports. This bounded diagnosis does not claim an independent replay of every
startup image or the unexecuted final UI gate.

## Scoped ctypes binding correction

`ExternalProbe.__init__` creates a local `GuiThreadInfo` class for each probe.
`PreparationProbe` constructs a second probe in the same controller. The old
`P122RuntimeBaseline.api()` binding used the cached `g.U.GetGUIThreadInfo`
function object, so the second probe replaced its `argtypes` with a pointer to
the second class. The first probe still owned the first class. Python rejected
that pointer before making a Win32 call, exactly matching all eight retained
tracebacks across the two architectures.

The correction retains a separate `ctypes.WinDLL('user32',
use_last_error=True)` wrapper on each probe and binds only `GetGUIThreadInfo`
through it. It keeps the exact typed `POINTER(GuiThreadInfo)`, structure fields,
query, captures, scenes and comparisons. Other APIs still use the existing
shared wrapper. There is no untyped pointer, cast, retry or product change.

A focused local regression executes the actual old/new binding AST nodes and
the unchanged `api()` helper against real Linux ctypes library wrappers. A
bounded `clock_gettime` call substitutes only for the unavailable Win32 call.
It reproduces the old first-probe type rejection after a second probe; with the
new binding, both probes call the same native address and the first remains
callable after the second is constructed. Passing the other probe's structure
still fails, and the shared function binding remains unchanged. This verifies
Python binding isolation, not Windows structure layout, UI or product behavior.

The local result is `PASS_CTYPES_BINDING_ISOLATION_ONLY`, with
`windows_executed=false`, `product_executed=false` and `ui_qualified=false`.
Its report is `ctypes-binding-regression.json` in the same evidence directory,
SHA256 `ac61475d80f59ae61edba7b48603238de5cba90a6b2d9a58de87ebd5e10c34ac`.
The changed controller still requires its authorized fresh Windows execution
and unchanged full scoped comparison; no new Windows or CI result is claimed
by this correction.
