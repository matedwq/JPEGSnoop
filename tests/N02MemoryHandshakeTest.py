"""Windows-only regression tests using the actual shared memory observer."""
from pathlib import Path
import subprocess
import tempfile

import WindowsNativeBatchRegression as batch

LIMIT = 768 * 1024**2
SOURCE = r'''
#include "WindowsNativeBatchMemory.h"

int wmain(int argc, wchar_t**) {
    if (argc > 1) return 0;
    return batch_test::FinishMemoryObservation() ? 0 : 104;
}
'''


def test():
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        exe = folder / 'instant.exe'
        (folder / 'instant.cpp').write_text(SOURCE, encoding='utf-8')
        subprocess.run(['cl', '/nologo', '/std:c++latest', '/W4', '/WX', '/EHsc', '/MT', '/O2',
                        '/I' + str(Path(__file__).resolve().parent), 'instant.cpp'], cwd=folder, check=True)
        subprocess.run([exe], timeout=10, check=True)
        for _ in range(32):
            metrics = {}
            result = batch.run_with_windows_memory([str(exe)], 10, metrics, LIMIT, final_sample=True)
            assert result.returncode == 0 and metrics['samples'] > 0 and metrics['terminal_sample'] is True
            batch.verify_memory(metrics, LIMIT, metrics['elapsed_seconds'])
        for args, limit in ((['skip'], LIMIT), ([], 1)):
            metrics = {}
            try:
                batch.run_with_windows_memory([str(exe), *args], 10, metrics, limit, final_sample=True)
            except AssertionError as exc:
                if limit == 1:
                    assert 'exceeded memory budget' in str(exc)
                else:
                    assert metrics['terminal_sample'] is False
            else:
                raise AssertionError('missing handshake or memory violation accepted')
    print('PASS live memory at exit, unmonitored launch, absent acknowledgment and strict limit')


if __name__ == '__main__':
    test()
