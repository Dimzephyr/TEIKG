"""Verify paper-level counts and audit linkage from the public evidence metadata."""
import argparse
import csv
import json
from collections import Counter,defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
LABELS=("mentioned","used","calculated","validated","selected","defined","limited")
CORE={"used","calculated","selected","validated","defined"}
FIT={"direct_ningxia":"direct_ningxia_core_document_count","similar_arid_region":"similar_arid_core_document_count","general_transfer":"general_transfer_core_document_count"}


def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        yield from csv.DictReader(stream)


def check(root):
    data=root/"02_Literature_and_Evidence_Data"
    matrix=list(rows(root/"03_Indicator_Selection"/"applicability_matrix.csv"))
    ids={r["entity_id"] for r in matrix}
    docs={r["id"]:r for r in rows(data/"paper_metadata.csv")}
    audits={r["claim_id"]:r for r in rows(data/"audit_results.csv")}
    assert len(ids)==59 and len(docs)==9938 and len(audits)==100
    pool=defaultdict(lambda:defaultdict(set))
    verified=set()
    validated=0
    total=0
    for claim in rows(data/"claim_records.csv"):
        total+=1
        paper_id,indicator,label=claim["document_id"],claim["indicator_id"],claim["claim_type"]
        assert paper_id in docs and label in LABELS
        if claim["id"] in audits:
            record=audits[claim["id"]]
            assert (record["document_id"],record["evidence_id"],record["indicator_id"])==(paper_id,claim["evidence_id"],indicator)
            if "machine_claim_type" in record:
                assert record["machine_claim_type"]==label
            verified.add(claim["id"])
        if claim["entity_type"]!="INDICATOR" or indicator not in ids:
            continue
        doc=docs[paper_id]
        eco=doc["primary_ecosystem"]
        counts=pool[eco,indicator]
        counts["all_document_count"].add(paper_id)
        counts["evidence_count"].add(claim["evidence_id"])
        counts[label+"_document_count"].add(paper_id)
        if label=="validated":validated+=1
        if label not in CORE:continue
        counts["core_document_count"].add(paper_id)
        fit=doc["regional_fit"]
        if fit in FIT:counts[FIT[fit]].add(paper_id)
        year=doc["year"].strip()
        if year and 2020 <= float(year) <= 2025:
            counts["recent_2020_2025_core_document_count"].add(paper_id)
    columns=("all_document_count","core_document_count","evidence_count",*[x+"_document_count" for x in LABELS],*FIT.values(),"recent_2020_2025_core_document_count")
    for row in matrix:
        key=(row["ecosystem_code"],row["entity_id"])
        for col in columns:
            observed=len(pool[key][col])
            assert observed==int(row[col]), (key,col,observed,row[col])
    assert total==228621 and validated==5487
    assert verified==set(audits) and len({r["document_id"] for r in audits.values()})==100
    outcomes=Counter(r["adjudicated_verdict"] for r in audits.values())
    assert outcomes=={"Exact_Valid":50,"Substantive_WrongType":18,"False_Positive":32}
    return dict(documents=len(docs),entity_claims=total,scored_cells=len(matrix),count_columns_checked=len(columns),machine_validation_indicator_claims=validated,audited_source_links=len(verified),audit_counts=dict(outcomes))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=ROOT)
    print(json.dumps(check(parser.parse_args().root),indent=2))

