# Scoped ordinary UI controller check

This check uses the exact selected 1.8.6.9 products from
[first-final run 49750524877](https://github.com/matedwq/JPEGSnoop/actions/runs/49750524877),
source commit `00829f544efcfe0f548caa05d953dc423b5b84b8`. Their selection JSON
and EXE bytes remain unchanged. The new Python controller has its own commit;
it does not replace `selection.commit`. The original is the frozen
`a3b71686340c479512bf4e1a47ba5fc873fcc6d7` MFC application rebuilt with only
the declared version changes to 1.8.6.9. Neither application contains an
observer. Source archives, exact product identities and pinned selected and
desktop-runner ZIP identities remain in `scoped-provenance.json`.

Only `dirty-new-open` and `dirty-close-save` run, once each on an owned desktop
with the existing 600-second bound. These contain four existing modes. Their
verdict is `SCOPED_CONTROLLER_CHECK`, with `release_ready: false` and
`final_qualification: false`. The final same-commit checks and complete
18-mode UI requirement remain unchanged.

## Retained failure and observed controller correction

[Run 49765182720](https://github.com/matedwq/JPEGSnoop/actions/runs/49765182720),
controller `88cb18c26aa507fc2588c067c9796d17d93f6705`, failed both native
Windows lanes. Linux replay was skipped. It remains failed evidence.

| Existing mode | Captured states per application, each architecture | Observation |
| --- | ---: | --- |
| `edit-new` | 18 | Both applications completed; four common-Shell snapshots differ below |
| `edit-open` | 26 | Both completed; full controls, RGB and application results match |
| `edit-close` | 10 | Both completed; full controls, RGB and application results match |
| `edit-save-as` | 15 | Both stopped at the same filename-selector timeout; these partial captures match |

All ten save questions per application have actual `IsWindow == false`
dismissal readbacks. All three retained captures of each question bind to that
same HWND. The previous disappearing-Static error 1400 did not recur.

The new failure is `timeout: Save As filename edit` in both original and
native, on both architectures. Its exact snapshot is
`{original,native}/edit-save-as/report.json`, state
`save-as-rtf-output-initial`. The dialog title is `Save As`; its unique visible,
enabled filename Edit has ID 1001 under ComboBox ID 0. Its text is `Untitled`.
The address Edit has ID 41477 and is hidden. The existing selector admitted
this exact hierarchy for three other save-dialog titles but omitted `Save As`.
The correction adds only that title. Class, control ID, visibility, enabled
state, parent class/ID, root owner, uniqueness and the later process-ownership
check remain unchanged, as do all timeouts and capture/comparison rules.
Successful RTF saving after this point is still unobserved in this run.

## Full retained-byte inspection

The retained audit read the ZIP payloads directly without changing their
reports. ZIP sizes, SHA-256 and every member CRC were verified. On each
architecture, all 414 primary raw files form 138 exact internal triples;
their metadata, hashes, complete RGB, PNG and caret/scene records agree.
The 20 question/HWND bindings per architecture also verify. This inspection
is diagnostic evidence, not a successful replay of the failed run.

Four `edit-new` file-dialog snapshots differ: the initial and filename states
of `editing-loaded-a-filename` and `new-no-loaded-a-filename`. They retain a
different creation order for the Shell Preview and Namespace Tree subtrees.
Each has 32 changed RGB pixels on x64 and 18 on ARM64. The remaining 14
`edit-new` states and application results match. This pattern is consistent
with the earlier cold-Shell observations, but this scoped run contains no
same-input A/A control proving its cause. No comparison exemption, child
reordering, pixel mask or tolerance has been introduced.

| Architecture | Full artifact | ZIP bytes | ZIP SHA-256 |
| --- | --- | ---: | --- |
| x64 | [16983054364](https://github.com/matedwq/JPEGSnoop/actions/runs/49765182720/artifacts/16983054364) | 40371327 | `cfc1bd444d68f48f5debe81fb2da4d5fd8610e1d69cabac8dae8e1f019da2a19` |
| ARM64 | [16982459328](https://github.com/matedwq/JPEGSnoop/actions/runs/49765182720/artifacts/16982459328) | 48845418 | `91bc35a5acc41d9c94a46ac3d803fb86ca4dfd4fc7dd45e6a8eed5dc5dbb09c1` |

Summary artifacts are 16982784748 (x64) and 16982603963 (ARM64). Full P7,
Stable and owner DPI qualification remain pending their respective gates.

## Second retained failure: shared Shell state was not isolated

The corrected scoped run
[49771138078](https://github.com/matedwq/JPEGSnoop/actions/runs/49771138078),
controller `59c954b6c195a5d5209998b5ff8e32a4f9bcd222`, included the existing
`startup-shell` phase before the four editing modes. Both Windows lanes
completed all observations and then failed exact A/B comparison. Linux
replay was skipped. This is retained FAIL evidence, not final qualification.
Each architecture recorded 100 strict state pairs, 16 preparatory Shell
pairs, and 20 exact save-question/HWND dismissal bindings. The unchanged hot
original A/A and native B/B controls passed. The filename-selector fix worked;
the previous Save As timeout did not recur.

The first Open in `edit-save-as` displayed `workspace\inputs` for original,
but `workspace\outputs` for native after original had successfully saved
there. The former had 50 child HWNDs; the latter had 47, including the actual
absence of the three hidden address-edit descendants. ARM64 also displayed a
different scrollbar. Both processes were started with `cwd=inputs` and the
same JPEGsnoop profile; these conditions did not isolate CommonDialog state.
Microsoft documents that persisted dialog state is normally associated with
the [executable filename](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifiledialog-setclientguid).
Both observed executables are named `JPEGsnoop.exe`.

Two x64 `edit-close` Shell snapshots differ by exactly 32 pixels, with the
same coordinates and both RGB values as the first scoped run's cold/hot
variation. In the second run, the corresponding later original prefix itself
equals the native prefix byte for byte. Separately, ARM64's first native
Save As has its two thumbnails and labels 42 pixels lower; its second native
Save As is byte-identical to both original Save As observations. These facts
establish retained variation within a product; they do not waive the failed
editing comparisons or establish the mechanism of the thumbnail shift.

| Architecture | Full artifact | ZIP bytes | ZIP SHA-256 |
| --- | --- | ---: | --- |
| x64 | [16985968260](https://github.com/matedwq/JPEGSnoop/actions/runs/49771138078/artifacts/16985968260) | 57000446 | `a4bf9643e86d5ca684f610a30a77504ae2b49b3c0a368833a06bb0fffbc9908d` |
| ARM64 | [16985508324](https://github.com/matedwq/JPEGSnoop/actions/runs/49771138078/artifacts/16985508324) | 73240144 | `9fd9f8ea50ffaf50bb113c7e12f0938e0f0786eaf76bf49723eccf6bb3cea453` |

ZIP sizes, SHA-256 and every member CRC were verified. The retained guard
replay independently checked 570 complete raw scenes per architecture,
including 426 primary captures and 144 readiness captures. Product output
RTF bytes still differed and remain a separate failure. The old selected
executables cannot qualify a later production fix; its check requires a
genuinely fresh ordinary executable with explicit new provenance.

## Bounded fixture implementation — Windows validation pending

`P7ShellEnvironment.py` adds a controller-only fixture protocol. The outer
owner is `P7OrdinaryProductUi.run_phases()`, shared by the full ordinary gate
and an explicitly scoped fresh-product wrapper. The full gate still requires
18 modes in eight phases; the existing editing scenarios and comparators
are unchanged. The protocol applies process preparation to exactly
`edit-new`, `edit-open`, `edit-close` and `edit-save-as`.

The only writable registry subtree is native-64-bit
`HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\ComDlg32`.
Snapshots retain key existence, names, value types and raw bytes. They do not
claim to restore registry last-write times. Each complete snapshot is capped
at 512 keys, 8,192 values, depth 16 and 8 MiB including names; an individual
value is capped at 1 MiB. Malformed strings, malformed numeric values,
registry links, incomplete or changing snapshots and exceeded limits fail
before reconciliation. The two folder-view branches `Bags` and `BagMRU`
under `HKCU\Software\Classes\Local Settings\Software\Microsoft\Windows\Shell`
are captured read-only. Their storage coverage is not assumed to be a public
IFileDialog contract.

The outer owner saves the original host state before any observation phase.
After the existing hot controls pass full A/A, B/B and A/B checks, it saves a
canonical CommonDialog snapshot. Every editing-role process receives a
literal restoration and readback of that same canonical state. Restoration
reconciles values and removes only keys absent from the saved baseline; it
never deletes an originally existing root, edits ACLs, or recreates a lost
original key with new security inheritance. Actual operations and both raw
boundaries are retained. A changed pre-write snapshot or unequal readback is
fatal. There is no restore-until-equal loop.

Inside each actual editing process, two fixed ordinary Open/Cancel cycles
precede the unchanged editing captures. The first dialog must already show
the exact input folder; no navigation, renamed executable, SetClientGuid,
ClearClientData or product SetFolder change supplies the expected result.
The separate preparation report retains both full three-sample dialog
observations and surrounding application frames. Its second Open and both
surrounding frames require exact A/B controls and complete RGB; the before
and after frame, JPEGsnoop profile, input/database bytes and outputs must be
unchanged within each role. The first additional setup observation remains
explicit preparation evidence. No existing editing state is moved into that
category. The eight role reports bind 16 fixed cycles to actual PID/creation
identities, destroyed dialog HWNDs and the existing caret/desktop evidence.

The preparation has a separate 60-second bound. The original 600-second
owned-desktop phase bound and all existing capture rules remain unchanged.
`NativeUiDesktopRunner` now retains an actual bounded descendant-drain proof
on exception and timeout paths as well as success. The outer owner restores
the host entry snapshot in `finally` only after that proof and the runner's
actual process-exit readback. Live execution and independent replay bind the
created and activated desktop name to that runner's PID. An attempted launch
without a returned process handle remains unproved. An unproved drain blocks
registry writes and fails cleanup. A successfully restored timeout still
remains a failed run.
Normal success additionally requires no cleanup termination or operation
error. Full existing editing/output comparisons remain mandatory after the
new fixture checks, including the previously observed 42-pixel difference
if it persists.

`P7ShellEnvironmentPreflight.py` exercises raw-type preservation, absent and
empty roots, removal of introduced children, value-name spelling, write and
readback failures, caps, read-only roots, missing original keys, failed process
construction, substituted cleanup proofs and timeout cleanup decisions with
an in-memory registry backend. Its result is explicitly
`PASS_PORTABLE_PROTOCOL_ONLY`; it does not claim Windows registry or Windows
timeout execution. Neither the implementation nor the retained second FAIL
is a fresh product qualification. Windows compilation/runtime, the new RTF
output and all strict full-surface comparisons remain pending.
