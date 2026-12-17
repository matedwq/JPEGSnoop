# Prospective ARM fixed-F5 Shell diagnostic

Status at source preparation: **NOT_RUN; DIAGNOSTIC_ONLY; release_ready=false**.
This is a separate prospective input experiment. It does not qualify a
product, replace a failed observation, or change the final candidate.

The retained producer is `0ea8d4f1aacf4ede9d0d76a0b44e71b88156ffda`, tree
`6fea73e6283cb9074a65166f165d3b9d4ae674a7`. All 880 producer files remain
byte-identical. Only `tests/P7ArmShellFixedRefresh.py`, this document and
`.github/workflows/arm-shell-fixed-refresh.yml` are added on
`P7_ARM_Shell_Fixed_Refresh`, as a direct child of that source.

## Prior evidence and the question

The sixth final ARM startup failed the exact Open1/Open2 RGB predicate, with a
separate retained read-only MRU violation. The later bounded height-roundtrip
diagnostic, run **49981616778** at `5d377f32ef0d0904cf87d11f321181812afad410`,
also remained FAIL. Both of its declared modal size roundtrips completed, but
the two stable Opens still differed in **14,009 pixels**, including the
observed 42-pixel vertical shift of the file thumbnails and labels. Their
complete control-state JSON was equal. The live PRE images in that experiment
preceded readiness and included changing presentation; they do not isolate a
causal resize effect. The preserved audit is Git blob
`a70ddf8438cbff941b6a5ab0cb693a9cbecd0ae6`, SHA256
`d5c96d927f533d88e6e0e8864c4b204ed0baeb030aeef627cfd8bf83b2fedd18`.
Neither historical FAIL is reclassified by this protocol.

The new question is: **after a truly stable initial Open view, does one fixed
physical F5 change the complete observed desktop or exact Open repeatability?**
The intended intervention is refresh input. No internal Shell handler,
re-enumeration, cache operation or causal explanation is presumed from the
input API's success. A negative result can mean that this input had no
observable effect, that this particular dialog did not route it as refresh,
or that the observed issue is unaffected. It cannot distinguish those
possibilities without additional evidence.

F5 is narrower than an intermediate Details view followed by an icon view.
The latter changes two view states and would need independent readback of
both modes; a successful keyboard insertion does not prove either transition.
No view switch, thumbnail-size change, navigation, geometry roundtrip,
focus setter or additional activation is part of this experiment.

## Fixed route and exact counts

The existing original/native startup prefix runs on one owned desktop with
its same shared input folder, database, profile setup, commands, captures and
normal held-process joins:

| Stage | Role order | Product starts |
| --- | --- | ---: |
| First-run decline | original, native | 2 |
| First-run accept and accepted-profile relaunch | original twice, native twice | 4 |
| Shell cold | original, native | 2 |
| Shell preparation | original, native | 2 |
| Diagnostic first hot preparation | original only | 1 |

The fixed maximum is **11 application starts**, including the unchanged first
10. The pinned file-drop executable is not executed by these scenarios.
There are no later hot roles or retries, and the two target Opens do not
represent the number of Opens already performed by the prefix.

The target retains behavior mode `shell-control-a`, with separate diagnostic
schema/kind. It is not admitted through `StartupRole.returned` or
`StartupAdmission.complete`. The initial-focus adapter is the exact producer
pane-cycle prefix, checked by an AST identity predicate. Its two automatic
Shell hooks are excluded, and the unchanged real `prepare_process` is invoked
once. The existing mouse-caption precondition and original frame viewport
placement remain unchanged.

Each of the two existing target Open/Cancel cycles has this fixed order:

1. Run the existing readiness method under the distinct key
   `open-N-initial-before-fixed-F5`. Preserve **every** observation, including
   any changing prefix. PRE is exactly the first achieved terminal triple of
   equal complete RGB and before/after control states. Its complete scenes
   must also be equal before/after and across those three records.
2. Bind the whole trace and the three terminal path/hash/scene/caret records.
   Read the actual held process, modal HWND/thread/class/title, owner frame,
   foreground, filename Edit HWND/text/selection/focus, geometry, cursor, DPI
   and caret. No state is repaired to make this admission pass.
3. Require passive F5/Shift/Control/Alt/Windows-key readbacks to be unheld.
   Persist the operation intent. Send exactly one F5 down/up pair in one
   `SendInput` call, using the pinned helper's native INPUT packing.
4. Retain the actual inserted-event count and error separately from the
   observable effect. Recheck the same context, then run a distinct POST
   readiness trace using the original `open-N-initial` key. Its whole trace
   and first stable triple are retained independently; PRE is never replaced.
5. Return to the unchanged ordinary three-sample capture. All three full raw
   frames, PNG and control states must equal the bound stable POST surface.
   Their complete scenes and the terminal POST scene must match. Repeat the
   actual context and released-key checks after the stable POST/capture.
6. Perform the existing Cancel and wait for the existing dialog-close and
   owner-reenabled condition, then continue to the next fixed Open or the
   existing frame-after capture.

Successful normal input therefore contains **2 F5 down/up calls and 4 input
events**. It adds no Open/Cancel cycle. The target retains the existing four
strict states and their **12 raw samples**, plus four readiness traces with
at least three records each: **at least 24 complete desktop raw observations**,
with every longer trace retained. Readiness is the existing bounded rule, not
a comparison-dependent retry or a best-of selection. No old sample is deleted,
masked, cropped, normalized or substituted.

All retained PRE/POST readiness and ordinary POST records are bound to the
actual sequence/PID/HWND caret-preparation row. Both caret getters must be
exact integer infinity, with successful setter and preserved focus. A reset
that is merely corrected by the existing setter is not accepted. The complete
preparation report additionally passes the unchanged producer
`ordinary.verify_scenes`, including every raw filename, its identity, all
scenes, owned visible windows, state rectangles/classes and caret records.
This is a pure metadata/inventory check, not a full qualification replay.

## Boundaries, partial input and cleanup

The existing preparation deadline remains **60 seconds**, shared by both
Opens, all four readiness traces and their original captures. Each readiness
call retains its original fifteen-second bound within that deadline. No new
fixed sleep, outer deadline, retry allowance or time extension is added.
The normal input path checks a fresh monotonic time after ownership checks and
INPUT packing, immediately before the typed SendInput call. The runner remains
**600 seconds**, the outer wait **630 seconds**, and the native job **20 minutes**.
Failure to complete within those limits stays failure.

SendInput's return is an insertion count. Two inserted events do not prove
that the dialog processed a refresh. A zero/partial/exception result is a
sticky operation failure and never triggers another key-down. If exactly one
event was inserted, a single **cleanup-only F5 key-up** is permitted only after
re-proving the same live held process, modal ownership and foreground. This
release may occur after the preparation deadline; it is cleanup, not a retry.
Its call/count/error is recorded separately. Unknown or foreign ownership
blocks that release. A failed or successful cleanup does not promote the
operation to success. Successful runs still have exactly four input events;
failed runs may additionally contain this explicitly recorded release.

The API-call journal distinguishes entering the backend from actually calling
SendInput. A journal/admission failure before the call is not counted as input.
Current key states are checked before normal input and after stable POST, not
immediately after queued key-up insertion. No extra key is sent to clear an
unexpected initial modifier state.

Normal and failed-operation Cancel paths share one attempt-accounting helper
for the two registered target HWNDs. It marks an attempt once, immediately
before the original button-command dispatch; failed dispatch remains attempted.
The former layout diagnostic's manual outer-probe flag was valid for its
separate report mode. This shared helper is an accounting refactor for the new
error path, not a claim that it caused or repairs the old diagnostic FAIL.

Raw full registry packets are saved before the independent capture-metadata,
strict full-RGB Open1/Open2 and old MRU-readonly predicates. Every predicate's
actual PASS/FAIL is retained even when another one fails. Normal Cancel/WM_CLOSE
and held-handle joins still run. Any emergency termination is explicit failure.
COMMON is restored only after actual held death through the existing
reconciliation. The read-only view/MRU roots are not written, and the separate
prospective MRU-output fixture is not used here. Host caret/profile/COMMON/
cursor cleanup requires the current runner's proved zero-descendant drain.
Unknown launch/drain blocks cleanup writes.

Both temporary producer binding slots refer to the same DiagnosticTarget;
nested probes bind idempotently to its actual Popen. The slots are restored
on normal exit and failed entry retention. The original StartupAdmission
stays at its four completed cold traces and immutable seed. There is no new
positive hot-role, full UI, Stable or release claim.

## Exact reused inputs and evidence

The input is artifact **17075869777**, `final-ui-ARM64`, run **49965373458**,
attempt 1, failed producer job **154018170727**. The whole ZIP is **29,789,080 B**,
SHA256 `f9f998a97eb90999f9c671b9965870542a321009c2f0e0331839ec802fdfb565`.

| Retained member | Bytes | SHA256 |
| --- | ---: | --- |
| `build/original/product/JPEGsnoop.exe` | 5402624 | `30bbce68fd0a7598eed41b70b17473c38dd912a732ec8ad530be6b0ca9321401` |
| `build/native/JPEGsnoop.exe` | 2358272 | `465c3edc949b27efdd330ec17fb749ae69bd1a0a38afabf4af63757cb2bea92b` |
| `build/NativeUiDesktopRunner.exe` | 308224 | `2cb1fa681b698e47c8ea81d08b97dc33272ecdaa7dcac5fa5b71ac0ce8a6e1e4` |
| `build/P44FileDropSource.exe` | 224768 | `98bea0ee6bbd301364f2674bfcf50a8430b37b60473047d6fecab4f7a684238d` |

The actual run/job/artifact API, whole ZIP SHA, all member CRC/SHA, safe unique
paths, ARM64 PE headers, original source archive/manifest, build helper
identities and candidate selection are verified before product launch. The
artifact token is not sent to the signed download host or inherited by the
observer/products. Current controller source and retained PE source remain
distinct. No old receipt is rewritten, compiler invoked or product rebuilt.

Limits remain 64 MiB compressed ZIP, 12 GiB expanded, 128 MiB per member and
12,000 entries. The evidence upload includes the retained producer ZIP, all
new raw/report/cleanup files and a complete/partial SHA seal. PRE/POST operation
receipts retain the entire-trace identity and terminal raw references; their
small whole-desktop effect summaries count all differing RGB pixels/channels,
bbox and maximum channel delta. Exact changed-pixel tuples are printed only
when there are at most 256; otherwise that projection is explicitly omitted
while both original full raw files remain retained. No tuple cap changes any
comparison predicate. Two additional PRE PNG files encode exactly the last
of the three already equal PRE raw records, with fixed filenames. Their raw
source path/SHA and PNG identity are retained, and each PNG is reopened to
require complete decoded RGB equality with that raw. This is reversible image
encoding, not another capture or alternative sample selection. Ordinary POST
PNGs remain the existing complete images.

## Portable source controls and status

There are **47 planned synthetic controls: 8 accepted cases and 39 expected
rejections**. They exercise the actual new controller, retention and Cancel
helpers with explicit fake backends/files. Concrete cases include wrong
ownership/focus, already-held keys, expired admission, PRE retention failure,
failed/partial input and its one cleanup release, POST/context failures,
readiness overwrite, raw/scene/caret substitutions, partial-trace selection,
normal/outer Cancel accounting, the actual final packing/deadline boundary,
raw-registry-before-all-comparators order, entry-slot rollback and unchanged
known-no-launch/unproved-drain cleanup paths. They do not simulate a successful
Shell refresh. Network, process creation and Win32 construction are blocked.

At this source freeze, controls and Windows collection are **NOT_RUN**.
Any later portable result is a separate receipt for those exact bytes, not
runtime evidence. The original geometric roundtrip controls are not presented
as having qualified this different input operation. There is no Linux full UI
replay in this diagnostic workflow.

## Primary API basis and limits

- [Microsoft Windows keyboard shortcuts](https://support.microsoft.com/en-us/accessibility/windows/keyboard-shortcuts-in-windows)
  describes F5 as refresh and Ctrl+Shift+number as a File Explorer view-style
  operation; it also notes that shortcut behavior varies by application.
- [IShellView::Refresh](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ishellview-refresh)
  describes revalidating view contents and says Windows Explorer invokes it for
  F5 on an open view. This is not proof of the exact common-dialog routing while
  the filename Edit has focus, and the diagnostic does not call that COM method.
- [SendInput](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput)
  defines success as events inserted in the input stream. It does not reset
  preexisting keyboard state; therefore the declared passive key readbacks are
  retained. No internal-processing or causal conclusion follows from count 2.
