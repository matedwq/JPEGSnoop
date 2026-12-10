"""Static verification that WebP is independently connected to MFC batch UI."""
import os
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
lib_dir = project / 'third_party' / 'libwebp' / 'lib'
if os.environ.get('VSCMD_ARG_TGT_ARCH', '').lower() == 'arm64':
    lib_dir = lib_dir / 'ARM64'
    assert (lib_dir / 'libsharpyuv.lib').is_file()
assert (lib_dir / 'libwebp.lib').is_file()
assert (lib_dir / 'libwebpdemux.lib').is_file()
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
assert 'safeexport::CopyRange(' in module
assert 'CODEC_UNAVAILABLE' in module
print('WebP Batch wiring smoke passed: format flag, no-overwrite, one repair checkbox')
