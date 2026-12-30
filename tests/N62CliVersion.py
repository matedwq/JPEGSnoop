"""Check CLI alignment against the actual frozen header before starting Windows jobs."""
from pathlib import Path
from tempfile import TemporaryDirectory

from N61OfflineSource import git, version
from NativeApplicationCommandLine import aligned_reference_version, cli_version
from P34NativeForensic import PIN


def declaration(value):
    return f'#define VERSION_STR L"{value}"\r\n'.encode('ascii')


def reject(raw,expected):
    try:
        cli_version(raw,expected)
    except AssertionError:
        return
    raise AssertionError('invalid CLI version accepted')


def check(folder):
    assert version()=='1.8.7'
    for value in ('1.8.6.8','1.8.6.9.1','1.8.6.9.9','1.8.7'):
        assert cli_version(declaration(value),value)==value
    for value in ('1.8.6','1.8.8','1.8.7.0.1','1.8.6.9.0','1.8.6.9.100','1.8.7a','1.8.7.','1.8.6.65536'):
        reject(declaration(value),value)
    raw=declaration('1.8.7')
    reject(raw,'1.8.7.0')
    reject(declaration('1.8.7.0'),'1.8.7')
    reject(raw+raw,'1.8.7')
    reject(raw+b' # define VERSION_STR invalid\n','1.8.7')
    reject(b'','1.8.7')
    # Exercise the real context manager with a read-only reference sentinel.
    path=folder/'source/source/snoop.h'
    path.parent.mkdir(parents=True)
    original=git('show',PIN+':source/snoop.h')
    path.write_bytes(original)
    sentinel=folder/'LegacyForensic.exe'
    marker=b'preflight sentinel only, no execution'
    sentinel.write_bytes(marker)
    for interrupted in (False,True):
        out=folder/str(interrupted)
        out.mkdir()
        try:
            with aligned_reference_version(folder,out) as record:
                assert record['native_version']=='1.8.7'
                expected=original.replace(b'#define VERSION_STR _T("1.8.6.8")',
                                          b'#define VERSION_STR _T("1.8.7")')
                assert path.read_bytes()==expected!=original
                if interrupted:
                    raise InterruptedError('intentional test interruption')
        except InterruptedError:
            assert interrupted
        assert record['build_completed'] is not interrupted
        assert all(record[k] for k in ('restored_exact','primary_unchanged','native_header_unchanged'))
        assert path.read_bytes()==original and sentinel.read_bytes()==marker
    print('PASS release CLI declaration, 13 rejected cases and two exact restoration paths')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    with TemporaryDirectory() as tmp:
        check(Path(tmp))
