"""Reproduce the inventory, river checks and six list summaries from the released cell values."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd

def read(path):
    return pd.read_csv(path, float_precision="round_trip")

def verify(base, comparisons):
    grid = read(base / "ningxia_1km_grid.csv").set_index("grid_id")
    ec = read(base / "ningxia_ecosystem_classes.csv").set_index("grid_id").reindex(grid.index)
    v = read(base / "indicator_values_2025.csv").set_index("grid_id").reindex(grid.index)
    p = read(base / "proxy_estimates.csv").set_index("grid_id").reindex(grid.index)
    catalog = read(base / "indicator_field_dictionary.csv").set_index("indicator_id")
    hist = read(base / "indicator_measurability.csv").set_index("indicator_id")
    if not grid.index.is_unique or len(grid) != 53140 or set(v) != set(hist.index):
        raise ValueError("Grid or indicator identifiers disagree with the manuscript inventory")
    for name in p:
        np.testing.assert_array_equal(v[name].to_numpy(),p[name].to_numpy())
    assert set(p) == set(catalog.index[catalog.proxy_estimate.eq(1)])
    common = grid.eligible_25ha.eq(1)
    assert common.equals(grid.analysis_area_ha.ge(25)) and common.sum() == 52375
    scored = {}
    for ind, definition in catalog.iterrows():
        scope = definition.ecosystem_scope.replace("farmland","cropland").split(";")
        mask = common if "all" in scope else common & ec.ecosystem_code.isin(scope)
        numeric = v.loc[mask, ind].replace([np.inf,-np.inf],np.nan).dropna()
        n, m = len(numeric), int(mask.sum())
        # A field with values but <95% coverage or <=1 distinct value is conditionally measurable.
        predicted = ("measurable" if n / max(1,m) >= .95 and numeric.nunique() > 1
                     else "conditional_measurement" if n else "not_currently_available")
        row = hist.loc[ind]
        assert predicted == row.measurement_status and n == row.finite_grid_count and m == row.eligible_grid_count, (ind,m,n,predicted)
        assert numeric.nunique() == row.unique_value_count, ind
        np.testing.assert_allclose(n/max(1,m), row.effective_spatial_coverage,rtol=0,atol=5.1e-9)
        scored[ind] = predicted=="measurable"
    lists = read(comparisons)
    idx = next(x for x in ("entity_id","indicator_id") if x in lists)
    lists["computed_from_cells"] = lists[idx].map(scored)
    assert not lists.computed_from_cells.isna().any()
    m_counts = lists.groupby(["method","ecosystem_code"]).computed_from_cells.agg(["size","sum"])
    assert len(m_counts)==6 and (m_counts["size"]==22).all()
    expected = {"graph":{"grassland":20,"cropland":20,"river":17},"frequency":{"grassland":12,"cropland":16,"river":10}}
    for method, mapping in expected.items():
        for ecosystem,count in mapping.items():assert m_counts.loc[(method,ecosystem),"sum"] == count
    river = common & ec.dominant_class_code.eq(5)
    river_area = grid.analysis_area_ha * ec.class_5_fraction
    river_percent = float(100*river_area[river].sum()/river_area[common].sum())
    salinity = v.loc[river,"IND-H-041"]
    assert len(salinity)==175 and salinity.notna().sum()==175 and (salinity==0).sum()==4
    assert (ec.loc[river,"class_5_fraction"]>=.5).sum()==35 and abs(river_percent-15.928845271972735)<1e-10
    for i,j in [("IND-H-008","IND-S-009"),("IND-H-033","IND-H-035")]:
        np.testing.assert_array_equal(v.loc[common,i],v.loc[common,j])
    return {"grid_count":len(grid),"eligible_grid_count":int(common.sum()),"candidate_count":len(scored),
            "measurable_count":sum(scored.values()),"unavailable_count":sum(not b for b in scored.values()),
            "list_measurable_counts":expected,"river_dominant_cells":len(salinity),
            "river_area_share_percent":river_percent,"river_salinity_nonzero_cells":int((salinity!=0).sum()),
            "grid_level_duplicate_pairs":[["IND-H-008","IND-S-009"],["IND-H-033","IND-H-035"]]}

if __name__=="__main__":
    root=Path(__file__).resolve().parents[2]
    q=argparse.ArgumentParser(description=__doc__)
    q.add_argument("--data",type=Path,default=root/"04_Ningxia_Regional_Data")
    q.add_argument("--comparison",type=Path,default=root/"03_Indicator_Selection/indicator_comparison.csv")
    args=q.parse_args()
    print(json.dumps(verify(args.data,args.comparison),indent=2))

