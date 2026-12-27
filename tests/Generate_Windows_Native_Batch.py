"""Generate an isolated MFC test project around the actual Batch supervisor.

Only application startup is replaced, and a driver is appended to the actual
Doc translation unit. No parsers, file APIs, Batch code or production sources
are patched. Use the same generator for a frozen reference and the candidate.
"""
import argparse
from pathlib import Path
import re
import xml.etree.ElementTree as ET

NS = 'http://schemas.microsoft.com/developer/msbuild/2003'
ET.register_namespace('', NS)


def generate(source_root, build_dir, platform='x64'):
    source_root, build_dir = source_root.resolve(), build_dir.resolve()
    build_dir.mkdir(parents=True, exist_ok=True)
    templates = Path(__file__).resolve().parent
    app = (source_root / 'source/JPEGsnoop.cpp').read_text(encoding='utf-8-sig')
    signature = 'BOOL CJPEGsnoopApp::InitInstance()'
    sentinel = '// Process any command-line operations'
    assert app.count(signature) == app.count(sentinel) == 1, 'Application startup anchors changed; review generator'
    begin, end = app.index(signature), app.index(sentinel)
    removed = app[begin:end]
    assert re.search(r'}\s*$', removed), 'Unexpected InitInstance endpoint'
    assert removed.count('CJPEGsnoopApp::') < 20 and '\nvoid CJPEGsnoopApp::' not in removed
    replacement = '#include <shellapi.h>\n'
    if 'extern const tsDicomTag asDicomTags[];' in (source_root / 'source/DecodeDicom.h').read_text():
        replacement += '#define JPEGSNOOP_DICOM_CONST_TEST 1\n'
    replacement += (templates / 'WindowsNativeBatchEntry.inl').read_text()
    (build_dir / 'NativeBatchApp.cpp').write_text(app[:begin] + replacement + '\n' + app[end:], encoding='utf-8-sig')
    doc = source_root / 'source/JPEGsnoopDoc.cpp'
    text = doc.read_text(encoding='utf-8-sig')
    assert text.count('UINT AFX_CDECL RunBatchWorker(LPVOID parameter)') == 1
    assert text.count('struct BatchWorkerContext') == 1
    (build_dir / 'NativeBatchDoc.cpp').write_text(
        '#include "' + doc.as_posix() + '"\n' +
        (templates / 'WindowsNativeBatchDriver.inl').read_text().replace(
            '#include "VideoDialogsNative.inl"', '#include "' + (templates / 'VideoDialogsNative.inl').as_posix() + '"'), encoding='utf-8-sig')

    tree = ET.parse(source_root / 'JPEGsnoop.vcxproj')
    project = tree.getroot()
    for item in project.findall('.//*[@Include]'):
        relative = item.attrib['Include']
        if '|' in relative or '$(' in relative:
            continue
        original = source_root / relative.replace('\\', '/')
        if not original.is_file() and original.parent.is_dir():
            # The Windows project historically spells Resource.h with an
            # uppercase R; permit inspecting the generator on Linux too.
            matches = [path for path in original.parent.iterdir()
                       if path.name.casefold() == original.name.casefold()]
            if len(matches) == 1:
                original = matches[0]
        # Clean release trees deliberately omit VERSION.txt, a display-only
        # Visual Studio Text item. Remove this one absent item from the
        # generated test project, never from production. All compiler,
        # resource, header and other project inputs remain mandatory.
        if not original.is_file() and item.tag == f'{{{NS}}}Text' and relative == 'VERSION.txt':
            parent = next(p for p in project.iter() if item in list(p))
            parent.remove(item)
            print('Clean source: omitted non-build VERSION.txt Text item in test project')
            continue
        assert original.is_file(), f'Missing project input: {original}'
        item.attrib['Include'] = str(original)
        if relative.lower() in ('source\\jpegsnoop.cpp', 'source\\jpegsnoopdoc.cpp'):
            name = 'NativeBatchApp.cpp' if relative.lower().endswith('jpegsnoop.cpp') else 'NativeBatchDoc.cpp'
            item.attrib['Include'] = str(build_dir / name)
            ET.SubElement(item, f'{{{NS}}}PrecompiledHeader').text = 'NotUsing'
            if name == 'NativeBatchDoc.cpp':
                ET.SubElement(item, f'{{{NS}}}AdditionalIncludeDirectories').text = (
                    f'{templates};%(AdditionalIncludeDirectories)')
    for item in project.iter():
        if item.text and '$(ProjectDir)third_party\\libwebp\\lib' in item.text:
            item.text = item.text.replace('$(ProjectDir)third_party\\libwebp\\lib',
                                          str(source_root / 'third_party/libwebp/lib'))
    for definitions in project.findall(f'{{{NS}}}ItemDefinitionGroup'):
        for kind in ('ClCompile', 'ResourceCompile'):
            settings = definitions.find(f'{{{NS}}}{kind}')
            if settings is None:
                settings = ET.SubElement(definitions, f'{{{NS}}}{kind}')
            includes = settings.find(f'{{{NS}}}AdditionalIncludeDirectories')
            if includes is None:
                includes = ET.SubElement(settings, f'{{{NS}}}AdditionalIncludeDirectories')
            includes.text = f'{source_root / "source"};{source_root};%(AdditionalIncludeDirectories)'
    properties = ET.SubElement(project, f'{{{NS}}}PropertyGroup',
                               Condition=f"'$(Configuration)|$(Platform)'=='Release|{platform}'")
    for name, value in [('OutDir', str(build_dir / 'out') + '\\'),
                        ('IntDir', str(build_dir / 'obj') + '\\'),
                        ('TargetName', 'NativeBatchHarness')]:
        ET.SubElement(properties, f'{{{NS}}}{name}').text = value
    # Properties must precede Cpp.targets, whose tasks use OutDir/IntDir.
    project.remove(properties)
    target_index = next(i for i, node in enumerate(project)
                        if node.tag == f'{{{NS}}}Import' and node.get('Project', '').endswith('Microsoft.Cpp.targets'))
    project.insert(target_index, properties)
    output = build_dir / 'NativeBatchHarness.vcxproj'
    tree.write(output, encoding='utf-8', xml_declaration=True)
    print(output)
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--platform', choices=('x64', 'ARM64'), default='x64')
    options = parser.parse_args()
    generate(options.source_root, options.build_dir, options.platform)
