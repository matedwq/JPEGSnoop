# Native TIFF image-directory validation (P5.2)

This independent library extends the qualified P5.1 raster algorithms to every admitted visual IFD reachable through the main `NextIFD` chain and tag-330 SubIFDs. It does not modify product dispatch or remove the existing recovery fallback. All 106 P5.1 source/test/workflow files are pinned in `tests/P52Baseline.json` and checked byte-for-byte before and after qualification.

## Interface and coverage

`jpegsnoop::codecs::tiff_pages::validate_all(span, options)` returns a P5.1-style summary plus explicit per-IFD observations. Pages are listed in deterministic depth-first order: the current IFD, its SubIFD array in encoded order (including each child's `NextIFD` chain), then the current IFD's `NextIFD`. Main-chain membership is classified after traversal so a directory reached earlier through a SubIFD still has the correct role. Shared acyclic references are counted and decoded once. A gray DFS back edge proves a cycle and is rejected; traversal is iterative, with no recursive dependence on input depth.

Every page remains visible in the report, including unsupported pages and native decoder failures. The validator continues to check later admitted pages after an unsupported profile or an unclassified native error. `FULL_DECODE` requires successful complete output for every indexed image directory. A successful prefix cannot qualify a complete container. Reduced-resolution images, thumbnails and masks reached through these public image-directory edges are not skipped.

The summary's frame count means unique reachable image IFDs, not animation duration or presentation order. TIFF has no declared overall object extent. The result records supplied bytes and returned raster bytes; it does not claim that arbitrary metadata or padding bytes were semantically consumed. Exif/GPS/interoperability pointers are metadata, not additional visual pages in this interface. The API does not scan arbitrary embedded files, MakerNotes or private metadata for hidden images.

Known private image data prevents a complete result: Photoshop resource/layer payload tags 34377/37724 and unrecognized fields with typed IFD/IFD8 pointers retain `STRUCTURE_ONLY/PARTIAL_IMAGE_COVERAGE` after all public IFDs decode. This is conservative even when a particular Photoshop resource block contains metadata only. Unrecognized ordinary metadata tags/types may be ignored, consistent with a bounded raster validator rather than a universal metadata-conformance checker.

## Classification

| Observation | Result |
|---|---|
| All reachable admitted IFDs decode; no known untraversed image payload | `FULL_DECODE/NONE` |
| Caller requests directory indexing without pixels | `STRUCTURE_ONLY/STRUCTURE_REQUESTED` |
| Known private image payload remains after public pages decode | `STRUCTURE_ONLY/PARTIAL_IMAGE_COVERAGE` |
| Unsupported compression/profile, unqualified null SubIFD slot/type, or future BigTIFF offset representation | `CODEC_UNAVAILABLE/UNSUPPORTED_VARIANT` |
| An explicit input/raster/work/graph budget excludes the input | `CODEC_UNAVAILABLE/LIMIT_EXCEEDED` |
| Original decoder throws its combined unsupported/invalid/limit exception | `CODEC_UNAVAILABLE/UPSTREAM_REJECTION_UNCLASSIFIED` |
| Required physical range is outside the span, count multiplication overflows, duplicate tags, zero dimensions/entry count, missing first IFD, or graph cycle | `DECODE_FAILED/MALFORMED_STRUCTURE` |

The original raster decoder deliberately does not provide a complete error taxonomy. An entropy error observed only through that generic exception stays inconclusive for recovery, even if a constructed test deliberately corrupts entropy. Missing or nonstandard raster dimensions also remain unsupported instead of silently removing an IFD from the declared page count. Allocation failure is `CODEC_UNAVAILABLE/RESOURCE_UNAVAILABLE`; unprocessed pages remain explicitly incomplete.

## Bounded profile

The maximum admitted input is 256 MiB. Each BGRA raster is at most 256 MiB, and aggregate returned raster work is at most 512 MiB. At most 4,096 unique image directories, 4,096 entries in one directory, 65,536 entries overall, and 16,384 image-directory edges are admitted. Callers may lower each nonzero limit but cannot increase it. The graph is indexed before any page decode, then one raster at a time is released between calls. These limits do not promise a process-wide peak-memory or wall-time bound; native TIFF block/profile limits from P5.1 still apply.

Classic TIFF and BigTIFF, both byte orders, are supported within that input size. SubIFD offsets accept LONG/IFD and, for BigTIFF, LONG8/IFD8. LONG8 SubIFDs are a bounded interoperability extension. Null SubIFD array slots are currently excluded without asserting malformedness. The selected raster decoder retains its existing even-IFD alignment acceptance; strict eight-byte BigTIFF layout conformance is not newly claimed.

The underlying TIFF profile remains unchanged: supported strip/tile arrangements, raw/PackBits/LZW/DEFLATE, baseline JPEG and CCITT variants, supported unsigned samples/color models/alpha/orientations. BigTIFF syntax does not expand the input bound. OJPEG, unsupported DNG/RAW color/sample models, other compression, signed/float samples and unqualified transform variants remain fallback cases.

## Exact source adaptation

`SelectedTiff.cpp` is the pinned author's original `src/tiff.cpp`, with exactly two replacements: a new `decode_tiff_selected` function name and explicit offset argument, and use of that offset instead of reading the first IFD offset from the header. No raster algorithm, rounding, data table, error check, include or original byte outside these replacements is changed. The original P5.1 `upstream/tiff.cpp` is retained unchanged. `selected-ifd.patch` and `PROVENANCE.json` identify both byte sequences and the original Git blob; the original MIT license and BSD notices remain in the parent directory.

The input header is never rewritten to select a page. The regression corpus deliberately includes strip data that aliases original header bytes; header rewriting would change those pixels. A separate symbol also avoids substituting the first-page behavior used by the qualified P5.1 API.

## Qualification recipe

`python tests/P52TiffPages.py run --out <fresh-directory> --arch x64 --scalar --sanitize` builds separate foundation and TIFF-page static archives, executes the native contract suite under non-recovering UBSan, and replays raw output/hashes. On Windows, run from the corresponding x64/ARM64 MSVC developer environment without `--sanitize`. The library and new tests use C++20, strict floating point, and warnings as errors for newly authored code. The test CLI uses a wide Windows entry point for Unicode file paths; the library itself has no file/OS calls.

The contract suite has 48 cases, 8,393 independently specified exact pixels, and 3,106 truncated prefixes of four complete mixed-compression TIFFs. It includes both byte orders and directory sizes, SubIFD trees/chains, shared DAG nodes, eight orientations, JPEG/DEFLATE later pages, late failures, known private payloads, and each policy limit. Actual 4,096-page chains and 4,096-deep SubIFD graphs exercise the hard admitted boundary, followed by a 4,097-directory exclusion. Six unchanged P5.1 TIFF suites run again; first-page TIFF calls are routed to the selected-IFD implementation with a test-only shim. No upstream expectation is relaxed.

`replay` validates raw JSON, logs, archive bytes/hashes, exact frozen sources and Windows PE32+ machine/import tables. `compare` requires exact graph/pixel observations across configurations, with no tolerance/masking. Windows and ARM64 qualification requires actual CI results; a portable build alone is not a native Windows or ARM64 result. This recipe is independent library qualification, not product-level TIFF fallback equivalence.

## Format references

- TIFF 6.0, Aldus specification: <https://www.itu.int/itudoc/itu-t/com16/tiff-fx/docs/tiff6.pdf>
- LibTIFF BigTIFF design: <https://libtiff.gitlab.io/libtiff/specification/bigtiff.html>
- LibTIFF multi-page/SubIFD chains and trees: <https://libtiff.gitlab.io/libtiff/multi_page.html>

No source from LibTIFF or an external decoder is incorporated into the library. These documents establish container semantics; the reused native raster implementation is identified in the provenance manifest.
