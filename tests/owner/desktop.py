"""Win32 controller for the ordinary product. No registry writes or input synthesis."""
import ctypes as C
from ctypes import wintypes as W
import re
import subprocess
import time

U = C.WinDLL('user32', use_last_error=True)
PTR, LPARAM = C.c_size_t, C.c_ssize_t
CB = C.WINFUNCTYPE(W.BOOL, W.HWND, LPARAM)


def api(name, result, *args):
    fn = getattr(U, name)
    fn.restype, fn.argtypes = result, args
    return fn


enum = api('EnumWindows', W.BOOL, CB, LPARAM)
children = api('EnumChildWindows', W.BOOL, W.HWND, CB, LPARAM)
pid = api('GetWindowThreadProcessId', W.DWORD, W.HWND, C.POINTER(W.DWORD))
visible = api('IsWindowVisible', W.BOOL, W.HWND)
enabled = api('IsWindowEnabled', W.BOOL, W.HWND)
window_class = api('GetClassNameW', C.c_int, W.HWND, W.LPWSTR, C.c_int)
menu = api('GetMenu', W.HMENU, W.HWND)
menu_state = api('GetMenuState', W.UINT, W.HMENU, W.UINT, W.UINT)
control_id = api('GetDlgCtrlID', C.c_int, W.HWND)
dpi = api('GetDpiForWindow', W.UINT, W.HWND)
get_context = api('GetWindowDpiAwarenessContext', W.HANDLE, W.HWND)
awareness = api('GetAwarenessFromDpiAwarenessContext', C.c_int, W.HANDLE)
is_iconic = api('IsIconic', W.BOOL, W.HWND)
show = api('ShowWindow', W.BOOL, W.HWND, C.c_int)
send = api('SendMessageTimeoutW', LPARAM, W.HWND, W.UINT, PTR, LPARAM, W.UINT, W.UINT, C.POINTER(PTR))
post = api('PostMessageW', W.BOOL, W.HWND, W.UINT, PTR, LPARAM)
BATCH = 32885


def collect(fn, *args):
    handles = []

    @CB
    def save(h, _):
        if visible(h):
            handles.append(h)
        return True
    fn(*args, save, 0)
    return handles


def klass(h):
    buf = C.create_unicode_buffer(256)
    window_class(h, buf, len(buf))
    return buf.value.upper()


def message(h, m, w=0, l=0):
    result = PTR()
    if not send(h, m, w, l, 2, 10000, C.byref(result)):
        raise OSError('UI message timeout')
    return result.value


def text(h):
    n = message(h, 0xe)
    assert n < 16*1024*1024
    buf = C.create_unicode_buffer(n+2)
    assert message(h, 0xd, len(buf), C.addressof(buf)) <= n+1
    return buf.value


def control(parent, identifier):
    found = [h for h in collect(children, parent) if control_id(h) == identifier]
    assert len(found) == 1, ('control', identifier)
    return found[0]


def owned(process):
    if process.poll() is not None:
        raise RuntimeError('unexpected application exit')
    result = []
    for h in collect(enum):
        ident = W.DWORD()
        pid(h, C.byref(ident))
        if ident.value == process.pid:
            result.append(h)
    return result


def wait(test, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = test()
        if result:
            return result
        time.sleep(.1)
    raise TimeoutError('product window timeout')


def open_product(exe, work):
    p = subprocess.Popen([str(exe)], cwd=work, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def find():
        frames = [h for h in owned(p) if menu(h) and enabled(h)
                  and menu_state(menu(h), BATCH, 0) != 0xffffffff]
        assert len(frames) <= 1
        return frames[0] if frames else None

    # First-run license or product dialogs must be reviewed by the owner.
    window = wait(find, 600)
    if is_iconic(window):
        show(window, 9)
        wait(lambda: not is_iconic(window), 10)
    assert dpi(window) > 0
    return p, window


def review(exe, work):
    p, window = open_product(exe, work)
    before = (dpi(window), awareness(get_context(window)))
    print('Фактический масштаб окна', before[0]*100/96, '%')
    print('Проверьте главное окно, Batch и настройки. Вернитесь в консоль, оставив программу открытой.')
    answer = input('Введите OK, если текст и кнопки видны полностью, либо FAIL при ошибке > ')
    assert window in owned(p) and enabled(window)
    assert before == (dpi(window), awareness(get_context(window)))
    assert post(window, 0x10, 0, 0)
    assert p.wait(timeout=60) == 0
    return before, answer.strip() == 'OK'


def batch(exe, source, work, count):
    p, window = open_product(exe, work)
    actual_dpi = dpi(window)
    assert post(window, 0x111, BATCH, 0)

    def dialogs():
        return [h for h in owned(p) if klass(h) == '#32770']

    dialog = wait(lambda: next((h for h in dialogs() if text(h) == 'Batch Processing'), None), 60)
    assert not enabled(window)
    fields = {1128: source, 1129: work/'logs', 1130: work/'exports', 1132: 1, 1133: '*', 1142: 2048, 1141: 200}
    for identifier, value in fields.items():
        buf = C.create_unicode_buffer(str(value))
        assert message(control(dialog, identifier), 0xc, 0, C.addressof(buf))
    for identifier, value in ((1143, 0), (1144, 2)):
        field = control(dialog, identifier)
        assert message(field, 0x14e, value) == value
        message(dialog, 0x111, identifier | (1 << 16), field)
    for identifier, value in ((1140, 0), (1117, 1), (1139, 1)):
        field = control(dialog, identifier)
        if message(field, 0xf0) != value:
            message(field, 0xf5)
        assert message(field, 0xf0) == value
    for identifier, value in fields.items():
        assert text(control(dialog, identifier)) == str(value)
    assert message(control(dialog, 1143), 0x147) == 0 and message(control(dialog, 1144), 0x147) == 2
    assert post(control(dialog, 1), 0xf5, 0, 0)
    wait(lambda: dialog not in owned(p), 60)
    start = time.monotonic()

    def notice():
        for h in dialogs():
            labels = [text(c) for c in collect(children,h) if klass(c) == 'STATIC']
            if 'Batch Processing Complete!' in labels:
                return h
            if any('failed' in label.lower() or 'stopped' in label.lower() for label in labels):
                raise RuntimeError('Batch failed or stopped')
        return None

    # No forced process termination. A long owner run can be stopped from the product.
    while not (finished := notice()):
        time.sleep(min(2, .12+(time.monotonic()-start)/120))
    elapsed = int((time.monotonic()-start)*1000)
    # The MFC frame and the nested view reuse AFX_IDW_PANE_FIRST.
    # Select the visible RichEdit, as in P122RuntimeBaseline.full_analysis_text.
    views = [h for h in collect(children,window)
             if klass(h) == 'RICHEDIT50W' and control_id(h) == 59648]
    assert len(views) == 1, ('visible Batch analysis views',len(views))
    status = text(views[0])
    assert status
    (work/'private-batch.txt').write_text(status, encoding='utf-8')
    buttons = [h for h in collect(children,finished) if control_id(h) in (1,2) and text(h) == 'OK']
    assert len(buttons) == 1 and post(buttons[0], 0xf5, 0, 0)
    wait(lambda: enabled(window), 30)
    assert post(window, 0x10, 0, 0)
    assert p.wait(timeout=60) == 0
    workers = re.findall(r'^Batch workers: requested (\d+), started (\d+), input files (\d+)\r?$',status,re.M)
    assert workers == [('1','1',str(count))], workers
    assert 'Batch processing started...' in status and 'Batch processing complete' in status
    assert 'Batch processing failed:' not in status and 'Batch processing stopped:' not in status
    return actual_dpi, elapsed
