# JPEGsnoop 1.8.6.9

JPEGsnoop analyzes image structure and metadata and recovers recognized image
and video byte ranges from files. Windows AMD64 and ARM64 releases each contain
one portable EXE. The runtime does not require MFC, ATL or a separate C++ runtime
installation.

## Features

- JPEG marker, metadata, quantization, scan and compression-signature analysis.
- Image previews, channel views, zoom, overlays and JPEG/TIFF/report export.
- Both preserved JPEG recovery engines, automatic and standalone JPEG repair.
- Image, RAW, HEIF/AVIF and video container recovery, with bounded source reads.
- Batch processing with 1–128 workers, filters, size limits, progress and Stop.
- Compatible saved settings and local signature database; offline operation.

Container recovery preserves source bytes. It does not imply native pixel
decoding of every contained codec. Qualified bounded native decoders are used
where their coverage permits; the preserved Windows/static WebP verification
fallbacks remain for other accepted inputs.

## Build

Use Visual Studio 2026 with the v145 C++ toolset, Windows SDK, CMake and Ninja.
Open Developer PowerShell for the target architecture and run:

```powershell
.\Restore_WebP.ps1 -Platform x64
.\BuildNativeProduct.ps1 -Platform x64 -OutputDirectory .\out\x64
```

For a native ARM64 build, run the same commands in ARM64 Developer PowerShell
with `-Platform ARM64` and an ARM64 output directory. The original AMD64 WebP
archive is bundled. ARM64 restoration downloads the pinned WebP 1.6.0 source,
checks its SHA-256, and builds static libraries. This build-time restoration
does not add a network dependency to the delivered EXE.

The default Release build uses static CRT and link-time optimization. The
release qualification archive retains the separate fresh profile-guided build,
its source and binary identities, and the final validation evidence. Test
programs and development history are kept in the archive branch.

## License

JPEGsnoop retains its GNU GPL licensing and original copyright notices.
See `LICENSE.txt`. Native codec and preserved fallback notices remain beside
their source. Fork maintenance: **matedwq**.
