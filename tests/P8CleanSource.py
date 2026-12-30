#!/usr/bin/env python3
"""Prepare a clean native source tree from actual MSVC compile/header evidence.

Preparation is not a release gate. The resulting source tree must itself build
on both target architectures, and its exact executable must pass final tests.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import ntpath
from pathlib import Path, PurePosixPath
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]

# These are build inputs not reported by the C/C++ dependency scanner. Keep
# each reason explicit; do not include whole historical directories.
BUILD_INPUTS = {
    'BuildNativeProduct.ps1': 'public native build entry',
    'Restore_WebP.ps1': 'preserved static fallback restoration',
    'source/native_ui/CMakeLists.txt': 'complete native product target',
    'source/native_runtime/CMakeLists.txt': 'recovery/runtime target composition',
    'source/native_app/CMakeLists.txt': 'native configuration target',
    'source/native_forensic/CMakeLists.txt': 'forensic and random-access targets',
    'source/native_codecs/CMakeLists.txt': 'native codec target',
    'source/native_codecs/tiff_pages/CMakeLists.txt': 'TIFF page target',
    'source/native_codecs/psd/CMakeLists.txt': 'PSD target',
    'source/native_media/CMakeLists.txt': 'native media adapter target',
    'source/native_media/Sources.cmake': 'exact media decoder inputs',
    'source/build-tools/NativeUiResourceGenerator.cpp': 'host resource generator',
    'source/build-tools/NativeUiResourceGenerator.vcxproj': 'host tool build',
    'source/native_ui/NativeResourceData.h': 'embedded original resource payloads',
    'source/native_ui/ResourceOrigins.json': 'embedded resource identity and provenance',
    'res/NativeJPEGsnoop.manifest': 'embedded Windows activation manifest',
    'third_party/libwebp/lib/libwebp.lib.gz': 'original compressed AMD64 static fallback',
    'third_party/libwebp/lib/libwebpdemux.lib': 'original AMD64 demux fallback',
}
NOTICES = (
    'LICENSE.txt',
    'source/native_codecs/LICENSE',
    'source/native_media/LICENSE',
    'source/native_media/PROVENANCE.json',
    'source/native_codecs/THIRD_PARTY_NOTICES.txt',
    'source/native_codecs/PROVENANCE.json',
    'source/native_codecs/patches/arm64-portability.patch',
    'source/native_codecs/patches/originals/build_architecture.hpp',
    'source/native_codecs/patches/originals/jpeg_idct.cpp',
    'source/native_codecs/patches/png-crc-table.patch',
    'source/native_codecs/patches/originals/png.cpp',
    'source/native_codecs/patches/originals/webp_container.cpp',
    'source/native_codecs/patches/originals/webp_container.hpp',
    'source/native_codecs/patches/originals/webp_lossless.cpp',
    'source/native_codecs/patches/originals/webp_vp8.cpp',
    'source/native_codecs/patches/originals/webp_vp8.hpp',
    'source/native_codecs/patches/originals/webp_vp8_color.cpp',
    'source/native_codecs/patches/webp_container.cpp.patch',
    'source/native_codecs/patches/webp_container.hpp.patch',
    'source/native_codecs/patches/webp_lossless.cpp.patch',
    'source/native_codecs/patches/webp_vp8.cpp.patch',
    'source/native_codecs/patches/webp_vp8.hpp.patch',
    'source/native_codecs/patches/webp_vp8_color.cpp.patch',
    'source/native_codecs/patches/jpeg.cpp.patch',
    'source/native_codecs/patches/originals/jpeg.cpp',
    'source/native_codecs/patches/jpeg.hpp.patch',
    'source/native_codecs/patches/originals/jpeg.hpp',
    'source/native_codecs/patches/apng.cpp.patch',
    'source/native_codecs/patches/originals/apng.cpp',
    'source/native_codecs/patches/apng.hpp.patch',
    'source/native_codecs/patches/originals/apng.hpp',
    'source/native_codecs/patches/png.hpp.patch',
    'source/native_codecs/patches/originals/png.hpp',
    'source/native_codecs/patches/deflate-stored-block.patch',
    'source/native_codecs/patches/originals/deflate.cpp',
    'source/native_codecs/patches/gif.cpp.patch',
    'source/native_codecs/patches/originals/gif.cpp',
    'source/native_codecs/patches/gif.hpp.patch',
    'source/native_codecs/patches/originals/gif.hpp',
    'source/native_codecs/tiff_pages/PROVENANCE.json',
    'source/native_codecs/psd/PROVENANCE.json',
    'source/native_forensic/Provenance.json',
    'third_party/libwebp/COPYING',
    'third_party/libwebp/PATENTS',
    'third_party/libwebp/README.md',
)


def info(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')


def normalized(path):
    return ntpath.normpath(path).replace('\\', '/')


def relative(path, root):
    path, root = normalized(path), normalized(root).rstrip('/')
    assert path.casefold().startswith(root.casefold() + '/'), ('outside source checkout', path, root)
    name = path[len(root) + 1:]
    assert name and not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts
    return name


def compiler_closure(compiler, dependency_text):
    assert compiler
    roots = {normalized(row['file']).rsplit('/source/', 1)[0]
             for row in compiler if '/source/' in normalized(row['file'])}
    assert len(roots) == 1, ('ambiguous source roots', roots)
    root = roots.pop()
    build_dirs = {normalized(row['directory']) for row in compiler}
    assert len(build_dirs) == 1
    directory = build_dirs.pop()
    sdk_roots = set()
    for row in compiler:
        tool = re.match(r'^"([^"]+)"\s', row['command'])
        assert tool, ('unrecognized compiler command', row['file'])
        tool = normalized(tool[1])
        msvc = re.fullmatch(r'(.*?/VC/Tools/MSVC/[^/]+)/bin/Host[^/]+/[^/]+/cl\.exe', tool, re.I)
        sdk = re.fullmatch(r'(.*?/Windows Kits/10)/bin/([^/]+)/[^/]+/rc\.exe', tool, re.I)
        assert msvc or sdk, ('undeclared compiler toolchain', tool)
        if msvc: sdk_roots.add(msvc[1] + '/include')
        if sdk: sdk_roots.add(sdk[1] + '/include/' + sdk[2])
    assert len(sdk_roots) == 2, ('ambiguous MSVC/Windows SDK roots', sdk_roots)
    units = {relative(row['file'], root) for row in compiler}
    assert len({normalized(row['output']) for row in compiler}) == len(compiler)
    assert all(name.startswith('source/') for name in units)
    headers, external = set(), set()
    blocks = 0
    for line in dependency_text.splitlines():
        if not line.strip():
            continue
        if not line.startswith('    '):
            assert re.search(r': #deps \d+, deps mtime \d+ \(VALID\)$', line), line
            blocks += 1
            continue
        filename = normalized(ntpath.join(directory, line.strip()))
        if filename.casefold().startswith(root.casefold() + '/'):
            headers.add(relative(filename, root))
        else:
            assert any(filename.casefold().startswith(prefix.casefold() + '/')
                       for prefix in sdk_roots), ('external non-SDK dependency', filename)
            external.add(filename)
    assert blocks > 40 and headers and len(units) > 40
    return {'translation_units': sorted(units), 'compile_invocations': len(compiler),
            'headers': sorted(headers),
            'external_sdk_headers': sorted(external), 'sdk_include_roots': sorted(sdk_roots),
            'dependency_blocks': blocks}


def evidence(path):
    names = ('report.json', 'OFF-compiler.json', 'OFF-dependencies.txt', 'sources.json')
    if path.is_dir():
        assert all((path / name).is_file() and not (path / name).is_symlink() for name in names)
        payloads = {name: (path / name).read_bytes() for name in names}
        archive_identity = None
    else:
        with zipfile.ZipFile(path) as archive:
            payloads = {name: archive.read(name) for name in names}
        archive_identity = info(path.read_bytes())
    report = json.loads(payloads['report.json'])
    # Earlier profiling attempts can still establish the unchanged OFF
    # compiler/header closure. Their failed runtime verdict is retained.
    compiler_raw = payloads['OFF-compiler.json']
    dependencies = payloads['OFF-dependencies.txt']
    sources = json.loads(payloads['sources.json'])
    closure = compiler_closure(json.loads(compiler_raw), dependencies.decode('utf-8-sig'))
    for name in closure['translation_units'] + closure['headers']:
        assert name in sources, ('untracked build source', name)
    return {'arch': report['arch'], 'source_commit': report['commit'],
            'runtime_verdict': report['status'], 'archive': archive_identity,
            'retained_input_files': {name: info(raw) for name, raw in payloads.items()},
            'compiler': info(compiler_raw), 'dependencies': info(dependencies),
            'source_identity': {name: sources[name] for name in sorted(set(
                closure['translation_units'] + closure['headers']))}, **closure}


def readme(version):
    return f'''# JPEGsnoop {version}

JPEGsnoop analyzes image structure and metadata and recovers recognized image
and video byte ranges from files. Windows AMD64 and ARM64 releases each contain
one portable EXE. The runtime does not require MFC, ATL or a separate C++ runtime
installation.

## Features

- JPEG marker, metadata, quantization, scan and compression-signature analysis.
- Image previews, channel views, zoom, overlays and JPEG/TIFF/report export.
- Both preserved JPEG recovery engines, automatic and standalone JPEG repair.
- Image, RAW, HEIF/AVIF and video container recovery, with bounded source reads.
- Batch processing with 1–128 workers, filters, size limits, progress and Stop.
- Compatible saved settings and local signature database; offline operation.

Container recovery preserves source bytes. It does not imply native pixel
decoding of every contained codec. Qualified bounded native decoders are used
where their coverage permits; the preserved Windows/static WebP verification
fallbacks remain for other accepted inputs.

## Build

Use Visual Studio 2026 with the v145 C++ toolset, Windows SDK, CMake and Ninja.
Open Developer PowerShell for the target architecture and run:

```powershell
.\\Restore_WebP.ps1 -Platform x64
.\\BuildNativeProduct.ps1 -Platform x64 -OutputDirectory .\\out\\x64
```

For a native ARM64 build, run the same commands in ARM64 Developer PowerShell
with `-Platform ARM64` and an ARM64 output directory. The original AMD64 WebP
archive is bundled. ARM64 restoration downloads the pinned WebP 1.6.0 source,
checks its SHA-256, and builds static libraries. This build-time restoration
does not add a network dependency to the delivered EXE.

The default Release build uses static CRT and link-time optimization. The
release qualification archive retains the separate fresh profile-guided build,
its source and binary identities, and the final validation evidence. Test
programs and development history are kept in the archive branch.

## License

JPEGsnoop retains its GNU GPL licensing and original copyright notices.
See `LICENSE.txt`. Native codec and preserved fallback notices remain beside
their source. Fork maintenance: **matedwq**.
'''


def prepare(paths, out, version):
    assert len(paths) == 2
    definitions = (ROOT / 'source/native_forensic/Definitions.h').read_text(encoding='utf-8-sig')
    assert re.search(r'^#define\s+VERSION_STR\s+L"' + re.escape(version) + '"$', definitions, re.M)
    resources = (ROOT / 'source/NativeJPEGsnoop.rc').read_text(encoding='utf-8-sig')
    for field in ('FILEVERSION', 'PRODUCTVERSION'):
        assert re.search(r'^\s*' + field + r'\s+' + re.escape(version.replace('.', ',')) + r'\s*$', resources, re.M)
    for field in ('FileVersion', 'ProductVersion'):
        assert 'VALUE "' + field + '", "' + version + '"' in resources
    inputs = [evidence(path) for path in paths]
    assert {row['arch'] for row in inputs} == {'x64', 'ARM64'}
    tracked = set(subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')) - {''}
    reasons = {name: [reason] for name, reason in BUILD_INPUTS.items()}
    for name in NOTICES:
        reasons.setdefault(name, []).append('license or source provenance')
    for row in inputs:
        for kind in ('translation_units', 'headers'):
            for name in row[kind]:
                reasons.setdefault(name, []).append(row['arch'] + ' actual ' + kind)
    assert set(reasons) <= tracked, sorted(set(reasons) - tracked)
    assert not out.exists(), 'refuse to replace an existing prepared tree'
    out.mkdir(parents=True)
    source = out / 'source'; source.mkdir()
    manifest = {}
    for name, why in sorted(reasons.items()):
        raw = (ROOT / name).read_bytes()
        target = source / name; target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        manifest[name] = {**info(raw), 'reasons': why}
    generated = {
        'README.md': readme(version),
        '.gitignore': '/_native_product/\n/_webp_arm64/\n/out/\n/third_party/libwebp/lib/ARM64/\n/third_party/libwebp/lib/libwebp.lib\n',
    }
    for name, text in generated.items():
        raw = text.encode(); (source / name).write_bytes(raw)
        manifest[name] = {**info(raw), 'reasons': ['clean release build documentation']}
    report = {'status': 'PREPARED_NOT_QUALIFIED', 'release_ready': False, 'version': version,
              'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'closure_evidence': inputs, 'files': manifest,
              'removed_historical_files': sorted(tracked - set(manifest)),
              'required_next_gate': 'Build this exact clean tree on both architectures and qualify the exact resulting EXEs.'}
    save(out / 'manifest.json', report)
    archive_path = out / ('JPEGsnoop-' + version + '-source.zip')
    with zipfile.ZipFile(archive_path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(manifest):
            item = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            item.external_attr = 0o100644 << 16
            archive.writestr(item, (source / name).read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    verify(out)
    print(json.dumps({'status': report['status'], 'files': len(manifest),
                      'archive': info(archive_path.read_bytes()), 'path': str(archive_path)}))
    return report


def verify(out):
    report = json.loads((out / 'manifest.json').read_text())
    assert report['status'] == 'PREPARED_NOT_QUALIFIED' and not report['release_ready']
    source = out / 'source'
    actual = {p.relative_to(source).as_posix(): info(p.read_bytes()) for p in source.rglob('*') if p.is_file()}
    wanted = {name: {key: row[key] for key in ('bytes', 'sha256')} for name, row in report['files'].items()}
    assert actual == wanted
    assert all(not name.startswith(('tests/', 'docs/', '.github/')) for name in actual)
    with zipfile.ZipFile(out / ('JPEGsnoop-' + report['version'] + '-source.zip')) as archive:
        assert len(archive.namelist()) == len(set(archive.namelist()))
        assert {name: info(archive.read(name)) for name in archive.namelist()} == wanted
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, nargs=2)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--version', default='1.8.6.9')
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    if args.verify:
        verify(args.verify.resolve()); print('Exact clean source/package manifest verified; qualification still pending')
    else:
        assert args.evidence and args.out and re.fullmatch(r'\d+\.\d+\.\d+\.\d+', args.version)
        prepare(args.evidence, args.out.resolve(), args.version)
