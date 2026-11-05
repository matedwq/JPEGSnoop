"""Static regression guard for the Extract All single-parse control flow.

This verifies the C++ call-site structure; it is NOT a substitute for an
end-to-end Windows/MFC run and byte-for-byte comparison of recovered JPEGs.
Run: python3 tests/JpegLegacySingleParseSmoke.py
"""

from pathlib import Path


def verify():
    source = (Path(__file__).resolve().parent.parent / "source" / "JPEGsnoopCore.cpp")
    code = source.read_bytes().decode("latin-1")
    loop_begin = code.index("while (!bDoneBatch)")
    loop_end = code.index("} // bDoneBatch", loop_begin)
    loop = code[loop_begin:loop_end]

    # Exactly one full JPEG parse per extract-all iteration. The legacy
    # initial report pass (outside this loop) stays entirely unchanged.
    assert loop.count("AnalyzeFileDo();") == 1
    assert loop.count("++m_legacyStages.parseCalls;") == 1

    # Open once before the candidate loop, but start each following parse
    # from the same freshly loaded zero-offset window as AnalyzeOpen did.
    all_mode = code[code.index("// Extract All mode"):loop_begin]
    assert "if (!AnalyzeOpen())" in all_mode
    assert loop.count("AnalyzeOpen();") == 0
    assert loop.index("m_pWBuf->BufLoadWindow(0);") < loop.index("AnalyzeFileDo();")
    assert loop.index("AnalyzeFileDo();") < loop.index("ExportJpegPrepare(")
    assert loop.index("ExportJpegPrepare(") < loop.index("ExportJpegDo(")

    # Still perform the ORIGINAL independent signature search and prepare
    # the next offset. Missing EOI, malformed candidates and EOF remain
    # the responsibility of the untouched parser and search routines.
    assert loop.count("m_pWBuf->BufSearch(nStartPos,0xFFD8FF,3,true,nSearchPos)") == 1
    assert loop.index("ExportJpegDo(") < loop.index("m_pWBuf->BufSearch(")
    assert loop.index("m_pAppConfig->nPosStart = nSearchPos;") > loop.index("BufSearch(")
    assert loop.count("AnalyzeClose();") == 0
    assert "AnalyzeClose();" in code[loop_end:code.index("} // bExtractAllEn", loop_end)]
    assert "bDoneBatch = true;" in loop
    assert "nExportCnt++;" in loop

    # Critical: flag the next candidate dirty before searching. The sole
    # parse on the next iteration must still run the image's scan decoder
    # when pixel analysis is enabled; this is not a "skip decoding" change.
    assert loop.index("m_pJfifDec->ImgSrcChanged();") < loop.index("BufSearch(")
    jfif = (source.parent / "JfifDecode.cpp").read_bytes().decode("latin-1").replace("\r\n", "\n")
    assert "if (m_pImgSrcDirty) {\n\t\t\t\t\tm_pImgDec->DecodeScanImg(" in jfif
    assert "m_pImgSrcDirty = false;" in jfif

    # The batch log is written before Extract All and its forensic
    # initial analysis is deliberately not touched by this optimization.
    batch_begin = code.index("void CJPEGsnoopCore::DoBatchFileProcess(")
    batch_end = code.index("// --- END OF BATCH PROCESSING", batch_begin)
    batch = code[batch_begin:batch_end]
    assert batch.index("DoAnalyzeOffset(strFnameFile)") < batch.index("DoLogSave(strFnameLog)")
    assert batch.index("DoLogSave(strFnameLog)") < batch.index("DoExtractEmbeddedJPEG(")

    print("Extract All: one mandatory parse per candidate; existing signature search, "
          "export, log ordering and EOF path retained.")


if __name__ == "__main__":
    verify()
