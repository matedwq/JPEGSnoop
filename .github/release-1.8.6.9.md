# JPEGsnoop Modern 1.8.6.9

Portable native C++23 forensic image analysis and recovery for Windows AMD64 and ARM64.

- JPEG marker, metadata, quantization, scan and compression-signature analysis, preview, channel views and JPEG/TIFF/report export.
- Independent modern and legacy JPEG extraction, optional automatic and standalone repair.
- Batch recovery of recognized image, RAW, HEIF/AVIF and video byte ranges; recursive scanning, format and size filters, progress, Stop, and 1–128 workers.
- Native Win32 application, static C++ runtime, embedded resources and offline operation; no MFC or ATL runtime.
- Qualified bounded native image validation with preserved Windows/static WebP fallbacks outside native decoder coverage.

| Architecture | Optimization | EXE size |
| --- | --- | ---: |
| AMD64 (x64) | Fresh PGO | 2,323,968 bytes |
| ARM64 | LTCG | 2,534,912 bytes |

Each architecture ZIP contains only its EXE. Matching clean source and SHA-256 checksums are separate downloads. No PDB or test tools in portable ZIPs.

[Full automated qualification: 23/23 successful jobs](https://github.com/matedwq/JPEGSnoop/actions/runs/50254542254). Both 49-case functional matrices and cross-architecture replay passed. The owner reported successful interface and extraction checks on 500,000 files against 1.8.6.6 and authorized stable publication. CI uses an explicit narrow system-icon RGB disposition. Recovery of recognized source ranges does not imply native decoding of every codec.

GNU GPL v2 or later; original JPEGsnoop by Calvin Hass, fork maintenance by matedwq. See the source archive for original and applicable third-party notices.
