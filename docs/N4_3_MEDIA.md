# N4.3 · Media paths in 1.8.6.9.8

The default build still includes the original verification controls.
Configure source/native_runtime or source/native_ui with
`-DJPEGSNOOP_NATIVE_VERIFICATION=ON` to build the native recovery path.
The latter has no WebP archive, Windows Imaging Component or libheif
loader requirement. This checkpoint keeps the historical build available
until admission, performance and full compatibility qualify the replacement.

| Operation | Implementation and evidence |
| --- | --- |
| Open, preview, annotations | Document, CameraIndex and the independent native decoders render the qualified previews. NativeImageRenderer uses GDI. Original analysis and MCU maps belong to the forensic decoder. |
| Metadata and reports | Native forensic JPEG, EXIF, DICOM, maker and signature readers, typed image headers, camera ranges and HEIF item graphs. Public per-input logs and both original JPEG extraction engines retain their exact-byte tests. |
| Save As and export | Application.cpp publishes completed output only. Document::ExtractJpeg uses ExportJpegPrepare and ExportJpegDo. Document::EncodeTiff uses the native TiffExport.cpp writer for the selected channel model and precision. No new image transcoder is used for recovery. |
| Video | The existing VideoRecovery.cpp carver, ordered parts, reuse and video_parts.tsv continue to use exact source ranges. NativeApplicationRecovery verifies assembly, sparse inputs and Stop independently. |
| Dynamic loads | MainFrame uses the system RichEdit module. Application obtains the registered Shell Link class factory and uses Shell open/save dialogs. These are desktop integration, with no media codec selection. |
| Verification and repair | The Batch primary pass keeps the existing narrow admission gates and proof checks. The recovery APIs and closed repair copies use VerifyMedia in the new configuration. A second full-profile decoder can accept larger objects within its own work limits. |

## Compatibility details

The primary pass and whole-file verifier each retain typed status, extent
and full-canvas checks. The latter checks format and recovered geometry,
the WebP timeline, TIFF source dimensions before orientation, padded storage
and repeated encoded blocks. All visual frames of a PNG/APNG repair must
decode. A RAW/DNG index or decoded embedded preview remains partial.

With zero DHTs, structurally complete baseline MJPEG may use the exact
420-byte standard segment from the repair writer. The marker reader locates
the first SOS without searching entropy. Only a private buffer receives
the defaults. Check the complete entropy stream, all scanlines, dimensions
and scan count. Report NATIVE_MJPEG_OK separately and still write and
verify the historical DHT repair. Incomplete EOI and malformed entropy
keep their negative controls.

The historical unextended WebP still with trailing EXIF or XMP is a
separate compatibility path. Check the exact RIFF boundary, one VP8 or
VP8L payload, unique nonempty metadata chunks and every padding byte.
An isolated in-memory RIFF envelope supplies the unchanged image payload.
Malformed padding, a repeated tag and additional images must fail.
No metadata is stripped from an exported or repaired file.

## Evidence

N43MediaTest invokes all seven recovery APIs with no external verifier
linked. N43Media.py rebuilds 5,975 fixtures and checks every original hash,
the complete ordered trace and all 17 routes. The 11 larger files also
retain their earlier primary limit verdicts. The independent whole-file
pass must reconstruct their pixels. The test repeats the JPEG, WebP and
TIFF repair checks, including exclusive publication and exact file bytes.
Both Windows builds also exercise the real Batch and standalone JPEG paths
against the frozen reference. Inspect ordinary GUI and probe imports.
The full release still needs the offline build, link maps, process resource
bounds, final timing controls and owner checks specified in N5 and N6.
