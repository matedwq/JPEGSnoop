# Native application ownership

This directory owns application state without MFC or ATL. It is prospective
application integration work, not a replacement frontend or a Stable release.

## Configuration

`Configuration` preserves the original `CSnoopConfig` field defaults, 36 stored
settings, dirty flag, coach reset, and migration rules. `UseDefaults` remains
the original no-op. Registry values that equal a field's sentinel retain the
existing field; a missing maximum inherits the legacy MiB value and its unit
together. Explicit zero maxima remain unlimited, and worker counts outside
1–128 return to one. The storage callback interface is typed and owned by the
application; there is no process-global configuration object or MFC adapter.

`Win32Configuration` binds those callbacks to the already qualified native
Registry service and the existing product subtree. It supplies the current
local date and the original supported-Windows default database location. The
directory creation loop uses bounded owned text. The unsupported Win9x path
and the original fixed-stack-buffer overflow are not carried into the x64 and
ARM64 target. Exceptional default-directory selection and its warning UI still
require frontend qualification; the settings gate seeds an owned directory
and date and does not claim that warning's pixel parity.

The native persistence layer preserves the old release behavior on a denied
write: a failed storage callback does not throw, and the dirty flag is cleared
after the attempted store. Callers must not interpret that flag as a durable
write receipt. Changing this user-visible persistence contract needs a
separate reviewed change.

## Qualification

`tests/P35NativeConfiguration.py` builds the actual native archive with static
runtime and a separate unmodified, pinned MFC `SnoopConfig.cpp`. The paired
observer runs under an isolated, automatically removed HKCU override and
compares raw stored bytes, constructor state, no-op defaults, coach actions,
legacy migration, malformed Registry values, denied access, and dirty writes.
It retains the configuration checks from P2.1; the obsolete `CReg` cache-only
test is outside this configuration scope.

The platform-independent dependency tests execute 294 settings round trips
and explicit environment/write-failure cases on Linux with non-recovering
UBSan and on both Windows architectures. Full streams must match exactly.
The gate re-reads executable imports and machine types, archive bytes, original
source snapshots, raw logs, and the same-run cross result. A successful
component gate does not establish full application behavior, runtime size,
PGO performance, or the new frontend's pixel parity.
