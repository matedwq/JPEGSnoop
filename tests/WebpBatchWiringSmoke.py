"""Static verification that WebP is independently connected to MFC batch UI."""
from pathlib import Path

project = Path(__file__).resolve().parents[1]
source = (project / "source" / "JPEGsnoopDoc.cpp").read_text(encoding="utf-8-sig")
selector = (project / "source" / "FormatSelectDlg.cpp").read_text(encoding="utf-8-sig")
vcxproj = (project / "JPEGsnoop.vcxproj").read_text(encoding="utf-8-sig")
module = (project / "source" / "WebpRecovery.cpp").read_text(encoding="utf-8-sig")

assert '_T("WEBP")' in selector
assert 'source\\WebpRecovery.cpp' in vcxproj
assert 'source\\WebpRecovery.h' in vcxproj
assert '<PrecompiledHeader>NotUsing</PrecompiledHeader>' in vcxproj
assert 'WEBP_BUNDLED_CODEC' in vcxproj
assert 'libwebpdemux.lib;libwebp.lib' in vcxproj
assert (project / 'third_party' / 'libwebp' / 'lib' / 'libwebp.lib').is_file()
assert (project / 'third_party' / 'libwebp' / 'lib' / 'libwebpdemux.lib').is_file()
assert '#include "WebpRecovery.h"' in source
assert 'formats.Find(_T(",WEBP,"))' in source
assert 'pool.extractWebp = !job->repairExisting' in source
assert 'if (pool.extractWebp)' in source
assert 'modernwebp::CarveFile' in source
assert 'pool.job.autoRepair, webpStats' in source
assert 'InspectAndRepairWebp' in source
assert 'WEBP_RECOVERED' in source and '\\WEBP\\' in source
assert 'webp_integrity_report.csv' in source
assert 'wbx' in source and 'wbx' in module
assert 'std::vector<unsigned char> buffer(kStep)' in module
assert 'CODEC_UNAVAILABLE' in module
print('WebP Batch wiring smoke passed: format flag, no-overwrite, one repair checkbox')
