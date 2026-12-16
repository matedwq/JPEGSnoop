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

The primary checks are the four existing modes in `dirty-new-open` and
`dirty-close-save`. The corrected scoped protocol first executes the existing
`startup-shell` phase exactly once, retaining its six startup/preparation/control
modes separately. Each of the three phases keeps the existing owned desktop
and 600-second bound. The verdict is `SCOPED_CONTROLLER_CHECK`, with
`release_ready: false` and `final_qualification: false`. Counts distinguish
four primary editing modes from six preparation modes. The final same-commit
checks and complete 18-mode UI requirement remain unchanged.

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
`edit-new` states and application results match. The first scoped run omitted
the existing final gate's `startup-shell` preparation; its failure remains
recorded rather than being exempted retrospectively.

The retained `edit-new` and subsequent `edit-open` routes contain an identical
prefix before dispatching the mode: loading the same file with the same fresh
profile, database and EXE. Direct comparison of all three raw samples of
`editing-loaded-a-filename-initial` and `editing-loaded-a-filename-filename`
shows that original `edit-open`, native `edit-new` and native `edit-open` are
literally identical on each architecture, including complete Shell state.
The original's first-to-later-launch change itself contains exactly the
32/18 pixels and 55 control fields above. This retained history supports the
preparation correction; it is not a replacement fixed A/A gate or a PASS for
the failed run.

The corrected scoped check reuses the full final gate's unchanged
`startup-shell` observations and `shell_controls()` comparison. Original
control-a/control-b and native control-a/control-b must match literal full
RGB and complete control state, and both warm original/native pairs must
also match. Every mode, including preparation, must retain internally exact
three-sample captures, scene/caret facts, PNGs and cleanup evidence. Only
actual common-Shell surfaces in the existing `shell-cold` and
`shell-preparation` modes retain their existing diagnostic classification;
their other windows and all application semantics remain strict. All four
editing modes, including the four previously differing snapshots, remain
strict. No child reordering, pixel mask, tolerance or adaptive retry is added.

| Architecture | Full artifact | ZIP bytes | ZIP SHA-256 |
| --- | --- | ---: | --- |
| x64 | [16983054364](https://github.com/matedwq/JPEGSnoop/actions/runs/49765182720/artifacts/16983054364) | 40371327 | `cfc1bd444d68f48f5debe81fb2da4d5fd8610e1d69cabac8dae8e1f019da2a19` |
| ARM64 | [16982459328](https://github.com/matedwq/JPEGSnoop/actions/runs/49765182720/artifacts/16982459328) | 48845418 | `91bc35a5acc41d9c94a46ac3d803fb86ca4dfd4fc7dd45e6a8eed5dc5dbb09c1` |

Summary artifacts are 16982784748 (x64) and 16982603963 (ARM64). Full P7,
Stable and owner DPI qualification remain pending their respective gates.
