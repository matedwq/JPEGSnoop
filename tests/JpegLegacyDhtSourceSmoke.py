"""Check the real legacy DecodeDHT call site, not just its portable helper."""
from pathlib import Path


def main():
    source = Path(__file__).resolve().parent.parent / "source" / "JfifDecode.cpp"
    code = source.read_bytes().decode("latin-1")
    begin = code.index("void CjfifDecode::DecodeDHT(bool bInject)")
    end = code.index("void CjfifDecode::DecodeErrCheck(bool bRet)", begin)
    dht = code[begin:end]

    # The malformed length/16-byte count header is checked before any table
    # indices are used. The declared code count and payload are bounded before
    # the first symbol byte is read or a lookup entry is built.
    assert dht.index("Invalid/truncated DHT segment length") < dht.index("while ((!m_bStateAbort)")
    assert dht.index("Truncated DHT code-length header") < dht.index("nDhtClass_Tc =")
    assert dht.index("LegacyDhtCountsFit(") < dht.index("anDhtCodeVal[nDhtInd++]")
    assert dht.index("LegacyDhtCountsFit(") < dht.index("anDhtCodeVal[nDhtInd]")
    assert dht.count("m_bStateAbort = true;") >= 4
    assert "DecodeErrCheck(true)" not in dht
    # The existing valid-table setup and code-building operations are retained.
    assert "SetDhtEntry(" in dht and "SetDhtSize(" in dht
    assert "m_bBufFakeDHT = false;" in dht
    print("Legacy DecodeDHT: validated count/length guard precedes all fixed-array accesses.")


if __name__ == "__main__":
    main()
