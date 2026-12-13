"""Replay the two sample draws from per-paper claim counts in the original sampling order."""
from pathlib import Path
import numpy as np
import pandas as pd
base=Path(__file__).resolve().parent
FIRST=dict(limited=4,defined=6,selected=7,validated=7,mentioned=6,calculated=10,used=10)
SECOND=dict(used=6,calculated=6,selected=5,validated=4,defined=4)
TYPES=['Grassland','Cropland','River','Other_5_Ecosystems']
def draw(frame):
    rng=np.random.default_rng(20260731)
    chosen=set()
    selected=[]
    for action,n in FIRST.items():
        for g in TYPES:
            pool=frame[(frame.action==action)&(frame.eco_group==g)&(~frame.paper_order.isin(chosen))]
            ids=rng.choice(np.array(sorted(pool.paper_order.unique())),size=n,replace=False)
            count=pool.set_index('paper_order').size_after_exclusions
            for doc in ids:
                index=int(rng.integers(0,int(count.loc[doc])))+1
                selected.append((doc,g,action,index))
                chosen.add(doc)
    assert len(chosen)==200
    table=pd.DataFrame(selected,columns=['paper_order','eco_group','action','within_paper_order'])
    # The initial workbook randomized a separate 40-row follow-up flag before shuffling.
    # That flag was unused in the 100-claim design. Its draws affect the later RNG state.
    for action,n in dict(used=8,calculated=8,selected=6,validated=6,defined=4,limited=4,mentioned=4).items():
        rng.choice(table.index[table.action==action].to_numpy(),n,replace=False)
    table=table.iloc[rng.permutation(200)].reset_index(drop=True)
    table['audit_id']=[f'AUD-{i+1:03d}' for i in range(len(table))]
    rng=np.random.default_rng(20260831)
    subset=[]
    for action,n in SECOND.items():
        for g in TYPES:
            a=table[(table.action==action)&(table.eco_group==g)].sort_values('audit_id')
            subset+=list(rng.choice(a.index.to_numpy(),n,replace=False))
    sampled=table.loc[subset].iloc[rng.permutation(100)].reset_index(drop=True)
    sampled['simple_id']=[f'S-{i+1:03d}' for i in range(100)]
    return table,sampled
def main():
    order=pd.read_csv(base/'sampling_order.csv.gz')
    assert order.size_after_exclusions.sum()==210622-349
    assert order.loc[order.action.isin(SECOND),'size_after_exclusions'].sum()==63877
    first,final=draw(order)
    expected=pd.read_csv(base/'draw_key.csv')
    pd.testing.assert_frame_equal(first,expected)
    ref=pd.read_csv(base.parent/'source_audit/adjudicated_100.csv',dtype=str).sort_values('simple_id')
    for col,refcol in [('simple_id','simple_id'),('audit_id','audit_id'),('action','machine_claim_type'),('eco_group','eco_group')]:
        assert final[col].tolist()==ref[refcol].tolist()
    print('Reproduced all 200 initial draw positions and all 100 final claim assignments, including presentation order.')
if __name__=='__main__':main()

