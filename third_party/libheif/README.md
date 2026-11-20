# HEIC/HEIF/AVIF decoder runtime notices

JPEGsnoop Modern 1.8.6.6 does not bundle arbitrary downloaded DLLs.
`Setup_Codecs.cmd` compiles official release components into a private
runtime folder (Windows x64) using Microsoft's vcpkg and the manifest
at the top level of this project:

- libheif, <https://github.com/strukturag/libheif>, LGPL-3.0-only
- libde265, <https://github.com/strukturag/libde265>, LGPL
- libaom, <https://aomedia.googlesource.com/aom/>, BSD-2-Clause

The setup script copies the relevant package copyright notices into
`third_party/heif_runtime/licenses/`. When distributing the resulting
binary, include these notices together with the DLLs and comply with
the applicable license and HEVC patent conditions.

The executable loads `codecs/libheif.dll` only from its own directory,
not from PATH or global system folders. Neither the app nor its scanning
threads fetch network data or install Microsoft Store extensions.

Built-in pixel decoding is optional: without the runtime DLLs JPEGsnoop
still scans, extracts and preserves HEIC/HEIF/AVIF originals exactly as
before; only the extra decoded-pixel integrity verification is unavailable.

To stage the optional runtime for Windows ARM64, use
`./Setup_Codecs.ps1 -Platform ARM64`. ARM64 DLLs are staged separately in
`third_party/heif_runtime/ARM64` and copied only into the ARM64 build.
