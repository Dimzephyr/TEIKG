"""Reproduce the targeted source-page selection for the two health-indicator exchanges.

python target_cases.py ARCHIVE [--output-dir OUTPUTS] [--observations CSV]

Only the original public CSV tables are needed to reconstruct the sampling order
and score components. The separate observation CSV records an analyst's reading
of the cited original pages. It is descriptive and is never fed into selection.

Select up to three machine validation claims per focal pair, from distinct
publications outside the original audit. Within a pair, prefer a publication
with only one validation claim for that indicator, then evidence shared by more
indicators, then the lower archived claim ID. Rotate over the four focal pairs.
Page numbers are one-based PDF positions. A map-to-map comparison is recorded
separately from a ground reference or held-out observations of the same target.
"""
import argparse
from collections import Counter
from math import isclose, log1p
from pathlib import Path

import pandas as pd


PAIRS = [
    ("grassland", "IND-H-003", "NDVI"),
    ("grassland", "IND-H-002", "Fractional vegetation cover"),
    ("river", "IND-H-042", "Ecological flow compliance"),
    ("river", "IND-H-034", "Impervious surface proportion"),
]
CORE = frozenset(["calculated", "defined", "selected", "used", "validated"])
SLOTS = 3
HERE = Path(__file__).resolve().parent


def sat(n, p90):
    return min(1, log1p(n) / log1p(max(1, p90)))


def terms(row):
    """Four published additive terms in the literature score on its 0–2 scale."""
    return {
        "support_term": sat(row.core_document_count, row.core_p90),
        "validation_term": 0.5 * sat(row.validated_document_count, row.validated_p90),
        "recent_term": 0.3 * sat(row.recent_2020_2025_core_document_count, row.recent_p90),
        "diversity_term": 0.2 * row.core_claim_type_diversity / len(CORE),
    }


def require(condition, message):
    if not condition:
        raise ValueError(message)


def get_sources(archive):
    lit = archive / "02_Literature_and_Evidence_Data"
    sel = archive / "03_Indicator_Selection"
    def read(path):
        return pd.read_csv(path, encoding="utf-8-sig", dtype={"id": str}, keep_default_na=False)
    claims = read(lit / "claim_records.csv")
    docs = read(lit / "paper_metadata.csv").set_index("id", verify_integrity=True)
    evidence = read(lit / "evidence_records.csv").set_index("id", verify_integrity=True)
    audit = read(lit / "audit_results.csv")
    base = read(sel / "applicability_matrix.csv").set_index(["ecosystem_code", "entity_id"], verify_integrity=True)
    stress = read(sel / "scenario_matrices" / "validated_as_used_matrix.csv").set_index(
        ["ecosystem_code", "entity_id"], verify_integrity=True)
    claims = claims.loc[claims.entity_type.eq("INDICATOR")].copy()
    require(claims.id.is_unique, "Duplicate public evaluation-indicator claim.")
    claims["primary_ecosystem"] = claims.document_id.map(docs.primary_ecosystem)
    require(claims.primary_ecosystem.notna().all(), "Unresolved publication.")
    return claims, docs, evidence, frozenset(audit.document_id), base, stress


def select_cases(archive):
    claims, docs, evidence, audit_docs, base, stress = get_sources(archive)
    fragment_width = claims.groupby("evidence_id").indicator_id.nunique()
    ranked, pair_info, tables = {}, [], {}
    for eco, indicator, name in PAIRS:
        key = eco, indicator
        b, z = base.loc[key], stress.loc[key]
        sub = claims.loc[claims.primary_ecosystem.eq(eco) & claims.indicator_id.eq(indicator)]
        core = sub[sub.claim_type.isin(CORE)]
        val = core[core.claim_type.eq("validated")]
        counts = core.groupby("claim_type").document_id.nunique().to_dict()
        require(core.document_id.nunique() == b.core_document_count, f"Core-paper count differs for {key}")
        require(val.document_id.nunique() == b.validated_document_count, f"Validation-paper count differs for {key}")
        require(len(counts) == b.core_claim_type_diversity, f"Action count differs for {key}")
        tb, tz = terms(b), terms(z)
        for row, scores in [(b, tb), (z, tz)]:
            require(isclose(sum(scores.values()), row.literature_support_score_0_2, abs_tol=0.0000006),
                    f"Published literature score not reproduced for {key}")
        allowed = val[~val.document_id.isin(audit_docs)].copy()
        allowed["validations_in_paper"] = allowed.document_id.map(val.document_id.value_counts())
        allowed["single_validation_in_paper"] = allowed.validations_in_paper.eq(1)
        allowed["indicators_in_fragment"] = allowed.evidence_id.map(fragment_width)
        # A lone validation fragment can change the document's action count. Multiple
        # indicator matches make it useful to check which target the action concerns.
        ranked[key] = (allowed.sort_values(["single_validation_in_paper","indicators_in_fragment","id"],
                                           ascending=[False, False, True])
                               .drop_duplicates("document_id").to_dict("records"))
        tables[key] = (b, core.groupby("document_id").claim_type.agg(list).to_dict(), Counter(core.claim_type))
        pair_info.append({
            "ecosystem":eco, "indicator_id":indicator, "indicator":name,
            "core_papers":int(b.core_document_count), "machine_validation_claims":len(val),
            "machine_validation_papers":int(b.validated_document_count),
            "validation_papers_after_audit_exclusion":allowed.document_id.nunique(),
            "core_action_types":int(b.core_claim_type_diversity),
            "baseline_validation_p90":b.validated_p90, "baseline_validation_score_term":tb["validation_term"],
            "baseline_diversity_score_term":tb["diversity_term"], "baseline_literature_score":b.literature_support_score_0_2,
            "stress_validation_score_term":tz["validation_term"], "stress_diversity_score_term":tz["diversity_term"],
            "stress_core_action_types":int(z.core_claim_type_diversity), "stress_literature_score":z.literature_support_score_0_2,
            "baseline_membership":b.selection_class,"validation_to_use_membership":z.selection_class,
        })

    chosen, seen = [], set()
    # Rotate over the two published swap pairs. The ranking is fixed before page review.
    for slot in range(1, SLOTS+1):
        for eco, indicator, name in PAIRS:
            key = eco, indicator
            candidates = ranked[key]
            available = next(((i, v) for i,v in enumerate(candidates,1) if v["document_id"] not in seen),None)
            if available is None:
                continue
            priority, claim = available
            doc_id, ev_id = claim["document_id"], claim["evidence_id"]
            seen.add(doc_id)
            doc, ev = docs.loc[doc_id], evidence.loc[ev_id]
            require(ev.document_id == doc_id and ev.claim_type == "validated", "Broken evidence locator.")
            b, by_paper, claim_counts = tables[key]
            paper = by_paper[doc_id].copy()
            paper.remove("validated")
            last = claim["validations_in_paper"] == 1
            score_before = 0.5*sat(b.validated_document_count,b.validated_p90)
            score_after = 0.5*sat(b.validated_document_count-int(last),b.validated_p90)
            after = int(b.core_claim_type_diversity) - int(claim_counts["validated"] == 1) + int("used" not in claim_counts)
            chosen.append({
                "ecosystem":eco, "indicator_id":indicator,"indicator":name,"slot_within_indicator":slot,
                "priority_within_indicator":priority, "claim_id":claim["id"],"evidence_id":ev_id,"document_id":doc_id,
                "pdf_page":int(ev.pdf_page), "source_doi":doc.doi,"public_title":doc.title, "machine_label":"validated",
                "distinct_indicators_in_passage":int(claim["indicators_in_fragment"]),
                "same_paper_validation_claims":int(claim["validations_in_paper"]),
                "other_core_claims_same_paper_indicator":len(paper),
                "other_core_actions_same_paper_indicator":"|".join(sorted(set(paper))),
                "single_deletion_change_in_supporting_papers":-int(not paper),
                "single_relabel_change_in_supporting_papers":0,
                "single_relabel_change_in_validation_papers":-int(last),
                "single_relabel_change_in_validation_term_fixed_p90":score_after-score_before,
                "single_relabel_change_in_diversity_term":round(0.2*(after-b.core_claim_type_diversity)/len(CORE),9),
            })
    selected=pd.DataFrame(chosen)
    require(not selected.document_id.duplicated().any() and not set(selected.document_id)&audit_docs,
            "Public audit/duplicate document entered the targeted check.")
    counts=selected.groupby(["ecosystem","indicator_id"]).size().to_dict()
    for row in pair_info:
        row["targeted_pages"] = counts.get((row["ecosystem"],row["indicator_id"]),0)
    return selected, pd.DataFrame(pair_info)


def join_observations(archive, selected, notes):
    keys = ["claim_id", "evidence_id", "document_id", "pdf_page"]
    require(len(notes) == len(selected) and set(notes.claim_id) == set(selected.claim_id),
            "Case notes do not match priority selection.")
    reviewed = selected.merge(notes, on=keys, how="inner", validate="one_to_one")
    require(len(reviewed) == len(selected), "Case page, publication, or evidence locator mismatch.")
    lit = archive / "02_Literature_and_Evidence_Data"
    claims = pd.read_csv(lit / "claim_records.csv", usecols=["id", "document_id", "indicator_id",
                         "claim_type", "evidence_id"], keep_default_na=False).set_index("id")
    evidence = pd.read_csv(lit / "evidence_records.csv", usecols=["id", "pdf_page"]).set_index("id")
    for row in reviewed.itertuples():
        if row.other_core_claims_same_paper_indicator == 0:
            require(row.companion_claim_id == "" and row.companion_pdf_page == "",
                    "Unexpected companion for a claim without same-publication support.")
            continue
        require(row.companion_claim_id != row.claim_id and row.companion_claim_id in claims.index,
                "Missing companion claim.")
        companion = claims.loc[row.companion_claim_id]
        require(companion.document_id == row.document_id and companion.indicator_id == row.indicator_id
                and companion.claim_type in CORE, "Companion refers to a different study, indicator, or action.")
        require(int(evidence.loc[companion.evidence_id, "pdf_page"]) == int(row.companion_pdf_page),
                "Incorrect companion page.")
    return reviewed


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--output-dir","--out",type=Path,default=HERE/"outputs")
    parser.add_argument("--observations",type=Path,default=HERE/"inputs"/"case_page_observations.csv")
    parser.add_argument("--select-only",action="store_true",help="Rebuild the priority list without the analyst observations.")
    args=parser.parse_args()
    selected,summary=select_cases(args.archive)
    result={"case_priority_sample":selected,"case_pair_support":summary}
    if not args.select_only:
        notes=pd.read_csv(args.observations,encoding="utf-8-sig",keep_default_na=False)
        result["case_page_reviews"] = join_observations(args.archive, selected, notes)
    args.output_dir.mkdir(parents=True,exist_ok=True)
    for name,table in result.items():
        table.to_csv(args.output_dir/f"{name}.csv",index=False,encoding="utf-8-sig",float_format="%.9f")
    print(f"{len(selected)} targeted pages from {len(summary)} indicator–ecosystem pairs; archived audit papers excluded.")


if __name__=="__main__":
    main()

