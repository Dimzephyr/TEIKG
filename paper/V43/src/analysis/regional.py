"""Recompute numerical measurability and spatial sensitivity from the published TEIKG v1.0.0 grid.

Usage:
    python regional.py --release PATH_TO_TEIKG_v1.0.0 --out outputs --lists outputs/sel_lists.csv
    python regional.py --release PATH_TO_TEIKG_v1.0.0 --out outputs   # archived reference lists only
The input archive is read only. No GIS, network connection or non-public inputs are required.
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd


FOCAL = {"Grassland": 2, "Cropland": 3, "River": 5}
ALL_ECOSYSTEMS = {"forest", "grassland", "cropland", "wetland", "river", "lake", "desert", "urban"}
DOMAINS = ("health", "service_physical", "service_monetary")
THRESHOLDS = (90, 95, 99)
ROUTES = {
    "A_existing_grid": "grid",
    "B_local_class_fraction": "grid",
    "B_local_landscape_derived": "grid",
    "B_local_temporal_derived": "grid",
    "A_existing_grid_proxy": "proxy",
    "C_composite_proxy_not_independent": "proxy",
    "C_shared_proxy_not_independent": "proxy",
    "M_monetary_scenario": "monetary",
    "D_not_available": "unavailable",
}
FROZEN_COUNTS = {"archive_frequency": (12, 16, 10), "archive_teikg": (20, 20, 17)}
FIG7C = {"archive_frequency": ((0, 10, 2, 10), (0, 14, 2, 6), (2, 6, 2, 12)),
         "archive_teikg": ((5, 13, 2, 2), (5, 13, 2, 2), (5, 10, 2, 5))}


def read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig", float_precision="round_trip", low_memory=False)


def require(test: bool, message: str):
    if not test:
        raise ValueError(message)


def emit(df: pd.DataFrame, out: Path, name: str):
    # Replace only files belonging to this analysis, after buffering the complete CSV.
    target = out / f"reg_{name}.csv"
    temporary = target.with_suffix(".partial")
    df.to_csv(temporary, index=False, encoding="utf-8-sig")
    temporary.replace(target)


def normalize_scope(value: str) -> frozenset[str]:
    labels = frozenset(s.lower().strip().replace("farmland", "cropland") for s in value.split(";"))
    require(bool(labels) and (labels == {"all"} or labels <= ALL_ECOSYSTEMS), f"Invalid scope {value}")
    return labels


def indexed(path: Path, key: str) -> pd.DataFrame:
    data = read(path)
    require(data[key].notna().all() and data[key].is_unique, f"Invalid {key} in {path.name}")
    return data.set_index(key)


def load_grid(release: Path):
    folder = release / "04_Ningxia_Regional_Data"
    grid = indexed(folder / "ningxia_1km_grid.csv", "grid_id")
    classes = indexed(folder / "ningxia_ecosystem_classes.csv", "grid_id")
    raw = indexed(folder / "indicator_values_2025.csv", "grid_id")
    proxy = indexed(folder / "proxy_estimates.csv", "grid_id")
    catalog = indexed(folder / "indicator_field_dictionary.csv", "indicator_id")
    frozen = indexed(folder / "indicator_measurability.csv", "indicator_id")
    for tab in (classes, raw, proxy):
        require(set(tab.index) == set(grid.index), "Grid keys differ between regional inputs")
    classes, raw, proxy = (tab.loc[grid.index] for tab in (classes, raw, proxy))
    require(set(raw.columns) == set(catalog.index) == set(frozen.index), "Indicator keys differ")
    require(set(proxy) == set(catalog.index[catalog.proxy_estimate.eq(1)]), "Proxy field list differs")
    require(proxy.equals(raw.loc[:, proxy.columns]), "Proxy subset differs from published values")
    classes["ecosystem_code"] = classes.ecosystem_code.replace({"farmland": "cropland"})
    require(set(classes.ecosystem_code) == ALL_ECOSYSTEMS, "Unexpected dominant classes")
    area = grid.analysis_area_ha
    require(area.notna().all() and area.gt(0).all(), "Invalid cell footprint")
    common = area.ge(25)
    require(common.equals(grid.eligible_25ha.eq(1)), "Published area and minimum-area flag differ")
    require(len(raw) == 53140 and int(common.sum()) == 52375 and len(catalog) == 59,
            "Unexpected TEIKG v1.0.0 grid or indicator dimensions")
    for eco, code in FOCAL.items():
        require(classes.dominant_class_code.eq(code).equals(classes.ecosystem_code.eq(eco.lower())),
                f"Dominant class names and codes differ for {eco}")
    catalog["fig7c_route"] = catalog.measurement_grade.map(ROUTES)
    require(catalog.fig7c_route.notna().all() and set(catalog.indicator_domain) == set(DOMAINS),
            "Unrecognized measurement route or indicator domain")
    require(catalog.proxy_estimate.isin([0, 1]).all(), "Invalid proxy flags")
    return grid, classes, raw.replace([np.inf, -np.inf], np.nan), catalog, frozen, common


def calculate_scopes(grid, classes, values, catalog, frozen, common):
    area = grid.analysis_area_ha
    dominant = {e: common & classes.ecosystem_code.eq(e.lower()) for e in FOCAL}
    fracs = {e: classes[f"class_{c}_fraction"] for e, c in FOCAL.items()}
    river_half = dominant["River"] & fracs["River"].ge(.5)
    rows, geo = [], []
    for eco in FOCAL:
        fracarea = area * fracs[eco]
        full_focal_area = float(fracarea[common].sum())
        geographic = {"region_eligible": common, "dominant": dominant[eco]}
        if eco == "River":
            geographic["river_half"] = river_half
        for label, mask in geographic.items():
            classified_area = float(fracarea[mask].sum())
            geo.append(dict(ecosystem=eco, area=label, grid_cells=int(mask.sum()),
                            footprint_ha=float(area[mask].sum()), classified_focal_ha=classified_area,
                            percent_of_eligible_focal_area=100 * classified_area / full_focal_area))
        for indicator, meta in catalog.iterrows():
            scope = normalize_scope(meta.ecosystem_scope)
            applies = bool("all" in scope or eco.lower() in scope)
            archived_mask = common if "all" in scope else common & classes.ecosystem_code.isin(scope)
            masks = {"archived_scope": archived_mask, "dominant": dominant[eco]}
            if eco == "River":
                masks["river_half"] = river_half
            for label, mask in masks.items():
                # Masks give counts of physical cells. Out-of-scope candidates remain ineligible
                # even where the raw grid happens to contain finite values.
                finite = mask & values[indicator].notna()
                cells, nfinite = int(mask.sum()), int(finite.sum())
                unique = int(values.loc[finite, indicator].nunique())
                coverage = nfinite / cells if cells else np.nan
                if label == "archived_scope":
                    record = frozen.loc[indicator]
                    require((cells, nfinite, unique) == (record.eligible_grid_count, record.finite_grid_count,
                                                          record.unique_value_count),
                            f"Archived cell/finite/distinct counts differ for {indicator}")
                    require(np.isclose(coverage, record.effective_spatial_coverage, atol=5.01e-9, rtol=0),
                            f"Archived coverage differs for {indicator}")
                    require((coverage >= .95 and unique >= 2) == (record.measurement_status == "measurable"),
                            f"Archived status differs for {indicator}")
                row = dict(ecosystem=eco, indicator_id=indicator, indicator=meta.indicator_name_en,
                           area=label, vocabulary_scope=meta.ecosystem_scope, applicable=int(applies),
                           n_cells=cells, finite_cells=nfinite, distinct_finite=unique, coverage=coverage,
                           footprint_ha=float(area[mask].sum()), finite_footprint_ha=float(area[finite].sum()),
                           classified_focal_ha=float(fracarea[mask].sum()),
                           finite_classified_focal_ha=float(fracarea[finite].sum()),
                           domain=meta.indicator_domain, fig7c_route=meta.fig7c_route,
                           proxy_estimate=int(meta.proxy_estimate), evidence_type=meta.evidence_type_2025,
                           direct_field_observation=int(meta.direct_field_observation),
                           duplicate_with="" if pd.isna(meta.exact_duplicate_with) else meta.exact_duplicate_with)
                for cut in THRESHOLDS:
                    row[f"pass{cut}"] = int(applies and cells > 0 and nfinite * 100 >= cut * cells and unique >= 2)
                rows.append(row)
    return pd.DataFrame(rows), pd.DataFrame(geo), dominant["River"], river_half


def make_availability(scoped):
    keys = ["ecosystem", "indicator_id"]
    summary = None
    for area, prefix in (("archived_scope", ""), ("dominant", "dominant_"), ("river_half", "river_half_")):
        df = scoped.loc[scoped.area.eq(area)].copy().set_index(keys)
        strict = df.pass95.eq(1) & df.proxy_estimate.eq(0) & df.domain.ne("service_monetary")
        part = pd.DataFrame({prefix+"measurable": df.pass95, prefix+"restricted": strict.astype(int)})
        if summary is None:
            part["scope_applies"] = df.applicable
            part["proxy_estimate"] = df.proxy_estimate
            part["domain"] = df.domain
            summary = part
        else:
            summary = summary.join(part)
    return summary.reset_index()


def salinity_checks(grid, classes, values, masks):
    records = []
    x = values["IND-H-041"]
    for label, mask in zip(("dominant", "river_half"), masks):
        for treat_zero in (False, True):
            used = mask & x.notna() & (~x.eq(0) if treat_zero else True)
            n = int(mask.sum())
            finite, distinct = int(used.sum()), int(x[used].nunique())
            row = dict(ecosystem="River", area=label, indicator_id="IND-H-041",
                       treatment="zero_as_missing" if treat_zero else "published",
                       n_cells=n, zero_values=int(x[mask].eq(0).sum()), finite_cells=finite,
                       distinct_finite=distinct, coverage=finite/n,
                       finite_footprint_ha=float(grid.analysis_area_ha[used].sum()),
                       finite_classified_river_ha=float((grid.analysis_area_ha*classes.class_5_fraction)[used].sum()))
            for cut in THRESHOLDS:
                row[f"pass{cut}"] = int(100*finite >= cut*n and distinct>=2)
            records.append(row)
    return pd.DataFrame(records)


def supply_totals(grid, classes, values, common):
    """Convert the archived cropland-based capacity density to tonnes over stated footprints."""
    area = grid.analysis_area_ha
    rate = values["IND-S-001"]
    rows = []
    for label, mask in {"full_grid":pd.Series(True, index=area.index), "eligible_region":common,
                        "eligible_cropland_dominant":common & classes.ecosystem_code.eq("cropland")}.items():
        finite = mask & rate.notna()
        rows.append(dict(area=label, grid_cells=int(mask.sum()), finite_cells=int(finite.sum()),
                         footprint_ha=float(area[mask].sum()),
                         classified_cropland_ha=float((area*classes.class_3_fraction)[mask].sum()),
                         grain_equivalent_capacity_t=float((area[finite]*rate[finite]).sum()/1000),
                         baseline_grain_yield_kg_per_ha=5508.689))
    return pd.DataFrame(rows)

def grassland_cover(grid, classes, values, catalog, common):
    """Compare the published 1 km FVC with Ningxia's 2025 aggregate comprehensive grassland cover."""
    indicator = "IND-H-002"
    meta = catalog.loc[indicator]
    require(meta.analysis_field == "fvc_class_proxy" and meta.operational_unit == "fraction" and
            meta.source_ids == "S2;LC25" and int(meta.proxy_estimate) == 1, "Unexpected FVC definition")
    x = values[indicator]
    require(x.dropna().between(0, 1).all(), "FVC outside the published fractional range")
    fraction = classes.class_2_fraction
    area = grid.analysis_area_ha
    masks = {"dominant": classes.ecosystem_code.eq("grassland"), "grass_fraction_ge_50pct": fraction.ge(.50),
             "grass_fraction_ge_90pct": fraction.ge(.90), "grass_fraction_positive": fraction.gt(0)}
    scope = normalize_scope(meta.ecosystem_scope)
    published_year = 2025
    reported_cover_pct = 57.0
    rows = []
    for label, geographic in masks.items():
        within = common & geographic
        finite = within & x.notna()
        y = 100 * x[finite]
        grass_area = area* fraction
        weights = {"equal_cell": np.ones(len(y)), "grid_area": area[finite],
                   "classified_grass_area": grass_area[finite]}
        quartiles = y.quantile([.25, .50, .75])
        for weight_name, w in weights.items():
            mean = float(np.average(y, weights=w))
            rows.append(dict(indicator_id=indicator, year=published_year, area=label, weighting=weight_name,
                             grid_cells=int(within.sum()), finite_cells=len(y),
                             dominant_cells_outside_indicator_scope=int((within & ~classes.ecosystem_code.isin(scope)).sum()),
                             grid_footprint_ha=float(area[within].sum()), classified_grass_area_ha=float(grass_area[within].sum()),
                             finite_grid_footprint_ha=float(area[finite].sum()), finite_classified_grass_area_ha=float(grass_area[finite].sum()),
                             fvc_mean_pct=mean, unweighted_cell_q25_pct=quartiles[.25],
                             unweighted_cell_q50_pct=quartiles[.50], unweighted_cell_q75_pct=quartiles[.75],
                             reference_cover_pct=reported_cover_pct, model_minus_reference_pp=mean-reported_cover_pct,
                             reference_definition="End-2025 regional comprehensive grassland vegetation cover",
                             reference_source="Ningxia Daily, 2026-02-06, via People's Daily Online",
                             reference_url="https://nx.people.com.cn/n2/2026/0206/c192482-41495054.html",
                             regional_field=meta.analysis_field, input_unit=meta.operational_unit,
                             project_grain="Mean of 30 m samples in 1 km cells with >=25 ha analyzed area",
                             project_composite="May-September 2025 Sentinel-2 median reflectance, NDVI rescaled by regional P5/P95",
                             fallback="Masked FVC pixels assigned a land-cover default (grass=0.45); pre-fill pixel counts unavailable"))
    return pd.DataFrame(rows)


def archived_lists(release, scoped):
    original = read(release / "03_Indicator_Selection" / "indicator_comparison.csv")
    data = original.rename(columns={"ecosystem_code": "ecosystem", "entity_id": "indicator_id"}).copy()
    data["ecosystem"] = data.ecosystem.str.title()
    data["method"] = data.method.map({"graph": "archive_teikg", "frequency": "archive_frequency"})
    require(data.method.notna().all(), "Unrecognized archived method")
    verified = data.merge(scoped[scoped.area.eq("archived_scope")], on=["ecosystem", "indicator_id"],
                          validate="many_to_one", how="left")
    require(len(data) == 132 and verified.pass95.notna().all(), "Archived membership could not be joined")
    require(verified.measurement_route.eq(verified.fig7c_route).all(), "Figure 7c per-indicator routes differ")
    require(verified.measurable.eq(verified.pass95.astype(bool)).all(), "Original list measurability differs")
    for method, counts in FROZEN_COUNTS.items():
        for j, (eco, count) in enumerate(zip(FOCAL, counts)):
            selected = verified[verified.method.eq(method) & verified.ecosystem.eq(eco)]
            route_counts = Counter(selected.fig7c_route)
            require(len(selected) == 22 and selected.pass95.sum() == count, f"Original counts differ: {eco}, {method}")
            require(tuple(route_counts[k] for k in ("grid", "proxy", "monetary", "unavailable")) == FIG7C[method][j],
                    f"Figure 7c counts differ: {eco}, {method}")
    verified["archived_nonproxy_nonmonetary"] = (
        verified.pass95.eq(1) & verified.proxy_estimate.eq(0) & verified.domain.ne("service_monetary")).astype(int)
    crosswalk_cols = ["method", "ecosystem", "indicator_id", "indicator", "domain", "fig7c_route", "proxy_estimate",
                      "direct_field_observation", "pass95", "archived_nonproxy_nonmonetary"]
    return verified[crosswalk_cols].sort_values(["method", "ecosystem", "indicator_id"])


def validate_lists(data, catalog):
    keys = ["method", "ecosystem", "indicator_id"]
    require(set(keys) <= set(data), "Lists require method, ecosystem, and indicator_id")
    data = data[keys].copy()
    require(not data.empty and data.notna().all().all() and not data.duplicated().any(), "Missing or repeated list members")
    require(set(data.ecosystem) == set(FOCAL), "Unexpected ecosystem labels")
    require(set(data.indicator_id) <= set(catalog.index), "Unknown indicator in the lists")
    require(data.groupby("method").ecosystem.nunique().eq(3).all(), "Expected three ecosystem lists per method")
    checked = data.merge(catalog.indicator_domain, left_on="indicator_id", right_index=True, validate="many_to_one")
    quotas = checked.groupby(["method", "ecosystem", "indicator_domain"]).size().unstack(fill_value=0)
    require((quotas.reindex(columns=DOMAINS, fill_value=0) == [14,6,2]).all().all(), "Unexpected list domain quotas")
    return data


def list_outcomes(scoped, lists, catalog):
    lists = validate_lists(lists, catalog)
    joined = lists.merge(scoped, on=["ecosystem", "indicator_id"], how="left", validate="many_to_many")
    require(joined.area.notna().all() and joined.applicable.eq(1).all(), "Out-of-scope or unresolved selection")
    rows = []
    for (method, eco, area), block in joined.groupby(["method", "ecosystem", "area"], sort=True):
        original_denominators = sorted(block.n_cells.unique())
        base = dict(method=method, ecosystem=eco, area=area, selected=len(block),
                    eligible_cell_denominators="|".join(str(n) for n in original_denominators),
                    min_footprint_ha=block.footprint_ha.min(), max_footprint_ha=block.footprint_ha.max(),
                    min_classified_focal_ha=block.classified_focal_ha.min(), max_classified_focal_ha=block.classified_focal_ha.max())
        for cut in THRESHOLDS:
            qualifies = block[f"pass{cut}"].eq(1)
            restricted = qualifies & block.proxy_estimate.eq(0) & block.domain.ne("service_monetary")
            row = dict(**base, threshold_pct=cut, measurable=int(qualifies.sum()),
                       measurable_pct=100*qualifies.mean(), restricted=int(restricted.sum()),
                       restricted_pct=100*restricted.mean(),
                       direct_field_observation=int((qualifies & block.direct_field_observation.eq(1)).sum()))
            for domain in DOMAINS:
                row["measurable_" + domain] = int((qualifies & block.domain.eq(domain)).sum())
                row["restricted_" + domain] = int((restricted & block.domain.eq(domain)).sum())
            for route in ("grid", "proxy", "monetary", "unavailable"):
                row["fig7c_selected_" + route] = int(block.fig7c_route.eq(route).sum())
                row["fig7c_measurable_" + route] = int((qualifies & block.fig7c_route.eq(route)).sum())
            rows.append(row)
    return pd.DataFrame(rows)


def threshold_changes(scoped):
    local = scoped[scoped.applicable.eq(1)]
    out = []
    for (eco, indicator), block in local.groupby(["ecosystem", "indicator_id"]):
        for cut in THRESHOLDS:
            reference = block.loc[block.area.eq("archived_scope"), "pass95"].item()
            for row in block.itertuples(index=False):
                actual = getattr(row, f"pass{cut}")
                if reference != actual:
                    out.append(dict(ecosystem=eco, indicator_id=indicator, indicator=row.indicator,
                                    area=row.area, threshold_pct=cut, original_scope_pass95=reference,
                                    pass_in_scenario=actual, eligible_cells=row.n_cells,
                                    finite_cells=row.finite_cells, distinct_finite=row.distinct_finite,
                                    coverage=row.coverage))
    return pd.DataFrame(out)


def salinity_list_effects(lists, summary, salinity):
    """Carry the zero-as-missing perturbation into the corresponding river lists."""
    owns_salinity = set(lists.loc[lists.ecosystem.eq("River") & lists.indicator_id.eq("IND-H-041"), "method"])
    counts = summary.loc[summary.ecosystem.eq("River") & summary.area.isin(["dominant", "river_half"]),
                         ["method", "ecosystem", "area", "threshold_pct", "selected", "measurable", "restricted"]].copy()
    base = salinity[salinity.treatment.eq("published")].set_index("area")
    stressed = salinity[salinity.treatment.eq("zero_as_missing")].set_index("area")
    counts["includes_salinity_proxy"] = counts.method.isin(owns_salinity).astype(int)
    counts["delta_measurable"] = [int(row.includes_salinity_proxy) *
                                  (stressed.loc[row.area, f"pass{row.threshold_pct}"] -
                                   base.loc[row.area, f"pass{row.threshold_pct}"])
                                  for row in counts.itertuples(index=False)]
    counts["measurable_zero_as_missing"] = counts.measurable + counts.delta_measurable
    # H-041 is already excluded by the proxy restriction, so its missingness cannot alter this count.
    counts["restricted_zero_as_missing"] = counts.restricted
    return counts


def evaluate(release, out, list_file=None):
    out.mkdir(parents=True, exist_ok=True)
    grid, classes, values, catalog, frozen, common = load_grid(release)
    scoped, geography, river, river_half = calculate_scopes(grid, classes, values, catalog, frozen, common)
    availability = make_availability(scoped)
    original = archived_lists(release, scoped)
    reference = list_outcomes(scoped, original, catalog)
    tables = {"availability": availability, "scope_detail": scoped, "scope_areas": geography,
              "fig7c_crosswalk": original, "reference_summary": reference,
              "threshold_changes": threshold_changes(scoped),
              "salinity_zero": salinity_checks(grid, classes, values, [river, river_half]),
              "supply_aggregation": supply_totals(grid, classes, values, common),
              "external_fvc": grassland_cover(grid, classes, values, catalog, common)}
    if list_file is not None:
        selected = validate_lists(read(list_file), catalog)
        for tested, archive in (("M0", "archive_frequency"), ("M5", "archive_teikg")):
            if selected.method.eq(tested).any():
                actual = set(selected[selected.method.eq(tested)][["ecosystem", "indicator_id"]].itertuples(index=False, name=None))
                expected = set(original[original.method.eq(archive)][["ecosystem", "indicator_id"]].itertuples(index=False, name=None))
                require(actual == expected, f"{tested} membership differs from original {archive}")
        tables["list_summary"] = list_outcomes(scoped, selected, catalog)
        tables["salinity_list_effects"] = salinity_list_effects(selected, tables["list_summary"], tables["salinity_zero"])
    for name, table in tables.items():
        emit(table, out, name)
    return tables


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True, help="Extracted TEIKG release root")
    parser.add_argument("--out", "--output", type=Path, default=Path(__file__).resolve().parent / "outputs")
    parser.add_argument("--lists", type=Path, help="Optional 22-member lists from selection.py")
    args = parser.parse_args()
    tables = evaluate(args.release, args.out, args.lists)
    print(f"Verified {len(tables['fig7c_crosswalk'])} archived list memberships and "
          f"{len(tables['availability'])} ecosystem-indicator pairs.")
    if "list_summary" in tables:
        results = tables["list_summary"]
        print(f"Evaluated {results.method.nunique()} methods across {len(results)} threshold/area results.")


