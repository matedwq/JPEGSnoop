"""Local-only inventory. The SQLite file, traces and product output stay private."""
import csv
import hashlib
import mmap
import os
from pathlib import Path
import re
import sqlite3
import stat
from struct import pack, unpack_from

CHUNK = 1024*1024
ROLES = ('historical','stable','candidate')
KINDS = ('modern_jpeg','legacy_jpeg','other','repair','report','journal','video')


def comparison_name(name):
    # Only translate the new repair folders. The live disk paths remain
    # recorded locally for the separate byte-for-byte comparison.
    if not name.startswith('!repair/'):
        return name
    _,family,*grade,leaf = name.split('/')
    assert family.isalnum() and family==family.upper() and '.recovered.export.' in leaf
    assert grade in (['01_verified'],['02_partial','50-100pct'],['02_partial','under-50pct'],
                     ['02_partial','unknown'],['03_structure_only'],['04_unverified'])
    folder = {'JPEG':'JPG','APNG':'PNG'}.get(family,family)
    return folder+'_RECOVERED/'+leaf


def files(root, directory=None):
    # Same depth-first order as the application's Win32 catalog. Never follow
    # a junction, symbolic link or other reparse point into another tree.
    with os.scandir(directory or root) as entries:
        for item in entries:
            meta = item.stat(follow_symlinks=False)
            if item.is_symlink() or getattr(meta,'st_file_attributes',0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError(('reparse point',item.path))
            path = Path(item.path)
            if stat.S_ISDIR(meta.st_mode):
                yield from files(root,path)
            else:
                assert stat.S_ISREG(meta.st_mode)
                yield path.relative_to(root).as_posix(), path, meta


def identity(path):
    with path.open('rb') as stream:
        size = os.fstat(stream.fileno()).st_size
        digest = hashlib.file_digest(stream,'sha256').hexdigest()
    return size,digest


def equal_files(first,second):
    with first.open('rb') as a, second.open('rb') as b:
        while True:
            block = a.read(CHUNK)
            if block != b.read(CHUNK):
                return False
            if not block:
                return True


def spans(source,output):
    """All exact candidate offsets, including overlapping duplicates. No whole file copies."""
    with source.open('rb') as a, output.open('rb') as b:
        with mmap.mmap(a.fileno(),0,access=mmap.ACCESS_READ) as src, mmap.mmap(b.fileno(),0,access=mmap.ACCESS_READ) as obj:
            prefix = obj[:4096]
            start = 0
            while start <= len(src)-len(obj):
                start = src.find(prefix,start)
                if start < 0 or start+len(obj) > len(src):
                    break
                if all(src[start+i:start+min(i+CHUNK,len(obj))] == obj[i:i+CHUNK]
                       for i in range(len(prefix),len(obj),CHUNK)):
                    yield start
                start += 1


def offsets(source,output):
    signature = hashlib.sha256()
    count = 0
    first = -1
    for offset in spans(source,output):
        if not count:
            first = offset
        count += 1
        signature.update(offset.to_bytes(8,'little'))
    assert count, ('no exact source span',output)
    return first,count,signature.digest()


def relative(value,root):
    raw = re.sub(r'\\([\\trn])',lambda m: {'t':'\t','r':'\r','n':'\n','\\':'\\'}[m[1]],value)
    name = Path(raw).relative_to(root)
    assert not name.is_absolute() and '..' not in name.parts
    return name.as_posix()


def expand_rle_rows(raw,first,w,h):
    """Independent reconstruction of the one encoded alignment pixel per row."""
    assert w%4==3 and 0<h and (w+1)*h<=16*CHUNK
    out=bytearray(pack('<II',0,(w+1)*h))
    pixels=bytearray()
    pos=first
    for row in range(h):
        target=(row+1)*(w+1)
        while len(pixels)<target:
            assert pos+2<=len(raw)
            count,value=raw[pos:pos+2]
            pos+=2
            if count:
                pixels.extend(bytes([value])*count)
            else:
                assert value>=3 and pos+value+(value&1)<=len(raw)
                pixels.extend(raw[pos:pos+value])
                pos+=value+(value&1)
        assert len(pixels)==target and pixels[-1]==0
        if row+1<h or raw[pos:pos+2]==b'\0\0':
            assert raw[pos:pos+2]==b'\0\0'
            pos+=2
    assert raw[pos:]==b'\0\1'
    return raw[:16]+out+raw[24:first]+pixels


def resource_journal(reader,source,exports):
    assert reader.fieldnames==['source_file','source_offset','source_bytes','type','output_path','decision']
    saved,reused=set(),set()
    for row in reader:
        assert None not in row and row['type'] in ('BMP','ICO')
        original=source/relative(row['source_file'],source)
        start,size=int(row['source_offset']),int(row['source_bytes'])
        assert start>=0 and 40<=size<=16*CHUNK and start+size<=original.stat().st_size
        with original.open('rb') as stream:
            stream.seek(start)
            raw=stream.read(size)
        assert len(raw)==size
        header,w,h,planes,depth,compression,n,_,_,used,important=unpack_from('<IiiHHIIiiII',raw)
        assert header==40 and planes==1 and 0<w<=65535 and 0<abs(h)<=65535 and w*abs(h)<=8*CHUNK
        assert depth in (1,4,8,16,24,32)
        capacity=1<<depth if depth<=8 else 0
        colors=used or capacity
        assert important<=colors<=capacity
        first=40+4*colors
        assert first<size and not any(raw[43:first:4])
        stride=(w*depth+31)//32*4
        kind=row['type']
        target=exports/relative(row['output_path'],exports)
        assert target.parent==exports/'!repair'/kind/'01_verified'
        assert comparison_name(target.relative_to(exports).as_posix()).endswith('.'+kind.lower())
        if kind=='ICO':
            mask=(w+31)//32*4
            assert not compression and depth!=16 and w<=256 and h==2*w
            assert n in (w*stride,w*(stride+mask)) and size==first+w*(stride+mask)
            expected=pack('<HHHBBBBHHII',0,1,1,w%256,w%256,colors%256,0,1,depth,size,22)+raw
        else:
            if compression==1:
                assert depth==8 and h>0 and size==first+n
                with target.open('rb') as stream:
                    stream.seek(30)
                    if stream.read(4)==bytes(4):
                        raw=expand_rle_rows(raw,first,w,h)
            else:
                assert compression==0 and size==first+stride*abs(h)
                assert n==size-first or (not n and not start)
            expected=pack('<2sIHHI',b'BM',len(raw)+14,0,0,first+14)+raw
        assert target.stat().st_size==len(expected) and target.read_bytes()==expected
        if row['decision']=='SAVED':
            assert target not in saved
            saved.add(target)
        else:
            assert row['decision']=='EXACT_DUPLICATE_REUSED'
            reused.add(target)
    # Concurrent workers may journal a duplicate before the publishing worker.
    assert saved and reused<=saved


def journal(path,source,exports):
    """Verify every saved or reused part at the declared source position."""
    groups = {}
    with path.open(encoding='utf-8-sig',newline='') as stream:
        reader=csv.DictReader(stream,delimiter='\t',quoting=csv.QUOTE_NONE)
        if path.parent==exports/'!repair' and path.name.startswith('dib_occurrences'):
            return resource_journal(reader,source,exports)
        for row in reader:
            name = relative(row['source_file'],source)
            if 'output_path' not in row:
                assert (source/name).is_file()
                continue
            output = exports/relative(row['output_path'],exports)
            size, start = int(row['bytes']),int(row['source_offset'])
            assert output.stat().st_size == size > 0 and start >= 0
            part = int(row.get('part_offset',0))
            if 'part' in row:
                key = (name,start,row['group'])
                index,previous,total,n = groups.get(key,(0,0,int(row['stream_bytes']),int(row['parts'])))
                assert int(row['part']) == index+1 and part == previous
                assert (int(row['stream_bytes']),int(row['parts'])) == (total,n)
                assert row['decision'] in ('SAVED','EXACT_DUPLICATE_REUSED')
                groups[key] = (index+1,previous+size,total,n)
                if index+1 == n:
                    assert previous+size == total
                    del groups[key]
            with (source/name).open('rb') as a, output.open('rb') as b:
                a.seek(start+part)
                while block := b.read(CHUNK):
                    assert block == a.read(len(block)), ('journal span',path,name,start+part)
    assert not groups


class Inventory:
    def __init__(self,root,source):
        self.root = root
        self.source = source
        self.db = sqlite3.connect(root/'private.sqlite3')
        self.db.executescript('''
            CREATE TABLE inputs(id INTEGER PRIMARY KEY,path TEXT NOT NULL UNIQUE,
                bytes INTEGER,modified INTEGER,digest TEXT);
            CREATE TABLE outputs(role TEXT,path TEXT,kind TEXT,bytes INTEGER,digest TEXT,
                start INTEGER,locations INTEGER,offsets BLOB,disk_path TEXT,PRIMARY KEY(role,path)) WITHOUT ROWID;
            CREATE TABLE differences(baseline TEXT,path TEXT,kind TEXT,issue TEXT);
        ''')

    def scan(self,initial=False):
        live, empty = 0,0
        with self.db:
            for relative_name,path,meta in files(self.source):
                size,digest = identity(path)
                assert size == meta.st_size and path.stat().st_mtime_ns == meta.st_mtime_ns
                if size:
                    idx = live
                    live += 1
                else:
                    empty += 1
                    idx = -empty
                record = (idx,relative_name,size,meta.st_mtime_ns,digest)
                if initial:
                    self.db.execute('INSERT INTO inputs VALUES(?,?,?,?,?)',record)
                else:
                    stored = self.db.execute('SELECT * FROM inputs WHERE id=?',(idx,)).fetchone()
                    assert stored == record, ('input changed',relative_name)
                if (live+empty)%10000 == 0:
                    print('Проверено входных файлов',live+empty,flush=True)
            assert live > 0 and self.db.execute('SELECT COUNT(*) FROM inputs').fetchone() == (live+empty,)
        return live,empty

    def capture(self,role,work,expected):
        assert role in ROLES
        counts = dict.fromkeys(KINDS,0)
        for area in ('logs','exports'):
            directory = work/area
            with self.db:
                for name,path,meta in files(directory):
                    assert '.writing.' not in name.lower() and meta.st_size > 0
                    first,found,locations = -1,0,None
                    if area == 'logs':
                        assert name.endswith('_report.txt')
                        assert self.db.execute('SELECT 1 FROM inputs WHERE path=? AND bytes>0',
                                               (name[:-len('_report.txt')],)).fetchone()
                        kind = 'report'
                    elif path.suffix.lower() == '.tsv':
                        journal(path,self.source,directory)
                        kind = 'journal'
                    elif any(part.upper().endswith('_RECOVERED') or part.upper() in ('RECOVERED','!REPAIR')
                             for part in Path(name).parts[:-1]):
                        kind = 'repair'
                    else:
                        match = re.match(r'^([0-9]{8,})_(.+)$',path.name)
                        assert match, ('unrecognized export',path)
                        row = self.db.execute('SELECT path FROM inputs WHERE id=?',(int(match[1]),)).fetchone()
                        assert row and match[2].casefold().startswith(Path(row[0]).name.casefold()+'.'), (row,path)
                        first,found,locations = offsets(self.source/row[0],path)
                        family = Path(name).parts[0].upper()
                        if family == 'JPG':
                            kind = 'modern_jpeg' if '.carver.' in match[2][len(Path(row[0]).name):] else 'legacy_jpeg'
                        else:
                            kind = 'video' if family == 'VIDEO' else 'other'
                    size,digest = identity(path)
                    assert size == meta.st_size and path.stat().st_mtime_ns == meta.st_mtime_ns
                    self.db.execute('INSERT INTO outputs VALUES(?,?,?,?,?,?,?,?,?)',
                        (role,area+'/'+(comparison_name(name) if kind=='repair' else name),kind,
                         size,digest,first,found,locations,area+'/'+name))
                    counts[kind] += 1
        assert counts['report'] == expected
        return counts

    def compare(self,baseline):
        assert baseline in ROLES[:2]
        total = dict.fromkeys(('equal','different','missing','extra'),0)
        with self.db:
            for path,kind,size,digest,first,count,locations,disk_path in self.db.execute(
                    'SELECT path,kind,bytes,digest,start,locations,offsets,disk_path FROM outputs WHERE role=?',(baseline,)):
                actual = self.db.execute('SELECT kind,bytes,digest,start,locations,offsets,disk_path FROM outputs '
                    'WHERE role=? AND path=?',('candidate',path)).fetchone()
                if actual is None:
                    issue = 'missing'
                elif actual[:-1] != (kind,size,digest,first,count,locations) or not equal_files(
                        self.root/baseline/disk_path,self.root/'candidate'/actual[-1]):
                    issue = 'different'
                else:
                    total['equal'] += 1
                    continue
                total[issue] += 1
                self.db.execute('INSERT INTO differences VALUES(?,?,?,?)',(baseline,path,kind,issue))
            for path,kind in self.db.execute('''SELECT path,kind FROM outputs c WHERE c.role='candidate'
                    AND NOT EXISTS (SELECT 1 FROM outputs b WHERE b.role=? AND b.path=c.path)''',(baseline,)):
                total['extra'] += 1
                self.db.execute('INSERT INTO differences VALUES(?,?,?,?)',(baseline,path,kind,'extra'))
        return total
