"""Portable checks for the prospective owner-authorized literal RGB policy."""
import unittest
from P7ShellIconException import HEADER, SIZE, VARIANTS, match, verify_records

def frames(template=VARIANTS):
    a = bytearray(HEADER + bytes(SIZE - len(HEADER)))
    b = bytearray(a)
    for x, y, left, right in template:
        offset = 20 + (y*1024+x)*3
        a[offset:offset+3] = bytes(left)
        b[offset:offset+3] = bytes(right)
    return bytes(a), bytes(b)

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = frames()
    def check(self, a=None, b=None, arch='x64', dpi=96, scope='primary',
              mode='batch-complete', state='batch-preexisting-document-initial', controls=True, shell=True):
        return match(arch, dpi, scope, mode, state, self.a if a is None else a,
                     self.b if b is None else b, controls, shell)
    def test_exact_observed_both_directions(self):
        for a,b in ((self.a,self.b),(self.b,self.a)):
            row=self.check(a,b)
            self.assertIsNotNone(row)
            self.assertEqual(verify_records([row],'x64','primary'),1)
    def test_second_named_primary(self):
        self.assertIsNotNone(self.check(state='batch-preexisting-document-filename'))
    def test_folder_only_and_document(self):
        a,b=frames(VARIANTS[:18])
        for x,y in ((a,b),(b,a)):
            row=self.check(x,y,mode='document',state='save-report-initial')
            self.assertEqual((row['changed_pixels'],row['changed_channels']),(18,32))
            self.assertEqual(verify_records([row],'x64','primary'),1)
        self.assertIsNotNone(self.check(mode='document',state='open-2-initial',scope='preparation'))
    def test_preparation_only(self):
        self.assertIsNotNone(self.check(scope='preparation',state='open-2-initial'))
        self.assertIsNone(self.check(scope='preparation'))
    def test_no_general_tolerance(self):
        b=bytearray(self.b); b[-1]=1
        self.assertIsNone(self.check(b=bytes(b)))
    def test_partial_template_rejected(self):
        b=bytearray(self.b); x,y,*_=VARIANTS[0]; i=20+(y*1024+x)*3
        b[i:i+3]=self.a[i:i+3]
        self.assertIsNone(self.check(b=bytes(b)))
    def test_wrong_literal_colour_rejected(self):
        b=bytearray(self.b); x,y,*_=VARIANTS[0]; i=20+(y*1024+x)*3
        b[i]=b[i]+1
        self.assertIsNone(self.check(b=bytes(b)))
    def test_wrong_scope_rejected(self):
        for kw in (dict(arch='ARM64'),dict(dpi=120),dict(state='frame-after'),
                   dict(mode='first-run-accept'),dict(controls=False),dict(shell=False),dict(scope='unknown')):
            self.assertIsNone(self.check(**kw))
    def test_invalid_shape_or_equal_not_exception(self):
        self.assertIsNone(self.check(b=self.b[:-1]))
        self.assertIsNone(self.check(b=self.a))
    def test_duplicate_or_wrong_arch_record_rejected(self):
        row=self.check()
        for rows,arch in (([row,row],'x64'),([row],'ARM64')):
            with self.assertRaises(AssertionError): verify_records(rows,arch,'primary')

if __name__ == '__main__':
    unittest.main()
