# Fixed Shell icon boundary diagnostic

Status: **SECOND ATTEMPT FAILED WITH PARTIAL UI OBSERVATIONS /
BOUNDED METADATA AND COORDINATE CORRECTION PREPARED / DIAGNOSTIC_ONLY**.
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

The checked-in plan freezes all existing files of the composed candidate tree
`362b74d620929ba02bd72b8046c298c1a6889268`. That tree includes the qualified
DICOM sorted-key change and the prospective mixed timing confirmation. Its
remote diagnostic staging commit is
`d1f4e9b185e0bd4f218b8845c368c640d082e24b`. Staging suppresses automatic broad
jobs only on this diagnostic branch; it is not a qualification result. The
following six-file support commit launches this bounded workflow. The final
candidate still requires all same-source qualification gates.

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
Handles returned by `ImageList_GetImageInfo` remain borrowed metadata; their
bitmaps are never selected, changed or destroyed by this observer.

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

Local portable preflight covers the concrete source/plan binding, one-shot RPC,
caps, path containment, separate BGRX fourth-byte handling and inconclusive
environment cases. It creates no Windows or product processes. The workflow
and this document are part of the same six-file frozen support identity.

## Reproduction

The dedicated branch is `P7_Shell_Icon_Boundary_Diagnostic`. Its workflow is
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

The next support-only revision addresses the three observed measurement
limitations: premature full hierarchy reads, absolute GetPixel coordinates,
and loss of button metadata on a failed rectangle query. It retains the
original source, actual desktop/DPI, four launches, two Open/Cancel cycles,
60 primary RGB/BGRX samples, one source RPC per process, full comparison
rules and the 180-second phase budget. There has been no unchanged runtime
retry and no production rendering change.
