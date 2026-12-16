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

A separate original A/A diagnostic matrix compares three complete-desktop
source paths (`GetDCEx` with `DCX_LOCKWINDOWUPDATE`/`CAPTUREBLT`, `GetDC(NULL)`
with `CAPTUREBLT`, and `GetDC(NULL)` with `SRCCOPY`), owner-thread `DwmFlush`
on/off, forced redraw on/off, and default/controller-infinite/owner-infinite
blink setup. It records 16 complete raw samples for each fixed case, for both
the empty rich edit and actual Find edit. Diagnostic setup is explicitly
enabled only in those separate processes; its result is labelled diagnostic,
never product qualification. It neither hides the caret nor masks pixels.

## Current admission

Every observed state uses the same complete desktop `BitBlt` path. There is no
Find/caret special case, crop, pixel mask, tolerance or replacement reference.
No control receives `WM_PRINT` or `PrintWindow` during this observation pass.
Three complete RGB samples must be identical within each state. The independent
original/original control must pass on both native architectures before the
original/native comparison can qualify the frame.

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
