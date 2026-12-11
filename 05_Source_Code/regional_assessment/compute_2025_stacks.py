from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Iterable


def configure_gdal_paths() -> None:
    env_root = Path(sys.executable).resolve().parent
    for gdal_path, proj_path in [
        (env_root / "Library" / "share" / "gdal", env_root / "Library" / "share" / "proj"),
        (env_root / "share" / "gdal", env_root / "share" / "proj"),
    ]:
        if gdal_path.exists():
            os.environ.setdefault("GDAL_DATA", str(gdal_path))
        if proj_path.exists():
            os.environ.setdefault("PROJ_LIB", str(proj_path))


configure_gdal_paths()

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import BoundaryNorm, ListedColormap
from rasterio.enums import Resampling
from rasterio.transform import from_origin


VERSION = "stage_d_full_region_2025_v1"
NODATA_FLOAT = -9999.0
NODATA_GRADE = 0
GRID_SIZE_M = 1000
PRE_FORMAL_RELEASE_STAGE_CN = "全区预正式版"
PRE_FORMAL_RELEASE_STATUS_CN = "待专家参数替换"
APPROVED_RELEASE_STAGE_CN = "全区正式评分版"
APPROVED_RELEASE_STATUS_CN = "专家参数已替换"
RERUN_SCOPE_CN = "仅重跑评分，不重算遥感和格网"
CLASS_CODES = list(range(1, 9))
GRADE_LABELS = {1: "I 优", 2: "II 良", 3: "III 中", 4: "IV 较差", 5: "V 差"}
ESV_FIELD_NAMES = {
    "供给服务": "esv_supply_cny_year",
    "调节服务": "esv_regulation_cny_year",
    "支撑服务": "esv_support_cny_year",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run full-region 2025 ecosystem health, service capacity and ESV scoring."
    )
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument(
        "--indicator-csv",
        type=Path,
        default=Path("gee/2025_full_region/local_exports_v1/nx_full_indicators_1km_2025_candidate_v3_complete_v2.csv"),
    )
    parser.add_argument(
        "--grid-gpkg", type=Path, default=Path("spatial/grid_1km_nx_v2.gpkg")
    )
    parser.add_argument(
        "--admin-gpkg", type=Path, default=Path("spatial/admin_boundaries_v2.gpkg")
    )
    parser.add_argument(
        "--zones-gpkg", type=Path, default=Path("spatial/operational_zones_v1.gpkg")
    )
    parser.add_argument(
        "--health-mapping",
        type=Path,
        default=Path("config/stage_d/health_indicator_mapping_v1.csv"),
    )
    parser.add_argument(
        "--service-mapping",
        type=Path,
        default=Path("config/stage_d/service_indicator_mapping_v1.csv"),
    )
    parser.add_argument(
        "--grade-thresholds",
        type=Path,
        default=Path("config/stage_d/grade_thresholds_v1.csv"),
    )
    parser.add_argument(
        "--health-weights",
        type=Path,
        default=Path("expert_review/2025_simulation/validation/consensus_health_weights_v1.csv"),
    )
    parser.add_argument(
        "--service-weights",
        type=Path,
        default=Path("expert_review/2025_simulation/validation/consensus_service_weights_v1.csv"),
    )
    parser.add_argument(
        "--esv-coefficients",
        type=Path,
        default=Path("expert_review/2025_simulation/validation/consensus_esv_coefficients_v1.csv"),
    )
    parser.add_argument(
        "--output-root", type=Path, default=Path("outputs/stage_d_full_region_2025_v1")
    )
    parser.add_argument(
        "--allow-proxy-parameters",
        action="store_true",
        help="Required when any weight or ESV parameter is marked as simulated/proxy.",
    )
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def resolve(root: Path, path: Path) -> Path:
    return path if path.is_absolute() else root / path


def source_path_for_record(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve()).replace("\\", "/")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def require_files(paths: Iterable[Path]) -> None:
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing required inputs:\n" + "\n".join(missing))


def prepare_output_root(path: Path, overwrite: bool) -> None:
    if path.exists() and any(path.iterdir()):
        if not overwrite:
            raise FileExistsError(
                f"Output directory is not empty: {path}. Use a new version or --overwrite."
            )
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)
    for child in ["content1", "content2", "content3", "figures", "parameters_used"]:
        (path / child).mkdir(parents=True, exist_ok=True)


def load_parameter_table(path: Path, required_columns: set[str], label: str) -> pd.DataFrame:
    table = pd.read_csv(path)
    missing = sorted(required_columns - set(table.columns))
    if missing:
        raise ValueError(f"{label} missing columns: {missing}")
    return table


def detect_parameter_status(*tables: pd.DataFrame) -> tuple[str, list[str]]:
    statuses: set[str] = set()
    for table in tables:
        if "status" in table.columns:
            statuses.update(table["status"].dropna().astype(str).str.strip())
    proxy = any(
        token in status.upper()
        for status in statuses
        for token in [
            "SIMULATED",
            "PROXY",
            "PROVISIONAL",
            "SCENARIO",
            "AWAITING",
            "UNAPPROVED",
        ]
    )
    if proxy:
        return "AGENT_SIMULATED_PROXY_ONLY", sorted(statuses)
    return "REAL_OR_APPROVED_PARAMETERS", sorted(statuses)


def validate_weight_table(
    mapping: pd.DataFrame, weights: pd.DataFrame, dimension_column: str, label: str
) -> pd.DataFrame:
    mapping_ids = set(mapping["indicator_id"].astype(str))
    weight_ids = set(weights["indicator_id"].astype(str))
    if mapping_ids != weight_ids:
        raise ValueError(
            f"{label} indicator mismatch: mapping_only={sorted(mapping_ids-weight_ids)}, "
            f"weights_only={sorted(weight_ids-mapping_ids)}"
        )
    merged = mapping.merge(
        weights[["indicator_id", "global_weight", "status"]],
        on="indicator_id",
        how="left",
        validate="one_to_one",
    )
    merged["global_weight"] = pd.to_numeric(merged["global_weight"], errors="raise")
    if not math.isclose(float(merged["global_weight"].sum()), 1.0, abs_tol=2e-6):
        raise ValueError(f"{label} global weights do not sum to 1")
    if (merged["global_weight"] <= 0).any():
        raise ValueError(f"{label} contains non-positive weights")
    if merged[dimension_column].isna().any():
        raise ValueError(f"{label} contains missing dimension names")
    return merged


def robust_normalize_by_class(
    values: pd.Series,
    dominant_class: pd.Series,
    polarity: str,
    indicator_id: str,
    field: str,
) -> tuple[pd.Series, list[dict]]:
    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.isna().any() or not np.isfinite(numeric).all():
        raise ValueError(f"Indicator {indicator_id}/{field} has missing or non-finite values")
    global_low = float(numeric.quantile(0.05))
    global_high = float(numeric.quantile(0.95))
    result = pd.Series(index=values.index, dtype=float)
    parameters: list[dict] = []
    for class_code in CLASS_CODES:
        mask = dominant_class.eq(class_code)
        group = numeric.loc[mask]
        fallback = len(group) < 30 or group.nunique() < 3
        low = global_low if fallback else float(group.quantile(0.05))
        high = global_high if fallback else float(group.quantile(0.95))
        constant = not np.isfinite(low) or not np.isfinite(high) or math.isclose(low, high)
        if constant:
            normalized = pd.Series(0.5, index=group.index)
        else:
            normalized = ((group - low) / (high - low)).clip(0, 1)
            if polarity == "negative":
                normalized = 1 - normalized
            elif polarity != "positive":
                raise ValueError(f"Unsupported polarity {polarity} for {indicator_id}")
        result.loc[mask] = normalized
        parameters.append(
            {
                "indicator_id": indicator_id,
                "field": field,
                "class_code": class_code,
                "sample_count": int(mask.sum()),
                "p05": low,
                "p95": high,
                "polarity": polarity,
                "fallback_to_global": bool(fallback),
                "constant_range_assigned_0_5": bool(constant),
                "method": "full_region_2025_p05_p95_by_dominant_ecosystem",
            }
        )
    if result.isna().any():
        raise ValueError(f"Normalization failed for {indicator_id}/{field}")
    return result, parameters


def assign_grade(
    score: pd.Series, thresholds: pd.DataFrame, domain: str
) -> tuple[pd.Series, pd.Series]:
    numeric = pd.to_numeric(score, errors="coerce")
    subset = thresholds.loc[thresholds["domain"].eq(domain)].copy()
    grade_to_code = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}
    if set(subset["grade_code"].astype(str)) != set(grade_to_code):
        raise ValueError(f"{domain} thresholds must contain I, II, III, IV and V")
    subset["lower_inclusive"] = pd.to_numeric(subset["lower_inclusive"], errors="raise")
    if ((subset["lower_inclusive"] < 0) | (subset["lower_inclusive"] > 1)).any():
        raise ValueError(f"{domain} grade thresholds fall outside 0-1")
    codes = np.full(len(numeric), 5, dtype=np.uint8)
    for row in subset.sort_values("lower_inclusive").itertuples(index=False):
        codes[numeric.to_numpy() >= float(row.lower_inclusive)] = grade_to_code[str(row.grade_code)]
    code_series = pd.Series(codes, index=score.index)
    label_series = code_series.map(GRADE_LABELS)
    return code_series, label_series


def weighted_mean(frame: pd.DataFrame, value: str, area: str = "analysis_area_ha") -> float:
    weights = pd.to_numeric(frame[area], errors="coerce")
    values = pd.to_numeric(frame[value], errors="coerce")
    valid = weights.gt(0) & values.notna()
    if not valid.any():
        return float("nan")
    return float(np.average(values.loc[valid], weights=weights.loc[valid]))


def summarize_scores(
    frame: pd.DataFrame,
    group_columns: list[str],
    score_columns: list[str],
    grade_column: str,
) -> pd.DataFrame:
    rows: list[dict] = []
    group_key = group_columns[0] if len(group_columns) == 1 else group_columns
    for key, group in frame.groupby(group_key, dropna=False, sort=True):
        key_values = (key,) if len(group_columns) == 1 else tuple(key)
        row = {column: value for column, value in zip(group_columns, key_values)}
        row.update(
            {
                "grid_count": int(len(group)),
                "analysis_area_ha": float(group["analysis_area_ha"].sum()),
            }
        )
        for column in score_columns:
            row[f"{column}_area_weighted_mean"] = weighted_mean(group, column)
        for grade_code, grade_label in GRADE_LABELS.items():
            area_value = float(
                group.loc[group[grade_column].eq(grade_code), "analysis_area_ha"].sum()
            )
            row[f"grade_{grade_code}_area_ha"] = area_value
            row[f"grade_{grade_code}_share"] = (
                area_value / row["analysis_area_ha"] if row["analysis_area_ha"] else 0.0
            )
            row[f"grade_{grade_code}_label"] = grade_label
        rows.append(row)
    return pd.DataFrame(rows)


def attach_release_metadata(
    frame: pd.DataFrame,
    release_stage_cn: str,
    release_status_cn: str,
    parameter_status: str,
) -> pd.DataFrame:
    output = frame.copy()
    output["release_stage_cn"] = release_stage_cn
    output["release_status_cn"] = release_status_cn
    output["scoring_parameter_status"] = parameter_status
    output["rerun_scope_cn"] = RERUN_SCOPE_CN
    output["result_version"] = VERSION
    return output


def build_raster_layout(grid: pd.DataFrame) -> dict:
    x_min = int(round(float(grid["x_min"].min())))
    x_max = int(round(float((grid["x_min"] + GRID_SIZE_M).max())))
    y_min = int(round(float(grid["y_min"].min())))
    y_max = int(round(float((grid["y_min"] + GRID_SIZE_M).max())))
    width = int((x_max - x_min) / GRID_SIZE_M)
    height = int((y_max - y_min) / GRID_SIZE_M)
    rows = np.rint((y_max - (grid["y_min"].to_numpy() + GRID_SIZE_M)) / GRID_SIZE_M).astype(int)
    cols = np.rint((grid["x_min"].to_numpy() - x_min) / GRID_SIZE_M).astype(int)
    if rows.min() < 0 or cols.min() < 0 or rows.max() >= height or cols.max() >= width:
        raise ValueError("Grid cells fall outside derived raster layout")
    if len(set(zip(rows.tolist(), cols.tolist()))) != len(grid):
        raise ValueError("Multiple grid records map to the same raster cell")
    return {
        "height": height,
        "width": width,
        "transform": from_origin(x_min, y_max, GRID_SIZE_M, GRID_SIZE_M),
        "rows": rows,
        "cols": cols,
        "x_min": x_min,
        "y_max": y_max,
    }


def series_to_array(
    values: pd.Series, layout: dict, nodata: float | int, dtype: str
) -> np.ndarray:
    array = np.full((layout["height"], layout["width"]), nodata, dtype=dtype)
    array[layout["rows"], layout["cols"]] = values.to_numpy(dtype=dtype)
    return array


def write_raster(
    path: Path,
    arrays: list[np.ndarray],
    descriptions: list[str],
    layout: dict,
    crs: str,
    nodata: float | int,
    metadata: dict[str, str] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    dtype = str(arrays[0].dtype)
    predictor = 3 if np.issubdtype(arrays[0].dtype, np.floating) else 2
    profile = {
        "driver": "GTiff",
        "height": layout["height"],
        "width": layout["width"],
        "count": len(arrays),
        "dtype": dtype,
        "crs": crs,
        "transform": layout["transform"],
        "nodata": nodata,
        "compress": "deflate",
        "predictor": predictor,
        "tiled": True,
        "blockxsize": 256,
        "blockysize": 256,
        "BIGTIFF": "IF_SAFER",
    }
    with rasterio.open(path, "w", **profile) as dst:
        for band, (array, description) in enumerate(zip(arrays, descriptions), start=1):
            dst.write(array, band)
            dst.set_band_description(band, description)
        if metadata:
            dst.update_tags(**metadata)
        factors = [factor for factor in [2, 4, 8, 16] if min(layout["height"], layout["width"]) // factor >= 16]
        if factors:
            dst.build_overviews(factors, Resampling.nearest)
            dst.update_tags(ns="rio_overview", resampling="nearest")


def plot_results(
    output_root: Path,
    health_arrays: dict[str, np.ndarray],
    service_arrays: dict[str, np.ndarray],
    release_stage_cn: str,
    release_status_cn: str,
) -> None:
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS"]
    plt.rcParams["axes.unicode_minus"] = False

    def show_continuous(axis, array, title, cmap="RdYlGn"):
        masked = np.ma.masked_where(array <= -9000, array)
        image = axis.imshow(masked, cmap=cmap, vmin=0, vmax=1)
        axis.set_title(title)
        axis.set_axis_off()
        plt.colorbar(image, ax=axis, fraction=0.035, pad=0.02)

    grade_cmap = ListedColormap(["#2166ac", "#67a9cf", "#f7f7f7", "#ef8a62", "#b2182b"])
    grade_norm = BoundaryNorm([0.5, 1.5, 2.5, 3.5, 4.5, 5.5], grade_cmap.N)

    fig, axes = plt.subplots(2, 3, figsize=(15, 15), constrained_layout=True)
    for axis, key, title in [
        (axes[0, 0], "结构", "生态结构"),
        (axes[0, 1], "质量", "生态质量"),
        (axes[0, 2], "功能", "系统功能"),
        (axes[1, 0], "稳定", "运行稳定"),
        (axes[1, 1], "综合", "健康综合指数"),
    ]:
        show_continuous(axis, health_arrays[key], title)
    grade_masked = np.ma.masked_where(health_arrays["等级"] == 0, health_arrays["等级"])
    grade_image = axes[1, 2].imshow(grade_masked, cmap=grade_cmap, norm=grade_norm)
    axes[1, 2].set_title("健康等级（I优—V差）")
    axes[1, 2].set_axis_off()
    cbar = plt.colorbar(grade_image, ax=axes[1, 2], fraction=0.035, pad=0.02, ticks=[1, 2, 3, 4, 5])
    cbar.ax.set_yticklabels(["I", "II", "III", "IV", "V"])
    fig.suptitle(
        f"宁夏2025年生态系统健康｜{release_stage_cn}｜{release_status_cn}",
        fontsize=18,
        fontweight="bold",
    )
    fig.savefig(output_root / "figures" / "health_overview_2025_v1.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(16, 8), constrained_layout=True)
    show_continuous(axes[0], service_arrays["综合"], "服务能力综合指数")
    service_grade = np.ma.masked_where(service_arrays["等级"] == 0, service_arrays["等级"])
    image = axes[1].imshow(service_grade, cmap=grade_cmap, norm=grade_norm)
    axes[1].set_title("服务能力等级（I优—V差）")
    axes[1].set_axis_off()
    cbar = plt.colorbar(image, ax=axes[1], fraction=0.035, pad=0.02, ticks=[1, 2, 3, 4, 5])
    cbar.ax.set_yticklabels(["I", "II", "III", "IV", "V"])
    esv = np.ma.masked_where(service_arrays["ESV"] <= -9000, service_arrays["ESV"])
    log_esv = np.ma.log10(np.ma.maximum(esv, 1))
    image = axes[2].imshow(log_esv, cmap="YlGnBu")
    axes[2].set_title("生态服务价值（log10 元/格网·年）")
    axes[2].set_axis_off()
    plt.colorbar(image, ax=axes[2], fraction=0.035, pad=0.02)
    fig.suptitle(
        f"宁夏2025年生态系统服务｜{release_stage_cn}｜{release_status_cn}",
        fontsize=18,
        fontweight="bold",
    )
    fig.savefig(output_root / "figures" / "service_overview_2025_v1.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def build_manifest(output_root: Path) -> tuple[pd.DataFrame, Path]:
    files = sorted(
        path
        for path in output_root.rglob("*")
        if path.is_file() and path.name not in {"manifest.csv", "checksums.sha256"}
    )
    rows = [
        {
            "relative_path": path.relative_to(output_root).as_posix(),
            "size_bytes": path.stat().st_size,
            "sha256": sha256(path),
        }
        for path in files
    ]
    manifest = pd.DataFrame(rows)
    manifest_path = output_root / "manifest.csv"
    manifest.to_csv(manifest_path, index=False, encoding="utf-8")
    checksum_paths = files + [manifest_path]
    checksum_path = output_root / "checksums.sha256"
    checksum_path.write_text(
        "\n".join(
            f"{sha256(path)}  {path.relative_to(output_root).as_posix()}" for path in checksum_paths
        )
        + "\n",
        encoding="utf-8",
    )
    return manifest, checksum_path


def main() -> None:
    started = time.perf_counter()
    args = parse_args()
    root = args.project_root.resolve()
    paths = {
        "indicator": resolve(root, args.indicator_csv),
        "grid": resolve(root, args.grid_gpkg),
        "admin": resolve(root, args.admin_gpkg),
        "zones": resolve(root, args.zones_gpkg),
        "health_mapping": resolve(root, args.health_mapping),
        "service_mapping": resolve(root, args.service_mapping),
        "grade_thresholds": resolve(root, args.grade_thresholds),
        "health_weights": resolve(root, args.health_weights),
        "service_weights": resolve(root, args.service_weights),
        "esv_coefficients": resolve(root, args.esv_coefficients),
    }
    output_root = resolve(root, args.output_root)
    require_files(paths.values())

    health_mapping = load_parameter_table(
        paths["health_mapping"],
        {"indicator_id", "indicator_name", "field", "dimension", "polarity", "unit"},
        "health mapping",
    )
    service_mapping = load_parameter_table(
        paths["service_mapping"],
        {
            "indicator_id",
            "indicator_name",
            "field",
            "service_dimension",
            "polarity",
            "unit",
        },
        "service mapping",
    )
    health_weights = load_parameter_table(
        paths["health_weights"], {"indicator_id", "global_weight", "status"}, "health weights"
    )
    service_weights = load_parameter_table(
        paths["service_weights"], {"indicator_id", "global_weight", "status"}, "service weights"
    )
    esv_coefficients = load_parameter_table(
        paths["esv_coefficients"],
        {
            "class_code",
            "class_name",
            "service_category",
            "coefficient_cny_ha_year_consensus",
            "status",
        },
        "ESV coefficients",
    )
    thresholds = load_parameter_table(
        paths["grade_thresholds"],
        {"domain", "grade_code", "lower_inclusive", "status"},
        "grade thresholds",
    )

    health_parameters = validate_weight_table(
        health_mapping, health_weights, "dimension", "health"
    )
    service_parameters = validate_weight_table(
        service_mapping, service_weights, "service_dimension", "service"
    )
    parameter_status, source_statuses = detect_parameter_status(
        health_weights, service_weights, esv_coefficients, thresholds
    )
    if parameter_status == "AGENT_SIMULATED_PROXY_ONLY" and not args.allow_proxy_parameters:
        raise PermissionError(
            "Proxy/simulated parameters detected. Re-run with --allow-proxy-parameters "
            "only when the output will retain the proxy label."
        )
    proxy_parameters = parameter_status == "AGENT_SIMULATED_PROXY_ONLY"
    release_stage_cn = (
        PRE_FORMAL_RELEASE_STAGE_CN if proxy_parameters else APPROVED_RELEASE_STAGE_CN
    )
    release_status_cn = (
        PRE_FORMAL_RELEASE_STATUS_CN if proxy_parameters else APPROVED_RELEASE_STATUS_CN
    )
    raster_metadata = {
        "release_stage_cn": release_stage_cn,
        "release_status_cn": release_status_cn,
        "scoring_parameter_status": parameter_status,
        "rerun_scope_cn": RERUN_SCOPE_CN,
        "remote_sensing_recomputed": "false",
        "grid_recomputed": "false",
        "result_version": VERSION,
    }

    prepare_output_root(output_root, args.overwrite)
    for key in [
        "health_mapping",
        "service_mapping",
        "grade_thresholds",
        "health_weights",
        "service_weights",
        "esv_coefficients",
    ]:
        shutil.copy2(paths[key], output_root / "parameters_used" / paths[key].name)

    indicators = pd.read_csv(paths["indicator"], low_memory=False)
    required_indicator_columns = {
        "grid_id",
        "classification_confidence",
        "missing_data_fill_status",
        *[f"class_{code}_fraction" for code in CLASS_CODES],
        *health_parameters["field"].astype(str),
        *service_parameters["field"].astype(str),
    }
    missing_indicator_columns = sorted(required_indicator_columns - set(indicators.columns))
    if missing_indicator_columns:
        raise ValueError(f"Indicator CSV missing columns: {missing_indicator_columns}")
    if indicators["grid_id"].duplicated().any():
        raise ValueError("Indicator CSV contains duplicate grid_id values")
    indicators["grid_id"] = indicators["grid_id"].astype(str)

    grid = gpd.read_file(paths["grid"], layer="grid_1km_nx", engine="pyogrio")
    if grid["grid_id"].duplicated().any():
        raise ValueError("Grid contains duplicate grid_id values")
    grid["grid_id"] = grid["grid_id"].astype(str)
    if set(grid["grid_id"]) != set(indicators["grid_id"]):
        raise ValueError("Grid IDs and indicator IDs do not match exactly")
    grid = grid.sort_values("grid_id").reset_index(drop=True)
    indicators = indicators.set_index("grid_id").loc[grid["grid_id"]].reset_index()

    class_fields = [f"class_{code}_fraction" for code in CLASS_CODES]
    class_fractions = indicators[class_fields].apply(pd.to_numeric, errors="raise")
    fraction_sum = class_fractions.sum(axis=1)
    if not np.allclose(fraction_sum, 1.0, atol=1e-6):
        raise ValueError("Class fractions do not sum to one")
    if ((class_fractions < -1e-9) | (class_fractions > 1 + 1e-9)).any().any():
        raise ValueError("Class fractions fall outside 0-1")

    class_table = pd.read_csv(root / "config" / "ecosystem_codes.csv")
    class_names = dict(zip(class_table["class_code"].astype(int), class_table["class_name_cn"]))
    dominant_class = pd.Series(
        np.argmax(class_fractions.to_numpy(), axis=1) + 1,
        index=indicators.index,
        name="dominant_class_code",
    )

    counties = gpd.read_file(paths["admin"], layer="ningxia_county", engine="pyogrio")
    county_lookup = counties[
        ["admin_code", "admin_name", "prefecture_code", "prefecture_name"]
    ].copy()
    county_lookup["admin_code"] = county_lookup["admin_code"].astype(str)
    grid_meta = grid.drop(columns="geometry").copy()
    grid_meta["county_code"] = grid_meta["county_code"].astype(str)
    grid_meta = grid_meta.merge(
        county_lookup,
        left_on="county_code",
        right_on="admin_code",
        how="left",
        validate="many_to_one",
    )
    if grid_meta["admin_name"].isna().any():
        raise ValueError("Some grid county codes do not match the official county layer")
    grid_meta["county_name"] = grid_meta["admin_name"]

    zones = gpd.read_file(paths["zones"], layer="operational_zones", engine="pyogrio")
    zone_lookup: dict[str, tuple[str, str]] = {}
    for zone in zones.itertuples(index=False):
        for prefecture_code in str(zone.prefecture_codes).split(";"):
            zone_lookup[prefecture_code] = (str(zone.zone_code), str(zone.zone_name))
    grid_meta["zone_code"] = grid_meta["prefecture_code"].astype(str).map(
        lambda value: zone_lookup.get(value, (None, None))[0]
    )
    grid_meta["zone_name"] = grid_meta["prefecture_code"].astype(str).map(
        lambda value: zone_lookup.get(value, (None, None))[1]
    )
    if grid_meta[["zone_code", "zone_name"]].isna().any().any():
        raise ValueError("Some grids could not be assigned to an operational zone")

    base = pd.DataFrame(
        {
            "grid_id": indicators["grid_id"],
            "county_code": grid_meta["county_code"].astype(str),
            "county_name": grid_meta["county_name"],
            "prefecture_code": grid_meta["prefecture_code"].astype(str),
            "prefecture_name": grid_meta["prefecture_name"],
            "zone_code": grid_meta["zone_code"],
            "zone_name": grid_meta["zone_name"],
            "analysis_area_ha": pd.to_numeric(grid_meta["province_area_m2"]) / 10_000,
            "province_area_ratio": pd.to_numeric(grid_meta["province_area_ratio"]),
            "dominant_class_code": dominant_class,
            "dominant_class_name": dominant_class.map(class_names),
            "classification_confidence": pd.to_numeric(
                indicators["classification_confidence"], errors="raise"
            ),
            "missing_data_fill_status": indicators["missing_data_fill_status"].astype(str),
        }
    )

    health = base.copy()
    health_normalized = pd.DataFrame(index=health.index)
    health_normalization_rows: list[dict] = []
    for parameter in health_parameters.itertuples(index=False):
        raw = pd.to_numeric(indicators[parameter.field], errors="raise")
        health[parameter.field] = raw
        normalized, rows = robust_normalize_by_class(
            raw,
            dominant_class,
            parameter.polarity,
            parameter.indicator_id,
            parameter.field,
        )
        normalized_field = f"{parameter.field}__norm"
        health[normalized_field] = normalized
        health_normalized[parameter.indicator_id] = normalized
        health_normalization_rows.extend(rows)

    health_weights_series = health_parameters.set_index("indicator_id")["global_weight"]
    health["health_index"] = health_normalized.mul(health_weights_series, axis=1).sum(axis=1)
    health_dimension_fields: dict[str, str] = {}
    for dimension, subset in health_parameters.groupby("dimension", sort=False):
        ids = subset["indicator_id"].tolist()
        local_weights = health_weights_series.loc[ids]
        local_weights = local_weights / local_weights.sum()
        field_name = f"health_dimension_{dimension}"
        health[field_name] = health_normalized[ids].mul(local_weights, axis=1).sum(axis=1)
        health_dimension_fields[dimension] = field_name
    health["health_grade_code"], health["health_grade"] = assign_grade(
        health["health_index"], thresholds, "health"
    )
    health["scoring_parameter_status"] = parameter_status
    health["release_stage_cn"] = release_stage_cn
    health["release_status_cn"] = release_status_cn
    health["rerun_scope_cn"] = RERUN_SCOPE_CN
    health["grade_threshold_status"] = str(
        thresholds.loc[thresholds["domain"].eq("health"), "status"].iloc[0]
    )
    health["result_version"] = VERSION

    service = base.copy()
    service_normalized = pd.DataFrame(index=service.index)
    service_normalization_rows: list[dict] = []
    for parameter in service_parameters.itertuples(index=False):
        raw = pd.to_numeric(indicators[parameter.field], errors="raise")
        service[parameter.field] = raw
        normalized, rows = robust_normalize_by_class(
            raw,
            dominant_class,
            parameter.polarity,
            parameter.indicator_id,
            parameter.field,
        )
        normalized_field = f"{parameter.field}__norm"
        service[normalized_field] = normalized
        service_normalized[parameter.indicator_id] = normalized
        service_normalization_rows.extend(rows)

    service_weights_series = service_parameters.set_index("indicator_id")["global_weight"]
    service["service_capacity_index"] = service_normalized.mul(
        service_weights_series, axis=1
    ).sum(axis=1)
    service_dimension_fields: dict[str, str] = {}
    for dimension, subset in service_parameters.groupby("service_dimension", sort=False):
        ids = subset["indicator_id"].tolist()
        local_weights = service_weights_series.loc[ids]
        local_weights = local_weights / local_weights.sum()
        field_name = f"service_dimension_{dimension}"
        service[field_name] = service_normalized[ids].mul(local_weights, axis=1).sum(axis=1)
        service_dimension_fields[dimension] = field_name
    service["service_grade_code"], service["service_grade"] = assign_grade(
        service["service_capacity_index"], thresholds, "service"
    )

    esv_coefficients["class_code"] = pd.to_numeric(
        esv_coefficients["class_code"], errors="raise"
    ).astype(int)
    esv_coefficients["coefficient_cny_ha_year_consensus"] = pd.to_numeric(
        esv_coefficients["coefficient_cny_ha_year_consensus"], errors="raise"
    )
    coefficient_pivot = esv_coefficients.pivot(
        index="class_code",
        columns="service_category",
        values="coefficient_cny_ha_year_consensus",
    ).reindex(CLASS_CODES)
    missing_esv_categories = sorted(set(ESV_FIELD_NAMES) - set(coefficient_pivot.columns))
    if coefficient_pivot.isna().any().any() or missing_esv_categories:
        raise ValueError(
            f"ESV coefficient matrix incomplete; missing categories={missing_esv_categories}"
        )
    esv_long_rows: list[pd.DataFrame] = []
    for service_category, output_field in ESV_FIELD_NAMES.items():
        coefficient_vector = coefficient_pivot[service_category].to_numpy(dtype=float)
        service[output_field] = (
            class_fractions.to_numpy(dtype=float) @ coefficient_vector
        ) * service["analysis_area_ha"].to_numpy(dtype=float)
        esv_long_rows.append(
            pd.DataFrame(
                {
                    "grid_id": service["grid_id"],
                    "county_code": service["county_code"],
                    "county_name": service["county_name"],
                    "zone_code": service["zone_code"],
                    "dominant_class_code": service["dominant_class_code"],
                    "service_category": service_category,
                    "esv_cny_year": service[output_field],
                    "parameter_status": parameter_status,
                    "release_stage_cn": release_stage_cn,
                    "release_status_cn": release_status_cn,
                    "rerun_scope_cn": RERUN_SCOPE_CN,
                    "result_version": VERSION,
                }
            )
        )
    service["esv_total_cny_year"] = service[list(ESV_FIELD_NAMES.values())].sum(axis=1)
    service["esv_unit_cny_ha_year"] = np.divide(
        service["esv_total_cny_year"],
        service["analysis_area_ha"],
        out=np.zeros(len(service), dtype=float),
        where=service["analysis_area_ha"].to_numpy() > 0,
    )
    service["scoring_parameter_status"] = parameter_status
    service["release_stage_cn"] = release_stage_cn
    service["release_status_cn"] = release_status_cn
    service["rerun_scope_cn"] = RERUN_SCOPE_CN
    service["physical_quantity_status"] = "PROXY_NOT_FIELD_CALIBRATED"
    service["grade_threshold_status"] = str(
        thresholds.loc[thresholds["domain"].eq("service"), "status"].iloc[0]
    )
    service["result_version"] = VERSION
    esv_long = pd.concat(esv_long_rows, ignore_index=True)

    content1 = output_root / "content1"
    content2 = output_root / "content2"
    content3 = output_root / "content3"

    class_fraction_output = pd.concat(
        [
            base[
                [
                    "grid_id",
                    "county_code",
                    "county_name",
                    "zone_code",
                    "zone_name",
                    "analysis_area_ha",
                    "dominant_class_code",
                    "dominant_class_name",
                ]
            ],
            class_fractions,
        ],
        axis=1,
    )
    class_fraction_output["release_stage_cn"] = release_stage_cn
    class_fraction_output["release_status_cn"] = release_status_cn
    class_fraction_output["rerun_scope_cn"] = RERUN_SCOPE_CN
    class_fraction_output.to_parquet(
        content1 / "ecosystem_fraction_1km_2025.parquet", index=False
    )

    area_rows: list[dict] = []
    for (county_code, county_name), group_indices in base.groupby(
        ["county_code", "county_name"], sort=True
    ).groups.items():
        indices = list(group_indices)
        for class_code in CLASS_CODES:
            area_rows.append(
                {
                    "county_code": county_code,
                    "county_name": county_name,
                    "class_code": class_code,
                    "class_name": class_names[class_code],
                    "area_ha": float(
                        (
                            base.loc[indices, "analysis_area_ha"].to_numpy()
                            * class_fractions.loc[indices, f"class_{class_code}_fraction"].to_numpy()
                        ).sum()
                    ),
                    "year": 2025,
                    "classification_status": "PROVISIONAL_NO_INDEPENDENT_2025_TRUTH",
                    "release_stage_cn": release_stage_cn,
                    "release_status_cn": release_status_cn,
                    "rerun_scope_cn": RERUN_SCOPE_CN,
                }
            )
    pd.DataFrame(area_rows).to_csv(
        content1 / "ecosystem_area_by_county_2025.csv", index=False, encoding="utf-8"
    )

    health.to_parquet(content1 / "health_indicator_stack_2025.parquet", index=False)
    attach_release_metadata(
        pd.DataFrame(health_normalization_rows),
        release_stage_cn,
        release_status_cn,
        parameter_status,
    ).to_csv(
        content1 / "health_normalization_parameters_2025_v1.csv",
        index=False,
        encoding="utf-8",
    )
    health_score_columns = list(health_dimension_fields.values()) + ["health_index"]
    health_county = summarize_scores(
        health,
        ["county_code", "county_name", "prefecture_code", "prefecture_name", "zone_code", "zone_name"],
        health_score_columns,
        "health_grade_code",
    )
    health_county = attach_release_metadata(
        health_county, release_stage_cn, release_status_cn, parameter_status
    )
    health_county.to_csv(
        content1 / "health_summary_county_2025.csv", index=False, encoding="utf-8"
    )
    attach_release_metadata(
        summarize_scores(
            health,
            ["zone_code", "zone_name"],
            health_score_columns,
            "health_grade_code",
        ),
        release_stage_cn,
        release_status_cn,
        parameter_status,
    ).to_csv(content1 / "health_summary_zone_2025.csv", index=False, encoding="utf-8")
    attach_release_metadata(
        summarize_scores(
            health,
            ["dominant_class_code", "dominant_class_name"],
            health_score_columns,
            "health_grade_code",
        ),
        release_stage_cn,
        release_status_cn,
        parameter_status,
    ).to_csv(
        content1 / "health_summary_ecosystem_2025.csv", index=False, encoding="utf-8"
    )

    service.to_parquet(content2 / "service_indicator_stack_2025.parquet", index=False)
    esv_long.to_parquet(content2 / "esv_by_service_2025.parquet", index=False)
    attach_release_metadata(
        pd.DataFrame(service_normalization_rows),
        release_stage_cn,
        release_status_cn,
        parameter_status,
    ).to_csv(
        content2 / "service_normalization_parameters_2025_v1.csv",
        index=False,
        encoding="utf-8",
    )
    service_score_columns = list(service_dimension_fields.values()) + ["service_capacity_index"]
    service_county = summarize_scores(
        service,
        ["county_code", "county_name", "prefecture_code", "prefecture_name", "zone_code", "zone_name"],
        service_score_columns,
        "service_grade_code",
    )
    esv_county = service.groupby(
        ["county_code", "county_name", "prefecture_code", "prefecture_name", "zone_code", "zone_name"],
        as_index=False,
    ).agg(
        analysis_area_ha=("analysis_area_ha", "sum"),
        esv_supply_cny_year=("esv_supply_cny_year", "sum"),
        esv_regulation_cny_year=("esv_regulation_cny_year", "sum"),
        esv_support_cny_year=("esv_support_cny_year", "sum"),
        esv_total_cny_year=("esv_total_cny_year", "sum"),
    )
    esv_county["esv_unit_cny_ha_year"] = (
        esv_county["esv_total_cny_year"] / esv_county["analysis_area_ha"]
    )
    service_county = service_county.merge(
        esv_county,
        on=["county_code", "county_name", "prefecture_code", "prefecture_name", "zone_code", "zone_name"],
        how="left",
        validate="one_to_one",
    )
    service_county = attach_release_metadata(
        service_county, release_stage_cn, release_status_cn, parameter_status
    )
    service_county.to_csv(
        content2 / "service_summary_county_2025.csv", index=False, encoding="utf-8"
    )
    service_zone = summarize_scores(
        service,
        ["zone_code", "zone_name"],
        service_score_columns,
        "service_grade_code",
    )
    esv_zone = service.groupby(["zone_code", "zone_name"], as_index=False)[
        [*ESV_FIELD_NAMES.values(), "esv_total_cny_year"]
    ].sum()
    attach_release_metadata(
        service_zone.merge(
        esv_zone, on=["zone_code", "zone_name"], how="left", validate="one_to_one"
        ),
        release_stage_cn,
        release_status_cn,
        parameter_status,
    ).to_csv(content2 / "service_summary_zone_2025.csv", index=False, encoding="utf-8")
    service_ecosystem = summarize_scores(
        service,
        ["dominant_class_code", "dominant_class_name"],
        service_score_columns,
        "service_grade_code",
    )
    esv_ecosystem = service.groupby(
        ["dominant_class_code", "dominant_class_name"], as_index=False
    )[[*ESV_FIELD_NAMES.values(), "esv_total_cny_year"]].sum()
    attach_release_metadata(
        service_ecosystem.merge(
            esv_ecosystem,
            on=["dominant_class_code", "dominant_class_name"],
            how="left",
            validate="one_to_one",
        ),
        release_stage_cn,
        release_status_cn,
        parameter_status,
    ).to_csv(
        content2 / "service_summary_ecosystem_2025.csv", index=False, encoding="utf-8"
    )

    layout = build_raster_layout(grid_meta)
    crs = str(grid.crs)
    health_dimension_arrays = [
        series_to_array(health[field], layout, NODATA_FLOAT, "float32")
        for field in health_dimension_fields.values()
    ]
    write_raster(
        content1 / "health_dimensions_2025.tif",
        health_dimension_arrays,
        list(health_dimension_fields.keys()),
        layout,
        crs,
        NODATA_FLOAT,
        raster_metadata,
    )
    health_index_array = series_to_array(
        health["health_index"], layout, NODATA_FLOAT, "float32"
    )
    health_grade_array = series_to_array(
        health["health_grade_code"], layout, NODATA_GRADE, "uint8"
    )
    write_raster(
        content1 / "health_index_2025.tif",
        [health_index_array],
        ["health_index"],
        layout,
        crs,
        NODATA_FLOAT,
        raster_metadata,
    )
    write_raster(
        content1 / "health_grade_2025.tif",
        [health_grade_array],
        ["health_grade_code"],
        layout,
        crs,
        NODATA_GRADE,
        raster_metadata,
    )

    service_capacity_array = series_to_array(
        service["service_capacity_index"], layout, NODATA_FLOAT, "float32"
    )
    service_grade_array = series_to_array(
        service["service_grade_code"], layout, NODATA_GRADE, "uint8"
    )
    esv_total_array = series_to_array(
        service["esv_total_cny_year"], layout, NODATA_FLOAT, "float32"
    )
    write_raster(
        content2 / "service_capacity_2025.tif",
        [service_capacity_array],
        ["service_capacity_index"],
        layout,
        crs,
        NODATA_FLOAT,
        raster_metadata,
    )
    write_raster(
        content2 / "service_grade_2025.tif",
        [service_grade_array],
        ["service_grade_code"],
        layout,
        crs,
        NODATA_GRADE,
        raster_metadata,
    )
    write_raster(
        content2 / "esv_total_2025.tif",
        [esv_total_array],
        ["esv_total_cny_year_proxy"],
        layout,
        crs,
        NODATA_FLOAT,
        raster_metadata,
    )

    plot_results(
        output_root,
        {
            **{
                dimension: series_to_array(health[field], layout, NODATA_FLOAT, "float32")
                for dimension, field in health_dimension_fields.items()
            },
            "综合": health_index_array,
            "等级": health_grade_array,
        },
        {
            "综合": service_capacity_array,
            "等级": service_grade_array,
            "ESV": esv_total_array,
        },
        release_stage_cn,
        release_status_cn,
    )

    parameter_provenance = pd.DataFrame(
        [
            {
                "parameter_group": key,
                "source_path": source_path_for_record(root, path),
                "sha256": sha256(path),
                "parameter_status": parameter_status,
                "release_stage_cn": release_stage_cn,
                "release_status_cn": release_status_cn,
                "rerun_scope_cn": RERUN_SCOPE_CN,
            }
            for key, path in paths.items()
            if key
            in {
                "health_mapping",
                "service_mapping",
                "grade_thresholds",
                "health_weights",
                "service_weights",
                "esv_coefficients",
            }
        ]
    )
    parameter_provenance.to_csv(
        content3 / "parameter_provenance_v1.csv", index=False, encoding="utf-8"
    )

    upstream_keys = ["indicator", "grid", "admin", "zones"]
    parameter_keys = [
        "health_mapping",
        "service_mapping",
        "grade_thresholds",
        "health_weights",
        "service_weights",
        "esv_coefficients",
    ]
    scoring_input_contract = {
        "version": VERSION,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "release_stage_cn": release_stage_cn,
        "release_status_cn": release_status_cn,
        "scoring_parameter_status": parameter_status,
        "rerun_scope": "SCORING_ONLY",
        "rerun_scope_cn": RERUN_SCOPE_CN,
        "upstream_inputs_read_only": True,
        "remote_sensing_recomputed": False,
        "grid_recomputed": False,
        "upstream_inputs": [
            {
                "input_group": key,
                "source_path": source_path_for_record(root, paths[key]),
                "sha256": sha256(paths[key]),
            }
            for key in upstream_keys
        ],
        "parameter_inputs": [
            {
                "parameter_group": key,
                "source_path": source_path_for_record(root, paths[key]),
                "sha256": sha256(paths[key]),
            }
            for key in parameter_keys
        ],
        "expert_parameter_rerun_entry": "scripts/workflow/rerun_stage_d_with_expert_parameters.ps1",
    }
    (content3 / "scoring_input_contract_v1.json").write_text(
        json.dumps(scoring_input_contract, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    input_validation = {
        "version": VERSION,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "passed": True,
        "indicator_rows": int(len(indicators)),
        "unique_grid_ids": int(indicators["grid_id"].nunique()),
        "grid_rows": int(len(grid)),
        "required_indicator_columns": len(required_indicator_columns),
        "required_indicator_nulls": int(indicators[list(required_indicator_columns)].isna().sum().sum()),
        "class_fraction_max_abs_sum_error": float(np.abs(fraction_sum - 1).max()),
        "health_indicator_count": int(len(health_parameters)),
        "service_indicator_count": int(len(service_parameters)),
        "health_weight_sum": float(health_weights_series.sum()),
        "service_weight_sum": float(service_weights_series.sum()),
        "esv_class_count": int(coefficient_pivot.shape[0]),
        "esv_service_category_count": int(coefficient_pivot.shape[1]),
        "parameter_status": parameter_status,
        "release_stage_cn": release_stage_cn,
        "release_status_cn": release_status_cn,
        "rerun_scope": "SCORING_ONLY",
        "rerun_scope_cn": RERUN_SCOPE_CN,
        "remote_sensing_recomputed": False,
        "grid_recomputed": False,
        "source_statuses": source_statuses,
        "classification_scientific_status": "PROVISIONAL_NO_INDEPENDENT_2025_TRUTH",
    }
    (content3 / "scoring_input_validation_v1.json").write_text(
        json.dumps(input_validation, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    limitations = {
        "version": VERSION,
        "release_stage_cn": release_stage_cn,
        "release_status_cn": release_status_cn,
        "rerun_scope_cn": RERUN_SCOPE_CN,
        "limitations": [
            {
                "id": "LIM-01",
                "severity": "high",
                "item": "2025 classification has no independent truth sample",
                "impact": "Classification and all downstream spatial results remain provisional.",
            },
            {
                "id": "LIM-02",
                "severity": "high",
                "item": "AHP weights are three-agent simulations",
                "impact": "Scores are production-pipeline outputs but not real-expert-approved final scores.",
            },
            {
                "id": "LIM-03",
                "severity": "high",
                "item": "Water conservation, soil retention and carbon values are proxy quantities",
                "impact": "They support normalized service-capacity scoring, not field-calibrated physical totals.",
            },
            {
                "id": "LIM-04",
                "severity": "high",
                "item": "ESV coefficients are agent-simulated local scenarios",
                "impact": "Currency outputs must retain the proxy label until client data and experts approve coefficients.",
            },
            {
                "id": "LIM-05",
                "severity": "medium",
                "item": "Grade thresholds use equal intervals on normalized scores",
                "impact": "Replace thresholds after expert review; no remote-sensing recomputation is required.",
            },
        ],
    }
    (content3 / "known_limitations_v1.json").write_text(
        json.dumps(limitations, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    summary = {
        "version": VERSION,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "run_status": (
            "PRE_FORMAL_FULL_REGION_COMPLETE_AGENT_PROXY_PARAMETERS"
            if parameter_status == "AGENT_SIMULATED_PROXY_ONLY"
            else "FORMAL_FULL_REGION_COMPLETE_APPROVED_PARAMETERS"
        ),
        "parameter_status": parameter_status,
        "release_stage_cn": release_stage_cn,
        "release_status_cn": release_status_cn,
        "rerun_scope": "SCORING_ONLY",
        "rerun_scope_cn": RERUN_SCOPE_CN,
        "remote_sensing_recomputed": False,
        "grid_recomputed": False,
        "grid_count": int(len(base)),
        "analysis_area_ha": float(base["analysis_area_ha"].sum()),
        "health_index_mean_area_weighted": weighted_mean(health, "health_index"),
        "service_capacity_mean_area_weighted": weighted_mean(
            service, "service_capacity_index"
        ),
        "esv_total_cny_year_proxy": float(service["esv_total_cny_year"].sum()),
        "health_grade_grid_counts": {
            GRADE_LABELS[code]: int(health["health_grade_code"].eq(code).sum())
            for code in GRADE_LABELS
        },
        "service_grade_grid_counts": {
            GRADE_LABELS[code]: int(service["service_grade_code"].eq(code).sum())
            for code in GRADE_LABELS
        },
        "county_count": int(health["county_code"].nunique()),
        "zone_count": int(health["zone_code"].nunique()),
        "ecosystem_type_count": int(health["dominant_class_code"].nunique()),
        "elapsed_seconds_before_manifest": round(time.perf_counter() - started, 3),
    }
    (content3 / "scoring_summary_v1.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    status_marker = f"""{release_stage_cn}｜{release_status_cn}

本目录只执行评分、分级、价值汇总和图表输出。
遥感指标未重算；固定格网未重算。
参数到位后使用新参数文件和新输出目录，只重跑评分。
"""
    (output_root / f"{release_status_cn}.txt").write_text(
        status_marker, encoding="utf-8"
    )

    readme = f"""# 【{release_stage_cn}｜{release_status_cn}】宁夏2025年阶段D全区评分结果

- 版本：`{VERSION}`
- 发布阶段：`{release_stage_cn}`
- 中文状态：`{release_status_cn}`
- 格网：{len(base):,}个固定1 km格网
- 参数状态：`{parameter_status}`
- 分类状态：`PROVISIONAL_NO_INDEPENDENT_2025_TRUTH`
- 本次重跑范围：`{RERUN_SCOPE_CN}`
- 遥感指标重算：否
- 固定格网重算：否
- 健康指标：{len(health_parameters)}项；服务能力指标：{len(service_parameters)}项
- 分级方法：全区2025年按生态系统类型进行P05—P95标准化，综合分采用0.2等距五级阈值。

`content1`保存生态系统面积、健康指标、四维得分、综合指数、等级和县域/分区/类型汇总。`content2`保存服务指标、服务能力、代理价值及汇总。`content3`保存输入检查、参数来源、运行摘要和限制。`figures`仅用于快速查看，正式制图应从GeoTIFF和汇总表重新排版。

当前权重、等级阈值和价值系数来自代理参数，只能作为全区预正式计算和敏感性分析起点。真实专家和甲方资料返回后，使用`scripts/workflow/rerun_stage_d_with_expert_parameters.ps1`替换`--health-weights`、`--service-weights`、`--grade-thresholds`、`--esv-coefficients`并输出新版本；不覆盖本目录，也不重算遥感和格网。
"""
    (output_root / "README.md").write_text(readme, encoding="utf-8")

    summary["elapsed_seconds_total"] = round(time.perf_counter() - started, 3)
    (content3 / "scoring_summary_v1.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    manifest, checksum_path = build_manifest(output_root)
    receipt = {
        **summary,
        "manifest_records": int(len(manifest)),
        "manifest_sha256": sha256(output_root / "manifest.csv"),
        "checksums_sha256": sha256(checksum_path),
    }
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
