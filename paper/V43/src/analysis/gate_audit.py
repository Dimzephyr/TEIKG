"""V19 supporting checks for scope, selection and regional indicators.

Place this script in the extracted supplement's analysis directory and run
python analysis/gate_audit.py --archive PATH_TO_TEIKG_V1_0_0 --out OUTPUT_FOLDER
The default input tables are the archived analysis/outputs. Use --tables for
a fresh replay. No source CSV or document is modified.
"""
from argparse import ArgumentParser
from pathlib import Path
from itertools import combinations
import re

import numpy as np
import pandas as pd

FOCAL = ["Grassland", "Cropland", "River"]
ACTIONS = ["used", "calculated", "validated", "selected", "defined"]
HINTS = r"field|monitoring|survey|hydrological|soil data|air quality|statistics"
KEY = ["ecosystem", "indicator_id"]


def verify(condition, message):
    if not condition:
        raise ValueError(message)


def csv(path):
    return pd.read_csv(path, keep_default_na=False)


def lines(df, name, out):
    df.to_csv(out / ("v19_" + name + ".csv"), index=False, lineterminator="\n")


def counts(data, out):
    config = data / "replay_inputs" / "config"
    lex = csv(config / "indicator_lexicon.csv").set_index("indicator_id")
    mappings = {k: set(csv(config / (k + "_mapping.csv")).indicator_id)
                for k in ("health", "service")}
    mapped = mappings["health"] | mappings["service"]
    mat = csv(data / "selection" / "baseline_matrix.csv").rename(columns={"entity_id": "indicator_id"})
    mat["ecosystem"] = mat.ecosystem_code.str.title()
    mat = mat.set_index(KEY).sort_index()
    verify(mat.index.is_unique and len(mat) == 472, "Candidate matrix shape")
    verify(mat["stage_d_2025_computable"].eq(mat.index.get_level_values(1).isin(mapped)).all(),
           "Initial mapping flag must equal membership in the two ID lists")
    verify(mat.data_resource_hints.eq(mat.index.get_level_values(1).map(lex.data_resource_hints)).all(),
           "Hints must come from the indicator lexicon")
    verify(HINTS in (data / "code" / "stage37.py").read_text(encoding="utf-8-sig"),
           "Different validation cue vocabulary")
    docs = csv(data / "replay_inputs" / "documents.csv")
    claims = csv(data / "replay_inputs" / "claims.csv")
    core = claims[claims.claim_type.isin(ACTIONS) & claims.entity_type.eq("INDICATOR")
                  & claims.indicator_id.isin(mat.index.get_level_values(1))]
    core = core.merge(docs, left_on="document_id", right_on="id", validate="many_to_one")
    core["ecosystem"] = core.primary_ecosystem.str.title()
    verify(len(core) == int(claims.loc[claims.entity_type.eq("INDICATOR") &
           claims.indicator_id.isin(mat.index.get_level_values(1)), "claim_type"].isin(ACTIONS).sum()),
           "Unmatched publication")
    count_vars = {
        "core": core,
        "validated": core[core.claim_type.eq("validated")],
        "recent": core[pd.to_numeric(core.year, errors="coerce").between(2020, 2025)],
        "arid": core[core.regional_fit.eq("similar_arid_region")]}
    source_names = ["core", "validated", "recent_2020_2025_core", "similar_arid_core"]
    for (short, records), col in zip(count_vars.items(), source_names):
        ns = records.groupby(KEY).document_id.nunique().reindex(mat.index, fill_value=0)
        verify(ns.eq(mat[col + "_document_count"]).all(), "Distinct papers: " + short)
        anchors = ns.groupby(level=0).transform(lambda s: max(1.0, s.quantile(.9)))
        verify(np.allclose(anchors, mat[short + "_p90"], atol=1e-9, rtol=0), "Anchor: " + short)
    scoped = pd.Series([row.ecosystem_code in tags or "all" in tags
                        for row in mat.itertuples()
                        for tags in [[s.strip().lower().replace("farmland", "cropland")
                                      for s in lex.at[row.Index[1], "ecosystem_scope"].split(";")]]],
                       index=mat.index)
    verify(scoped.eq(mat.scope_gate_pass).all(), "Vocabulary scope")
    mat["claims"] = core.groupby(KEY).size().reindex(mat.index, fill_value=0)
    groups = list(mat.groupby(level=0))
    groups += [("Three focal", mat.loc[FOCAL]), ("All eight", mat)]
    totals = []
    for eco, g in groups:
        s, p = g.scope_gate_pass, g.core_document_count.gt(0)
        e = g.all_mandatory_gates_pass
        one = dict(ecosystem=eco, combinations=len(g), positive_count=int(p.sum()),
                   within_scope=int(s.sum()), scope_and_positive=int((s & p).sum()),
                   eligible=int(e.sum()), eligible_without_papers=int((e & ~p).sum()),
                   core_claims_before_scope=int(g.claims.sum()), core_claims_in_scope=int(g.loc[s, "claims"].sum()),
                   paper_indicator_links_before_scope=int(g.core_document_count.sum()),
                   paper_indicator_links_in_scope=int(g.loc[s, "core_document_count"].sum()))
        if len(g) == 59:
            for v in count_vars:
                one[v + "_p90_before_scope"] = round(float(g[v + "_p90"].iloc[0]), 6)
        totals.append(one)
    lines(pd.DataFrame(totals), "scope_counts", out)
    return mat, mappings


def regional(data, release, out):
    folder = release / "04_Ningxia_Regional_Data"
    def read(name):
        return pd.read_csv(folder / (name + ".csv"), float_precision="round_trip").set_index("grid_id", verify_integrity=True)
    grid = read("ningxia_1km_grid")
    cells = read("ningxia_ecosystem_classes").loc[grid.index]
    values = read("indicator_values_2025").loc[grid.index]
    keep = grid.analysis_area_ha.ge(25)
    verify(keep.sum() == 52375 and len(grid) == 53140, "Grid dimensions")
    eligible = values.loc[keep]
    meta = csv(data / "regional" / "measurability.csv").set_index("indicator_id")
    dictionary = csv(data / "regional" / "indicator_dictionary.csv").set_index("indicator_id")
    dominant = cells.ecosystem_code.replace({"farmland": "cropland"})
    for ind, r in meta.iterrows():
        scope = dictionary.at[ind, "ecosystem_scope"].lower().replace("farmland","cropland").split(";")
        use = keep if "all" in scope else keep & dominant.isin(scope)
        x = values.loc[use,ind]
        y = x[np.isfinite(x)]
        status = (len(y) >= .95 * len(x)) and y.nunique() >= 2
        verify(status == (r.measurement_status == "measurable"), ind + " availability")
        verify((len(x), len(y)) == (r.eligible_grid_count, r.finite_grid_count), ind + " coverage")
    ids = meta.index[meta.measurement_status.eq("measurable")]
    pairs = [(a, b) for a, b in combinations(sorted(ids), 2)
             if np.array_equal(eligible[a].to_numpy(), eligible[b].to_numpy(), equal_nan=True)]
    verify(pairs == [("IND-H-008","IND-S-009"),("IND-H-033","IND-H-035")], "Exact value pairs")
    matches = []
    for a, b in pairs:
        n = int((np.isfinite(eligible[a]) & np.isfinite(eligible[b])).sum())
        verify(n == len(eligible), "Missing members of a duplicate pair")
        af, bf = meta.at[a,"analysis_field"], meta.at[b,"analysis_field"]
        matches.append(dict(first_id=a,second_id=b,first_field=af,second_field=bf,
                            same_field=af == bf,finite_cells=n,exactly_equal_cells=int(eligible[a].eq(eligible[b]).sum())))
    lines(pd.DataFrame(matches), "equal_values", out)
    frac = cells.class_5_fraction
    river = dominant.eq("river") & keep
    hectares = grid.analysis_area_ha * frac
    full = float(hectares[keep].sum())
    rs = []
    for k, mask in [("dominant", river),("river_half", river & frac.ge(.5))]:
        sal = values.loc[mask, "IND-H-041"]
        area = float(hectares[mask].sum())
        rs.append(dict(scope=k, cells=len(sal), classified_river_ha=area,
                       total_eligible_river_ha=full, percent_of_eligible_river_ha=100*area/full,
                       finite_cells=int(np.isfinite(sal).sum()), zero_cells=int(sal.eq(0).sum()),
                       finite_nonzero_cells=int((np.isfinite(sal)&sal.ne(0)).sum())))
    lines(pd.DataFrame(rs), "river_area", out)
    return meta, dict((b,a) for a,b in pairs)

def underlying_signals(lists, meta, equivalents, out):
    allrows = lists.merge(meta[["analysis_field","measurement_status"]], left_on="indicator_id",
                          right_index=True, validate="many_to_one")
    totals = []
    for method, block in allrows.groupby("method"):
        for label in FOCAL + ["Pooled"]:
            t = block if label == "Pooled" else block[block.ecosystem == label]
            n = len(t)
            verify(n == (66 if label == "Pooled" else 22), "Selection denominator")
            x = t[t.measurement_status == "measurable"].copy()
            x["equivalence_class"] = x.indicator_id.replace(equivalents)
            verify(x.analysis_field.ne("").all(), "Missing field")
            # The ecosystem remains in both keys, including the pooled row.
            totals.append(dict(method=method,ecosystem=label,all_selected_slots=n,
                        measurable_slots=len(x),
                        distinct_ecosystem_fields=len(x.drop_duplicates(["ecosystem","analysis_field"])),
                        distinct_ecosystem_value_vectors=len(x.drop_duplicates(["ecosystem","equivalence_class"]))))
    lines(pd.DataFrame(totals), "distinct_signals", out)


def replacements(lists, mat, meta, out):
    substitutions = []
    ceilings = []
    for eco in FOCAL:
        a, b = [lists[(lists.ecosystem==eco)&(lists.method==m)].set_index("indicator_id")
                for m in ("M0","M1")]
        lost, gained = a.index.difference(b.index), b.index.difference(a.index)
        verify(set(lost)==set(a.index[~a.all_mandatory_gates_pass]), "Additional changes in M1")
        def observed(index):
            return int(meta.loc[index,"measurement_status"].eq("measurable").sum())
        for ind in lost:
            # Each affected ecosystem-domain pair has just one exit and one entry.
            domain = a.at[ind, "domain"]
            entries = [z for z in gained if b.at[z,"domain"] == domain]
            verify(len(entries)==1, "Ambiguous pairing")
            new = entries[0]
            old_gates = mat.loc[(eco,ind)]
            reasons = [g for g in ["scope","literature","data","temporal","spatial","validation"]
                       if not old_gates[g+"_gate_pass"]]
            substitutions.append(dict(ecosystem=eco,domain=domain,exit_id=ind,
                exit_name=a.at[ind,"indicator_name_en"],failed_criteria="|".join(reasons),
                exit_measurable=observed([ind]),entry_id=new,entry_name=b.at[new,"indicator_name_en"],
                entry_measurable=observed([new]),net_change=observed([new])-observed([ind])))
        ceilings.append(dict(ecosystem=eco,M0_measurable=observed(a.index),removed=len(lost),
            removed_measurable=observed(lost),retained_slots=len(a)-len(lost),
            retained_measurable=observed(a.index.intersection(b.index)),
            conditional_ceiling_if_all_replacements_measurable=observed(a.index)-observed(lost)+len(gained),
            actual_new_measurable=observed(gained),M1_measurable=observed(b.index)))
    lines(pd.DataFrame(substitutions), "gate_replacements", out)
    bounds=pd.DataFrame(ceilings).set_index("ecosystem")
    bounds.loc["Pooled"] = bounds.sum(axis=0)
    verify(bounds.loc["Pooled"].tolist()==[38,4,3,62,35,39,2,37],"M0 M1 count balance")
    lines(bounds.reset_index(), "gate_balance", out)


def four_candidates(tables, mat, mapping, meta, out):
    r = csv(tables / "sel_route_four_candidates.csv").set_index(KEY + ["route"])
    allrows = []
    for eco, i in [("Grassland","IND-H-003"), ("Grassland","IND-H-002"),
                   ("River","IND-H-042"), ("River","IND-H-034")]:
        s0, lit, feas, s2 = [r.loc[(eco,i,route)] for route in ["L0_V0","L2_V0","L0_V2","L2_V2"]]
        t = mat.loc[(eco,i)]
        raw = t.data_resource_hints
        match = re.findall(HINTS, raw.lower())
        a = int(t.data_availability_score_0_2)
        sources = [k + "_mapping.csv" for k in mapping if i in mapping[k]]
        def score(row):
            v = row.validated_document_count
            if sources or (v >= 3 and a == 2) or (v >= 1 and match):
                return 2
            return int(row.core_document_count >= 1)
        verify(score(s0) == s0.validation_feasibility_score_0_2 and
               score(s2) == s2.validation_feasibility_score_0_2, "Feasibility score")
        verify(t.validated_document_count == s0.validated_document_count and s2.validated_document_count==0,
               "Paper counts")
        detail = dict(ecosystem=eco,indicator_id=i,initial_mapping=bool(sources),
                      mapping_file="|".join(sources) or "none",data_availability=a,
                      hint_source="replay_inputs/config/indicator_lexicon.csv",
                      data_resource_hints=raw,matched_validation_hint="|".join(match) or "none",
                      S0_validation_papers=int(s0.validated_document_count),
                      S2_validation_papers=int(s2.validated_document_count),
                      S0_feasibility=score(s0),S2_feasibility=score(s2),
                      S0_literature=s0.literature_support_score_0_2,S2_literature=s2.literature_support_score_0_2,
                      analysis_field=meta.at[i,"analysis_field"],final_2025_status=meta.at[i,"measurement_status"],
                      finite_cells=int(meta.at[i,"finite_grid_count"]),scope_cells=int(meta.at[i,"eligible_grid_count"]))
        for tag,z in zip(["S0","literature_only","feasibility_only","S2"],[s0,lit,feas,s2]):
            detail[tag+"_merit"] = z.selection_merit_0_100
            detail[tag+"_addition_rank"] = int(z.addition_pool_rank)
        allrows.append(detail)
    lines(pd.DataFrame(allrows), "four_candidates", out)


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("--archive", required=True, type=Path, help="Root of TEIKG v1.0.0")
    p.add_argument("--data", default=Path(__file__).resolve().parents[1], type=Path,
                   help="Extracted supplementary data directory")
    p.add_argument("--tables", type=Path, help="Directory with sel_lists.csv and sel_route_four_candidates.csv")
    p.add_argument("--out", default=Path("gate_audit_output"), type=Path)
    args=p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    tables=args.tables or args.data / "analysis" / "outputs"
    mat,mapping=counts(args.data,args.out)
    meta,equivalents=regional(args.data,args.archive,args.out)
    lists=csv(tables / "sel_lists.csv")
    verify(not lists.duplicated(["method"] + KEY).any(), "Duplicate membership")
    replacements(lists,mat,meta,args.out)
    four_candidates(tables,mat,mapping,meta,args.out)
    underlying_signals(lists,meta,equivalents,args.out)
    print("Verified V19 scope, mapping, replacements, grid equivalence, and river area.")


if __name__=="__main__":
    main()

