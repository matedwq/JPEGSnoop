"""Public text version and four-word Windows version policy."""
import re
def numeric_version(version):
    if version=='1.8.7':return (1,8,7,0)
    assert re.fullmatch(r'\d+(?:\.\d+){3,4}',version),version
    parts=tuple(map(int,version.split('.')))
    assert all(0<=v<=65535 for v in parts),version
    if len(parts)==5:
        assert parts[:4]==(1,8,6,9) and 1<=parts[4]<=99,version
        parts=parts[:3]+(900+parts[4],)
    return parts
def numeric_csv(version):
    return ','.join(map(str,numeric_version(version)))
def filename(version,arch):
    numeric_version(version)
    assert arch in ('x64','ARM64')
    public='AMD64' if arch=='x64' and (version=='1.8.7' or len(version.split('.'))==5) else arch
    return f'JPEGsnoop-{version}-{public}.exe'
if __name__=='__main__':
    assert numeric_version('1.8.6.9')==(1,8,6,9)
    assert numeric_version('1.8.6.9.1')==(1,8,6,901)
    assert numeric_version('1.8.6.9.99')==(1,8,6,999)
    assert numeric_version('1.8.7')==(1,8,7,0)
    assert filename('1.8.7','x64')=='JPEGsnoop-1.8.7-AMD64.exe'
    assert filename('1.8.7','ARM64')=='JPEGsnoop-1.8.7-ARM64.exe'
    assert numeric_version('1.8.7.0')==(1,8,7,0)
    assert filename('1.8.6.9.1','x64')=='JPEGsnoop-1.8.6.9.1-AMD64.exe'
    assert filename('1.8.6.9','x64')=='JPEGsnoop-1.8.6.9-x64.exe'
    for bad in ('1.8.6','1.8.8','1.8.7.0.1','1.8.6.9.0','1.8.6.9.100','1.8.6.8.1','1.8.6.65536','1.8.6.9.1.2','1.8.6.9a'):
        try:numeric_version(bad)
        except AssertionError:pass
        else:raise AssertionError(('invalid version accepted',bad))
    print('PASS explicit version policy')
