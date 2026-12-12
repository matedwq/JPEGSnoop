"""Independently verify pinned size trial reports, tables and raw PE sizes."""
import json,sys
from pathlib import Path
from P14SizeIdctDiagnosis import table_diff
def main(root):
    for arch,sizes,eligible in [('x64',{'A':4933632,'C':4946432,'D':4943872,'F':4636672,'G':4910592,'H':4636160},['F','G','H']),('ARM64',{'A':5454848,'C':5450240,'D':5448704},['D'])]:
        path=root/arch;q=json.loads((path/'size-trials.json').read_text(encoding='utf-8'))
        assert q['status']=='DIAGNOSTIC_COMPLETE' and q['architecture']==arch and q['eligible']==eligible
        tables={v:(path/v/'idct-probe/tables.bin').read_bytes() for v in sizes}
        for v,size in sizes.items():
            row=q['variants'][v];assert row['bytes']==size and row['exact_resources'] and row['same_dlls']
            assert (path/v/'product.exe').stat().st_size==size
            assert row['table']==table_diff(tables['A'],tables[v])
            assert (tables[v]==tables['A'])==(v!='C')
        print('Retained size trials PASS_EVIDENCE_ONLY '+json.dumps({'arch':arch,'sizes':sizes,'eligible':eligible}),flush=True)
if __name__=='__main__':main(Path(sys.argv[1]))
