# JPEGsnoop 1.8.6.9 — Native Architecture Modernization

Status: APPROVED / P1.1 started (2026-12-11). Owner: matedwq.
Primary functional reference (owner-tested): [v1.8.6.6](https://github.com/matedwq/JPEGSnoop/releases/tag/v1.8.6.6). Frozen current visual, feature-superset and performance reference: [v1.8.6.8](https://github.com/matedwq/JPEGSnoop/releases/tag/v1.8.6.8), clean commit 941dc68b7c2b74b283e867c8e57e04f6bca5258a, development archive 39dcee9c3ad3c2b4d9ce1eff63a2b9fb181c15ce. Do not change Main until a qualified stable release. Target version 1.8.6.9 is provisional; do not change the baseline version before P1 qualification.

## Non-negotiable architecture and product requirements
- Preserve **identical existing UI visuals and actions of 1.8.6.8**, not a redesign. Preserve at least the proven recovery functionality of the owner-tested 1.8.6.6 and every subsequently qualified addition/fix in 1.8.6.8. Keep menus/ordering/text/mnemonics/accelerators, toolbar/icons/bitmaps, splitter/view/log/preview, dialog dimensions/layout/fonts/colors, default/focus/tab/selection/scroll state, sizing, context menus, keyboard/mouse/drag-drop, file/folder dialogs, settings, progress/cancel/minimize/restore, errors and About behavior. Only version text may change deliberately. Compare screenshots and behavior on the same OS/theme/DPI/architecture; OS-controlled non-client chrome and file dialog rendering may vary across OS versions, not a reason to excuse changes on the same host. Preserve existing registry values, user signature database and CLI behavior.
- Native C++20/23 where supported; independent core plus Win32 UI, no MFC or ATL in final product. Static CRT/STL and necessary Windows API remain. OLE/COM retained only where necessary for OS contracts, not document framework. No mandatory new runtime, DLL, Python, .NET, external EXE or network access. No compression packer. No replacement of OS DLLs.
- Both old and new JPEG recovery paths, all existing media families, forensic analysis, export limits, recovery, recursive batch defaults, worker range 1–128/default 1, offline behavior, no source mutation, no overwrite, report semantics and Unicode/64-bit boundaries remain intact. Preserve GPL v2 or later and original/third-party notices for remaining code; do not strip attribution.
- Native AMD64 and ARM64, architecture-specific SIMD only with scalar fallback and correct feature dispatch (AVX2 on compatible AMD64, NEON on ARM64 where qualified).
- Own implementations ultimately replace application-owned external codec/utility/framework code where feasible. Standard CRT/STL, system APIs and optional independent WIC verification are not targets for wholesale reimplementation. No external dependency is removed before qualified functional coverage. If a replacement is slower, larger, unsafe or incomplete, retain the qualified reference and document the blocker. No artificial release deadline; separate milestones if codec scope requires it.

## Component disposition
| Component | Current role | Target |
| --- | --- | --- |
| MFC | Static SDI, Document/View, RichEdit, dialogs, toolbar, docking, CString/CFile | Extract core then native Win32 UI; eliminate static MFC |
| ATL | Helpers pulled through framework | Eliminate after MFC; verify map/imports |
| OLE | RichEdit container / framework | Remove document embedding framework only after behavior parity; keep required COM/OLE APIs |
| libwebp 1.6.0 | VP8/VP8L decoder | Retain qualified full build while implementing native bitstream/pixel decoder; remove only after full parity |
| libwebpdemux | Animation/container/frame compositing | Native RIFF animation/frame metadata and canvas composition, preserve timestamps/blend/dispose/background/loop/alpha |
| libsharpyuv | ARM64 library link input | Verify actual linked symbols and dependency; remove only if proved unnecessary |
| libheif | Optional DLL adapter (not embedded) | Native HEIF/ISO BMFF item graph, then HEVC/AV1 primary/grid/alpha/color/orientation support; preserve WIC/libheif fallback until qualified |
| WIC | Independent complete decode / validation | Shared validation service, native BMP/GIF/PNG/TIFF/JPEG and later codecs, WIC as independent oracle/fallback; remove runtime reliance only when full coverage established |
| RSA MD5 | JPEG signature hash | Compact independently implemented RFC-compatible MD5; preserve exact legacy byte order/version stamping and camera/user DB keys |
| Registry | Third-party CReg* | Minimal typed Win32 registry RAII; preserve paths/types/defaults and migration semantics |
| FolderDlg | Old shell wrapper | Native Win32 shell dialog preserving behavior and appearance; keep SHBrowseForFolder if IFileDialog changes visuals |
| Dib | Legacy bitmap wrapper | Native DIB/GDI buffer and rendering with exact orientation/stride/pixel/resize parity |
| HyperlinkStatic | Custom link control | Native equivalent preserving text/font/color/focus/keyboard/actions; no online update reintroduction |
| UrlString | URL encoding | Reachability audit; remove unused online-only code; retain needed semantics |
| CRT/STL | C/C++ runtime | Keep /MT and standard containers; measure rather than reimplement |
| Roslyn C# build task | Expands packed artwork before RC | Investigate small native C++ host generator or direct resource embedding; no loss of compression/pixels; separate build-only dependency from runtime |
| JPEG2000/JPEG XL/PSD/PSB | Native structural carving, optional installed codec for decode | Preserve extraction; staged native validation including JP2/J2K and JXL if needed, no format removal |
| TIFF/DNG/RAW | Native structural recovery, some WIC decode/repair validation | Preserve all camera families and exact byte ranges; native validation of supported TIFF compression paths; expand coverage only with fixtures |

## Work plan and gates
| Stage | Scope / acceptance |
| --- | --- |
| P1.1 Dependency Baseline | Pin actual published EXEs, PE headers/imports/sections, rebuild with map and verbose library/reference/ICF trace, classify actual linked modules (unknown distinct), source/project/RC inventory, capture initial native About/Formats/Video Range and actions. Baseline only, no product changes. |
| P1.2 UI & Behavior Reference | Full control/menu/accelerator tree, screenshot and action coverage on actual production UI at 96/120/144/192 DPI, same OS/theme; document state transitions, registry snapshot and CLI fixtures. Include main log/preview/splitter, all dialogs, navigation, focus/tab order, resize/minimize/restore, batch progress/stop, cancel, defaults, Unicode paths. Test isolated user profile/config to avoid modifying real settings. Report blocked interactive tests, not PASS. |
| P1.3 Dead Code & Reachability | Correlate /VERBOSE:LIB, /VERBOSE:REF, /VERBOSE:ICF, maps, source callsites, dynamic dispatch, message maps/resources and runtime traces. Remove only proved obsolete update/HTTP/submit/print/unused helpers/project items; audit legacy config compatibility. No source grep alone as deletion proof. |
| P1.4 C++ Standard & Build Hygiene | C++20 first, C++23 features where supported; isolated compiler/toolset changes; preserve /MT /O2 /Gy /Gw /OPT:REF /OPT:ICF; evaluate LTCG/PGO separately. Native resource generation experiment; retain original build task if no useful win. |
| P2.1 Registry & Settings | Typed minimal registry service with exact old values, defaults, migration, access failures, Unicode and round-trip tests. |
| P2.2 Signature MD5 | RFC vectors, binary/length boundaries, legacy formatting/version/normal/rotated/thumbnail signatures, exact 3347 entries/6694 lookups and user DB. |
| P2.3 Native Shell & Links | FolderDlg/HyperlinkStatic/UrlString replacement or deletion only with behavior and visual parity. |
| P2.4 Native Bitmap | DIB buffer, stride, alpha, orientation, scaling, GDI ownership, exact preview/export pixel tests. |
| P3.1 Core Boundaries | Document model, immutable options, reader/export/logger interfaces independent of MFC; preserve offsets/limits/read-only data; bridge existing UI. |
| P3.2 Native Batch Supervisor | Extract worker pool, cancellation, progress, recursive traversal, stage/report semantics from JPEGsnoopDoc; no global GUI dependence. Test 1/2/4 and stress 128 workers. |
| P3.3 Decoder/Forensic Core | Migrate CString/CFile/MFC in JPEG/DICOM/EXIF/signature/image modules to bounded native C++; keep old/new JPEG engines; retain exact reports. Core builds/tests without MFC. |
| P4.1 Native Win32 Shell | Implement application/window/message loop, menu/tool/status bars, splitter and native RichEdit; preserve resource IDs, icons, commands and layout. Parallel frontend, original retained until parity. |
| P4.2 Dialog and Command Parity | Port every dialog/action; identical resource templates, fonts/metrics, selection/focus and keyboard/mouse behavior. Same-host screenshot comparison; explicit masks only for clock/version/OS animation, not layout changes. |
| P4.3 Remove Framework | Remove MFC/ATL build flags, headers, document/OLE framework; prove no linked MFC/ATL modules, no regressions. Keep necessary COM/Win32 RichEdit. |
| P5.1 Unified Validation | One bounded decoder interface and worker cache, distinguish STRUCTURE_ONLY, CODEC_UNAVAILABLE, DECODE_FAILED, FULL_DECODE. Maintain independent WIC reference. |
| P5.2 BMP / GIF | Native BMP variants/RLE/bitfields and GIF LZW/transparency/interlace/multi-frame compositing; compare full decoded pixels and malformed inputs. |
| P5.3 DEFLATE / PNG / APNG | Native zlib/DEFLATE, Huffman, Adler/CRC, filters, Adam7, palettes/16-bit and APNG all frames/blend/dispose. Reuse for TIFF/PSD. |
| P5.4 TIFF / DNG / PSD | Supported uncompressed/PackBits/LZW/DEFLATE/JPEG strips/tiles, sample layout, endian/BigTIFF, predictor; PSD/PSB RLE/ZIP; preserve RAW structural recovery. |
| P5.5 JPEG Integrity | Native complete entropy/scan validation and pixel proof across supported baseline/progressive/restart/CMYK variants; keep WIC acceptance until parity on damaged/repair corpus. |
| P5.6 WebP Animation / VP8L | Native RIFF demux and frame semantics, VP8L transforms/Huffman/LZ/alpha. Keep libwebp reference/fallback. |
| P5.7 WebP VP8 | Native VP8 bitstream, filters, prediction, YUV conversion and alpha; scalar plus qualified SIMD. Remove WebP libraries only after complete still/animation/error parity and throughput gate. |
| P5.8 HEIF / AVIF | Native BMFF item metadata/extents/properties/grid/alpha/color; staged HEVC and AV1 decoder coverage. libheif/WIC remain oracle/fallback until qualification. Distinguish container extraction from actual decode. |
| P5.9 Remaining Media Validation | Evaluate JPEG 2000/JPEG XL decode coverage and remaining supported formats. Video remains native container carving, not mandatory full video transcoding. No unsupported claim of complete codec implementation. |
| P6 Dependency Reduction | Reaudit actual import/map/size, libsharpyuv reachability, remaining WIC/COM usage, build-only C#; trim only proven redundant code. Preserve legal notices. |
| P7 Full Qualification | Mandatory three-way 1.8.6.6 / 1.8.6.8 / candidate functional comparison; full R5 suite plus real data if available, UI action and pixel parity, independent conformance corpora, corruption/truncation/fuzz/sparse >4GiB/30k dimension and allocation bounds, 128-worker stress, peak private memory and CPU/elapsed tests. |
| P8 Stable Release | Exact qualified EXE artifacts, clean source build, source-only Main, English functional README/release notes, no PDB or test tools in Main, archive research and verify uploaded SHA256 before Latest Stable. |

## Qualification policy
- Frozen SHA256 AMD64 819db0673a53a00e5ebc52027e46f62a6c1377e3cfeb3081359b4ded3fa3847f (4,941,312 B); ARM64 11d3dded6417b17682a2b70fa400a07269d2fb611026b61a9ec4666cbbbb98bd (5,464,576 B).
- Gate each stage on exact source byte ranges/output multiplicity/file names/content SHA-256, known-object recall, repaired-file acceptance and independent oracle. No new false positives or missed valid original objects relative to either 1.8.6.6 or 1.8.6.8. Apply the dual-reference policy below; document intentional corrections rather than forcing historical bugs to match. Full UI semantic tests plus same-host visual comparison; no blanket screenshot tolerance. Where OS text/preview/color conversion permits variations, define the acceptance rule before measurement and document it, never weaken after failure.
- Measure exact PE sections/imports, map ranges as estimates only, linked library selection evidence, startup/working set/peak private bytes, scanner throughput and decode CPU/wall time. Balanced same-host A/B and A/A controls; prior 5% performance review threshold retained, no sustained regression accepted; confirm borderline results with larger workload. Size reduction measured, not promised; do not sacrifice functionality for size.
- Old R4.2 decoder-only WebP experiment rejected: AMD64 +6.54% batch time, up to +15.42% native VP8 decode time. Do not repeat the same experiment as if untested.
- Keep development tests/tools/docs on stage/archive branches. No unverified changes in Main. No claim that 1137/14587 datasets pass: unavailable.
- P1.1 captures only three native dialog baselines initially, not complete GUI qualification. P1.2 must fill remaining coverage before any UI migration. Runtime reachability is not established by source indicators or public map spans alone. Current C++14 baseline and product version remain unchanged for P1.1.

## Current state
P1.1 — TESTING. Branch P1.1_Dependency_Baseline. The initial workflow uses the frozen 1.8.6.8 products and unchanged production source, inventories static/dynamic dependencies, obtains link evidence and native dialog screenshots. No component has been replaced yet. P1.2 next after analysis of both architecture reports.


## P1.1a — independent checkout correction (2026-12-11)
Run 48697913896, AMD64 job 149689781807 and ARM64 job 149689781462: runner setup and qualified binary artifact retrieval PASS. Both stopped at git diff with fatal bad object 941dc68b7c2b74b283e867c8e57e04f6bca5258a: the stable source is in a separate shallow checkout, not the primary checkout's object database. No compilation, PE/link census or UI tests ran; no report artifacts produced. This is a test infrastructure failure, not a production difference. P1.1a checks each independent HEAD via git ls-tree -r -z and compares exact mode, type, blob SHA and path for every production input, including legal notices. Also requires clean tracked production paths. This avoids additional clone/fetch and preserves exact source identity gate. Full inventory repeats the same check after compilation. Production, release version and Main unchanged. Repeat P1.1 on both architectures before P1.2. Current status: P1.1a TESTING.


## Owner decision — primary 1.8.6.6 functional reference (2026-12-11)
The owner has extensively tested 1.8.6.6 and requires it as the primary functional/recovery reference throughout modernization. 1.8.6.8 is still the frozen visual/behavior, current feature-superset, current resource/size and performance reference. Neither reference replaces the other. Verified existing release assets via GitHub release metadata:

| Reference | Architecture | Published EXE bytes | SHA-256 |
| --- | --- | ---: | --- |
| v1.8.6.6 | AMD64 | 5781504 | f6469922247f9e7a05e7743e59417bbc68f2bb5319f90ef3cf5702639580ff50 |
| v1.8.6.6 | ARM64 | 6434816 | 6d4d0eb6d7928d7c52fb05a2e95e704eb47cf2989eca93f24046c4f04eaef9b2 |
| v1.8.6.8 | AMD64 | 4941312 | 819db0673a53a00e5ebc52027e46f62a6c1377e3cfeb3081359b4ded3fa3847f |
| v1.8.6.8 | ARM64 | 5464576 | 11d3dded6417b17682a2b70fa400a07269d2fb611026b61a9ec4666cbbbb98bd |

Historical 1.8.6.6 source references (both trees verified accessible): AMD64 1ff444ebd59c8b6cb2e00d54da660bd05002bec5, ARM64 49943ad2e939e07ef3d8dee9a01ab5e3c2bc9c79 (used in prior 1.8.6.7 qualification; confirm against release source archives before future harness builds). Published source archive SHA256 AMD64 f443d82999ff8e4630bc03ae2633c676868d7c53cd7a7ccb724844357b0e5a4a; ARM64 e9e202bea1f515fdd3a7f58f040eb08c0c2efe4fe539d7bb4248bc2d79bf453f. Verify downloaded binary/source hashes before use. Do not treat rebuilt harness EXEs as byte-identical published products; use actual production executables for UI/action tests where supported and identical native harness generation for core tests.

### Dual-reference regression policy
- Add P1.2a Historical Functional Baseline before P1.3 cleanup: reproduce 1.8.6.6 versus 1.8.6.8 on shared deterministic fixtures, frozen input digests, both JPEG engines, automatic repair on/off, all common formats, 1/2/4 workers, Unicode/large file paths; preserve exact byte-range/output count/content SHA256 and known-object truth manifests. Freeze a reviewed difference ledger. Reuse historical R5 tests where valid, but run fresh three-way checks on changed core stages P2–P7. 1.8.6.6 remains the primary functional reference, not merely a final optional comparison.
- Candidate must not lose any valid original/recovered media found by either reference; investigate every unexplained difference, do not judge correctness by file count alone. For historical false positives, unsafe exports, corrected CR3 boundaries, and other intended fixes, require fixture truth plus documented explicit disposition. Preserve improvements in 1.8.6.8; do not restore old bugs or outdated UI/online behavior merely to achieve old byte parity. Use normalized semantic comparisons where a documented improvement changes names/log format; exact comparisons on unchanged contracts. No silently allowed exclusions.
- Retain 1.8.6.8 as performance gate (same-host A/B, sustained timing and memory) and UI pixel/action baseline. Also record performance against 1.8.6.6 where comparable. If historical reference has an unsupported feature on a given architecture, record N/A with evidence, not PASS.
- Owner-tested 1.8.6.6 is evidence of confidence, not proof that unavailable datasets 1137/14587 have been rerun. No claim of new execution or regression result yet. Current P1.1a dependency baseline workflow remains unchanged and continues against 1.8.6.8. This is a documentation-only policy update; Main unchanged.


## P1.1a results — PASS / P1.2.1 started
Run 48698748447, AMD64 job 149692636645 and ARM64 job 149692636188 PASS. 141 exact production paths/modes/blobs before and after build, published hashes verified, rebuilt sizes exact 4941312/5464576. Rebuilt hashes db03480f74cc22cf9d10093c5234f2e97a371f083391a1f8ac92ddc4ad0af98d / 851b06f8760e76dd7d8053199528dfbff165eaac3eacc996b570e7a8e33437db differ from publication (not represented as reproducible identical binaries). Map estimated .text ranges AMD64/ARM64: MFC/ATL 1882070/2170200; application 917341/958932; WebP 214296/116168; CRT 200016/203408; shared aliases 2800/456; other 241/512. libsharpyuv not separately attributed in census; not proof of unused linkage. Native icons, About GPL exact, Formats/Video Range actions and video joining pass. Report artifacts 16480198080 and 16479579826. Full UI not yet qualified.
P1.2 split into P1.2.1 compiled resource and dialog state baseline, P1.2.2 actual main window/commands and safe isolated settings/profile, P1.2.3 complete dialog/action and 96/120/144/192 DPI coverage; record any unexercised or blocked scenario explicitly. P1.2.1 uses exact published 1.8.6.8 EXEs, inventories compiled PE menu/accelerator/toolbar/dialog resources with byte hashes and parses all 18 application DIALOGEX templates (including historical ones, no reachability assumption). Native harness uses actual existing dialog classes, captures four dialogs in five states (About, Formats, Video Range, Batch default and standalone repair). Record pixel hashes, native child IDs/classes/rectangles/styles/enable/visibility/check/selection/font/text, observed DPI. Batch default and toggle behavior must pass, cancel without scanning. No production registry writes by this added test. Only runner DPI observed; no claim of complete multi-DPI or full application coverage. No production changes. P1.2a historical functional comparison remains mandatory after UI baseline and before P1.3. Current branch P1.2.1_UI_Resource_Baseline, status TESTING.
