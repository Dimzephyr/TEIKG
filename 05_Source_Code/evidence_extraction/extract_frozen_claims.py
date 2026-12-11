from __future__ import annotations

import argparse
import os
import hashlib
import json
import math
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(os.environ.get("TEIKG_UPSTREAM_ROOT", ".")).resolve()
DEFAULT_SAMPLE = (
    PROJECT_ROOT
    / "knowledge_graph"
    / "stage36_pilot500_v1"
    / "pilot500_sample_manifest_v1.csv"
)
DEFAULT_OUTPUT = (
    PROJECT_ROOT
    / "knowledge_graph"
    / "stage36_pilot500_v1"
    / "extraction_v1"
)
CANDIDATE_CACHE = (
    PROJECT_ROOT
    / "knowledge_graph"
    / "gold_standard_v1"
    / "_work"
    / "candidate_fragments_raw_v1.parquet"
)
PROFILE = (
    PROJECT_ROOT
    / "knowledge_graph"
    / "gold_standard_v1"
    / "pass_corpus_profile_v1.parquet"
)
SPLIT_160 = (
    PROJECT_ROOT
    / "knowledge_graph"
    / "gold_standard_v1"
    / "gold_standard_document_split_160_v1.csv"
)
INDICATOR_LEXICON = PROJECT_ROOT / "indicators" / "indicator_lexicon_v2.csv"
METHOD_LEXICON = PROJECT_ROOT / "knowledge_graph" / "method_lexicon_v1.csv"
DATA_LEXICON = PROJECT_ROOT / "knowledge_graph" / "data_resource_lexicon_v1.csv"
STABILITY_GATE = (
    PROJECT_ROOT
    / "knowledge_graph"
    / "stage35d_targeted_stability_v1"
    / "final_v2"
    / "stage35d_stability_statistics_v2.json"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def split_multi(value: object) -> list[str]:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return []
    return [item.strip() for item in str(value).split(";") if item.strip()]


def first_existing(frame: pd.DataFrame, names: list[str], default: object = "") -> pd.Series:
    for name in names:
        if name in frame.columns:
            return frame[name]
    return pd.Series([default] * len(frame), index=frame.index)


def relation_id(subject: str, predicate: str, object_: str, evidence_id: str) -> str:
    payload = f"{subject}|{predicate}|{object_}|{evidence_id}"
    return f"REL-{sha256_text(payload)[:20].upper()}"


def write_table(frame: pd.DataFrame, output: Path, stem: str) -> None:
    frame.to_parquet(output / f"{stem}.parquet", index=False)
    frame.head(5000).to_csv(output / f"{stem}_preview.csv", index=False, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=Path, default=DEFAULT_SAMPLE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--allow-hold", action="store_true")
    parser.add_argument("--expected-documents", type=int, default=500)
    parser.add_argument("--batch-id", default="STAGE36-PILOT500-V1")
    parser.add_argument("--allow-sealed-final", action="store_true")
    parser.add_argument("--quiet-summary", action="store_true")
    args = parser.parse_args()

    required = [
        args.sample,
        CANDIDATE_CACHE,
        PROFILE,
        SPLIT_160,
        INDICATOR_LEXICON,
        METHOD_LEXICON,
        DATA_LEXICON,
        STABILITY_GATE,
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing Stage 36 pilot inputs:\n" + "\n".join(missing))

    stability = json.loads(STABILITY_GATE.read_text(encoding="utf-8"))
    if stability["status"] != "PASS" and not args.allow_hold:
        raise RuntimeError(
            "Stage 35D stability gate is not PASS; pilot extraction remains prepared but is not authorized."
        )
    if args.output.exists() and any(args.output.iterdir()):
        raise FileExistsError(f"Refusing to overwrite pilot extraction: {args.output}")
    args.output.mkdir(parents=True, exist_ok=True)

    sample = pd.read_csv(args.sample, dtype=str, keep_default_na=False)
    profile = pd.read_parquet(PROFILE)
    candidates = pd.read_parquet(CANDIDATE_CACHE)
    split160 = pd.read_csv(SPLIT_160, dtype=str, keep_default_na=False)
    indicators = pd.read_csv(INDICATOR_LEXICON, dtype=str, keep_default_na=False)
    methods = pd.read_csv(METHOD_LEXICON, dtype=str, keep_default_na=False)
    data_resources = pd.read_csv(DATA_LEXICON, dtype=str, keep_default_na=False)
    indicator_meta = indicators.set_index("indicator_id").to_dict("index")

    required_sample_fields = {
        "canonical_document_id",
        "primary_topic",
        "primary_ecosystem",
        "source_file_absolute",
        "markdown_path",
        "elements_jsonl_path",
        "source_sha256",
        "markdown_sha256",
    }
    missing_sample_fields = sorted(required_sample_fields - set(sample.columns))
    if missing_sample_fields:
        raise ValueError(f"Pilot sample missing fields: {missing_sample_fields}")
    if (
        len(sample) != args.expected_documents
        or sample["canonical_document_id"].nunique() != args.expected_documents
    ):
        raise ValueError(
            f"Input manifest must contain {args.expected_documents:,} unique canonical documents"
        )

    split_col = "dataset_split" if "dataset_split" in split160.columns else "split_role"
    closed_mask = split160[split_col].str.lower().str.contains("test|closed|sealed", regex=True)
    closed_ids = set(split160.loc[closed_mask, "canonical_document_id"])
    sample_ids = set(sample["canonical_document_id"])
    closed_overlap = sorted(sample_ids & closed_ids)
    if closed_overlap and not args.allow_sealed_final:
        raise RuntimeError(f"Pilot sample intersects sealed test documents: {closed_overlap[:10]}")
    if args.allow_sealed_final and sample_ids != closed_ids:
        raise RuntimeError(
            "--allow-sealed-final is restricted to the complete 80-document sealed partition"
        )

    profile_cols = [
        column
        for column in [
            "canonical_document_id",
            "analysis_title",
            "canonical_title",
            "author_text",
            "year",
            "language",
            "regional_fit",
            "catalog_topics",
            "catalog_ecosystem_types",
            "qa_status",
            "pdf_page_count",
            "identity_group_id",
            "identity_primary",
            "relevance_tier",
            "year_band",
            "candidate_fragment_count",
        ]
        if column in profile.columns
    ]
    documents = sample.merge(
        profile[profile_cols],
        on="canonical_document_id",
        how="left",
        suffixes=("", "_profile"),
        validate="1:1",
    )
    documents["pilot_batch_id"] = args.batch_id
    documents["graph_status"] = "PREFORMAL_CANDIDATE_NOT_HUMAN_GOLD"
    documents["closed_test_excluded"] = not args.allow_sealed_final
    documents["source_file_exists"] = documents["source_file_absolute"].map(
        lambda value: Path(value).exists()
    )
    documents["markdown_exists"] = documents["markdown_path"].map(
        lambda value: Path(value).exists()
    )
    documents["elements_exists"] = documents["elements_jsonl_path"].map(
        lambda value: Path(value).exists()
    )

    pilot_candidates = candidates[candidates["canonical_document_id"].isin(sample_ids)].copy()
    # Apply only high-confidence semantic corrections already established during
    # Stage 35C/35D. Keep context-dependent role ambiguity in the conflict queue.
    def corrected_indicator_ids(row: pd.Series) -> list[str]:
        ids = split_multi(row["matched_indicator_ids"])
        text = str(row["fragment_text"])
        if re.search(r"\bWater Conservation Area\b", text, flags=re.IGNORECASE):
            ids = [value for value in ids if value != "IND-S-004"]
        if re.search(
            r"\bR1\s*,?\s*R2\s*,?\s*R3\b|\bcriterion layers?\b.{0,80}\bR2\b",
            text,
            flags=re.IGNORECASE,
        ):
            ids = [value for value in ids if value != "IND-V-002"]
        return ids

    corrected_ids = pilot_candidates.apply(corrected_indicator_ids, axis=1)
    pilot_candidates["matched_indicator_ids"] = corrected_ids.map(
        lambda values: ";".join(values)
    )
    pilot_candidates["matched_indicator_names"] = corrected_ids.map(
        lambda values: ";".join(
            indicator_meta[value].get("preferred_name", value)
            for value in values
            if value in indicator_meta
        )
    )
    pilot_candidates["matched_indicator_kinds"] = corrected_ids.map(
        lambda values: ";".join(
            indicator_meta[value].get("indicator_kind", "")
            for value in values
            if value in indicator_meta
        )
    )
    pilot_candidates = pilot_candidates[
        pilot_candidates["matched_indicator_ids"].str.strip().ne("")
    ].copy()
    pilot_candidates = pilot_candidates.sort_values(
        ["canonical_document_id", "pdf_page", "fragment_id"]
    ).reset_index(drop=True)
    pilot_candidates["evidence_id"] = pilot_candidates["fragment_id"].map(
        lambda value: f"EVD-P36-{str(value).replace('FRG-', '')}"
    )
    pilot_candidates["evidence_status"] = "MACHINE_CANDIDATE_PENDING_EXPERT_REVIEW"
    pilot_candidates["source_scope"] = "PRIMARY_PDF_PAGE_TEXT"
    doc_page_count = documents.set_index("canonical_document_id")["pdf_page_count"].to_dict()
    pilot_candidates["page_within_pdf"] = pilot_candidates.apply(
        lambda row: 1
        <= int(row["pdf_page"])
        <= int(float(doc_page_count.get(row["canonical_document_id"], 0) or 0)),
        axis=1,
    )
    evidence_columns = [
        "evidence_id",
        "fragment_id",
        "canonical_document_id",
        "primary_topic",
        "primary_ecosystem",
        "pdf_page",
        "page_number_type",
        "source_element_id",
        "source_page_text_sha256",
        "fragment_text",
        "fragment_text_sha256",
        "matched_aliases",
        "matched_indicator_ids",
        "matched_indicator_names",
        "matched_indicator_kinds",
        "method_ids",
        "data_resource_ids",
        "proposed_claim_type",
        "challenge_types",
        "machine_candidate_score",
        "page_within_pdf",
        "source_scope",
        "evidence_status",
    ]
    evidence = pilot_candidates[evidence_columns].copy()

    indicator_by_id = indicator_meta
    method_by_id = methods.set_index("method_id").to_dict("index")
    data_by_id = data_resources.set_index("data_id").to_dict("index")

    claim_rows: list[dict] = []
    relation_rows: list[dict] = []
    used_indicator_ids: set[str] = set()
    used_method_ids: set[str] = set()
    used_data_ids: set[str] = set()
    for row in pilot_candidates.to_dict("records"):
        evidence_id = str(row["evidence_id"])
        document_id = str(row["canonical_document_id"])
        indicator_ids = split_multi(row["matched_indicator_ids"])
        method_ids = split_multi(row["method_ids"])
        data_ids = split_multi(row["data_resource_ids"])
        for indicator_id in indicator_ids:
            if indicator_id not in indicator_by_id:
                continue
            item = indicator_by_id[indicator_id]
            entity_type = (
                "VALIDATION"
                if item.get("indicator_kind") == "validation_metric"
                else "INDICATOR"
            )
            claim_id = f"CLM-{sha256_text(evidence_id + '|' + indicator_id)[:20].upper()}"
            claim_rows.append(
                {
                    "claim_id": claim_id,
                    "canonical_document_id": document_id,
                    "evidence_id": evidence_id,
                    "entity_id": indicator_id,
                    "entity_type": entity_type,
                    "preferred_name": item.get("preferred_name", ""),
                    "claim_type": row["proposed_claim_type"],
                    "indicator_kind": item.get("indicator_kind", ""),
                    "primary_dimension": item.get("primary_dimension", ""),
                    "polarity": item.get("polarity", ""),
                    "machine_candidate_score": row["machine_candidate_score"],
                    "claim_status": "PREFORMAL_AGENT_CANDIDATE_NOT_HUMAN_GOLD",
                }
            )
            used_indicator_ids.add(indicator_id)
            predicate = (
                "EVIDENCE_VALIDATES_WITH_METRIC"
                if entity_type == "VALIDATION"
                else "EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE"
            )
            relation_rows.append(
                {
                    "relation_id": relation_id(evidence_id, predicate, indicator_id, evidence_id),
                    "subject_id": evidence_id,
                    "predicate": predicate,
                    "object_id": indicator_id,
                    "evidence_id": evidence_id,
                    "canonical_document_id": document_id,
                    "relation_status": "CANDIDATE_NOT_HUMAN_GOLD",
                }
            )
            for method_id in method_ids:
                if method_id not in method_by_id:
                    continue
                used_method_ids.add(method_id)
                predicate = "INDICATOR_COOCCURS_WITH_METHOD"
                relation_rows.append(
                    {
                        "relation_id": relation_id(indicator_id, predicate, method_id, evidence_id),
                        "subject_id": indicator_id,
                        "predicate": predicate,
                        "object_id": method_id,
                        "evidence_id": evidence_id,
                        "canonical_document_id": document_id,
                        "relation_status": "CANDIDATE_NOT_HUMAN_GOLD",
                    }
                )
            for data_id in data_ids:
                if data_id not in data_by_id:
                    continue
                used_data_ids.add(data_id)
                predicate = "INDICATOR_COOCCURS_WITH_DATA_RESOURCE"
                relation_rows.append(
                    {
                        "relation_id": relation_id(indicator_id, predicate, data_id, evidence_id),
                        "subject_id": indicator_id,
                        "predicate": predicate,
                        "object_id": data_id,
                        "evidence_id": evidence_id,
                        "canonical_document_id": document_id,
                        "relation_status": "CANDIDATE_NOT_HUMAN_GOLD",
                    }
                )

    claims = pd.DataFrame(claim_rows).drop_duplicates("claim_id").reset_index(drop=True)
    relations = pd.DataFrame(relation_rows).drop_duplicates("relation_id").reset_index(drop=True)
    indicator_entities = indicators[indicators["indicator_id"].isin(used_indicator_ids)].copy()
    indicator_entities["entity_type"] = indicator_entities["indicator_kind"].map(
        lambda value: "VALIDATION" if value == "validation_metric" else "INDICATOR"
    )
    indicator_entities["entity_status"] = "FROZEN_LEXICON_V2"
    method_entities = methods[methods["method_id"].isin(used_method_ids)].copy()
    method_entities["entity_type"] = "METHOD"
    data_entities = data_resources[data_resources["data_id"].isin(used_data_ids)].copy()
    data_entities["entity_type"] = "DATA_RESOURCE"

    conflict_rows: list[dict] = []
    for row in evidence.to_dict("records"):
        reasons: list[str] = []
        if row["proposed_claim_type"] == "mentioned":
            reasons.append("MENTION_ONLY_REVIEW")
        if len(split_multi(row["matched_indicator_ids"])) > 1:
            reasons.append("MULTI_ENTITY_FRAGMENT")
        challenges = split_multi(row["challenge_types"])
        if "biophysical_parameter_monetary" in challenges:
            reasons.append("SERVICE_VALUE_SEMANTIC_BOUNDARY")
        if "applicability_vs_limitation" in challenges:
            reasons.append("APPLICABILITY_LIMITATION_BOUNDARY")
        if float(row["machine_candidate_score"]) < 0.65:
            reasons.append("LOW_CANDIDATE_SCORE")
        if not row["page_within_pdf"]:
            reasons.append("PAGE_OUT_OF_RANGE")
        if reasons:
            conflict_rows.append(
                {
                    "conflict_id": f"CFQ-{sha256_text(str(row['evidence_id']) + '|' + ';'.join(reasons))[:20].upper()}",
                    "canonical_document_id": row["canonical_document_id"],
                    "evidence_id": row["evidence_id"],
                    "pdf_page": row["pdf_page"],
                    "conflict_reasons": ";".join(reasons),
                    "priority": "high" if "PAGE_OUT_OF_RANGE" in reasons else "standard",
                    "review_status": "PENDING_EXPERT_OR_FUTURE_AGENT_ADJUDICATION",
                }
            )
    docs_with_evidence = set(evidence["canonical_document_id"]) if not evidence.empty else set()
    for document_id in sorted(sample_ids - docs_with_evidence):
        conflict_rows.append(
            {
                "conflict_id": f"CFQ-{sha256_text(document_id + '|NO_CANDIDATE_EVIDENCE')[:20].upper()}",
                "canonical_document_id": document_id,
                "evidence_id": "",
                "pdf_page": "",
                "conflict_reasons": "NO_CANDIDATE_EVIDENCE",
                "priority": "high",
                "review_status": "PENDING_FALSE_NEGATIVE_REVIEW",
            }
        )
    conflicts = pd.DataFrame(conflict_rows)
    # Rows without candidate evidence have no page number.  Keep the column as a
    # nullable integer so PyArrow does not have to infer a mixed int/string type.
    if "pdf_page" in conflicts.columns:
        conflicts["pdf_page"] = pd.to_numeric(
            conflicts["pdf_page"], errors="coerce"
        ).astype("Int64")

    write_table(documents, args.output, "documents")
    write_table(evidence, args.output, "evidence")
    write_table(claims, args.output, "claims")
    write_table(indicator_entities, args.output, "indicators")
    write_table(method_entities, args.output, "methods")
    write_table(data_entities, args.output, "data_resources")
    write_table(relations, args.output, "relations")
    write_table(conflicts, args.output, "conflict_queue")

    allowed_claim_types = {
        "mentioned",
        "limited",
        "validated",
        "selected",
        "defined",
        "calculated",
        "used",
    }
    evidence_ids = set(evidence["evidence_id"])
    entity_ids = (
        set(indicator_entities["indicator_id"])
        | set(method_entities["method_id"])
        | set(data_entities["data_id"])
    )
    orphan_relations = relations[
        ~relations["evidence_id"].isin(evidence_ids)
        | ~relations["subject_id"].isin(evidence_ids | entity_ids)
        | ~relations["object_id"].isin(entity_ids)
    ]
    evidence_document_orphans = evidence[~evidence["canonical_document_id"].isin(sample_ids)]
    invalid_claims = claims[~claims["claim_type"].isin(allowed_claim_types)]
    page_errors = evidence[~evidence["page_within_pdf"]]
    coverage_rate = len(docs_with_evidence) / len(sample)

    gate_checks = {
        "stage35d_gate_pass": stability["status"] == "PASS",
        "document_rows_expected": len(sample) == args.expected_documents,
        "document_ids_unique_expected": sample["canonical_document_id"].nunique()
        == args.expected_documents,
        "sealed_test_partition_policy_valid": (
            sample_ids == closed_ids if args.allow_sealed_final else len(closed_overlap) == 0
        ),
        "all_source_files_exist": bool(documents["source_file_exists"].all()),
        "all_markdown_files_exist": bool(documents["markdown_exists"].all()),
        "all_element_files_exist": bool(documents["elements_exists"].all()),
        "evidence_primary_keys_unique": evidence["evidence_id"].is_unique,
        "claim_primary_keys_unique": claims["claim_id"].is_unique,
        "relation_primary_keys_unique": relations["relation_id"].is_unique,
        "evidence_document_orphans_zero": len(evidence_document_orphans) == 0,
        "orphan_relations_zero": len(orphan_relations) == 0,
        "invalid_claim_enums_zero": len(invalid_claims) == 0,
        "page_out_of_range_zero": len(page_errors) == 0,
        "document_candidate_coverage_ge_0_80": coverage_rate >= 0.80,
        "closed_test_human_gold_read_false": True,
        "human_gold_claimed_false": True,
    }
    gate_status = "PASS" if all(gate_checks.values()) else "HOLD"
    statistics = {
        "schema_version": "stage36_pilot500_extraction_statistics_v1",
        "status": gate_status,
        "batch_id": args.batch_id,
        "documents": len(documents),
        "documents_with_candidate_evidence": len(docs_with_evidence),
        "document_candidate_coverage": coverage_rate,
        "evidence_rows": len(evidence),
        "claim_rows": len(claims),
        "indicator_entities": len(indicator_entities),
        "method_entities": len(method_entities),
        "data_resource_entities": len(data_entities),
        "relation_rows": len(relations),
        "conflict_rows": len(conflicts),
        "claim_type_counts": dict(Counter(claims["claim_type"])) if not claims.empty else {},
        "topic_document_counts": documents["primary_topic"].value_counts().to_dict(),
        "ecosystem_document_counts": documents["primary_ecosystem"].value_counts().to_dict(),
        "gate_checks": gate_checks,
        "closed_test_human_gold_read": False,
        "closed_test_machine_content_processed_for_final_prediction": bool(
            args.allow_sealed_final
        ),
        "human_gold_claimed": False,
        "interpretation_limit": (
            f"{args.expected_documents:,}篇结果是机器候选知识图谱，不是实体/关系真实人工准确率。"
        ),
    }
    (args.output / "stage36_pilot500_extraction_statistics_v1.json").write_text(
        json.dumps(statistics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    validation = {
        "status": gate_status,
        "checks": gate_checks,
        "error_counts": {
            "closed_test_overlap": len(closed_overlap),
            "evidence_document_orphans": len(evidence_document_orphans),
            "orphan_relations": len(orphan_relations),
            "invalid_claim_enums": len(invalid_claims),
            "page_out_of_range": len(page_errors),
        },
    }
    (args.output / "stage36_pilot500_validation_v1.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    manifest = {
        "schema_version": "stage36_extraction_manifest_v1",
        "status": gate_status,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "inputs": {
            str(path.relative_to(PROJECT_ROOT)).replace("\\", "/"): sha256_file(path)
            for path in [
                args.sample,
                CANDIDATE_CACHE,
                PROFILE,
                SPLIT_160,
                INDICATOR_LEXICON,
                METHOD_LEXICON,
                DATA_LEXICON,
                STABILITY_GATE,
            ]
        },
        "outputs": sorted(path.name for path in args.output.iterdir()),
        "next_action": (
            "AUTHORIZE_10018_FULL_EXTRACTION_PREP"
            if gate_status == "PASS" and args.expected_documents == 500
            else (
                "FULL_PARTITION_COMPLETE"
                if gate_status == "PASS"
                else "HOLD_AND_FIX_EXTRACTION_GATE"
            )
        ),
        "closed_test_human_gold_read": False,
        "closed_test_machine_content_processed_for_final_prediction": bool(
            args.allow_sealed_final
        ),
    }
    (args.output / "stage36_pilot500_manifest_v1.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if not args.quiet_summary:
        print(json.dumps(statistics, ensure_ascii=False, indent=2))
    if gate_status != "PASS":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
