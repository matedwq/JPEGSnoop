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


## Corrected fresh result: 49789225678

[Run 49789225678](https://github.com/matedwq/JPEGSnoop/actions/runs/49789225678)
used exact source `3509f013cc76a6f1a9396aacf2e09a8e91f0748f` and reached every
live phase on both architectures. The ctypes binding rejection did not recur.
The original overall result remains **FAIL**: ARM64 passed, x64 failed strict
full-RGB equality in the second fixed Open preparation for `edit-save-as`.
The workflow's dependent Linux job was skipped.

The separate Linux replay checked out that exact remote HEAD. ARM64's unchanged
full helper returned PASS for all ten scoped modes and 100 strict pairs, all
1,176 retained raw records, eight Shell roles, 16 fixed Open/Cancel cycles and
four strict second-Open pairs. Source, frozen version-only oracle, ordinary
EXE admission and cleanup checks passed. The retained Windows JSON is restored
byte-for-byte from the ZIP; separately retained Linux comparison/control JSON
differs only in CRLF/LF serialization and has identical parsed values.

On x64, an independent descriptive audit retained the failed verdict and read
all 1,176 raw records. All 100 complete control contracts match; 93 of the 100
main full-RGB pairs are exact. Seven `edit-save-as` Shell states differ: five
by 32 pixels and two DQT-source states by 18 pixels. Each channel difference is
at most one. The second fixed Open preparation has the same 32-pixel pattern;
both surrounding application-frame pairs are exact. All eight editing role
semantic/output checks pass. No guard was replaced or disabled to obtain this
separate descriptive audit.

The saved RTF is now literally identical between original and native on both
architectures: 1,984 bytes, SHA256
`0a2542e81775ab299f64ce6c0bce91c1a1096dbb0e0ad49b426e9bf926c2b35e`.
The terminal empty-paragraph color command is retained. This establishes the
ordinary-product effect of the production paragraph correction; it does not
turn the x64 RGB failure into a PASS.

### Reproduced original-self icon variation

The x64 differences are in the address-folder and generic JPG icons of the
system file dialog. Current frozen-original `shell-control-a` and `shell-cold`
Open records differ by exactly the same 32 pixel coordinates and before/after
RGB tuples as the failing original/native preparation. Their complete control
contracts match, and all three raw samples of each record are stable. Root
independently reconstructed both difference sets from the complete ZIP raw
records and confirmed exact tuple equality.

The older failed scoped run 49771138078 contains that same 32-coordinate/color
pattern in the reverse direction: original bright/native dark, versus current
original dark/native bright. This is evidence of a rendering variation already
present in the original application, not a justified constant native color
correction. The internal Shell/renderer cause has not been established.

The four current native editing roles have byte-equal recorded starting
ComDlg32/Bags/BagMRU packets and application/data snapshots. The dark
`edit-close` and bright `edit-save-as` cases share one phase and desktop, exact
Open control states, 96 DPI and the same focus/caret conditions. Their first
and second Opens and their readiness/primary triples are already stable.
These observations do not justify an additional wait, retry, redraw, registry
change, pixel-based sample selection, tolerance or mask. The strict x64 result
remains open; no older failure is waived or relabelled.

Complete ZIPs, original reports, independently replayed records and whole PNGs
are retained under
`/workspace/scratch/56959bc25e5a/fresh-editing-evidence/49789225678/`.

| Independent record | SHA256 |
|---|---|
| `ARM64/native-frame-independent-replay.json` | `cd46dfe225991d4d14be1d2ebc041233b40e5c867deb3e917a081d65a29cde4a` |
| `x64/independent-source-and-shell-audit.json` | `c1df5458686086999c832ca693d7fb2d0b05891a48d9703a6d2eae778bb20803` |
| `x64/descriptive-main-pairs-audit.json` | `1879891652eca20c49e9506d6b28608f784c28f474bf83fb64094fd2185b57e2` |
| `x64/current-original-self-icon-proof.json` | `c060190ee788bc14e11b2e81d96b4191b4ca02679ca5577aeb124135b1d9c20c` |
| `x64/observable-shell-preconditions.json` | `f3423e7cd14f312663e96ec0a9301cdf5f58f53575f0da86b71d56a54cfbf19e` |
| `x64/historical-icon-template-comparison.json` | `ce59836005702ce148839f03a279d3bf58e07317e0b0bd658b765ebb4b190ab0` |

The fresh ordinary native EXEs were 2,446,848 bytes on x64 (SHA256
`ae8c93071ad14406aab4241d88eac71c4c5fa5c39f190891b6e5fd2db445fb1b`)
and 2,532,864 bytes on ARM64 (SHA256
`b05329933c998cd2bc595e244ac011a85c09cefe6d960e03e9486f5883991f13`).
These scoped products remain distinct from the eventual P6-selected final
candidate and full 18-mode P7 qualification.
