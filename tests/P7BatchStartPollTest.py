"""Portable tests of the actual bounded start-poll helper (no GUI emulation claim)."""
import ctypes as C
import unittest

from P7BatchStartPoll import poll_batch_start_text


class Fake:
    enumchild = object()
    klass = object()

    def __init__(self, handles=(42,), text='Batch processing started...\r\nBatch workers:', length=None, copied=None):
        self.handles = handles
        self.text = text
        self.length = len(text) if length is None else length
        self.copied = copied
        self.enumerations = 0
        self.calls = []

    def collect(self, callback, frame):
        assert callback is self.enumchild and frame == 7
        self.enumerations += 1
        assert self.enumerations == 1, 'second enumeration in one poll'
        return self.handles

    def iswindow(self, h): return h != 99
    def visible(self, h): return h != 98
    def txt(self, fn, h): return 'Button' if h == 97 else 'RICHEDIT50W'
    def controlid(self, h): return 42 if h == 96 else 59648

    def message(self, h, msg, *args):
        self.calls.append((h, msg))
        assert h == 42
        if msg == 0x000E:
            return self.length
        assert msg == 0x000D
        count, address = args
        assert count == self.length + 2
        copied = len(self.text) if self.copied is None else self.copied
        if 0 < copied <= count - 1:
            buf = (C.c_wchar * count).from_address(address)
            buf.value = self.text[:copied]
        return copied


class StartPoll(unittest.TestCase):
    def test_missing_and_filtered_handles(self):
        for handles in [(), (99, 98, 97, 96)]:
            f = Fake(handles)
            self.assertEqual(poll_batch_start_text(f, 7), ('missing', ''))
            self.assertEqual(f.calls, [])

    def test_empty(self):
        f = Fake(text='')
        self.assertEqual(poll_batch_start_text(f, 7), ('empty', ''))
        self.assertEqual(f.calls, [(42, 0x000E)])

    def test_empty_after_length(self):
        f = Fake(copied=0)
        self.assertEqual(poll_batch_start_text(f, 7), ('empty', ''))

    def test_single_handle_read(self):
        f = Fake((99, 42, 97))
        self.assertEqual(poll_batch_start_text(f, 7), ('text', f.text))
        self.assertEqual(f.calls, [(42, 0x000E), (42, 0x000D)])
        self.assertEqual(f.enumerations, 1)

    def test_duplicate_fails(self):
        with self.assertRaises(AssertionError):
            poll_batch_start_text(Fake((42, 43)), 7)

    def test_invalid_length_fails(self):
        for length in (-1, 4 * 1024 * 1024):
            with self.assertRaises(AssertionError):
                poll_batch_start_text(Fake(length=length), 7)

    def test_invalid_copy_fails(self):
        for copied in (-1, 999):
            with self.assertRaises(AssertionError):
                poll_batch_start_text(Fake(copied=copied), 7)

    def test_api_error_is_not_swallowed(self):
        f = Fake()
        def fail(*args): raise RuntimeError('message failure')
        f.message = fail
        with self.assertRaisesRegex(RuntimeError, 'message failure'):
            poll_batch_start_text(f, 7)


if __name__ == '__main__':
    unittest.main()
