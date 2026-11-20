"""Check the native machine type, version strings and startup on ARM64 Windows."""
import argparse
import ctypes
from ctypes import wintypes
from pathlib import Path
import struct
import subprocess

ARM64 = 0xAA64
PE32_PLUS = 0x20B


def inspect(path):
    data = path.read_bytes()
    pe, = struct.unpack_from('<I', data, 0x3C)
    assert data[pe:pe+4] == b'PE\0\0'
    assert struct.unpack_from('<H', data, pe+4)[0] == ARM64, 'Expected ARM64 PE machine'
    assert struct.unpack_from('<H', data, pe+24)[0] == PE32_PLUS, 'Expected 64-bit PE'
    return data


def test_native_process(executable):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    user = ctypes.WinDLL('user32', use_last_error=True)
    check = kernel.IsWow64Process2
    check.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.USHORT), ctypes.POINTER(wintypes.USHORT))
    check.restype = wintypes.BOOL
    user.WaitForInputIdle.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    user.WaitForInputIdle.restype = wintypes.DWORD
    with subprocess.Popen([str(executable)]) as child:
        try:
            process = wintypes.USHORT()
            machine = wintypes.USHORT()
            handle = wintypes.HANDLE(int(child._handle))
            if not check(handle, ctypes.byref(process), ctypes.byref(machine)):
                raise ctypes.WinError(ctypes.get_last_error())
            assert (process.value, machine.value) == (0, ARM64), (process.value, machine.value)
            assert user.WaitForInputIdle(handle, 20000) == 0, 'ARM64 GUI failed to start'
            assert child.poll() is None, child.returncode
        finally:
            child.terminate()
    print('Windows reports native ARM64 execution. GUI startup passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe', type=Path)
    parser.add_argument('--harness', type=Path)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    binary = inspect(args.exe)
    info = ('JPEGsnoop Modern ARM64', 'Modern ARM64 build - 2026 by matedwq',
            'JPEGsnoop-1.8.6.6-ARM64.exe', '1.8.6.6')
    assert all(s.encode('utf-16le') in binary for s in info), 'ARM64 resource metadata mismatch'
    assert 'Modern x64 build - 2026 by matedwq'.encode('utf-16le') not in binary
    if args.harness:
        inspect(args.harness)
    print('PE32+ ARM64 and version resources verified.')
    if args.run:
        test_native_process(args.exe.resolve())
