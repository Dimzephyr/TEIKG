"""Replay and ablate the two TEIKG selection procedures from the public release.

Example: python selection.py --archive /path/to/TEIKG_Public_Release_v1.0.0 --out outputs
Input: published claim and document records, original configuration, matrices, and weight draws.
Output: UTF-8 CSVs. No network calls or changes to the input release. Requires numpy and pandas.
"""
import argparse
import hashlib
import itertools
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# The public engine is imported read-only; do not create cache files in the release.
sys.dont_write_bytecode = True
FOCAL = ('grassland', 'cropland', 'river')
ECO, ID, DOMAIN = 'ecosystem_code', 'entity_id', 'indicator_domain'
KEY = [ECO, ID]
DOC, GATE = 'core_document_count', 'all_mandatory_gates_pass'
LIT, VAL, DIVERSITY = 'literature_support_score_0_2', 'validated_document_count', 'core_claim_type_diversity'
SCORE, PROB, TIER = 'selection_merit_0_100', 'top_set_selection_probability', 'selection_class'
HEALTH, SERVICE, MONETARY = 'health', 'service_physical', 'service_monetary'
CORE, ADDITION, MONEY = 'cross_type_core', 'type_specific', 'monetary_value_separate'
CHOSEN = {CORE, ADDITION, MONEY}
ACTIONS = ('used', 'calculated', 'selected', 'validated', 'defined')
QUOTAS = {HEALTH: 14, SERVICE: 6, MONETARY: 2}
MERIT_ORDER = [SCORE, PROB, DOC, ID]
FREQ_ORDER = [DOC, ID]
LABELS = {CORE:'shared_core', ADDITION:'addition', MONEY:'monetary'}
SCENARIO = {'M0':'M5','M1':'M5','M2':'M5','M3':'M5','M4':'M4','M5':'M5',
            'S1':'S1','S2':'S2','S3':'S3','T6':'T6','FCORE':'M5','M4R':'M4R','S3R':'S3R'}
STATUSES = ['scope_gate_pass','literature_gate_pass','data_gate_pass','temporal_gate_pass','spatial_gate_pass','validation_gate_pass',GATE,'gate_status']
SCORING = [LIT,'regional_transfer_score_0_2','data_availability_score_0_2','temporal_continuity_score_0_2','spatial_scale_match_score_0_2','validation_feasibility_score_0_2']
COUNT_COLUMNS = [DOC, *[f'{a}_document_count' for a in ACTIONS], 'all_document_count','evidence_count',DIVERSITY,'recent_2020_2025_core_document_count','direct_ningxia_core_document_count','similar_arid_core_document_count']
COMPONENTS = ['support_component','validation_component','recent_component','diversity_component']
RANKS = ['applicability_score_0_100','pareto_front','perturbed_score_mean_0_100','perturbed_rank_mean','perturbed_rank_sd','weight_rank_stability_0_1',PROB,SCORE,'eligible_merit_rank','addition_pool_rank','core_pool_rank','core_pool_merit']
METHODS = {
    'M0':'Baseline: scope, >=1 supporting paper, rank by paper count',
    'M1':'M0 plus mandatory TEIKG gates, rank by paper count',
    'M2':'Full TEIKG eligible pool including mapped zero-support candidates, rank by paper count',
    'M3':'M2 pool, flat composite rank under domain quotas, no core/addition tiers',
    'M4':'Structured; validation and action-diversity terms in literature score set to zero, remaining coefficients fixed',
    'M5':'Original complete TEIKG',
    'S1':'Original complete TEIKG after deleting 32 audited false-positive records',
    'S2':'Original complete TEIKG after recoding 5,487 indicator validation claims as use',
    'S3':'Structured; validation term in literature score set to zero, remaining coefficients fixed',
    'T6':'Structured; physical-service rank probability uses top six instead of top five',
    'FCORE':'Fixed M5 shared core and monetary items; rank restricted-scope eligible additions by paper count',
    'M4R':'M4 with remaining literature coefficients divided by 0.65 (0–2 restored)',
    'S3R':'S3 with remaining literature coefficients divided by 0.75 (0–2 restored)',
}


def check(value, message):
    if not value:
        raise ValueError(message)


def read(path):
    return pd.read_csv(path, encoding='utf-8-sig', float_precision='round_trip', low_memory=False)


def write(out, name, rows):
    df = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
    path = out / f'sel_{name}.csv'
    tmp = out / f'.sel_{name}_{os.getpid()}.tmp'
    try:
        df.to_csv(tmp, index=False, encoding='utf-8-sig')
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def ordered(df, keys):
    return df.sort_values(keys,ascending=[key==ID for key in keys],kind='stable')


def same_archived(replayed, expected, label):
    check(len(replayed)==472 and len(expected)==472, f'{label}: matrix shape')
    check(set(replayed.columns)==set(expected.columns),f'{label}: matrix columns')
    check(not replayed.duplicated(KEY).any(),f'{label}: duplicate keys')
    a=replayed.set_index(KEY).sort_index()
    b=expected.set_index(KEY).sort_index()
    pd.testing.assert_index_equal(a.index,b.index)
    for col in b.columns:
        av,bv=a[col],b[col]
        if pd.api.types.is_bool_dtype(bv) or not pd.api.types.is_numeric_dtype(bv):
            pd.testing.assert_series_equal(av.fillna('').astype(str),bv.fillna('').astype(str))
        else:
            np.testing.assert_allclose(av.astype(float),bv.astype(float),rtol=1e-10,atol=1e-10,equal_nan=True,err_msg=f'{label}: {col}')


def literature_components(frame, scenario, engine):
    """Show the contribution in 0–2 score units; archived P90s and core counts are retained."""
    support=engine.log_saturation(frame[DOC],frame.core_p90)
    val=engine.log_saturation(frame[VAL],frame.validated_p90)
    recent=engine.log_saturation(frame.recent_2020_2025_core_document_count,frame.recent_p90)
    terms=pd.DataFrame({'support_component':0.50*support,
                        'validation_component':0.25*val,
                        'recent_component':0.15*recent,
                        'diversity_component':0.10*frame[DIVERSITY]/len(ACTIONS)},index=frame.index)
    if scenario in {'M4','S3','M4R','S3R'}:terms['validation_component']=0.
    if scenario in {'M4','M4R'}:terms['diversity_component']=0.
    if scenario=='M4R':terms/=0.65
    if scenario=='S3R':terms/=0.75
    return (2*terms).where(frame[DOC].ne(0),0,axis='index')


def rerank(frame, weights, service_window, engine):
    """Repeat the archived Pareto, random-weight ranking, and structured selection."""
    frame=frame.copy()
    cols=engine.SCORE_COLUMNS
    frame['applicability_score_0_100']=(frame[cols].sum(axis=1)/12*100).round(6)
    # The interventions here preserve eligibility. The engine's noneligible defaults are retained.
    for (_,dom),g in frame[frame[GATE]].groupby([ECO,DOMAIN],sort=True):
        idx=g.index
        vals=g[cols].to_numpy(float)
        frame.loc[idx,'pareto_front']=engine.nondominated_fronts(vals)
        score=vals @ weights.T / 2 * 100
        order=np.argsort(-score,axis=0,kind='stable')
        ranks=np.empty_like(order)
        ranks[order,np.arange(score.shape[1])]=np.arange(1,len(g)+1)[:,None]
        lim=min({HEALTH:14,SERVICE:service_window,MONETARY:2}[dom],len(g))
        sd=ranks.std(axis=1)
        frame.loc[idx,'perturbed_score_mean_0_100']=score.mean(axis=1)
        frame.loc[idx,'perturbed_score_sd']=score.std(axis=1)
        frame.loc[idx,'perturbed_rank_mean']=ranks.mean(axis=1)
        frame.loc[idx,'perturbed_rank_sd']=sd
        frame.loc[idx,PROB]=(ranks<=lim).mean(axis=1)
        frame.loc[idx,'weight_rank_stability_0_1']=1-sd/max(len(g)-1,1)
    return engine.select_indicators(frame)


def add_rank_columns(frame):
    """All-pool merit rank and restricted-pool rank are distinct from the cross-ecosystem core ranking."""
    result=frame.copy()
    eligible=result[result[GATE]]
    for field,pool in [('eligible_merit_rank',eligible),('addition_pool_rank',eligible[
            ~eligible.scope_values.eq('all') & eligible[DOMAIN].isin([HEALTH,SERVICE])])]:
        ranked=ordered(pool,MERIT_ORDER)
        result[field]=(ranked.groupby([ECO,DOMAIN]).cumcount()+1).reindex(result.index)
    result['core_pool_merit']=np.nan
    result['core_pool_rank']=np.nan
    h=result[result[DOMAIN].eq(HEALTH)&result.scope_values.eq('all')]
    flags=[GATE,'data_availability_score_0_2','temporal_continuity_score_0_2','spatial_scale_match_score_0_2']
    h=h[h.groupby(ID)[GATE].transform('all') & h.groupby(ID)[flags[1:]].transform('min').eq(2).all(axis=1)]
    hg=h.groupby(ID)
    health_core=(.45*hg[SCORE].mean()+.25*hg[SCORE].min()+15*hg[PROB].mean()+10*hg.weight_rank_stability_0_1.mean()+5/hg.pareto_front.max())
    s=eligible[eligible[DOMAIN].eq(SERVICE)&eligible.scope_values.eq('all')].groupby(ID)
    service_core=.6*s[SCORE].mean()+.25*s[SCORE].min()+15*s[PROB].mean()
    for merits in [health_core,service_core]:
        # Physical-service core rank here orders all universal candidates, before the family constraint.
        order=merits.rename('merit').reset_index().sort_values(['merit',ID],ascending=[False,True])
        ranks=pd.Series(np.arange(1,len(order)+1),index=order[ID])
        ix=result[ID].isin(merits.index)
        result.loc[ix,'core_pool_merit']=result.loc[ix,ID].map(merits)
        result.loc[ix,'core_pool_rank']=result.loc[ix,ID].map(ranks)
    return result


def load_matrices(archive):
    import importlib
    code=archive/'05_Source_Code'/'indicator_selection'
    sys.path.insert(0,str(code))
    engine=importlib.import_module('public_scoring')
    replay=importlib.import_module('replay_from_public_evidence')
    check(Path(engine.__file__).resolve().parent==code.resolve(),'Incorrect public engine path')
    sel=archive/'03_Indicator_Selection'
    config=sel/'scoring_inputs'
    draws=read(sel/'weight_draws.csv')[engine.SCORE_COLUMNS].to_numpy(float)
    generated=np.random.default_rng(engine.RANDOM_SEED).dirichlet(np.full(6,engine.WEIGHT_DIRICHLET_ALPHA),size=5000)
    np.testing.assert_allclose(draws,generated,rtol=1e-15,atol=1e-16)
    mats={}
    for name,rep in [('M5','baseline'),('S1','remove_audited_false_positives'),('S2','validated_as_used')]:
        docs,claims=replay.load_for_scenario(archive,rep)
        mat=engine.select_indicators(engine.build_matrix(docs,claims,config))
        expected=sel/'applicability_matrix.csv' if name=='M5' else sel/'scenario_matrices'/(rep+'_matrix.csv')
        same_archived(mat,read(expected),name)
        if name=='M5':base_docs,base_claims=docs,claims
        mats[name]=mat
    base=mats['M5']
    assertions=rerank(base,generated,5,engine)
    same_archived(assertions,base,'Independent downstream implementation')
    for name in ['M4','S3','M4R','S3R','T6']:
        b=base.copy()
        if name!='T6':b[LIT]=literature_components(b,name,engine).sum(axis=1).round(6)
        mats[name]=rerank(b,generated,6 if name=='T6' else 5,engine)
        for col in [*COUNT_COLUMNS,*STATUSES,*SCORING[1:]]:
            pd.testing.assert_series_equal(mats[name][col],base[col])
    for name,mat in mats.items():
        comp=literature_components(mat,name,engine)
        np.testing.assert_allclose(comp.sum(axis=1).round(6),mat[LIT],atol=1e-6,rtol=0)
        mats[name]=add_rank_columns(pd.concat([mat,comp],axis=1))
    return mats,base_docs,base_claims


def method_memberships(method, frame):
    selected=[]
    for eco in FOCAL:
        eco_mat=frame[frame[ECO].eq(eco)]
        for dom,quota in QUOTAS.items():
            part=eco_mat[eco_mat[DOMAIN].eq(dom)]
            if method in {'M0','M1','M2','M3'}:
                # M1 is positive support AND mandatory gates; M2 admits all gate-positive combinations.
                eligible=part.scope_gate_pass & part[DOC].gt(0) if method in {'M0','M1'} else part[GATE]
                if method=='M1':eligible&=part[GATE]
                keys=MERIT_ORDER if method=='M3' else FREQ_ORDER
                rows=ordered(part[eligible],keys).head(quota).copy()
                rows['actual_tier']='flat_domain_quota'
            elif method=='FCORE':
                rows=part[part[TIER].isin([CORE,MONEY])].copy()
                rows['actual_tier']=rows[TIER].map(LABELS)
                if dom!=MONETARY:
                    pool=part[part[GATE] & ~part.scope_values.eq('all') & ~part[TIER].eq(CORE)]
                    added=ordered(pool,FREQ_ORDER).head(2).copy()
                    added['actual_tier']='addition'
                    rows=pd.concat([rows,added])
            else:
                rows=part[part[TIER].isin(CHOSEN)].copy()
                rows['actual_tier']=rows[TIER].map(LABELS)
            check(len(rows)==quota,f'{method}/{eco}/{dom}: {len(rows)} rather than {quota}')
            selected.append(rows)
    result=pd.concat(selected,ignore_index=True)
    check(len(result)==66 and not result.duplicated(KEY).any(),f'{method}: list membership check')
    return result.assign(method=method)


def verify_lists(all_lists, archive):
    recorded=read(archive/'03_Indicator_Selection'/'indicator_comparison.csv')
    for method,label in [('M0','frequency'),('M5','graph')]:
        got=set(all_lists.loc[all_lists.method.eq(method),[ECO,DOMAIN,ID]].itertuples(index=False,name=None))
        ref=set(recorded.loc[recorded.method.eq(label),[ECO,DOMAIN,ID]].itertuples(index=False,name=None))
        check(got==ref and len(ref)==66,f'{method} differs from published IDs')
    # The FCORE control inherits exactly the M5 core and monetary rows for each focal list.
    for tier in ['shared_core','monetary']:
        sub=all_lists[all_lists.actual_tier.eq(tier)]
        sets=[set(sub.loc[sub.method.eq(i),KEY].itertuples(index=False,name=None)) for i in ['M5','FCORE']]
        check(sets[0]==sets[1],f'FCORE differs for {tier}')


def public_keys(df):
    df=df.rename(columns={ECO:'ecosystem',ID:'indicator_id',DOMAIN:'domain'})
    df['ecosystem']=df['ecosystem'].str.capitalize()
    return df


def selection_outputs(mats,archive,out):
    names=read(archive/'02_Literature_and_Evidence_Data'/'indicator_vocabulary.csv').set_index('indicator_id').indicator_name_en
    ls=pd.concat([method_memberships(m,mats[scenario]) for m,scenario in SCENARIO.items()],ignore_index=True)
    ls['indicator_name_en']=ls[ID].map(names)
    verify_lists(ls,archive)
    cols=['method',ECO,ID,DOMAIN,'indicator_name_en','primary_dimension','actual_tier','scope_values','scope_gate_pass',GATE,DOC,LIT,PROB,SCORE,'eligible_merit_rank','addition_pool_rank','core_pool_rank']
    write(out,'lists',public_keys(ls[cols]).sort_values(['method','ecosystem','domain','indicator_id']))
    write(out,'methods',[{'method':m,'definition':s,'matrix_scenario':SCENARIO[m]} for m,s in METHODS.items()])
    matrix=pd.concat([mat.assign(scenario=s) for s,mat in mats.items()],ignore_index=True)
    cols=['scenario',ECO,ID,DOMAIN,'primary_dimension','scope_values','stage_d_2025_computable',*COUNT_COLUMNS,'core_p90','validated_p90','recent_p90',*COMPONENTS,*STATUSES,*SCORING,*RANKS,TIER]
    write(out,'matrices',public_keys(matrix[cols]))
    return ls



def audit_pathways(archive, docs, claims, mats, out):
    audit=read(archive/'02_Literature_and_Evidence_Data'/'audit_results.csv').copy()
    check(len(audit)==100 and audit.claim_id.is_unique and audit.document_id.is_unique,'Audit sample keys')
    cl=claims[claims.entity_type.eq('INDICATOR') & claims[ID].isin(mats['M5'][ID])].copy()
    eco=docs.set_index('id').primary_ecosystem
    cl[ECO]=cl.canonical_document_id.map(eco)
    check(cl[ECO].notna().all() and cl.id.is_unique,'Paper/claim join')
    observed=cl.set_index('id').loc[audit.claim_id]
    for c,a in [('canonical_document_id','document_id'),(ID,'indicator_id'),('claim_type','machine_claim_type'),('evidence_id','evidence_id')]:
        check(np.array_equal(observed[c].values,audit[a].values),f'Audit source join: {c}')
    positive=cl[cl.claim_type.isin(ACTIONS)]
    by_paper=positive.groupby(['canonical_document_id',ID]).size()
    by_action=positive.groupby(['canonical_document_id',ID,'claim_type']).size()
    by_fragment=positive.groupby(['canonical_document_id',ID]).evidence_id.nunique()
    audit[ECO]=audit.document_id.map(eco)
    check((audit[ECO]==audit.primary_ecosystem).all(),'Unexpected audit ecosystem')
    audit['eligible_action']=audit.machine_claim_type.isin(ACTIONS)
    pairs=list(zip(audit.document_id,audit.indicator_id))
    actions=list(zip(audit.document_id,audit.indicator_id,audit.machine_claim_type))
    audit['all_qualifying_claims_in_paper']=[int(by_paper.get(v,0)) for v in pairs]
    audit['qualifying_fragments_in_paper']=[int(by_fragment.get(v,0)) for v in pairs]
    audit['qualifying_claims_with_same_action']=[int(by_action.get(v,0)) for v in actions]
    audit['other_qualifying_claims']=audit.all_qualifying_claims_in_paper-audit.eligible_action.astype(int)
    audit['other_claims_with_same_qualifying_action']=audit.qualifying_claims_with_same_action-audit.eligible_action.astype(int)
    audit['removed_in_S1']=audit.adjudicated_verdict.eq('False_Positive')
    audit['loses_paper_in_S1']=audit.removed_in_S1 & audit.eligible_action & audit.other_qualifying_claims.eq(0)
    audit['loses_paper_action_in_S1']=audit.removed_in_S1 & audit.eligible_action & audit.other_claims_with_same_qualifying_action.eq(0)
    audit['domain']=audit.indicator_id.map(mats['M5'].drop_duplicates(ID).set_index(ID)[DOMAIN])
    ix=mats['M5'].set_index(KEY).index
    for action in ('all',*ACTIONS):
        if action=='all':
            expected=audit[audit.loses_paper_in_S1]
            column=DOC
        else:
            expected=audit[audit.loses_paper_action_in_S1 & audit.machine_claim_type.eq(action)]
            column=f'{action}_document_count'
        counts=expected.groupby([ECO,'indicator_id']).size()
        counts.index=counts.index.set_names(KEY)
        observed=mats['M5'].set_index(KEY)[column]-mats['S1'].set_index(KEY)[column]
        check(np.array_equal(counts.reindex(ix,fill_value=0).to_numpy(),observed.reindex(ix).to_numpy()),f'Audit propagation mismatch: {action}')
    write(out,'audit_duplicates',public_keys(audit))
    val_rows=positive[positive.claim_type.eq('validated')]
    del_rows=cl[cl.id.isin(audit.loc[audit.removed_in_S1,'claim_id'])]
    check(len(del_rows)==32 and len(val_rows)==5487,'Claim scenario counts')
    touched={name:pd.Series(0,index=ix,dtype=int) for name in mats}
    for name,rows in [('S1',del_rows),('S2',val_rows)]:
        touched[name]=rows.groupby(KEY).size().reindex(ix,fill_value=0)
    audit_summary=[]
    audit_fp=audit[audit.removed_in_S1]
    for label,part in [('All eight',audit_fp),('Three focal',audit_fp[audit_fp[ECO].isin(FOCAL)]),
                       *[(e.capitalize(),audit_fp[audit_fp[ECO].eq(e)]) for e in FOCAL]]:
        audit_summary.append(dict(ecosystem=label,removed_claims=len(part),
                                  removed_with_another_qualifying_claim=int(part.other_qualifying_claims.gt(0).sum()),
                                  removed_with_another_same_action=int(part.other_claims_with_same_qualifying_action.gt(0).sum()),
                                  papers_losing_indicator_support=int(part.loses_paper_in_S1.sum()),
                                  papers_losing_an_action=int(part.loses_paper_action_in_S1.sum()),
                                  affected_indicator_ecosystem_pairs=part[[ECO,'indicator_id']].drop_duplicates().shape[0]))
    write(out,'audit_duplicate_summary',audit_summary)
    return touched


def delta_flags(a,b,cols):
    diff={}
    for col in cols:
        if pd.api.types.is_numeric_dtype(a[col]) and not pd.api.types.is_bool_dtype(a[col]):
            diff[col]=~np.isclose(a[col].to_numpy(float),b[col].to_numpy(float),atol=1e-8,rtol=0,equal_nan=True)
        else:
            diff[col]=a[col].fillna('').ne(b[col].fillna('')).to_numpy()
    return pd.DataFrame(diff,index=a.index)


def propagate(mats,touched,out):
    cols=[*COUNT_COLUMNS,*STATUSES,*SCORING,*COMPONENTS,*RANKS,TIER]
    base=mats['M5'].set_index(KEY).sort_index()
    counts=[];details=[]
    scopes={'All eight':base.index,'Three focal':base.index[base.index.get_level_values(ECO).isin(FOCAL)]}
    scopes.update({e.capitalize():base.index[base.index.get_level_values(ECO)==e] for e in FOCAL})
    for name,frame in mats.items():
        if name=='M5':continue
        alt=frame.set_index(KEY).sort_index()
        pd.testing.assert_index_equal(base.index,alt.index)
        df=delta_flags(base,alt,cols)
        df['any_gate_binary']=df[STATUSES[:-1]].any(axis=1)
        df['any_action_document_count']=df[[f'{a}_document_count' for a in ACTIONS]].any(axis=1)
        df['rank_or_eligible_status']=df['eligible_merit_rank']
        df['membership']=base[TIER].isin(CHOSEN)!=alt[TIER].isin(CHOSEN)
        df['any_core_evidence_component']=df[COMPONENTS].any(axis=1)
        events=touched[name].reindex(base.index,fill_value=0)
        detail=pd.concat([base[[DOMAIN]],events.rename('edited_claims'),base[cols].add_prefix('before_'),
                          alt[cols].add_prefix('after_'),df.add_prefix('changed_')],axis=1)
        # Keep cases in which a claim changed without any downstream change.
        details.append(detail[df.any(axis=1)|events.gt(0)].reset_index().assign(scenario=name))
        for label,ix in scopes.items():
            for domain in ['all',*QUOTAS]:
                idx=ix if domain=='all' else ix[base.loc[ix,DOMAIN].eq(domain)]
                chosen_a=base.loc[idx,TIER].isin(CHOSEN);chosen_b=alt.loc[idx,TIER].isin(CHOSEN)
                row={'scenario':name,'scope':label,'domain':domain,'groups':len(idx),'edited_claims':int(events.loc[idx].sum()),
                     'pairs_with_edited_claims':int(events.loc[idx].gt(0).sum()),
                     'sum_distinct_paper_pair_changes':int((alt.loc[idx,DOC]-base.loc[idx,DOC]).sum()),
                     'sum_validation_paper_pair_changes':int((alt.loc[idx,VAL]-base.loc[idx,VAL]).sum()),
                     'selected_members_removed':int((chosen_a & ~chosen_b).sum()),
                     'selected_members_added':int((~chosen_a & chosen_b).sum())}
                row.update({f'changed_{c}':int(v) for c,v in df.loc[idx].sum().items()})
                counts.append(row)
    write(out,'propagation',counts)
    write(out,'propagation_details',public_keys(pd.concat(details,ignore_index=True)))


def ids_text(ids):
    return '|'.join(sorted(ids))


def jaccard(a,b):
    return len(a&b)/len(a|b) if a|b else np.nan


def overlaps_and_structure(lists,out):
    grouped={(m,e):part for (m,e),part in lists.groupby(['method',ECO],sort=False)}
    all_ecos={m:set.intersection(*(set(grouped[m,e][ID]) for e in FOCAL)) for m in SCENARIO}
    overlaps=[];structure=[];dimensions=[];retention=[]
    health_dimensions=sorted(lists.loc[lists[DOMAIN].eq(HEALTH),'primary_dimension'].unique())
    for left,right in itertools.combinations(SCENARIO,2):
        for e in FOCAL:
            a=grouped[left,e];b=grouped[right,e]
            for dom in ('all',*QUOTAS):
                u=set(a.loc[(a[DOMAIN]==dom)|(dom=='all'),ID])
                v=set(b.loc[(b[DOMAIN]==dom)|(dom=='all'),ID])
                overlaps.append(dict(reference_method=left,comparison_method=right,ecosystem=e.capitalize(),domain=dom,
                                     reference_n=len(u),comparison_n=len(v),common=len(u&v),union=len(u|v),
                                     jaccard=jaccard(u,v),reference_only=ids_text(u-v),comparison_only=ids_text(v-u)))
    for method in SCENARIO:
        for e in FOCAL:
            b=grouped[method,e];a=grouped['M5',e]
            all_b=set(b[ID]);all_a=set(a[ID])
            other=set.union(*(set(grouped[method,ee][ID]) for ee in FOCAL if ee!=e))
            structured=method not in {'M0','M1','M2','M3'}
            edims=b.loc[b[DOMAIN].eq(HEALTH),'primary_dimension']
            for val in health_dimensions:
                who=set(b.loc[b[DOMAIN].eq(HEALTH)&b.primary_dimension.eq(val),ID])
                dimensions.append(dict(method=method,ecosystem=e.capitalize(),health_dimension=val,n=len(who),indicators=ids_text(who)))
            structure.append(dict(method=method,ecosystem=e.capitalize(),list_n=len(b),health_dimensions=edims.nunique(),
                                  health_dimension_labels=ids_text(set(edims)),
                                  designed_shared_core=int(b.actual_tier.eq('shared_core').sum()) if structured else np.nan,
                                  designed_additions=int(b.actual_tier.eq('addition').sum()) if structured else np.nan,
                                  shared_across_three_lists_n=len(all_ecos[method]),shared_across_three_ids=ids_text(all_ecos[method]),
                                  selected_only_for_this_focal_ecosystem_n=len(all_b-other),
                                  selected_only_for_this_focal_ecosystem_ids=ids_text(all_b-other),
                                  jaccard_to_M5=jaccard(all_a,all_b),lost_from_M5=ids_text(all_a-all_b),gained_vs_M5=ids_text(all_b-all_a)))
            for label,tier,dom in [('all',None,None),('health',None,HEALTH),('physical_service',None,SERVICE),
                                  ('monetary',None,MONETARY),('shared_core','shared_core',None),
                                  ('shared_health','shared_core',HEALTH),('shared_physical_service','shared_core',SERVICE),
                                  ('all_additions','addition',None),('health_additions','addition',HEALTH),
                                  ('physical_service_additions','addition',SERVICE)]:
                def selected_subset(frame):
                    mask=pd.Series(True,index=frame.index)
                    if tier:mask&=frame.actual_tier.eq(tier)
                    if dom:mask&=frame[DOMAIN].eq(dom)
                    return set(frame.loc[mask,ID])
                u=selected_subset(a);v=selected_subset(b)
                defined=structured or tier is None
                retained=u&all_b
                retention.append(dict(method=method,ecosystem=e.capitalize(),stratum=label,
                                      reference='M5',reference_n=len(u),retained_anywhere=len(retained),
                                      fraction_retained_anywhere=len(retained)/len(u),
                                      retained_same_stratum=len(u&v) if defined else np.nan,
                                      comparison_stratum_n=len(v) if defined else np.nan,
                                      same_stratum_jaccard=jaccard(u,v) if defined else np.nan,
                                      lost_from_list=ids_text(u-all_b),added_to_stratum=ids_text(v-u) if defined else None,
                                      data_scope='focal list',stratum_defined_for_method=defined))
    write(out,'overlaps',overlaps);write(out,'structure',structure)
    write(out,'health_dimensions',dimensions);write(out,'retention',retention)


def competition(mats,lists,out):
    summaries=[];individual=[];cutrows=[]
    methods=[('M5','M5'),('S1','S1'),('S2','S2'),('M4','M4'),('S3','S3'),('M4R','M4R'),('S3R','S3R'),('T6','T6'),('FCORE','M5')]
    for method,scenario in methods:
        frame=mats[scenario]
        for eco in FOCAL:
            for dom in [HEALTH,SERVICE]:
                pool=frame[frame[ECO].eq(eco)&frame[DOMAIN].eq(dom)&frame[GATE]&~frame.scope_values.eq('all')].copy()
                check(len(pool)>=2,'Focal addition pool too small')
                mr=ordered(pool,MERIT_ORDER);fr=ordered(pool,FREQ_ORDER)
                order=fr if method=='FCORE' else mr
                unit=DOC if method=='FCORE' else SCORE
                actual=lists[lists.method.eq(method)&lists[ECO].eq(eco)&lists[DOMAIN].eq(dom)&lists.actual_tier.eq('addition')]
                check(set(order.head(2)[ID])==set(actual[ID]),f'Addition selection ranking mismatch {method},{eco},{dom}')
                key=(method,eco.capitalize(),dom)
                values=[float(order.iloc[1][unit]),float(order.iloc[2][unit]) if len(order)>2 else np.nan]
                summaries.append(dict(method=key[0],ecosystem=key[1],domain=key[2],eligible_restricted_pool=len(pool),
                                      available_places=2,competitive=len(pool)>2,filling_all=len(pool)==2,ranking_variable=unit,
                                      id_rank2=order.iloc[1][ID],id_rank3=order.iloc[2][ID] if len(order)>2 else None,
                                      rank2_value=values[0],rank3_value=values[1],runnerup_gap=values[0]-values[1],
                                      cutoff_value_tied=len(order)>2 and values[0]==values[1],
                                      additional_ids=ids_text(actual[ID]),
                                      frequency_top2=ids_text(fr.head(2)[ID]),merit_top2=ids_text(mr.head(2)[ID]),
                                      frequency_and_merit_identical=set(fr.head(2)[ID])==set(mr.head(2)[ID])))
                freq_r={v:i+1 for i,v in enumerate(fr[ID])}
                merit_r={v:i+1 for i,v in enumerate(mr[ID])}
                for n,(_,v) in enumerate(order.iterrows(),1):
                    individual.append(dict(method=key[0],ecosystem=key[1],domain=dom,indicator_id=v[ID],position=n,
                                          selected=n<=2,frequency_position=freq_r[v[ID]],merit_position=merit_r[v[ID]],
                                          paper_count=v[DOC],validation_papers=v[VAL],literature_score=v[LIT],
                                          validation_feasibility_score=v[SCORING[-1]],top_probability=v[PROB],composite_merit=v[SCORE]))
    for method in ['M0','M1','M2','M3']:
        for eco in FOCAL:
            part=mats['M5'][mats['M5'][ECO].eq(eco)]
            for d,q in QUOTAS.items():
                group=part[part[DOMAIN].eq(d)]
                if method=='M0':mask=group.scope_gate_pass & group[DOC].gt(0)
                elif method=='M1':mask=group[GATE] & group[DOC].gt(0)
                else:mask=group[GATE]
                rows=ordered(group[mask],MERIT_ORDER if method=='M3' else FREQ_ORDER)
                col=SCORE if method=='M3' else DOC
                cutoff=rows.iloc[q-1];runner=rows.iloc[q] if len(rows)>q else None
                cutrows.append(dict(method=method,ecosystem=eco.capitalize(),domain=d,pool=len(rows),places=q,
                                    score_field=col,last_selected=cutoff[ID],selected_value=cutoff[col],
                                    first_excluded=runner[ID] if runner is not None else None,
                                    excluded_value=runner[col] if runner is not None else np.nan))
    write(out,'competition',summaries);write(out,'competition_candidates',individual);write(out,'flat_cutoffs',cutrows)



def membership_details(lists,mats,out):
    swaps=[];gate_checks=[]
    contrasts=[('M0','M1'),('M1','M2'),('M2','M3'),('M3','M5'),('M4','M5'),('M4R','M5'),
               ('FCORE','M5'),('M5','S1'),('M5','S2'),('M5','S3'),('M5','S3R'),('M5','T6')]
    for before,after in contrasts:
        am=mats[SCENARIO[before]].set_index(KEY)
        bm=mats[SCENARIO[after]].set_index(KEY)
        for e in FOCAL:
            av=lists[lists.method.eq(before)&lists[ECO].eq(e)].set_index(ID)
            bv=lists[lists.method.eq(after)&lists[ECO].eq(e)].set_index(ID)
            for i in sorted(set(av.index)^set(bv.index)):
                x=am.loc[(e,i)];y=bm.loc[(e,i)]
                rec=dict(before_method=before,after_method=after,ecosystem=e.capitalize(),domain=x[DOMAIN],indicator_id=i,
                         direction='entry' if i in bv.index else 'exit',before_tier=av.at[i,'actual_tier'] if i in av.index else None,
                         after_tier=bv.at[i,'actual_tier'] if i in bv.index else None)
                for c in [DOC,VAL,DIVERSITY,LIT,SCORING[-1],GATE,'gate_status',PROB,SCORE,'eligible_merit_rank','addition_pool_rank','core_pool_rank']:
                    rec['before_'+c]=x[c];rec['after_'+c]=y[c]
                swaps.append(rec)
            if (before,after)==('M0','M1'):
                fail=av[~av[GATE]]
                check(set(fail.index)==set(av.index)-set(bv.index),'Frequency gate bound: unexpected additional replacements')
                gate_checks.append(dict(ecosystem=e.capitalize(),original_size=len(av),gated_size=len(bv),
                                        originally_selected_failures=len(fail),previous_ids_removed=ids_text(av.index.difference(bv.index)),
                                        entering_ids=ids_text(bv.index.difference(av.index)),
                                        maximum_number_of_replacements=len(fail)))
    write(out,'membership_changes',swaps);write(out,'gate_bound',gate_checks)


def verify_service_window(archive,mats,out):
    ranks=read(archive/'03_Indicator_Selection'/'rank_distribution.csv')
    ids=[ECO,ID]
    ranks=ranks[ranks[DOMAIN].eq(SERVICE)]
    r=ranks.pivot(index=ids,columns='rank',values='draw_count').fillna(0)
    check(r.sum(axis=1).eq(5000).all(),'Service rank totals')
    p=mats['M5'];q=mats['T6']
    p=p.loc[p[DOMAIN].eq(SERVICE) & p[GATE]].set_index(ids).sort_index()
    q=q.loc[q[DOMAIN].eq(SERVICE) & q[GATE]].set_index(ids).sort_index()
    pd.testing.assert_index_equal(p.index,r.sort_index().index)
    p5=r.loc[:,r.columns<=5].sum(axis=1).reindex(p.index)/5000
    p6=r.loc[:,r.columns<=6].sum(axis=1).reindex(p.index)/5000
    np.testing.assert_allclose(p5,p[PROB],atol=1e-12,rtol=0)
    np.testing.assert_allclose(p6,q[PROB],atol=1e-12,rtol=0)
    np.testing.assert_allclose(p[SCORE]+15*(p6-p5),q[SCORE],atol=1e-6,rtol=0)
    table=pd.DataFrame({'k5_probability':p5,'k6_probability':p6,'k5_merit':p[SCORE],'k6_merit':q[SCORE],
                        'k5_tier':p[TIER],'k6_tier':q[TIER],'k5_addition_rank':p.addition_pool_rank,
                        'k6_addition_rank':q.addition_pool_rank})
    write(out,'service_window',public_keys(table.reset_index()))


def outputs(archive,out):
    if out.resolve().is_relative_to(archive.resolve()):
        raise ValueError('Choose an output directory outside the public release')
    out.mkdir(parents=True,exist_ok=True)
    mats,docs,claims=load_matrices(archive)
    lists=selection_outputs(mats,archive,out)
    touched=audit_pathways(archive,docs,claims,mats,out)
    propagate(mats,touched,out)
    overlaps_and_structure(lists,out)
    competition(mats,lists,out)
    membership_details(lists,mats,out)
    verify_service_window(archive,mats,out)
    source_paths=['05_Source_Code/indicator_selection/public_scoring.py','05_Source_Code/indicator_selection/replay_from_public_evidence.py',
                  '02_Literature_and_Evidence_Data/claim_records.csv','02_Literature_and_Evidence_Data/paper_metadata.csv',
                  '02_Literature_and_Evidence_Data/audit_results.csv','03_Indicator_Selection/applicability_matrix.csv',
                  '03_Indicator_Selection/weight_draws.csv','03_Indicator_Selection/rank_distribution.csv',
                  '03_Indicator_Selection/indicator_comparison.csv',
                  '03_Indicator_Selection/scenario_matrices/remove_audited_false_positives_matrix.csv',
                  '03_Indicator_Selection/scenario_matrices/validated_as_used_matrix.csv']
    source_paths+=sorted(p.relative_to(archive).as_posix() for p in (archive/'03_Indicator_Selection'/'scoring_inputs').glob('*.csv'))
    write(out,'source_checksums',[{'file':part,'sha256':hashlib.sha256((archive/part).read_bytes()).hexdigest()} for part in source_paths])
    print(f'Verified baseline and two published claim scenarios, {len(mats)} matrices of 472 cells, and {len(lists)} memberships across {len(SCENARIO)} list variants.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,required=True,help='Root of the extracted public TEIKG v1.0.0 release')
    parser.add_argument('--out',type=Path,default=Path(__file__).resolve().parent/'outputs')
    args=parser.parse_args()
    outputs(args.archive,args.out)

