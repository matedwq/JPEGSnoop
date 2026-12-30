# N2.3 · Photoshop documents in 1.8.6.9.4

The file service validates the stored composite and the enclosed image data of
PSD and PSB. It retains the P5.3 reference decoder and its frozen tests. The
new document reader decodes raw, row-wise PackBits, ZIP and ZIP prediction.
It distinguishes 32- and 64-bit lengths and the two RLE table widths.

* Bitmap uses packed rows. Indexed images use the RGB palette and transparency
  index. Grayscale and RGB include 8/16-bit and floating-point samples.
  CMYK includes 8/16-bit inverted samples. The display conversion is a device
  approximation without ICC correction. Exact planar bytes remain available.
* Layer records retain signed positions, visibility, opacity and absolute
  channel ranges. The reader checks the channel table, transparency and
  user/real masks, and the alternate Layr, Lr16 and Lr32 blocks. A negative
  layer count designates composite transparency. The application uses the
  stored composite. It does not regenerate effects or edit layers.
* Resource checks include VersionInfo, indexed transparency and raw/JPEG
  previews 1033/1036. Private effects and unfamiliar visual resources, missing
  real merged data, unclaimed channels and leftover bytes prevent a complete
  result. Bounds apply cumulatively to layer and composite rows and samples.
  A non-finite display sample invalidates the entire floating-point preview.
* Unknown variants still reach the previous verifier. The same immutable
  source ranges feed both existing recovery routes. Further coverage and
  qualification are required before retiring dependencies.

## Evidence

Run `python tests/N23Psd.py run --build _build --lane portable --out _evidence`
with N23PsdTest. The Windows lanes use x64 and ARM64 and compare real Batch
outputs against the frozen reference in both repair modes. For each format
119 full, eight partial and eight negative or excluded documents cover 110,075
fully decoded pixels, 160 layers, 672 channels and 64 thumbnails. Exact bytes
and geometry are independently constructed in N23PsdFixtures. The historical
suite keeps 41 P5.3 documents, including five external samples.

The Linux replay runs `python tests/N23Psd.py cross _cross` and
`python tests/N23PsdReference.py _cross`. The test-only psd-tools 1.10.13
independently reads all complete and historical composites, every layer
channel and both mask sizes. Its 279 documents contain 1,485,024 merged sample
bytes and 568,925 layer bytes in 1,373 channels per lane. Exact display and
thumbnail comparisons use fixture pixels in the first replay.
