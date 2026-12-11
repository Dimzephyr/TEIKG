"""TEIKG public selection engine. Upstream historical SHA-256: bc82bf736bbb8e0ff7406985d1b80cc9da0991b84111047d19ea1e057bb3e9b1.

The count, score, threshold, random-weight and selection operations retain the
frozen engine order. Public document/claim keys replace internal identifiers.
The private source-text spot-check and delivery/report code are omitted.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

RANDOM_SEED = 20260801
N_WEIGHT_DRAWS = 5000
WEIGHT_DIRICHLET_ALPHA = 20.0

CORE_CLAIM_TYPES = {"used", "calculated", "validated", "selected", "defined"}
CLAIM_TYPES = ["mentioned", "used", "calculated", "validated", "selected", "defined", "limited"]
SCORE_COLUMNS = [
    "literature_support_score_0_2",
    "regional_transfer_score_0_2",
    "data_availability_score_0_2",
    "temporal_continuity_score_0_2",
    "spatial_scale_match_score_0_2",
    "validation_feasibility_score_0_2",
]

ECOSYSTEM_ORDER = ["forest", "grassland", "cropland", "wetland", "river", "lake", "desert", "urban"]
ECOSYSTEM_CN = {
    "forest": "森林",
    "grassland": "草原",
    "cropland": "农田",
    "wetland": "湿地",
    "river": "河流",
    "lake": "湖泊",
    "desert": "荒漠",
    "urban": "城市",
}
CN_TO_ECOSYSTEM = {value: key for key, value in ECOSYSTEM_CN.items()}
SCOPE_ALIASES = {"farmland": "cropland"}


def normalize_scope(raw: str) -> list[str]:
    values = []
    for value in str(raw).split(";"):
        value = value.strip().lower()
        if not value:
            continue
        values.append(SCOPE_ALIASES.get(value, value))
    return values


def indicator_domain(kind: str) -> str:
    if kind in {"health_basic", "pressure_or_driver"}:
        return "health"
    if kind == "service_physical":
        return "service_physical"
    if kind == "service_monetary":
        return "service_monetary"
    return "validation"


def score_temporal_continuity(hints: str) -> int:
    text = str(hints).lower()
    continuous_terms = [
        "land cover",
        "ndvi",
        "sentinel",
        "landsat",
        "modis",
        "era5",
        "precipitation",
        "temperature",
        "evapotranspiration",
        "npp",
        "lst",
        "night light",
        "viirs",
        "time series",
        "runoff",
        "remote sensing",
        "population grid",
        "roads",
    ]
    conditional_terms = [
        "field",
        "monitoring",
        "survey",
        "statistics",
        "soil data",
        "soil survey",
        "hydrological station",
        "streamflow",
        "poi",
        "grain price",
        "equivalent table",
        "carbon density",
        "carbon price",
        "value coefficient",
        "air quality",
        "barrier data",
    ]
    if any(term in text for term in continuous_terms):
        return 2
    if any(term in text for term in conditional_terms):
        return 1
    return 0


def score_spatial_scale(hints: str) -> int:
    text = str(hints).lower()
    grid_terms = [
        "land cover",
        "ndvi",
        "sentinel",
        "landsat",
        "modis",
        "era5",
        "precipitation",
        "temperature",
        "evapotranspiration",
        "npp",
        "lst",
        "night light",
        "viirs",
        "remote sensing",
        "population grid",
        "roads",
        "threat layers",
        "resistance surface",
        "river network",
        "rusle",
        "watershed",
        "habitat quality",
        "service outputs",
    ]
    conditional_terms = [
        "field",
        "monitoring",
        "survey",
        "statistics",
        "soil data",
        "hydrological station",
        "streamflow",
        "poi",
        "grain price",
        "equivalent table",
        "carbon density",
        "carbon price",
        "air quality",
        "barrier data",
    ]
    if any(term in text for term in grid_terms):
        return 2
    if any(term in text for term in conditional_terms):
        return 1
    return 0


def log_saturation(values: pd.Series, denominator: pd.Series) -> pd.Series:
    den = denominator.astype(float).clip(lower=1.0)
    result = np.log1p(values.astype(float).clip(lower=0.0)) / np.log1p(den)
    return result.clip(lower=0.0, upper=1.0)


def nondominated_fronts(values: np.ndarray) -> np.ndarray:
    n = values.shape[0]
    fronts = np.zeros(n, dtype=int)
    remaining = set(range(n))
    front = 1
    while remaining:
        current: list[int] = []
        for i in sorted(remaining):
            dominated = False
            vi = values[i]
            for j in remaining:
                if i == j:
                    continue
                vj = values[j]
                if np.all(vj >= vi) and np.any(vj > vi):
                    dominated = True
                    break
            if not dominated:
                current.append(i)
        if not current:
            current = sorted(remaining)
        for i in current:
            fronts[i] = front
            remaining.remove(i)
        front += 1
    return fronts


def unique_document_counts(frame: pd.DataFrame, mask: pd.Series, name: str) -> pd.DataFrame:
    keys = ["entity_id", "ecosystem_code"]
    return (
        frame.loc[mask]
        .groupby(keys, as_index=False)["canonical_document_id"]
        .nunique()
        .rename(columns={"canonical_document_id": name})
    )


def merge_metric(base: pd.DataFrame, metric: pd.DataFrame) -> pd.DataFrame:
    return base.merge(metric, on=["entity_id", "ecosystem_code"], how="left")


def build_matrix(documents, claims, config):
    def read(name):
        return pd.read_csv(config / (name + ".csv"), dtype=str, keep_default_na=False)

    lexicon = read("indicator_lexicon")
    readiness = read("indicator_readiness")
    ecosystems = read("ecosystems")
    health_map = read("health_mapping")
    service_map = read("service_mapping")

    substantive = lexicon[lexicon["indicator_kind"] != "validation_metric"].copy()
    validation_toolbox = lexicon[lexicon["indicator_kind"] == "validation_metric"].copy()
    substantive["indicator_domain"] = substantive["indicator_kind"].map(indicator_domain)
    substantive = substantive.merge(
        readiness.drop(columns=["preferred_name", "data_resource_hints"], errors="ignore"),
        on="indicator_id",
        how="left",
    )
    stage_d_ids = set(health_map["indicator_id"].dropna()) | set(service_map["indicator_id"].dropna())
    substantive["stage_d_2025_computable"] = substantive["indicator_id"].isin(stage_d_ids)

    eco = ecosystems[ecosystems["active"].astype(str).eq("1")].copy()
    eco["ecosystem_code"] = eco["class_name_en"].str.lower()
    eco["ecosystem_name_cn"] = eco["class_name_cn"]
    eco = eco.set_index("ecosystem_code").loc[ECOSYSTEM_ORDER].reset_index()

    base = substantive.assign(_join=1).merge(
        eco[["class_code", "ecosystem_code", "ecosystem_name_cn"]].assign(_join=1),
        on="_join",
        how="inner",
    ).drop(columns="_join")
    base = base.rename(columns={"indicator_id": "entity_id"})
    base["scope_values"] = base["ecosystem_scope"].map(lambda value: ";".join(normalize_scope(value)))
    base["scope_gate_pass"] = [
        ("all" in normalize_scope(scope)) or (ecosystem in normalize_scope(scope))
        for scope, ecosystem in zip(base["ecosystem_scope"], base["ecosystem_code"])
    ]

    docs_keep = documents[["id", "primary_ecosystem", "regional_fit", "year"]].rename(
        columns={"id": "canonical_document_id", "primary_ecosystem": "ecosystem_code"})
    docs_keep["year_numeric"] = pd.to_numeric(docs_keep["year"], errors="coerce")

    claim_frame = claims[claims["entity_type"].eq("INDICATOR")].copy()
    claim_frame = claim_frame.merge(docs_keep, on="canonical_document_id", how="left", validate="many_to_one")
    claim_frame = claim_frame[claim_frame["entity_id"].isin(set(substantive["indicator_id"]))].copy()
    claim_frame["is_core_claim"] = claim_frame["claim_type"].isin(CORE_CLAIM_TYPES)

    matrix = base.copy()
    matrix = merge_metric(matrix, unique_document_counts(claim_frame, pd.Series(True, index=claim_frame.index), "all_document_count"))
    matrix = merge_metric(matrix, unique_document_counts(claim_frame, claim_frame["is_core_claim"], "core_document_count"))
    matrix = merge_metric(
        matrix,
        claim_frame.groupby(["entity_id", "ecosystem_code"], as_index=False)["evidence_id"].nunique().rename(columns={"evidence_id": "evidence_count"}),
    )
    for claim_type in CLAIM_TYPES:
        matrix = merge_metric(
            matrix,
            unique_document_counts(
                claim_frame,
                claim_frame["claim_type"].eq(claim_type),
                f"{claim_type}_document_count",
            ),
        )
    matrix = merge_metric(
        matrix,
        unique_document_counts(
            claim_frame,
            claim_frame["is_core_claim"] & claim_frame["regional_fit"].eq("direct_ningxia"),
            "direct_ningxia_core_document_count",
        ),
    )
    matrix = merge_metric(
        matrix,
        unique_document_counts(
            claim_frame,
            claim_frame["is_core_claim"] & claim_frame["regional_fit"].eq("similar_arid_region"),
            "similar_arid_core_document_count",
        ),
    )
    matrix = merge_metric(
        matrix,
        unique_document_counts(
            claim_frame,
            claim_frame["is_core_claim"] & claim_frame["regional_fit"].eq("general_transfer"),
            "general_transfer_core_document_count",
        ),
    )
    matrix = merge_metric(
        matrix,
        unique_document_counts(
            claim_frame,
            claim_frame["is_core_claim"] & claim_frame["year_numeric"].between(2020, 2025, inclusive="both"),
            "recent_2020_2025_core_document_count",
        ),
    )

    count_columns = [
        column
        for column in matrix.columns
        if column.endswith("_count") or column == "evidence_count"
    ]
    matrix[count_columns] = matrix[count_columns].fillna(0).astype(int)
    core_type_columns = [f"{claim_type}_document_count" for claim_type in sorted(CORE_CLAIM_TYPES)]
    matrix["core_claim_type_diversity"] = (matrix[core_type_columns] > 0).sum(axis=1)
    matrix["core_supported_ecosystem_count"] = matrix.groupby("entity_id")["core_document_count"].transform(lambda values: int((values > 0).sum()))

    for source_column, quantile_column in [
        ("core_document_count", "core_p90"),
        ("validated_document_count", "validated_p90"),
        ("recent_2020_2025_core_document_count", "recent_p90"),
        ("similar_arid_core_document_count", "arid_p90"),
    ]:
        matrix[quantile_column] = matrix.groupby("ecosystem_code")[source_column].transform(lambda values: max(float(values.quantile(0.90)), 1.0))

    core_norm = log_saturation(matrix["core_document_count"], matrix["core_p90"])
    validation_norm = log_saturation(matrix["validated_document_count"], matrix["validated_p90"])
    recent_norm = log_saturation(matrix["recent_2020_2025_core_document_count"], matrix["recent_p90"])
    diversity_norm = matrix["core_claim_type_diversity"] / len(CORE_CLAIM_TYPES)
    matrix["literature_support_score_0_2"] = (
        2.0 * (0.50 * core_norm + 0.25 * validation_norm + 0.15 * recent_norm + 0.10 * diversity_norm)
    ).round(6)
    matrix.loc[matrix["core_document_count"].eq(0), "literature_support_score_0_2"] = 0.0

    direct_norm = (matrix["direct_ningxia_core_document_count"] / 2.0).clip(0, 1)
    arid_norm = log_saturation(matrix["similar_arid_core_document_count"], matrix["arid_p90"])
    breadth_norm = matrix["core_supported_ecosystem_count"] / len(ECOSYSTEM_ORDER)
    recent_presence = (matrix["recent_2020_2025_core_document_count"] > 0).astype(float)
    matrix["regional_transfer_score_0_2"] = (
        2.0 * (0.35 * direct_norm + 0.35 * arid_norm + 0.20 * breadth_norm + 0.10 * recent_presence)
    ).round(6)
    matrix.loc[matrix["core_document_count"].eq(0), "regional_transfer_score_0_2"] = 0.0

    matrix["data_availability_score_0_2"] = matrix["data_availability_nx"].map(
        {"available": 2, "partly_available": 1, "unavailable": 0}
    ).fillna(0).astype(int)
    matrix["temporal_continuity_score_0_2"] = matrix["data_resource_hints"].map(score_temporal_continuity).astype(int)
    matrix["spatial_scale_match_score_0_2"] = matrix["data_resource_hints"].map(score_spatial_scale).astype(int)

    independent_terms = "field|monitoring|survey|hydrological|soil data|air quality|statistics"
    independent_hint = matrix["data_resource_hints"].str.lower().str.contains(independent_terms, regex=True, na=False)
    validation_score = np.where(
        matrix["stage_d_2025_computable"]
        | ((matrix["validated_document_count"] >= 3) & (matrix["data_availability_score_0_2"] == 2))
        | ((matrix["validated_document_count"] >= 1) & independent_hint),
        2,
        np.where((matrix["core_document_count"] >= 1) | matrix["stage_d_2025_computable"], 1, 0),
    )
    matrix["validation_feasibility_score_0_2"] = validation_score.astype(int)

    matrix["literature_gate_pass"] = (matrix["core_document_count"] >= 1) | matrix["stage_d_2025_computable"]
    matrix["data_gate_pass"] = matrix["data_availability_score_0_2"] >= 1
    matrix["temporal_gate_pass"] = matrix["temporal_continuity_score_0_2"] >= 1
    matrix["spatial_gate_pass"] = matrix["spatial_scale_match_score_0_2"] >= 1
    matrix["validation_gate_pass"] = matrix["validation_feasibility_score_0_2"] >= 1
    gate_columns = [
        "scope_gate_pass",
        "literature_gate_pass",
        "data_gate_pass",
        "temporal_gate_pass",
        "spatial_gate_pass",
        "validation_gate_pass",
    ]
    matrix["all_mandatory_gates_pass"] = matrix[gate_columns].all(axis=1)

    def gate_status(row: pd.Series) -> str:
        failed = []
        for label, column in [
            ("SCOPE", "scope_gate_pass"),
            ("LITERATURE", "literature_gate_pass"),
            ("DATA", "data_gate_pass"),
            ("TIME", "temporal_gate_pass"),
            ("SCALE", "spatial_gate_pass"),
            ("VALIDATION", "validation_gate_pass"),
        ]:
            if not bool(row[column]):
                failed.append(label)
        if failed:
            return "FAIL_" + ";".join(failed)
        conditional = (
            row["data_availability_score_0_2"] < 2
            or row["temporal_continuity_score_0_2"] < 2
            or row["spatial_scale_match_score_0_2"] < 2
            or row["validation_feasibility_score_0_2"] < 2
        )
        return "PASS_CONDITIONAL" if conditional else "PASS"

    matrix["gate_status"] = matrix.apply(gate_status, axis=1)
    matrix["applicability_score_0_100"] = (matrix[SCORE_COLUMNS].sum(axis=1) / 12.0 * 100.0).round(6)

    matrix["pareto_front"] = 0
    for (_, _), indexes in matrix[matrix["all_mandatory_gates_pass"]].groupby(["ecosystem_code", "indicator_domain"]).groups.items():
        idx = list(indexes)
        values = matrix.loc[idx, SCORE_COLUMNS].to_numpy(dtype=float)
        matrix.loc[idx, "pareto_front"] = nondominated_fronts(values)
    matrix["pareto_front"] = matrix["pareto_front"].astype(int)

    rng = np.random.default_rng(RANDOM_SEED)
    weights = rng.dirichlet(np.full(len(SCORE_COLUMNS), WEIGHT_DIRICHLET_ALPHA), size=N_WEIGHT_DRAWS)
    matrix["perturbed_score_mean_0_100"] = np.nan
    matrix["perturbed_score_sd"] = np.nan
    matrix["perturbed_rank_mean"] = np.nan
    matrix["perturbed_rank_sd"] = np.nan
    matrix["top_set_selection_probability"] = 0.0
    matrix["weight_rank_stability_0_1"] = 0.0
    top_k_by_domain = {"health": 14, "service_physical": 5, "service_monetary": 2}
    for (ecosystem_code, domain), group in matrix[matrix["all_mandatory_gates_pass"]].groupby(["ecosystem_code", "indicator_domain"], sort=True):
        idx = group.index.to_numpy()
        values = group[SCORE_COLUMNS].to_numpy(dtype=float)
        scores = values @ weights.T / 2.0 * 100.0
        order = np.argsort(-scores, axis=0, kind="stable")
        ranks = np.empty_like(order)
        ranks[order, np.arange(scores.shape[1])] = np.arange(1, scores.shape[0] + 1)[:, None]
        k = min(top_k_by_domain[domain], scores.shape[0])
        top_probability = (ranks <= k).mean(axis=1)
        rank_sd = ranks.std(axis=1)
        stability = 1.0 - rank_sd / max(scores.shape[0] - 1, 1)
        matrix.loc[idx, "perturbed_score_mean_0_100"] = scores.mean(axis=1)
        matrix.loc[idx, "perturbed_score_sd"] = scores.std(axis=1)
        matrix.loc[idx, "perturbed_rank_mean"] = ranks.mean(axis=1)
        matrix.loc[idx, "perturbed_rank_sd"] = rank_sd
        matrix.loc[idx, "top_set_selection_probability"] = top_probability
        matrix.loc[idx, "weight_rank_stability_0_1"] = stability

    return matrix


def select_indicators(matrix: pd.DataFrame) -> pd.DataFrame:
    matrix = matrix.copy()
    matrix["selection_class"] = np.where(matrix["scope_gate_pass"], "reserve", "exit_out_of_scope")
    matrix["selection_reason_cn"] = np.where(
        matrix["scope_gate_pass"],
        "已通过生态范围，等待多准则选择", 
        "不在冻结词表规定的该生态系统适用范围内",
    )

    matrix["selection_merit_0_100"] = (
        0.50 * matrix["applicability_score_0_100"]
        + 0.20 * matrix["perturbed_score_mean_0_100"].fillna(0)
        + 0.15 * (matrix["top_set_selection_probability"] * 100)
        + 0.10 * (matrix["weight_rank_stability_0_1"] * 100)
        + 0.05 * np.where(matrix["pareto_front"] > 0, 100.0 / matrix["pareto_front"].clip(lower=1), 0)
    ).round(6)

    health = matrix[matrix["indicator_domain"].eq("health")].copy()
    health_all_scope = health[health["scope_values"].eq("all")]
    health_summary = health_all_scope.groupby("entity_id", as_index=False).agg(
        all_eight_gates=("all_mandatory_gates_pass", "all"),
        all_eight_data_direct=("data_availability_score_0_2", lambda values: bool((values == 2).all())),
        all_eight_time_continuous=("temporal_continuity_score_0_2", lambda values: bool((values == 2).all())),
        all_eight_scale_match=("spatial_scale_match_score_0_2", lambda values: bool((values == 2).all())),
        mean_merit=("selection_merit_0_100", "mean"),
        worst_merit=("selection_merit_0_100", "min"),
        mean_top_probability=("top_set_selection_probability", "mean"),
        mean_stability=("weight_rank_stability_0_1", "mean"),
        worst_pareto_front=("pareto_front", "max"),
    )
    health_summary["cross_core_merit"] = (
        0.45 * health_summary["mean_merit"]
        + 0.25 * health_summary["worst_merit"]
        + 0.15 * health_summary["mean_top_probability"] * 100
        + 0.10 * health_summary["mean_stability"] * 100
        + 0.05 * (100 / health_summary["worst_pareto_front"].clip(lower=1))
    )
    health_pool = health_summary[
        health_summary[
            ["all_eight_gates", "all_eight_data_direct", "all_eight_time_continuous", "all_eight_scale_match"]
        ].all(axis=1)
    ].sort_values(["cross_core_merit", "entity_id"], ascending=[False, True], kind="stable")
    health_core_ids = health_pool.head(min(12, len(health_pool)))["entity_id"].tolist()
    core_mask = matrix["entity_id"].isin(health_core_ids) & matrix["indicator_domain"].eq("health")
    matrix.loc[core_mask, "selection_class"] = "cross_type_core"
    matrix.loc[core_mask, "selection_reason_cn"] = "八类全部过门槛，进入健康指标多准则稳定排序前12"

    # Physical services: take the strongest all-ecosystem indicator from each
    # required physical-service family, then retain at most two additional
    # high-stability all-type indicators. Monetary indicators are kept separate.
    service = matrix[matrix["indicator_domain"].eq("service_physical")].copy()
    service_all = service[
        service["scope_values"].eq("all") & service["all_mandatory_gates_pass"]
    ].copy()
    service_indicator_summary = service_all.groupby(["entity_id", "primary_dimension"], as_index=False).agg(
        mean_merit=("selection_merit_0_100", "mean"),
        worst_merit=("selection_merit_0_100", "min"),
        mean_top_probability=("top_set_selection_probability", "mean"),
    )
    service_indicator_summary["service_core_merit"] = (
        0.60 * service_indicator_summary["mean_merit"]
        + 0.25 * service_indicator_summary["worst_merit"]
        + 0.15 * service_indicator_summary["mean_top_probability"] * 100
    )
    required_dimensions = ["供给服务", "调节服务", "支撑/生境服务"]
    service_core_ids: list[str] = []
    for dimension in required_dimensions:
        candidates = service_indicator_summary[service_indicator_summary["primary_dimension"].eq(dimension)]
        if not candidates.empty:
            service_core_ids.append(
                candidates.sort_values(["service_core_merit", "entity_id"], ascending=[False, True]).iloc[0]["entity_id"]
            )
    extras = service_indicator_summary[
        ~service_indicator_summary["entity_id"].isin(service_core_ids)
        & (service_indicator_summary["service_core_merit"] >= 60)
        & (service_indicator_summary["mean_top_probability"] >= 0.40)
    ].sort_values(["service_core_merit", "entity_id"], ascending=[False, True])
    for indicator_id in extras.head(max(0, 5 - len(service_core_ids)))["entity_id"]:
        service_core_ids.append(indicator_id)
    service_core_ids = list(dict.fromkeys(service_core_ids))
    service_core_mask = matrix["entity_id"].isin(service_core_ids) & matrix["indicator_domain"].eq("service_physical")
    matrix.loc[service_core_mask, "selection_class"] = "cross_type_core"
    matrix.loc[service_core_mask, "selection_reason_cn"] = "八类可迁移并覆盖供给、调节或支撑实物量服务模块"

    monetary_mask = matrix["indicator_domain"].eq("service_monetary") & matrix["scope_gate_pass"]
    matrix.loc[monetary_mask, "selection_class"] = "monetary_value_separate"
    matrix.loc[monetary_mask, "selection_reason_cn"] = "货币价值与服务实物量分开核算，避免重复计权"

    # Type-specific modules are restricted to two health and two physical-service
    # indicators per ecosystem. Only explicitly type-scoped candidates compete.
    for ecosystem_code in ECOSYSTEM_ORDER:
        for domain in ["health", "service_physical"]:
            candidates = matrix[
                matrix["ecosystem_code"].eq(ecosystem_code)
                & matrix["indicator_domain"].eq(domain)
                & ~matrix["scope_values"].eq("all")
                & matrix["all_mandatory_gates_pass"]
                & ~matrix["selection_class"].eq("cross_type_core")
            ].sort_values(
                ["selection_merit_0_100", "top_set_selection_probability", "core_document_count", "entity_id"],
                ascending=[False, False, False, True],
                kind="stable",
            )
            chosen = candidates.head(2).index
            matrix.loc[chosen, "selection_class"] = "type_specific"
            matrix.loc[chosen, "selection_reason_cn"] = (
                "该生态系统适用范围内多准则排序前2，作为类型特异模块"
            )

    failed_in_scope = matrix["scope_gate_pass"] & ~matrix["all_mandatory_gates_pass"]
    matrix.loc[failed_in_scope, "selection_class"] = "reserve_gate_incomplete"
    matrix.loc[failed_in_scope, "selection_reason_cn"] = (
        "生态范围适用，但至少一项文献、数据、时间、尺度或验证门槛未通过"
    )
    matrix["manual_review_priority"] = "low"
    matrix.loc[matrix["selection_class"].isin(["cross_type_core", "type_specific", "monetary_value_separate"]), "manual_review_priority"] = "high"
    matrix.loc[
        matrix["scope_gate_pass"]
        & (
            matrix["gate_status"].eq("PASS_CONDITIONAL")
            | (matrix["top_set_selection_probability"].between(0.35, 0.65, inclusive="both"))
        ),
        "manual_review_priority",
    ] = "medium"
    matrix.loc[
        matrix["selection_class"].eq("type_specific"), "manual_review_priority"
    ] = "high"
    return matrix
