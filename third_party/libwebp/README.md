# Third-party WebP decoder — libwebp 1.6.0

This folder contains the official precompiled **Windows x64 static** WebP
libraries (`libwebp.lib`, `libwebpdemux.lib`) and the corresponding minimal
public C headers, downloaded from Google's published package:

https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.6.0-windows-x64.zip

The original project and current source code are available at:

https://chromium.googlesource.com/webm/libwebp

The static libraries use the **/MT** runtime. JPEGsnoop Modern Release x64
also uses /MT, and links them into the EXE; no WebP DLL or installed Windows
WIC WebP codec is needed. Do not link this x64 archive into Win32 builds.

The upstream BSD-3-Clause software license and patent grant are retained
in `COPYING` and `PATENTS`. Google/libwebp contributors retain copyright in
the libraries and headers; they are not modifications to JPEGsnoop's GPL
decoder code.

No libwebp encoder or remuxing functions are used. Deep checks decode
still WebP frames or all animation frames, while the original carved
bitstream is always written unchanged.

For **Windows ARM64**, `Restore_WebP.ps1 -Platform ARM64` checks the SHA-256 of
the upstream 1.6.0 source archive and builds the static ARM64 libraries with
MSVC, CMake and Ninja. They are staged under `lib/ARM64` and linked with the
ARM64 executable using /MT.
