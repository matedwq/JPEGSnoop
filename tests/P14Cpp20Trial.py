"""P1.4a exact Release-only C++20 trial, same-path PE and runtime comparison."""
import argparse,json,re,traceback
from pathlib import Path
from P13UpdateStubTrial import git,tree,runtime
from P13OfflineTailTrial import db_gate
from P13NetworkPEDiagnosis import snapshot,compare
from P11DependencyBaseline import PRODUCTION_PATHS

BASE='564b44cd4e4b4f9e7b6c1f3adc5d60c139a2bb8f'
FILE='JPEGsnoop.vcxproj'
PATCHES={
    'source/ImgDecode.cpp': [(b"cos((2*nX+1)*nU*fPi/16) * cos((2*nY+1)*nV*fPi/16)", b"::cos(static_cast<double>((2*nX+1)*nU*fPi/16)) * ::cos(static_cast<double>((2*nY+1)*nV*fPi/16))", 1)],
    'source/JpegIntegrity.cpp': [("#include <cstdio>\n".encode('ascii'), "#include <cstdio>\n#include <cstring>\n".encode('ascii'), 1), ("\tint Get16() {\n".encode('ascii'), "\t// Locate the next entropy marker without scanning bytes outside the\n\t// already-read buffer or beyond the original file length. Get() owns\n\t// refill/error handling; consume the FF itself just as the old loop did.\n\tint NextEntropyFF() {\n\t\twhile (position_ < bytes_) {\n\t\t\tif (position_ < blockStart_ || position_ - blockStart_ >= filled_) {\n\t\t\t\tconst int value = Get();\n\t\t\t\tif (value < 0) return -1;\n\t\t\t\tif (value == 0xFF) return 1;\n\t\t\t\tcontinue;\n\t\t\t}\n\t\t\tconst auto offset = static_cast<std::size_t>(position_ - blockStart_);\n\t\t\tconst auto count = static_cast<std::size_t>(std::min<std::uint64_t>(\n\t\t\t\tfilled_ - offset, bytes_ - position_));\n\t\t\tconst auto* start = buffer_ + offset;\n\t\t\tconst auto* found = static_cast<const unsigned char*>(std::memchr(start, 0xFF, count));\n\t\t\tif (found) {\n\t\t\t\tposition_ += static_cast<std::size_t>(found - start) + 1;\n\t\t\t\treturn 1;\n\t\t\t}\n\t\t\tposition_ += count;\n\t\t}\n\t\treturn 0;\n\t}\n\tint Get16() {\n".encode('ascii'), 1), ("\t\t\t\tconst int value = reader.Get();\n\t\t\t\tif (value < 0)\n\t\t\t\t\treturn Fail(r, reader.Pos(), \"Cannot read JPEG entropy data\", \"IO_ERROR\");\n\t\t\t\tif (value != 0xFF) continue;".encode('ascii'), "\t\t\t\tconst int found = reader.NextEntropyFF();\n\t\t\t\tif (found < 0)\n\t\t\t\t\treturn Fail(r, reader.Pos(), \"Cannot read JPEG entropy data\", \"IO_ERROR\");\n\t\t\t\tif (!found) break;".encode('ascii'), 1)],
    'source/JPEGsnoopDoc.cpp': [("CString(detail) : _T(\"MFC recovery error\")".encode('ascii'), "CString(detail) : CString(_T(\"MFC recovery error\"))".encode('ascii'), 1)],
    "source/DbSigs.h": [("LPTSTR\t\tstrXMake;".encode('ascii'), "LPCTSTR\t\tstrXMake;".encode('ascii'), 1), ("LPTSTR\t\tstrXModel;".encode('ascii'), "LPCTSTR\t\tstrXModel;".encode('ascii'), 1), ("LPTSTR\t\tGetIjgEntry(".encode('ascii'), "LPCTSTR\t\tGetIjgEntry(".encode('ascii'), 1), ("static LPTSTR\t\t\t\tm_sSwIjgList[];".encode('ascii'), "static LPCTSTR\t\t\t\tm_sSwIjgList[];".encode('ascii'), 1), ("static LPTSTR\t\t\t\tm_sXComSwList[];".encode('ascii'), "static LPCTSTR\t\t\t\tm_sXComSwList[];".encode('ascii'), 1)],
    "source/DbSigs.cpp": [("LPTSTR CDbSigs::GetIjgEntry(".encode('ascii'), "LPCTSTR CDbSigs::GetIjgEntry(".encode('ascii'), 1), ("LPTSTR pWildcard;".encode('ascii'), "LPCTSTR pWildcard;".encode('ascii'), 1), ("LPTSTR CDbSigs::m_sSwIjgList[]".encode('ascii'), "LPCTSTR CDbSigs::m_sSwIjgList[]".encode('ascii'), 1), ("LPTSTR CDbSigs::m_sXComSwList[]".encode('ascii'), "LPCTSTR CDbSigs::m_sXComSwList[]".encode('ascii'), 1)],
    "source/JfifDecode.h": [("LPTSTR\t\tstrName;".encode('ascii'), "LPCTSTR\t\tstrName;".encode('ascii'), 1)],
    "source/JPEGsnoopCore.cpp": [("strFnameOnly.Mid(nInd) : _T(\"\")".encode('ascii'), "strFnameOnly.Mid(nInd) : CString()".encode('ascii'), 1)],
    "source/MainFrm.cpp": [("_T(\"JPEGsnoop - Stopping Batch Processing...\") : title);".encode('ascii'), "_T(\"JPEGsnoop - Stopping Batch Processing...\") : static_cast<LPCTSTR>(title));".encode('ascii'), 1)],
    "source/Registry.cpp": [("\tDWORD disp;\r\n\tif (RegCreateKeyEx(m_base, m_path, 0, _T(\"\"),".encode('ascii'), "\tDWORD disp;\r\n\tTCHAR className[] = _T(\"\");\r\n\tif (RegCreateKeyEx(m_base, m_path, 0, className,".encode('ascii'), 4), ("\tDWORD disp;\r\n\tif (RegCreateKeyEx(m_base, m_path.c_str(), 0, _T(\"\"),".encode('ascii'), "\tDWORD disp;\r\n\tTCHAR className[] = _T(\"\");\r\n\tif (RegCreateKeyEx(m_base, m_path.c_str(), 0, className,".encode('ascii'), 2)],
}
CHANGED=[FILE]+sorted(PATCHES)
def expected_file(path,raw):
    if path==FILE:return expected(raw)
    for before,after,count in PATCHES[path]:
        assert raw.count(before)==count,(path,before,count)
        raw=raw.replace(before,after)
    return raw
def checked_checkout(path,raw,working):
    # Exact Git blobs are checked independently by source_gate. Windows may
    # materialize LF blobs with CRLF; accept only that checkout transformation.
    if working!=raw and working!=raw.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n'):
        raise AssertionError(('Unexpected checkout bytes',path))
    return working

def expected(raw):
    pattern=rb'<ItemDefinitionGroup Condition="[^"]*Release\|(x64|ARM64)\x27">[\s\S]*?</ItemDefinitionGroup>'
    def replace(m):
        s=m.group(0)
        assert s.count(b'<LanguageStandard>stdcpp14</LanguageStandard>')==1
        s=s.replace(b'<LanguageStandard>stdcpp14</LanguageStandard>',b'<LanguageStandard>stdcpp20</LanguageStandard>')
        if m.group(1)==b'x64':
            anchor=b'<AdditionalOptions>/Gw %(AdditionalOptions)</AdditionalOptions>'
            assert s.count(anchor)==1
            s=s.replace(anchor,b'<AdditionalOptions>/Gw /Os %(AdditionalOptions)</AdditionalOptions>')
        return s
    result,n=re.subn(pattern,replace,raw)
    assert n==2,n
    return result

def source_gate(base):
    current=Path(__file__).resolve().parents[1]
    assert git(base,'rev-parse','HEAD').decode().strip()==BASE
    a,b=tree(base),tree(current)
    assert len(a)==len(b)==135 and a.keys()==b.keys()
    assert {k for k in a if a[k]!=b[k]}==set(CHANGED)
    for root in (base,current):
        assert not git(root,'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    for path in CHANGED:
        assert expected_file(path,git(base,'show','HEAD:'+path))==git(current,'show','HEAD:'+path),path
    print('Exact Release C++20 and seven const/API fixes and bounded integrity scan; 125 other production blobs unchanged; original IDCT and x64 /Os PASS',flush=True)
    return {'changed':CHANGED,'unchanged':125,'standard':'stdcpp20','configurations':['Release|x64','Release|ARM64']}

def compiler_evidence(root,arch,std):
    paths=list((root/arch/'Release').rglob('CL.command.1.tlog'))
    assert paths,'Missing compiler command tracking logs'
    rows=[]
    for p in paths:
        data=p.read_bytes()
        text=data.decode('utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig',errors='replace')
        for line in text.splitlines():
            if not line.strip() or line.startswith('^'):continue
            if re.search(r'(?i)/std:c\+\+',line):
                assert re.search(r'(?i)/std:c\+\+'+std+r'(?:\s|$)',line),line
                assert re.search(r'(?i)(?:^|\s)/MT(?:\s|$)',line),line
                rows.append(line)
    assert rows,'No actual /std:c++'+std+' command evidence'
    return {'standard':std,'command_rows':rows}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--base',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True);p.add_argument('--name',required=True)
    a=p.parse_args();a.base=a.base.resolve();a.out=a.out.resolve();a.out.mkdir(parents=True,exist_ok=True)
    current=Path(__file__).resolve().parents[1]
    report={'status':'FAIL','architecture':a.arch,'errors':{}}
    def record(label,fn):
        try:report[label]=fn()
        except Exception:report['errors'][label]=traceback.format_exc()
    record('source',lambda:source_gate(a.base))
    def build():
        original={path:(a.base/path).read_bytes() for path in CHANGED}
        candidate={path:(current/path).read_bytes() for path in CHANGED}
        for path in CHANGED:
            before=git(a.base,'show','HEAD:'+path)
            after=git(current,'show','HEAD:'+path)
            assert expected_file(path,before)==after,path
            checked_checkout(path,before,original[path])
            checked_checkout(path,after,candidate[path])
        print('Exact raw Git patch and LF/CRLF checkout verification PASS',flush=True)
        try:
            x=snapshot(a.base,a.arch,a.name,a.out,'reference')
            c14=compiler_evidence(a.base,a.arch,'14')
            for path in CHANGED:(a.base/path).write_bytes(candidate[path])
            y=snapshot(a.base,a.arch,a.name,a.out,'candidate')
            c20=compiler_evidence(a.base,a.arch,'20')
            if a.arch=='x64':
                assert any(re.search(r'(?i)(?:^|\s)/Os(?:\s|$)',row) for row in c20['command_rows'])
                assert any(re.search(r'(?i)(?:^|\s)/O2(?:\s|$)',row) for row in c20['command_rows'])
        finally:
            for path in CHANGED:(a.base/path).write_bytes(original[path])
            source_gate(a.base)
        delta=compare(x,y)
        result={'old':x[0],'new':y[0],'size_delta':delta['delta_bytes'],'resource_count':len(x[0]['resources']),
                'comparison':delta,'compiler':{'reference':c14,'candidate':c20}}
        for label in ('reference','candidate'):
            imp=(a.out/label/'imports.txt').read_text(encoding='utf-8',errors='replace')
            result[label+'_dlls']=sorted(set(re.findall(r'(?im)^\s+([\w.-]+\.dll)\s*$',imp)))
            assert result[label+'_dlls'],'Missing import DLL evidence'
        return result
    if not report['errors']:record('pe',build)
    if 'pe' in report['errors']:
        for label in ('reference','candidate'):
            log=a.out/label/'build.log'
            if log.exists():
                for line in log.read_text(encoding='utf-8',errors='replace').splitlines():
                    if re.search(r'error [A-Z]+[0-9]+',line,re.I):print(line,flush=True)
    if 'pe' in report:
        pe=report['pe']
        if not pe['comparison']['exact_resources'] or pe['resource_count']!=129:report['errors']['resources']='PE resource payload difference'
        if pe['reference_dlls']!=pe['candidate_dlls']:report['errors']['imports']='Imported DLL set differs'
        if pe['size_delta']>0:report['errors']['size']='REVIEW_SIZE_GROWTH'
        old=a.out/'reference/product.exe';new=a.out/'candidate/product.exe'
        # Preserve actual product filename for UI/DB tests.
        old=old.rename(old.with_name(a.name+'.exe'));new=new.rename(new.with_name(a.name+'.exe'))
        record('runtime',lambda:{'reference':runtime(old,a.base,a.out/'old-profile'),'candidate':runtime(new,a.base,a.out/'new-profile')})
        if 'runtime' in report and report['runtime']['reference']!=report['runtime']['candidate']:report['errors']['runtime']='Runtime difference'
        record('local_db',lambda:db_gate(old,new,a.base,a.out,a.arch))
    report['status']='PASS' if not report['errors'] else 'FAIL'
    (a.out/'trial.json').write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding='utf-8')
    pe=report.get('pe',{})
    print('C++20 trial '+json.dumps({'status':report['status'],'errors':report['errors'],'source':report.get('source'),
        'size_delta':pe.get('size_delta'),'sections':pe.get('comparison',{}).get('section_deltas'),
        'resource_count':pe.get('resource_count'),'reference_dlls':pe.get('reference_dlls'),'candidate_dlls':pe.get('candidate_dlls'),
        'db001_status':report.get('local_db',{}).get('db001_status')}),flush=True)
    assert report['status']=='PASS'
if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--preflight']:
        sample=b'<ItemDefinitionGroup Condition="xRelease|x64\x27"><AdditionalOptions>/Gw %(AdditionalOptions)</AdditionalOptions><LanguageStandard>stdcpp14</LanguageStandard></ItemDefinitionGroup><ItemDefinitionGroup Condition="xRelease|ARM64\x27"><LanguageStandard>stdcpp14</LanguageStandard></ItemDefinitionGroup>'
        assert expected(sample).count(b'stdcpp20')==2
        for raw in (b'a\nb\n',b'a\r\nb\r\n',b'a\r\nb\n'):
            assert checked_checkout('fixture',raw,raw)==raw
            crlf=raw.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
            assert checked_checkout('fixture',raw,crlf)==crlf
            try:checked_checkout('fixture',raw,b'a\r\nc\r\n')
            except AssertionError:pass
            else:raise AssertionError('Unexpected checkout change accepted')
    elif len(sys.argv)==3 and sys.argv[1]=='--verify-source':source_gate(Path(sys.argv[2]))
    else:main()
