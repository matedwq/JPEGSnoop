# P7 log terminal-paragraph compatibility

The corrected ordinary-controller check in
[run 49771138078](https://github.com/matedwq/JPEGSnoop/actions/runs/49771138078)
completed all four editing modes on AMD64 and ARM64. It still failed strict
A/B comparison. The retained RTF save contains one specific product difference,
separate from the recorded common-Shell environment differences.

## Retained output evidence

Both architectures produced the same respective original and native bytes:

| Product | RTF bytes | SHA-256 |
| --- | ---: | --- |
| Frozen original, version declaration aligned to .9 | 1976 | `05841826cd04e208fe53beee297c59c53eef998a7064c35a019caf7426bcce7f` |
| First final ordinary native EXE | 1972 | `f5ae239df7864bb30956d8da1d50c1121dcba60baef04dc4582808813fd3eac5` |

The original has exactly four additional bytes, `\cf1`, at zero-based offsets 1962-1965,
immediately before the last empty paragraph. Every preceding and following
byte is identical. The retained color table maps this entry to RGB(1,1,255),
the first DQT report heading. All document text, title and modified-state
observations match. The output difference remains a failure.

The raw files are `original/edit-save-as/outputs/edited-document.jpg` and the
corresponding `native/` file; this inherited Save changes route emits RTF
despite the selected filename suffix. They are retained in the following
verified full evidence ZIPs:

| Architecture | ZIP bytes | ZIP SHA-256 |
| --- | ---: | --- |
| AMD64 | 57000446 | `a4bf9643e86d5ca684f610a30a77504ae2b49b3c0a368833a06bb0fffbc9908d` |
| ARM64 | 73240144 | `9fd9f8ea50ffaf50bb113c7e12f0938e0f0786eaf76bf49723eccf6bb3cea453` |

## Source correction and required verification

The frozen `CJPEGsnoopDoc::AppendToLog` and `InsertQuickLog` both select from
the current `GetWindowTextLength()` through document end (`-1`) before setting
the first fragment's character format. Native `MainFrame::AppendLog` instead
used `{-1,-1}`, collapsing the selection directly to the insertion point.

The native implementation now uses the exact inherited selection range,
`{GetWindowTextLengthW(log_), -1}`. This preserves the original operation on
the document's terminal paragraph. It leaves fragment text, colors, stream
flags, replacement logic and file transactions unchanged. Saved RTF bytes are
not rewritten or normalized, and the existing strict output comparator stays
unchanged.

The final-paragraph explanation is consistent with the observed sole color
control-word difference; it must be verified on Windows. Because `MainFrame.cpp`
is one of the 16 P43-bound production files, the old P43 evidence cannot qualify
this changed file. Fresh complete P43 original/native observations and an
independent replay are required, followed by the actual ordinary application's
RTF save comparison and the complete final candidate workflow. No earlier
failure is relabelled and no Stable publication is authorized by this change.

## First fresh component observation: FAIL

[Run 49778248416](https://github.com/matedwq/JPEGSnoop/actions/runs/49778248416)
compiled and observed this exact changed source on both architectures. Both
jobs remain FAIL and the independent replay did not run. Every declared
observation completed: 49 states, 58 full-desktop pairs, 512 window contracts
and 81 dialog contracts per comparison.

On ARM64 all original/native pairs are exact, but original-repeat controls
differ in three held floating-resize captures (732 pixels each). On x64 the
original/native differences are the floating-resize and target-held captures
(368 pixels each); original-repeat controls differ in 17 captures (173 pixels
each). No control-state contract differs. The original-repeat variation needs
diagnosis and does not authorize accepting the native differences.

The artifact identities were checked against the Actions metadata, including
complete ZIP CRC verification of all 673 members on each architecture:

| Architecture | Artifact | ZIP bytes | ZIP SHA-256 |
| --- | ---: | ---: | --- |
| AMD64 | 16988729519 | 19017423 | `019a1eecd64a2a6c00bfe0bf76b33129f72e6e87b812071954757f2658292b05` |
| ARM64 | 16989970321 | 21819234 | `c6f3f0b15b8f2818cfbd4571423d029a42a7d0e51754b3167e9c1dc0cc9f624e` |

This is not a new P43 qualification. The 16-file final binding remains on the
prior qualified source until a corrected component gate and independent replay
actually pass. Ordinary-product saved RTF equality also remains unverified.

## Retained XOR diagnosis and prospective input preparation

The complete raw images localize the differences without editing any pixels.
The initial floating outline occupies `[359,258,548,319)` and the resized
outline `[359,258,444,375)`. With the observed three-pixel checker border they
contain 732 and 588 inverted pixels; their intersection contains 220 pixels.
On AMD64 the native target retains only those 220 intersection pixels: the
368 missing pixels are exactly the new outline outside the old outline.
The original-repeat stripe is at x47, y302..475 except y468. These 173 pixels
all lie on the initial left-docked toolbar's inset left drag edge; the toolbar
rectangle is `[46,300,73,477)` and its one-pixel-inset drag rectangle is
`[47,301,72,476)`. The whole image first differs after the left-to-bottom drag,
and the later ordinary frame redraws do not clear this visible border stripe.

On ARM64 the original-repeat initial-held image is byte-for-byte equal to its
preceding static floating image: the initial 732-pixel outline is absent.
Its target contains the symmetric difference of old and new outlines (880
pixels), while original and native contain the expected new 588-pixel outline.
Every changed pixel is an exact RGB complement. All held triples within each
process are stable, all recorded caret intervals are infinite, and the caret
is offscreen. Thus these are retained tracking-outline states, not evidence
of a changed control layout or a blinking caret. The reason the outline was
lost is still unproved; queued pointer-triggered presentation is a hypothesis.

The prior controller placed the pointer at the grip or resize border and
immediately sent button-down. Its first owner GDI/DWM barrier occurred only
after the actual drag had captured the mouse and locked desktop updates.
The prospective controller change adds the same fixed 350 ms pointer-at-start
settle and owner presentation barrier before each of the 12 existing drags.
It then retains one complete desktop read before button-down, with before/after
scene, GUI, pointer, hit-window and actual owner-thread capture facts. Raw
HWND/PID/thread identities remain in each record and are checked before role
contracts are compared. A monotonic timestamp chain binds that exact read to
the corresponding button-down, initial held barrier and physical target move.

The 12 additional pre-down pairs are mandatory in both original-repeat and
original/native comparisons. Existing 49 states, 52 primary desktop pairs,
six held preparation pairs, 512 window contracts and 81 dialog contracts are
unchanged. The prospective totals are 70 full-desktop pairs and 174 distinct
raw records per observed process. All prior held triples and full-byte
repeatability checks remain mandatory. No new redraw occurs before or during
the held gesture; capture API, coordinates and one target move are unchanged.
No production or observer source is changed by this controller correction.

This is a prospective measurement correction, **not a PASS or an established
causal fix**. The failed run and its raw files remain unchanged. A fresh bounded
observation and independent full replay are still required, with no automatic
repeat or pixel exception if the hypothesis fails.

## Requalified component evidence

The one fixed pre-button-down run
[49782747792](https://github.com/matedwq/JPEGSnoop/actions/runs/49782747792),
source `f65e88ed6cfec637e32e3dd014b1d95f249d2ec1`, tree
`a5056240ea0007bf321030a6db0164d9aa15830e`, passed both Windows architectures
and the independent Linux replay. Every A/A and A/B comparison retained 49
states, 52 primary, six held-preparation and twelve pre-button-down pairs:
70 complete pairs, 512 window contracts and 81 dialog contracts. There were
no pixel or contract differences. Actual DPI was 96.

A separate local replay executed the exact retained controller's comparison
on all 1,044 raw records (174 per role, three roles per architecture). It
verified the twelve pre-button-down HWND/process/thread/capture-owner and
monotonic-event bindings in every role, the unchanged held triples and the
actual EXE bytes. No application was rerun for this replay. All 22 tested
source identities and the 16 production identities matched the qualified
source. The final binding is [P43_FINAL_FRAME_EVIDENCE.json](P43_FINAL_FRAME_EVIDENCE.json).

| Architecture | Artifact ID | ZIP bytes | SHA256 |
|---|---:|---:|---|
| x64 | 16992587535 | 19694922 | `56cf7e6c3227e50dce1419b11e7ae2ee95660f9fe9c6e276295e9619b9489a60` |
| ARM64 | 16992102830 | 22724608 | `a10dbc636cc7e96442bd5f5c9b09a1db679fd726c431a08c823609423d8fe877` |
| Linux replay | 16992798699 | 977 | `4209925f38d6163011ffafd909262b21c98a4279e6597b96185a6058f4c8d53f` |

Every ZIP size, SHA256 and member CRC was independently verified. Both
owned desktops were restored with zero remaining descendants. Earlier failed
runs remain failed; this result does not establish an unobserved compositor
cause for their XOR pixels. It qualifies the current frame component only.
Actual ordinary-product RTF saving, the complete final UI gate and owner
DPI checks remain required.
