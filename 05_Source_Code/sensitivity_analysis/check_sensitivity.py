"""Check archived rank histograms, weights, and membership under three evidence scenarios."""
import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "indicator_selection"))
from reconstruct_lists import DATA, FOCAL, CLASSES, classify, groups, read_rows

COLUMNS = ("literature_support_score_0_2", "regional_transfer_score_0_2", "data_availability_score_0_2",
           "temporal_continuity_score_0_2", "spatial_scale_match_score_0_2", "validation_feasibility_score_0_2")
WINDOWS = {"health":14, "service_physical":5, "service_monetary":2}


def close(a,b):
    return math.isclose(float(a), float(b), abs_tol=1e-10, rel_tol=1e-10)


def check(data):
    weights = read_rows(data / "weight_draws.csv")
    assert len(weights)==5000 and [int(r["draw_index_0_based"]) for r in weights]==list(range(5000))
    assert all(all(float(row[c]) > 0 for c in COLUMNS) and close(sum(float(row[c]) for c in COLUMNS),1) for row in weights)
    baseline = read_rows(data / "applicability_matrix.csv")
    eligible = {(r["ecosystem_code"],r["indicator_domain"],r["entity_id"]):r for r in baseline if r["all_mandatory_gates_pass"]=="True"}
    ranks = read_rows(data / "rank_distribution.csv")
    hist = groups(ranks,["ecosystem_code","indicator_domain","entity_id"])
    assert set(hist)==set(eligible) and len(eligible)==316
    assert all(int(r["total_draws"])==5000 and int(r["draw_count"])>=0 for r in ranks)
    for key,values in hist.items():
        size=len(values)
        assert sorted(int(r["rank"]) for r in values)==list(range(1,size+1))
        counts={int(r["rank"]):int(r["draw_count"]) for r in values}
        assert sum(counts.values())==5000
        mean=sum(rank*count for rank,count in counts.items())/5000
        sd=math.sqrt(sum(count*(rank-mean)**2 for rank,count in counts.items())/5000)
        p=sum(count for rank,count in counts.items() if rank<=WINDOWS[key[1]])/5000
        assert close(mean,eligible[key]["perturbed_rank_mean"]) and close(sd,eligible[key]["perturbed_rank_sd"])
        assert close(p,eligible[key]["top_set_selection_probability"])
    for k,v in groups(ranks,["ecosystem_code","indicator_domain","rank"]).items():
        assert sum(int(r["draw_count"]) for r in v)==5000
    frozen = read_rows(data / "membership_sensitivity.csv")
    status = {}
    saved_members = groups(read_rows(data/"scenario_membership.csv"),["scenario","ecosystem_code"])
    classified0 = classify(baseline)
    for scene in ("baseline","remove_audited_false_positives","validated_as_used"):
        scores=baseline if scene=="baseline" else read_rows(data/"scenario_matrices"/(scene+"_matrix.csv"))
        reconstructed=classify(scores)
        assert len(scores)==472 and set(reconstructed)==set(classified0)
        for r in scores:
            assert reconstructed[r["ecosystem_code"],r["entity_id"]]==r["selection_class"]
        changed_cells=sum(classified0[k]!=v for k,v in reconstructed.items())
        for eco in FOCAL:
            a={i for (e,i),s in classified0.items() if e==eco and s in CLASSES}
            b={i for (e,i),s in reconstructed.items() if e==eco and s in CLASSES}
            assert b=={r["entity_id"] for r in saved_members[scene,eco]}
            ref=next(r for r in frozen if (r["scenario"],r["ecosystem_code"])==(scene,eco))
            assert len(a)==len(b)==int(ref["selected_count"])==22
            assert len(a&b)==int(ref["retained_count"])
            assert "|".join(sorted(a-b))==ref["lost_ids"] and "|".join(sorted(b-a))==ref["gained_ids"]
            assert changed_cells==int(ref["different_selection_classes_all_472"])
            assert int(ref["affected_claims"])=={"baseline":0,"remove_audited_false_positives":32,"validated_as_used":5487}[scene]
        status[scene]=changed_cells
    return {"archived_weight_vectors":len(weights), "eligible_cells_checked":len(hist), "histogram_rows":len(ranks),
            "rank_count_per_cell":5000, "scenarios_checked":3,"matching_focal_memberships":sum(len(v) for v in saved_members.values()),"changed_classes_all_472":status}


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data",type=Path,default=DATA)
    print(json.dumps(check(ap.parse_args().data),indent=2))

