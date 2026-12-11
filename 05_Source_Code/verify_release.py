"""Validate the files, record links and manuscript summaries in a TEIKG release."""
import argparse
import collections
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / "05_Source_Code"
LIT = ROOT / "02_Literature_and_Evidence_Data"
GRAPH = ROOT / "01_Knowledge_Graph"

def rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)

def require(condition, label):
    if not condition:
        raise ValueError(label)

def check_manifest():
    lines = (ROOT / "PUBLIC_RELEASE_CHECKSUMS.sha256").read_text(encoding="utf8").splitlines()
    listed = set()
    for line in lines:
        digest, name = line.split("  ", 1)
        target = (ROOT / name).resolve()
        require(ROOT.resolve() in target.parents and name not in listed, name)
        with target.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        require(actual == digest, f"Checksum mismatch: {name}")
        listed.add(name)
    return len(listed)

def check_links():
    documents = {r["id"]: int(r["total_pages"]) for r in rows(LIT / "paper_metadata.csv")}
    fragments = {r["id"]: (r["document_id"],int(r["pdf_page"])) for r in rows(LIT / "evidence_records.csv")}
    require(len(documents) == 9938 and len(fragments) == 191302, "Corpus dimensions")
    for paper,page in fragments.values():
        require(paper in documents and 1 <= page <= documents[paper], "Page outside its own paper")
    vocabulary = {r["indicator_id"] for r in rows(LIT / "indicator_vocabulary.csv")}
    validation = {r["indicator_id"] for r in rows(LIT / "validation_vocabulary.csv")}
    require(len(vocabulary) == 59 and len(validation) == 4 and vocabulary.isdisjoint(validation), "Vocabulary")
    claims = {}
    actions = {r["claim_type"] for r in rows(LIT / "action_label_dictionary.csv")}
    require(len(actions) == 7, "Action dictionary")
    for r in rows(LIT / "claim_records.csv"):
        identifier = r["id"]
        paper = r["document_id"]
        evidence = r["evidence_id"]
        indicator = r["indicator_id"]
        require(identifier not in claims and evidence in fragments and fragments[evidence][0] == paper, "Claim lineage")
        require(indicator in vocabulary or indicator in validation, "Claim target")
        require(r["claim_type"] in actions, "Machine action")
        claims[identifier] = (paper, evidence, indicator, r["claim_type"])
    require(len(claims) == 228621, "Claim count")
    audit = list(rows(LIT / "audit_results.csv"))
    require(len(audit) == 100 == len({r["document_id"] for r in audit}), "Audit sample")
    for r in audit:
        data = r["document_id"], r["evidence_id"], r["indicator_id"], r["machine_claim_type"]
        require(data == claims[r["claim_id"]], "Audit link or machine label")
        require(int(r["pdf_page"]) == fragments[r["evidence_id"]][1], "Audit page")
    verdict = collections.Counter(r["adjudicated_verdict"] for r in audit)
    require(verdict["Exact_Valid"] == 50 and verdict["Substantive_WrongType"] == 18 and sum(verdict.values()) == 100,"Audit outcomes")
    v = [r for r in audit if r["machine_claim_type"] == "validated"]
    require(len(v) == 16 and sum(r["adjudicated_verdict"] == "Substantive_WrongType" for r in v) == 12 and all(r["adjudicated_verdict"] != "Exact_Valid" for r in v), "Validation subset")
    for r in rows(ROOT / "06_Reproduction_Documentation/examples/source_to_selection.csv"):
        require((r["document_id"],r["evidence_id"],r["indicator_id"],r["claim_type"]) == claims[r["claim_id"]], "Worked example linkage")
        require(fragments[r["evidence_id"]][1] == int(r["page"]), "Worked example page")
    edges = set()
    for path in sorted(GRAPH.glob("relationships_*.csv")):
        for r in rows(path):
            if r["record_layer"] == "relations" or r.get("evidence_id"):
                if r["id"].startswith("rel_"):
                    require(r["id"] not in edges, "Duplicate candidate relation")
                    edges.add(r["id"])
    require(len(edges) == 276277, "Candidate relation IDs")
    ids = {"document":set(documents),"evidence":set(fragments),"claim":set(claims),"relation":edges}
    patterns = {"document":r"CDOC-\d{5}","evidence":r"EVD-P36-[A-F0-9]{16}","claim":r"CLM-[A-F0-9]{20}","relation":r"REL-[A-F0-9]{20}"}
    observed=collections.Counter()
    current=None
    seen=set()
    for r in rows(LIT / "source_record_locators.csv.gz"):
        kind=r["record_type"]; key=r["archival_record_id"]
        if kind!=current:
            require(kind not in observed,"Mixed locator partition")
            seen.clear()
            current=kind
        require(key not in seen and re.fullmatch(patterns[kind],key),"Invalid archival locator")
        seen.add(key)
        ids[kind].remove(r["public_id"])
        observed[kind]+=1
    require(not any(ids.values()),"Unresolved archival keys")
    return {"papers":len(documents),"evidence_fragments":len(fragments),"claims":len(claims),
            "archival_locators":dict(observed),"audit_verdicts":dict(verdict)}

def run(script,args=()):
    env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", MPLBACKEND="Agg")
    result=subprocess.run([sys.executable,"-B",str(CODE/script),*map(str,args)],env=env,check=True,
                          capture_output=True,text=True,encoding="utf8")
    return result.stdout.strip()

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--analyses",action="store_true",help="Recheck frozen scores, labels, and regional diagnostics.")
    cli.add_argument("--figures",action="store_true",help="Render figures 2–7 into the output directory.")
    cli.add_argument("--output",type=Path,help="New or existing directory outside the immutable release.")
    args=cli.parse_args()
    if args.figures and not args.output:
        cli.error("--figures needs --output")
    if args.output:
        dest=args.output.resolve()
        require(dest!=ROOT.resolve() and ROOT.resolve() not in dest.parents,"Choose an output outside the release.")
        dest.mkdir(exist_ok=True,parents=True)
    result={"verified_sha256_files":check_manifest(),"record_links":check_links()}
    if args.analyses:
        analyses=("indicator_selection/reconstruct_lists.py","indicator_selection/verify_paper_support.py",
                  "sensitivity_analysis/check_sensitivity.py","regional_assessment/verify_measurability.py",
                  "spatial_statistics/verify_spatial.py","temporal_analysis/verify_temporal.py")
        result["analyses"]={script:json.loads(run(script)) for script in analyses}
    if args.figures:
        run("visualization/figures_02_03.py",["--output-dir",dest/"figures"])
        run("visualization/figures_04_07.py",["--output",dest/"figures"])
        result["figures"]=[p.name for p in sorted((dest/"figures").glob("Figure_*.png"))]
    text=json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:(dest/"release_verification.json").write_text(text+"\n",encoding="utf8")
    print(text)

if __name__=="__main__":
    main()

