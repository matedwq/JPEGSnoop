"""Static Windows/MFC integration contract for independent ISO BMFF recovery."""
from pathlib import Path
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
doc = (root / "source/JPEGsnoopDoc.cpp").read_text(encoding="utf-8-sig")
selector = (root / "source/FormatSelectDlg.cpp").read_text(encoding="utf-8-sig")
module = (root / "source/HeifAvifRecovery.cpp").read_text(encoding="utf-8-sig")
project = (root / "JPEGsnoop.vcxproj").read_text(encoding="utf-8-sig")
filters = (root / "JPEGsnoop.vcxproj.filters").read_text(encoding="utf-8-sig")
resource = (root / "source/JPEGsnoop.rc").read_text(encoding="cp1252")

for format_name in ("HEIC", "HEIF", "AVIF"):
    assert f'_T("{format_name}")' in selector
    assert f'_T("{format_name}")' in doc
    assert f'"{format_name}"' in doc
    assert f'L"/{format_name}/"' not in module  # Folder is selected from signature.

assert '#include "HeifAvifRecovery.h"' in doc
assert "modernheif::CarveFile" in doc
assert "InspectAndRepairHeifAvif" in doc
assert "pool.job.autoRepair" in doc
assert "heif_avif_integrity_report.csv" in doc
assert ".heif.txt" not in doc
assert "_RECOVERED" in doc
assert "heifReportMutex" in doc
assert "std::lock_guard<std::mutex>" in doc
assert "std::vector<unsigned char> buffer(kBlock + 31)" in module
assert "L\"wbx\"" in module and "L\"wbx\"" in doc
assert "CODEC_UNAVAILABLE" in module
assert "source\\HeifAvifRecovery.cpp" in project
assert "source\\HeifAvifRecovery.h" in project
assert "source\\HeifAvifRecovery.cpp" in filters
entries = [e for e in ET.parse(root / "JPEGsnoop.vcxproj").iter()
           if e.tag.endswith("ClCompile") and
           e.attrib.get("Include") == "source\\HeifAvifRecovery.cpp"]
assert len(entries) == 1
assert any(e.tag.endswith("PrecompiledHeader") and e.text == "NotUsing"
           for e in entries[0])
assert 'VALUE "FileVersion", "1.8.6.5.2"' in resource
print("HEIC/HEIF/AVIF MFC wiring: separate module, format selection, repair, safe reports")
