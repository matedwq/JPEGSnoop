# P4.4 actual product GUI qualification

Status: **TESTING**, not a Stable qualification. Hosted execution uses actual
96 DPI on native x64 and ARM64. The owner's 125%, 150% and 200% checks remain
**PENDING_OWNER**.

## Observation and comparison

The gate builds the frozen original application at
`a3b71686340c479512bf4e1a47ba5fc873fcc6d7` and the integrated native application.
It adds only the declared read-only observer to private source snapshots,
proves that removing the additions restores the tracked source bytes, and
retains the source archives, binaries, admission results and complete raw
captures. Separate CI admits the unmodified production executable.

Both real applications run on a disposable active desktop, with an owned
process job, an exclusive disposable profile and database, and immutable
input files. Each desktop controller keeps the existing 600-second limit.
Normal completion requires zero remaining owned descendants, restoration of
the input desktop, profile and caret environment, and unchanged input bytes.

Every static state has three equal complete RGB captures and equal complete
control observations before and after capture. Comparison includes HWND
enumeration order, hierarchy, focus, tab order, text, fonts, styles, geometry,
menus and actual DPI. Only the declared replaced framework owner class names
are mapped to their native counterparts. No pixel masks or tolerance apply.

The actual document routes cover Open, report/JPEG/TIFF saves, the original
JPEG-options Cancel then filename Cancel behavior, New after a loaded file,
offset and forward/reverse search, configuration persistence/cancel, MCU
lookup, detailed decode cancel, overlay reads and committed identity overlay,
DQT search, and an offline user-database add/reprocess/remove/cancel/store
cycle. First-run decline, accept and a second real accepted-profile process
are separate scenarios. Batch normal completion and active Stop use actual
dialogs, worker execution and output files.

## Historical expanded run and observed corrections

[Run 49724163872](https://github.com/matedwq/JPEGSnoop/actions/runs/49724163872)
at `507c35ff350bd29a8058f43032b7a2b839b65f79` remains **FAIL**. It retained
113 static states per application and architecture, including all 66 document
states. All document states, profiles and saved outputs matched exactly on
both architectures. Normal Batch completion also completed in both products.
The complete gate did not pass because the Stop observer made an incorrect
assumption, and the independent x64 Shell A/A control was not yet stable.

The artifacts are [x64 16966430169](https://github.com/matedwq/JPEGSnoop/actions/runs/49724163872/artifacts/16966430169)
and [ARM64 16966331283](https://github.com/matedwq/JPEGSnoop/actions/runs/49724163872/artifacts/16966331283).
Their ZIP SHA-256 values are respectively
`fb5d33398a7f5f28ea591de6f517fb033c32b13333edcd8a2bb87d5074f42b80`
and `5a01cb38b85bdb3cae8654f31a890a989b902a4284cdd715659423ede41256c4`.

### Coalesced Batch progress

The frozen original `PostBatchThrottled` emits completion notices at 150 ms
intervals, with forced final and last-remaining notices. A GUI progress line
is therefore an observed completed counter, not a per-file accounting entry.
Queued delivery can also lag the worker. The old observer incorrectly
required the displayed counter sequence to start at one and contain every
integer; all four products failed that same assertion.

The retained failure cleanup completed safely. Independent raw output checks
found:

| Architecture | Product | Observed counter | Joined final count | Exact JPEG exports | Nonempty reports |
| --- | --- | ---: | ---: | ---: | ---: |
| x64 | Original | 12 | 17 | 68 | 17 |
| x64 | Native | 14 | 19 | 76 | 19 |
| ARM64 | Original | 9 | 11 | 44 | 11 |
| ARM64 | Native | 15 | 20 | 80 | 20 |

The corrected single-worker observer requires strictly increasing unique
displayed counters and exact percentages, then checks the joined final
summary against every real report and export. Each immutable valid input has
two JPEG occurrences, so each completed input must yield exactly four
byte-identical JPEG exports and one nonempty report. Every displayed path
must be an owned fixture input with completed outputs. The last displayed
counter must not exceed the actual final completed count. Stop must occur
strictly before all 512 inputs finish; no interval or timeout was increased.

### Fixed Shell preparation and independent hot controls

In the same x64 run, eight `shell-control-a` surfaces differed only in 18–32
icon pixels, while all their control metadata and HWND order were identical.
The same original executable changed its pixels across repeated processes:

| Product / original scenario | `control-load-initial` full raw SHA-256 |
| --- | --- |
| Original `shell-cold` | `7773e08f28d757d9823f87c77ccb1c0e02184b8e735151d00cf9edbb6ba60e78` |
| Original `shell-control-a` | `7773e08f28d757d9823f87c77ccb1c0e02184b8e735151d00cf9edbb6ba60e78` |
| Original `shell-control-b` | `7247faaf1c1700bf8610189690a7f50ae1e64969e39ac55f04140ac47c3f477c` |
| Native, each of the three scenarios | `7247faaf1c1700bf8610189690a7f50ae1e64969e39ac55f04140ac47c3f477c` |

This original A/A result demonstrates an environmental Shell presentation
change, without establishing a product mismatch. ARM64's two hot controls
were already exactly equal. The first cold Shell also showed asynchronous
hidden-child creation order; later hot order was exact in both products.

The revised fixed protocol retains exactly two preparatory original/native
pairs (`shell-cold`, `shell-preparation`), followed by exactly two hot pairs
(`shell-control-a`, `shell-control-b`). There is no retry-until-equal loop.
Both hot original A/A and native B/B must match complete RGB and complete
HWND metadata, followed by exact original/native comparisons. No semantic
tree reordering is used in the gate.

Only actual common-Shell snapshots in the two declared preparatory pairs are
diagnostic. Their full raw evidence and before/after stability still remain
mandatory. All ordinary application frames, exit behavior, inputs, outputs,
profiles, database results and cleanup gate in every preparatory scenario.
The subsequent document, save and Batch common dialogs also gate exactly.

The prior startup/Shell phase took about two minutes in the retained run; the
additional fixed pair adds about 38 seconds at the observed rate. The same
600-second phase bound is retained. The revised protocol and complete active
Stop transitions require a new Windows run and independent artifact replay
before P4.4 can be marked PASS.

## Subsequent fixed-protocol run

[Run 49727135856](https://github.com/matedwq/JPEGSnoop/actions/runs/49727135856)
at `0cc07eb23ea38dc21336e668036206568d22f065` passed the complete native x64
gate: nine scenarios and 108 strict complete static RGB/control pairs, with
both hot Shell A/A controls exact and the actual active Stop route completed.
The 733,299,155-byte x64 artifact remains retained on GitHub. The connector
returned an unspecified download error, so a separate local unpacking is not
claimed for that artifact.

The same run's ARM64 lane stopped after a common-file-dialog Cancel during
the second preparatory pair. The controller had waited for the dialog to
become invisible, then issued another command before Windows had re-enabled
its owner. Subsequent hot pairs still completed; profile and desktop cleanup
passed. The observation gate and the whole workflow remain **FAIL**, and the
independent replay job was skipped.

The corrected Cancel barrier requires both disappearance of that dialog and
the frame becoming enabled within the existing bound. Accepting a filename
retains the distinct valid path to a subsequent modal, such as TIFF format
selection. A disappearing HWND during failure enumeration is recorded as a
secondary diagnostic error without replacing the primary failure.

Future runs additionally retain a compact metadata/PNG/log artifact so the
observations remain inspectable when an artifact service cannot materialize
the larger complete archive. The full raw archive and the independent replay
inputs remain unchanged and mandatory.
