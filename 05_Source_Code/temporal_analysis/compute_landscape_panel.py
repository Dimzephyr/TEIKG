from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd


import pyogrio
import rasterio
from scipy import ndimage
from affine import Affine
from rasterio.enums import Resampling
from rasterio.warp import reproject


PROJECT_ROOT = Path(".")
OUTPUT = PROJECT_ROOT / "analysis" / "stage38_measurability_independence_v1"
YEARS = [2000, 2010, 2020, 2025]
CLASS_COLUMNS = [f"class_{code}_fraction" for code in range(1, 9)]
NATURAL_CLASS_CODES = [1, 2, 4, 5, 6, 7]

RASTERS = {
    2000: PROJECT_ROOT / "spatial" / "ecosystem_globeland30_v1" / "ecosystem_project8_globeland30_2000_30m_v1.tif",
    2010: PROJECT_ROOT / "spatial" / "ecosystem_globeland30_v1" / "ecosystem_project8_globeland30_2010_30m_v1.tif",
    2020: PROJECT_ROOT / "spatial" / "ecosystem_globeland30_v1" / "ecosystem_project8_globeland30_2020_30m_v1.tif",
    2025: PROJECT_ROOT / "gee" / "2025_full_region" / "local_exports_v1" / "nx_full_classification_30m_2025_trend_aligned_v3.tif",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def official_fractions(year: int, grid_ids: list[str]) -> pd.DataFrame:
    if year in {2000, 2010, 2020}:
        path = (
            PROJECT_ROOT
            / "spatial"
            / "ecosystem_globeland30_v1"
            / f"grid_ecosystem_crosswalk_globeland30_{year}_v1.csv"
        )
        data = pd.read_csv(
            path,
            usecols=["grid_id", "class_code", "project_area_ratio", "area_ratio", "qa_flag"],
            dtype={"grid_id": str, "class_code": int},
        )
        fractions = data.pivot(index="grid_id", columns="class_code", values="project_area_ratio")
        fractions = fractions.reindex(index=grid_ids, columns=range(1, 9)).fillna(0.0)
        fractions.columns = CLASS_COLUMNS
        coverage = data.groupby("grid_id")["area_ratio"].sum().reindex(grid_ids).fillna(0.0)
        result = fractions.reset_index()
        result["classified_area_coverage"] = coverage.to_numpy()
        result["classification_source"] = "GlobeLand30_project8_official_baseline"
        return result

    path = PROJECT_ROOT / "outputs" / "stage_d_full_region_2025_v1" / "content1" / "ecosystem_fraction_1km_2025.parquet"
    data = pd.read_parquet(path)
    result = data[["grid_id", *CLASS_COLUMNS]].set_index("grid_id").reindex(grid_ids).reset_index()
    result["classified_area_coverage"] = result[CLASS_COLUMNS].sum(axis=1).clip(0, 1)
    result["classification_source"] = "2025_candidate_v3_trend_aligned"
    return result


def raster_window_indices(x_min: float, y_min: float, transform, shape: tuple[int, int]) -> tuple[int, int, int, int]:
    height, width = shape
    resolution_x = float(transform.a)
    resolution_y = abs(float(transform.e))
    left = float(transform.c)
    top = float(transform.f)
    col_start = math.floor((x_min - left) / resolution_x)
    col_end = math.ceil((x_min + 1000.0 - left) / resolution_x)
    row_start = math.floor((top - (y_min + 1000.0)) / resolution_y)
    row_end = math.ceil((top - y_min) / resolution_y)
    return (
        max(0, row_start),
        min(height, row_end),
        max(0, col_start),
        min(width, col_end),
    )


def landscape_metrics(values: np.ndarray, pixel_size: float) -> dict[str, float | int]:
    valid = (values >= 1) & (values <= 8)
    valid_count = int(valid.sum())
    if valid_count < 10:
        return {
            "valid_pixel_count": valid_count,
            "valid_pixel_area_ha": valid_count * pixel_size * pixel_size / 10_000,
            "class_richness": np.nan,
            "patch_count": np.nan,
            "patch_density_per_100ha": np.nan,
            "mean_patch_area_ha": np.nan,
            "largest_patch_index": np.nan,
            "aggregation_index": np.nan,
            "connectivity_proxy": np.nan,
            "class_boundary_edge_density_m_km2": np.nan,
        }

    patch_count = 0
    largest_patch_pixels = 0
    structure = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=np.uint8)
    classes = np.unique(values[valid])
    for class_code in classes:
        labels, count = ndimage.label(values == class_code, structure=structure)
        patch_count += int(count)
        if count:
            sizes = np.bincount(labels.ravel())[1:]
            if len(sizes):
                largest_patch_pixels = max(largest_patch_pixels, int(sizes.max()))

    horizontal_valid = valid[:, :-1] & valid[:, 1:]
    vertical_valid = valid[:-1, :] & valid[1:, :]
    horizontal_same = horizontal_valid & (values[:, :-1] == values[:, 1:])
    vertical_same = vertical_valid & (values[:-1, :] == values[1:, :])
    adjacent_pairs = int(horizontal_valid.sum() + vertical_valid.sum())
    same_pairs = int(horizontal_same.sum() + vertical_same.sum())
    different_pairs = adjacent_pairs - same_pairs
    aggregation = same_pairs / adjacent_pairs if adjacent_pairs else np.nan
    largest_patch_index = largest_patch_pixels / valid_count
    valid_area_ha = valid_count * pixel_size * pixel_size / 10_000
    valid_area_km2 = valid_area_ha / 100.0
    patch_density = patch_count / valid_area_ha * 100.0 if valid_area_ha > 0 else np.nan
    mean_patch_area = valid_area_ha / patch_count if patch_count else np.nan
    edge_density = different_pairs * pixel_size / valid_area_km2 if valid_area_km2 > 0 else np.nan
    connectivity = 0.5 * aggregation + 0.5 * largest_patch_index if not np.isnan(aggregation) else np.nan
    return {
        "valid_pixel_count": valid_count,
        "valid_pixel_area_ha": valid_area_ha,
        "class_richness": int(len(classes)),
        "patch_count": patch_count,
        "patch_density_per_100ha": patch_density,
        "mean_patch_area_ha": mean_patch_area,
        "largest_patch_index": largest_patch_index,
        "aggregation_index": aggregation,
        "connectivity_proxy": connectivity,
        "class_boundary_edge_density_m_km2": edge_density,
    }


def add_suffix(values: dict[str, float | int], suffix: str) -> dict[str, float | int]:
    return {f"{key}{suffix}": value for key, value in values.items()}


def calculate_year(year: int, grid: pd.DataFrame, limit: int | None) -> pd.DataFrame:
    raster_path = RASTERS[year]
    subset = grid.iloc[:limit].copy() if limit else grid.copy()
    with rasterio.open(raster_path) as source:
        array = source.read(1)
        pixel_size = abs(float(source.transform.a))
        common_factor = 3
        common_pixel_size = pixel_size * common_factor
        common_transform = source.transform * Affine.scale(common_factor, common_factor)
        common_height = math.ceil(source.height / common_factor)
        common_width = math.ceil(source.width / common_factor)
        common_array = np.zeros((common_height, common_width), dtype=np.uint8)
        reproject(
            source=array,
            destination=common_array,
            src_transform=source.transform,
            src_crs=source.crs,
            src_nodata=0,
            dst_transform=common_transform,
            dst_crs=source.crs,
            dst_nodata=0,
            resampling=Resampling.mode,
        )
        records: list[dict[str, object]] = []
        for row in subset.itertuples(index=False):
            r0, r1, c0, c1 = raster_window_indices(
                float(row.x_min), float(row.y_min), source.transform, array.shape
            )
            values = array[r0:r1, c0:c1]
            metrics = landscape_metrics(values, pixel_size)
            cr0, cr1, cc0, cc1 = raster_window_indices(
                float(row.x_min), float(row.y_min), common_transform, common_array.shape
            )
            common_values = common_array[cr0:cr1, cc0:cc1]
            common_metrics = add_suffix(
                landscape_metrics(common_values, common_pixel_size), "_90m"
            )
            records.append(
                {
                    "grid_id": row.grid_id,
                    "year": year,
                    "province_area_ratio": float(row.province_area_ratio),
                    "county_code": str(row.county_code),
                    "county_name": str(row.county_name),
                    **metrics,
                    **common_metrics,
                }
            )
        del array
        del common_array

    metrics = pd.DataFrame(records)
    fractions = official_fractions(year, subset["grid_id"].tolist())
    result = metrics.merge(fractions, on="grid_id", how="left", validate="one_to_one")
    fraction_values = result[CLASS_COLUMNS].to_numpy(dtype=float)
    fraction_sum = fraction_values.sum(axis=1)
    positive = fraction_values > 0
    entropy = -np.sum(np.where(positive, fraction_values * np.log(fraction_values + 1e-12), 0.0), axis=1) / np.log(8)
    entropy[fraction_sum <= 0] = np.nan
    natural_columns = [f"class_{code}_fraction" for code in NATURAL_CLASS_CODES]
    result["ecological_land_ratio"] = result[natural_columns].sum(axis=1)
    result["shannon_diversity_normalized"] = entropy
    result["impervious_fraction"] = result["class_8_fraction"]
    dominant = np.argmax(fraction_values, axis=1) + 1
    dominant[fraction_sum <= 0] = 0
    result["dominant_class_code"] = dominant
    result["measurement_source_break"] = year == 2025
    result["landscape_metric_definition"] = "30m_within_1km_window_4_neighbor_grid_boundary_truncated"
    return result


def build_temporal_metrics(panel: pd.DataFrame) -> pd.DataFrame:
    grid_ids = panel["grid_id"].drop_duplicates().tolist()
    temporal = pd.DataFrame({"grid_id": grid_ids})
    years = np.array(YEARS, dtype=float)
    centered_years = years - years.mean()
    slope_denominator = float(np.sum(centered_years**2))

    for field in [
        "ecological_land_ratio",
        "shannon_diversity_normalized",
        "impervious_fraction",
        "patch_density_per_100ha",
        "mean_patch_area_ha",
        "largest_patch_index",
        "aggregation_index",
        "connectivity_proxy",
        "class_boundary_edge_density_m_km2",
        "patch_density_per_100ha_90m",
        "mean_patch_area_ha_90m",
        "largest_patch_index_90m",
        "aggregation_index_90m",
        "connectivity_proxy_90m",
        "class_boundary_edge_density_m_km2_90m",
    ]:
        wide = panel.pivot(index="grid_id", columns="year", values=field).reindex(index=grid_ids, columns=YEARS)
        values = wide.to_numpy(dtype=float)
        valid_all = np.isfinite(values).all(axis=1)
        finite = np.isfinite(values)
        valid_count = finite.sum(axis=1)
        mean = np.divide(
            np.nansum(values, axis=1),
            valid_count,
            out=np.full(len(values), np.nan),
            where=valid_count > 0,
        )
        centered = np.where(finite, values - mean[:, None], 0.0)
        sd = np.sqrt(
            np.divide(
                np.sum(centered**2, axis=1),
                valid_count,
                out=np.full(len(values), np.nan),
                where=valid_count > 0,
            )
        )
        cv = np.divide(sd, np.abs(mean), out=np.full_like(mean, np.nan), where=np.abs(mean) > 1e-12)
        slopes = np.full(len(values), np.nan)
        slopes[valid_all] = np.sum((values[valid_all] - values[valid_all].mean(axis=1, keepdims=True)) * centered_years, axis=1) / slope_denominator * 10.0
        temporal[f"{field}__four_period_mean"] = mean
        temporal[f"{field}__four_period_cv"] = cv
        temporal[f"{field}__trend_per_decade"] = slopes
        temporal[f"{field}__complete_four_period"] = valid_all
        if field in {"ecological_land_ratio", "shannon_diversity_normalized", "impervious_fraction"}:
            preceding_changes = np.abs(np.diff(values[:, :3], axis=1)) / 10.0
            preceding_finite = np.isfinite(preceding_changes)
            change_pre = np.where(
                preceding_finite.any(axis=1),
                np.max(np.where(preceding_finite, preceding_changes, -np.inf), axis=1),
                np.nan,
            )
            change_2020_2025 = np.abs(values[:, 3] - values[:, 2]) / 5.0
            ratio = np.divide(
                change_2020_2025,
                change_pre,
                out=np.full_like(change_2020_2025, np.nan),
                where=change_pre > 1e-12,
            )
            temporal[f"{field}__source_break_rate_ratio"] = ratio

    fraction_panel = {
        year: panel[panel["year"].eq(year)].set_index("grid_id")[CLASS_COLUMNS].reindex(grid_ids).to_numpy(dtype=float)
        for year in YEARS
    }
    composition_distance = 0.5 * np.abs(fraction_panel[2025] - fraction_panel[2000]).sum(axis=1)
    temporal["composition_stability_2000_2025"] = np.clip(1.0 - composition_distance, 0.0, 1.0)
    temporal["classification_source_break_note"] = "2000/2010/2020=GlobeLand30;2025=candidate_v3;trend must report source break sensitivity"
    return temporal


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="Only for a smoke test; omit for the full 53,140 grids")
    global PROJECT_ROOT, OUTPUT, RASTERS
    parser.add_argument("--project-root", type=Path, required=True,
                        help="Directory containing the independently obtained frozen inputs")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    PROJECT_ROOT = args.project_root.resolve()
    OUTPUT = args.output.resolve()
    RASTERS = {year: PROJECT_ROOT / path for year, path in RASTERS.items()}
    OUTPUT.mkdir(parents=True, exist_ok=True)

    grid_path = PROJECT_ROOT / "spatial" / "grid_1km_nx_v2.gpkg"
    grid = pyogrio.read_dataframe(
        grid_path,
        layer="grid_1km_nx",
        columns=["grid_id", "x_min", "y_min", "province_area_ratio", "county_code", "county_name"],
        read_geometry=False,
    )
    grid = grid.sort_values("grid_id", kind="stable").reset_index(drop=True)
    if args.limit:
        grid = grid.head(args.limit).copy()

    frames = []
    for year in YEARS:
        print(f"Calculating landscape metrics for {year}: grids={len(grid):,}", flush=True)
        frames.append(calculate_year(year, grid, None))
    panel = pd.concat(frames, ignore_index=True)
    panel = panel.sort_values(["grid_id", "year"], kind="stable").reset_index(drop=True)
    temporal = build_temporal_metrics(panel)

    suffix = "_smoke" if args.limit else ""
    panel_path = OUTPUT / f"classification_landscape_panel_2000_2010_2020_2025_v1{suffix}.parquet"
    temporal_path = OUTPUT / f"classification_temporal_metrics_1km_v1{suffix}.parquet"
    panel.to_parquet(panel_path, index=False)
    temporal.to_parquet(temporal_path, index=False)

    summary = (
        panel.groupby("year", as_index=False)
        .agg(
            grid_count=("grid_id", "nunique"),
            landscape_valid_count=("patch_density_per_100ha", "count"),
            mean_valid_pixel_area_ha=("valid_pixel_area_ha", "mean"),
            ecological_land_ratio_mean=("ecological_land_ratio", "mean"),
            shannon_diversity_mean=("shannon_diversity_normalized", "mean"),
            patch_density_mean=("patch_density_per_100ha", "mean"),
            largest_patch_index_mean=("largest_patch_index", "mean"),
            aggregation_index_mean=("aggregation_index", "mean"),
            connectivity_proxy_mean=("connectivity_proxy", "mean"),
            patch_density_90m_mean=("patch_density_per_100ha_90m", "mean"),
            largest_patch_index_90m_mean=("largest_patch_index_90m", "mean"),
            aggregation_index_90m_mean=("aggregation_index_90m", "mean"),
            connectivity_proxy_90m_mean=("connectivity_proxy_90m", "mean"),
        )
    )
    summary.to_csv(OUTPUT / f"classification_landscape_panel_summary_v1{suffix}.csv", index=False, encoding="utf-8", lineterminator="\n")

    input_files = [grid_path, *RASTERS.values()]
    status = {
        "step": "38A",
        "status": "SMOKE_PASS" if args.limit else "PASS",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "grid_count": int(panel["grid_id"].nunique()),
        "year_count": int(panel["year"].nunique()),
        "panel_rows": int(len(panel)),
        "temporal_rows": int(len(temporal)),
        "years": YEARS,
        "landscape_definition": "Native 30m and common-grain 90m modal pixels within each fixed 1km grid; four-neighbor patches; grid-border patches are truncated",
        "common_comparison_grain_m": 90,
        "source_break": "2000/2010/2020 GlobeLand30 versus 2025 candidate_v3",
        "input_sha256": {str(path.relative_to(PROJECT_ROOT)).replace("\\", "/"): sha256_file(path) for path in input_files},
    }
    (OUTPUT / f"stage38a_landscape_timeseries_status_v1{suffix}.json").write_text(
        json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(status, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
