"""Source-level verification of RAW/Batch integration and frozen codec paths."""
from pathlib import Path
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
doc = (root / "source/JPEGsnoopDoc.cpp").read_text(encoding="utf-8-sig")
selector = (root / "source/FormatSelectDlg.cpp").read_text(encoding="utf-8-sig")
raw = (root / "source/CameraRawRecovery.cpp").read_text(encoding="utf-8-sig")
project = (root / "JPEGsnoop.vcxproj").read_text(encoding="utf-8-sig")
filter_xml = (root / "JPEGsnoop.vcxproj.filters").read_text(encoding="utf-8-sig")
resource = (root / "source/JPEGsnoop.rc").read_text(encoding="cp1252")

all_formats = ("NEF", "CR2", "ARW", "RAF", "ORF", "RW2", "PEF", "SRW", "CR3")
for name in all_formats:
    assert f'_T("{name}")' in selector
    assert f'"{name}"' in doc
assert '#include "CameraRawRecovery.h"' in doc
assert 'modernraw::CarveFile' in doc and 'InspectAndRepairCameraRaw' in doc
assert 'pool.job.autoRepair' in doc and 'camera_raw_integrity_report.csv' in doc
assert '.raw.txt' not in doc and '_RECOVERED' in doc
assert 'rawReportMutex' in doc and 'std::lock_guard<std::mutex>' in doc
assert 'std::vector<unsigned char> buffer(kBlock)' in raw
assert 'L"wbx"' in raw and 'L"wbx"' in doc
assert 'CODEC_UNAVAILABLE' in raw
assert 'source\\CameraRawRecovery.cpp' in project
assert 'source\\CameraRawRecovery.h' in project
assert 'source\\CameraRawRecovery.cpp' in filter_xml
entries = [e for e in ET.parse(root / "JPEGsnoop.vcxproj").iter()
           if e.tag.endswith("ClCompile") and
           e.attrib.get("Include") == "source\\CameraRawRecovery.cpp"]
assert len(entries) == 1
assert any(c.tag.endswith("PrecompiledHeader") and c.text == "NotUsing"
           for c in entries[0])
config = resource.split("IDD_SETTINGSDLG DIALOGEX", 1)[1].split("IDD_TERMSDLG DIALOGEX", 1)[0]
assert '"Processing Options"' not in config and '"Software Updates"' not in config
assert '"Report Settings"' in config and '"Help"' in config
print("Camera RAW/Batch wiring smoke passed: one-pass extraction, shared repair, no-overwrite")
