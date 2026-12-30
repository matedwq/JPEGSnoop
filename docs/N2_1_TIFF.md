# TIFF and BigTIFF, development 1.8.6.9.4

The native application uses the [P5.2 implementation](../source/native_codecs/tiff_pages/README.md)
with its original Classic-Photo-Viewer-UI provenance, license and tested profile.
The public page graph follows NextIFD and SubIFD. The root's stored dimensions
must agree with the recovered source, even for orientations 5–8 that swap the
two axes. Pixel evidence records the displayed dimensions. A private layer
payload or an undecoded public page prevents a full verdict. Metadata IFDs
do not count as visual pages.

Batch checks the graph before allocating any raster. In addition to the
existing visible, padded and fax bounds, each strip and tile reference
charges its full encoded byte count. JPEG tables are counted per block.
A shared IFD is visited once. Distinct pages referencing the same segment
each pay for reading it. The product currently admits at most 8 MiB of
input, 8 MiB per BGRA page, 16 MiB each of cumulative visible, padded and
encoded work, 16 Mi pixels of fax operations, 64 pages, 256 links,
4096 entries and 1048576 referenced blocks. An exclusion retains the
existing fallback and cannot confirm damage.

After removing a single dangling NextIFD pointer on a copy, reopen it,
check byte order, directory size type, physical length, parsed extent,
family, dimensions and segment count. Native checks run against that
corrected file. A definite native failure prevents promotion. Preserve the
Windows WIC verification and its public verdict during qualification.
DNG remains on its distinct route. Do not infer sensor decoding or support
for OJPEG, floating point samples or arbitrary private profiles.

## Reproduction

Build N21TiffTest with the other native runtime probes. On a Linux build run
`python tests/N21Tiff.py run --build _build --lane portable --out _evidence/tiff`.
The Windows runners also require the frozen reference and the other actual
product binaries. Run `python tests/N21Tiff.py cross _cross` and
`python tests/N21TiffReference.py _cross` against all three jobs' artifacts.

* N21TiffFixtures generates 300 cases. N21TiffEncode uses Pillow and
  libtiff to regenerate the fixed fax strips and libjpeg grayscale tiles.
  The other blocks use explicit strip and tile geometry, packing,
  horizontal differencing, zlib stored blocks, PackBits and LZW codes.
  Both byte orders and directory sizes, all eight orientations, both fill
  orders, contiguous and planar samples, palette, grayscale, alpha, RGB
  and CMYK are represented. Check unsigned 1/2/4/8/16-bit samples as
  appropriate for each color model.
* For 256 complete files, 288 page rasters must match the generated source
  pixel by pixel. The libtiff replay follows the actual links, checks roles
  and offsets, and compares all 778904 decompressed sample bytes across 732
  strips and 728 tiles. This includes padding beyond the visible raster.
  The system library is used only in the independent test.
* Sixteen structural failures, sixteen limit exclusions, four unsupported
  compressions, four unclassified entropy rejections and four private
  payloads remain separate. Compare the pixels of 52 successfully decoded
  pages within incomplete containers separately. Check inconsistent width,
  height and swapped dimensions on each complete file.
* Four link repairs run twice with exact output and preserved source bytes.
  An inconsistent endianness claim must fail. The two real Windows Batch
  paths check 24 double-embedded inputs in both repair and extraction modes
  against the frozen executable, including reports and source offsets.
