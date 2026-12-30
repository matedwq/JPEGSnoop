#!/usr/bin/env python3
"""Independently verify both ordinary product links and the held-out decision."""
import argparse
import json
import os
from pathlib import Path, PureWindowsPath
import re

from N01DependencyCensus import pe_imports
from P13ReachabilityCensus import parse_map
from P6NativeProductPgo import info, load, optimization_verdict, replay, save

# A name such as WebpRecovery.cpp or JpegsnoopNativeMedia.lib is internal.
# Match complete library stems (including MSVC public-map archive prefixes).
EXTERNAL = re.compile(
    r'(?ix)(?<![a-z0-9_])(?:'
    r'windowscodecs(?:ext)?|heifbuiltindecoder|restore_webp|third_party[/\\]+libwebp|'
    r'(?:lib)?(?:webp(?:decoder|demux|mux)?|sharpyuv|heif|de265|dav1d|aom|jxl|avif|tiff|'
    r'openjp2|turbojpeg|jpeg|png(?:16)?|gif|avcodec)(?:[-_]\d+)?(?=\.(?:lib|dll|so)\b|:[^\s:]+\.obj\b)'
    r')(?![a-z0-9_])')


def no_external(names):
    for name in names:
        hit = EXTERNAL.search(name)
        assert not hit, ('unexpected codec input', name[max(0,hit.start()-40):hit.end()+60])


def check_compile(rows, arch):
    targets = {}
    for row in rows:
        unit = PureWindowsPath(row['file']).name
        if not unit.endswith('.cpp'):
            continue
        targets.setdefault(unit, []).append(row['command'])
        assert '/GL' in row['command'], unit
        assert re.findall(r'(?:^|\s)[/-](M[TD]d?)(?=\s|$)',row['command'])==['MT'],unit
        no_external([row['file'], row['command']])
    required = {'Admission.cpp', 'ImageValidation.cpp', 'Still.cpp', 'IsoMedia.cpp',
                'WebpRecovery.cpp', 'HeifAvifRecovery.cpp', 'jpeg_idct.cpp', 'NativeMain.cpp'}
    avx = {'WebpAvx2.cpp','JpegAvx2.cpp','JpegIdctAvx2.cpp','jpeg_idct_avx2.cpp','jpeg_color_avx2.cpp','yuv_avx2.cpp'}
    if arch == 'x64':
        assert 'WebpNeon.cpp' not in targets
        required |= avx
    else:
        assert arch == 'ARM64' and avx.isdisjoint(targets)
        required.add('WebpNeon.cpp')
    assert required <= targets.keys(), required-targets.keys()
    for name in required:
        command, = targets[name]
        assert ('/arch:AVX2' in command) == (name in avx), name
    for name in ('WebpRecovery.cpp','HeifAvifRecovery.cpp','ImageValidation.cpp'):
        assert 'JPEGSNOOP_NATIVE_VERIFICATION' in targets[name][0]
    return len(targets)


def inspect_profile(folder, arch):
    report = load(folder/'report.json')
    assert arch == report['arch'] and report['status'] == 'PASS_EXPERIMENT'
    assert not report['feasibility_only'] and not report['release_ready']
    assert report['commit'] == os.environ.get('GITHUB_SHA', report['commit'])
    result = replay(folder)
    assert result['status'] == 'PASS' and result['arch'] == arch
    verdict = optimization_verdict(report)
    assert all(value == report[key] for key, value in verdict.items())
    eligible = verdict['decision'] == 'PGO_ELIGIBLE'
    assert result['pgo_eligible'] == eligible
    for mode in ('OFF', 'INSTRUMENT', 'USE'):
        cache = (folder/(mode+'-cache.txt')).read_text(encoding='utf-8-sig').splitlines()
        assert {'JPEGSNOOP_NATIVE_VERIFICATION:BOOL=ON', 'JPEGSNOOP_WEBP_SIMD:BOOL=ON',
                'JPEGSNOOP_RUNTIME_TESTS:BOOL=OFF', 'JPEGSNOOP_PGO_MODE:STRING='+mode} <= set(cache)
        units = check_compile(load(folder/(mode+'-compiler.json')), arch)
        inputs = load(folder/(mode+'-inputs.json'))
        assert len(inputs)>30 and any(n.endswith('.res') for n in inputs)
        no_external(inputs)
        for suffix in ('-commands.txt','-responses.txt','-dependencies.txt','-build.log'):
            no_external((folder/(mode+suffix)).read_text(encoding='utf-8-sig').splitlines())
    images = {}
    for role,mode in (('reference','OFF'), ('optimized','USE')):
        exe = folder/role/'JPEGsnoop.exe'
        admission = load(folder/(role+'-admission.json'))
        assert admission['status']=='PASS' and admission['arch']==arch
        assert admission['exe']==info(exe)==report['executables'][role]
        imports = pe_imports(exe.read_bytes(), {'x64':0x8664,'ARM64':0xaa64}[arch])
        assert not imports['delay_import_dlls'] and imports['normal_import_dlls']
        assert {n.lower() for n in admission['imports']}=={n.lower() for n in imports['normal_import_dlls']}
        no_external(imports['normal_import_dlls'])
        segments,symbols = parse_map((folder/(mode+'-product.map')).read_text(encoding='utf-8-sig'))
        assert segments and len(symbols)>100 and not any(row['family']=='mfc_atl' for row in symbols)
        modules = sorted(set(row['module'] for row in symbols))
        assert modules==report['dependencies'][role]['modules']
        no_external(modules)
        images[role] = dict(exe=info(exe),imports=imports,modules=len(modules))
    return dict(arch=arch,commit=report['commit'],verdict=verdict,images=images,
                modes={name:{key:row[key] for key in ('status','candidate_over_reference',
                       'median_block_ratio','same_binary_median_spread')}
                       for name,row in report['performance'].items()},
                translation_unit_names=units,profile=info(folder/'report.json'),
                training_fixture=info(folder/'training-input/fixtures.json'),
                selectable=eligible or (arch=='ARM64' and images['reference']['exe']['bytes']<=5993574),
                release_ready=False)


def preflight():
    no_external(['JpegsnoopNativeMedia.lib','WebpRecovery.cpp','WebpNeon.cpp',
                 'JpegsnoopNativeCodecs:jpeg_idct.obj','upstream/webp_container.hpp'])
    for bad in [r'c:\extras\libWebp.lib', '"WINDOWSCODECS.LIB"', 'libwebpdemux:webp.obj',
                'libheif.dll',r'..\third_party\libwebp\include\webp\decode.h',
                'libsharpyuv:sharpyuv.obj','HeifBuiltinDecoder.cpp.obj','Restore_WebP.ps1',
                'libavif.dll','libjxl.lib','libjpeg.lib','openjp2.lib','libtiff.lib',
                'libde265.dll','libdav1d.dll','libaom.lib','libpng16.dll','avcodec-61.dll']:
        try:
            no_external([bad])
        except AssertionError:
            continue
        raise AssertionError(('admitted external input',bad))
    print('PASS native profile dependency controls')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task',choices=['preflight','replay'])
    parser.add_argument('folder',type=Path,nargs='?')
    args=parser.parse_args()
    preflight()
    if args.task=='replay':
        reports=[inspect_profile((args.folder/arch).resolve(),arch) for arch in ('x64','ARM64')]
        assert len({row['commit'] for row in reports})==1
        save(args.folder/'decisions.json',reports)
        print(json.dumps(reports,indent=2),flush=True)
        assert all(row['selectable'] for row in reports), 'profile review required'
