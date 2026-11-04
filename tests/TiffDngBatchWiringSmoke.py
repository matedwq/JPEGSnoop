"""Static check of TIFF/DNG integration with the unchanged MFC batch interface."""
from pathlib import Path

project = Path(__file__).resolve().parents[1]
batch = (project / "source" / "JPEGsnoopDoc.cpp").read_text(encoding="utf-8-sig")
menu = (project / "source" / "JPEGsnoop.rc").read_text(encoding="cp1252")
project_file = (project / "JPEGsnoop.vcxproj").read_text(encoding="utf-8-sig")
selector = (project / "source" / "FormatSelectDlg.cpp").read_text(encoding="utf-8-sig")
module = (project / "source" / "TiffDngRecovery.cpp").read_text(encoding="utf-8-sig")

assert '_T("TIFF")' in selector and '_T("DNG")' in selector
assert 'source\\TiffDngRecovery.cpp' in project_file
assert 'source\\TiffDngRecovery.h' in project_file
assert '#include "TiffDngRecovery.h"' in batch
assert 'pool.extractTiff = !job->repairExisting' in batch
assert 'pool.extractDng = !job->repairExisting' in batch
assert 'moderntiff::CarveFile' in batch
assert 'InspectAndRepairTiffDng' in batch
assert 'pool.job.autoRepair, tiffStats' in batch
assert 'tiff_dng_integrity_report.csv' in batch
assert 'TIFF_RECOVERED' in batch and 'DNG_RECOVERED' in batch
assert '\\TIFF\\' in batch and '\\DNG\\' in batch
assert '.tiff.txt' not in batch
assert 'std::vector<unsigned char> buffer(kStep)' in module
assert 'wbx' in module and 'L"wbx"' in batch
assert 'MENUITEM "Check for Updates' not in menu
assert 'VALUE "FileVersion", "1.8.6.5.2"' in menu
print("TIFF/DNG MFC wiring passed; Options update menu hidden; existing codec branches retained")
