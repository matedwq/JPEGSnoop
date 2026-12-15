# Native forensic analysis archive

This prospective P3.4 component moves the existing forensic JPEG, scan, PSD,
signature, and TIFF export code into a C++23 static archive. It uses explicit
options, analysis state, a bounded random-access input, an analysis log, a
read-only signature database, and optional owner callbacks. It has no MFC or
ATL classes, headers, object layout, message loop, or emulated application.

`DecodeContext` supplies the lifetime-bound dependencies. Status and diagnostic
messages return through `DecodeHost`; signature submission returns a typed
payload to its owner. `SignatureDatabase` owns the immutable signature table
and an explicit, separately tested persistence interface. `NativeWindow` and
`AnalysisLog` are the independently qualified P3.3/P3.2 components.

The port preserves the original report text, colored line ordering, signature
calculation, JPEG scan arithmetic, PSD report behavior, eight preview channels,
and TIFF sample ordering. Native raster storage preserves the admitted 40-byte
bottom-up BGRX bitmap header. Rendering, window layout, clipboard, menus, and
dialog ownership belong to the frontend. Their visual qualification is separate.
The preserved drawing methods in `PreviewDrawing.migration.txt` are migration
material; they are not compiled into this archive.

## Qualification

`tests/P34NativeForensic.py` builds the actual static library and a console
observer. On Windows it also builds the frozen full MFC project at
`a3b71686340c479512bf4e1a47ba5fc873fcc6d7`, changing only test startup and adding
the same observer. Original parser, configuration, database, raster and file
implementations remain intact in that oracle.

The prospective gate covers 89 forensic scenarios and 24 TIFF exports:

* Baseline subsampling variants, progressive and gray JPEGs, non-MCU geometry,
  an embedded JPEG, a truncated JPEG, a comment segment, raw and PackBits PSD,
  non-image input and the 48 adopted P1.4 YCC fixture definitions. The empty
  input exercises the real legacy `CJPEGsnoopCore` and native `AnalysisSession`
  owners, which deliberately do not bind or decode a zero-length file.
* Complete serialized UTF-16 report lines and colors, six summary strings,
  extraction endpoints, decoder status, YCC planes and all eight full raster
  headers and pixel buffers; no byte or text masks.
* RGB and YCbCr TIFF, 8/16-bit samples, three geometries, supplied bytes and the
  legacy diagnostic gradient, with independent IFD and sample-byte checks.
* Invalid TIFF requests rejected before writing, callback write failure, and
  reuse after a failed write.
* Linux non-recovering UBSan, native Windows AMD64 and ARM64, frozen-source and
  actual archive/executable hash checks, PE machine/import checks, regenerated
  fixture bytes, and exact cross-platform raw observations.

No product integration, final user-interface parity, release qualification,
or performance improvement is claimed by this prospective gate. The existing
product remains on its qualified implementation until integration passes.
DICOM code and its immutable table are compiled, but the product's disabled
`SUPPORT_DICOM` feature remains disabled; a DICOM runtime claim needs its own
functional qualification. Final recovery and corrupt-input qualification is a
later gate and must retain all established size and cancellation constraints.

## Source changes

`Provenance.json` identifies the exact original source blobs. The main changes
are standard strings and fixed-width integer types, explicit context and log
callbacks, native raster ownership, native random-access input, and the stream
callback for TIFF output. No new image decoding algorithm replaces the original
forensic arithmetic in this component. Native codec validation lives separately
in `source/native_codecs`.

Undefined zero-length 32-bit Huffman mask shifts found by UBSan are now explicit
zero results. Decoder subobjects and TIFF temporary buffers have proper array
or unique ownership. These corrections remain subject to the actual MFC output
comparison. Original copyright and GPL-2.0-or-later terms remain applicable.
