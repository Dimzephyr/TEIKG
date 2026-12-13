"""Check the inspection queue from numbered rows with no paper text or bibliographic keys."""
from pathlib import Path
from collections import Counter
from random import Random
import csv,gzip,hashlib
ROOT=Path(__file__).resolve().parents[1]
def main():
    with gzip.open(ROOT/'source_audit/inspection.csv.gz','rt',encoding='utf8',newline='') as fh:
        a=list(csv.DictReader(fh))
    assert len(a)==95565 and all(v["pass_mask"]=="11111111" and int(v["row"])==k for k,v in enumerate(a,1))
    eligible=[v for v in a if v["beyond_mention"]=="1"]
    low={v["row"] for v in eligible if float(v["priority"])<0.65}
    nx={v["row"] for v in eligible if v["ningxia_title"]=="1"}
    drawn={v["row"] for v in Random(20260729).sample(eligible,round(.20*len(eligible)))}
    assert len(eligible)==29320 and min(float(v["priority"]) for v in eligible)==.68
    assert (len(low),len(nx),len(drawn),len(nx&drawn),len(nx|low|drawn))==(0,27,5864,4,5887)
    assert {v['row'] for v in a if v['in_inspection_queue']=='1'}==nx|low|drawn
    with open(ROOT/'source_audit/adjudicated_100.csv',encoding='utf-8-sig',newline='') as fh:
        audit=list(csv.DictReader(fh))
    for v in audit:
        k=hashlib.sha256((v['evidence_id']+'|'+v['indicator_id']).encode('utf8')).hexdigest().upper()[:20]
        assert v['claim_id']=='CLM-'+k
    assert len(audit)==100
    with open(ROOT/'source_audit/rule_task_pairs.csv',encoding='utf-8-sig',newline='') as fh:
        tasks=list(csv.DictReader(fh))
    prob=[v for v in tasks if v['target_probability_sample']=='True']
    assert (len(tasks),len(prob),sum(r['targeted_recheck']=='True' for r in prob))==(673,400,46)
    assert abs(sum(float(r['analysis_weight']) for r in prob)-2789)<1e-6
    print('Verified 95,565 recorded structural outcomes, the 5,887 inspection records, 100 claim hashes and the rule agreement subsets.')
if __name__=='__main__':main()

