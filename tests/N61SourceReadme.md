# JPEGsnoop Modern @VERSION@

Windows AMD64 and ARM64. Each distribution contains one portable executable.
The application uses the static C++ runtime, Win32, GDI and the Windows Shell.

## Recovery and verification

The legacy JPEG decoder and the independent JPEG carver preserve byte ranges.
Repairs create new files. Batch supports 1–128 workers and active Stop.
Native readers cover JPEG, PNG/APNG, GIF, BMP, WebP, TIFF, PSD/PSB, HEIF,
AVIF, JPEG 2000 and JPEG XL within the supported profiles and resource limits.
A directory structure or a camera preview alone cannot establish full sensor
decoding. Video recovery copies source ranges and ordered parts. Recovery
does not transcode the original bytes or require installed media extensions.

## Offline build

Install Visual Studio 2026, v145 C++ tools, Windows SDK and CMake. Use the
target's Developer PowerShell. For AMD64 run

```powershell
.\BuildNativeProduct.ps1 -Platform x64 -OutputDirectory .\out\AMD64
```

For ARM64 run

```powershell
.\BuildNativeProduct.ps1 -Platform ARM64 -OutputDirectory .\out\ARM64
```

The default local build uses Release and link-time optimization. It needs
no codec download or restore. Profile training, independent reference
decoders, developer tests and the qualification records live separately.

## Licensing

See LICENSE.txt for JPEGsnoop and the notices, licenses, patch records and
provenance in source/native_codecs and source/native_media for the viewer
implementations and their sources. The WebP copyright and patent notices
are retained under third_party. Fork maintained by matedwq.
