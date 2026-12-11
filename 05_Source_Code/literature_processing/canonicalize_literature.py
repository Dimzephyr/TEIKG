from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def read_rows(path: Path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_rows(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--screening", type=Path, required=True)
    parser.add_argument("--batch01", type=Path, required=True)
    parser.add_argument("--year-repair", type=Path, required=True)
    parser.add_argument("--year-corrections", type=Path, required=True)
    parser.add_argument("--literature-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    outputs = [
        "documents_canonical.csv",
        "document_aliases.csv",
        "duplicate_review.csv",
        "literature_screening_canonical.csv",
        "fulltext_batch_01_canonical.csv",
        "canonicalization_summary.json",
    ]
    existing = [args.output_dir / name for name in outputs if (args.output_dir / name).exists()]
    if existing:
        raise FileExistsError(f"不覆盖已有规范化版本：{existing}")

    manifest = read_rows(args.manifest)
    screening = read_rows(args.screening)
    batch01 = read_rows(args.batch01)
    repairs = {
        row["document_id"]: row
        for row in read_rows(args.year_repair)
        if row["review_status"] == "auto_resolved" and row["suggested_year"]
    }
    for row in read_rows(args.year_corrections):
        if row["review_status"] == "manual_resolved" and row["suggested_year"]:
            repairs[row["document_id"]] = row
    screening_paths = {row["relative_path"] for row in screening}
    batch_titles = {row["normalized_title"] for row in batch01}

    groups: dict[str, list[dict]] = defaultdict(list)
    for row in manifest:
        item = dict(row)
        repair = repairs.get(item["document_id"])
        item["resolved_year"] = item["year"] or (
            repair["suggested_year"] if repair else ""
        )
        item["year_resolution_method"] = (
            "filename" if item["year"] else (
                repair["method"] if repair else "pending_manual_review"
            )
        )
        groups[item["normalized_title"]].append(item)

    canonical_rows = []
    alias_rows = []
    duplicate_rows = []
    canonical_by_title = {}
    for index, normalized in enumerate(sorted(groups), start=1):
        rows = groups[normalized]
        rows_sorted = sorted(
            rows,
            key=lambda row: (
                -int(row["file_size_bytes"]),
                0 if row["resolved_year"] else 1,
                row["relative_path"],
            ),
        )
        chosen = rows_sorted[0]
        canonical_id = f"CDOC-{index:05d}"
        canonical_by_title[normalized] = canonical_id
        years = sorted({row["resolved_year"] for row in rows if row["resolved_year"]})
        authors = sorted({row["author_text"] for row in rows if row["author_text"]})
        topics = sorted({row["topic"] for row in rows})
        ecosystems = sorted({row["ecosystem_type"] for row in rows})
        sizes = {row["file_size_bytes"] for row in rows}
        canonical_rows.append(
            {
                "canonical_document_id": canonical_id,
                "canonical_title": max((row["title"] for row in rows), key=len),
                "normalized_title": normalized,
                "author_text": chosen["author_text"],
                "year": chosen["resolved_year"],
                "year_values": ";".join(years),
                "canonical_relative_path": chosen["relative_path"],
                "canonical_file_size_bytes": chosen["file_size_bytes"],
                "alias_count": len(rows),
                "catalog_topics": ";".join(topics),
                "catalog_ecosystem_types": ";".join(ecosystems),
                "source_document_ids": ";".join(row["document_id"] for row in rows),
                "relevance_score_max": max(int(row["relevance_score"]) for row in rows),
                "screening_selected": int(
                    any(row["relative_path"] in screening_paths for row in rows)
                ),
                "year_conflict": int(len(years) > 1),
                "author_conflict": int(len(authors) > 1),
                "canonical_status": "active",
            }
        )
        for row in rows:
            alias_rows.append(
                {
                    "document_id": row["document_id"],
                    "canonical_document_id": canonical_id,
                    "is_canonical_file": int(
                        row["relative_path"] == chosen["relative_path"]
                    ),
                    "relative_path": row["relative_path"],
                    "topic": row["topic"],
                    "ecosystem_type": row["ecosystem_type"],
                    "original_year": row["year"],
                    "resolved_year": row["resolved_year"],
                    "year_resolution_method": row["year_resolution_method"],
                    "file_size_bytes": row["file_size_bytes"],
                    "alias_reason": (
                        "canonical_file" if row is chosen else "same_normalized_title"
                    ),
                }
            )
        if len(rows) > 1:
            conflict = len(years) > 1 or len(authors) > 1
            duplicate_rows.append(
                {
                    "canonical_document_id": canonical_id,
                    "canonical_title": canonical_rows[-1]["canonical_title"],
                    "duplicate_count": len(rows),
                    "same_size_all": int(len(sizes) == 1),
                    "year_values": ";".join(years),
                    "year_conflict": int(len(years) > 1),
                    "author_conflict": int(len(authors) > 1),
                    "catalog_topics": ";".join(topics),
                    "catalog_ecosystem_types": ";".join(ecosystems),
                    "all_relative_paths": " | ".join(
                        row["relative_path"] for row in rows
                    ),
                    "review_status": (
                        "review_required" if conflict else "auto_merged"
                    ),
                    "review_note": "",
                }
            )

    canonical_lookup = {
        row["canonical_document_id"]: row for row in canonical_rows
    }
    screening_canonical = [
        {
            **row,
            "screening_status": "auto_included_pending_content_review",
            "screening_note": "",
        }
        for row in canonical_rows
        if row["screening_selected"]
    ]
    screening_canonical.sort(
        key=lambda row: (
            -int(row["relevance_score_max"]),
            row["canonical_document_id"],
        )
    )
    batch_canonical = [
        {
            **canonical_lookup[canonical_by_title[normalized]],
            "batch_id": "batch_01",
            "extraction_status": "pending",
            "review_note": "",
        }
        for normalized in sorted(batch_titles)
    ]

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_rows(
        args.output_dir / "documents_canonical.csv",
        canonical_rows,
        list(canonical_rows[0].keys()),
    )
    write_rows(
        args.output_dir / "document_aliases.csv",
        alias_rows,
        list(alias_rows[0].keys()),
    )
    write_rows(
        args.output_dir / "duplicate_review.csv",
        duplicate_rows,
        list(duplicate_rows[0].keys()),
    )
    write_rows(
        args.output_dir / "literature_screening_canonical.csv",
        screening_canonical,
        list(screening_canonical[0].keys()),
    )
    write_rows(
        args.output_dir / "fulltext_batch_01_canonical.csv",
        batch_canonical,
        list(batch_canonical[0].keys()),
    )
    summary = {
        "source_file_records": len(manifest),
        "canonical_documents": len(canonical_rows),
        "duplicate_alias_records": len(manifest) - len(canonical_rows),
        "duplicate_groups": len(duplicate_rows),
        "duplicate_groups_review_required": sum(
            row["review_status"] == "review_required"
            for row in duplicate_rows
        ),
        "screening_file_records": len(screening),
        "screening_canonical_documents": len(screening_canonical),
        "batch_01_source_records": len(batch01),
        "batch_01_canonical_documents": len(batch_canonical),
        "year_repairs_applied": len(repairs),
        "canonical_missing_year": sum(not row["year"] for row in canonical_rows),
        "ecosystem_counts_screening": dict(
            Counter(
                ecosystem
                for row in screening_canonical
                for ecosystem in row["catalog_ecosystem_types"].split(";")
            )
        ),
    }
    (args.output_dir / "canonicalization_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
