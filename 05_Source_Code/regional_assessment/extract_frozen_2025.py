"""Join frozen regional products by grid ID and export the manuscript's per-cell analysis values."""
import argparse
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

LANDSCAPE = {
    "patch_density_per_100ha_90m": "s38_patch_density_90m",
    "mean_patch_area_ha_90m": "s38_mean_patch_area_90m",
    "largest_patch_index_90m": "s38_largest_patch_index_90m",
    "class_boundary_edge_density_m_km2_90m": "s38_edge_density_90m",
    "shannon_diversity_normalized": "s38_shannon_diversity",
    "aggregation_index_90m": "s38_aggregation_index_90m",
    "connectivity_proxy_90m": "s38_connectivity_proxy_90m",
    "impervious_fraction": "s38_impervious_fraction",
}
TEMPORAL = {
    "ecological_land_ratio__four_period_cv": "s38_ecological_land_cv",
    "ecological_land_ratio__trend_per_decade": "s38_ecological_land_trend",
}
SERVICE = ["product_supply_capacity", "water_supply_capacity", "water_conservation_capacity_haeq",
           "carbon_storage_tC", "carbon_sequestration_proxy_tC_year", "soil_retention_capacity_haeq",
           "habitat_quality_capacity", "esv_total_cny_year", "esv_unit_cny_ha_year"]
CLASSES = {1: "forest", 2: "grassland", 3: "cropland", 4: "wetland",
           5: "river", 6: "lake", 7: "desert", 8: "urban"}

def join_one(base, add):
    if set(base.grid_id) != set(add.grid_id):
        raise ValueError("An input has a different grid ID set")
    return base.merge(add, on="grid_id", how="left", sort=False, validate="one_to_one")

def build(stage_d, gee_csv, grid_gpkg, panel_path, metrics_path, dictionary, output):
    output.mkdir(parents=True, exist_ok=True)
    fields = pd.read_csv(dictionary, keep_default_na=False)
    health = pd.read_parquet(stage_d / "content1/health_indicator_stack_2025.parquet")
    service = pd.read_parquet(stage_d / "content2/service_indicator_stack_2025.parquet", columns=["grid_id"] + SERVICE)
    fractions = pd.read_parquet(stage_d / "content1/ecosystem_fraction_1km_2025.parquet")
    ndvi = pd.read_csv(gee_csv, usecols=["grid_id","ndvi_p75_grass_desert"], float_precision="round_trip")
    ndvi = ndvi.rename(columns={"ndvi_p75_grass_desert": "s38_ndvi_p75"})
    annual = pd.read_parquet(panel_path, columns=["grid_id", "year", *LANDSCAPE])
    annual = annual.loc[annual.year.eq(2025)].drop(columns="year").rename(columns=LANDSCAPE)
    temporal = pd.read_parquet(metrics_path, columns=["grid_id", *TEMPORAL]).rename(columns=TEMPORAL)
    wide = health
    for addition in (service, ndvi, annual, temporal):
        wide = join_one(wide, addition)
    wide["s38_ecological_risk_proxy"] = wide.human_pressure_proxy * (1.0 - wide.habitat_quality_class_proxy)

    with sqlite3.connect(grid_gpkg.resolve().as_uri()+"?mode=ro", uri=True) as db:
        table, crs = db.execute("SELECT table_name, srs_id FROM gpkg_contents WHERE data_type='features'").fetchone()
        if (table, crs) != ("grid_1km_nx", 32648):
            raise ValueError("Expected the manuscript UTM zone 48N grid")
        grid = pd.read_sql_query("SELECT grid_id, row_idx, col_idx, x_center, y_center FROM grid_1km_nx", db)
    grid = join_one(health[["grid_id","analysis_area_ha"]], grid)
    grid["grid_key"] = pd.factorize(grid.grid_id, sort=True)[0] + 1
    grid["analysis_row"] = np.arange(1, len(grid)+1)
    grid["eligible_25ha"] = grid.analysis_area_ha.ge(25).astype(int)
    assert len(grid)==53140 and grid.eligible_25ha.sum()==52375
    assert (grid.x_center % 1000 == 500).all() and (grid.y_center % 1000 == 500).all()
    grid.to_csv(output / "ningxia_1km_grid.csv", index=False)
    fractions = join_one(grid[["grid_id"]], fractions)
    frac_cols = [f"class_{i}_fraction" for i in CLASSES]
    eco = fractions[["grid_id","dominant_class_code",*frac_cols]].copy()
    eco["ecosystem_code"] = eco.dominant_class_code.map(CLASSES)
    eco.to_csv(output / "ningxia_ecosystem_classes.csv",index=False)

    values = pd.DataFrame({"grid_id": wide.grid_id})
    for item in fields.itertuples(index=False):
        if item.cell_value_release == "published":
            values[item.indicator_id] = pd.to_numeric(wide[item.analysis_field],errors="raise").astype("float64")
        elif item.cell_value_release == "unavailable_in_frozen_model":
            values[item.indicator_id] = np.nan
        else:
            raise ValueError(item.cell_value_release)
    values.to_csv(output / "indicator_values_2025.csv", index=False)
    proxies = fields.loc[fields.proxy_estimate.eq(1), "indicator_id"].tolist()
    values[["grid_id",*proxies]].to_csv(output / "proxy_estimates.csv", index=False)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("stage-d","gee-csv","grid-gpkg","panel-path","metrics-path","dictionary","output"):
        parser.add_argument("--"+arg,type=Path,required=True)
    build(**vars(parser.parse_args()))

