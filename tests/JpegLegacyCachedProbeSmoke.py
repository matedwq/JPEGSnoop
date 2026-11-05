"""Ensure the legacy SOI shortcut and one-file Batch profile stay conservative."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
scanner = (ROOT / "source/WindowBuf.cpp").read_text(encoding="utf-8")
helper = (ROOT / "source/LegacyScanFast.h").read_text(encoding="utf-8")
batch = (ROOT / "source/JPEGsnoopDoc.cpp").read_text(encoding="utf-8")
test = (ROOT / "tests/JpegLegacySignatureSearchSmoke.cpp").read_text(encoding="utf-8")

assert "MatchCachedJpegSoi" in helper
assert "position < start || length < 3" in helper
assert "offset > length - 3" in helper
assert "m_nOverlayNum == 0 && m_pBufFile && m_bBufOK" in scanner
assert "modernjpeg::MatchCachedJpegSoi" in scanner
assert "if (cachedSoiProbe)" in scanner
assert "} else if (nSearchLen == 4)" in scanner
assert "m_pStatBar == NULL" in scanner
assert "const Result cached = search(" in test
assert "original.bufferOk == cached.bufferOk" in test

# The new columns belong to the SAME per-run manifest, with identical
# ordering for its header, input rows and final totals.
for column in ("legacy_initial_ms", "legacy_search_ms", "legacy_parse_ms",
               "legacy_export_ms", "legacy_log_ms", "legacy_search_calls",
               "legacy_parse_calls", "legacy_signature_skip_bytes"):
    assert column in batch, column
assert "std::to_string(perf.legacySearchCalls)" in batch
assert "std::to_string(pool.legacySearchCalls)" in batch
assert "std::to_string(perf.legacySignatureSkipBytes)" in batch
assert "std::to_string(pool.legacySignatureSkipBytes)" in batch
assert "legacyDecoder->DoBatchFileProcess(0, false, pool.extractJpg" in batch
print("Legacy cached SOI and Batch stage profiling wiring: PASS")
