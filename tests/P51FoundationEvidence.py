#!/usr/bin/env python3
"""Replay scoped P5.1 evidence and compare exact scalar/architecture rasters."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess

import P51NativeCodecs as foundation
import NativeCodecRevision as codec_revision


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def imports(raw, arch):
    """Bounded PE32+ import walk, including non-.dll import names and delays."""
    assert len(raw) >= 64 and raw[:2] == b"MZ"
    pe = struct.unpack_from("<I", raw, 60)[0]
    assert pe <= len(raw) - 24 and raw[pe:pe+4] == b"PE\0\0"
    machine, sections = struct.unpack_from("<HH", raw, pe+4)
    assert machine == {"x64":0x8664, "ARM64":0xaa64}[arch] and 1 <= sections <= 96
    size = struct.unpack_from("<H", raw, pe+20)[0]
    opt = pe+24
    assert size >= 224 and opt + size + sections*40 <= len(raw)
    assert struct.unpack_from("<H",raw,opt)[0] == 0x20b
    assert struct.unpack_from("<I",raw,opt+108)[0] >= 14
    table = [struct.unpack_from("<IIII",raw,opt+size+i*40+8) for i in range(sections)]
    headers = struct.unpack_from("<I",raw,opt+60)[0]
    def offset(rva, count):
        if rva < headers and count <= min(headers,len(raw))-rva:
            return rva
        for _, va, n, start in table:
            delta = rva-va
            if 0 <= delta and delta+count <= n and start+delta+count <= len(raw):
                return start+delta
        raise AssertionError(("invalid PE raw range",rva,count))
    assert struct.unpack_from("<II",raw,opt+112+13*8) == (0,0), "delay imports require separate qualification"
    rva, count = struct.unpack_from("<II",raw,opt+112+8)
    assert rva and count >= 20
    start = offset(rva,count)
    names=[]
    for pos in range(start,start+count-19,20):
        row=struct.unpack_from("<IIIII",raw,pos)
        if row == (0,0,0,0,0):
            assert names and len(names)==len(set(names))
            return sorted(names)
        name=bytearray()
        for i in range(256):
            ch=raw[offset(row[3]+i,1)]
            if ch==0:break
            name.append(ch)
        else:raise AssertionError("unterminated import name")
        assert name
        names.append(name.decode("ascii").lower())
    raise AssertionError("unterminated import table")


def source_manifest():
    root=foundation.ROOT
    paths=list((root/"source/native_codecs").rglob("*"))
    for p in (root/"tests").glob("P51*"):
        paths.extend(p.rglob("*") if p.is_dir() else [p])
    return {p.relative_to(root).as_posix():sha(p.read_bytes()) for p in sorted(paths) if p.is_file()}


def collect(folder: Path, require_avx=False, current_codec_revision=False):
    manifest=foundation.verify_provenance(current_codec_revision)
    report=json.loads((folder/"report.json").read_text(encoding="utf-8"))
    foundation.verify(report,current_codec_revision)
    assert report["provenance_sha256"]==sha((foundation.CODECS/"PROVENANCE.json").read_bytes())
    assert json.loads((folder/"adapter.json").read_text(encoding="utf-8"))==report["adapter"]
    archive=folder/report["archive"]["name"]
    assert archive.parent==folder and archive.stat().st_size==report["archive"]["bytes"]
    assert sha(archive.read_bytes())==report["archive"]["sha256"]
    tests={Path(p).stem for p in manifest["upstream_tests"]}
    assert {row["test"] for row in report["upstream_tests"]}==tests
    for row in report["upstream_tests"]:
        text=(folder/"logs"/("run-"+row["test"]+".log")).read_text(encoding="utf-8")
        assert sha(text.encode("utf-8"))==row["stdout_sha256"]
        assert "runtime error:" not in text and "Sanitizer" not in text, (row["test"],text)
    idct=(folder/"logs/run-jpeg_idct_tests.log").read_text(encoding="utf-8")
    color=(folder/"logs/run-jpeg_color_tests.log").read_text(encoding="utf-8")
    assert "IDCT automatic/scalar exact: 8585/8585 PASS" in idct
    assert "YCbCr exhaustive automatic/scalar exact: 16777216/16777216 PASS" in color
    assert "YCbCr unaligned/tail/guard: 258/258 PASS" in color
    avx="AVX2 capability: supported" in idct
    if require_avx:
        assert report["avx2_objects"] and avx and "AVX2 direct/scalar exact: 8570/8570 PASS" in idct
    if not report["avx2_objects"]:
        assert not avx and "unavailable, scalar fallback" in idct
    text=(folder/"logs/run-jpeg_final_tests.log").read_text(encoding="utf-8")
    assert "scalar-only linked decoder confirmed" in text
    large=re.findall(r"^JPEG whole image (generated-(?:baseline|progressive)) (\d+)x(\d+) input=(\d+) .*? BGRA_FNV64=([0-9a-f]+) exact PASS$",text,re.M)
    assert len(large)==8
    expected=[(641,479,8511,9107,"874573eaa5c0aed5"),(1921,1081,161604,172346,"e4092ed135396000"),
              (2561,1441,190498,202299,"59af4b6e91e06892"),(4033,3025,466505,494130,"7bfc181198762c4f")]
    normalized=[]
    for i,(w,h,a,b,digest) in enumerate(expected):
        for j,(kind,size) in enumerate((("generated-baseline",a),("generated-progressive",b))):
            want=(kind,str(w),str(h),str(size),digest)
            assert tuple(large[2*i+j])==want, (large[2*i+j],want)
            normalized.append({"kind":kind,"width":w,"height":h,"input_bytes":size,"bgra_fnv64":digest})
    assert "JPEG full decode automatic/scalar: 8/8 exact PASS" in text
    binaries={}
    if report["platform"]=="Windows":
        expected_exes=tests|{"P51NativeCodecsTest","P51NativeCodecsCli"}
        actual={p.stem:p for p in (folder/"bin").glob("*.exe")}
        assert actual.keys()==expected_exes
        for label,path in actual.items():
            data=path.read_bytes();names=imports(data,report["architecture"])
            assert not any(re.match(r"(?:mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-|lib(?:webp|heif|avif|jpeg|png|tiff)|windowscodecs|gdiplus)",n,re.I) for n in names),names
            assert all(n in {"kernel32.dll","kernelbase.dll","advapi32.dll","ntdll.dll"} or
                       n.startswith(("api-ms-win-core-","api-ms-win-security-")) for n in names),names
            binaries[label]={"bytes":len(data),"sha256":sha(data),"imports":names}
    else:
        for label in ("P51NativeCodecsTest","P51NativeCodecsCli"):
            data=(folder/"bin"/label).read_bytes()
            assert data[:6]==b"\x7fELF\x02\x01"
            assert struct.unpack_from("<H",data,18)[0]=={"x64":62,"ARM64":183}[report["architecture"]]
            binaries[label]={"bytes":len(data),"sha256":sha(data)}
    evidence={"schema":1,"status":codec_revision.status("PASS_FOUNDATION_EVIDENCE",current_codec_revision),"architecture":report["architecture"],
              "platform":report["platform"],"sanitizers":report["sanitizers"],"avx2_executed":avx,
              "source_revision":subprocess.check_output(["git","rev-parse","HEAD"],cwd=foundation.ROOT,text=True).strip(),
              "source_files":source_manifest(),"provenance_sha256":report["provenance_sha256"],
              "unchanged_tracked_source_manifest_sha256":report["unchanged_tracked_source_manifest_sha256"],
              "report_sha256":sha((folder/"report.json").read_bytes()),"archive":report["archive"],
              "binaries":binaries,"large_jpeg":normalized,"adapter":report["adapter"]}
    if current_codec_revision:
        evidence.update(codec_revision.report_fields(foundation.ROOT,True))
        assert evidence["current_codec_revision"]==report["current_codec_revision"]
        assert evidence["source_revision"]==report["source_revision"]
    (folder/"evidence.json").write_text(json.dumps(evidence,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    return evidence


def compare(folders, out, current_codec_revision=False):
    assert len(folders)>=2
    rows=[]
    for folder in folders:
        previous=json.loads((folder/"evidence.json").read_text(encoding="utf-8"))
        actual=collect(folder,previous["avx2_executed"],current_codec_revision)
        assert actual==previous
        rows.append(actual)
    first=rows[0]
    for row in rows[1:]:
        for key in ("source_revision","source_files","provenance_sha256","unchanged_tracked_source_manifest_sha256","large_jpeg","adapter"):
            assert row[key]==first[key], ("cross-platform exact evidence mismatch",key,row["architecture"],row["platform"])
    result={"status":codec_revision.status("PASS_EXACT_FOUNDATION_PARITY",current_codec_revision),"source_revision":first["source_revision"],
            "configurations":[{k:r[k] for k in ("platform","architecture","sanitizers","avx2_executed")} for r in rows],
            "upstream_suites_per_configuration":34,"adapter_cases":len(first["adapter"]["cases"]),
            "truncated_prefixes":first["adapter"]["prefix_rejections"],"large_jpeg_rasters":len(first["large_jpeg"]),
            "product_integration":False,"native_arm64_present":any(r["platform"]=="Windows" and r["architecture"]=="ARM64" for r in rows),
            "source_manifest_sha256":sha(json.dumps(first["source_files"],sort_keys=True).encode("utf-8"))}
    if current_codec_revision:
        result.update(codec_revision.report_fields(foundation.ROOT,True))
        assert all(row["current_codec_revision"]==result["current_codec_revision"] for row in rows)
    out.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders",nargs="+",type=Path)
    parser.add_argument("--require-avx2",action="store_true")
    parser.add_argument("--compare",type=Path)
    parser.add_argument("--current-codec-revision",action="store_true",
                        help="Require the exact current codec revision and fresh component evidence")
    args=parser.parse_args()
    folders=[p.resolve() for p in args.folders]
    if args.compare:
        result=compare(folders,args.compare.resolve(),args.current_codec_revision)
        print(json.dumps(result))
    else:
        assert len(folders)==1
        result=collect(folders[0],args.require_avx2,args.current_codec_revision)
        print(json.dumps({"status":result["status"],"binaries":len(result["binaries"]),"large_jpeg":len(result["large_jpeg"])}))


if __name__=="__main__":
    main()
