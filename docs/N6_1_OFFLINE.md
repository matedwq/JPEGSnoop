# N6.1 · Reproducible production source

The production archive is an independent build input. Its root contains
the public build entry, resources, native application, recovery modules,
licenses, provenance and build documentation. Historical controls remain in
the development branch for the independent test matrix.

## Exact source selection

The initial inventory is the published 1.8.6.9 tree, pinned by commit and
tree hash. N61OfflineSource.py removes the optional HEIF loader, restore
entry, libwebp archives and external headers. Preserve the WebP copyright
and patent documents. Add the reviewed native modules and CPV license,
source and patch records. The Win32 product still uses the static CRT.

Resolve only the two explicit verification selectors in eight recovery
files. Leave other conditional compilation intact. Remove legacy runtime
link branches and test targets from the production CMake files. Both
development and resulting file hashes are bound in the manifest. Linux
compares all eight preprocessed native sources byte by byte and runs nine
negative controls on a disposable copy. Each build validates every source
path against the exact transformation and rechecks the original and the
extracted tree after use. The ZIP has sorted paths, fixed timestamps and
one entry per file.

## Dispatch and build evidence

N61OfflineBuild.py extracts the ZIP into a new temporary directory. Its
build has no codec restore or download step. The Actions job obtains its
toolchain and independent Python test dependencies before the build.
Use the canonical path of the empty temporary directory before extraction.
Windows can expose both an 8.3 alias and a long name in the same build.
Pass one spelling to CMake, MSVC and the inspectors. Preserve the original
compiler and Ninja evidence verbatim. The independent inventory must reject
mixed roots, sibling directories and paths outside the project and SDK.
The production CMake target uses local sources and SDK inputs only.
Each Windows lane produces one ordinary GUI, one link map and a complete
compiler and header inventory. Linux rechecks MSVC and SDK roots, the
union of translation units, resources, normal and delay imports, static
inputs and module lists. The host resource generator is a build tool.

The seven recovery entry points and closed JPEG repair path are exercised
through the same static archives as the GUI. External observers run 5,975
fixtures and the 1–128 worker pressure and Stop tests. Freeze the N4.3
trace, replay the typed evidence, verify all original bytes and require
agreement across native AMD64, ARM64 and Linux. The only admitted explicit
loader sites in these sources are the Shell Link class factory, common
file dialogs and the system RichEdit control. Review any new site before
acceptance. These observations complement the qualification of the exact
selected GUI in N6.2.

The offline link is a build control. No development EXE is a release
candidate. Keep both historical comparisons and the owner-only corpus
protocol mandatory for publication.
