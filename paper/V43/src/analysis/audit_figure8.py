"""Figure 8. Audit paired outputs, reproduce weight draws, and build plot inputs.
Run after selection.py, regional.py and benchmark.py. Argument: TEIKG release root.
"""
from pathlib import Path
import sys, hashlib
import pandas as pd
import numpy as np

O = Path(__file__).resolve().parent/'outputs'
read = lambda file: pd.read_csv(O/(file+'.csv'),float_precision='round_trip')
def save(name,rows):
    pd.DataFrame(rows).to_csv(O/('fig8_'+name+'.csv'),index=False,lineterminator='\n')
keys = ['ecosystem','indicator_id']
focal = ['Grassland','Cropland','River']
full = read('sel_matrices')
members = read('sel_lists')
event = read('sel_propagation_details')
integrated = read('integrated')
Wfile = Path(sys.argv[1])/'03_Indicator_Selection/weight_draws.csv'
W = pd.read_csv(Wfile,float_precision='round_trip')
assert W.shape == (5000,7) and np.array_equal(W.iloc[:,0].values,np.arange(5000))
cols = W.columns[1:].tolist()
draw = W[cols].to_numpy()
seed_draw = np.random.default_rng(20260801).dirichlet(np.full(6,20.),size=5000)
assert np.allclose(draw,seed_draw,atol=1e-15,rtol=0)
def frame(s):
    m=full.loc[full.scenario.eq(s)].set_index(keys,verify_integrity=True).sort_index()
    assert len(m)==472 and m.index.to_frame(index=False).groupby('ecosystem').size().eq(59).all()
    assert len(m.index.get_level_values(1).unique())==59
    return m
names=['M5','S1','S2','M4','S3']
mats = {s:frame(s) for s in names}
B=mats['M5']
E=B.all_mandatory_gates_pass
F=B.index.get_level_values(0).isin(focal)
P='core_document_count'
V='validated_document_count'
R='recent_2020_2025_core_document_count'
L=cols[0]; C=cols[-1]
A='applicability_score_0_100'; Z='selection_merit_0_100'; J='eligible_merit_rank'; K='addition_pool_rank'
T='top_set_selection_probability'; U='weight_rank_stability_0_1'
params={P:'core_p90',V:'validated_p90',R:'recent_p90'}
def literature(m,ref):
    def norm(k):
        return (np.log1p(m[k])/np.log1p(ref[params[k]].clip(lower=1))).clip(0,1)
    return (2*(.5*norm(P)+.25*norm(V)+.15*norm(R)+.1*m.core_claim_type_diversity/5)).where(m[P].gt(0),0).round(6)
def diff(x,y,eps=1e-8):
    assert x.index.equals(y.index)
    return (x.isna() ^ y.isna()) | ((x-y).abs()>eps)
def chosen(m):return m.selection_class.isin(['cross_type_core','type_specific','monetary_value_separate'])
def pairset(df):return set(map(tuple,df[keys].values.tolist()))
def ls(s):return members.loc[members.method.eq(s)]
def n(x):return int(x.sum())
def assert_close(x,y,tol=1e-7):
    assert np.allclose(x,y,equal_nan=True,atol=tol,rtol=0),np.nanmax(np.abs(np.array(x)-np.array(y)))
p90=[]; draws=[]; pools=[]; obs=[]; counts=[]; tolrows=[]; audit=[]
for s,m in mats.items():
    assert m.index.equals(B.index) and m.all_mandatory_gates_pass.equals(E)
    assert m.domain.equals(B.domain) and m.scope_values.equals(B.scope_values)
    assert not m[[P,V,L,C,A,Z]].isna().any().any()
    assert m[J].notna().equals(E) and m.perturbed_score_mean_0_100.notna().equals(E)
    for col,q in params.items():
        independently=m.groupby(level=0)[col].transform(lambda v: max(float(np.percentile(v,90)),1.))
        assert_close(independently,m[q])
    if s not in {'M4','S3'}: assert_close(literature(m,m),m[L])
    for eco,rows in m.groupby(level=0):
        p90.append(dict(scenario=s,ecosystem=eco,**{q:round(rows[q].iloc[0],6) for q in params.values()}))
    assert_close(m[A],(100*m[cols].sum(axis=1)/12).round(6),1.1e-6)
    assert_close(m.loc[~E,Z],m.loc[~E,A]*.5,5.1e-7)
    assert m.loc[~E,[U,T,'pareto_front']].eq(0).all().all()
    high=m[E]
    assert_close(high[Z],.5*high[A]+.2*high.perturbed_score_mean_0_100+15*high[T]+10*high[U]+5/high.pareto_front,5.1e-7)
    for (eco,dom),g in high.reset_index().groupby(['ecosystem','domain']):
        stat=g[cols].to_numpy() @ draw.T / 2 * 100
        err=abs(stat.mean(axis=1)-g.perturbed_score_mean_0_100.to_numpy()).max()
        assert err<1e-9,(s,eco,dom,err)
        draws.append(dict(scenario=s,ecosystem=eco,domain=dom,draw_count=len(draw),eligible=len(g),
                       draw_file_sha256=hashlib.sha256(Wfile.read_bytes()).hexdigest(),max_mean_abs_error=round(err,10)))
        for k,part in [(J,g),(K,g[g.scope_values.ne('all') & g.domain.isin(['health','service_physical'])])]:
            if part.empty:continue
            ranked=part.sort_values([Z,T,P,'indicator_id'],ascending=[False,False,False,True],kind='stable')
            assert np.array_equal(ranked[k].values,np.arange(1,len(part)+1))
            if k==K and eco in focal:
                ids=set(ls(s).query("ecosystem==@eco and domain==@dom and actual_tier=='addition'").indicator_id)
                assert len(ids)==2 and set(ranked.iloc[:2].indicator_id)==ids
                for _,r in ranked.iterrows():
                    pools.append(dict(scenario=s,ecosystem=eco,domain=dom,indicator_id=r.indicator_id,
                                      rank=int(r[K]),pool_size=len(part),full_domain_rank=int(r[J]),selected=r.indicator_id in ids,
                                      score=r[Z],top_probability=r[T],papers=r[P]))
    assert len(ls(s))==len(pairset(ls(s)))==66
    assert pairset(ls(s))==set(m.index[F & chosen(m)]),(s,m.selection_class.value_counts())
    if s=='M5':continue
    edited=event[event.scenario.eq(s)].set_index(keys,verify_integrity=True).edited_claims.reindex(B.index,fill_value=0)
    if s in {'M4','S3'}: edited=pd.Series(0,index=B.index)
    if s=='S1':assert edited.sum()==32 and edited.equals((B.evidence_count-m.evidence_count).astype(edited.dtype))
    if s=='S2':assert edited.sum()==5487
    D={k:diff(B[k],m[k]) for k in [P,V,*cols,A,Z,J,K,T,U,'perturbed_rank_sd','pareto_front']}
    for k in (P,C,L,Z,J,K):
        delta=(B[k]-m[k]).abs()
        for flt,mask in [('all_177',F),('eligible_122',E&F)]:
            val=delta[mask & delta.gt(0)]
            t=dict(scenario=s,scope=flt,field=k,paired_missing=n(mask&B[k].isna()&m[k].isna()),
                   unpaired_missing=n(mask&(B[k].isna()^m[k].isna())),minimum_nonzero=val.min() if len(val) else np.nan)
            for eps in (0.,1e-8,1e-6):t['changes_at_'+str(eps)]=n(diff(B[k],m[k],eps)&mask)
            assert t['unpaired_missing']==0 and t['changes_at_0.0']==t['changes_at_1e-08']==t['changes_at_1e-06'],t
            tolrows.append(t)
    lit_fixed=diff(B[L],literature(m,B)) if s not in {'M4','S3'} else D[L]
    if s=='S1':assert not (lit_fixed & edited.eq(0)).any()
    extra=~D[L]&D[Z]
    if s=='S1':
        assert not (extra&F&(~E|D[A]|~D[U])).any()
        assert not (F&D[L]&~D[Z]).any()
    for label,mask in [('three',F),('eight',np.ones(len(B),bool))]:
        counts.append(dict(scenario=s,scope=label,rows=n(mask),eligible=n(E&mask),
                   edited_claims=int(edited[mask].sum()),affected_pairs=n(edited.gt(0)&mask),
                   paper_count=n(D[P]&mask),validation_papers=n(D[V]&mask),validation_feasibility=n(D[C]&mask),
                   literature=n(D[L]&mask),literature_eligible=n(E&D[L]&mask),
                   literature_fixed_anchors=n(lit_fixed&mask),literature_untouched=n(D[L]&mask&edited.eq(0)) if s not in {'M4','S3'} else np.nan,
                   stored_total=n(D[Z]&mask),full_score=n(D[Z]&E&mask),partial_only=n(D[Z]&~E&mask),
                   changed_score_same_lit=n(extra&mask),rank=n(D[J]&mask&E),addition_rank=n(D[K]&mask),
                   original_slots=n(chosen(B)&mask),removed=n(chosen(B)&~chosen(m)&mask),
                   entered=n(chosen(m)&~chosen(B)&mask),changed_gates=n((E!=m.all_mandatory_gates_pass)&mask)))
    pairs=pd.DataFrame(dict(scenario=s,eligible=E,edited_claims=edited,paper_count_changed=D[P],
                       literature_changed=D[L],lit_changed_fixed_anchors=lit_fixed,
                       validation_feasibility_changed=D[C],base_changed=D[A],pareto_changed=D['pareto_front'],
                       top_changed=D[T],stability_changed=D[U],stored_changed=D[Z],full_score_changed=E&D[Z],
                       domain_rank_changed=D[J],selected_original=chosen(B),selected_variant=chosen(m),
                       domain_rank_original=B[J],domain_rank_variant=m[J],addition_rank_original=B[K],addition_rank_variant=m[K]))
    audit.append(pairs[F].reset_index())
routes=read('sel_route_matrices')
splits=[]
for name,rs in routes.groupby('route'):
    x=rs.set_index(keys,verify_integrity=True).sort_index()
    assert x.index.equals(B.index) and x.all_mandatory_gates_pass.equals(E)
    ds=diff(B[Z],x[Z])
    splits.append(dict(route=name,all_stored=n(ds&F),full_eligible=n(ds&F&E),excluded_partial=n(ds&F&~E),
                       rank=n(diff(B[J],x[J])&F&E),replacements=n(F&chosen(B)&~chosen(x))))
save('crossed',splits)
save('audit',pd.concat(audit,ignore_index=True))
save('denominators',counts);save('anchors',p90);save('weights',draws)
save('tolerance',tolrows);save('addition_ranks',pools)
def add(panel,item,n1,n2,denominator='',group=''):
    obs.append(dict(panel=panel,item=item,group=group,n1=int(n1),n2=int(n2),denominator=denominator))
for method in ['M0','M1','M2','M3','M4','M5']:
    sub=integrated[integrated.method.eq(method)]
    p=sub[sub.ecosystem.eq('Pooled')].iloc[0]
    assert p.places==66 and p.targets==34
    for k in ['places','broad','targets','direct']: assert p[k]==sub[sub.ecosystem.isin(focal)][k].sum()
    add('a',method,p.broad,p.direct)
assert pairset(ls('M4'))==pairset(ls('M5'))
assert ls('M4').set_index(keys).actual_tier.sort_index().equals(ls('M5').set_index(keys).actual_tier.sort_index())
tab=pd.DataFrame(counts).query("scope=='three'").set_index('scenario')
for name,col,den in [('Paper count','paper_count','rows'),('Validation feasibility','validation_feasibility','rows'),
                      ('Literature score','literature','rows'),('Final score','full_score','eligible'),
                      ('Pool rank','rank','eligible'),('Selection','removed','original_slots')]:
    assert tab[den].nunique()==1
    add('b',name,tab.loc['S1',col],tab.loc['S2',col],int(tab.loc['S1',den]))
keep=[]
for eco in focal:
    a,b=[ls(s).query("ecosystem==@eco") for s in ['M5','S2']]
    small=[]
    for tier,dom in [('shared_core',None),('monetary',None),('addition','health'),('addition','service_physical')]:
        x,y=[pairset(g[(g.actual_tier==tier)&(g.domain==dom if dom else True)]) for g in (a,b)]
        assert len(x)==len(y)==dict(shared_core=16,monetary=2,addition=2)[tier]
        keep.append(dict(ecosystem=eco,tier=tier,domain=dom or 'all',retained=len(x&y),original=len(x)))
        if tier=='addition':small.append(len(x&y))
    add('c',eco,*small,2)
assert sum(t['retained'] for t in keep)==64
save('retention',keep)
swaps=pairset(ls('M5'))^pairset(ls('S2'))
labels={'IND-H-003':'NDVI','IND-H-002':'FVC','IND-H-042':'Ecological flow compliance','IND-H-034':'Impervious surface proportion'}
for code,txt in labels.items():
    [(eco,indicator)]=[t for t in swaps if t[1]==code]
    x,y=[int(mats[s].loc[(eco,code),K]) for s in ('M5','S2')]
    assert (x<=2)!=(y<=2)
    add('d',txt,x,y,group=eco)
assert len(swaps)==len(labels)
save('observations',obs)
print(tab.to_string())

