# N3.1 and N3.2 · HEIF item graphs and HEVC in 1.8.6.9.5

The new native document path reads bounded, immutable ISO BMFF image inputs.
It keeps absolute item and property spans and preserves the file order of
associations and reference targets. Both 16- and 32-bit identifiers, 32- and
64-bit lengths, noncontiguous mdat and local idat items, grids and auxiliary
images have independent construction tests. The original forensic log, scan
preview, two JPEG engines and public Batch reports retain their ownership.

The strict decoder accepts supported independent HEVC pictures, with grid
composition in the component planes, straight auxiliary opacity, clean
aperture, rotation and reflection. It distinguishes a complete composite
from an index and refuses to certify proxies, extra images, unknown essential
properties or unvisited tracks. AVIF in this milestone has structural coverage.
The existing Batch HEIF verifier and its installed-codec checks remain pending
full native qualification. This is a development build.

## Sources and bounds

`source/native_media/PROVENANCE.json` pins 95 source files, including the
AMD64 YUV kernel, plus the complete upstream LICENSE from
[Classic Photo Viewer UI](https://github.com/matedwq/Classic-Photo-Viewer-UI).
The import records the SHA-256 Git revision, Git blob identities and content
hashes. Run `python tests/NativeMediaSources.py` for an offline check. Build
the isolated decoder namespace in its own static target. The architecture
bridge uses the existing runtime AVX2 guard. ARM64 builds exclude x86 objects.
Graph, pixel and work limits apply before output. The GUI uses one decoder
worker. Incomplete results expose no partial display data.

## Verification

* `N31Iso.py run` runs the actual document, carver and typed graph on 111
  cases. The 94 eligible originals are embedded at offset 47 twice. Printable
  junk with a valid fourcc describes a truncated following box, whereas
  nonprinting padding ends the carve. Check both verdicts, names, lengths,
  contents and unmodified source bytes. The 17 negatives cover self references,
  missing tiles, invalid bounds, duplicate or unknown properties, broken
  configuration, truncated NAL units and cut containers.
* The 14 deterministic test-only streams use x265 through FFmpeg 7.1.5.
  `N32HevcGenerate.py` also constructs a Main Still Picture vector by explicitly
  signalling the single IDR Main subset in VPS and SPS. The AVIF graph vector
  uses a libaom still from the same 80 × 72 generated input family.
* `N32HevcReference.py` checks profile, geometry, pixel layout and range with
  ffprobe, decodes Annex B independently with FFmpeg and compares every 8-,
  10- and 12-bit component. It calculates BT.601 using integer ratios,
  full-range gray or studio-range YUV, chroma siting, tile edges, opacity and
  all display transforms independently. The 86 complete cases cover 961,920
  component samples and 527,216 BGRA pixels per lane. No tolerance is used.
* The Linux replay verifies the same report, property graph, pixel arrays,
  original inputs and every export on AMD64, ARM64 and scalar ASan/UBSan.
  FFmpeg and the test encoders are absent from the application.
