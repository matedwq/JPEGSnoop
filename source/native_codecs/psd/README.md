# Native PSD/PSB merged raster, P5.3

This isolated extension decodes PSD v1 and PSB v2 merged channel planes using
native C++ only. The admitted profile is 8-bit and 16-bit RGB or grayscale,
with raw, row PackBits, zlib ZIP or ZIP prediction. The original P5.1 files,
product dispatch, forensic parsers and recovery fallbacks are unchanged.

`decode_merged` returns exact big-endian source samples, opaque BGRA8 display
bytes and a coverage report. ZIP prediction adds deltas independently within
each channel row, modulo 256 for 8-bit samples and modulo 65536 for big-endian
16-bit samples. The display mapping for 16-bit data takes each sample's high
byte. It does not infer alpha or apply ICC, transfer, gamut or HDR conversion.

## What full decoding means

`FULL_DECODE` requires all declared merged channel samples and the complete
admitted base raster, an exact leading-object extent with no trailing bytes,
and no unqualified visual data. Extra channels, any nonempty layer/mask section,
thumbnail resource, unknown/private resource, or nonempty color-mode data keep
the successfully decoded merged raster at `STRUCTURE_ONLY` with partial
coverage. A VersionInfo resource that says the real merged data is absent also
forbids full status. A shallow signed layer count is diagnostic; it is not a
layer traversal or proof that layers are valid. Layer compositing, masks,
blending and smart objects remain separate work.

ResolutionInfo, ICC profile/untagged markers and VersionInfo are the only
metadata resource IDs admitted without marking unknown visual coverage. Their
presence does not make metadata semantics or color management qualified.
VersionInfo's record framing and real-merged-data bit are checked. Unsupported
versions, color modes, depths, compression and zlib dictionaries remain
`CODEC_UNAVAILABLE`. Proven framing errors are `DECODE_FAILED`; generic upstream
entropy exceptions remain `UPSTREAM_REJECTION_UNCLASSIFIED`, because those
exceptions do not distinguish all valid exclusions from malformed streams.

Structure-only requests do not decode entropy. Raw and RLE extents follow their
declared sample/row sizes. ZIP's exact extent becomes known only after BFINAL
and the following Adler-32 have been decoded and checked. A stream is never
assumed to end at the end of the supplied span. Prefix consumption is important
for embedded-image recovery and concatenated streams.

## Bounds and provenance

The default profile admits at most 256 MiB input, 64 MiB source samples,
256 MiB BGRA output, 1,048,576 total channel rows and 4,096 image resources.
Callers may reduce these limits; increasing or zeroing them is an invalid
request. The native inflater also retains its original compressed-input bound
of 64 MiB + 16 MiB + 65,536 bytes. These are capability limits, not a claim that
larger valid PSD/PSB files are malformed, nor a whole-process memory/time bound.
Unavailable and partial results require the existing qualified fallback.

`DeflatePrefix.cpp` is a decoder-only mechanical extraction of the pinned
Classic-Photo-Viewer-UI inflater. The only behavior extension locates the
Adler-32 using the consumed final-block bits and returns that consumed size.
Tree, window, match, checksum and output checks retain their original bytes.
`PROVENANCE.json` and `deflate-prefix.patch` record the exact extraction and
hashes. The MIT notice in `../LICENSE` is unchanged. The PackBits source is
linked unchanged from the qualified P5.1 tree. No viewer artwork, UI, OS codec,
external runtime codec or bundled asset implementation is included.

The new PSD parser and qualification harness are authored here. Format rules
were checked against [Adobe's file format specification](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)
and the [psd-tools compression source](https://psd-tools.readthedocs.io/en/stable/_modules/psd_tools/compression.html)
for the row predictor convention; no psd-tools implementation was copied.

The independent tests use Python's standard-library zlib only as an external
test oracle. Production is the native static archive. All 106 qualified P5.1
files are hash-guarded, alongside the exact inflater adaptation. The matrix
requires native x64, native ARM64, Linux UBSan, exact samples/pixels, unchanged
upstream inflater/PackBits suites and actual binary architecture/import checks.
No product adoption follows merely from a library qualification result.

Five real PSD/PSB fixtures from psd-tools commit
`91e714abc149dd50b0d601d386f39b2ee59fbc24` are stored as exact base64 bytes in
`tests/P53ExternalFixtures.json`, with their SHA256 and Git blob IDs. Their MIT
notice is retained verbatim in `tests/P53ExternalLicense.txt`. These fixtures
are test inputs only. Generated zlib fixtures are frozen separately so encoder
version differences cannot alter matrix inputs. The Python oracle checks
native results against every independently decoded source sample and BGRA
pixel; the 16-bit prediction corpus includes all 65,536 sample values.

From an x64/ARM64 compiler environment, run
`python tests/P53NativePsd.py run --arch x64 --out <fresh-directory>`; Linux may
add `--sanitize`. `replay <directory>` verifies raw artifacts without executing
their binaries. `compare <directories...> --out <file>` additionally compares
all contract observations and external-oracle outputs exactly across targets.
