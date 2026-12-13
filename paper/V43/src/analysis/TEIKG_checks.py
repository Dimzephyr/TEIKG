#!/usr/bin/env python3
"""Additional checks for TEIKG v1.0.0 (frozen outputs).
Usage: python TEIKG_checks.py /path/to/extracted/archive
Requires Python 3.10+, pandas and numpy. No network access. Original files are read only.
"""
from pathlib import Path
import argparse
import statistics as stats
from collections import Counter
from datetime import datetime
import pandas as pd
import numpy as np

FOCAL = ('grassland','cropland','river')
H,S,M = 'health','service_physical','service_monetary'
QUOTA = {H:14, S:6, M:2}
CORE,ADD,MONEY = 'cross_type_core','type_specific','monetary_value_separate'
E,I,D,C = 'ecosystem_code','entity_id','indicator_domain','selection_class'
G,F,P,T = 'all_mandatory_gates_pass','core_document_count','top_set_selection_probability','selection_merit_0_100'
L = 'literature_support_score_0_2'
ACTIONS = {'used','calculated','selected','validated','defined'}
def require(test,message):
    if not test: raise ValueError(message)
def read(path):
    return pd.read_csv(path,encoding='utf-8-sig',float_precision='round_trip',low_memory=False)
def flag(s):
    v=s.astype(str).str.lower().str.strip()
    require(v.isin(['true','false','1','0','1.0','0.0']).all(), 'Unknown boolean value in '+str(s.name))
    return v.isin(['true','1','1.0'])
def matrix(p):
    a=read(p)
    for n in (G,'scope_gate_pass'): a[n]=flag(a[n])
    for n in (F,P,T,L):
        a[n]=pd.to_numeric(a[n], errors='coerce')
    require(a[F].notna().all(),'Missing paper count(s)')
    require(a.loc[a[G],[F,P,T,L]].notna().all().all(),'Missing eligible scores')
    require(not a.duplicated([E,I]).any(),'Duplicate matrix key')
    return a
def chosen(a): return a[C].isin([CORE,ADD,MONEY])
def join_ids(ids): return '|'.join(sorted(set(ids)))
def write(out,name,rows):
    pd.DataFrame(rows).to_csv(out/(name+'.csv'),index=False,encoding='utf-8-sig')
def subset(a,e,d):
    b=a[a[E].eq(e)]
    return b if d=='all' else b[b[D].eq(d)]

def service_window(a,ranks):
    """Hold draws and all non-window inputs fixed. P and Eq.4 change, followed by service selection."""
    b=a.loc[a[D].eq(S)&a[G]].copy()
    h=ranks[ranks[D].eq(S)]
    v=h.pivot_table(index=[E,I],columns='rank',values='draw_count',aggfunc='sum',fill_value=0)
    require((v.sum(axis=1)==5000).all(),'Expected 5,000 ranks per service')
    require(set(v.index)==set(zip(b[E],b[I])),'Rank/score key mismatch')
    b=b.set_index([E,I])
    p5=v.loc[:,v.columns<=5].sum(axis=1)/5000
    p6=v.loc[:,v.columns<=6].sum(axis=1)/5000
    require(np.allclose(b[P],p5.reindex(b.index),atol=1e-8,rtol=0),'Archived P5 mismatch')
    b['p5']=p5
    b['p6']=p6
    b['m5']=b[T]
    b['m6']=b[T]+15*(p6-p5)
    b=b.reset_index()
    for k in ('5','6'):
        score,pr='m'+k,'p'+k
        core=[]
        for (ind,fam),group in b[b.scope_values.eq('all')].groupby([I,'primary_dimension']):
            pm=stats.mean(group[pr])
            cm=0.60*stats.mean(group[score])+0.25*group[score].min()+15*pm
            core.append((ind,fam,cm,pm))
        core.sort(key=lambda x:(-x[2],x[0]))
        ids=set()
        for fam in ('供给服务','调节服务','支撑/生境服务'):
            match=[x[0] for x in core if x[1]==fam]
            if match: ids.add(match[0])
        for ind,fam,cm,pm in core:
            if len(ids)>=5: break
            if cm>=60 and pm>=0.40: ids.add(ind)
        col='tier'+k
        b[col]=np.where(b[I].isin(ids),CORE,'reserve')
        restricted=b[~b.scope_values.eq('all')]
        for eco,group in restricted.groupby(E):
            top=group.sort_values([score,pr,F,I],ascending=[False,False,False,True]).head(2)
            b.loc[top.index,col]=ADD
    require((b['tier5']==b[C]).all(),'Cannot reproduce the original service tiers. Do not interpret k=6.')
    changed=a.copy()
    mapper=b.set_index([E,I])['tier6']
    mask=changed[D].eq(S)&changed[G]
    changed.loc[mask,C]=[mapper.loc[key] for key in zip(changed.loc[mask,E],changed.loc[mask,I])]
    return changed,b[[E,I,F,'primary_dimension','p5','p6','m5','m6','tier5','tier6']]

def compare_scenarios(a,scenarios,out):
    original=a.set_index([E,I]).sort_index()
    summary=[]; changes=[]
    for name,other in scenarios.items():
        alt=other.set_index([E,I]).sort_index()
        require(alt.index.equals(original.index),'Different scenario keys')
        diff=pd.DataFrame(index=original.index)
        for col in [F,'validated_document_count',L,G,T,P,C]:
            if col in original and col in alt:
                if col in (T,P,L):
                    diff[col]=~np.isclose(original[col],alt[col],rtol=0,atol=1e-8,equal_nan=True)
                else: diff[col]=original[col].fillna('NA')!=alt[col].fillna('NA')
        delta=diff.any(axis=1)
        info=original.loc[delta,[D]].copy()
        for col in diff:
            info['before_'+col]=original[col];info['after_'+col]=alt[col]
        info['scenario']=name;changes.append(info.reset_index())
        for e in ['all_8',*FOCAL]:
            ix=diff.index if e=='all_8' else diff.index[diff.index.get_level_values(E)==e]
            for part,mask in [('all',original.index.isin(ix)),('health',original.index.isin(ix)&original[D].eq(H))]:
                d=diff.loc[mask]
                summary.append(dict(scenario=name,ecosystem=e,pool=part,pairs=len(d),
                                    **{'changed_'+key:int(d[key].sum()) for key in d}))
    write(out,'05_propagation_counts',summary)
    write(out,'06_propagation_details',pd.concat(changes,ignore_index=True))

def audit_loss(lit,base,deleted,out):
    """Check which individual audited claims remove the last qualifying record in a paper."""
    audit=read(lit/'audit_results.csv')
    cl=read(lit/'claim_records.csv')
    docs=read(lit/'paper_metadata.csv').set_index('id')['primary_ecosystem']
    cl=cl[cl.entity_type.eq('INDICATOR') & cl.indicator_id.isin(base[I])].copy()
    require(audit.claim_id.is_unique and audit.document_id.is_unique,'Expected one audited claim per paper')
    require(cl.id.is_unique,'Duplicate claim IDs')
    vals=cl.set_index('id').loc[audit.claim_id]
    for k1,k2 in [('document_id','document_id'),('indicator_id','indicator_id'),('claim_type','machine_claim_type')]:
        require((vals[k1].to_numpy()==audit[k2].to_numpy()).all(),'Audit key mismatch')
    ok=cl[cl.claim_type.isin(ACTIONS)]
    counts=Counter(zip(ok.document_id,ok.indicator_id))
    identical=Counter(zip(ok.document_id,ok.indicator_id,ok.claim_type))
    audit[E]=audit.document_id.map(docs)
    audit['eligible_label']=audit.machine_claim_type.isin(ACTIONS)
    audit['same_paper_eligible_claims']=[counts[x] for x in zip(audit.document_id,audit.indicator_id)]
    audit['same_paper_same_action_claims']=[identical[x] for x in zip(audit.document_id,audit.indicator_id,audit.machine_claim_type)]
    fp=audit.adjudicated_verdict.eq('False_Positive')
    audit['loses_paper_support']=fp & audit.eligible_label & audit.same_paper_eligible_claims.eq(1)
    audit['loses_this_action_in_paper']=fp & audit.same_paper_same_action_claims.eq(1)
    if deleted is not None:
        b=base.set_index([E,I])[F]; z=deleted.set_index([E,I])[F]
        loss=audit[audit.loses_paper_support].groupby([E,'indicator_id']).size()
        observed=loss.to_dict()
        require(all(b.loc[k]-z.loc[k]==observed.get(k,0) for k in b.index),'Paper-count change does not match deletion matrix')
    write(out,'07_audit_to_paper',audit)
    write(out,'08_audit_counts',audit.groupby(['machine_claim_type','adjudicated_verdict']).size().reset_index(name='n'))
    return cl,docs,audit

def priority(cl,docs,audit,base,scenes,out):
    """Candidate pages for checking mechanisms, never a population precision sample."""
    focus=set()
    for z in scenes.values():
        for e in FOCAL:
            x=subset(base,e,'all'); y=subset(z,e,'all')
            for ind in set(x.loc[chosen(x),I])^set(y.loc[chosen(y),I]):
                focus.add((e,ind))
    cl=cl.copy()
    cl[E]=cl.document_id.map(docs)
    candidates=cl[cl.claim_type.eq('validated') & ~cl.document_id.isin(audit.document_id)]
    candidates=candidates[[ (e,i) in focus for e,i in zip(candidates[E],candidates.indicator_id) ]] if len(candidates) else candidates
    if len(candidates):
        candidates=candidates.copy()
        multi=cl.groupby('evidence_id').indicator_id.nunique()
        candidates['indicators_in_fragment']=candidates.evidence_id.map(multi)
        candidates['validation_claims_in_paper']=candidates.groupby(['document_id','indicator_id']).id.transform('size')
        candidates['single_validation_in_paper']=candidates.validation_claims_in_paper.eq(1)
        candidates=candidates.sort_values(['single_validation_in_paper','indicators_in_fragment','id'],ascending=[False,False,True])
        candidates=candidates.drop_duplicates(['document_id','indicator_id'])
        candidates['within_pair_order']=candidates.groupby([E,'indicator_id']).cumcount()+1
        candidates=candidates.sort_values(['within_pair_order',E,'indicator_id']).drop_duplicates('document_id')
    return candidates

def scope_scores(reg,ids,out):
    grid=read(reg/'ningxia_1km_grid.csv').set_index('grid_id')
    cls=read(reg/'ningxia_ecosystem_classes.csv').set_index('grid_id')
    vals=read(reg/'indicator_values_2025.csv').set_index('grid_id')
    meta=read(reg/'indicator_field_dictionary.csv').set_index('indicator_id')
    require(grid.index.is_unique and vals.index.is_unique and cls.index.is_unique and
            set(grid.index)==set(cls.index)==set(vals.index),'Regional data joins failed')
    cls=cls.reindex(grid.index);vals=vals.reindex(grid.index)
    codes=cls.ecosystem_code.replace({'farmland':'cropland'})
    eligible=flag(grid.eligible_25ha)
    subsets={'region_eligible':eligible,**{e:(eligible & codes.eq(e)) for e in FOCAL}}
    subsets['river_half']=subsets['river'] & cls.class_5_fraction.ge(.5)
    rows=[]
    for ind in sorted(ids):
        scope={x.strip() for x in str(meta.loc[ind,'ecosystem_scope']).replace('farmland','cropland').split(';')}
        mask=eligible if 'all' in scope else eligible & codes.isin(scope)
        v=pd.to_numeric(vals[ind],errors='raise').replace([np.inf,-np.inf],np.nan)
        for label,ix in {**subsets,'archived_scope':mask}.items():
            if label=='region_eligible':continue
            eco='river' if label=='river_half' else label
            inside=label=='archived_scope' or 'all' in scope or eco in scope
            a=v[ix].dropna(); n=int(ix.sum())
            rows.append(dict(entity_id=ind,area=label,applicable=inside,n_cells=n,
                             finite=len(a),distinct=a.nunique(),finite_coverage=len(a)/n if n else np.nan,
                             proxy=int(float(meta.loc[ind,'proxy_estimate']))))
    s=pd.DataFrame(rows)
    for lim in (90,95,99):
        s['pass'+str(lim)]=s.applicable & s.finite_coverage.ge(lim/100)&s.distinct.ge(2)
    published=read(reg/'indicator_measurability.csv').set_index('indicator_id')['measurement_status'].eq('measurable')
    checked=s[s.area.eq('archived_scope')].set_index(I).pass95
    require((checked==published.loc[checked.index]).all(),'Could not reproduce stored coverage status')
    write(out,'03_scope_detail',s)
    return s

def checks(root,out):
    sel=root/'03_Indicator_Selection';lit=root/'02_Literature_and_Evidence_Data';reg=root/'04_Ningxia_Regional_Data'
    a=matrix(sel/'applicability_matrix.csv')
    published=read(sel/'indicator_comparison.csv')
    base={};notes=[];scenes={};changes={}
    for name in ('remove_audited_false_positives','validated_as_used'):
        p=sel/'scenario_matrices'/(name+'_matrix.csv')
        if p.exists():scenes[name]=matrix(p)
        else:notes.append('Missing scenario '+str(p))
    if scenes: compare_scenarios(a,scenes,out)
    if 'validated_as_used' in scenes:
        index=[E,I]
        require(a.set_index(index)[F].sort_index().equals(scenes['validated_as_used'].set_index(index)[F].sort_index()) or
                np.array_equal(a.set_index(index)[F].sort_index(),scenes['validated_as_used'].set_index(index)[F].sort_index()),
                'Validation recoding must preserve distinct-paper counts')
    changes.update(scenes)
    if (sel/'rank_distribution.csv').exists():
        try:
            z,details=service_window(a,read(sel/'rank_distribution.csv'))
        except (ValueError,KeyError) as err:
            notes.append('k=6 omitted. '+str(err))
        else:
            write(out,'09_service_k5_k6',details)
            changes['service_k6']=z
    else:notes.append('Missing rank_distribution.csv. No k=6 check.')
    if all((lit/p).exists() for p in ['audit_results.csv','claim_records.csv','paper_metadata.csv']):
        c,docs,audit=audit_loss(lit,a,scenes.get('remove_audited_false_positives'),out)
        b=priority(c,docs,audit,a,scenes,out)
        if len(b):
            if (lit/'evidence_records.csv').exists():
                pages=read(lit/'evidence_records.csv').set_index('id').pdf_page
                b=b.copy();b['pdf_page']=b.evidence_id.map(pages)
            fields=[E,'indicator_id','document_id','pdf_page','id','evidence_id','within_pair_order','indicators_in_fragment','validation_claims_in_paper']
            write(out,'10_optional_review_candidates',b[[k for k in fields if k in b]].head(12))
        else:notes.append('No new validation records found for switched focal pairs.')
    else:notes.append('No audit module. Check 02_Literature_and_Evidence_Data.')
    scoped=scope_scores(reg,set(a[I]),out)
    for e in FOCAL:
        x=a[a[E].eq(e)]
        eligible=x[x[G]]
        require(eligible.scope_gate_pass.all(),'Gates and vocabulary scope inconsistent')
        freq=x[x.scope_gate_pass & x[F].gt(0)]
        def top(pool,cols,asc):
            ordered=pool.sort_values(cols,ascending=asc)
            return {ind for dom,quota in QUOTA.items()
                    for ind in ordered.loc[ordered[D].eq(dom),I].head(quota)}
        base[e]={'F_original':top(freq,[F,I],[False,True]),
                 'F_positive_gates':top(freq[freq[G]],[F,I],[False,True]),
                 'F_common_pool':top(eligible,[F,I],[False,True]),
                 'M_flat':top(eligible,[T,P,F,I],[False,False,False,True]),
                 'TEIKG':set(x.loc[chosen(x),I])}
        for method_name,selected_ids in base[e].items():
            n_by_domain=Counter(x.loc[x[I].isin(selected_ids),D])
            if dict(n_by_domain)!=QUOTA:
                notes.append(f'Check sizes or quotas: {e}/{method_name} {dict(n_by_domain)}')
        for nm,method in [('F_original','frequency'),('TEIKG','graph')]:
            ref=set(published.loc[published[E].eq(e)&published.method.eq(method),I])
            require(ref==base[e][nm],f'Cannot reproduce {nm} for {e}')
        for name,y in changes.items():base[e][name]=set(y.loc[y[E].eq(e)&chosen(y),I])
    # Compare only the two supplement slots per domain with identical gates and core.
    supplement_rows=[]
    for scenario,tab in {'original':a,**scenes}.items():
        for eco in FOCAL:
            for dom in (H,S):
                block=subset(tab,eco,dom)
                pool=block.loc[block[G] & ~block.scope_values.eq('all')].copy()
                chosen_ids=set(block.loc[block[C].eq(ADD),I])
                merit=pool.sort_values([T,P,F,I],ascending=[False,False,False,True])
                f_ids=set(pool.sort_values([F,I],ascending=[False,True]).head(2)[I])
                reproduced=chosen_ids==set(merit.head(2)[I])
                if not reproduced:
                    notes.append(f'Check supplement ranking for {scenario} {eco}/{dom}. Do not interpret cut gap.')
                gap=(merit.iloc[1][T]-merit.iloc[2][T]) if reproduced and len(merit)>2 else np.nan
                supplement_rows.append(dict(scenario=scenario,ecosystem=eco,domain=dom,
                    n_eligible=len(pool),n_selected=len(chosen_ids),competition=len(pool)>2,
                    frequency_ids=join_ids(f_ids),selected_ids=join_ids(chosen_ids),
                    n_shared=len(chosen_ids & f_ids),merit_reproduced=reproduced,
                    cutoff_margin=gap,first_reserve=merit.iloc[2][I] if reproduced and len(merit)>2 else ''))
                if scenario=='original':
                    base[eco].setdefault('F_additions_only',base[eco]['TEIKG'].copy())
                    base[eco]['F_additions_only'].difference_update(chosen_ids)
                    base[eco]['F_additions_only'].update(f_ids)
    write(out,'12_supplement_competition',supplement_rows)
    summary=[];members=[];shift=[];bounds=[];contrast=[]
    for e,methods in base.items():
        x=a[a[E].eq(e)].set_index(I)
        full=methods['TEIKG']
        orig=methods['F_original']
        failed={i for i in orig if not x.loc[i,G]}
        require(methods['F_positive_gates'] & orig==orig-failed,'Unexpected replacements in gate-only baseline')
        masks={'all':set(x.index),**{k:set(x.index[x[D].eq(k)]) for k in QUOTA}}
        status=scoped[scoped.area.eq('archived_scope')].set_index(I).pass95
        bounds.append(dict(ecosystem=e,original_count=len(orig),failed=len(failed),failed_ids=join_ids(failed),
                           F_original_pass=int(status.loc[list(orig)].sum()),
                           pass_upper_bound=int(status.loc[list(orig)].sum())+len(failed),
                           F_positive_gates_pass=int(status.loc[list(methods['F_positive_gates'])].sum())))
        for left,right in [('F_original','F_positive_gates'),('F_positive_gates','F_common_pool'),
                           ('F_common_pool','M_flat'),('M_flat','TEIKG'),('F_additions_only','TEIKG')]:
            left_ids=methods[left];right_ids=methods[right]
            for area in ('archived_scope',e):
                obs=scoped[scoped.area.eq(area)].set_index(I).pass95
                contrast.append(dict(ecosystem=e,area=area,from_method=left,to_method=right,
                                  n_before=len(left_ids),n_after=len(right_ids),
                                  lost=join_ids(left_ids-right_ids),gained=join_ids(right_ids-left_ids),
                                  pass_before=int(obs.loc[list(left_ids)].sum()),pass_after=int(obs.loc[list(right_ids)].sum()),
                                  delta_pass=int(obs.loc[list(right_ids)].sum()-obs.loc[list(left_ids)].sum())))
        for nm,ids in methods.items():
            for i in sorted(ids):
                members.append(dict(ecosystem=e,method=nm,indicator=i,domain=x.loc[i,D],original_class=x.loc[i,C]))
            for area in ['archived_scope',e]+(['river_half'] if e=='river' else []):
                data=scoped[scoped.area.eq(area)].set_index(I).loc[sorted(ids)]
                for lim in [90,95,99]:
                    ok=data['pass'+str(lim)]
                    row=dict(ecosystem=e,method=nm,area=area,threshold_pct=lim,n_selected=len(ids),
                             outside_scope=int((~data.applicable).sum()),n_pass=int(ok.sum()),
                             unique_eligible_counts='|'.join(map(str,sorted(data.n_cells.unique()))))
                    for dom in QUOTA:
                        row['selected_'+dom]=len(ids & masks[dom])
                        row['pass_'+dom]=int(ok.loc[sorted(ids & masks[dom])].sum())
                    row['pass_nonproxy_nonmonetary']=int((ok & data.proxy.eq(0) & ~data.index.isin(masks[M])).sum())
                    summary.append(row)
            for label,universe in masks.items():
                ref=full & universe;test=ids & universe
                shift.append(dict(ecosystem=e,comparison=nm,subset=label,n_reference=len(ref),n_test=len(test),
                               retained=len(ref&test),lost=join_ids(ref-test),gained=join_ids(test-ref),
                               jaccard=len(ref&test)/len(ref|test) if ref|test else np.nan))
        for nm,alt in changes.items():
            for label,dom in [('supplements_all',None),('supplements_health',H),('supplements_service',S)]:
                def local(t):
                    ok=t[E].eq(e)&t[C].eq(ADD)
                    if dom:ok=ok&t[D].eq(dom)
                    return set(t.loc[ok,I])
                ref=local(a);test=local(alt)
                shift.append(dict(ecosystem=e,comparison=nm,subset=label,n_reference=len(ref),n_test=len(test),
                                   retained=len(ref&test),lost=join_ids(ref-test),gained=join_ids(test-ref),
                                   jaccard=len(ref&test)/len(ref|test) if ref|test else np.nan))
    for fname,rows in [('01_list_summary',summary),('02_memberships',members),('04_list_changes',shift),('00_gate_bound',bounds),('11_pairwise_contrasts',contrast)]:
        write(out,fname,rows)
    # These are consistency checks on the archived results, not target outputs for the new analyses.
    if len(a)==472:
        given={'TEIKG':[20,20,17],'F_original':[12,16,10]}
        for name,expected in given.items():
            got=[r['n_pass'] for r in summary if r['area']=='archived_scope' and r['threshold_pct']==95 and r['method']==name]
            if got!=expected:
                notes.append(f'{name} differs from V16: observed {got}, expected {expected}. Verify input version.')
        if [x['failed'] for x in bounds]!=[1,1,2]:notes.append('Original gate counts differ from V16. Recheck inputs.')
    return notes

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path,nargs='?',default=Path.cwd(),help='Extracted TEIKG archive root')
    ap.add_argument('--out',type=Path,default=None,help='New output directory only')
    args=ap.parse_args()
    dest=args.out or (args.root.resolve().parent/('TEIKG_checks_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')))
    dest.mkdir(parents=True,exist_ok=False)
    notes=checks(args.root.resolve(),dest)
    (dest/'RUN_COMPLETE.txt').write_text('\n'.join(['Completed. Check n_selected before comparing counts.',*notes]),encoding='utf-8')
    print(dest.resolve(),*notes,sep='\n')
