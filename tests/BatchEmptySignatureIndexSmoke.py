"""Alpha 1.8.6.5.5a: adaptive empty-family skipping is fail-open."""
from pathlib import Path

root = Path(__file__).resolve().parent.parent
doc = (root / "source/JPEGsnoopDoc.cpp").read_text(encoding="utf-8-sig")
index = (root / "source/UnifiedSignatureScanner.h").read_text(encoding="utf-8-sig")
scanner = (root / "source/UnifiedSignatureScanner.cpp").read_text(encoding="utf-8-sig")

assert 'selectedFamilies >= 4 ?' in doc
assert '512ULL * 1024' in doc
assert 'selectedFamilies >= 3 ?' in doc
assert '1024ULL * 1024 : 8ULL * 1024 * 1024' in doc
assert 'return !signatureHints || signatureHints->HasCandidates(family);' in doc
assert 'indexed ? &signatureIndex : NULL' in doc  # Full scan on index failure.

families = ("Png", "Webp", "Tiff", "Raw", "Heif", "Extra")
for family in families:
    assert f'hasCandidates(modernscan::Family::{family})' in doc, family
assert 'hasCandidates(modernscan::Family::Jpeg)' not in doc
assert 'legacyDecoder->DoBatchFileProcess(0, false, pool.extractJpg' in doc
assert 'modernjpeg::RecoverFile((LPCTSTR)file' in doc

assert 'if (saturated[f]) return true;' in index
assert 'return saturated[f] || !offsets[f].empty();' in index
assert 'blockBits[f][static_cast<std::size_t>(byte)]' in index
assert 'const auto first = std::lower_bound(hits.begin(), hits.end(), start);' in index
assert 'index.blockBits[f].clear();' in scanner
print("Batch alpha 5.5: adaptive index, six safe empty-family gates, both JPEG engines preserved")
