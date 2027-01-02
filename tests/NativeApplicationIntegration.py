#!/usr/bin/env python3
"""Qualify native application ownership without claiming an integrated GUI release.

The historical component tests and product sources are read-only oracles. This
gate adds exact complete output comparison; it never edits their expectations.
"""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import random
import re
import struct
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
CODEC_PINS = {
    'foundation': 'ee002543e5672a1790c9c090aea155ae9cc8d294',
    'tiff_pages': '09cb34779dbd664643f827a953a87c8ae629e7f8',
    'psd': '9f768cef2fe472cb767ecf6b425d7e539571976c',
}
# These exact current source/metadata revisions require fresh execution below.
# They do not extend any historical foundation qualification to changed bytes.
CODEC_REVISIONS = {
    'source/native_codecs/upstream/webp_vp8.cpp': {
        'historical_sha256': '367ea29d52d040f2c5ee29ecb59ba70cdc274e6d1c3724960a8f9320e91f2498',
        'candidate_sha256': '10cfa66bd687f89feb56d01b7a27078536904bf54a68b78e921063459316f238',
        'kind': 'upstream-local-patch',
        'change': 'Separate VP8 partition errors from raster and macroblock budgets',
    },
    'source/native_codecs/upstream/webp_vp8_color.cpp': {
        'historical_sha256': '7f990803739c50beabdce674f835d3d59e43de773d65d4f0b5577e6f519612b9',
        'candidate_sha256': 'a08afbbd88e32aba47186a6249aae13845a7ed3187acb4761a29ce7d361a728b',
        'kind': 'upstream-local-patch',
        'change': 'Keep scalar edges and route full 16-pixel VP8 groups after runtime admission',
    },
    'source/native_codecs/upstream/webp_vp8.hpp': {
        'historical_sha256': 'ada3a588cad530ba99b2855bc929335305a4652a36d2a84aa502a01fcb199902',
        'candidate_sha256': '32e2752de7db66f1f1351926dc0ecc8147d0465b2b85b891502083982645c7f3',
        'kind': 'upstream-local-patch',
        'change': 'VP8 scalar entry point, path reporting and bounded row block interface',
    },
    'source/native_codecs/upstream/webp_lossless.cpp': {
        'historical_sha256': '989ced8fb208f3777589f1e69cf38f19d9a8dce9a3a46626c3da5796ffa3ee18',
        'candidate_sha256': '2a9eaa9ab3a11311a0c611fbe13c32e17d59b6120d23d554f742f75fae5a4bda',
        'kind': 'upstream-local-patch',
        'change': 'Separate malformed VP8L codes from raster and prefix group budgets',
    },
    'source/native_codecs/upstream/webp_container.cpp': {
        'historical_sha256': 'f9d480bf31ae131068124112094f95915b616aaa5b1172ab1ffb4abb07316f7d',
        'candidate_sha256': 'ff0d4debbd975bb427b7b906391fdc6eb7d7b2482ed8b3d558bff4739a87956a',
        'kind': 'upstream-local-patch',
        'change': 'Separate malformed RIFF and frame claims from resource limits and profiles',
    },
    'source/native_codecs/upstream/webp_container.hpp': {
        'historical_sha256': '61b1600cfa9dd75d5979c18a47506ccb8d0856835b9344715157323f467bbaf5',
        'candidate_sha256': '2425b14a2576608c9ef131c0a64a01c0ccf7d5a7bf0ede4e3a22e0ee0f589718',
        'kind': 'upstream-local-patch',
        'change': 'Typed WebP data, profile and resource errors',
    },
    'source/native_codecs/upstream/jpeg.cpp': {
        'historical_sha256': '51c0dfadf9f3ca2791072e61fbe936b49db99865b861cabf5ee8a9c89ce0a394',
        'candidate_sha256': '9d6450bfad3e19569e069f2ff7832c28915893450c2cf4db297b6491f05a73c3',
        'kind': 'upstream-local-patch',
        'change': 'JPEG table, scan, MCU and DNL checks, bounded Huffman prefixes, exact centered chroma, coefficient bounds, APP14 polarity, CMYK and fixed-point YCCK',
    },
    'source/native_codecs/upstream/jpeg.hpp': {
        'historical_sha256': 'a66124552ace83edb7c2e5653f03e6e46a62d914a83d1006b1127e9da21b3cfd',
        'candidate_sha256': 'f8158032293d5ac42609cd80a0818dc3dadaf2336fcbbf58e66c486f034d3cba',
        'kind': 'upstream-local-patch',
        'change': 'Strict JPEG raster interface and typed data, profile and admission errors',
    },
    'source/native_codecs/upstream/apng.cpp': {
        'historical_sha256': 'd3e75bee5ea09a299df5032f61f44a59c5f955362a90028c2fdafefc9c84c397',
        'candidate_sha256': '591c554a3a8e66d9497c38f8e3d916a75ecdc0cb1a232efaeebbe83c365afdbf',
        'kind': 'upstream-local-patch',
        'change': 'Stream each APNG poster and frame through the shared aggregate decoder, bound play counts and default controls',
    },
    'source/native_codecs/upstream/apng.hpp': {
        'historical_sha256': '15622f762bed9c0dad67669317d8181306071beacf7b2e504e1fdae1f3cc6ccc',
        'candidate_sha256': '6eca744737faa02ea717523dce8ca0d771006cda78a64130e8792a9b5ceffad2',
        'kind': 'upstream-local-patch',
        'change': 'Synchronous borrowed APNG poster and frame interface',
    },
    'source/native_codecs/upstream/png.hpp': {
        'historical_sha256': '0b7fad74e331767db26a211c4a9100277e462938bebe99ef53a460f80398e150',
        'candidate_sha256': '739e5761be196aa8620e9acc45b40c5c3445e2809bbe0db0547a0846ee9a3987',
        'kind': 'upstream-local-patch',
        'change': 'Typed scanline rejection and separate damaged-prefix sample count',
    },
    'source/native_codecs/upstream/gif.cpp': {
        'historical_sha256': '0434165fd78441647fc5fb70235d257a4a2275ce4106a8de12201e104d237625',
        'candidate_sha256': '46b0bc05c5c2a72c70fb7d7182f1d8f3ef9cb890713d4df91b61725582f80423',
        'kind': 'upstream-local-patch',
        'change': 'Bounded one-frame GIF iteration and exact LZW payload endpoint',
    },
    'source/native_codecs/upstream/gif.hpp': {
        'historical_sha256': '742f6143ef10847df3cf029d53be4bbdd9877816a73e920399a14d245e1f461d',
        'candidate_sha256': 'd9308f9daa6ced70963a7a3b9cba848dcebca7ce381f91ddc7be07dd88fa7a92',
        'kind': 'upstream-local-patch',
        'change': 'Synchronous GIF frame consumer and typed excess image data error',
    },
    'source/native_codecs/Validation.cpp': {
        'historical_sha256': 'f42144ad39f5dc387ea67e210dfdfa6cbd5edc056e0ab618f2d0657098bb95ce',
        'candidate_sha256': 'ba9890f7fb33f4d1c96177842764e7ed5e6db05e6cddd4ce30ebb87a1df582f2',
        'kind': 'application-adapter',
        'change': 'Streaming WebP, SOF0/1/2 and DNL JPEG admission, bounded entropy marker search and raster transfer, PNG and APNG bounds, ordered animations, Windows and OS/2 BMP and shared digest',
    },
    'source/native_codecs/upstream/png.cpp': {
        'historical_sha256': 'd3588aa36735522e5fb5d4fc1151762a7867810159336be405888dcf9c36f865',
        'candidate_sha256': 'e194d4213583c146ca06b494ebe6291d8cc149b5cb306ada7e75699b31636f11',
        'kind': 'upstream-local-patch',
        'change': 'IEEE CRC32 table, checked scanline filters and separate damaged-prefix observations',
    },
    'source/native_codecs/upstream/deflate.cpp': {
        'historical_sha256': '576aa05751e8bdfa678018a46f82e6e04442dec04c71c505334d1139b9907760',
        'candidate_sha256': 'ddb821031e2a67ce8099540a39e5d8389d971faaaa38614f24ffc8218e630477',
        'kind': 'upstream-local-patch',
        'change': 'Bounded stored and match copies, Huffman lookup, chunked Adler and separate damaged prefix',
    },
    'source/native_codecs/PROVENANCE.json': {
        'historical_sha256': '2151c3578086e47ee44d4873a8a1bd579ef55c70061f0172c1b9b02dd690eb59',
        'candidate_sha256': '00af98c3d015dac45180ab8ff7d7df40cb8d48ce6cb85b536b9c6e1cf424c5ee',
        'kind': 'provenance-metadata',
        'change': 'Only WebP, JPEG, PNG, APNG, DEFLATE and GIF rows declare their local hashes, patches and original snapshots',
    },
}
CODEC_LOCAL_SUPPORT = {
    'source/native_codecs/patches/webp_vp8.cpp.patch': {
        'bytes': 1557, 'sha256': 'ac93240af1430ebfd69b0985db7af1ccd6e007657747a5b676ebe75bc9160e3b'},
    'source/native_codecs/patches/originals/webp_vp8.cpp': {
        'bytes': 6981, 'sha256': '367ea29d52d040f2c5ee29ecb59ba70cdc274e6d1c3724960a8f9320e91f2498'},
    'source/native_codecs/patches/webp_vp8_color.cpp.patch': {
        'bytes': 2555, 'sha256': '8e7f4e4fb95c8be902b3906239b5d4c700da91197dec01c343e2854be8ccb40c'},
    'source/native_codecs/patches/originals/webp_vp8_color.cpp': {
        'bytes': 2206, 'sha256': '7f990803739c50beabdce674f835d3d59e43de773d65d4f0b5577e6f519612b9'},
    'source/native_codecs/patches/webp_vp8.hpp.patch': {
        'bytes': 875, 'sha256': 'c72f03dc43d1030335d2bd1eba22d68c27f832289fd74a9603450d038847f9cf'},
    'source/native_codecs/patches/originals/webp_vp8.hpp': {
        'bytes': 3857, 'sha256': 'ada3a588cad530ba99b2855bc929335305a4652a36d2a84aa502a01fcb199902'},
    'source/native_codecs/patches/webp_lossless.cpp.patch': {
        'bytes': 1688, 'sha256': '6e40eb880ece1b9c4ace0771f478257f1f1a5b09324cad2312caa8ae62978b9d'},
    'source/native_codecs/patches/originals/webp_lossless.cpp': {
        'bytes': 14813, 'sha256': '989ced8fb208f3777589f1e69cf38f19d9a8dce9a3a46626c3da5796ffa3ee18'},
    'source/native_codecs/patches/webp_container.cpp.patch': {
        'bytes': 3744, 'sha256': '1ce6f89c02736d97db16528ff3b698188191f1c80dc3ca1c648ff2b9b6831d9f'},
    'source/native_codecs/patches/originals/webp_container.cpp': {
        'bytes': 7018, 'sha256': 'f9d480bf31ae131068124112094f95915b616aaa5b1172ab1ffb4abb07316f7d'},
    'source/native_codecs/patches/webp_container.hpp.patch': {
        'bytes': 661, 'sha256': '468e752a10824eb77a3628057bfc8c7802e4ab539bcdb066825fb12bc2f0aad1'},
    'source/native_codecs/patches/originals/webp_container.hpp': {
        'bytes': 1054, 'sha256': '61b1600cfa9dd75d5979c18a47506ccb8d0856835b9344715157323f467bbaf5'},
    'source/native_codecs/WebpNeon.cpp': {
        'bytes': 2276, 'sha256': 'c9e274c720e4def6a2786e3e332e2a2a5d4b93fe0c11370650c40f271758a75b'},
    'source/native_codecs/WebpAvx2.cpp': {
        'bytes': 2923, 'sha256': '7a9184da701576e127fe1377256e21cef739b93c4e7075abc9d0a5be38ce9235'},
    'source/native_codecs/Webp.h': {
        'bytes': 870, 'sha256': 'bfb565811927ca66475b17f078793cd5ddde9791963e427c4a78e8fa6258d11a'},
    'source/native_codecs/Jpeg.h': {
        'bytes': 546, 'sha256': '9d9fb0c9a6d1dfd2d2783afb4bedf2de3d9188e1e36f738a8e22350d65163e31'},
    'source/native_codecs/CmykJpeg.h': {
        'bytes': 655, 'sha256': '3297f4a1a03590299cb96c426efe82789e0610cf35b7b418b9724c507e08e901'},
    'source/native_codecs/ProgressiveJpeg.h': {
        'bytes': 670, 'sha256': 'f58eb4e080c0b105f49fc5b5e87f76b2e05c759a70685594de66a0dc6c9a5951'},
    'source/native_codecs/BaselineJpeg.h': {
        'bytes': 704, 'sha256': '1e8f209c207e2d3966f1cc322728a071f6a4931a5eb34fe07732b996f75cb6b2'},
    'source/native_codecs/patches/jpeg.cpp.patch': {
        'bytes': 37904, 'sha256': 'a60c66cfba87fdd2226afcb55ffce1517ce67caa808ddcb1ce07ae118946dbad'},
    'source/native_codecs/patches/originals/jpeg.cpp': {
        'bytes': 26145, 'sha256': '51c0dfadf9f3ca2791072e61fbe936b49db99865b861cabf5ee8a9c89ce0a394'},
    'source/native_codecs/patches/jpeg.hpp.patch': {
        'bytes': 1406, 'sha256': '37c9fc1554733cb4877af934538fcb73ba38019175345b674b14488ae033c931'},
    'source/native_codecs/patches/originals/jpeg.hpp': {
        'bytes': 649, 'sha256': 'a66124552ace83edb7c2e5653f03e6e46a62d914a83d1006b1127e9da21b3cfd'},
    'source/native_codecs/ApngPlayback.h': {
        'bytes': 1599, 'sha256': '5b387567ae562eb45ec7ab92acf6993d84ed970e60f87be880a0069f77a71047'},
    'source/native_codecs/patches/apng.cpp.patch': {
        'bytes': 4506, 'sha256': '3ee1786775b9fbb8530d9f034d9cb7a76d01fa404c0375581959b62b5569aab4'},
    'source/native_codecs/patches/originals/apng.cpp': {
        'bytes': 7608, 'sha256': 'd3e75bee5ea09a299df5032f61f44a59c5f955362a90028c2fdafefc9c84c397'},
    'source/native_codecs/patches/apng.hpp.patch': {
        'bytes': 713, 'sha256': '59f19c84d994513742d669b0da08ef3f9106680143c5e2ed471acf024d024ec4'},
    'source/native_codecs/patches/originals/apng.hpp': {
        'bytes': 1032, 'sha256': '15622f762bed9c0dad67669317d8181306071beacf7b2e504e1fdae1f3cc6ccc'},
    'source/native_codecs/patches/png.hpp.patch': {
        'bytes': 824, 'sha256': '444297633a1cddf3722681f872ff63c3a54072dd5ab00f32e583fd9108506f16'},
    'source/native_codecs/patches/originals/png.hpp': {
        'bytes': 268, 'sha256': '0b7fad74e331767db26a211c4a9100277e462938bebe99ef53a460f80398e150'},
    'source/native_codecs/patches/gif.cpp.patch': {
        'bytes': 2410, 'sha256': 'ce7f882d8d0f58fc595aa449dff8a6d6d0650d8cbe723b0afa76b483cd382e12'},
    'source/native_codecs/patches/originals/gif.cpp': {
        'bytes': 6506, 'sha256': '0434165fd78441647fc5fb70235d257a4a2275ce4106a8de12201e104d237625'},
    'source/native_codecs/patches/gif.hpp.patch': {
        'bytes': 958, 'sha256': '60683f9c943ff8be8c4cfbda96b5edffe7b5c09a0bbf9fa7c4ee4bd935f29918'},
    'source/native_codecs/patches/originals/gif.hpp': {
        'bytes': 930, 'sha256': '742f6143ef10847df3cf029d53be4bbdd9877816a73e920399a14d245e1f461d'},
    'source/native_codecs/Os2Bmp.h': {
        'bytes': 2483, 'sha256': '9607cc6c46daa80d12a2d77c4ef621a01bbfdb1384426dd15318f81f5dc98a44'},
    'source/native_codecs/RleBmp.h': {
        'bytes': 4568, 'sha256': 'c321e5aaf6bfc2c62f92b4a3435be8e8a01dba45a5227e38586a84a2d85db53d'},
    'source/native_codecs/BitfieldBmp.h': {
        'bytes': 3342, 'sha256': 'd509b31cc65f58852c88a68e377fca9949ae8c65fd2a4ab200d9fdc669bb65d1'},
    'source/native_codecs/IndexedBmp.h': {
        'bytes': 2676, 'sha256': '8bfe885d6018d3e8f415b67270bfecf01ebab27b81efa19aec5680f92567c91f'},
    'source/native_codecs/patches/originals/png.cpp': {
        'bytes': 7160, 'sha256': 'd3588aa36735522e5fb5d4fc1151762a7867810159336be405888dcf9c36f865'},
    'source/native_codecs/patches/png-crc-table.patch': {
        'bytes': 7244, 'sha256': '08b85c04561d72319cb6c3c09296d11bdbeee6368d583c015e336552363802d5'},
    'source/native_codecs/patches/originals/deflate.cpp': {
        'bytes': 11899, 'sha256': '576aa05751e8bdfa678018a46f82e6e04442dec04c71c505334d1139b9907760'},
    'source/native_codecs/patches/deflate-stored-block.patch': {
        'bytes': 6831, 'sha256': 'baf9709f5abb76129754a2463a3fe84a0f0a1c9fe39d57f6cd99c3d62bee82c2'},
}

def sha(data): return hashlib.sha256(data).hexdigest()
def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
def run(command, log, timeout=1200):
    done = subprocess.run([str(x) for x in command], capture_output=True, timeout=timeout)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_bytes(done.stdout + done.stderr)
    assert done.returncode == 0, (done.returncode, str(log), command)
    return (done.stdout + done.stderr).decode('utf-8', errors='replace')

def imported_identity():
    result = {}
    assert set(CODEC_REVISIONS) == {
        'source/native_codecs/upstream/webp_vp8.cpp',
        'source/native_codecs/upstream/webp_vp8_color.cpp',
        'source/native_codecs/upstream/webp_vp8.hpp',
        'source/native_codecs/upstream/webp_lossless.cpp',
        'source/native_codecs/upstream/webp_container.cpp',
        'source/native_codecs/upstream/webp_container.hpp',
        'source/native_codecs/Validation.cpp', 'source/native_codecs/upstream/png.cpp',
        'source/native_codecs/upstream/deflate.cpp', 'source/native_codecs/PROVENANCE.json',
        'source/native_codecs/upstream/gif.cpp', 'source/native_codecs/upstream/gif.hpp',
        'source/native_codecs/upstream/png.hpp', 'source/native_codecs/upstream/apng.cpp',
        'source/native_codecs/upstream/apng.hpp', 'source/native_codecs/upstream/jpeg.cpp',
        'source/native_codecs/upstream/jpeg.hpp'}
    for label, pin in CODEC_PINS.items():
        prefix = 'source/native_codecs/' + ('' if label == 'foundation' else label + '/')
        files = subprocess.check_output(['git', '-C', ROOT, 'ls-tree', '-r', '--name-only', pin, '--', prefix]).decode().splitlines()
        checked, changes = {}, {}
        for relative in files:
            expected = subprocess.check_output(['git', '-C', ROOT, 'show', pin + ':' + relative])
            actual = (ROOT / relative).read_bytes()
            if actual != expected:
                revision = CODEC_REVISIONS.get(relative)
                assert revision is not None and (sha(expected), sha(actual)) == (
                    revision['historical_sha256'], revision['candidate_sha256']), (
                    'qualified codec source changed', pin, relative)
                changes[relative] = dict(revision, historical_pin=pin,
                    status='CURRENT_SOURCE_TESTS_REQUIRED')
            checked[relative] = sha(actual)
        assert len(checked) == {'foundation': 61, 'tiff_pages': 8, 'psd': 8}[label]
        assert set(changes) == (set(CODEC_REVISIONS) if label == 'foundation' else set())
        result[label] = {'pin': pin, 'files': checked}
        if changes:
            support = {}
            for relative, expected in CODEC_LOCAL_SUPPORT.items():
                raw = (ROOT / relative).read_bytes()
                actual = {'bytes': len(raw), 'sha256': sha(raw)}
                assert actual == expected, ('current codec provenance support changed', relative)
                support[relative] = actual
            result[label].update(source_changes=changes, local_provenance_support=support,
                current_source_tests_required=True,
                identity_scope='50 unchanged foundation files and exactly eleven declared revisions '
                    '(adapter, JPEG, PNG, APNG and GIF sources and interfaces, DEFLATE, provenance). Both eight-file extensions unchanged. '
                    'Historical qualification does not qualify these current bytes.')
    return result

def owner_fixtures(root):
    from PIL import Image
    root.mkdir(parents=True)
    random_source = random.Random(1869060101)
    pixels = random_source.randbytes(33 * 31 * 3)
    output = io.BytesIO()
    Image.frombytes('RGB', (33, 31), pixels).save(output, 'JPEG', quality=83, subsampling=2)
    jpeg = output.getvalue()
    (root / 'image.jpg').write_bytes(jpeg)
    (root / 'empty.bin').write_bytes(b'')
    (root / 'garbage.bin').write_bytes(b'invalid image fixture')
    (root / 'sequence.bin').write_bytes(b'PREFIX' + jpeg + b'GAP' + jpeg + b'TAIL')
    catalog = root / 'catalog'
    (catalog / 'sub.with.dot').mkdir(parents=True)
    (catalog / 'one.JPG').write_bytes(jpeg)
    (catalog / 'zero.jpg').write_bytes(b'')
    (catalog / 'sub.with.dot' / 'two.jpeg').write_bytes(jpeg)
    (catalog / 'sub.with.dot' / 'extensionless').write_bytes(b'input')
    return {p.relative_to(root).as_posix(): sha(p.read_bytes()) for p in root.rglob('*') if p.is_file()}

def native_binary(exe, arch, out):
    raw = exe.read_bytes()
    offset = struct.unpack_from('<I', raw, 0x3c)[0]
    assert struct.unpack_from('<H', raw, offset + 4)[0] == {'x64': 0x8664, 'ARM64': 0xaa64}[arch]
    imports = run(['dumpbin', '/nologo', '/imports', exe], out / (exe.stem + '-imports.txt'))
    dlls = sorted(set(re.findall(r'^\s+([^\s]+\.dll)\s*$', imports, re.I | re.M)))
    assert dlls and not any(re.match(r'(mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)', dll, re.I) for dll in dlls), dlls
    return {'sha256': sha(raw), 'bytes': len(raw), 'imports': dlls, 'architecture': arch}

def exact_batch(reference, candidate, root):
    import WindowsNativeBatchRegression as batch
    root.mkdir()
    observation = batch.compare_native(reference, candidate, root)
    old, new = observation['reference'], observation['candidate']
    # Existing historic test asserts no lost outputs. A migration additionally
    # requires no invented outputs and retains exact source offsets/paths.
    def key(row):
        return batch.manifest_key(row) + (row['export_path'],)
    assert Counter(map(key, old)) == Counter(map(key, new)), ('exact Batch mismatch', old, new)
    observation['exact_output_paths_counts_and_bytes'] = True
    return observation

def ordinary_return_lifetimes(candidate, root):
    """Populate preserved codec caches before real final success/stop/I/O failure."""
    import WindowsNativeBatchRegression as batch
    root.mkdir()
    inputs = root / 'inputs'
    inputs.mkdir()
    images = batch.fixture_images()
    for family, payload in images.items():
        if family in ('jpeg', 'png', 'webp', 'tiff', 'extra'):
            (inputs / (family + '_pixels.bin')).write_bytes(b'PREFIX' + payload + b'GAP' + payload)
    tls = root / 'tls-fixtures'; tls.mkdir()
    (tls / 'png.png').write_bytes(images['png'])
    (tls / 'extra.gif').write_bytes(images['extra'])
    names = ('JPEGSNOOP_TEST_CALLER_APARTMENT', 'JPEGSNOOP_TEST_SHUTDOWN_OUTCOME',
             'JPEGSNOOP_TEST_TLS_FIXTURES')
    previous = {name: os.environ.get(name) for name in names}
    observations = {}
    try:
        os.environ[names[2]] = str(tls)
        for apartment in ('sta', 'mta', 'none'):
            for terminal in ('success', 'cancel', 'failure'):
                os.environ[names[0]] = apartment
                os.environ[names[1]] = terminal
                label = apartment + '-' + terminal
                _, _, text = batch.invoke(candidate, inputs, root / label, auto_repair=True, workers=1)
                assert 'NATIVE_SHUTDOWN_OUTCOME ' + terminal + ' PASS' in text, text
                assert 'NATIVE_PRESERVED_TLS png=1 extra=1' in text, text
                assert 'JPEG Integrity Analysis: checked 4, decoder OK 4, review 0' in text, text
                assert 'PNG/APNG: PNG 2, APNG 0, deep checked 2' in text, text
                assert 'GIF/BMP/PSD/JPEG2000/JXL: extracted 2, checked 2' in text, text
                observations[label] = {'status': 'PASS', 'process_exit_code': 0}
                assert (tls / 'png.png').read_bytes() == images['png']
                assert (tls / 'extra.gif').read_bytes() == images['extra']
    finally:
        for name, value in previous.items():
            if value is None: os.environ.pop(name, None)
            else: os.environ[name] = value
    return {'status': 'PASS', 'cases': observations,
        'scope': 'Actual codec TLS followed by success, pre-stopped Batch, or real output I/O failure; normal CRT return after native owners and caller apartment are released'}

def windows_checks(build, arch, out):
    import P34NativeForensic as forensic
    import WindowsNativeBatchRegression as batch
    from NativeApplicationCommandLine import compare as compare_cli
    from NativeApplicationValidation import compare as compare_validation
    candidate = build / 'NativeApplicationBatchCli.exe'
    result = {'binary': native_binary(candidate, arch, out)}
    for archive in build.rglob('*.lib'):
        text = run(['dumpbin', '/nologo', '/directives', archive], out / 'directives' / (archive.stem + '.txt'))
        assert not re.search(r'DEFAULTLIB:["\']?(?:mfc|mfcs|atls|atlthunk)', text, re.I), archive
    reference, provenance = forensic.build_legacy(out / 'reference', arch)
    result['reference'] = provenance
    actions = [
        ('exact_batch', lambda: exact_batch(reference, candidate, out / 'batch')),
        ('jpeg2000_repeat', lambda: batch.jp2_repeat(candidate, out / 'jp2')),
        ('all_format_repair', lambda: batch.wic_batch(reference, candidate, out / 'repair')),
        ('product_native_validation', lambda: compare_validation(reference,candidate,out / 'validation',
            out / 'product-validation')),
        ('ordinary_return_lifetimes', lambda: ordinary_return_lifetimes(candidate, out / 'lifetimes')),
        ('large_sparse_both_jpeg_routes', lambda: batch.large_sparse_batch(candidate, out / 'large_sparse')),
        ('remaining_worker_stage', lambda: batch.native_remaining_stage(candidate, out / 'remaining_stage')),
        ('command_line', lambda: compare_cli(out / 'reference',
            build / 'NativeApplicationCommandLineCli.exe', arch, out / 'command_line')),
    ]
    failures = []
    for label, action in actions:
        try:
            result[label] = action()
            print(label + ': PASS', flush=True)
        except Exception as error:
            failures.append(label)
            result[label] = {'status': 'FAIL', 'error': str(error), 'traceback': traceback.format_exc()}
            print(result[label]['traceback'], file=sys.stderr, flush=True)
        save(out / 'native-batch-comparison.json', result)
    assert not failures, failures
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--arch', choices=('x64', 'ARM64'), default='x64')
    args = parser.parse_args()
    out, build = args.out.resolve(), args.build.resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = {'status': 'RUNNING', 'release_ready': False,
        'scope': 'Native ownership and original Batch with bounded complete P5 pixel verification and unchanged fallback/recovery',
        'remaining_release_gates': ['full GUI parity', 'balanced performance', 'packaged executable integration']}
    save(out / 'report.json', report)
    try:
        report['qualified_codec_identity'] = imported_identity()
        fixtures = out / 'fixtures'
        report['fixtures_before'] = owner_fixtures(fixtures)
        executable = build / ('NativeApplicationOwnerTest.exe' if os.name == 'nt' else 'NativeApplicationOwnerTest')
        report['owner_output'] = run([executable, fixtures], out / 'owner.log')
        validator = build / ('NativeApplicationValidationTest.exe' if os.name == 'nt' else 'NativeApplicationValidationTest')
        report['validation_output'] = run([validator, out / 'validation'], out / 'validation.log')
        report['validation_contract'] = [json.loads(line) for line in
            (out / 'validation/validation.jsonl').read_text(encoding='utf-8').splitlines()]
        assert report['validation_contract'][-1]['summary'] == 'PASS'
        for relative, expected in report['fixtures_before'].items():
            assert sha((fixtures / relative).read_bytes()) == expected, ('source fixture changed', relative)
        if os.name == 'nt':
            report['owner_binary'] = native_binary(executable, args.arch, out)
            report['native_windows'] = windows_checks(build, args.arch, out)
        else:
            report['portable_scope'] = 'Real portable owners and serializers; Windows Batch is not executed or claimed qualified'
        report['status'] = 'PASS'
    except BaseException:
        report['status'] = 'FAIL'
        report['traceback'] = traceback.format_exc()
        raise
    finally:
        save(out / 'report.json', report)

if __name__ == '__main__': main()
