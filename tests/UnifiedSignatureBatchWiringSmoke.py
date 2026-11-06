"""One shared index feeds every modern batch carver; old JPEG remains intact."""
from pathlib import Path
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
batch = (root / "source/JPEGsnoopDoc.cpp").read_text(encoding="utf-8-sig")
engine = (root / "source/UnifiedSignatureScanner.cpp").read_text(encoding="utf-8-sig")
resource = (root / "source/JPEGsnoop.rc").read_text(encoding="cp1252")
project = (root / "JPEGsnoop.vcxproj").read_text(encoding="utf-8-sig")
filters = (root / "JPEGsnoop.vcxproj.filters").read_text(encoding="utf-8-sig")

assert 'VALUE "FileVersion", "' in resource
assert '#include "UnifiedSignatureScanner.h"' in batch
assert "modernscan::ScanFile((LPCTSTR)file" in batch
assert 'indexed ? &signatureIndex : NULL' in batch
assert '"SCAN", indexed' in batch and '"DONE", indexed' in batch
assert '#endif // Experimental unified_signature_report.csv disabled in 1.8.6.5.' in batch
assert 'std::fflush(pool.unifiedReport)' in batch
assert 'L"wbx"' in batch
assert 'legacyDecoder->DoBatchFileProcess(0, false, pool.extractJpg' in batch
assert 'if (pool.extractJpg && status.m_size <= 0xFFFFFFFFULL)' not in batch
assert 'if (status.m_size <= 0xFFFFFFFFULL) runLegacy(0, 0);' in batch
assert 'modernjpeg::legacylarge::ForEachCandidateOffset(' in batch
assert '}, largeStats, signatureHints);' in batch
assert 'modernjpeg::legacylarge::BoundedSpanBytes(' in batch
assert '_report.txt' in batch
assert 'min(job->workers, 128u)' in batch

calls = (
    "modernjpeg::RecoverFile", "modernpng::CarveFile", "modernwebp::CarveFile",
    "moderntiff::CarveFile", "modernraw::CarveFile", "modernheif::CarveFile",
    "modernextra::CarveFile",
)
for call in calls:
    block = batch.split(call + "(", 1)[1].split(");", 1)[0]
    assert "signatureHints" in block, call

for filename, family in (
    ("JpegCarver", "Jpeg"), ("PngRecovery", "Png"),
    ("WebpRecovery", "Webp"), ("TiffDngRecovery", "Tiff"),
    ("CameraRawRecovery", "Raw"), ("HeifAvifRecovery", "Heif"),
    ("ExtraImageRecovery", "Extra"),
):
    cpp = (root / "source" / f"{filename}.cpp").read_text(encoding="utf-8-sig")
    header = (root / "source" / f"{filename}.h").read_text(encoding="utf-8-sig")
    assert f"modernscan::Family::{family}" in cpp
    assert "signatures->MayContain" in cpp
    assert "signatures->inputBytes != stats.inputBytes" in cpp
    assert "const modernscan::Index* signatures = nullptr" in header

for magic in ('"RIFF"', '"WEBP"', '"ftyp"', '"GIF8"',
              '"FUJIFILMCCD-RAW "', '"8BPS"', '"jP  "', '"JXL "'):
    assert magic in engine, magic
assert "kCapPerFamily = 1000000" in engine
assert "index.saturated[f] = true" in engine

assert 'source\\UnifiedSignatureScanner.cpp' in project
assert 'source\\UnifiedSignatureScanner.h' in project
assert 'source\\UnifiedSignatureScanner.cpp' in filters
entries = [e for e in ET.parse(root / "JPEGsnoop.vcxproj").iter()
           if e.tag.endswith("ClCompile") and
           e.attrib.get("Include") == "source\\UnifiedSignatureScanner.cpp"]
assert len(entries) == 1
assert any(x.tag.endswith("PrecompiledHeader") and x.text == "NotUsing"
           for x in entries[0])
print("Production unified index: seven families gated, legacy JPEG independent, CSV disabled")
