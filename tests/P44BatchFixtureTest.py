"""Compare complete Batch fixtures to the serialized 0bf7cb9 inputs."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import P44ProductBatch as batch


class BatchFixture(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / 'batch'

    def check_fixture(self, stop, expected_bytes, expected_sha256):
        opened = []
        file_info = batch.file_info

        def read(path):
            opened.append(path.relative_to(self.root / 'input').as_posix())
            return file_info(path)

        with patch.object(batch, 'file_info', read):
            started = time.monotonic()
            result = batch.create_fixture(self.root, stop)
            elapsed = time.monotonic() - started
        self.assertCountEqual(opened, result['input_manifest'].keys())
        raw = json.dumps(result, ensure_ascii=True, indent=2).encode('ascii')
        self.assertEqual(batch.fingerprint(raw), {'bytes': expected_bytes, 'sha256': expected_sha256})
        print(f'Batch fixture verified {len(opened)} files in {elapsed:.3f} s', flush=True)
        return result

    def test_complete(self):
        self.check_fixture(False, 1512, 'db09d9ddb4746c24b76ac037e6e4ba5dd2d422aa13154cfa312e17d60bf4dc40')

    def test_stop_all_paths_and_reuse(self):
        expected = (281899, '4e8cec73760fdb9303657fd188cc51ccb519d2bb97dd74e7d9497eae59e8c98f')
        first = self.check_fixture(True, *expected)
        self.assertEqual(len(first['input_manifest']), 512)
        self.assertEqual(self.check_fixture(True, *expected), first)
        # A change to one expected identity must not affect another file.
        a, b = list(first['files'].values())[:2]
        for key in ('input', 'jpeg'):
            self.assertIsNot(a[key], b[key])

    def test_same_size_substitution_is_rejected(self):
        fixture = batch.create_fixture(self.root, True, count=2)
        target = self.root / 'input' / next(iter(fixture['input_manifest']))
        changed = bytearray(target.read_bytes())
        changed[-1] ^= 1
        target.unlink()  # detach exactly one hard link in our temporary directory
        target.write_bytes(changed)
        with self.assertRaises(AssertionError):
            batch.create_fixture(self.root, True, count=2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
