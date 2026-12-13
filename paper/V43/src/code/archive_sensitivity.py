"""Replay classification of archived copies and both indicator selectors, the archive sensitivity analysis.
Run with python -B code/archive_sensitivity.py --out <a new directory>.
The input ranks summarize file attributes within each normalized title group.
No names, file paths, original file sizes or full texts are required.
"""
from pathlib import Path
import argparse
import numpy as np
import pandas as pd
from replay import (ROOT, KEY, ECOSYSTEMS, CLASSES, build_matrix, select_indicators, write)
from stage37 import CORE_CLAIM_TYPES, N_WEIGHT_DRAWS, RANDOM_SEED

C = ROOT / "corpus"
I = ROOT / "replay_inputs"
DOMAINS = {"health":14, "service_physical":6, "service_monetary":2}
scenarios = ["baseline","exclude","path_ties","reassign"]
import stage37 as engine
import sys
sys.path.insert(0,str(ROOT/"analysis"))
from selection import add_rank_columns, rerank
def pathways(m,scenario):
    frame=add_rank_columns(m)
    rr=frame[frame.ecosystem_code.eq("river") & frame.indicator_domain.eq("health") & frame.addition_pool_rank.notna()].copy()
    hh=frame[frame.scope_values.eq("all") & frame.indicator_domain.eq("health")].copy()
    hh=hh[hh.ecosystem_code.eq("desert")].copy() # only use the across-type score/rank in the summary below
    z=hh[["entity_id","core_pool_merit","core_pool_rank"]].copy()
    z["passed_types"]=z.entity_id.map(frame.groupby("entity_id").all_mandatory_gates_pass.sum())
    z["phase"]=scenario
    return rr[["entity_id","core_document_count","validated_document_count",*engine.SCORE_COLUMNS,"pareto_front","top_set_selection_probability","selection_merit_0_100","addition_pool_rank","selection_class"]].assign(phase=scenario),z


def classifications():
    labels = pd.read_csv(C/"archive_labels.csv", keep_default_na=False)
    docs = pd.read_csv(I/"documents.csv")
    assert labels.id.is_unique and docs.id.is_unique and len(docs)==len(labels)==9938
    assert labels.set_index("id").primary_ecosystem.sort_index().equals(docs.set_index("id").primary_ecosystem.sort_index())
    a = pd.read_csv(C/"archive_copies.csv")
    assert not a.isna().any().any() and set(a.id)==set(labels.id)
    assert a.year_parseable.isin([0,1]).all() and not a.duplicated(["id","path_rank"]).any()
    assert set(a.ecosystem)==set(docs.primary_ecosystem)
    assert a.groupby("id").size().equals(a.groupby("id").path_rank.max()) and a.path_rank.min()==1
    sizes=a.groupby("id").size_rank
    assert sizes.min().eq(1).all() and sizes.nunique().equals(sizes.max())
    a=a.sort_values(["id","size_rank","year_parseable","path_rank"],ascending=[True,True,False,True])
    first=a.drop_duplicates(["id","ecosystem"]).copy()
    first["order"]=first.groupby("id").cumcount()
    kept=first[first.order==0].set_index("id").ecosystem
    second=first[first.order==1].set_index("id").ecosystem
    others=first[first.order>0].groupby("id").ecosystem.agg(lambda v:";".join(sorted(v)))
    assert (labels.id.map(kept)==labels.primary_ecosystem).all()
    assert (labels.id.map(others).fillna("")==labels.other_ecosystems).all()
    labels["alternative"]=labels.id.map(second).fillna("")
    labels["n_types"]=labels.id.map(first.groupby("id").size())
    assert labels.alternative.ne("").sum()==1703
    # Determine which key first leaves a single distinct class, irrespective of ties between copies of that class.
    top=a[a.size_rank==1]
    dated=top[top.year_parseable.eq(top.groupby("id").year_parseable.transform("max"))]
    labels["resolution"]=np.select([labels.n_types==1,labels.id.map(top.groupby("id").ecosystem.nunique())==1,
        labels.id.map(dated.groupby("id").ecosystem.nunique())==1],["one_type","size","year"],default="path")
    assert labels.resolution.value_counts().to_dict()=={"one_type":8235,"size":549,"path":1154}
    counts=pd.read_csv(C/"analysis_counts.csv").set_index("primary_type")
    assert (counts.analysis==labels.groupby("primary_ecosystem").size().reindex(counts.index)).all()
    assert (counts.multiple_catalog_types==labels[labels.n_types>1].groupby("primary_ecosystem").size().reindex(counts.index)).all()
    return docs,labels

def select(m):
    focal=m[m.ecosystem_code.isin(ECOSYSTEMS)]
    g=focal[focal.selection_class.isin(CLASSES)].copy()
    g["method"]="graph"
    f=focal[focal.scope_gate_pass & focal.core_document_count.gt(0)].sort_values(["core_document_count","entity_id"],ascending=[False,True]).copy()
    f=f[f.groupby(["ecosystem_code","indicator_domain"]).cumcount()<f.indicator_domain.map(DOMAINS)]
    f["method"]="frequency"
    f["selection_class"]="frequency"
    sel=pd.concat([g,f],ignore_index=True)
    assert not sel.duplicated(["method"]+KEY).any()
    return sel[["method"]+KEY+["indicator_domain","selection_class","core_document_count"]].sort_values(["method"]+KEY)
    
def names(ids):
    return "|".join(sorted(ids))

def run(out,archive=None):
    out.mkdir(parents=True,exist_ok=True)
    docs,labels=classifications()
    write(labels,out/"classification.csv")
    claims=pd.read_csv(I/"claims.csv").rename(columns={"indicator_id":"entity_id","document_id":"canonical_document_id"})
    assert len(claims)==228621 and claims.canonical_document_id.isin(docs.id).all()
    alts=labels[labels.n_types>1].set_index("id").alternative
    base=pd.read_csv(ROOT/"selection/baseline_matrix.csv")
    published=pd.read_csv(ROOT/"selection/list_memberships.csv")
    measurable=pd.read_csv(ROOT/"regional/measurability.csv").set_index("indicator_id").measurement_status.eq("measurable")
    targets=pd.read_csv(ROOT/"standards/target_audit.csv",keep_default_na=False)
    targets=targets[targets.module.isin(["both","GCR"])].copy()
    assert len(targets)==34 and targets.target.is_unique
    focalcores,lists,summary,changes,flows,counts,impacts=[],[],[],[],[],[],[]
    records_river=[];records_core=[]
    keys=["method"]+KEY
    # These two diagnostic cases were located after the full reassignment. Each rerun starts from the original corpus.
    cases=[]
    for indicator,to_type,actions,page in [("IND-H-014","desert",CORE_CLAIM_TYPES,6),("IND-H-034","river",{"validated"},10)]:
        ex=claims[(claims.entity_id==indicator)&claims.claim_type.isin(actions)&claims.canonical_document_id.isin(alts[alts.eq(to_type)].index)]
        assert len(ex)==1
        source=ex.iloc[0]
        doc=source.canonical_document_id
        origin=labels.loc[labels.id==doc,"primary_ecosystem"].item()
        assert labels.loc[labels.id==doc,"resolution"].item()=="path"
        cases.append(dict(phase="one_"+indicator[-3:],document_id=doc,claim_id=source.id,evidence_id=source.evidence_id,pdf_page=page,
            original=origin,alternative=to_type,indicator=indicator,action=source.claim_type))
    write(pd.DataFrame(cases),out/"case_locators.csv")
    if archive is not None:
        ev=pd.read_csv(archive/"02_Literature_and_Evidence_Data"/"evidence_records.csv").set_index("id")
        for case in cases:
            rec=ev.loc[case["evidence_id"]]
            assert rec.document_id==case["document_id"] and int(rec.pdf_page)==case["pdf_page"] and rec.claim_type==case["action"]
    single={c["phase"]:c["document_id"] for c in cases}
    assert N_WEIGHT_DRAWS==5000
    for scenario in scenarios+list(single):
        d=docs.copy()
        if scenario=="exclude":d=d[~d.id.isin(alts.index)].copy()
        if scenario in single:
            key=single[scenario]
            d.loc[d.id==key,"primary_ecosystem"]=alts[key]
            assert (d.primary_ecosystem!=docs.primary_ecosystem).sum()==1
        if scenario=="path_ties":
            tied=labels[labels.resolution=="path"].set_index("id").alternative
            d["primary_ecosystem"]=d.id.map(tied).fillna(d.primary_ecosystem)
            assert (d.primary_ecosystem!=docs.primary_ecosystem).sum()==1154
        if scenario=="reassign":d["primary_ecosystem"]=d.id.map(alts).fillna(d.primary_ecosystem)
        k=claims[claims.canonical_document_id.isin(d.id)].copy()
        if scenario=="reassign":
            assert k.equals(claims) and (d.primary_ecosystem!=docs.primary_ecosystem).sum()==1703
        assert len(d)==(8235 if scenario=="exclude" else 9938)
        raw=build_matrix(d,k,I/"config")
        m=select_indicators(raw).sort_values(["class_code","indicator_domain","entity_id"]).reset_index(drop=True)
        assert m[KEY].equals(base[KEY]) and not m.duplicated(KEY).any() and len(m)==472
        if scenario=="baseline":
            pd.testing.assert_frame_equal(m.fillna("").astype(str).loc[:,m.dtypes=='object'],base.fillna("").astype(str).loc[:,m.dtypes=='object'])
            pd.testing.assert_frame_equal(m.loc[:,m.dtypes!='object'],base.loc[:,m.dtypes!='object'],check_dtype=False,rtol=1e-9,atol=1e-9)
            ref=m
        else:
            write(m,out/(scenario+"_matrix.csv"))
        # Independently count unique paper-indicator pairs, including pairs outside vocabulary scope.
        support=k[k.entity_type.eq("INDICATOR")&k.claim_type.isin(CORE_CLAIM_TYPES)&k.entity_id.isin(m.entity_id)][["canonical_document_id","entity_id"]].drop_duplicates().copy()
        support["ecosystem_code"]=support.canonical_document_id.map(d.set_index("id").primary_ecosystem)
        assert support.groupby(KEY).size().reindex(pd.MultiIndex.from_frame(m[KEY]),fill_value=0).tolist()==m.core_document_count.tolist()
        if scenario=="baseline":links=support.copy()
        if scenario!="exclude":assert support.iloc[:,:2].equals(links.iloc[:,:2])
        for e,n in d.primary_ecosystem.value_counts().sort_index().items():
            ids=d[d.primary_ecosystem==e].id
            sp=support[support.ecosystem_code==e]
            counts.append([scenario,e,n,len(k[k.canonical_document_id.isin(ids)]),sp.canonical_document_id.nunique(),len(sp)])
        rr,cc=pathways(m,scenario)
        records_river.append(rr);records_core.append(cc)
        if scenario in ("reassign","one_034"):
            # Mechanism check. Only this feasibility score is reset. Both scores pass the gate.
            ix=raw.ecosystem_code.eq("river")&raw.entity_id.eq("IND-H-034")
            col="validation_feasibility_score_0_2"
            assert raw.loc[ix,col].tolist()==[2] and ref.loc[ref.ecosystem_code.eq("river")&ref.entity_id.eq("IND-H-034"),col].tolist()==[1]
            weights=np.random.default_rng(RANDOM_SEED).dirichlet(np.full(6,engine.WEIGHT_DIRICHLET_ALPHA),size=N_WEIGHT_DRAWS)
            replay=rerank(raw,weights,5,engine).sort_values(["class_code","indicator_domain","entity_id"]).reset_index(drop=True)
            pd.testing.assert_frame_equal(m,replay,check_dtype=False,rtol=1e-9,atol=1e-9)
            reset=raw.copy()
            reset.loc[ix,col]=1
            reset.loc[ix,"gate_status"]="PASS_CONDITIONAL"
            rr,_=pathways(rerank(reset,weights,5,engine),scenario+"_restore_034")
            records_river.append(rr)
        selected=select(m)
        selected["measurable"]=selected.entity_id.map(measurable)
        assert not selected.measurable.isna().any()
        if scenario=="baseline":
            assert set(map(tuple,published[keys].values))==set(map(tuple,selected[keys].values))
            refsel=selected
        lists.append(selected.assign(scenario=scenario))
        shared=m[m.selection_class.eq("cross_type_core")]
        intersection=set(shared.groupby("entity_id").filter(lambda a:len(a)==8).entity_id)
        if scenario=="baseline":old=intersection
        for ent,z in shared.groupby("entity_id"):
            focalcores.append([scenario,ent,z.indicator_domain.iloc[0],len(z),names(z.ecosystem_code),ent in old])
        j=m.ecosystem_code.isin(ECOSYSTEMS)
        for area,mask in [("all",m.entity_id.notna()),("focal",j)]:
            diff=[int(((m[c]!=ref[c])&mask).sum()) for c in ["core_document_count","literature_support_score_0_2","regional_transfer_score_0_2","validation_feasibility_score_0_2","all_mandatory_gates_pass"]]
            flows.append([scenario,area,int(mask.sum()),*diff,int((m.all_mandatory_gates_pass&mask).sum())])
        for method in ["graph","frequency"]:
            scored=selected[selected.method==method]
            orig=refsel[refsel.method==method]
            matched=[]
            for t in targets.itertuples():
                dd=scored.loc[scored.ecosystem_code==t.ecosystem.lower()]
                ids=set(dd.entity_id).intersection(t.covered_direct_ids.split("|"))
                impacts.append([scenario,method,t.ecosystem.lower(),t.target,names(ids),int(bool(ids))])
                if ids:matched.append(t.target)
            for eco in ECOSYSTEMS+["total"]:
                u=scored if eco=="total" else scored[scored.ecosystem_code==eco]
                b=orig if eco=="total" else orig[orig.ecosystem_code==eco]
                k0=set(map(tuple,b[KEY].values)); k1=set(map(tuple,u[KEY].values))
                retained=len(k0&k1)
                nd=len(matched) if eco=="total" else targets[targets.ecosystem.str.lower().eq(eco)&targets.target.isin(matched)].shape[0]
                summary.append([scenario,method,eco,len(b),len(u),retained,int(u.measurable.sum()),nd,len(intersection) if method=="graph" else "",len(intersection&old) if method=="graph" else ""])
                if eco=="total":continue
                for tier,domain in b[["selection_class","indicator_domain"]].drop_duplicates().itertuples(index=False,name=None):
                    def entities(x):return set(x[(x.selection_class==tier)&(x.indicator_domain==domain)].entity_id)
                    r,t=entities(b),entities(u)
                    changes.append([scenario,method,eco,tier,domain,len(r),len(t),len(r&t),names(r-t),names(t-r)])
    write(pd.concat(records_river,ignore_index=True),out/"river_ranks.csv")
    write(pd.concat(records_core,ignore_index=True),out/"core_ranks.csv")
    write(pd.concat(lists,ignore_index=True),out/"selections.csv")
    for records,cols,path in [
        (counts,"scenario ecosystem papers records supporting_papers paper_indicator_pairs","counts"),
        (focalcores,"scenario entity_id domain n_types types original_core","shared_core"),
        (impacts,"scenario method ecosystem target direct_ids direct","target_matches"),
        (flows,"scenario coverage combinations support_count_changed literature_changed transfer_changed validation_changed gate_changed eligible","score_changes"),
        (summary,"scenario method ecosystem original selected retained measurable direct_targets core_across_eight retained_core_across_eight","outcomes"),
        (changes,"scenario method ecosystem tier domain original selected retained lost gained","changes")]:
        df=pd.DataFrame(records,columns=cols.split())
        write(df,out/(path+".csv"))
        if path=="outcomes":
            print(df[df.ecosystem=="total"].to_string(index=False))
            assert df[(df.ecosystem=="total")&(df.scenario=="baseline")].iloc[:,6:8].values.tolist()==[[57,5],[38,9]]
    print("All eight ecosystem types recomputed. Paired weight draws:",N_WEIGHT_DRAWS,"seed",RANDOM_SEED)
if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--archive",type=Path,help="Optional TEIKG v1.0.0 directory for checking both page locators")
    args=ap.parse_args()
    run(args.out,args.archive)

