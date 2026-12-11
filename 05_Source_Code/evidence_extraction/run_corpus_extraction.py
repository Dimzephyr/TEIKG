from __future__ import annotations

import argparse
import os
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(os.environ.get("TEIKG_UPSTREAM_ROOT", ".")).resolve()
PREP = PROJECT_ROOT / "knowledge_graph" / "stage36_full10018_v1" / "preparation_v1"
PREP_VALIDATION = PREP / "stage36_full10018_preparation_validation_v1.json"
FROZEN_CONTRACT = PREP / "stage36_full10018_frozen_contract_v1.json"
OPEN_MANIFEST = PREP / "full10018_open9938_manifest_v1.csv"
SEALED_MANIFEST = PREP / "full10018_sealed80_manifest_v1.csv"
ENGINE = Path(__file__).with_name("extract_frozen_claims.py")
OUTPUT = PROJECT_ROOT / "knowledge_graph" / "stage36_full10018_v1"
OPEN_OUTPUT = OUTPUT / "open_corpus_v1"
SEALED_OUTPUT = OUTPUT / "sealed_closed_test_predictions_v1"
FINAL_VALIDATION = OUTPUT / "stage36_full10018_validation_v1.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_engine(
    manifest: Path,
    output: Path,
    expected: int,
    batch_id: str,
    sealed: bool,
) -> None:
    command = [
        sys.executable,
        str(ENGINE),
        "--sample",
        str(manifest),
        "--output",
        str(output),
        "--expected-documents",
        str(expected),
        "--batch-id",
        batch_id,
        "--quiet-summary",
    ]
    if sealed:
        command.append("--allow-sealed-final")
    completed = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )
    log_name = "sealed_engine_run_v1.log" if sealed else "open_engine_run_v1.log"
    log_text = (
        f"exit_code={completed.returncode}\n"
        f"stdout_length={len(completed.stdout)}\n"
        f"stderr:\n{completed.stderr}\n"
    )
    (OUTPUT / log_name).write_text(log_text, encoding="utf-8")
    if completed.returncode != 0:
        raise RuntimeError(
            f"Extraction engine failed for {batch_id}; see {OUTPUT / log_name}"
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm-one-pass", action="store_true")
    args = parser.parse_args()
    if not args.confirm_one_pass:
        raise RuntimeError("Explicit --confirm-one-pass is required")
    required = [
        PREP_VALIDATION,
        FROZEN_CONTRACT,
        OPEN_MANIFEST,
        SEALED_MANIFEST,
        ENGINE,
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing frozen full-run inputs:\n" + "\n".join(missing))
    if FINAL_VALIDATION.exists() or OPEN_OUTPUT.exists() or SEALED_OUTPUT.exists():
        raise FileExistsError(
            "Refusing to repeat or overwrite the one-pass full extraction"
        )
    prep_validation = json.loads(PREP_VALIDATION.read_text(encoding="utf-8"))
    contract = json.loads(FROZEN_CONTRACT.read_text(encoding="utf-8"))
    if prep_validation.get("status") != "PASS":
        raise RuntimeError("Full preparation validation is not PASS")
    if contract.get("status") != "FROZEN_READY_FOR_ONE_PASS_FULL_EXTRACTION":
        raise RuntimeError("Full extraction contract is not frozen")

    frozen_mismatches = []
    for relative, expected_hash in contract["frozen_inputs"].items():
        path = PROJECT_ROOT / relative
        observed = sha256_file(path)
        if observed != expected_hash:
            frozen_mismatches.append(
                {"path": relative, "expected": expected_hash, "observed": observed}
            )
    if frozen_mismatches:
        raise RuntimeError(
            "Frozen inputs changed:\n"
            + json.dumps(frozen_mismatches, ensure_ascii=False, indent=2)
        )

    OUTPUT.mkdir(parents=True, exist_ok=True)
    engine_hash_before = sha256_file(ENGINE)
    run_engine(
        OPEN_MANIFEST,
        OPEN_OUTPUT,
        9938,
        "STAGE36-FULL10018-OPEN9938-V1",
        sealed=False,
    )
    open_validation = json.loads(
        (OPEN_OUTPUT / "stage36_pilot500_validation_v1.json").read_text(
            encoding="utf-8"
        )
    )
    if open_validation.get("status") != "PASS":
        raise RuntimeError("Open 9,938 extraction did not pass; sealed inference not started")
    if sha256_file(ENGINE) != engine_hash_before:
        raise RuntimeError("Extraction engine changed after open run; sealed inference blocked")

    run_engine(
        SEALED_MANIFEST,
        SEALED_OUTPUT,
        80,
        "STAGE36-FULL10018-SEALED80-V1",
        sealed=True,
    )
    sealed_validation = json.loads(
        (SEALED_OUTPUT / "stage36_pilot500_validation_v1.json").read_text(
            encoding="utf-8"
        )
    )
    if sealed_validation.get("status") != "PASS":
        raise RuntimeError("Sealed 80 prediction partition failed structural validation")
    if sha256_file(ENGINE) != engine_hash_before:
        raise RuntimeError("Extraction engine changed during the one-pass run")

    open_documents = pd.read_parquet(OPEN_OUTPUT / "documents.parquet", columns=["canonical_document_id"])
    sealed_documents = pd.read_parquet(
        SEALED_OUTPUT / "documents.parquet", columns=["canonical_document_id"]
    )
    open_ids = set(open_documents["canonical_document_id"])
    sealed_ids = set(sealed_documents["canonical_document_id"])
    manifest_ids = set(
        pd.concat(
            [
                pd.read_csv(OPEN_MANIFEST, usecols=["canonical_document_id"]),
                pd.read_csv(SEALED_MANIFEST, usecols=["canonical_document_id"]),
            ],
            ignore_index=True,
        )["canonical_document_id"]
    )
    checks = {
        "frozen_inputs_unchanged": True,
        "open_extraction_pass": open_validation.get("status") == "PASS",
        "sealed_structural_validation_pass": sealed_validation.get("status") == "PASS",
        "open_documents_9938": len(open_ids) == 9938,
        "sealed_documents_80": len(sealed_ids) == 80,
        "partition_overlap_zero": len(open_ids & sealed_ids) == 0,
        "partition_union_10018": len(open_ids | sealed_ids) == 10018,
        "partition_union_matches_frozen_manifest": open_ids | sealed_ids == manifest_ids,
        "engine_hash_unchanged": sha256_file(ENGINE) == engine_hash_before,
        "closed_test_human_gold_read_false": True,
        "sealed_prediction_semantics_not_inspected": True,
        "human_gold_claimed_false": True,
    }
    validation = {
        "schema_version": "stage36_full10018_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "freeze_id_sha256": contract["freeze_id_sha256"],
        "engine_sha256": engine_hash_before,
        "checks": checks,
        "counts": {
            "open_documents": len(open_ids),
            "sealed_documents": len(sealed_ids),
            "total_documents": len(open_ids | sealed_ids),
        },
        "sealed_partition_policy": (
            "Machine predictions generated once with frozen rules. Only structural ID/count "
            "checks were read; semantic rows and previews remain sealed."
        ),
    }
    FINAL_VALIDATION.write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (SEALED_OUTPUT / "DO_NOT_INSPECT_UNTIL_GOLD_UNLOCK.md").write_text(
        "# 封闭测试预测分区\n\n"
        "该目录由冻结规则一次性生成。当前只允许核对文件存在、行数、ID与结构校验；"
        "在真实专家封闭测试金标解锁前，不查看语义内容、不调参、不合并到开放分区。\n",
        encoding="utf-8",
    )
    print(json.dumps(validation, ensure_ascii=False, indent=2))
    if validation["status"] != "PASS":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
