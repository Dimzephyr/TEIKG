"""Reconstruct the primary and next distinct archive labels from public ranks only.

Python 3.9+. The optional positional argument is the publication table
replay_inputs/documents.csv. The two public archive CSVs go beside this script
unless --data points to their directory. No file is modified.
"""
import argparse
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

TYPES = {"forest", "grassland", "cropland", "wetland", "river", "lake", "desert", "urban"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path, fields=None):
    with path.open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src)
        if fields:
            check(reader.fieldnames == fields, "Incorrect headers")
        for r in reader:
            check(None not in r and None not in r.values(), "Wrong number of fields")
            check(re.fullmatch(r"doc_[0-9a-f]{32}", r["id"]), "Unexpected document ID")
            yield r


def reconstruct(directory, documents=None):
    records = list(read(directory / "archive_labels.csv", ["id", "primary_ecosystem", "other_ecosystems"]))
    labels = {r["id"]: r for r in records}
    check(len(records) == len(labels) == 9938, "Duplicate or missing publication")
    if documents:
        table = list(read(documents))
        expected = {r["id"]: r["primary_ecosystem"] for r in table}
        check(len(table) == len(expected) == 9938, "Invalid publication table")
        check(expected == {d: a["primary_ecosystem"] for d, a in labels.items()}, "Inconsistent primary labels")

    groups = defaultdict(list)
    for r in read(directory / "archive_copies.csv", ["id", "ecosystem", "size_rank", "year_parseable", "path_rank"]):
        check(r["ecosystem"] in TYPES and r["year_parseable"] in ("0", "1"), "Invalid label or year indicator")
        check(all(re.fullmatch(r"[1-9][0-9]*", r[k]) for k in ("size_rank", "path_rank")), "Invalid ordinal")
        groups[r["id"]].append((int(r["size_rank"]), -int(r["year_parseable"]), int(r["path_rank"]), r["ecosystem"]))
    check(set(groups) == set(labels) and sum(map(len, groups.values())) == 12290, "Incomplete copy table")
    primary, alternative, factors = {}, {}, Counter()
    multiple = Counter()
    transitions = Counter()
    for doc, group in groups.items():
        check(sorted(z[2] for z in group) == list(range(1, len(group) + 1)), "Path ranks must be unique and consecutive")
        sizes = {z[0] for z in group}
        check(sorted(sizes) == list(range(1, len(sizes) + 1)), "Invalid dense size ranks")
        ranked = sorted(group)
        ordered = list(dict.fromkeys(z[3] for z in ranked))
        first = ordered[0]
        check(first == labels[doc]["primary_ecosystem"], "Primary class mismatch")
        check(";".join(sorted(ordered[1:])) == labels[doc]["other_ecosystems"], "Other labels mismatch")
        primary[doc] = first
        alternative[doc] = first
        if len(ordered) == 1:
            continue
        alternative[doc] = ordered[1]
        multiple[first] += 1
        transitions[(first, ordered[1])] += 1
        largest = {z[3] for z in ranked if z[0] == 1}
        dated = {z[3] for z in ranked if z[:2] == ranked[0][:2]}
        factors["size" if len(largest) == 1 else "year" if len(dated) == 1 else "path"] += 1
    check(factors == Counter(size=549, year=0, path=1154), "Unexpected deciding factors")
    check(sum(multiple.values()) == 1703 and sum(transitions.values()) == 1703, "Unexpected alternate assignments")
    return primary, alternative, multiple, factors, transitions


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("documents", nargs="?", type=Path)
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    primary, alternative, multiple, factors, transitions = reconstruct(args.data, args.documents)
    print("Checked", len(primary), "publications and 12290 copies.")
    print("Multilabel publications:", sum(multiple.values()))
    print("By primary class:", dict(sorted(multiple.items())))
    print("Class determined by size, year availability and path:", *(factors[k] for k in ["size", "year", "path"]))
    print("Population counts after reassignment:", dict(sorted(Counter(alternative.values()).items())))

