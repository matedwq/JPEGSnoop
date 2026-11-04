"""Verify codec fallback, vcpkg runtime staging and isolated MFC wiring."""
from pathlib import Path
import json
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
module = (root / "source/HeifBuiltinDecoder.cpp").read_text(encoding="utf-8-sig")
heif = (root / "source/HeifAvifRecovery.cpp").read_text(encoding="utf-8-sig")
doc = (root / "source/JPEGsnoopDoc.cpp").read_text(encoding="utf-8-sig")
project = (root / "JPEGsnoop.vcxproj").read_text(encoding="utf-8-sig")
filters = (root / "JPEGsnoop.vcxproj.filters").read_text(encoding="utf-8-sig")
setup = (root / "Setup_Codecs.ps1").read_text(encoding="utf-8-sig")
manifest = json.loads((root / "vcpkg.json").read_text(encoding="utf-8"))

assert 'status == "DECODE_OK"' in heif
assert 'DecodeWithBuiltin(path)' in heif
assert 'if (status == "DECODE_OK")' in heif  # WIC takes priority.
assert 'std::string* backend' in heif
assert 'decoded = modernheif::VerifyImage(image.path, &decodeBackend)' in doc
assert 'decode_backend' in doc and 'Image Automatic Repair' not in module
assert 'LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR' in module
assert 'codecs\\\\libheif.dll' in module
assert 'heif_context_read_from_reader' in module  # 64-bit Unicode streaming
assert 'heif_decode_image' in module
assert 'heif_context_set_maximum_image_size_limit' in module
assert 'no old JPEG' not in module
assert 'CopyBundledHeifCodecs' in project
assert 'libheif.dll' in setup and 'Copy-Item' in setup
assert 'does NOT install Microsoft Store' in (root / "Setup_Codecs.cmd").read_text()
libheif = manifest["dependencies"][0]
assert libheif["name"] == "libheif"
assert libheif["default-features"] is False
assert sorted(libheif["features"]) == ["aom", "libde265"]

entries = [el for el in ET.parse(root / "JPEGsnoop.vcxproj").iter()
           if el.tag.endswith("ClCompile") and
           el.get("Include") == "source\\HeifBuiltinDecoder.cpp"]
assert len(entries) == 1
assert any(el.tag.endswith("PrecompiledHeader") and el.text == "NotUsing"
           for el in entries[0])
assert 'source\\HeifBuiltinDecoder.cpp' in filters
assert 'source\\HeifBuiltinDecoder.h' in project
assert 'source\\HeifBuiltinDecoder.h' in filters

print("Built-in HEIC/AVIF wiring: WIC-first, local-only DLL, isolated module, codec staging")
