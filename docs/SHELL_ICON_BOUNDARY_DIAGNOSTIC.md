# Fixed borrowed color DIB observation

Status: **BORROWED COLOR DIB SOURCE DRAFT / NOT RUN / DIAGNOSTIC_ONLY**.
The historical 32021 attempt and the fifth ordinary UI qualification remain
FAIL. The preceding b9cd continuation completed as diagnostic-only unresolved
variation; this new support revision has no execution or release result.
Every outcome keeps `release_ready=false` and `never_release_product=true`.
The two observer EXEs are diagnostic products and cannot be selected, packaged
or published as JPEGsnoop 1.8.6.9 Stable.

## Question and retained failure

The strict ordinary UI check in
[run 49789225678](https://github.com/matedwq/JPEGSnoop/actions/runs/49789225678)
remains FAIL on AMD64. Its 100 main control contracts and saved RTF files match,
but seven main pixel pairs differ in system-file-dialog icons. Independent
retained-data analysis found a recurring template of 32 changed pixels: 18
inside the address-folder icon and seven in each of two JPEG icons. The exact
same coordinate and RGB difference is also present between two original-only
captures. That observation establishes variation in the old program too; it
does not excuse the failed strict comparison or establish its cause.

This experiment observes the actual address toolbar's image-list association
inside the owning UI thread, then compares API-derived icon representations,
private renders, screen `GetPixel` values and complete desktop captures. It is
limited to locating an observable boundary. The two JPEG icons have no proved
image-list association in this protocol and remain descriptive screen data.

## Source and process identity

The checked-in plan freezes all 877 tracked files of exact candidate
`0f83ffd4680fe9a2d3a77abad282a4c228295698`, tree
`24ecbe4562467533f2b4671c4c00a2a0949f6533`. Those 877 baseline files remain
literal. This revision is a direct child of b9cd2d337f6834ee56255e5386bdd645b9597b70,
tree 5a88719fb85a7e8fa209bf6a17f92b4c6ae0b9fc, and modifies exactly the six
existing support files. The composed source tree remains 883 files. The
manifest reuses 845 literal identities whose Git blob, mode and size are
unchanged from the historical manifest, and rehashes all 32 changed or new
current files. Every existing source, workflow, qualifier and threshold stays
byte-identical to 0f83. The prospective branch is
`P7_Shell_Borrowed_Dib_Observation`. Publication is separate from this
unexecuted source draft.

Role A is the existing frozen original UI source, with only the already audited
version declarations aligned to 1.8.6.9. Role B is built from the actual
diagnostic controller HEAD and the frozen baseline manifest. Both builds add
the same header and one UI-thread `Attach` call after normal frame creation.
Removing those two textual additions must recover the pinned source bytes.
Source manifests, source archives, commands, complete build logs and both EXEs
are retained. Existing product and strict comparison files remain unchanged.

The observer subclasses its own frame on its UI thread. One scalar
`WM_APP + 0x6d3` request per process is accepted with `wParam=1`, `lParam=0`.
The request supplies no pointer, memory address or foreign window. The observer
finds the currently owned ordinary Open dialog and its address toolbar itself,
checking process, thread, ownership, class, ID and parent chain. There is no
DLL injection, activation hook or external process-memory access.

## Fixed execution

The Windows lane is AMD64 on `windows-2025-vs2026`, with a 1,024 by 768 active
owned desktop at actual 96 DPI. The single phase has a 180-second budget and
exactly this prospective process order:

| Position | Product | Ordinary Open / Cancel cycles |
| --- | --- | --- |
| A1 | Frozen original with observer | Two |
| B1 | Current native candidate with observer | Two |
| B2 | Current native candidate with observer | Two |
| A2 | Frozen original with observer | Two |

There is no additional warm process or adaptive navigation. Before every
launch, the controller restores the literal captured host-entry `ComDlg32`
tree with its recorded value types and bytes. Bags and BagMRU are observed
without mutation. The initially absent JPEGsnoop profile is replaced only by
the recorded accepted offline test profile, and absence is restored after the
owned processes have demonstrably exited. The input files and database are
the existing deterministic UI fixtures.

Before the complete strict captures, a five-second metadata-only readiness
check retains every probe of at most 128 child windows. It requires three
consecutive complete equal metadata observations, with 0.1-second polling
and at most 50 probes inside the original phase deadline. An invalid child
handle is retained as incomplete readiness; a live foreign owner remains an
error. This check performs no capture, navigation, window movement or source
RPC. The complete control and three-sample RGB comparisons remain unchanged.

The first ordinary Open must display the input directory from the reproducible
startup fixture. Prior JPEGsnoop last-visited history or a different observed
initial directory is `ENVIRONMENT_INCONCLUSIVE`. The controller retains the
reason and available raw observations and stops; it does not navigate, repair
the environment after seeing pixels, or launch another attempt.

Each completed process retains five full surfaces with three samples each:

1. Main frame before either Open action.
2. First Open before Cancel.
3. Second Open before any source-observer request.
4. The same second Open after the one diagnostic request.
5. Main frame after the second Cancel.

That is 60 complete RGB records plus the corresponding 60 original BGRX32
desktop buffers across the four processes. The existing static post-paint
settle and caret readback are preserved. Before the source request, the
controller reads a fixed 16 by 16 region and four adjacent background points
through screen `GetPixel`: 260 points per process, 1,040 in a complete phase.
The actual unique visible, enabled `ToolbarWindow32` with ID 1001 and parent
class `Breadcrumb Parent` supplies its observed screen origin. The predeclared
offset rectangle is `(2,8,18,24)` and the four offsets are `(20,8)`, `(20,16)`,
`(20,24)`, `(2,26)`. The controller retains that metadata and every derived
screen point; replay recomputes the binding. No pixel value chooses the
location. No rectangle replaces or masks the full desktop comparisons.

## API boundary and limits

The one source request has a 2,000 ms controller timeout and an 1,800 ms observer
budget checked between bounded operations. Its limits are 128 descendants,
64 toolbar buttons, 4,096 image-list entries and 64-pixel icon edges. Files
written by the source observer are limited to 65,536 bytes each. The complete
artifact limits are frozen in `tests/shell_icon_boundary/plan.json` and checked
when sealing and replaying the bundle.

The observer requires an unambiguous enabled button that is neither hot nor
pressed and has an ordinary nonnegative image index in the actual toolbar's
normal image list. Callback, unavailable or ambiguous associations are recorded
as unavailable. It records every button read result and available button state.
`TBSTATE_HIDDEN` buttons retain their metadata with an explicitly unrequested,
null rectangle: `TB_GETITEMRECT` does not supply rectangles for hidden buttons.
Only visible image buttons participate in association selection. A failed
visible rectangle or button read preserves the partial metadata and remains
unavailable; it cannot produce a substituted icon. Item geometry and image-list
metadata for the selected button are then recorded.
Handles returned by `ImageList_GetImageInfo` remain borrowed. Their bitmaps
are never selected, changed, passed to GetDIBits or destroyed by this observer.
The only new factor is the optional bounded color-DIB storage read described
below; mask storage remains unobserved.

`ImageList_GetIcon` creates an owned icon. `GetIconInfo` supplies owned bitmap
copies, and `GetDIBits` reads those copies while they are not selected into a
DC. The representation is labelled
`API_DERIVED_NOT_CACHE_SOURCE_TRUTH`: those APIs may convert data, so the bytes
are not asserted to be the image list's original cache storage. The owned icon
is also drawn with `DrawIconEx(DI_NORMAL)` into one private black and one private
white destination. Created icons, bitmap copies and DCs have separate lifetime
owners, and private selected DIBs are deselected before deletion.

The 32-bit `BI_RGB` buffers are BGRX. Their fourth byte is retained as a separate
raw field; no alpha-channel meaning is inferred from it. Comparison counts for
visible BGR/RGB and the fourth byte remain separate. FPU control and MXCSR are
read passively before and after the API calls. They are not changed, used to
select samples, or treated as proof of a rendering cause.

## Interpretation and replay

Complete post-request captures allow checking whether the diagnostic itself
changed the visible dialog. A representation difference identifies the first
observable API boundary only. Equal API-derived representations with different
private renders may locate variation in rendering; differences between screen
readback and the captured BGRX/RGB data may instead locate it in capture or
conversion. These are comparisons of retained observations, not assertions
about inaccessible cache pixels or an unobserved instruction's execution.

Every original/native and same-product observation remains available. There
are no masks, pixel tolerances, favorable-pair selection, discarded samples,
automatic retries or additional warm-up. No variation produces
`INCONCLUSIVE_NO_VARIATION_NO_RETRY`; an unavailable actual image association
produces `INCONCLUSIVE_ACTUAL_IMAGE_UNAVAILABLE`. A failed controller or missing
cleanup proof remains an error. None of these statuses qualifies the ordinary
UI or changes the earlier failed run.

The Windows worker seals an explicit bundle in its output `artifact/` directory,
including failed and partial observations. Compiler intermediates are outside
that bundle; the two observed EXEs, source archives, complete build logs and
runtime evidence are retained. A separate Linux job uses the exact controller
commit, checks the sealed inventory and hashes, replays source additions,
ownership/cleanup, all full frames and API representations, and writes its
result independently. Its success confirms replay integrity only.

The historical 63 cases and the continuation's 33 cases are retained literally
apart from the reviewed observer-header pin. Those 96 passed in the preceding
b9cd run. This draft adds 35 focused synthetic DIB/source/readout cases, giving
131 planned controls; the new revision has not executed. They cover the concrete source/plan binding, one-shot RPC,
caps, path containment, separate BGRX fourth-byte handling and inconclusive
environment cases. It creates no Windows or product processes. The workflow
and this document are part of the same six-file frozen support identity.

## Reproduction

The prospective dedicated branch is `P7_Shell_Borrowed_Dib_Observation`. Its workflow is
`.github/workflows/shell-icon-boundary-diagnostic.yml`. The Windows commands are:

```text
python tests/ShellIconBoundaryPreflight.py --report _shell_icon_preflight.json
python tests/ShellIconBoundaryDiagnostic.py native --out _shell_icon_boundary
```

After downloading the contents of the sealed artifact into a fresh directory,
the same-run Linux replay is:

```text
python tests/ShellIconBoundaryDiagnostic.py replay --out _shell_icon_boundary --report _shell_icon_replay.json
```

All commands require the frozen source and their declared GitHub run identity.
The observer EXEs are never user release deliverables. Actual 125%, 150% and
200% DPI testing remains the owner's separate final-candidate check.

## Primary API contracts

- [ImageList_GetImageInfo: borrowed bitmap information](https://learn.microsoft.com/en-us/windows/win32/api/commctrl/nf-commctrl-imagelist_getimageinfo)
- [ImageList_GetIcon: creation of an owned icon](https://learn.microsoft.com/en-us/windows/win32/api/commctrl/nf-commctrl-imagelist_geticon)
- [GetIconInfo: bitmap copies and caller cleanup](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-geticoninfo)
- [GetDIBits: conversion and bitmap selection requirements](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-getdibits)
- [DrawIconEx: icon drawing and raster-operation behavior](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-drawiconex)
- [GetPixel: RGB screen readback](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-getpixel)
- [TB_GETITEMRECT: hidden-button geometry is unavailable](https://learn.microsoft.com/en-us/windows/win32/controls/tb-getitemrect)
- [EnumChildWindows: child-window enumeration lifetime](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-enumchildwindows)

## Preserved first diagnostic attempt

[Run 49850064506](https://github.com/matedwq/JPEGSnoop/actions/runs/49850064506),
attempt 1, used controller commit
`a8b627bbb217db204eaef951f8b36c373532f8dc`, tree
`d4336f15ab8fe1e635d7f08d174cc7b38167008c`. Its Windows portable preflight
passed all 39 checks. The subsequent original-A diagnostic build failed after
44.11 seconds with two MSVC C2678 errors at observer header lines 237 and 313.
The compiler diagnosed `std::ostringstream` receiving
`std::_Quote_out<wchar_t,...>`.

Both calls used the unqualified expression `quoted(std::wstring)`.
Argument-dependent lookup found `std::quoted`, whose direct `std::wstring`
overload took precedence over the conversion to this observer's
`std::wstring_view` parameter. The prepared correction explicitly names
`shell_icon_boundary::quoted` at exactly those two call sites. The formatter
body, source API order, ownership, timing, captures, limits and comparison
rules are unchanged. The portable preflight's single reviewed-header hash
changes to
`40c4781197a6d4247a9e061373bc67d4b153c92244cc83836a00a01eb37f9a40`.

The failure happened before the B build, desktop runner, application profile
or CommonDialog fixture setup. Product launches, desktop launches, full RGB
samples, GetPixel reads and source RPCs were all zero. There is therefore no
folder image association, icon representation, render or FPU observation
from this attempt, and no evidence about the earlier Shell pixel variation.

The complete build log is retained as `build/A/build.log` in the Windows
artifact. All downloaded archive sizes, SHA256 values and member CRCs were
independently verified:

| Artifact | ID | ZIP bytes | ZIP SHA256 |
| --- | --- | ---: | --- |
| Windows partial evidence | 17024281376 | 129237 | `7ed4b52dce06df90cec3790eabb42e3dbfb50df99a47dd39a8c0ca4d111b9083` |
| Windows portable preflight | 17022409291 | 2057 | `d32cdabd5f163189e9dfcc7a2fdf18c6db5bc2552a903e4faecf8cd8dedbf53e` |
| Linux failure replay | 17022759762 | 730 | `51fd19959297b4b598b5eb1ddc0a90db229b542e403c0d9e6634afece4589d26` |

Independent source replay verified all seven sealed evidence files, the 872
current tracked-file identities, the 522-file original source manifest and
the exact declared version/observer additions. It reproduced
`FAIL_DIAGNOSTIC_REPLAY`: the failed build has no successful build status.
The subsequent strict Windows/Linux report equality also fails because
their retained exception tracebacks have different platform paths. The
Linux report was nevertheless saved before that equality assertion, as
required; neither failure is suppressed.

The independent audit record is 3,761 bytes with SHA256
`ed8dfc3fe58b9830c588c31035edbcae098263c8f8d2213b028af51fcb20eeca`.
The original run and all failed reports remain unchanged. The prepared
qualified-call correction has no Windows result yet and does not authorize
automatic retries or change any release qualification.

## Preserved second diagnostic attempt

[Run 49851835176](https://github.com/matedwq/JPEGSnoop/actions/runs/49851835176),
attempt 1, used commit `1d62a594e0ed654b77782cc65ff87414d5ee536c`, tree
`0943f1a60f387b41ad238281d297eee43fb8d8c3`. Both observer products built
successfully. A1 failed during the first Open metadata read: the whole-state
child enumeration reached an HWND/PID ownership assertion. The old record did
not retain the failing HWND and PID query result, so destruction of a transient
child is a hypothesis, not an established cause. B1, B2 and A2 each completed
all five three-sample states. The full four-role cohort remains FAIL.

The retained Windows artifact, ID 17026535705, is 12,170,311 bytes with SHA-256
`d2fb93c4d0231e72f904e8859f7a5008715344d277f6b9d3242cef53d6a5a44a`.
All 188 ZIP entries pass CRC; 186 sealed files, exact private source additions
and both built EXEs were independently checked. The original observer EXE is
4,688,896 bytes, SHA-256
`83d65602d9016aa009f8e3a91485fd65aebf94d612676ec169ed045c2168280e`;
the native observer EXE is 2,544,128 bytes, SHA-256
`b44aee105babfded0882e760039b6f7d870f184f7369fd41c0aa745414c30510`.
Neither is a release product.

Independent inspection preserves all 48 full RGB records and 48 original BGRX
buffers, including A1's initial frame triple. Three completed roles retain
780 GetPixel points and three source RPCs; no owned icon or private render
bytes were produced. All three source packets stop at `button_rect_failed`.
They do not retain the failed button index/state, so the old failure cannot
be positively attributed to a hidden button. The corrected observer records
every available button's state and follows the documented hidden-geometry
contract, preserving any visible-button failure.

The old absolute GetPixel points were outside the actual address toolbar in
all three completed processes: the toolbar rectangle was `(310,176,480,210)`,
while the old sample rectangle was `(202,140,218,156)`. All 780 points literally
matched their full-screen RGB values, but none was inside the toolbar. They
are not folder-icon readback. The prospective correction uses the declared
relative offsets from the actual toolbar metadata; it does not move the
window or select a location using pixel results.

All five control contracts in each of the three completed pairings match.
B1/B2 and B1/A2 have 14 changed pixels in the two JPEG icons in each Open
state, bounding box `(346,287,358,331)`, maximum channel difference 1. B2/A2
match in all five full surfaces. The completed toolbar regions themselves
have no changed pixels. No favorable pair is selected as a replacement for
the failed four-role cohort. Source RPCs did not change the complete controls
or full RGB in the completed processes. FPU metadata is identical before
and after all three RPCs: getter result 0, control word 524319, MXCSR 8096.
It supplies no rendering cause.

All four product processes were joined; A1 required an owned forced exit.
The remaining three exited normally. Zero descendants, default desktop,
ComDlg32 values/types/presence, profile absence, default data directory, caret
and cursor restoration were verified. The phase lasted 50.6312969 seconds.
Exact-source native, Linux and local replay correctly retain
`FAIL_DIAGNOSTIC_REPLAY` because the fixed cohort did not complete. The
separate partial-evidence audit is 50,838 bytes, SHA-256
`94f5d21530aace745567aeca603a0e519e1a0a128e41d1f2c6756e7d3f615e70`.
Its integrity finding does not promote the failed diagnostic or strict UI gate.

The historical 32021 support revision addressed the three observed measurement
limitations: premature full hierarchy reads, absolute GetPixel coordinates,
and loss of button metadata on a failed rectangle query. It retains the
original source, actual desktop/DPI, four launches, two Open/Cancel cycles,
60 primary RGB/BGRX samples, one source RPC per process, full comparison
rules and the 180-second phase budget. There has been no unchanged runtime
retry and no production rendering change.

## Preserved 32021 diagnostic failure

[Run 49860392646](https://github.com/matedwq/JPEGSnoop/actions/runs/49860392646),
attempt 1 at `32021cc01021dd36e43094c40dea609dffa3d86c`, used the corrected
toolbar-relative coordinates, complete hidden-button metadata and bounded
metadata readiness. Its 63 portable controls passed. All four fixed roles
then failed the second Open's complete three-sample RGB equality on a
15-pixel caret change. It retained 24 metadata probes, 36 complete RGB
records and 36 original BGRX buffers. No source RPC, GetPixel, FPU, owned
icon or private-render observation was reached. Product exit and desktop
cleanup evidence remain retained; the failed cohort is not promoted.

The Windows ZIP is artifact `17029682869`, 11,830,697 bytes, SHA256
`4395f32242cec1075786d4b407e6888a60be1fa4f0552b114e943f319d342177`.
The historical portable artifact is `17029707823`, 2,628 bytes, SHA256
`3888bcfbab3d64a59586820c970f7d724ad43a674336c37fc2b8dd4c248e20ce`;
the failed replay artifact is `17029766411`, 708 bytes, SHA256
`233b878e0af7b033f96b3f6bf9582a08e726fbdfedc638340db302875ac4fee9`.
These are historical evidence identities, not fresh execution results.

## Current failure and reason for continuation

The fifth complete candidate
[run 49914406714](https://github.com/matedwq/JPEGSnoop/actions/runs/49914406714)
at exact 0f83 remains FAIL. Its read-only evidence reader
[run 49928180087](https://github.com/matedwq/JPEGSnoop/actions/runs/49928180087)
preserves the two failed Shell preparation comparisons. AMD64
`edit-open/open-2-initial` differs in 32 icon pixels, maximum channel
difference 1. ARM64 `batch-drop-complete/open-2-initial` differs in
16 mnemonic-underline pixels. Each role's three samples are literally stable;
the retained control contracts match. The actual initial, per-capture and
phase caret getters are INFINITE on both architectures, and both caret and
Shell owners restore their literal baselines.

The reader verified whole ZIP identities and the selected metadata, raw and
PNG members. It does not claim a CRC check of unread members. Its complete
log, including the original four PNG packets, is retained as Git blob
`c8dc8116f1b3c19dc96db118d4947ca3b2098518`, 464,109 bytes, SHA256
`c35d256329a1ccd0f51a54a08a3eefd14551b4ff31f8dbc8dd7fee5d95c4104d`.
The ordinary main comparison and later caret-cohort replay guard were not
reached after the failed preparation predicate. Descriptive audit of their
retained observations is not a successful qualification.

Earlier captures showed a 32-pixel coordinate/color template within
original-only observations and in both color directions across historical
runs. An exact fifth-versus-historical coordinate/color-tuple match has not
been re-proved here and is not claimed. The historical variation does not
support a constant native color adjustment. The
continuation seeks the source-image and rendering observations that the
32021 caret failure prevented. It does not repeat the fifth ordinary gate,
select favorable frames or change the definition of equality.

## One current caret owner and a diagnostic scene adapter

The unmodified current `P7CaretEnvironment.py` is 20,132 bytes, SHA256
`49a6dc9567da06d00ebe9b14a8a2699bcb601d4776d8e6da66f28179bd09dc9f`.
Its single existing `CursorBlinkRate` value and runtime treatment are
applied once before the owned desktop runner starts. Exactly one
`before-phase` and one `after-phase` boundary surround the whole fixed
A1/B1/B2/A2 phase. There is no application of the owner between roles.

The adapter carries the actual registry SID. Its prelaunch journal is
written while no launch has been attempted; failure of that write permits
restoration of the applied owner as a known failed operation without children.
Immediately before Popen the adapter marks the launch unsafe; a constructor
failure is not an inferred absence of children. A successful drain requires the original held runner's
PID/creation identity, its native signaled-handle/dead receipt, its actual
return code and the retained zero-descendant desktop-restoration log.
Unknown launch or failed drain proof blocks caret and outer registry
restoration. Exceptions pass through the owner's context so failed work
cannot acquire a successful owner receipt. The literal ComDlg32/profile
cleanup follows the proven drain and caret restoration.

Microsoft's [Win32_Desktop mapping](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-desktop)
identifies `Control Panel\\Desktop\\CursorBlinkRate`. The particular
HKCU storage, REG_SZ and `-1` representation remain the empirically
observed test-environment contract, not a newly asserted Win32 API contract.

The current ordinary verifier expects 18 named ordinary modes. This
diagnostic uses its own schema and labels. Its local adapter preserves the
current generic per-capture loop literally, including exact integer
`caret_before == caret_after == INFINITE`, successful setting and unchanged
focus. It binds the one initial pane cycle to the actual PID/class and all
three `frame-before` scenes. The remainder of the current generic
`verify_scenes` body is copied literally with the same decoding/surface
helpers. Portable source guards enforce both literal identities. No shared
gate is monkeypatched, weakened, renamed or made to accept a fictitious
18-mode report.

## Passive UI-state and keyboard preference records

Before and after each of the five existing three-sample states, the
external observer reads WM_QUERYUISTATE on the actual frame and, for an
Open dialog, the dialog, its Static 1090 filename label and Button 1 Open
control. Targets come from the existing complete metadata snapshot, with
actual HWND, class, ID, process/thread identity and before/after liveness.
The existing single UI-thread source RPC also retains these four targets
before and after its source-image work, adjacent to the existing passive
FPU fields. Each packet also reads SPI_GETKEYBOARDCUES.

A completed fixed cohort therefore has 40 external packets and eight
in-RPC packets: 144 WM_QUERYUISTATE calls and 48 keyboard-preference calls.
These are metadata observations, with no added input, Open/Cancel,
capture, frame choice, navigation, wait, retry, warmup or RPC. The original
60 full RGB and 60 full BGRX records, four source RPCs, 1,040 GetPixel reads,
all six pairwise comparisons and every existing readiness rule remain.

[WM_QUERYUISTATE](https://learn.microsoft.com/en-us/windows/win32/menurc/wm-queryuistate)
returns zero when focus indicators and accelerators are visible. Its message
result is kept separate from the nonzero transport-success result of
[SendMessageTimeoutW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendmessagetimeoutw).
The code clears LastError before each transport and retains both raw return
values and the error. Unknown UI-state bits are retained descriptively.
Similarly, the BOOL output of
[SPI_GETKEYBOARDCUES](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-systemparametersinfow)
may be FALSE after a successful API call; API success and output validity
remain separate. Failed API records are saved before the failure propagates.

External query timeouts use the remaining original 180-second phase
budget. In-RPC calls use the remainder of the existing 1,800 ms observer
budget, under the existing 2,000 ms external RPC timeout. Same-queue
SendMessageTimeout dispatch calls the window procedure directly and does
not guarantee interruption at its timeout. The draft does not claim such
interruptibility or replace the existing outer process/deadline bounds.
Both clocks and all request start/finish times are retained and replayed.

UI-state values may identify an accompanying cue-state difference. They
cannot by themselves establish the cause of icon channel differences,
prove a writer, or explain the ARM64 input history from an AMD64 run.
No WM_CHANGEUISTATE, WM_UPDATEUISTATE, SPI setter, FPU setter, pixel
normalization, tolerance, mask or cue-forcing action is added. Any separate
ARM64 factor protocol remains outside these six files and is not authorized
by this continuation.

## Completed preceding continuation: retained, unresolved

[Run 49935928065](https://github.com/matedwq/JPEGSnoop/actions/runs/49935928065),
attempt 1, used b9cd2d337f6834ee56255e5386bdd645b9597b70. Its 96 portable
controls and Windows/Linux diagnostic replays completed. Their result is
OBSERVED_VARIATION_CAUSE_UNRESOLVED, not ordinary qualification.
The metadata-only reader was
[run 49939287388](https://github.com/matedwq/JPEGSnoop/actions/runs/49939287388);
its complete log is blob bf4f62e43434cafc7d32b81029f9bdd74e204572,
648,389 bytes, SHA256
0d01b019a13a3007b28d1163275411f15b71b32bb074d8f5d54e919a7682dd4e.
It verified whole archive identities and selected-member CRC only.

B1, B2 and A2 matched in all five full RGB/control states and their owned
icon/private-render bytes. A1 differed from those three in dialog geometry
and 179,171 full-frame pixels; its API-derived color and black/white renders
differed at 18 icon-local pixels by at most one channel value. A1 and A2 use
the same original observer EXE. This cohort did not reproduce a same-layout
32-pixel-only screen difference.

All 1,040 GetPixel readings matched the corresponding BitBlt data. All
144 WM_QUERYUISTATE and 48 SPI_GETKEYBOARDCUES calls succeeded without a
between-role value difference. FPU endpoint values matched within and across
roles. These endpoint observations do not prove an absent intermediate
writer or explain ARM64 keyboard history.

A separate read-only decode of the fifth run's original PNG packets verified
every PNG CRC, zlib Adler and reconstructed whole P7 RGB hash. It retained
all 32 fifth tuples in blob dfb8e2ed9136f12650fad163da77fc66bb5f9909.
The bridge in blob 07163714969e06182d562e564e50a16fb5a84319 establishes
the same 18 folder-local coordinates and RGB delta vectors in fifth screen
data and this continuation's API-derived representations. Absolute RGB pairs
are different. The remaining 14 JPEG-icon pixels have no source association
in this protocol. An exact fifth-versus-older-historical tuple match remains
unavailable and is not asserted.

## New factor: optional borrowed color DIB storage

The current source already identifies the actual same-process breadcrumb
toolbar, its image list/index and IMAGEINFO rectangle. This revision adds
two fixed snapshots to that same existing source RPC: immediately before
the existing ImageList_GetIcon/GetIconInfo/owned-GetDIBits/render chain, and
immediately after it. No Open, input, navigation, warm-up, RPC, capture,
wait, retry or initialization call is added. The original phase, RPC and
observer limits remain 180 seconds, 2,000 ms and 1,800 ms respectively.

Each reached snapshot calls GdiFlush once on the existing owner UI thread
and retains its actual return, LastError and ticks. These two new flushes
per completed role are counted separately from the two existing render
flushes. No DwmFlush or other process/thread barrier is introduced.

[GetObject](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-getobjectw)
can expose bmBits only for an actual
[DIBSECTION](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/ns-wingdi-dibsection).
The observer records the actual return size, BITMAP/DIBSECTION fields,
handles, pointer identity, stride, orientation, masks and IMAGEINFO rcImage.
It supports only one-plane 32-bit BI_RGB or BI_BITFIELDS with the fixed
standard RGB masks. Unknown formats, a non-DIB bitmap, null storage,
unproved association or invalid bounds produce UNAVAILABLE, without a
GetDIBits fallback on the borrowed object.

The complete selected icon is read row by row through
[ReadProcessMemory](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-readprocessmemory)
with GetCurrentProcess only. No address comes from the request or an external
process. Each source address is derived from the verified bmBits, actual
stride/orientation and full rcImage. The storage arithmetic is capped at
64 MiB; this does not authorize reading that whole extent. Each snapshot
reads at most 64 rows, 256 bytes per row and 16,384 total icon bytes.
Every row retains its address, source row, requested/returned byte counts,
API success, error and ticks. A fresh original-deadline check precedes
every read. Only bytes reported as read are exported, including partial
bytes on failure. No unread zero-filled capacity is accepted as pixels.
The complete literal row payload and its replayed hash remain in the bundle.

Metadata is read again after a completed snapshot. Exact endpoint equality
is retained separately from raw before/after and derived-icon comparisons.
A failed or partial read remains UNAVAILABLE. A secondary file-write error
retains an earlier primary read error; failed evidence writing cannot pass
replay. The mask bitmap is metadata only, and no alpha interpretation is
assigned to the fourth color byte.

[CreateDIBSection synchronization](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-createdibsection)
and [GdiFlush](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-gdiflush)
do not make another thread's accesses atomic:
[GDI objects require application synchronization](https://learn.microsoft.com/en-us/windows/win32/procthread/multiple-threads-and-gdi-objects).
The snapshot therefore explicitly reports atomic_snapshot_proved=false and
cache_origin_or_writer_proved=false. Stable endpoints are an observation,
not proof that no intermediate writer existed. If direct bytes already
differ, they locate variation before this particular API-copy chain.
Equal direct color bytes do not exclude an unobserved mask or other state.

No external SHGetFileInfo/SHGetImageList initialization is added.
[SHGetFileInfo](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shgetfileinfow)
describes system image lists as per-process; the API contract does not
promise to initialize the actual toolbar list of another process.

## Bounded completed-log readout

Native and Linux executions retain the full source packets, raw icon
payloads and full replay JSON. They also emit 11 compact JSON packets:
one summary, all four role outcomes and all six pair comparisons.
The output includes actual DIB availability/reasons/metadata/read errors,
before/after and API-derived comparisons, whole-scene observer effects and
the previous derived/render comparisons. Missing or unreached roles and pairs
are explicit; they do not acquire invented observations.

Each packet carries the exact UTF-8 payload identity before downstream JSON
parsing, plus identities of the original retained source/replay files.
Projections are labelled as projections. A changed-pixel list longer than
64 tuples prints the fixed first 64 with an explicit omission record,
complete stored-list count/digest and the original all-coordinate/color
digest; there is no hidden truncation or favorable tuple selection.
The cap is 128 KiB per payload and 1 MiB total encoded stdout. Exceeding a
cap fails the readout explicitly after the full replay is retained.
This is intended to make another hosted reader unnecessary.

## Draft validation boundary

Only source preparation and immutable blob readback have occurred for this
revision. The 96 inherited controls remain unchanged apart from the reviewed
header pin; 35 new synthetic controls exercise the actual DIB verifier,
supported layouts, self/owner/address binding, partial and zero-byte failures,
metadata drift, exact payload lengths, fixed caps and explicit stdout
projections. The known wide-string formatter ADL issue is checked at source
level. No guard performs a Win32 memory read or launches a product.

A future reviewed push is one fixed diagnostic attempt. Every result keeps
release_ready=false, never_release_product=true and no profile or release
adoption. Optional DIB unavailability is recorded explicitly; it does not
change the old full RGB/control/caret/FPU/cue/GetPixel/drain requirements.
Missing variation, unavailable storage or failed observation never
authorizes an automatic repeat.
