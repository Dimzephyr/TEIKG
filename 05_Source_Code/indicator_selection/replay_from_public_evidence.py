"""Optional upstream replay using the V13 public adaptation of the historical scoring procedure."""
import argparse
from pathlib import Path

import pandas as pd

from public_scoring import build_matrix, select_indicators

ROOT=Path(__file__).resolve().parents[2]
SCENARIOS=("baseline","remove_audited_false_positives","validated_as_used")


def load_for_scenario(root,scenario):
    evidence=root/"02_Literature_and_Evidence_Data"
    docs=pd.read_csv(evidence/"paper_metadata.csv",usecols=["id","year","primary_ecosystem","regional_fit"])
    claims=pd.read_csv(evidence/"claim_records.csv",usecols=["id","document_id","evidence_id","indicator_id","claim_type","entity_type"])
    if not docs["id"].is_unique or not claims["id"].is_unique:
        raise ValueError("Public paper and claim identifiers must be unique.")
    if scenario=="remove_audited_false_positives":
        audit=pd.read_csv(evidence/"audit_results.csv",usecols=["claim_id","adjudicated_verdict"])
        remove=audit.loc[audit.adjudicated_verdict.eq("False_Positive"),"claim_id"]
        if len(remove)!=32 or not remove.isin(claims.id).all():
            raise ValueError("The archived audit requires 32 known false-positive claims.")
        claims=claims.loc[~claims.id.isin(remove)].copy()
    elif scenario=="validated_as_used":
        mask=claims.entity_type.eq("INDICATOR") & claims.claim_type.eq("validated")
        if mask.sum()!=5487:
            raise ValueError("The archived stress test requires 5,487 evaluation-indicator claims.")
        claims.loc[mask,"claim_type"]="used"
    return docs,claims.rename(columns={"indicator_id":"entity_id","document_id":"canonical_document_id"})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=ROOT)
    parser.add_argument("--scenario",choices=SCENARIOS,default="baseline")
    parser.add_argument("--output",type=Path,required=True,help="New CSV outside the release directory.")
    args=parser.parse_args()
    output=args.output.resolve()
    if output.exists() or output.is_relative_to(args.root.resolve()):
        parser.error("Choose a new output file outside the release.")
    docs,claims=load_for_scenario(args.root,args.scenario)
    data=args.root/"03_Indicator_Selection"
    scored=select_indicators(build_matrix(docs,claims,data/"scoring_inputs"))
    scored=scored.sort_values(["class_code","indicator_domain","entity_id"],kind="stable").reset_index(drop=True)
    source=data/"applicability_matrix.csv" if args.scenario=="baseline" else data/"scenario_matrices"/(args.scenario+"_matrix.csv")
    expected=pd.read_csv(source)
    if scored.columns.tolist() != expected.columns.tolist() or scored.shape != expected.shape:
        raise ValueError("Replayed matrix structure differs from the archived matrix.")
    for column in expected:
        observed, target = scored[column], expected[column]
        if pd.api.types.is_numeric_dtype(target) and not pd.api.types.is_bool_dtype(target):
            pd.testing.assert_series_equal(observed.astype(float), target.astype(float), check_exact=False, rtol=1e-10, atol=1e-10)
        else:
            pd.testing.assert_series_equal(observed.fillna("").astype(str), target.fillna("").astype(str))
    output.parent.mkdir(parents=True,exist_ok=True)
    scored.to_csv(output,index=False,encoding="utf-8-sig")
    print(f"{args.scenario}: {len(scored)} rows agree with the archived matrix.")


if __name__=="__main__":
    main()

