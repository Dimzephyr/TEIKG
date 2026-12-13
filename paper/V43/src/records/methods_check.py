"""Recompute the evidence checks and the four paired comparisons from distributed rows."""
from pathlib import Path
import csv, json, collections
P=Path(__file__).resolve().parents[1]
def read(name):
    with (P/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def stats(pairs):
    n=len(pairs)
    a,b=map(collections.Counter,zip(*pairs))
    z=sum(u==v for u,v in pairs)
    expected=sum(a[t]*b[t] for t in a)/(n*n)
    return (z,n,round(z*100/n,2),round((z/n-expected)/(1-expected),6))
h=read('corpus/reference_heading.csv')
assert len(h)==9938 and {a['id'] for a in h}=={a['id'] for a in read('replay_inputs/documents.csv')}
assert collections.Counter(a['heading_detected'] for a in h)=={'1':9453,'0':485}
print('End of search. Heading detected in 9453 papers. Full text searched to end in 485 of 9938.')
g=read('graph_model/relation_layers.csv')
assert len(g)==8 and sum(int(i['count']) for i in g if i['class']=='extracted')==276277
initial=[];repeat=[];combined=[]
old={r['blind_task_id']:r for r in read('source_audit/rule_task_pairs.csv')}
for r in read('source_audit/decision_rounds.csv'):
    t=old.pop(r['blind_task_id'])
    u=(r['first_left'],r['first_right'])
    initial.append(u)
    recheck=u[0]!=u[1]
    assert recheck==(t['targeted_recheck']=='True')==bool(r['recheck_left'])
    if recheck:
        u=r['recheck_left'],r['recheck_right']
        repeat.append(u)
    for side in ['left','right']:
        assert r[('recheck' if recheck else 'first')+'_action_'+side]==t['task_action_'+side]
    assert u==(t['decision_left'],t['decision_right'])
    combined.append(u)
assert not old
a,b,c=map(stats,(initial,repeat,combined))
assert a[0:2]==(613,673) and b[0:2]==(45,60) and c[0:2]==(658,673)
assert c[3]==round(json.loads((P/'source_audit/rule_agreement.json').read_text(encoding='utf-8-sig'))['task_decision_cohen_kappa'],6)
print('Development task decisions (agreeing, assessed, %, kappa) before reassessment, reassessed only, and combined:',a,b,c)
scope={'Grassland','Cropland','River'}
key=lambda r:(r['ecosystem'],r['indicator_id'])
rows=read('analysis/outputs/sel_route_matrices.csv')
lists=read('analysis/outputs/sel_route_lists.csv')
runs=['L0_V0','L2_V0','L0_V2','L2_V2']
def getmat(rt):return {key(r):r for r in rows if r['route']==rt and r['ecosystem'] in scope}
def getlist(rt):return {key(r) for r in lists if r['method']==rt and r['ecosystem'] in scope}
m0=getmat(runs[0]);l0=getlist(runs[0]);swaps=[]
for rt,dr,ds in zip(runs,[0,49,83,86],[0,0,21,21]):
    m=getmat(rt);l=getlist(rt)
    assert set(m0)==set(m) and len(m)==177 and len(l)==66
    for k in m:
        for f in ['core_document_count','all_mandatory_gates_pass','regional_transfer_score_0_2','data_availability_score_0_2','temporal_continuity_score_0_2','spatial_scale_match_score_0_2']:
            assert m[k][f]==m0[k][f]
    eligible=[k for k in m if m[k]['all_mandatory_gates_pass']=='True']
    assert len(eligible)==122
    assert sum(m[k]['eligible_merit_rank']!=m0[k]['eligible_merit_rank'] for k in eligible)==dr
    assert sum(m[k]['gate_status']!=m0[k]['gate_status'] for k in eligible)==ds
    swaps.append((l0-l,l-l0))
    print(rt,'ranks changed',dr,'eligibility class changed',ds,'exits',sorted(l0-l),'entries',sorted(l-l0))
assert swaps[0]==swaps[1]==(set(),set()) and swaps[2]==swaps[3]
assert swaps[3]==({('Grassland','IND-H-003'),('River','IND-H-042')},{('Grassland','IND-H-002'),('River','IND-H-034')})
base=read('selection/baseline_matrix.csv')
mapped=set(r['indicator_id'] for typ in ('health','service') for r in read('replay_inputs/config/'+typ+'_mapping.csv'))
assert len(base)==472
for r in base:
    m=r['entity_id'] in mapped
    assert m==(r['stage_d_2025_computable']=='True')
    valid=int(r['validation_feasibility_score_0_2'])
    assert (not m or valid==2) and (m or int(r['core_document_count'])>0)==(valid>=1)
    if r['all_mandatory_gates_pass']=='True':
        assert (m or int(r['core_document_count'])>0) and valid>=1
audit=read('source_audit/adjudicated_100.csv')
papers=read('analysis/outputs/case_priority_sample.csv')
assert len(audit)==len(set(a['document_id'] for a in audit))==100
assert len(papers)==len(set(r['document_id'] for r in papers))==11
assert all(r['same_paper_validation_claims']=='1' for r in papers)
assert sorted(collections.Counter(a['indicator_id'] for a in papers).values())==[2,3,3,3]
print('Passed mapping, precision sample, and targeted case checks. The full archive run additionally reconstructs the case sample.')

