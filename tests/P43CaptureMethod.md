# P43 actual desktop capture

P43 qualifies the real native frame and rich edit owner, with the admitted
native image view in an empty-document configuration. Full document and codec
qualification remains in P44 and the runtime cohorts. Automated Windows lanes
currently observe 96 DPI; the owner's 125%, 150% and 200% checks remain pending.

## Why the capture method changed

The initial owner-thread `PrintWindow` protocol retained all raw pixels and
reported intermittent original/original caret differences. It did not exempt
or mask those failures. A diagnostic run then read the entire active disposable
desktop immediately before and after each printed Find dialog capture.

In [run 49728473007](https://github.com/matedwq/JPEGSnoop/actions/runs/49728473007),
the complete ARM64 desktop before the first Find-next `PrintWindow` was
byte-identical for both independent original processes and the native process.
Across that capture interval, 13 caret pixels changed on the actual desktop in
the first original and native processes, while the repeated original desktop
stayed unchanged. The GUI thread's caret flags and rectangle were identical
throughout. The pixel rectangle was x=177, y=281..293 on the screen. The input
surfaces were equal; this observation alone does not distinguish capture side
effects from the natural caret phase during the elapsed interval.

`P43CaptureEvidence.json` records the exact artifact identity, full raw-record
fingerprints and before/after metadata. The historical artifact and commit
retain the failed original/original and original/native comparisons, three
raw samples and the diagnostic source. The old evidence is not relabelled as a
pass.

The subsequent all-desktop run
[49730974243](https://github.com/matedwq/JPEGSnoop/actions/runs/49730974243)
also found changing 13/15-pixel caret states in original A/A without any
`PrintWindow` call. Its 512 window and 81 dialog contracts matched. The earlier
report recorded the requested infinite interval, not an actual post-set
readback. Therefore a causal attribution to `PrintWindow` is not established.
The observer now retains the actual controller and GUI-thread blink intervals
and monotonic sample times. All historical failed results remain failed.

[Run 49733278169](https://github.com/matedwq/JPEGSnoop/actions/runs/49733278169)
then measured the missing condition: the requested interval read back as
`INFINITE` before application launch, but after real rich edit initialization
both the controller and owner read 530 ms. All 147 primary samples per process
were therefore captured with a naturally blinking caret. The 36 completed rich
edit diagnostic cases showed the same two complete RGB states at 530 ms for all
three source APIs. Its infinite-interval cases were stable, but a later source
review found that their supposed focus transition passed HWND in LPARAM while
the observer expected WPARAM. Both calls failed ownership validation, and the
driver did not check their return values. Those cases did not perform the
declared focus cycle and cannot establish a visible-caret setup protocol. The
run's later Find diagnostic was also blocked by its empty log. The fixture now
appends real text, uses standard pane commands, and asserts actual focus after
both transitions. No historical failure is converted into a pass.

[Run 49735690207](https://github.com/matedwq/JPEGSnoop/actions/runs/49735690207)
correctly stopped before qualification: the real next/previous pane commands
left an actual 530 ms interval after the controller had set INFINITE. A compact
original A/A diagnosis now compares fixed setter-before-focus,
setter-after-focus, and deactivate/set/reactivate protocols with fresh original
processes. Every case records READY and all intermediate owner/controller
readbacks, verifies actual focused HWNDs, and retains 16 complete desktop RGB
samples. This diagnosis selects no native sample and declares no product pass.

The corrected compact diagnosis
[49739276140](https://github.com/matedwq/JPEGSnoop/actions/runs/49739276140)
completed all 16 fixed cases, each in fresh original A/A processes, on both
architectures. Real next/previous pane commands were checked against the actual
focused HWND. Returning to RichEdit reset a previously set infinite interval
to 530 ms. Setting the interval **after** the verified focus transition kept
both actual getters infinite throughout all samples. For RichEdit and Find,
with full redraw both on and off, all 128 selected samples per architecture
retained one identical complete RGB state in each A/A pair. The full images
show the visible black caret. Deactivate/set/reactivate did not prevent
RichEdit's return to 530 ms and is not the selected protocol.

`P43CaretSetupEvidence.json` retains the diagnostic artifact identities and
selected full-RGB hashes. The earlier compact attempts are retained as failed
setup experiments: the temporary controller was first placed beyond the
1024-pixel desktop, then used a STATIC control without an ordinary activation
procedure. The corrected diagnostic uses a registered DefWindowProc window,
pumps its input, and destroys it before capture. The selected post-focus
protocol does not need that temporary window. An initial-exposure animation
seen before the first raw read is handled by a fixed 350 ms settle before all
16 reads, not by discarding or choosing samples.

A separate original A/A diagnostic matrix compares three complete-desktop
source paths (`GetDCEx` with `DCX_LOCKWINDOWUPDATE`/`CAPTUREBLT`, `GetDC(NULL)`
with `CAPTUREBLT`, and `GetDC(NULL)` with `SRCCOPY`), owner-thread `DwmFlush`
on/off, forced redraw on/off, and default/controller-infinite/owner-infinite
blink setup. It records 16 complete raw samples for each fixed case, for both
the empty rich edit and actual Find edit. Diagnostic setup is explicitly
enabled only in those separate processes; its result is labelled diagnostic,
never product qualification. It neither hides the caret nor masks pixels.

## Current admission

Every observed state uses `GetDC(NULL)` and complete desktop
`BitBlt(SRCCOPY | CAPTUREBLT)`, after owner-thread `GdiFlush`/`DwmFlush`. There is no
Find/caret special case, crop, pixel mask, tolerance or replacement reference.
No control receives `WM_PRINT` or `PrintWindow` during this observation pass.
Three complete RGB samples must be identical within each state. The independent
original/original control must pass on both native architectures before the
original/native comparison can qualify the frame.

Standard `ID_NEXT_PANE`/`ID_PREV_PANE` commands establish and verify the initial
image-to-log focus transition. After every later route has finished, the fixture
records the current interval and reapplies the infinite interval before that
observation series. It verifies that the focused HWND did not change. This
also handles returning from Find, other dialogs, and floating toolbar actions;
no private caret operation is used. Actual controller and owner interval
getters must remain infinite before and after every complete read. Stable
states receive the same full exposure through
`RedrawWindow` with invalidation, erase, children, immediate update and nonclient
frame flags. This asks the real controls to handle ordinary paint messages and
removes partial invalidation history from earlier docking. Held drag feedback
is observed without redraw, with owner presentation completion after each real
pointer movement. The physical gesture now uses one deliberate target move,
with an initial owner presentation barrier and complete read after capture
acquisition, followed by a second barrier and complete read after the target
movement. These six additional full-desktop observations of the three existing
gestures are retained and independently compared in A/A and A/B, in addition to
the existing three final samples per held state. Capture ownership, physical
source, target and release remain asserted. No source pixels are changed,
cropped or discarded.

The full-route integration in run 49740096518 stopped before its first normalized
RGB observation: after the first resize, an immediate preparation readback did
not remain infinite. The preparer had run before the existing queued idle and
resize settle. The corrected order is queued barrier and fixed settle, complete
ordinary repaint for stable scenes, then the controller interval/readback and
complete RGB series. Held feedback retains its fixed settle without repaint.
Failed preparation values are saved before asserting, including the setter's
return, immediate controller getter, owner getter, and preserved focus. Primary
evidence is uploaded before optional diagnostics; the separate long capture
matrix now requires an explicit workflow-dispatch option.

[Run 49742249903](https://github.com/matedwq/JPEGSnoop/actions/runs/49742249903)
completed every state and all 512 window/81 dialog contracts. The x64
original/native comparison passed all 52 complete desktop pairs. Its original
A/A control retained an extra earlier XOR outline during the left-dock drag.
ARM64 also retained differing XOR outlines in three held gestures. These are
full-screen failures, not tolerances or excluded areas. Every changed tracking
channel was its exact XOR inverse. All actual caret interval readings remained
infinite. The ARM64 Find-first state had a separate 458-pixel transition in the
Find Next button: corresponding samples were identical across original A/A and
native, but sample zero differed from samples one and two. The fixed stable
scene protocol therefore retains the existing 350 ms prepaint settle, requests
full ordinary redraw and owner presentation completion, then waits another
fixed 350 ms before setting/readback of the interval and all three raw reads.
This does not disable animations or select a later sample adaptively.

The bounded retained-EXE diagnosis
[49745088008](https://github.com/matedwq/JPEGSnoop/actions/runs/49745088008)
compared exactly two physical protocols in fresh original A/A processes on
both architectures, without rebuilding either the original or its observer.
The input ZIP hashes and EXE identities were verified first. With four moves
and an initial owner barrier, ARM64 still diverged at the half-way left-dock
move and during floating resize. With one physical target move and the same
initial barrier, every initial, target and final full-screen A/A sample matched
for all three gesture types on both architectures. All three final samples
within every selected state were identical. Complete images show the actual
floating, docked and resized feedback outlines.

`P43TrackingSetupEvidence.json` records the diagnostic artifacts, all outcomes
and selected full-RGB hashes. Its exact read sequence matters: the first
transfer in [49745781553](https://github.com/matedwq/JPEGSnoop/actions/runs/49745781553)
kept only the initial/target barriers and omitted the intervening complete
reads. That run passed every original/native comparison on both architectures
and original A/A on x64, including all Find states. ARM64 original A/A still
lost the complete 753-pixel floating drag outline in one process; all other
51 primary surfaces and all 512/81 contracts matched. This is retained as a
failed control, not relabelled qualification.

The strict gate therefore retains the complete diagnosed sequence: initial
barrier, full initial read, single physical target move, target barrier, full
target read, then the existing three final held reads. All six preparatory
full-desktop pairs are now mandatory in both A/A and A/B. The report separates
the existing 52 complete desktop pairs and six preparatory pairs, with 58 in
total; the same 49 states, 512 window contracts and 81 dialog contracts remain.
Replay directly recomputes equality of all three final raw byte strings, rather
than trusting the observer's repeatability flag. Each preparatory read is bound
by its gesture name and monotonic timestamps to the corresponding initial
barrier, target movement/barrier and final triple. The 162 raw record paths per
process must be unique, and every declared comparison count is asserted.
A sent owner barrier is not claimed to prove removal of a queued WM_MOUSEMOVE,
and observer/compositor interaction remains a hypothesis. The strict original
A/A gate validates the complete primary protocol before any original/native
admission. Historical failed runs remain failed, and the diagnostic run is not
product qualification.

The observer verifies its GUI thread and process, an active input desktop
created by `NativeUiDesktopRunner`, foreground ownership, and absence of other
processes' visible windows. It retains the foreground role, complete visible
top-level geometry in z-order and GUI caret facts before and after each read.
Each raw record contains the entire virtual desktop, including visible owned
dialogs, floating frames, nonclient borders, shadows and live XOR drag feedback.
The `P43DSK01` header carries width, height and completion flags. Every raw byte
is independently checked during replay.

All pre-existing control contracts remain: actual text, font bytes, window and
client rectangles, styles, focus, menu state, toolbar button layout, rich edit
selection/modified state, clipboard content and status panes. Hidden floating
owners retain their exact geometry/state contracts even though they have no
visible pixels. System menu contents are also recorded. Initial `CW_USEDEFAULT`
dimensions are checked before the same explicit placement is applied to both
processes; all subsequent states compare the complete desktop.

The desktop launcher still restores the previous input desktop, terminates
only its own descendants through its owned job and records cleanup evidence.
The fixture caret interval is restored on success and failure. Product caret,
focus, visibility and paint handlers are unchanged by the capture observer.
