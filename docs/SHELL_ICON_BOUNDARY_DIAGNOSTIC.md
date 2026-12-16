# Fixed Shell icon boundary diagnostic

Status: **PREPARED / WINDOWS NOT RUN / DIAGNOSTIC_ONLY**.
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
controller reads the fixed 16 by 16 folder region and four adjacent background
points through screen `GetPixel`: 260 points per process, 1,040 in a complete
phase. No rectangle replaces or masks the full desktop comparisons.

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
as unavailable. It records button state, item geometry and image-list metadata.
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
