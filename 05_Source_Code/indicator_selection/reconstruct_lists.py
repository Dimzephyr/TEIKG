"""Reconstruct the two published lists from archived scores and paper counts."""
import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "03_Indicator_Selection"
FOCAL = ("grassland", "cropland", "river")
DOMAINS = {"health": 14, "service_physical": 6, "service_monetary": 2}
CLASSES = {"cross_type_core", "type_specific", "monetary_value_separate"}


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def groups(rows, key_names):
    result = defaultdict(list)
    for row in rows:
        result[tuple(row[key] for key in key_names)].append(row)
    return result


def yes(row, column):
    return row[column].lower() == "true"


def n(row, column):
    return float(row[column])


def merit(row):
    return n(row, "selection_merit_0_100")


def prob(row):
    return n(row, "top_set_selection_probability")


def health_core(rows):
    candidates = []
    for (indicator,), cells in groups(rows, ["entity_id"]).items():
        if len(cells) != 8 or not all(yes(r, "all_mandatory_gates_pass") for r in cells):
            continue
        checks = ("data_availability_score_0_2", "temporal_continuity_score_0_2", "spatial_scale_match_score_0_2")
        if any(n(row, col) != 2 for row in cells for col in checks):
            continue
        values = [merit(row) for row in cells]
        score = (0.45 * statistics.mean(values) + 0.25 * min(values)
                 + 15 * statistics.mean(prob(row) for row in cells)
                 + 10 * statistics.mean(n(row, "weight_rank_stability_0_1") for row in cells)
                 + 5 / max(n(row, "pareto_front") for row in cells))
        candidates.append((score, indicator))
    return {key for score, key in sorted(candidates, key=lambda item: (-item[0], item[1]))[:12]}


def service_core(rows):
    candidates = []
    for (indicator, family), cells in groups(rows, ["entity_id", "primary_dimension"]).items():
        values = [merit(row) for row in cells]
        p = statistics.mean(prob(row) for row in cells)
        score = 0.60 * statistics.mean(values) + 0.25 * min(values) + 15 * p
        candidates.append((score, indicator, family, p))
    candidates.sort(key=lambda item: (-item[0], item[1]))
    core = set()
    for family in ("供给服务", "调节服务", "支撑/生境服务"):
        match = next((row for row in candidates if row[2] == family), None)
        if match:
            core.add(match[1])
    for score, indicator, _, probability in candidates:
        if len(core) >= 5:
            break
        if score >= 60 and probability >= 0.40:
            core.add(indicator)
    return core


def classify(rows):
    """Use only evidence, eligibility, and rank statistics to infer all classes."""
    all_scope = [r for r in rows if r["scope_values"] == "all"]
    health = health_core([r for r in all_scope if r["indicator_domain"] == "health"])
    physical = service_core([r for r in all_scope if r["indicator_domain"] == "service_physical" and yes(r, "all_mandatory_gates_pass")])
    chosen = {}
    for (eco, domain), cells in groups(rows, ["ecosystem_code", "indicator_domain"]).items():
        eligible = [r for r in cells if yes(r, "all_mandatory_gates_pass") and r["scope_values"] != "all"]
        eligible.sort(key=lambda r: (-merit(r), -prob(r), -int(r["core_document_count"]), r["entity_id"]))
        additions = {r["entity_id"] for r in eligible[:2]}
        for row in cells:
            indicator = row["entity_id"]
            if not yes(row, "scope_gate_pass"):
                tier = "exit_out_of_scope"
            elif not yes(row, "all_mandatory_gates_pass"):
                tier = "reserve_gate_incomplete"
            elif domain == "service_monetary":
                tier = "monetary_value_separate"
            elif indicator in health or indicator in physical:
                tier = "cross_type_core"
            elif indicator in additions:
                tier = "type_specific"
            else:
                tier = "reserve"
            chosen[eco, indicator] = tier
    return chosen


def frequency_ranks(rows):
    ranking = []
    scoped = [r for r in rows if r["ecosystem_code"] in FOCAL and yes(r, "scope_gate_pass") and int(r["core_document_count"]) > 0]
    for (eco, domain), pool in sorted(groups(scoped, ["ecosystem_code", "indicator_domain"]).items()):
        ordered = sorted(pool, key=lambda r: (-int(r["core_document_count"]), r["entity_id"]))
        for rank, r in enumerate(ordered, 1):
            ranking.append(dict(ecosystem_code=eco, indicator_domain=domain, entity_id=r["entity_id"],
                                core_document_count=int(r["core_document_count"]), frequency_rank_within_domain=rank,
                                domain_quota=DOMAINS[domain], in_frequency_list=rank <= DOMAINS[domain]))
    return ranking


def memberships(rows, classified):
    selected = set()
    for r in rows:
        eco, indicator, domain = r["ecosystem_code"], r["entity_id"], r["indicator_domain"]
        if eco in FOCAL and classified[eco, indicator] in CLASSES:
            selected.add(("graph", eco, domain, indicator))
    for r in frequency_ranks(rows):
        if r["in_frequency_list"]:
            selected.add(("frequency", r["ecosystem_code"], r["indicator_domain"], r["entity_id"]))
    return selected


def overlaps(members):
    out = []
    for eco in FOCAL:
        for domain in ("all", *DOMAINS):
            def ids(method):
                return {key for m, e, d, key in members if m == method and e == eco and (domain == "all" or domain == d)}
            a, b = ids("graph"), ids("frequency")
            common, union = a & b, a | b
            out.append(dict(ecosystem_code=eco, indicator_domain=domain, teikg_count=len(a),
                            frequency_count=len(b), intersection_count=len(common), union_count=len(union),
                            jaccard=len(common)/len(union), intersection_ids="|".join(sorted(common)),
                            union_ids="|".join(sorted(union))))
    return out


def check(data, output=None):
    matrix = read_rows(data / "applicability_matrix.csv")
    assert len(matrix) == 472 and len(groups(matrix, ["entity_id"])) == 59
    inferred = classify(matrix)
    assert len(inferred) == len(matrix)
    for row in matrix:
        key = (row["ecosystem_code"], row["entity_id"])
        assert inferred[key] == row["selection_class"], (key, inferred[key], row["selection_class"])
    selected = memberships(matrix, inferred)
    frozen = read_rows(data / "indicator_comparison.csv")
    fields = ["method", "ecosystem_code", "indicator_domain", "entity_id"]
    assert len(selected) == len(frozen) == 132
    assert selected == {tuple(r[k] for k in fields) for r in frozen}
    for method in ("graph", "frequency"):
        for eco in FOCAL:
            for domain, size in DOMAINS.items():
                assert sum(1 for m,e,d,_ in selected if (m,e,d)==(method,eco,domain)) == size
    assert next(r["entity_id"] for r in frequency_ranks(matrix) if r["ecosystem_code"]=="cropland" and r["indicator_domain"]=="health" and r["frequency_rank_within_domain"]==14) == "IND-H-030"
    overlap = overlaps(selected)
    summaries = {r["ecosystem"]:r for r in read_rows(data / "methods_overlap_measurability_5label.csv")}
    keys = {"all":"jaccard_overall","health":"jaccard_health","service_physical":"jaccard_service_physical","service_monetary":"jaccard_monetary"}
    for row in overlap:
        ref = summaries[row["ecosystem_code"]]
        assert math.isclose(round(row["jaccard"],3),float(ref[keys[row["indicator_domain"]]]))
        if row["indicator_domain"] == "all":
            assert row["intersection_count"]==int(ref["shared_total"]) and row["union_count"]==int(ref["union_total"])
    if output:
        output.mkdir(exist_ok=True, parents=True)
        write_rows(output / "list_memberships_from_scores.csv", [dict(zip(fields, t)) for t in sorted(selected)])
        write_rows(output / "frequency_ranks_from_counts.csv", frequency_ranks(matrix))
        write_rows(output / "overlap_from_memberships.csv", overlap)
    return {"scored_cells":len(matrix),"matching_selection_classes":len(inferred),
            "matching_memberships":len(selected),"overall_jaccard":{r["ecosystem_code"]:r["jaccard"] for r in overlap if r["indicator_domain"]=="all"}}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, help="Optional directory for reconstructed tables.")
    args=parser.parse_args()
    print(json.dumps(check(args.data, args.output), indent=2))

