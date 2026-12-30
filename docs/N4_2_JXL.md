# N4.2 · JPEG XL in 1.8.6.9.8

The pinned viewer core includes the JPEG XL source closure and the upstream
license in source/native_media. NativeMediaSources.py checks its identity.
Only the Linux conformance test and offline vector generator use libjxl.

The application handles raw codestreams, jxlc and ordered jxlp fragments.
It enforces the final fragment flag, source bounds and unique codestream
before opening playback. Each frame must complete at the oriented size.
Frame, work and retained-canvas budgets apply before playback. Only the
first canvas is retained for supplementary Win32 display. The complete
sequence, timing and loop count are available to the capture probe. An
undecoded separate preview prevents full coverage. A late error discards
all frames. An unclassified viewer exception retains its unavailable status.

The 20 original vectors in N42JxlStreams.json come from N42JxlOracle.cpp
compiled with GENERATE_JXL and libjxl 0.11.2 on Debian. Cases exercise
Modular and VarDCT, 8 and 16 bits, grayscale and RGB with and without
alpha, all orientations, a cropped overwrite and alpha blend, and finite
and indefinite playback. Four serializations give 80 documents, 128
canvases and 284,544 pixels. There are 52 negative cases including four
late entropy errors. The existing raw .jxl recovery label remains partial.
Every extracted file and unmodified host is checked, along with the
forensic log and flipped DIB rows. The display path does not transcode.

## Independent pixel check

Decode coalesced, straight RGBA to float with libjxl, before any 8-bit
dithering. Clip to the display range and round to nearest. Require exact
Modular and alpha codes. N42JxlReference.json records SHA-256 of both
quantized rasters from Debian libjxl 0.7.0 and 0.11.2 per vector. It
retains the two original float values at every differing position.
Of 284,544 original channel samples, 15 VarDCT color components straddle
a rounding boundary. At those positions require an exact match to one
of the independent values and a distance to each float of at most half a
display step plus 2^-15 in normalized sRGB. The latter is a project
precision bound for floating reconstruction and transfer conversion.
No other differences from the frozen pair are allowed. A separate live
libjxl reconstruction checks all four serializations against this precision
bound in addition to both frozen hashes. All native outputs, including
those boundary positions, must agree byte for byte across three lanes.
No tolerance applies to extraction, metadata, alpha, timing or repair.
