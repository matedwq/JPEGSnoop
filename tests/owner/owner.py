"""JPEGsnoop offline owner check. Only protocol() may populate SHARE."""
import argparse
from contextlib import closing
import ctypes
import json
import os
from pathlib import Path
import platform
import re
import struct
import sys
import tempfile
import traceback

if not __debug__:
    raise RuntimeError('Assertions required')
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from inventory import Inventory, KINDS, ROLES, identity

SCHEMA = 'jpegsnoop-owner-v1'
ARCH = {'AMD64':0x8664,'ARM64':0xaa64}
STAGES = ('setup','scan','historical','stable','candidate','compare','finished','dpi')
PUBLIC = {
    'AMD64': (
        (5781504,'f6469922247f9e7a05e7743e59417bbc68f2bb5319f90ef3cf5702639580ff50'),
        (2323968,'816d3f9f352039e3361ce2d4e2d247b08f03bbad04dbb5036dc1dd5f3674837a')),
    'ARM64': (
        (6434816,'6d4d0eb6d7928d7c52fb05a2e95e704eb47cf2989eca93f24046c4f04eaef9b2'),
        (2534912,'60d078b38364e327c5a8f6c1db71a4136b110b1daa1ee6077c779583caf56bb4'))}


def binary(path,arch):
    with path.open('rb') as stream:
        assert stream.read(2) == b'MZ'
        stream.seek(60)
        stream.seek(int.from_bytes(stream.read(4),'little'))
        assert stream.read(4) == b'PE\0\0' and int.from_bytes(stream.read(2),'little') == ARCH[arch]
    return identity(path)


def binding(folder):
    info = json.loads((folder/'public.json').read_text(encoding='utf-8'))
    assert set(info) == {'arch','version','sha256','bytes','stage','commit'}
    arch = info['arch']
    assert arch in ARCH and info['stage'] in ('REHEARSAL','QUALIFICATION')
    assert re.fullmatch(r'[a-f0-9]{40}',info['commit'])
    assert re.fullmatch(r'1\.8\.6\.9\.\d+|1\.8\.7',info['version'])
    assert info['stage'] == 'REHEARSAL' or info['version'] == '1.8.7'
    assert re.fullmatch(r'[a-f0-9]{64}',info['sha256'])
    assert type(info['bytes']) is int and info['bytes'] > 0
    expected = [*PUBLIC[arch],(info['bytes'],info['sha256'])]
    for role, ref in zip(ROLES,expected,strict=True):
        assert binary(folder/(role+'.exe'),arch) == ref, ('wrong executable',role)
    return info


def number(value):
    assert type(value) is int and 0 <= value < 2**63
    return value


def counts(table,keys):
    assert set(table) == set(keys)
    return {key:number(table[key]) for key in keys}


def protocol(public,phase,runs,comparison,live,empty,review=None):
    # Build an allowlisted, typed document from scratch. Never copy paths,
    # exceptions, file digests, product log fragments or environment strings.
    assert phase in STAGES
    facts = {'schema':SCHEMA,'arch':public['arch'],'stage':public['stage'],'version':public['version'],
             'commit':public['commit'],'candidate_sha256':public['sha256'],
             'baseline_sha256':[item[1] for item in PUBLIC[public['arch']]],
             'phase':phase,'status':'INCOMPLETE','inputs':number(live),'empty':number(empty),
             'workers':1,'auto_repair':True,'formats':'*','runs':{},'comparisons':{}}
    for role in ROLES:
        if role in runs:
            entry = runs[role]
            facts['runs'][role] = counts(entry,(*KINDS,'dpi','batch_ms'))
    for role in ROLES[:2]:
        if role in comparison:
            facts['comparisons'][role] = counts(comparison[role],('equal','different','missing','extra'))
    if phase == 'finished':
        assert live and len(runs)==3 and len(comparison)==2
        assert all(row['report'] == live and row['dpi']>0 for row in facts['runs'].values())
        totals = {role:sum(row[key] for key in KINDS) for role,row in facts['runs'].items()}
        for role,row in facts['comparisons'].items():
            assert row['equal']+row['different']+row['missing'] == totals[role]
            assert row['equal']+row['different']+row['extra'] == totals['candidate']
        facts['status'] = 'DIFFERENCES' if any(
            r['different'] or r['missing'] or r['extra'] for r in facts['comparisons'].values()) else 'MATCH'
    if phase == 'dpi' and review:
        (dpi,awareness),ok = review
        assert number(dpi) > 0 and number(awareness) in (0,1,2) and type(ok) is bool
        facts.update(actual_dpi=dpi,awareness=awareness,visual_ok=ok,
                     status='VISUAL_OK' if ok and awareness == 2 else 'VISUAL_REVIEW')
    return facts


def readback(data,public):
    assert data['schema'] == SCHEMA
    review = None
    if 'actual_dpi' in data:
        review = ((data['actual_dpi'],data['awareness']),data['visual_ok'])
    expected = protocol(public,data['phase'],data['runs'],data['comparisons'],data['inputs'],data['empty'],review)
    assert json.dumps(data,sort_keys=True) == json.dumps(expected,sort_keys=True)
    return expected


def check_windows(arch):
    assert os.name == 'nt' and struct.calcsize('P') == 8
    assert platform.machine().upper() == arch
    process_machine, native_machine = ctypes.c_ushort(), ctypes.c_ushort()
    query = ctypes.WinDLL('kernel32').IsWow64Process2
    query.argtypes = (ctypes.c_void_p,ctypes.POINTER(ctypes.c_ushort),ctypes.POINTER(ctypes.c_ushort))
    assert query(ctypes.c_void_p(-1),ctypes.byref(process_machine),ctypes.byref(native_machine))
    assert process_machine.value == 0 and native_machine.value == ARCH[arch], 'native architecture required'


def folder(label):
    path = input(label+' > ').strip().strip('"')
    if not path:
        raise ValueError('empty path')
    return Path(path).resolve(strict=True)


def distinct(a,b):
    assert not (a.is_relative_to(b) or b.is_relative_to(a)), 'overlapping folders'


def run(args):
    from desktop import batch,review
    kit = HERE.parent
    product = kit/'product'
    public = binding(product)
    check_windows(public['arch'])
    print('JPEGsnoop',public['version'],public['arch'],public['stage'])
    print('Файлы и подробные отчёты останутся на компьютере. Передавать можно только JSON из SHARE.')
    print('Если откроется окно первого запуска JPEGsnoop, прочитайте его и примите решение самостоятельно.')
    source = None
    if not args.dpi:
        source = args.source.resolve(strict=True) if args.source else folder('Папка коллекции')
        assert source.is_dir() and source != Path(source.anchor)
        distinct(source,kit)
    output = args.output.resolve(strict=True) if args.output else folder('Отдельная существующая папка для результатов')
    assert output.is_dir()
    if source:
        distinct(source,output)
    root = Path(tempfile.mkdtemp(prefix='JS-',dir=output))
    private = root/'PRIVATE'
    private.mkdir()
    print('Личный рабочий каталог',private,flush=True)
    runs,comparison = {},{}
    live = empty = 0
    phase = 'setup'
    visual = None
    try:
        if args.dpi:
            phase = 'dpi'
            visual = review(product/'candidate.exe',private)
            assert binding(product) == public
        else:
            phase = 'scan'
            inventory = Inventory(private,source)
            with closing(inventory.db):
                live,empty = inventory.scan(initial=True)
                print('Входных файлов',live,'Пустых',empty,flush=True)
                for role in ROLES:
                    phase = role
                    print('Batch',role,flush=True)
                    assert binding(product) == public
                    work = private/'work'
                    work.mkdir()
                    (work/'logs').mkdir()
                    (work/'exports').mkdir()
                    dpi,elapsed = batch(product/(role+'.exe'),source,work,live)
                    assert binding(product) == public
                    assert inventory.scan() == (live,empty)
                    observed = inventory.capture(role,work,live)
                    work.rename(private/role)
                    runs[role] = dict(observed,dpi=dpi,batch_ms=elapsed)
                phase = 'compare'
                for baseline in ROLES[:2]:
                    print('Сравнение',baseline,flush=True)
                    comparison[baseline] = inventory.compare(baseline)
                phase = 'finished'
        result = protocol(public,phase,runs,comparison,live,empty,visual)
    except (Exception,KeyboardInterrupt):
        (private/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8')
        result = protocol(public,phase if phase!='finished' else 'compare',runs,comparison,live,empty)
    readback(result,public)
    (root/'SHARE').mkdir()
    label = ('DPI-'+str(result['actual_dpi']) if 'actual_dpi' in result else 'Batch')
    share = root/'SHARE'/(label+'-'+public['arch']+'.json')
    with share.open('x',encoding='ascii') as stream:
        json.dump(result,stream,indent=2,ensure_ascii=True)
    print(result['status'],share)
    return 0 if result['status'] in ('MATCH','VISUAL_OK') else 2


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source',type=Path)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--dpi',action='store_true')
    sys.exit(run(parser.parse_args()))
