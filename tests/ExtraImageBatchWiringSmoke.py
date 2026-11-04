"""Checks the independent extra-image MFC Batch integration."""
from pathlib import Path
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
doc = (root / "source/JPEGsnoopDoc.cpp").read_text(encoding="utf-8-sig")
selector = (root / "source/FormatSelectDlg.cpp").read_text(encoding="utf-8-sig")
module = (root / "source/ExtraImageRecovery.cpp").read_text(encoding="utf-8-sig")
project = (root / "JPEGsnoop.vcxproj").read_text(encoding="utf-8-sig")
filters = (root / "JPEGsnoop.vcxproj.filters").read_text(encoding="utf-8-sig")
resource = (root / "source/JPEGsnoop.rc").read_text(encoding="cp1252")

for fmt in ("GIF", "BMP", "PSD", "PSB", "JP2", "J2K", "JXL"):
    assert f'_T("{fmt}")' in selector
    assert f'_T("{fmt}")' in doc
    assert f'"{fmt}"' in doc
assert '#include "ExtraImageRecovery.h"' in doc
assert "modernextra::CarveFile" in doc
assert "InspectAndRepairExtraImage" in doc
assert "pool.job.autoRepair" in doc
assert "extra_image_integrity_report.csv" in doc
assert ".extra.txt" not in doc and "_RECOVERED" in doc
assert "extraReportMutex" in doc and "std::lock_guard<std::mutex>" in doc
assert "std::vector<unsigned char> buffer(kBlock + 31)" in module
assert "L\"wbx\"" in module and "L\"wbx\"" in doc
assert "APPEND_MISSING_GIF_TRAILER" in module
assert "FIX_BMP_FILESIZE" in module
assert "CODEC_UNAVAILABLE" in module
assert "source\\ExtraImageRecovery.cpp" in project
assert "source\\ExtraImageRecovery.h" in project
assert "source\\ExtraImageRecovery.cpp" in filters
entries = [e for e in ET.parse(root / "JPEGsnoop.vcxproj").iter()
           if e.tag.endswith("ClCompile") and
           e.attrib.get("Include") == "source\\ExtraImageRecovery.cpp"]
assert len(entries) == 1
assert any(e.tag.endswith("PrecompiledHeader") and e.text == "NotUsing"
           for e in entries[0])
assert 'VALUE "FileVersion", "1.8.6.5.2"' in resource
print("Seven extra image formats: selection, quiet source reports, repair and MFC wiring passed")
