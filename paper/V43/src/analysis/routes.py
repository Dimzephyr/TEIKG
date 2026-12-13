"""Factor the S2 relabeling into its literature and validation-feasibility score pathways.

First coordinate: L0 or L2 = original records or the published S2 records. These determine
the five paper action counts, action diversity, and the first five criterion scores.
Second coordinate: V0 or V2 = the validation-feasibility score from baseline or S2.
The four non-literature criteria among the first five are identical across L0 and L2.
Run: python routes.py --archive /path/to/release --out outputs
"""
import argparse
import importlib
import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.dont_write_bytecode=True
from selection import (ADDITION, CHOSEN, DOC, DOMAIN, ECO, FOCAL, GATE, HEALTH, ID, KEY, LIT,
                       PROB, SCORE, SCORING, STATUSES, TIER, VAL, DIVERSITY, add_rank_columns,
                       check, ids_text, jaccard, method_memberships, public_keys, read, rerank,
                       same_archived, write)

CELLS={'L0_V0':('baseline','baseline'), 'L2_V0':('validated_as_used','baseline'),
       'L0_V2':('baseline','validated_as_used'), 'L2_V2':('validated_as_used','validated_as_used')}
FOUR={('grassland','IND-H-002'),('grassland','IND-H-003'),('river','IND-H-034'),('river','IND-H-042')}
V_SCORE=SCORING[-1]
BINARY=STATUSES[:6]


def gate_status(frame):
    """Recompute conditional vs full passage when a feasibility score changes."""
    frame['validation_gate_pass']=frame[V_SCORE].ge(1)
    frame[GATE]=frame[BINARY].all(axis=1)
    conditional=frame[SCORING[2:]].lt(2).any(axis=1)
    result=pd.Series(np.where(conditional,'PASS_CONDITIONAL','PASS'),index=frame.index)
    labels=['SCOPE','LITERATURE','DATA','TIME','SCALE','VALIDATION']
    for idx in frame.index[~frame[GATE]]:
        failures=[label for name,label in zip(BINARY,labels) if not frame.at[idx,name]]
        result.at[idx]='FAIL_'+';'.join(failures)
    frame['gate_status']=result


def replays(archive):
    module_dir=archive/'05_Source_Code'/'indicator_selection'
    sys.path.insert(0,str(module_dir))
    engine=importlib.import_module('public_scoring')
    replay=importlib.import_module('replay_from_public_evidence')
    check(Path(engine.__file__).resolve().parent==module_dir.resolve(),'Wrong archive engine import')
    states={};source={}
    sel=archive/'03_Indicator_Selection'
    data=sel/'scoring_inputs'
    for name in ('baseline','validated_as_used'):
        docs,claims=replay.load_for_scenario(archive,name)
        states[name]=engine.select_indicators(engine.build_matrix(docs,claims,data))
        filename=sel/'applicability_matrix.csv' if name=='baseline' else sel/'scenario_matrices'/'validated_as_used_matrix.csv'
        source[name]=read(filename)
        same_archived(states[name],source[name],name)
    a,b=(states['baseline'],states['validated_as_used'])
    pd.testing.assert_frame_equal(a[KEY+[DOC,*SCORING[1:5]]],b[KEY+[DOC,*SCORING[1:5]]])
    pd.testing.assert_frame_equal(a[BINARY+[GATE]],b[BINARY+[GATE]])
    weights=np.random.default_rng(engine.RANDOM_SEED).dirichlet(
        np.full(len(SCORING),engine.WEIGHT_DIRICHLET_ALPHA),size=engine.N_WEIGHT_DRAWS)
    np.testing.assert_allclose(weights,read(sel/'weight_draws.csv')[SCORING].to_numpy(float),rtol=1e-15,atol=1e-16)
    matrices={}
    for label,(literature,validation) in CELLS.items():
        f=states[literature].copy()
        donor=states[validation].set_index(KEY)[V_SCORE]
        f[V_SCORE]=donor.reindex(pd.MultiIndex.from_frame(f[KEY])).to_numpy()
        gate_status(f)
        pd.testing.assert_series_equal(f[GATE],a[GATE])
        scored=rerank(f,weights,5,engine)
        if literature==validation:same_archived(scored,source[literature],label)
        matrices[label]=add_rank_columns(scored)
    return matrices


def products(mats,out):
    ls=pd.concat([method_memberships(m,f) for m,f in mats.items()],ignore_index=True)
    cols=['method',ECO,ID,DOMAIN,'actual_tier',DOC,VAL,DIVERSITY,LIT,V_SCORE,'gate_status',SCORE,PROB,
          'eligible_merit_rank','addition_pool_rank']
    write(out,'route_lists',public_keys(ls[cols].copy()))
    long=pd.concat([f.assign(route=m) for m,f in mats.items()],ignore_index=True)
    cols=['route',ECO,ID,DOMAIN,DOC,VAL,DIVERSITY,*SCORING,GATE,'gate_status','pareto_front',
          SCORE,PROB,'eligible_merit_rank','addition_pool_rank',TIER]
    write(out,'route_matrices',public_keys(long[cols].copy()))
    cases=long[[tuple(x) in FOUR for x in long[KEY].to_numpy()]].copy()
    check(len(cases)==16,'Lost target candidate')
    write(out,'route_four_candidates',public_keys(cases[cols].sort_values([ECO,ID,'route'])))
    def groups(method,eco):
        return ls[ls.method.eq(method)&ls[ECO].eq(eco)]
    summary=[]
    for m,n in itertools.combinations(CELLS,2):
        for e in FOCAL:
            a=groups(m,e);b=groups(n,e)
            for label,rule in [('full',lambda x:np.repeat(True,len(x))),('health_additions',lambda x:x.actual_tier.eq('addition')&x[DOMAIN].eq(HEALTH)),
                               ('all_additions',lambda x:x.actual_tier.eq('addition')),('shared_core',lambda x:x.actual_tier.eq('shared_core')),
                               ('physical_additions',lambda x:x.actual_tier.eq('addition')&x[DOMAIN].eq('service_physical')),
                               ('monetary',lambda x:x.actual_tier.eq('monetary'))]:
                u=set(a.loc[rule(a),ID]);v=set(b.loc[rule(b),ID])
                summary.append(dict(before=m,after=n,ecosystem=e.capitalize(),tier=label,
                                    before_n=len(u),after_n=len(v),retained=len(u&v),jaccard=jaccard(u,v),
                                    exit_ids=ids_text(u-v),entry_ids=ids_text(v-u)))
    write(out,'route_contrasts',summary)
    rows=[]
    for label,(lit,valid) in CELLS.items():
        f=mats[label].set_index(KEY).sort_index();a=mats['L0_V0'].set_index(KEY).sort_index()
        masks={'All eight':np.repeat(True,len(a)),'Three focal':a.index.get_level_values(ECO).isin(FOCAL)}
        masks.update({e.capitalize():a.index.get_level_values(ECO)==e for e in FOCAL})
        for scope,key in masks.items():
            src=a.loc[key];target=f.loc[key]
            row=dict(route=label,literature_record_source=lit,sixth_criterion_source=valid,scope=scope,n=len(src))
            for col in (DOC,VAL,DIVERSITY,LIT,V_SCORE,GATE,'gate_status',SCORE,PROB,'eligible_merit_rank','addition_pool_rank'):
                if pd.api.types.is_bool_dtype(src[col]) or not pd.api.types.is_numeric_dtype(src[col]):
                    ch=src[col].ne(target[col])
                else:ch=~np.isclose(src[col],target[col],atol=1e-8,rtol=0,equal_nan=True)
                row['changed_'+col]=int(np.sum(ch))
            u=src[TIER].isin(CHOSEN);v=target[TIER].isin(CHOSEN)
            row['lost_from_original']=int((u&~v).sum());row['new_vs_original']=int((~u&v).sum())
            rows.append(row)
    write(out,'route_changes',rows)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',required=True,type=Path)
    ap.add_argument('--out',type=Path,default=Path(__file__).resolve().parent/'outputs')
    args=ap.parse_args()
    check(not args.out.resolve().is_relative_to(args.archive.resolve()),'Choose an output outside the release')
    args.out.mkdir(parents=True,exist_ok=True)
    products(replays(args.archive),args.out)
    print('Verified L0_V0 against archived M5 and L2_V2 against S2; four 472-row matrices and 264 list memberships.')


if __name__=='__main__':
    main()

