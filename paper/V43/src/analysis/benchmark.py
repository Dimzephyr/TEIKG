"""Reconstruct the standards crosswalk before joining list identity and local availability."""
from pathlib import Path
import pandas as pd
import sys
from hashlib import sha256
base=Path(__file__).resolve().parent
out=base/'outputs'
a=Path(sys.argv[1])
data=a/'02_Literature_and_Evidence_Data'
scope=pd.read_csv(data/'indicator_scope.csv')
scope.ecosystem_id=scope.ecosystem_id.str.title()
v=pd.read_csv(data/'indicator_vocabulary.csv')
scope=scope[scope.indicator_id.isin(v.indicator_id)]
assert len(v)==59 and len(scope)==472
objectives=pd.read_csv(base/'inputs/targets.psv',sep='|',keep_default_na=False)
assert objectives.target.is_unique and len(objectives)==41
def parse(keys):
    return {'IND-'+k[0]+'-'+k[1:] for k in keys.split()}
def join(keys):
    return '|'.join(sorted(keys))
mapping=[]
for t in objectives.itertuples():
    sc=set(scope[(scope.ecosystem_id==t.ecosystem)&scope.in_vocabulary_scope].indicator_id)
    D,P=parse(t.direct),parse(t.proxy)
    assert D.isdisjoint(P) and (D|P)<=set(v.indicator_id)
    for i in v.itertuples():
        typ='direct' if i.indicator_id in D else ('proxy' if i.indicator_id in P else 'uncovered')
        ok=i.indicator_id in sc
        mapping.append([t.target,t.ecosystem,t.source,t.objective,t.applicable,i.indicator_id,i.indicator_name_en,int(ok),typ,
                        'NA' if not t.applicable else (typ if ok else 'outside scope')])
maptab=pd.DataFrame(mapping,columns='target ecosystem source objective applicable indicator_id indicator_name scope concept eligible_match'.split())
maptab.to_csv(out/'ext_links.csv',index=False)
# Method and measurement fields enter only here.
methods=pd.read_csv(out/'sel_lists.csv')
status=pd.read_csv(out/'reg_availability.csv')
meths=['Vocabulary']+sorted(methods.method.unique())
rows=[]
for t in objectives[objectives.applicable==1].itertuples():
    match=maptab[maptab.target==t.target].set_index('indicator_id')
    D=set(match[match.eligible_match=='direct'].index)
    P=set(match[match.eligible_match=='proxy'].index)
    local=status.loc[status.ecosystem==t.ecosystem].set_index('indicator_id')
    names=set(match[match.scope==1].index)
    numeric=set(local[local.measurable==1].index)
    strict=set(local[local.restricted==1].index)
    for m in meths:
        ids=names if m=='Vocabulary' else set(methods[(methods.method==m)&(methods.ecosystem==t.ecosystem)].indicator_id)
        assert ids<=names
        for k,mask in [('concept',names),('numeric',numeric),('restricted',strict)]:
            direct=D&ids&mask
            partial=P&ids&mask
            rows.append([t.target,t.source,t.ecosystem,t.objective,m,k,int(bool(direct)),int(bool(direct|partial)),join(direct),join(partial)])
r=pd.DataFrame(rows,columns='target source ecosystem objective method level direct extended direct_ids proxy_ids'.split())
r['module']=r.target.str[0]
r.to_csv(out/'ext_detail.csv',index=False)
groups=[]
for keys,x in r.groupby(['method','level']):
    for mod,letters in [('G','G'),('C','C'),('R','R'),('V','V'),('GCR','GCR'),('GVR','GVR')]:
        y=x[x.module.isin(list(letters))]
        assert y.target.is_unique and len(y)==sum(dict(G=3,C=17,V=3,R=14)[k] for k in letters)
        groups.append([*keys,mod,len(y),y.direct.sum(),y.extended.sum(),100*y.direct.mean(),100*y.extended.mean(),join(y[y.direct==1].target),join(y[y.extended==1].target)])
g=pd.DataFrame(groups,columns='method level module targets direct extended direct_pct extended_pct direct_targets extended_targets'.split())
g.to_csv(out/'ext_summary.csv',index=False)
# A fixed-quota comparison. Count indicator–ecosystem slots; never treat them as independent replicates.
summary=[]
for method,x in methods.groupby('method'):
    x=x.merge(status,on=['ecosystem','indicator_id','domain'],validate='one_to_one')
    assert len(x)==66 and x.scope_applies.all()
    for eco in ['Grassland','Cropland','River','Pooled']:
        y=x if eco=='Pooled' else x[x.ecosystem==eco]
        core=set(methods.loc[(methods.method=='M5')&(methods.actual_tier=='shared_core'),'indicator_id'])
        k={'Grassland':'G','Cropland':'C','River':'R','Pooled':'GCR'}[eco]
        sub=g[(g.method==method)&(g.module==k)].set_index('level')
        f=lambda l,c:sub.loc[l,c]
        summary.append([method,eco,len(y),y.measurable.sum(),100*y.measurable.mean(),y[y.domain!='service_monetary'].measurable.sum(),y.restricted.sum(),
                        *[y[y.domain==d].measurable.sum() for d in ['health','service_physical','service_monetary']],
                        sum(y.indicator_id.isin(core)),f('concept','targets'),*[f(l,c) for l in ['concept','numeric','restricted'] for c in ['direct','extended']]])
s=pd.DataFrame(summary,columns='method ecosystem places broad broad_pct nonmonetary restricted health physical monetary M5_core_places targets direct extended numeric_direct numeric_extended restricted_direct restricted_extended'.split())
assert s.loc[(s.method=='M5')&(s.ecosystem=='Pooled'),'M5_core_places'].item()==48
s.to_csv(out/'integrated.csv',index=False)
print(s[s.ecosystem=='Pooled'][['method','broad','nonmonetary','restricted','direct','extended','numeric_direct','numeric_extended']].to_string(index=False))


# Distinguish candidates with any deletion from unedited candidates that share percentile normalizers.
mat=pd.read_csv(out/'sel_matrices.csv')
B=mat[mat.scenario=='M5'].set_index(['ecosystem','indicator_id'])
T=mat[mat.scenario=='S1'].set_index(['ecosystem','indicator_id']).reindex(B.index)
diag=pd.DataFrame(index=B.index)
diag['claims_deleted']=B.evidence_count-T.evidence_count
diag['lost_supporting_papers']=B.core_document_count-T.core_document_count
for f in ['core_document_count','validated_document_count','recent_2020_2025_core_document_count','core_claim_type_diversity','core_p90','validated_p90','recent_p90','literature_support_score_0_2','eligible_merit_rank']:
    diag['base_'+f]=B[f];diag['deletion_'+f]=T[f]
diag['score_changed']=(B.literature_support_score_0_2!=T.literature_support_score_0_2)
diag['percentile_changed']=((B.core_p90!=T.core_p90)|(B.validated_p90!=T.validated_p90)|(B.recent_p90!=T.recent_p90))
diag['unedited_but_rescaled']=(diag.claims_deleted==0)&diag.score_changed
assert int(diag.claims_deleted.sum())==32 and int(diag.unedited_but_rescaled.sum())==189
assert diag.loc[diag.unedited_but_rescaled,'percentile_changed'].all()
diag.to_csv(out/'sel_normalization.csv')
# A separate mask for the target's proxy status, independent of the archive's proxy flag.
assert set(r[(r.method=='S2')&(r.level=='concept')&(r.direct==1)].target) ^ set(r[(r.method=='M5')&(r.level=='concept')&(r.direct==1)].target)=={'G01','R03'}
# Independent check of official grain figures against the scenario totals. The source reports areas in 1000 ha and output in 10,000 t.
ag=pd.read_csv(out/'reg_supply_aggregation.csv').query("area=='eligible_region'").iloc[0]
evidence=pd.read_csv(base/'inputs/references.csv').set_index('source')
grain=pd.DataFrame([['classified cropland scenario',ag.classified_cropland_ha,ag.grain_equivalent_capacity_t,ag.baseline_grain_yield_kg_per_ha,'TEIKG 1.0.0, 52375 eligible cells'],['official grain crops (sown)',692.4*1000,381.4*10000,5508.7,evidence.loc['GRAIN','url']]],columns=['definition','ha','tonnes','yield_kg_ha','source'])
grain.to_csv(out/'reg_grain_context.csv',index=False)
assert round(ag.baseline_grain_yield_kg_per_ha,1)==5508.7


