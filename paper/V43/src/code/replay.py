"""Reproduce the three screening matrices and the baseline distribution of ranks."""
import argparse
from pathlib import Path
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from stage37 import (build_matrix, select_indicators, SCORE_COLUMNS, RANDOM_SEED,
                     N_WEIGHT_DRAWS, WEIGHT_DIRICHLET_ALPHA)

CLASSES = ["cross_type_core", "type_specific", "monetary_value_separate"]
ECOSYSTEMS = ["grassland", "cropland", "river"]
KEY = ["ecosystem_code", "entity_id"]
WINDOWS = {"health":14, "service_physical":5, "service_monetary":2}

def write(df, path):
    df.to_csv(path, index=False, encoding="utf-8-sig")

def distribution(raw, out):
    eligible = raw.loc[raw.all_mandatory_gates_pass]
    weights = np.random.default_rng(RANDOM_SEED).dirichlet(
        np.full(len(SCORE_COLUMNS), WEIGHT_DIRICHLET_ALPHA), size=N_WEIGHT_DRAWS)
    write(pd.DataFrame(weights, columns=SCORE_COLUMNS).rename_axis("draw_index_0_based").reset_index(), out/"weight_draws.csv")
    rows = []
    for (eco, domain), group in eligible.groupby(["ecosystem_code","indicator_domain"], sort=True):
        scores = group[SCORE_COLUMNS].to_numpy(dtype=float) @ weights.T / 2.0 * 100.0
        order = np.argsort(-scores, axis=0, kind="stable")
        ranks = np.empty_like(order)
        ranks[order, np.arange(len(weights))] = np.arange(1,len(group)+1)[:,None]
        np.testing.assert_allclose(ranks.std(axis=1), group.perturbed_rank_sd, atol=1e-10)
        np.testing.assert_allclose(ranks.mean(axis=1), group.perturbed_rank_mean, atol=1e-10)
        np.testing.assert_allclose((ranks<=min(WINDOWS[domain],len(group))).mean(axis=1),group.top_set_selection_probability)
        for (_, meta), vector in zip(group.iterrows(),ranks):
            counts = np.bincount(vector, minlength=len(group)+1)
            for rank in range(1,len(group)+1):
                rows.append((eco,domain,meta.entity_id,rank,counts[rank],len(weights)))
    hist = pd.DataFrame(rows,columns=["ecosystem_code","indicator_domain","entity_id","rank","draw_count","total_draws"])
    assert len(eligible)==316 and hist.groupby(KEY).draw_count.sum().eq(5000).all()
    write(hist,out/"rank_distribution.csv")

def main(out):
    inp = ROOT/"replay_inputs"
    docs=pd.read_csv(inp/"documents.csv")
    claims=pd.read_csv(inp/"claims.csv").rename(columns={"indicator_id":"entity_id","document_id":"canonical_document_id"})
    audit=pd.read_csv(inp/"audit_public_keys.csv")
    rejected=audit.loc[audit.adjudicated_verdict.eq("False_Positive"),"claim_id"]
    assert len(docs)==9938 and len(claims)==228621 and len(rejected)==32
    trimmed=claims.loc[~claims.id.isin(rejected)].copy()
    extreme=claims.copy()
    flag=extreme.entity_type.eq("INDICATOR") & extreme.claim_type.eq("validated")
    assert len(claims)-len(trimmed)==32 and flag.sum()==5487
    extreme.loc[flag,"claim_type"]="used"
    out.mkdir(parents=True,exist_ok=True)
    scenarios={"baseline":claims,"remove_audited_false_positives":trimmed,"validated_as_used":extreme}
    membership=[]
    for scenario, current in scenarios.items():
        raw=build_matrix(docs,current,inp/"config")
        if scenario=="baseline": distribution(raw,out)
        matrix=select_indicators(raw).sort_values(["class_code","indicator_domain","entity_id"]).reset_index(drop=True)
        source = (ROOT / "selection" / "baseline_matrix.csv" if scenario == "baseline"
                  else ROOT / "rank_and_sensitivity" / (scenario + "_matrix.csv"))
        frozen = pd.read_csv(source)
        assert matrix.columns.tolist() == frozen.columns.tolist() and matrix.shape == frozen.shape
        for column in frozen:
            if pd.api.types.is_numeric_dtype(frozen[column]) and not pd.api.types.is_bool_dtype(frozen[column]):
                np.testing.assert_allclose(matrix[column].to_numpy(dtype=float), frozen[column].to_numpy(dtype=float),
                                           rtol=1e-9, atol=1e-9, equal_nan=True, err_msg=column)
            else:
                assert list(matrix[column].fillna("").astype(str)) == list(frozen[column].fillna("").astype(str)), column
        if scenario == "baseline":
            baseline = matrix
        write(matrix,out/(scenario+"_matrix.csv"))
        for eco in ECOSYSTEMS:
            view=matrix.loc[matrix.ecosystem_code.eq(eco) & matrix.selection_class.isin(CLASSES)]
            assert len(view)==22
            for row in view.itertuples():
                membership.append((scenario,eco,row.entity_id,row.indicator_domain,row.selection_class))
    all_lists=pd.DataFrame(membership,columns=["scenario","ecosystem_code","entity_id","indicator_domain","selection_class"])
    write(all_lists,out/"scenario_membership.csv")
    archived=pd.read_csv(ROOT/"selection"/"scenario_changes.csv").fillna("")
    for _, row in archived.iterrows():
        def members(name):
            subset=all_lists[(all_lists.scenario==name)&(all_lists.ecosystem_code==row.ecosystem_code)]
            return set(subset.entity_id)
        a,b=members("baseline"),members(row.scenario)
        assert (len(a&b),"|".join(sorted(a-b)),"|".join(sorted(b-a)))==(row.retained_count,row.lost_ids,row.gained_ids)
        variant=pd.read_csv(out/(row.scenario+"_matrix.csv"))
        assert int((baseline.selection_class!=variant.selection_class).sum())==row.different_selection_classes_all_472
    print("Verified 472 baseline cells, full rank frequencies for 316 eligible cells, and both 472-cell sensitivity matrices.")
if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output",type=Path,default=ROOT/"replayed")
    main(ap.parse_args().output)

