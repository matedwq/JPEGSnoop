"""Compile the real Win32 management dialog and its original resources."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
src = root / 'source'
ui = src / 'native_ui'
flags = ['cl', '/nologo', '/std:c++latest', '/utf-8', '/EHsc', '/W4', '/WX',
         '/permissive-', '/O2', '/MT', '/DUNICODE', '/D_UNICODE', '/DNOMINMAX']

with TemporaryDirectory() as work:
    out = Path(work)
    subprocess.run([*flags, src/'build-tools/NativeUiResourceGenerator.cpp'],
                   cwd=out, check=True, timeout=90)
    subprocess.run([out/'NativeUiResourceGenerator.exe', out], cwd=out, check=True, timeout=10)
    subprocess.run([*flags, root/'tests/N62DatabaseDialog.cpp', ui/'MoreDialogs.cpp', ui/'DialogRuntime.cpp',
                    '/Fe:database.exe', 'NativeUiResources.res', 'user32.lib', 'gdi32.lib', 'comctl32.lib'],
                   cwd=out, check=True, timeout=120)
    subprocess.run([out/'database.exe'], cwd=out, check=True, timeout=30)
