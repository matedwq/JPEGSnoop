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

## Qualified nine-scenario product gate

[Run 49729247024](https://github.com/matedwq/JPEGSnoop/actions/runs/49729247024)
at `687bd06af999b028517a26f97db15bfe41cf7105` passed native x64, native ARM64,
and the independent Linux raw/source/output replay. Each architecture has
nine scenarios and 108 strict complete RGB/control pairs, with no gated
differences. Both hot original A/A and native B/B controls each compare
eight complete Shell states, including the complete HWND enumeration.
The preparatory Shell diagnostics remain retained and do not waive any
ordinary frame, output, profile, database or cleanup requirement.

The compact metadata archives were independently downloaded and checked
against their GitHub SHA-256 and ZIP CRCs:

| Architecture | Artifact | SHA-256 |
| --- | --- | --- |
| x64 | [16968565124](https://github.com/matedwq/JPEGSnoop/actions/runs/49729247024/artifacts/16968565124) | `3eea968d43b9dc005036c4f5afc2a78cde38baef408749e8479bd4af51108e3d` |
| ARM64 | [16967374324](https://github.com/matedwq/JPEGSnoop/actions/runs/49729247024/artifacts/16967374324) | `70e417fc7c04d3cb6e17e76f9429ad35d263ab1e8ea4c2a35f5df50b870a0d62` |

This result qualifies that published nine-scenario tree at actual DPI 96.
It does not qualify subsequent document-editing additions, pending frame
adoption, a differently linked PGO executable, or owner DPI checks.

## Added document editing and drop cohort — pending Windows qualification

`P44ProductEditing.py` adds seven real-product modes in four further owned
desktop phases. Each phase keeps the existing 600-second bound. The source
report is read-only; it becomes modified through the actual modeless Replace
dialog, which is closed before a document prompt is exercised. No observer
operation modifies document text, flags, filenames, focus or configuration.

| Mode | Required actual routes |
| --- | --- |
| `edit-new` | Replace; New Cancel preserves the report; Yes shows the original source-overwrite warning; No clears the frontend document. |
| `edit-open` | Filename Cancel; selecting the already-open dirty file; new-file save Cancel, No and protected-source Yes. |
| `edit-close` | Close Cancel preserves the live dirty document; Close Yes warns without changing the source, then exits normally. |
| `edit-save-as` | New retains the core preview; DQT creates an unbound report; actual Replace; inherited Save As Cancel and accepted RTF save; New clears the frontend. |
| `file-drop` | Dirty-document drop bypasses SaveModified; same-file drop reprocesses; a two-file drop opens the first; the real File popup exposes resulting MRU order. |
| `failed-open` | One owned shortcut opens its JPEG target through the real MRU route. Previously opened owned files then become missing or sharing-denied; actual MRU Cancel preserves the entry, and failure preserves the prior report/modified flag and protected source mirror. |
| `edit-modeless-owner` | A real Find window remains active while physical Ctrl+N/Ctrl+O are delivered; actual modal ownership, disabled/enabled owners, focus restoration and Cancel retention are recorded. |

Every static sample includes the actual RichEdit `EM_GETMODIFY` result in
its before/after control contract. All source bytes, complete RGB samples,
exact exception text, resulting MRU rows and saved RTF bytes are retained
and replayed. Temporary admission fixtures belong exclusively to the test,
are byte-checked on restoration, and are removed before the next product.

The shortcut is created once before the paired applications, using documented
[IShellLinkW and IPersistFile](https://learn.microsoft.com/en-us/windows/win32/shell/links)
in the external controller. Its absolute target, HRESULTs, complete `.lnk`
bytes, target bytes and modification times are retained. Only the disposable
initial profile receives that shortcut as `Recent File List\\File1`. After
opening A, the actual File popup selects the shortcut; the resulting report
must analyze the resolved target, and the next popup must retain the target,
A and the original shortcut in that order. The fixture stays byte-identical
between products. This one positive case remains inside `failed-open` and
does not change direct-drop semantics or add a mode/phase. Its runtime result
remains **PENDING** with the other new final-product cases.

`P44FileDropSource.cpp` is a separate ordinary Shell/OLE data source. It
constructs a flat Shell item array from the owned files, verifies the exact
CF_HDROP filenames and order, and begins `DoDragDrop` only upon an actual
mouse-button event in its own window. The controller physically moves the
pointer and releases it over the declared product log HWND. The source
permits only COPY and checks the destination PID/HWND before completing.
It records the HRESULT, effect, real button receipt and release point.
Windows documents CF_HDROP's delivery to non-OLE targets through
[WM_DROPFILES compatibility](https://learn.microsoft.com/en-us/windows/win32/shell/clipboard#cf_hdrop).
No remote allocation, injected target code or private document command is
used. The component does not change the read-only product observer.

The first six modes close Replace before document prompts. The additional
owner mode opens Find and leaves it active, then uses physical accelerator
input. If the original consumes a chord without opening a modal, that actual
reachability result is retained and must match the candidate; no private
command substitutes for it. When a modal opens, its real owner must be Find,
both Find and the top frame must be disabled, and Cancel must re-enable both
while preserving the report, modified flag and document. Focus is read
before any subsequent activation action.

Active-Batch drop is a separate addition and is not implied by the normal
drop cases. The seven new modes remain **PENDING**. They are scheduled through
the external complete-desktop backend on the exact admitted final executable
and its declared original oracle, together with the adopted Application and
MainFrame. The historical published P44 observer result is retained; these
new routes do not require another observer-modified candidate build.

## Separate active-Batch drop cohort — pending Windows qualification

`P44ProductBatchDrop.py` adds `batch-drop-complete` and `batch-drop-stop`,
each in its own fixed 600-second owned-desktop phase. Both use the already
hash-pinned 512-file two-JPEG corpus and one real worker. A completed input
counter must be observed before the physical drop, and the worker must
still be active after the actual dropped-document report is present.

The loaded A is 64×48; dropped B is the independently hash-pinned 1024×768
JPEG. Its pixels and dimensions differ, so the later complete-frame checks
also distinguish an updated preview from a stale A preview. B lives in an
owned immutable browse directory outside the Batch inputs and outputs.
Its bytes and modification time remain unchanged between paired products.

The live captures retain complete pixels and before/after state. Their
scheduling-dependent progress text is validated against real outputs. The
ordinary New, Open, MRU and signature-DB command routes must retain B while
Batch is active. This tests the original command-dispatch guard; it does not
assume that the original update handlers disable every visible menu item.

Completion requires all 512 input reports and 2,048 exact JPEG exports.
Stop requires an observed positive counter below 512, the original Stop
notice, worker join, and exactly one report plus four byte-identical JPEGs
per actually completed input. Both require the exact summary, saved
pre-Batch window title, final status, unchanged source corpus and unchanged
signature database. Complete live logs and static dialogs remain retained.

After join, the normal Reprocess route must analyze B, and the normal log
Save dialog must retain its frontend filename. An exclusive handle then
temporarily denies access to the owned B without changing or replacing it.
The normal Reprocess route must display the exact interactive AnalyzeOpen
sharing error; this observes restoration of `bInteractive` and the retained
core path. After releasing that handle, normal Reprocess must restore the
complete B report and preview.

Every actual output filename, byte count and SHA-256 remains in an explicit
inventory. Identical full payloads are stored once in content-addressed
blobs. Independent replay reconstructs every filename using hard links,
then repeats the complete report/export accounting and exact byte checks.
A preflight using actual output bytes from the qualified run round-tripped
all filenames and rejected omission of one duplicate JPEG filename.
This storage arrangement preserves multiplicity and every distinct byte;
it does not change the product output or waive an unexpected output file.

These two modes additionally require the separately reviewed direct-drop
Batch guard correction. They remain **PENDING** until both native Windows
lanes and independent replay pass on the combined adopted product tree.

## Actual caret environment evidence

Historical P44 records included the requested `0xffffffff` caret interval
without reading the applied value back. Their exact pixel comparisons remain
actual observations, but those records alone do not establish that Windows
applied an infinite interval or establish a cause for any caret variation.

The updated controller records the requested value, setter result, immediate
`GetCaretBlinkTime` readback, end-of-phase readback and restored value. The
phase request must actually be applied and the prior value must restore
exactly. The independent matrix found that application/RichEdit startup can
reset the interval after that initial setter. A per-launch environment hook
therefore runs after the real License or frame is ready, and again on the
accepted-profile relaunch. The external backend establishes the selected
cadence there and records factual readback for each capture. The phase-end
getter remains actual evidence, not an assumed constant. The requested
constant is unchanged; no interval is substituted silently. New cases use
the external whole-desktop backend with its own declared capture format and
completion evidence.
