"""Recheck all P1.4a5 diagnostic table results and exact PE size deltas."""
import json,sys
from pathlib import Path
from P14SizeIdctDiagnosis import table_diff
from P13NetworkPEDiagnosis import sha
def main(root):
    q=json.loads((root/'size-idct-diagnosis.json').read_text(encoding='utf-8'))
    assert q['status']=='DIAGNOSTIC_COMPLETE' and q['eligible_size_and_table_candidates']==[]
    tables={v:(root/v/'idct-probe/tables.bin').read_bytes() for v in 'ACDE'}
    sizes={v:json.loads((root/v/'pe.json').read_text(encoding='utf-8'))['bytes'] for v in tables}
    assert sizes=={'A':4933632,'C':4946432,'D':4943872,'E':4943872}
    assert tables['A']==tables['D'] and tables['C']==tables['E'] and tables['A']!=tables['C']
    for pair,row in q['pairs'].items():
        assert row['table']==table_diff(tables[pair[0]],tables[pair[1]])
        assert row['pe']['delta_bytes']==sizes[pair[1]]-sizes[pair[0]]
    assert [q['pairs']['AC']['table']['tables'][k]['different_words'] for k in ('float','transpose','fixed')]==[978,978,7]
    print('Retained IDCT PASS_EVIDENCE_ONLY '+json.dumps({'sizes':sizes,'table_hashes':{v:sha(t) for v,t in tables.items()},'eligible':[]}),flush=True)
if __name__=='__main__':main(Path(sys.argv[1]))
