# N0.1 — Full Native Dependency Census

Target milestone: 1.8.6.9.1. Final release: 1.8.7. Public architecture names AMD64 and ARM64; historical artifact paths and build identifiers remain unchanged.

Published baseline: 096c322f3175d8be074957f931da4e60eca3453f, tag v1.8.6.9. Qualification source aefaaf0913e7ae0c322ed316d038287ba2112039, run 50254542254. Use literal published EXEs and selected link evidence, no rebuild.

## Source inspection — preliminary findings

| Path | Remaining dependency or route |
| --- | --- |
| source/native_runtime/CMakeLists.txt:61–81 | Restored static WebP archives: AMD64 libwebp/libwebpdemux; ARM64 adds libsharpyuv. Windows codec and OLE libraries. Link map determines actual retained modules, not just link inputs. |
| Restore_WebP.ps1:14–21 | ARM64 pinned libwebp 1.6.0 source restoration; AMD64 bundled archive. Build-time dependency distinct from runtime DLL. |
| source/JpegIntegrity.cpp:324–427 | WIC complete JPEG pixel verification; source marker checks remain native. |
| source/JpegRepair.cpp | Native repair writer; final acceptance uses existing JPEG integrity verification. |
| source/PngRecovery.cpp:534–610,629–740 | WIC default-frame verification, including preserved repair route. Native APNG validator does not by itself remove this fallback. |
| source/WebpRecovery.cpp:449–542,627 | Static WebP still/animation validation; WIC conditional branch; repair revalidation. |
| source/TiffDngRecovery.cpp:608–648,727–737 | WIC first-image checks and TIFF repair revalidation. DNG not admitted to complete native TIFF validator. |
| source/ExtraImageRecovery.cpp:831–891,975 | WIC verification for extra formats; actual supported variant coverage depends on installed codecs. |
| source/HeifAvifRecovery.cpp:757–847,919 | WIC primary decode and optional libheif fallback. |
| source/HeifBuiltinDecoder.cpp:79–123,225–311 | Optional dynamic libheif loader and primary RGB decode; not an ordinary PE import. |
| source/native_app/Batch.cpp:828,894–895,963–964,1029,1096,1157–1161 | Real native validation admission and legacy callbacks. RAW, HEIF/AVIF, JP2/J2K/JXL and other excluded families retain prior routes. |
| source/native_app/ImageValidation.cpp | Bounded native dispatch, one concurrent native decode; fallback on incomplete/unavailable/failed/admission limits. |

These are source observations, not complete runtime reachability or installed-codec availability claims. OS APIs for Shell/COM/Win32 and standard static CRT/STL are not targets for reimplementation.

## N0.1a — actual evidence collection

Fixed historical producer artifacts: profile AMD64/ARM64 17209036409/17208907813; native ownership AMD64/ARM64 17211175353/17212827161. Verify artifact identity, exact selected EXEs, original public 1.8.6.6 EXEs and exact 222-file source ZIP; compare raw source bytes against Stable root and qualification commit. Parse normal and delayed PE import descriptors, compare with retained dumpbin inventory, replay public link maps and bind build logs. Record all lexical dependency candidates with path, line, scope and text. Keep archived ownership harness per-family native/fallback events and worker128/extraction-only statistics separate from ordinary published product evidence. Preserve raw selected inputs and replay deterministically in a separate Linux job. No new product build or launch, no production changes.

## N0.1b — closure after N0.1a

Review complete hit inventory into an auditable format/operation/dependency matrix (extraction, integrity, repair, preview, metadata, export). Explicitly mark compile-time conditional and potential paths, observed paths, unsupported variants and unresolved dynamic loads. Where evidence is missing, use bounded read-only Windows observations of ordinary EXEs and independent fixtures; do not turn source-only or instrumented-harness evidence into a live ordinary EXE claim. N0.1 closes only when the inventory and residual unknowns are reviewed; N0.2 follows. Do not remove codecs or change release versions during inventory.

Status: N0.1a TESTING. Main and published 1.8.6.9 untouched.


## N0.1a completed — 50280056150

Both census and independent replay PASS. All 222 files and exact published
EXE identities matched. 13 normal imports per architecture, no delayed imports,
no MFC/ATL/dynamic CRT imports. 27,462 AMD64 and 28,275 ARM64 public map
symbols. AMD64 map: 40 libwebp and two libwebpdemux modules; ARM64: 33 and two.
Both have 11 native WebP/recovery modules; no separately named sharpyuv public
module. This does not prove absence of inlined/private sharpyuv code. Lexical
hits WIC 134, dynamic 18, HEIF 34, WebP 195, native validation 153, link/build
15, Windows integration 26. Artifact 17219272509, digest
cddcf1caef2dd0b26ab8b3eac5097b243bca5cdc1137a05f1aa4f360a3dbc229.

## N0.1b — TESTING

Reviewed route matrix binds literal source anchors to the exact stable root
and archived census; 14 operation rows (extraction versus integrity/repair,
preview, export, build restoration and admission). The new scoped Windows
test uses the unchanged published EXEs and retained desktop runner on native
AMD64 and ARM64. Fixed single-worker Batch off/on on eight fixture groups,
16 starts per architecture. Ordinary controller receives an opt-in external
module sampling flag only; historic qualification default is unchanged.
Read-only Toolhelp snapshots of the actual owned child before Batch, every
100 ms during the existing bounded poll, and at completion, no injected code.
Full reports, source/output byte identities and occurrence journals retained.
Independent Linux replay verifies original-span equality and module snapshot
membership. No general absence, reachability, pixel coverage or performance
claim from sampling. PSD/PSB/JXL, installed optional codecs and additional
preview/export dynamic routes remain explicit unresolved observations; prior
source/harness evidence is retained for the corresponding later work.
Main and production source unchanged.


## N0.1b completed — 50282587551

Routes, AMD64, ARM64 and independent replay all PASS. 16 actual ordinary
product starts per architecture; the same eight fixed fixture groups with
Repair OFF and ON. All original image identities and occurrence journals
match within each pair. JPEG retains six original images and four repair
copies in Repair ON on each architecture. All other fixture groups have
zero repaired copies in this scoped observation. The module snapshots
contain windowscodecs.dll and iconcodecservice.dll already at startup; they
are not proof of a product decoder call. RAW and HEIF Repair ON additionally
show Media Foundation and Windows media components on both architectures.
ARM64 RAW ON includes msrawimage_store.dll and HEIF ON msheif_store.dll.
No libheif module was observed, not proof of impossible or absent short loads.
Artifact identities:
- routes 17220570909, SHA256 57ead0584eafc07960412efa84b5c91549961d13fdc61d57952a81f89ae7bdd7
- AMD64 17219723407, SHA256 e7bba9a10b48737d5a08fafa4633ddec890f7ff920cecaa41e1eb3cdfaa40346
- ARM64 17220553167, SHA256 cdb3b9e83b3cacf3b6b5e42d56096bfa83bb4eff37f668517505a790b3ca2393

N0.1 scoped census CLOSED PASS; no complete call trace or universal
installed-codec coverage asserted. PSD/PSB/JXL live module observations,
optional libheif, rare variants and additional preview/export paths are
explicitly deferred to N1/N2/N3/N4 coverage gates, not waived. Presence of
Windows Shell codec DLLs alone is not a dependency of product algorithms.
Next: N0.2a complete native evidence consistency contract.
